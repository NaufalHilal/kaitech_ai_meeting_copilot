import asyncio

from audio_to_text import (
    _format_mmss,
    _parse_json_list_from_openai,
    _parse_timestamped_transcript_lines,
    compose_mom_document,
    finalize_assist_artifacts,
    get_active_artifact_paths,
    generate_mom_from_transcript_text,
    save_mom_file,
)


def test_format_mmss_from_seconds():
    assert _format_mmss(0) == "00:00"
    assert _format_mmss(101) == "01:41"


def test_parse_timestamped_transcript_lines_extracts_time_and_text():
    text = (
        "[22:01:09] Speaker 1: Top Persahabatanmu yang palsu\n"
        "[22:02:06] Naufal: apa yang menjadi kelemahan Anda"
    )
    rows = _parse_timestamped_transcript_lines(text)
    assert len(rows) == 2
    assert rows[0]["second_of_day"] == (22 * 3600 + 1 * 60 + 9)
    assert rows[0]["offset_sec"] == 0
    assert rows[0]["content"] == "Speaker 1: Top Persahabatanmu yang palsu"
    assert rows[1]["offset_sec"] == 57
    assert rows[1]["content"] == "Naufal: apa yang menjadi kelemahan Anda"


def test_compose_mom_document_contains_required_sections():
    actions = ["@Andri - Menarik informasi mingguan"]
    decisions = ["Sistem memakai meeting plan terstruktur"]
    details = [
        {
            "start_sec": 0,
            "end_sec": 101,
            "topic_title": "Meeting plan terstruktur",
            "bullets": ["Tujuan rapat wajib didefinisikan", "Entitas peserta harus dicatat"],
        }
    ]
    mom = compose_mom_document(actions, decisions, details)
    assert "Daftar Aksi" in mom
    assert "Keputusan Kunci" in mom
    assert "Rincian Notulen" in mom
    assert "[00:00-01:41] Meeting plan terstruktur" in mom


def test_save_mom_file_writes_markdown(tmp_path):
    out = save_mom_file(tmp_path, "contoh mom")
    assert out.exists()
    assert out.parent.name == "mom"
    assert out.suffix == ".md"
    assert out.read_text(encoding="utf-8") == "contoh mom"


def test_generate_mom_from_transcript_text_two_pass(monkeypatch):
    calls = {"map": 0, "expand": 0}
    captured = {"rows": None, "topics": None}

    async def fake_topic_map(_):
        calls["map"] += 1
        return [
            {
                "start_sec": 79269,
                "end_sec": 79370,
                "topic_title": "Meeting plan",
                "topic_summary": "Plan disiapkan",
            }
        ]

    async def fake_topic_expand(_rows, _topics):
        calls["expand"] += 1
        captured["rows"] = _rows
        captured["topics"] = _topics
        return [
            {
                "start_sec": 0,
                "end_sec": 101,
                "topic_title": "Meeting plan",
                "bullets": ["Tujuan dan peserta ditetapkan"],
            }
        ]

    monkeypatch.setattr("audio_to_text._openai_map_topics", fake_topic_map)
    monkeypatch.setattr("audio_to_text._openai_expand_topics", fake_topic_expand)

    mom = asyncio.run(generate_mom_from_transcript_text("[22:01:09] Speaker 1: test"))
    assert "Daftar Aksi" in mom
    assert "Keputusan Kunci" in mom
    assert "Rincian Notulen" in mom
    assert "Plan disiapkan" in mom
    assert "[00:00-01:41] Meeting plan" in mom
    assert calls == {"map": 1, "expand": 1}
    assert captured["rows"] == [
        {"second_of_day": 79269, "offset_sec": 0, "content": "Speaker 1: test"}
    ]
    assert captured["topics"] == [
        {
            "start_sec": 0,
            "end_sec": 101,
            "topic_title": "Meeting plan",
            "topic_summary": "Plan disiapkan",
        }
    ]


def test_generate_mom_uses_openai_actions_and_key_decisions(monkeypatch):
    async def fake_topic_map(_):
        return [
            {
                "start_sec": 79269,
                "end_sec": 79370,
                "topic_title": "Integrasi N8N",
                "topic_summary": "Arsitektur alur disepakati",
                "action_items": [
                    "@Aga - Mendesain alur N8N untuk otomasi transkrip"
                ],
                "key_decisions": [
                    "Pipeline transkrip diproses otomatis setiap akhir sesi"
                ],
            }
        ]

    async def fake_topic_expand(_rows, _topics):
        return [
            {
                "start_sec": 79269,
                "end_sec": 79370,
                "topic_title": "Integrasi N8N",
                "bullets": ["Alur trigger dan sinkronisasi data dibahas"],
            }
        ]

    monkeypatch.setattr("audio_to_text._openai_map_topics", fake_topic_map)
    monkeypatch.setattr("audio_to_text._openai_expand_topics", fake_topic_expand)

    mom = asyncio.run(generate_mom_from_transcript_text("[22:01:09] Speaker 1: test"))
    assert "@Aga - Mendesain alur N8N untuk otomasi transkrip" in mom
    assert "Pipeline transkrip diproses otomatis setiap akhir sesi" in mom


def test_generate_mom_from_transcript_text_relative_time_for_night_timestamps(monkeypatch):
    async def fake_topic_map(_):
        return [
            {
                "start_sec": 79269,
                "end_sec": 79370,
                "topic_title": "Topik malam",
                "topic_summary": "Ringkasan malam",
            }
        ]

    async def fake_topic_expand(_rows, _topics):
        return [
            {
                "start_sec": 79269,
                "end_sec": 79370,
                "topic_title": "Topik malam",
                "bullets": ["Detail malam"],
            }
        ]

    monkeypatch.setattr("audio_to_text._openai_map_topics", fake_topic_map)
    monkeypatch.setattr("audio_to_text._openai_expand_topics", fake_topic_expand)

    mom = asyncio.run(generate_mom_from_transcript_text("[22:01:09] Speaker 1: test"))
    assert "[00:00-01:41] Topik malam" in mom


def test_parse_json_list_from_openai_fenced_json():
    raw = "```json\n[{\"start_sec\": 0, \"topic_title\": \"X\"}]\n```"
    parsed = _parse_json_list_from_openai(raw)
    assert parsed == [{"start_sec": 0, "topic_title": "X"}]


def test_parse_json_list_from_openai_prefixed_text():
    raw = "Berikut hasilnya:\n[{\"start_sec\": 1, \"topic_title\": \"Y\"}]"
    parsed = _parse_json_list_from_openai(raw)
    assert parsed == [{"start_sec": 1, "topic_title": "Y"}]


def test_finalize_assist_artifacts_generates_and_saves_mom(monkeypatch, tmp_path):
    async def fake_generate(_text):
        return (
            "Daftar Aksi\n- @A - aksi\n\n"
            "Keputusan Kunci\n- keputusan\n\n"
            "Rincian Notulen\n[00:00-00:10] Topik\n- detail\n"
        )

    async def fake_summary(_text, _transcript_path):
        return (
            "Informasi Rapat\n"
            "Tanggal: 2026-04-08 17:12:05\n"
            "Lokasi: [Sisipkan Lokasi]\n"
            "Peserta: Andi, Eriko, Aga\n\n"
            "Catatan Rapat\n- Poin penting 1\n- Poin penting 2\n"
        )

    monkeypatch.setattr("audio_to_text.generate_mom_from_transcript_text", fake_generate)
    monkeypatch.setattr(
        "audio_to_text.generate_summary_from_transcript_text", fake_summary
    )
    transcript_file = tmp_path / "transcripts" / "x-assist.txt"
    transcript_file.parent.mkdir(parents=True, exist_ok=True)
    transcript_file.write_text("[22:00:00] Speaker 1: test", encoding="utf-8")

    out = asyncio.run(finalize_assist_artifacts(tmp_path, transcript_file))
    assert out is not None
    assert out.parent.name == "mom"
    assert "Daftar Aksi" in out.read_text(encoding="utf-8")
    summary_files = list((tmp_path / "summaries").glob("*-summary.md"))
    assert len(summary_files) == 1
    assert "Informasi Rapat" in summary_files[0].read_text(encoding="utf-8")
    active_paths = get_active_artifact_paths()
    assert active_paths["transcript"] == transcript_file
    assert active_paths["mom"] == out
    assert active_paths["summary"] == summary_files[0]


def test_finalize_updates_active_artifact_paths(monkeypatch, tmp_path):
    async def fake_mom(_text):
        return "Daftar Aksi\n- x\n"

    async def fake_summary(_text, _path):
        return "Informasi Rapat\nTanggal: x\n"

    monkeypatch.setattr("audio_to_text.generate_mom_from_transcript_text", fake_mom)
    monkeypatch.setattr("audio_to_text.generate_summary_from_transcript_text", fake_summary)

    transcript_file = tmp_path / "transcripts" / "x-assist.txt"
    transcript_file.parent.mkdir(parents=True, exist_ok=True)
    transcript_file.write_text("[10:00:00] Speaker 0: Halo", encoding="utf-8")

    asyncio.run(finalize_assist_artifacts(tmp_path, transcript_file))
    paths = get_active_artifact_paths()
    assert paths["transcript"] == transcript_file
    assert paths["mom"] is not None
    assert paths["summary"] is not None


def test_generate_mom_fallback_without_openai_uses_multiple_transcript_lines(monkeypatch):
    monkeypatch.setattr("audio_to_text.openai_client", None)
    transcript = (
        "[11:22:07] Naufal: Perkenalkan nama saya Naufal Hilal\n"
        "[11:22:12] Naufal: saya saat ini sedang mengembangkan aplikasi\n"
        "[11:22:22] Naufal: pembuatan MOM"
    )

    mom = asyncio.run(generate_mom_from_transcript_text(transcript))
    assert "Perkenalkan nama saya Naufal Hilal" in mom
    assert "sedang mengembangkan aplikasi" in mom
    assert "pembuatan MOM" in mom

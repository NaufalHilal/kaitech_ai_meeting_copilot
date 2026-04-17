import asyncio
import threading
import time
from types import SimpleNamespace

import audio_to_text
from audio_to_text import (
    AssistAudioRecorder,
    AssistTranscriptRecorder,
    BehaviorConfigManager,
    MeetingController,
    RuntimeState,
    _canonicalize_transcript_line,
    _display_transcript_line_with_alias,
    _extract_deepgram_speaker_id,
    _extract_deepgram_transcript,
    _handle_final_text,
    _speaker_display_name_from_aliases,
    apply_behavior_config,
    apply_global_to_session_behavior,
    build_artifact_paths,
    get_active_artifact_paths,
    get_behavior_config,
    prepare_active_mom_pdf_export,
    prepare_active_transcript_pdf_export,
    prepare_active_summary_pdf_export,
    request_assist_input_device,
    request_reapply_speaker_aliases_to_active_session,
    save_active_mom_edit,
    save_active_transcript_edit,
    reset_session_behavior,
    update_active_artifact_paths,
    runtime_config,
    reapply_speaker_aliases_to_active_session,
    should_send_to_openai_assist,
)


def test_build_artifact_paths_contains_expected_folders(tmp_path):
    paths = build_artifact_paths(tmp_path, "20260407-101500")
    assert paths["audio"].parent.name == "recordings"
    assert paths["audio"].name == "20260407-101500-meeting.wav"


def test_behavior_config_manager_supports_global_and_session(tmp_path):
    config_path = tmp_path / "config" / "ai_behavior.json"
    mgr = BehaviorConfigManager(config_path)
    global_cfg = mgr.get_scope("global")
    assert "openai" in global_cfg

    mgr.set_scope("session", {"openai": {"assist_system_prompt": "x"}})
    session_cfg = mgr.get_scope("session")
    assert session_cfg["openai"]["assist_system_prompt"] == "x"
    assert "meeting_context" in session_cfg["openai"]
    assert "deepgram" in session_cfg
    assert mgr.get_scope("global")["openai"]["assist_system_prompt"] != "x"


def test_assist_toggle_does_not_disable_meeting_recording():
    st = RuntimeState()
    st.meeting_running = True
    st.assist_running = True
    st.assist_running = False
    assert st.meeting_running is True


def test_stop_meeting_persists_audio_only(tmp_path):
    mc = MeetingController(base_dir=tmp_path)

    async def _run():
        await mc.start_meeting()
        mc.ingest_audio_chunk(b"12345678")
        ok, payload = await mc.stop_meeting()
        assert ok is True
        assert payload == ""

    asyncio.run(_run())
    assert len(list((tmp_path / "recordings").glob("*.wav"))) == 1


def test_extract_deepgram_transcript_returns_empty_when_no_alternatives():
    class Result:
        class Channel:
            alternatives = []

        channel = Channel()

    assert _extract_deepgram_transcript(Result()) == ""


def test_extract_deepgram_transcript_colors_low_confidence():
    class WordHigh:
        word = "High"
        confidence = 0.9

    class WordLow:
        word = "Low"
        confidence = 0.3

    class Alternative:
        transcript = "High Low"
        words = [WordHigh(), WordLow()]

    class Channel:
        alternatives = [Alternative()]

    class Result:
        channel = Channel()

    out = _extract_deepgram_transcript(Result())
    assert "High" in out
    assert '<span style="color: red;">Low</span>' in out


def test_extract_deepgram_transcript_uses_punctuated_word():
    class Word:
        punctuated_word = "Hello,"
        word = "hello"
        confidence = 0.9

    class Alternative:
        words = [Word()]

    class Channel:
        alternatives = [Alternative()]

    class Result:
        channel = Channel()

    assert _extract_deepgram_transcript(Result()) == "Hello,"


def test_extract_deepgram_speaker_id_from_first_word():
    class Word:
        speaker = 1

    class Alternative:
        transcript = "Halo tim"
        words = [Word()]

    class Channel:
        alternatives = [Alternative()]

    class Result:
        channel = Channel()

    assert _extract_deepgram_speaker_id(Result()) == "1"


def test_speaker_display_name_from_aliases():
    assert (
        _speaker_display_name_from_aliases("0", {"0": "Interviewer"})
        == "Interviewer"
    )
    assert _speaker_display_name_from_aliases("1", {"0": "Interviewer"}) == "Speaker 1"


def test_canonicalize_transcript_line_maps_alias_to_stable_label():
    out = _canonicalize_transcript_line(
        "[10:01:02] Interviewer: Halo",
        {"interviewer": "0"},
    )
    assert out == "[10:01:02] Speaker 0: Halo"


def test_display_transcript_line_uses_alias_mapping():
    out = _display_transcript_line_with_alias(
        "[10:01:02] Speaker 1: Siap",
        {"1": "Candidate"},
    )
    assert out == "[10:01:02] Candidate: Siap"


def test_canonicalize_transcript_line_unknown_label_uses_speaker_unknown():
    out = _canonicalize_transcript_line(
        "[10:01:02] Interviewer: Halo",
        {},
    )
    assert out == "[10:01:02] Speaker Unknown: Halo"


def test_request_assist_input_device_sets_runtime_config():
    request_assist_input_device("4")
    assert runtime_config.assist_use_meeting_input is False
    assert runtime_config.assist_input_index == 4


def test_session_behavior_can_override_assist_prompt():
    original = get_behavior_config("session")
    try:
        apply_behavior_config(
            "session",
            {
                "openai": {
                    "assist_system_prompt": "assist custom",
                    "meeting_context": {"topic": "Security review"},
                },
                "deepgram": {"speaker_aliases": {"0": "Interviewer"}},
            },
        )
        cfg = get_behavior_config("session")
        assert cfg["openai"]["assist_system_prompt"] == "assist custom"
        assert cfg["openai"]["meeting_context"] == {"topic": "Security review"}
        assert cfg["deepgram"]["speaker_aliases"]["0"] == "Interviewer"
    finally:
        apply_behavior_config("session", original)


def test_openai_map_topics_includes_session_meeting_context_in_prompt(monkeypatch):
    original_behavior = get_behavior_config("session")
    original_client = audio_to_text.openai_client
    seen = {}

    class FakeMessage:
        def __init__(self, content):
            self.content = content

    class FakeChoice:
        def __init__(self, content):
            self.message = FakeMessage(content)

    class FakeResponse:
        def __init__(self, content):
            self.choices = [FakeChoice(content)]

    class FakeCompletions:
        async def create(self, model, messages):
            seen["prompt"] = messages[0]["content"]
            return FakeResponse("[]")

    class FakeChat:
        def __init__(self):
            self.completions = FakeCompletions()

    class FakeClient:
        def __init__(self):
            self.chat = FakeChat()

    try:
        apply_behavior_config(
            "session",
            {"openai": {"meeting_context": {"topic": "Audit infra", "company": "ACME"}}},
        )
        monkeypatch.setattr(audio_to_text, "openai_client", FakeClient())
        asyncio.run(audio_to_text._openai_map_topics("[10:00:00] Speaker 0: Halo"))
    finally:
        apply_behavior_config("session", original_behavior)
        monkeypatch.setattr(audio_to_text, "openai_client", original_client)

    assert "Topik meeting: Audit infra" in seen["prompt"]
    assert "Perusahaan: ACME" in seen["prompt"]


def test_openai_summary_includes_session_meeting_context_in_prompt(monkeypatch):
    original_behavior = get_behavior_config("session")
    original_client = audio_to_text.openai_client
    seen = {}

    class FakeResponses:
        async def create(self, model, input):
            seen["prompt"] = input
            return SimpleNamespace(output_text="- ringkas")

    class FakeClient:
        def __init__(self):
            self.responses = FakeResponses()

    try:
        apply_behavior_config(
            "session",
            {"openai": {"meeting_context": {"speakers": "S1=CTO", "topic": "Hiring plan"}}},
        )
        monkeypatch.setattr(audio_to_text, "openai_client", FakeClient())
        asyncio.run(audio_to_text._openai_generate_summary_notes("Speaker 1: Halo"))
    finally:
        apply_behavior_config("session", original_behavior)
        monkeypatch.setattr(audio_to_text, "openai_client", original_client)

    assert "Speaker name with role: S1=CTO" in seen["prompt"]
    assert "Topik meeting: Hiring plan" in seen["prompt"]


def test_global_behavior_can_be_applied_to_session():
    old_global = get_behavior_config("global")
    old_session = get_behavior_config("session")
    try:
        apply_behavior_config(
            "global",
            {
                "openai": {
                    "assist_system_prompt": "global assist prompt",
                },
            },
        )
        apply_global_to_session_behavior()
        session_cfg = get_behavior_config("session")
        assert session_cfg["openai"]["assist_system_prompt"] == "global assist prompt"
    finally:
        apply_behavior_config("global", old_global)
        apply_behavior_config("session", old_session)
        reset_session_behavior()


def test_update_active_artifact_paths_stores_latest(tmp_path):
    transcript_path = tmp_path / "transcripts" / "a.txt"
    mom_path = tmp_path / "mom" / "b.md"
    summary_path = tmp_path / "summaries" / "c.md"
    update_active_artifact_paths(transcript_path, mom_path, summary_path)
    paths = get_active_artifact_paths()
    assert paths["transcript"] == transcript_path
    assert paths["mom"] == mom_path
    assert paths["summary"] == summary_path


def test_assist_transcript_recorder_flushes_to_file(tmp_path):
    recorder = AssistTranscriptRecorder()
    recorder.add_line("Interviewer: Pertanyaan pertama")
    recorder.add_line("Candidate: Jawaban pertama")

    output_path = recorder.flush(tmp_path)
    assert output_path is not None
    assert output_path.exists()
    assert output_path.parent.name == "transcripts"
    content = output_path.read_text(encoding="utf-8")
    assert "Interviewer: Pertanyaan pertama" in content
    assert "Candidate: Jawaban pertama" in content


def test_handle_final_text_persists_canonical_speaker_labels(monkeypatch):
    original = get_behavior_config("session")
    captured_lines = []
    emitted_lines = []

    class FakeRecorder:
        def add_line(self, text):
            captured_lines.append(text)

    fake_bridge = SimpleNamespace(
        transcript_signal=SimpleNamespace(emit=lambda text: emitted_lines.append(text))
    )

    try:
        apply_behavior_config(
            "session",
            {"deepgram": {"speaker_aliases": {"0": "Interviewer"}}},
        )
        monkeypatch.setattr(audio_to_text, "assist_transcript_recorder", FakeRecorder())
        monkeypatch.setattr(audio_to_text, "bridge", fake_bridge)
        asyncio.run(_handle_final_text("Interviewer: Pertanyaan pertama"))
    finally:
        apply_behavior_config("session", original)

    assert captured_lines == ["Speaker 0: Pertanyaan pertama"]
    assert emitted_lines == ["Interviewer: Pertanyaan pertama"]


def test_assist_transcript_recorder_flush_empty_returns_none(tmp_path):
    recorder = AssistTranscriptRecorder()
    output_path = recorder.flush(tmp_path)
    assert output_path is None


def test_assist_transcript_recorder_flush_writes_canonical_speaker_labels(tmp_path):
    recorder = AssistTranscriptRecorder()
    recorder.add_line("Speaker 0: Halo")

    output_path = recorder.flush(tmp_path)

    assert output_path is not None
    content = output_path.read_text(encoding="utf-8")
    assert "Speaker 0:" in content


def test_save_active_transcript_edit_overwrites_with_canonical_text(tmp_path):
    original = get_behavior_config("session")
    transcript_path = tmp_path / "transcripts" / "active.txt"
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    transcript_path.write_text("old", encoding="utf-8")
    update_active_artifact_paths(transcript_path=transcript_path)

    try:
        apply_behavior_config(
            "session",
            {"deepgram": {"speaker_aliases": {"0": "Interviewer"}}},
        )
        ok, message = save_active_transcript_edit("[10:00:00] Interviewer: Halo")
    finally:
        apply_behavior_config("session", original)

    assert ok is True
    assert "Transcript saved" in message
    assert transcript_path.read_text(encoding="utf-8") == "[10:00:00] Speaker 0: Halo"


def test_save_active_transcript_edit_without_active_file_returns_error():
    update_active_artifact_paths(transcript_path=None)
    ok, message = save_active_transcript_edit("abc")
    assert ok is False
    assert message == "No active transcript file"


def test_save_active_mom_edit_write_failure_returns_error(monkeypatch, tmp_path):
    mom_path = tmp_path / "mom" / "active.md"
    mom_path.parent.mkdir(parents=True, exist_ok=True)
    mom_path.write_text("old", encoding="utf-8")
    update_active_artifact_paths(mom_path=mom_path)

    def broken_write_text(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("pathlib.Path.write_text", broken_write_text)
    ok, message = save_active_mom_edit("new")
    assert ok is False
    assert "Failed to save mom" in message


def test_prepare_active_summary_pdf_export_uses_edited_suffix(tmp_path):
    summary_path = tmp_path / "summaries" / "meeting-summary.md"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text("summary", encoding="utf-8")
    update_active_artifact_paths(summary_path=summary_path)

    ok, pdf_path, message = prepare_active_summary_pdf_export("summary")

    assert ok is True
    assert message == ""
    assert pdf_path == summary_path.with_name("meeting-summary-edited.pdf")


def test_prepare_active_transcript_pdf_export_uses_edited_suffix(tmp_path):
    transcript_path = tmp_path / "transcripts" / "meeting-assist.txt"
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    transcript_path.write_text("transcript", encoding="utf-8")
    update_active_artifact_paths(transcript_path=transcript_path)

    ok, pdf_path, message = prepare_active_transcript_pdf_export("transcript")

    assert ok is True
    assert message == ""
    assert pdf_path == transcript_path.with_name("meeting-assist-edited.pdf")


def test_prepare_active_mom_pdf_export_uses_edited_suffix(tmp_path):
    mom_path = tmp_path / "mom" / "meeting-mom.md"
    mom_path.parent.mkdir(parents=True, exist_ok=True)
    mom_path.write_text("mom", encoding="utf-8")
    update_active_artifact_paths(mom_path=mom_path)

    ok, pdf_path, message = prepare_active_mom_pdf_export("mom")

    assert ok is True
    assert message == ""
    assert pdf_path == mom_path.with_name("meeting-mom-edited.pdf")


def test_prepare_active_mom_pdf_export_without_active_file_returns_error():
    update_active_artifact_paths(mom_path=None)
    ok, pdf_path, message = prepare_active_mom_pdf_export("mom")
    assert ok is False
    assert pdf_path is None
    assert message == "No active MOM file"


def test_reapply_speaker_aliases_to_active_session_overwrites_outputs(monkeypatch, tmp_path):
    original = get_behavior_config("session")
    transcript_path = tmp_path / "transcripts" / "active.txt"
    mom_path = tmp_path / "mom" / "active.md"
    summary_path = tmp_path / "summaries" / "active.md"
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    mom_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    transcript_path.write_text("[10:00:00] Speaker 0: Halo", encoding="utf-8")
    mom_path.write_text("old mom", encoding="utf-8")
    summary_path.write_text("old summary", encoding="utf-8")
    update_active_artifact_paths(transcript_path, mom_path, summary_path)

    transcript_emits = []
    mom_emits = []
    summary_emits = []
    status_emits = []

    async def fake_generate_mom(transcript_text):
        return f"MOM::{transcript_text}"

    async def fake_generate_summary(transcript_text, _path):
        return f"SUMMARY::{transcript_text}"

    fake_bridge = SimpleNamespace(
        transcript_replace_signal=SimpleNamespace(
            emit=lambda text: transcript_emits.append(text)
        ),
        mom_signal=SimpleNamespace(emit=lambda text: mom_emits.append(text)),
        summary_signal=SimpleNamespace(emit=lambda text: summary_emits.append(text)),
        assist_status_signal=SimpleNamespace(emit=lambda text: status_emits.append(text)),
    )

    try:
        apply_behavior_config(
            "session",
            {"deepgram": {"speaker_aliases": {"0": "Interviewer"}}},
        )
        monkeypatch.setattr(audio_to_text, "bridge", fake_bridge)
        monkeypatch.setattr(audio_to_text, "generate_mom_from_transcript_text", fake_generate_mom)
        monkeypatch.setattr(
            audio_to_text,
            "generate_summary_from_transcript_text",
            fake_generate_summary,
        )

        ok, message = reapply_speaker_aliases_to_active_session()
    finally:
        apply_behavior_config("session", original)

    assert ok is True
    assert message == "Assist: Speaker aliases reapplied"
    assert transcript_emits == ["[10:00:00] Interviewer: Halo"]
    assert mom_path.read_text(encoding="utf-8") == "MOM::[10:00:00] Interviewer: Halo"
    assert summary_path.read_text(encoding="utf-8") == "SUMMARY::[10:00:00] Interviewer: Halo"
    assert mom_emits == ["MOM::[10:00:00] Interviewer: Halo"]
    assert summary_emits == ["SUMMARY::[10:00:00] Interviewer: Halo"]
    assert status_emits[-1] == "Assist: Speaker aliases reapplied"


def test_request_reapply_speaker_aliases_runs_in_background(monkeypatch):
    started = threading.Event()
    release = threading.Event()

    def fake_reapply():
        started.set()
        release.wait(timeout=1.0)
        return True, "ok"

    monkeypatch.setattr(audio_to_text, "reapply_speaker_aliases_to_active_session", fake_reapply)

    t0 = time.perf_counter()
    ok, message = request_reapply_speaker_aliases_to_active_session()
    elapsed = time.perf_counter() - t0

    assert ok is True
    assert "started" in message.lower()
    assert elapsed < 0.2
    assert started.wait(timeout=1.0) is True
    release.set()


def test_assist_audio_recorder_writes_wav_file(tmp_path):
    recorder = AssistAudioRecorder()
    output_path = recorder.start(tmp_path)
    recorder.add_chunk(b"\x00\x01" * 1000)
    stopped = recorder.stop()
    assert stopped is True
    assert output_path.exists()
    assert output_path.parent.name == "recordings"
    assert output_path.suffix == ".wav"
    assert output_path.stat().st_size > 0


def test_should_send_to_openai_assist_true_for_question_keyword_with_threshold():
    text = "Bagaimana cara Anda merancang sistem monitoring yang andal"
    assert should_send_to_openai_assist(text) is True


def test_should_send_to_openai_assist_true_for_question_mark_with_threshold():
    text = "Bisa jelaskan arsitektur deploy service ini sekarang?"
    assert should_send_to_openai_assist(text) is True


def test_should_send_to_openai_assist_false_for_non_question_statement():
    text = "Saya menjelaskan hasil implementasi pipeline transkripsi hari ini"
    assert should_send_to_openai_assist(text) is False


def test_should_send_to_openai_assist_false_when_too_short():
    text = "Bagaimana caranya?"
    assert should_send_to_openai_assist(text) is False

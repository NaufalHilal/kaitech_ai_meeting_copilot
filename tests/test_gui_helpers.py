import re
from pathlib import Path

from gui import (
    format_millis_to_mmss,
    format_speaker_aliases,
    format_timestamped_transcript_line,
    pick_latest_audio_recording,
    parse_speaker_aliases,
    resolve_theme_name,
)


def test_format_timestamped_transcript_line_pattern():
    formatted = format_timestamped_transcript_line("hello world")
    assert re.match(r"^\[\d{2}:\d{2}:\d{2}\] hello world$", formatted)


def test_resolve_theme_name_dark():
    assert resolve_theme_name("Dark") == "Dark"


def test_resolve_theme_name_invalid():
    assert resolve_theme_name("InvalidTheme") == "Light"


def test_parse_speaker_aliases_accepts_equal_and_colon():
    raw = "0=Interviewer\n1: Candidate\n# ignored\ninvalid"
    assert parse_speaker_aliases(raw) == {"0": "Interviewer", "1": "Candidate"}


def test_format_speaker_aliases_renders_lines():
    aliases = {"0": "Interviewer", "1": "Candidate"}
    formatted = format_speaker_aliases(aliases)
    assert "0=Interviewer" in formatted
    assert "1=Candidate" in formatted


def test_pick_latest_audio_recording_returns_latest_wav(tmp_path):
    recordings = tmp_path / "recordings"
    recordings.mkdir(parents=True)

    older = recordings / "20260410-100000-assist.wav"
    latest = recordings / "20260410-100500-assist.wav"
    ignored = recordings / "20260410-100700-assist.txt"
    older.write_bytes(b"old")
    latest.write_bytes(b"new")
    ignored.write_text("x", encoding="utf-8")

    assert pick_latest_audio_recording(recordings) == latest


def test_pick_latest_audio_recording_returns_none_when_no_wav(tmp_path):
    recordings = tmp_path / "recordings"
    recordings.mkdir(parents=True)
    (recordings / "note.txt").write_text("x", encoding="utf-8")

    assert pick_latest_audio_recording(recordings) is None


def test_format_millis_to_mmss_formats_values():
    assert format_millis_to_mmss(0) == "00:00"
    assert format_millis_to_mmss(1000) == "00:01"
    assert format_millis_to_mmss(61000) == "01:01"

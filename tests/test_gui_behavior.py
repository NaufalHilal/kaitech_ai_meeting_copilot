import re
import sys
from pathlib import Path

from PyQt5.QtWidgets import QApplication

import gui
from gui import App


_QAPP = None


def _ensure_qapp():
    global _QAPP
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    _QAPP = app
    return app


def test_clear_logs_clears_transcript_and_ai():
    _ensure_qapp()
    widget = App()
    widget.transcript.setPlainText("hello")
    widget.ai.setPlainText("ai text")
    widget.clear_logs()
    assert widget.transcript.toPlainText() == ""
    assert widget.ai.toPlainText() == ""
    widget.close()


def test_update_transcript_adds_timestamp_prefix():
    _ensure_qapp()
    widget = App()
    widget.update_transcript("hello world")
    content = widget.transcript.toPlainText().strip()
    assert re.match(r"^\[\d{2}:\d{2}:\d{2}\] hello world$", content)
    widget.close()


def test_start_stop_assist_updates_assist_status_text():
    _ensure_qapp()
    widget = App()
    assert widget.assist_btn.text() == "Start Record"
    widget.start_stop_assist()
    assert widget.assist_btn.text() == "Stop Record"
    assert "Assist: Listening" in widget.assist_status.text()
    widget.start_stop_assist()
    assert widget.assist_btn.text() == "Start Record"
    assert "Assist: Idle" in widget.assist_status.text()
    widget.close()


def test_start_stop_assist_invokes_callback_with_expected_flags():
    _ensure_qapp()
    widget = App()
    seen = []
    widget.assist_callback = lambda state: seen.append(state)
    widget.start_stop_assist()
    widget.start_stop_assist()
    assert seen == [True, False]
    widget.close()


def test_set_input_devices_populates_assist_options():
    _ensure_qapp()
    widget = App()
    devices = [
        {"value": "default", "label": "Default System Input"},
        {"value": "7", "label": "Microphone (index 7)"},
    ]
    widget.set_input_devices(devices)
    assert widget.assist_input_dropdown.count() == 2
    assert widget.assist_input_dropdown.itemData(0) == "default"
    widget.close()


def test_assist_input_dropdown_changes_call_callback():
    _ensure_qapp()
    widget = App()
    devices = [
        {"value": "default", "label": "Default System Input"},
        {"value": "5", "label": "Mic 5"},
    ]
    widget.set_input_devices(devices)
    seen = []
    widget.assist_input_callback = lambda value: seen.append(value)

    widget.assist_input_dropdown.setCurrentIndex(1)

    assert seen[-1] == "5"
    widget.close()


def test_load_behavior_for_scope_renders_form_fields():
    _ensure_qapp()
    widget = App()

    def loader(scope):
        assert scope == "session"
        return {
            "openai": {
                "assist_system_prompt": "assist prompt",
                "meeting_context": {"topic": "Integrasi API", "company": "ACME"},
            },
            "deepgram": {
                "speaker_aliases": {"0": "Interviewer", "1": "Candidate"},
            },
        }

    widget.behavior_load_callback = loader
    widget.load_behavior_for_scope("session")
    assert widget.assist_prompt_edit.toPlainText() == "assist prompt"
    assert widget.current_meeting_context["topic"] == "Integrasi API"
    assert widget.current_meeting_context["company"] == "ACME"
    assert "0=Interviewer" in widget.speaker_aliases_edit.toPlainText()
    assert "1=Candidate" in widget.speaker_aliases_edit.toPlainText()
    widget.close()


def test_apply_behavior_scope_calls_callback_with_payload():
    _ensure_qapp()
    widget = App()
    seen = {}

    def apply_cb(scope, payload):
        seen["scope"] = scope
        seen["payload"] = payload

    widget.behavior_apply_callback = apply_cb
    widget.behavior_scope_dropdown.setCurrentText("session")
    widget.assist_prompt_edit.setPlainText("p1")
    widget.current_meeting_context = {"topic": "Onboarding infra"}
    widget.speaker_aliases_edit.setPlainText("0=Interviewer\n1=Candidate")
    widget.apply_behavior_scope()

    assert seen["scope"] == "session"
    assert seen["payload"]["openai"]["assist_system_prompt"] == "p1"
    assert seen["payload"]["openai"]["meeting_context"] == {"topic": "Onboarding infra"}
    assert seen["payload"]["deepgram"]["speaker_aliases"] == {
        "0": "Interviewer",
        "1": "Candidate",
    }
    widget.close()


def test_top_save_button_saves_transcript_only():
    _ensure_qapp()
    widget = App()
    seen = {}

    def transcript_cb(text):
        seen["text"] = text
        return True, "transcript-saved"

    widget.transcript_save_edit_callback = transcript_cb
    widget.summary_save_edit_callback = lambda _text: (True, "summary-saved")
    widget.transcript.setPlainText("[10:11:12] Interviewer: dari top save")
    widget.summary.setPlainText("Summary lewat top save")
    widget.tabs.setCurrentIndex(2)
    widget.top_save_btn.click()

    assert seen["text"] == "[10:11:12] Interviewer: dari top save"
    assert widget.assist_status.text() == "transcript-saved"
    widget.close()


def test_speaker_alias_editor_is_above_assist_prompt_editor():
    _ensure_qapp()
    widget = App()
    speaker_alias_idx = widget.behavior_panel_layout.indexOf(widget.speaker_aliases_section)
    prompt_idx = widget.behavior_panel_layout.indexOf(widget.assist_prompt_section)
    assert speaker_alias_idx >= 0
    assert prompt_idx >= 0
    assert speaker_alias_idx < prompt_idx
    widget.close()


def test_top_pdf_button_exports_transcript_pdf():
    _ensure_qapp()
    widget = App()
    seen = {}

    def pdf_cb(text):
        seen["text"] = text
        return True, Path("x-edited.pdf"), ""

    widget.transcript_pdf_export_callback = pdf_cb
    widget.summary_pdf_export_callback = lambda _text: (True, Path("summary-edited.pdf"), "")
    widget.transcript.setPlainText("[10:00:00] Interviewer: pdf top")
    widget.tabs.setCurrentIndex(2)
    widget.top_pdf_btn.click()

    assert seen["text"] == "[10:00:00] Interviewer: pdf top"
    assert "PDF saved" in widget.assist_status.text()
    widget.close()


def test_apply_behavior_scope_session_triggers_alias_reapply_callback_when_alias_changed():
    _ensure_qapp()
    widget = App()
    seen = {"called": 0}

    def apply_cb(_scope, _payload):
        seen["apply"] = True

    def alias_cb():
        seen["called"] += 1

    widget.behavior_load_callback = lambda _scope: {
        "deepgram": {"speaker_aliases": {"0": "Interviewer"}}
    }
    widget.behavior_apply_callback = apply_cb
    widget.alias_reapply_callback = alias_cb
    widget.behavior_scope_dropdown.setCurrentText("session")
    widget.speaker_aliases_edit.setPlainText("0=Moderator")
    widget.apply_behavior_scope()

    assert seen["apply"] is True
    assert seen["called"] == 1
    widget.close()


def test_apply_behavior_scope_session_skips_alias_reapply_when_alias_unchanged():
    _ensure_qapp()
    widget = App()
    seen = {"called": 0}

    widget.behavior_load_callback = lambda _scope: {
        "deepgram": {"speaker_aliases": {"0": "Interviewer"}}
    }
    widget.behavior_apply_callback = lambda _scope, _payload: None
    widget.alias_reapply_callback = lambda: seen.__setitem__("called", seen["called"] + 1)
    widget.behavior_scope_dropdown.setCurrentText("session")
    widget.speaker_aliases_edit.setPlainText("0=Interviewer")
    widget.apply_behavior_scope()

    assert seen["called"] == 0
    widget.close()


def test_update_mom_sets_mom_viewer_text():
    _ensure_qapp()
    widget = App()
    widget.update_mom("MOM final")
    assert widget.mom.toPlainText() == "MOM final"
    widget.close()


def test_update_summary_sets_summary_viewer_text():
    _ensure_qapp()
    widget = App()
    widget.update_summary("Summary final")
    assert widget.summary.toPlainText() == "Summary final"
    widget.close()


def test_transcript_save_edit_button_calls_callback_with_editor_text():
    _ensure_qapp()
    widget = App()
    seen = {}

    def save_cb(text):
        seen["text"] = text
        return True, "saved"

    widget.transcript_save_edit_callback = save_cb
    widget.transcript.setPlainText("[10:00:00] Interviewer: Halo")
    widget.transcript_save_edit_btn.click()

    assert seen["text"] == "[10:00:00] Interviewer: Halo"
    assert widget.assist_status.text() == "saved"
    widget.close()


def test_mom_save_edit_button_calls_callback_with_editor_text():
    _ensure_qapp()
    widget = App()
    seen = {}

    def save_cb(text):
        seen["text"] = text
        return True, "mom-saved"

    widget.mom_save_edit_callback = save_cb
    widget.mom.setPlainText("MOM final")
    widget.mom_save_edit_btn.click()

    assert seen["text"] == "MOM final"
    assert widget.assist_status.text() == "mom-saved"
    widget.close()


def test_transcript_save_edit_empty_text_shows_warning_status():
    _ensure_qapp()
    widget = App()

    def save_cb(_text):
        return True, ""

    widget.transcript_save_edit_callback = save_cb
    widget.transcript.setPlainText("")
    widget.transcript_save_edit_btn.click()

    assert widget.assist_status.text() == "Assist: Transcript saved (empty content)"
    widget.close()


def test_summary_save_pdf_button_exports_pdf_for_current_tab(tmp_path):
    _ensure_qapp()
    widget = App()
    export_path = tmp_path / "summaries" / "summary-edited.pdf"

    def pdf_cb(text):
        assert text == "Summary final"
        return True, export_path, ""

    widget.summary_pdf_export_callback = pdf_cb
    widget.summary.setPlainText("Summary final")
    widget.summary_save_pdf_btn.click()

    assert export_path.exists()
    assert export_path.stat().st_size > 0
    assert widget.assist_status.text() == f"Assist: PDF saved ({export_path.name})"
    widget.close()


def test_set_transcript_content_replaces_editor_text():
    _ensure_qapp()
    widget = App()
    widget.transcript.setPlainText("before")
    widget.set_transcript_content("[10:00:00] Interviewer: Halo")
    assert widget.transcript.toPlainText() == "[10:00:00] Interviewer: Halo"
    widget.close()


def test_idle_status_does_not_auto_load_recording(monkeypatch):
    _ensure_qapp()
    widget = App()
    called = {"count": 0}

    def fake_load_latest():
        called["count"] += 1

    monkeypatch.setattr(widget, "load_latest_recording", fake_load_latest)
    monkeypatch.setattr(
        gui.QTimer,
        "singleShot",
        staticmethod(lambda _ms, fn: fn()),
    )

    widget.update_assist_status("Assist: Idle")

    assert called["count"] == 0
    widget.close()


def test_playback_starts_empty_on_first_open():
    _ensure_qapp()
    widget = App()
    assert widget.current_audio_path is None
    assert widget.audio_file_label.text() == "-"
    widget.close()

import sys

from PyQt5.QtWidgets import QApplication

from gui import App


_QAPP = None


def _ensure_qapp():
    global _QAPP
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    _QAPP = app
    return app


def test_app_exposes_theme_dropdown():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "theme_dropdown")
    widget.close()


def test_app_tab_order_includes_summary_after_mom():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "tabs")
    assert widget.tabs.count() == 4
    assert widget.tabs.tabText(0) == "Main"
    assert widget.tabs.tabText(1) == "MOM"
    assert widget.tabs.tabText(2) == "Summary"
    assert widget.tabs.tabText(3) == "Settings"
    widget.close()


def test_app_exposes_assist_button():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "assist_btn")
    widget.close()


def test_app_exposes_assist_device_dropdown():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "assist_input_dropdown")
    assert hasattr(widget, "refresh_devices_btn")
    widget.close()


def test_app_exposes_behavior_edit_controls():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "behavior_scope_dropdown")
    assert hasattr(widget, "assist_prompt_edit")
    assert hasattr(widget, "pre_meeting_form_btn")
    assert hasattr(widget, "assist_prompt_toggle_btn")
    assert hasattr(widget, "speaker_aliases_edit")
    widget.close()


def test_app_exposes_save_edit_and_pdf_controls_per_tab():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "transcript_save_edit_btn")
    assert hasattr(widget, "transcript_save_pdf_btn")
    assert hasattr(widget, "mom_save_edit_btn")
    assert hasattr(widget, "mom_save_pdf_btn")
    assert hasattr(widget, "summary_save_edit_btn")
    assert hasattr(widget, "summary_save_pdf_btn")
    assert widget.mom_save_edit_btn.text() == "Save Edit"
    assert widget.summary_save_edit_btn.text() == "Save Edit"
    assert widget.transcript_save_pdf_btn.text() == " Upload"
    assert widget.mom_save_pdf_btn.text() == " Upload"
    assert widget.summary_save_pdf_btn.text() == " Upload"
    widget.close()

def test_transcript_mom_and_summary_are_editable():
    _ensure_qapp()
    widget = App()
    assert widget.transcript.isReadOnly() is False
    assert widget.mom.isReadOnly() is False
    assert widget.summary.isReadOnly() is False
    widget.close()


def test_app_exposes_top_save_controls_next_to_clear():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "top_save_btn")
    assert hasattr(widget, "top_pdf_btn")
    assert widget.top_save_btn.text() == "Save"
    assert widget.top_pdf_btn.text() == " Upload"
    widget.close()


def test_ai_widget_is_read_only():
    _ensure_qapp()
    widget = App()
    assert widget.ai.isReadOnly() is True
    widget.close()


def test_app_exposes_single_playback_controls():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "play_pause_audio_btn")
    assert hasattr(widget, "audio_seek_slider")
    assert hasattr(widget, "audio_file_label")
    assert not hasattr(widget, "transcript_play_pause_audio_btn")
    assert not hasattr(widget, "ai_play_pause_audio_btn")
    widget.close()

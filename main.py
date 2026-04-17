import sys

from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QIcon

from audio_to_text import (
    apply_behavior_config,
    apply_global_to_session_behavior,
    get_behavior_config,
    list_input_devices,
    prepare_active_mom_pdf_export,
    prepare_active_summary_pdf_export,
    prepare_active_transcript_pdf_export,
    request_reapply_speaker_aliases_to_active_session,
    reload_global_behavior_config,
    request_assist_state,
    request_assist_input_device,
    save_active_mom_edit,
    save_active_summary_edit,
    save_active_transcript_edit,
    save_global_behavior_config,
    wait_runtime_thread,
)
from gui import App, LoginDialog


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon("kaitechio_logo.jpg"))
    
    # Show Login Dialog first
    login = LoginDialog()
    if login.exec_() != LoginDialog.Accepted:
        sys.exit(0)

    window = App()
    window.access_token = getattr(login, "access_token", None)
    window.refresh_token = getattr(login, "refresh_token", None)
    window.user_data = getattr(login, "user_data", None)
    window.assist_callback = request_assist_state
    window.assist_input_callback = request_assist_input_device
    window.refresh_devices_callback = list_input_devices
    window.set_input_devices(list_input_devices())
    window.behavior_load_callback = get_behavior_config
    window.behavior_apply_callback = apply_behavior_config
    window.behavior_save_global_callback = save_global_behavior_config
    window.behavior_reload_global_callback = reload_global_behavior_config
    window.behavior_apply_global_to_session_callback = apply_global_to_session_behavior
    window.alias_reapply_callback = request_reapply_speaker_aliases_to_active_session
    window.transcript_save_edit_callback = save_active_transcript_edit
    window.transcript_pdf_export_callback = prepare_active_transcript_pdf_export
    window.mom_save_edit_callback = save_active_mom_edit
    window.mom_pdf_export_callback = prepare_active_mom_pdf_export
    window.summary_save_edit_callback = save_active_summary_edit
    window.summary_pdf_export_callback = prepare_active_summary_pdf_export
    window.load_behavior_for_scope("session")
    app.aboutToQuit.connect(_shutdown_runtime)
    window.showMaximized()
    window.fetch_user_profile()
    sys.exit(app.exec_())


def _shutdown_runtime():
    request_assist_state(False, auto_start_runtime=False)
    wait_runtime_thread(timeout_sec=5.0)


if __name__ == "__main__":
    main()

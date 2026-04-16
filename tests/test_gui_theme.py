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


def test_apply_theme_invalid_falls_back_to_light():
    _ensure_qapp()
    widget = App()
    widget.apply_theme("InvalidTheme")
    assert widget.current_theme == "Light"
    assert widget.theme_dropdown.currentText() == "Light"
    widget.close()


def test_apply_theme_dark_updates_dropdown_and_state():
    _ensure_qapp()
    widget = App()
    widget.apply_theme("Dark")
    assert widget.current_theme == "Dark"
    assert widget.theme_dropdown.currentText() == "Dark"
    widget.close()


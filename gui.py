import sys
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import QObject, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QTabWidget,
    QStyle,
)

try:
    from PyQt5.QtMultimedia import QMediaContent, QMediaPlayer
except Exception:
    QMediaContent = None
    QMediaPlayer = None

try:
    from PyQt5.QtGui import QTextDocument, QIcon
    from PyQt5.QtPrintSupport import QPrinter
except Exception:
    QTextDocument = None
    QPrinter = None
    QIcon = None


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Login - Audio To Text AI")
        if QIcon:
            self.setWindowIcon(QIcon("kaitechio_logo.jpg"))
        self.setFixedWidth(350)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(30, 30, 30, 30)

        # Add Logo image at top
        from PyQt5.QtGui import QPixmap
        logo_label = QLabel()
        logo_pixmap = QPixmap("kaitechio_logo.jpg")
        if not logo_pixmap.isNull():
            logo_label.setPixmap(logo_pixmap.scaled(100, 100, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            logo_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(logo_label)

        title = QLabel("Silakan Login")
        title.setStyleSheet("font-size: 18px; font-weight: bold; margin-bottom: 10px;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        form_layout = QFormLayout()
        self.email_edit = QLineEdit()
        self.email_edit.setPlaceholderText("Email")
        form_layout.addRow("Email:", self.email_edit)

        self.password_edit = QLineEdit()
        self.password_edit.setPlaceholderText("Password")
        self.password_edit.setEchoMode(QLineEdit.Password)
        form_layout.addRow("Password:", self.password_edit)
        layout.addLayout(form_layout)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: red; font-size: 11px;")
        layout.addWidget(self.error_label)

        self.login_btn = QPushButton("Login")
        self.login_btn.setFixedHeight(40)
        self.login_btn.clicked.connect(self.handle_login)
        layout.addWidget(self.login_btn)

    def handle_login(self):
        import requests
        email = self.email_edit.text().strip()
        # Password should NOT be stripped, as spaces can be part of a password
        password = self.password_edit.text()

        if not email or not password:
            self.error_label.setText("Email dan Password wajib diisi.")
            return

        self.login_btn.setEnabled(False)
        self.login_btn.setText("Logging in...")
        # Ensure UI updates to show "Logging in..."
        from PyQt5.QtWidgets import QApplication
        QApplication.processEvents()

        try:
            url = "https://apicore.kaitech-dev.my.id/api/v1/desktop/v1/auth/login"
            payload = {"email": email, "password": password}
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
            
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            
            # Debug log (internal)
            print(f"Login attempt for {email} - Status: {response.status_code}")
            
            # Accept both 200 (OK) and 201 (Created) as successful login
            if response.status_code in [200, 201]:
                data = response.json()
                self.access_token = data.get("accessToken")
                self.refresh_token = data.get("refreshToken")
                self.user_data = data.get("user")
                self.accept()
            else:
                try:
                    res_json = response.json()
                    # Ambil pesan error dari API jika ada
                    error_msg = res_json.get("message", "Email atau password salah.")
                except:
                    error_msg = f"Error Server ({response.status_code}). Silakan coba lagi."
                self.error_label.setText(error_msg)
        except Exception as e:
            self.error_label.setText(f"Koneksi gagal: {str(e)}")
        finally:
            self.login_btn.setEnabled(True)
            self.login_btn.setText("Login")


class PreMeetingFormDialog(QDialog):
    def __init__(self, parent=None, initial_data=None):
        super().__init__(parent)
        self.setWindowTitle("Pre Meeting Form")
        self.setMinimumWidth(400)
        self._build_ui()
        if initial_data:
            self.set_data(initial_data)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        form_layout = QFormLayout()

        self.company_edit = QLineEdit()
        self.company_edit.setPlaceholderText("Contoh: PT Contoh")
        form_layout.addRow("Perusahaan:", self.company_edit)

        self.location_edit = QLineEdit()
        self.location_edit.setPlaceholderText("Contoh: Ruang Meeting A / Google Meet")
        form_layout.addRow("Tempat meeting:", self.location_edit)

        self.topic_edit = QLineEdit()
        self.topic_edit.setPlaceholderText("Contoh: Implementasi SOC")
        form_layout.addRow("Topik meeting:", self.topic_edit)

        self.speakers_edit = QTextEdit()
        self.speakers_edit.setPlaceholderText("Contoh:\nBudi: Senior Backend Engineer\nAni: Project Manager")
        self.speakers_edit.setFixedHeight(100)
        form_layout.addRow("Speaker with role:", self.speakers_edit)

        layout.addLayout(form_layout)

        buttons_layout = QHBoxLayout()
        self.save_btn = QPushButton("Save")
        self.save_btn.clicked.connect(self.accept)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        buttons_layout.addStretch()
        buttons_layout.addWidget(self.cancel_btn)
        buttons_layout.addWidget(self.save_btn)
        layout.addLayout(buttons_layout)

    def get_data(self) -> dict:
        return {
            "company": self.company_edit.text().strip(),
            "location": self.location_edit.text().strip(),
            "topic": self.topic_edit.text().strip(),
            "speakers": self.speakers_edit.toPlainText().strip(),
        }

    def set_data(self, data: dict):
        if not isinstance(data, dict):
            return
        self.company_edit.setText(data.get("company", ""))
        self.location_edit.setText(data.get("location", ""))
        self.topic_edit.setText(data.get("topic", ""))
        self.speakers_edit.setPlainText(data.get("speakers", ""))


class SignalBridge(QObject):
    transcript_signal = pyqtSignal(str)
    transcript_replace_signal = pyqtSignal(str)
    ai_signal = pyqtSignal(str)
    meeting_status_signal = pyqtSignal(str)
    assist_status_signal = pyqtSignal(str)
    mom_signal = pyqtSignal(str)
    summary_signal = pyqtSignal(str)
    assist_recording_ready_signal = pyqtSignal(str)


bridge = SignalBridge()


THEMES = {
    "Light": {
        "bg_app": "#f8fafc",
        "bg_card": "#ffffff",
        "border": "#e2e8f0",
        "text_primary": "#0f172a",
        "accent": "#290C5D",
        "accent_hover": "#1a083d",
        "input_bg": "#f1f5f9",
    },
    "Dark": {
        "bg_app": "#0f172a",
        "bg_card": "#111827",
        "border": "#1f2937",
        "text_primary": "#f8fafc",
        "accent": "#FF5A5A",
        "accent_hover": "#e64545",
        "input_bg": "#111827",
    },
}


def resolve_theme_name(theme_name: str) -> str:
    return "Dark" if theme_name == "Dark" else "Light"


def format_timestamped_transcript_line(text: str) -> str:
    timestamp = datetime.now().strftime("%H:%M:%S")
    return f"[{timestamp}] {text}"


def pick_latest_audio_recording(recordings_dir: Path) -> Path | None:
    if not recordings_dir.exists():
        return None
    wav_files = [path for path in recordings_dir.glob("*.wav") if path.is_file()]
    if not wav_files:
        return None
    return sorted(wav_files, key=lambda path: path.name)[-1]


def format_millis_to_mmss(milliseconds: int) -> str:
    safe_ms = max(0, int(milliseconds or 0))
    total_seconds = safe_ms // 1000
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes:02d}:{seconds:02d}"


def parse_speaker_aliases(raw_text: str) -> dict:
    aliases = {}
    for line in (raw_text or "").splitlines():
        row = line.strip()
        if not row or row.startswith("#"):
            continue
        if "=" in row:
            label, name = row.split("=", 1)
        elif ":" in row:
            label, name = row.split(":", 1)
        else:
            continue
        clean_label = label.strip()
        clean_name = name.strip()
        if clean_label and clean_name:
            aliases[clean_label] = clean_name
    return aliases


def format_speaker_aliases(aliases: dict) -> str:
    if not isinstance(aliases, dict):
        return ""
    lines = []
    for label, name in aliases.items():
        clean_label = str(label).strip()
        clean_name = str(name).strip()
        if clean_label and clean_name:
            lines.append(f"{clean_label}={clean_name}")
    return "\n".join(lines)


def build_stylesheet(theme_tokens: dict) -> str:
    return f"""
        QWidget {{
            background-color: {theme_tokens['bg_app']};
            color: {theme_tokens['text_primary']};
        }}
        QFrame {{
            background-color: {theme_tokens['bg_card']};
            border: 1px solid {theme_tokens['border']};
            border-radius: 8px;
        }}
        QLabel {{
            color: {theme_tokens['text_primary']};
        }}
        QPushButton {{
            background-color: {theme_tokens['accent']};
            color: #ffffff;
            border: none;
            border-radius: 6px;
            padding: 6px 12px;
        }}
        QPushButton:hover {{
            background-color: {theme_tokens['accent_hover']};
        }}
        QTextEdit, QComboBox {{
            background-color: {theme_tokens['input_bg']};
            border: 1px solid {theme_tokens['border']};
            color: {theme_tokens['text_primary']};
            padding: 6px;
        }}
        QTabWidget::pane {{
            border: 1px solid {theme_tokens['border']};
            background-color: {theme_tokens['bg_app']};
        }}
        QTabBar::tab {{
            background-color: {theme_tokens['bg_card']};
            color: {theme_tokens['text_primary']};
            padding: 8px 16px;
            border: 1px solid {theme_tokens['border']};
            border-bottom: none;
            border-top-left-radius: 4px;
            border-top-right-radius: 4px;
            margin-right: 2px;
        }}
        QTabBar::tab:selected {{
            background-color: {theme_tokens['accent']};
            color: #ffffff;
        }}
        QGroupBox {{
            border: 1px solid {theme_tokens['border']};
            border-radius: 6px;
            margin-top: 12px;
            padding-top: 10px;
            font-weight: bold;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            subcontrol-position: top left;
            left: 10px;
            padding: 0 3px;
            color: {theme_tokens['accent']};
        }}
    """


class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kaitech Meeting Copilot")
        if QIcon:
            self.setWindowIcon(QIcon("kaitechio_logo.jpg"))
        self.current_theme = "Light"


        self.assist_callback = None
        self.assist_input_callback = None
        self.refresh_devices_callback = None
        self.behavior_load_callback = None
        self.behavior_apply_callback = None
        self.behavior_save_global_callback = None
        self.behavior_reload_global_callback = None
        self.behavior_apply_global_to_session_callback = None
        self.alias_reapply_callback = None
        self.transcript_save_edit_callback = None
        self.transcript_pdf_export_callback = None
        self.mom_save_edit_callback = None
        self.mom_pdf_export_callback = None
        self.summary_save_edit_callback = None
        self.summary_pdf_export_callback = None
        self.audio_player = None
        self.current_audio_path = None
        self.audio_duration_ms = 0
        self.audio_control_sets = []
        self.current_meeting_context = {}

        self.build_ui()
        self._init_audio_player()
        self.apply_theme(self.current_theme)

        bridge.transcript_signal.connect(self.update_transcript)
        bridge.transcript_replace_signal.connect(self.set_transcript_content)
        bridge.ai_signal.connect(self.update_ai)
        bridge.meeting_status_signal.connect(self.update_meeting_status)
        bridge.assist_status_signal.connect(self.update_assist_status)
        bridge.mom_signal.connect(self.update_mom)
        bridge.summary_signal.connect(self.update_summary)
        bridge.assist_recording_ready_signal.connect(self.on_assist_recording_ready)
        self.setup_refresh_timer()

    def setup_refresh_timer(self):
        from PyQt5.QtCore import QTimer
        self.refresh_timer = QTimer(self)
        # Refresh setiap 45 menit (45 * 60 * 1000 ms)
        self.refresh_timer.timeout.connect(self.refresh_access_token)
        self.refresh_timer.start(45 * 60 * 1000)

    def refresh_access_token(self):
        if not hasattr(self, "refresh_token") or not self.refresh_token:
            return

        import requests
        url = "https://apicore.kaitech-dev.my.id/api/v1/desktop/v1/auth/refresh"
        payload = {"refreshToken": self.refresh_token}
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            print(f"Token refresh attempt - Status: {response.status_code}")
            if response.status_code in [200, 201]:
                data = response.json()
                self.access_token = data.get("accessToken")
                # Jika API mengembalikan refresh token baru, update juga
                if data.get("refreshToken"):
                    self.refresh_token = data.get("refreshToken")
            else:
                print(f"Failed to refresh token: {response.status_code}")
        except Exception as e:
            print(f"Error during token refresh: {str(e)}")

    def fetch_user_profile(self):
        if not hasattr(self, "access_token") or not self.access_token:
            return

        import requests
        url = "https://apicore.kaitech-dev.my.id/api/v1/desktop/v1/auth/me"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        
        try:
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code == 200:
                data = response.json()
                name = data.get("name", "Unknown")
                email = data.get("email", "-")
                if hasattr(self, "user_info_label"):
                    self.user_info_label.setText(f"Name: {name}\nEmail: {email}")
        except Exception as e:
            print(f"Error fetching profile: {e}")

    def handle_logout(self):
        confirm = QMessageBox.question(self, "Logout", "Apakah Anda yakin ingin logout?", 
                                     QMessageBox.Yes | QMessageBox.No)
        if confirm != QMessageBox.Yes:
            return

        import requests
        url = "https://apicore.kaitech-dev.my.id/api/v1/desktop/v1/auth/logout"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        
        try:
            # Tetap logout di lokal meskipun API gagal (best effort)
            requests.post(url, headers=headers, timeout=10)
        except:
            pass

        if hasattr(self, 'refresh_timer'):
            self.refresh_timer.stop()
        
        self.access_token = None
        self.refresh_token = None
        QMessageBox.information(self, "Logout", "Logout berhasil. Aplikasi akan ditutup.")
        self.close()

    def handle_audio_upload(self):
        if not hasattr(self, "current_audio_path") or not self.current_audio_path:
            QMessageBox.warning(self, "Upload", "Pilih file audio terlebih dahulu.")
            return

        import requests
        import json
        from pathlib import Path

        file_path = Path(self.current_audio_path)
        url = "https://apicore.kaitech-dev.my.id/api/v1/desktop/v1/mom/uploads"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        
        # Summary dari tab summary (jika ada)
        summary_text_widget = getattr(self, "summary", None)
        provided_summary = summary_text_widget.toPlainText().strip() if summary_text_widget else ""
        
        payload = {
            "title": file_path.name,
            "offlineClientId": file_path.stem,
            "providedSummary": provided_summary
        }
        
        try:
            self.upload_cloud_btn.setEnabled(False)
            self.upload_cloud_btn.setText("Uploading...")
            # Ensure UI updates to show "Uploading..."
            from PyQt5.QtWidgets import QApplication
            QApplication.processEvents()

            with open(file_path, "rb") as f:
                files = {"file": (file_path.name, f, "audio/wav")}
                response = requests.post(url, headers=headers, data=payload, files=files, timeout=30)
                
            # Accept both 200 and 201 as successful upload
            if response.status_code in [200, 201]:
                data = response.json()
                job_id = data.get("id")
                QMessageBox.information(self, "Upload", f"Upload berhasil. ID: {job_id}. Memulai polling status...")
                self.start_polling_status(job_id)
            else:
                self.upload_cloud_btn.setEnabled(True)
                self.upload_cloud_btn.setText("Upload to Cloud")
                QMessageBox.critical(self, "Upload Gagal", f"Error: {response.status_code}\n{response.text}")
        except Exception as e:
            self.upload_cloud_btn.setEnabled(True)
            self.upload_cloud_btn.setText("Upload to Cloud")
            QMessageBox.critical(self, "Upload Gagal", f"Koneksi error: {str(e)}")

    def start_polling_status(self, job_id):
        from PyQt5.QtCore import QTimer
        self.polling_timer = QTimer(self)
        self.polling_timer.timeout.connect(lambda: self.check_upload_status(job_id))
        self.polling_timer.start(5000) # Cek setiap 5 detik
        self.upload_cloud_btn.setText("Processing...")
        self.upload_cloud_btn.setEnabled(False)

    def check_upload_status(self, job_id):
        import requests
        url = f"https://apicore.kaitech-dev.my.id/api/v1/desktop/v1/mom/jobs/{job_id}"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        
        try:
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code == 200:
                data = response.json()
                status = data.get("status")
                print(f"Polling job {job_id} - Status: {status}")
                
                if status == "COMPLETED":
                    if hasattr(self, "polling_timer"):
                        self.polling_timer.stop()
                    self.upload_cloud_btn.setText("Upload to Cloud")
                    self.upload_cloud_btn.setEnabled(True)
                    QMessageBox.information(self, "Status MoM", "Proses transkripsi selesai!")
                elif status == "FAILED":
                    if hasattr(self, "polling_timer"):
                        self.polling_timer.stop()
                    self.upload_cloud_btn.setText("Upload to Cloud")
                    self.upload_cloud_btn.setEnabled(True)
                    error_msg = data.get("errorMessage", "Unknown error")
                    QMessageBox.critical(self, "Status MoM Gagal", f"Proses gagal: {error_msg}")
            else:
                print(f"Polling error: {response.status_code}")
        except Exception as e:
            print(f"Polling connection error: {e}")

    def _build_profile_tab(self):
        tab = QWidget()
        tab_layout = QVBoxLayout(tab)
        
        account_section = QGroupBox("Account Information")
        account_layout = QVBoxLayout(account_section)
        
        self.user_info_label = QLabel("Loading profile...")
        account_layout.addWidget(self.user_info_label)
        
        logout_btn = QPushButton("Logout")
        logout_btn.setMaximumWidth(200) # Max width 200px
        logout_btn.setStyleSheet("background-color: #ff4d4d; color: white; font-weight: bold;")
        logout_btn.clicked.connect(self.handle_logout)
        account_layout.addWidget(logout_btn)
        
        tab_layout.addWidget(account_section)
        tab_layout.addStretch()
        return tab

    def build_ui(self):
        layout = QVBoxLayout()
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_main_tab(), "Main")
        self.tabs.addTab(self._build_mom_tab(), "MOM")
        self.tabs.addTab(self._build_summary_tab(), "Summary")
        self.tabs.addTab(self._build_settings_tab(), "Settings")
        self.tabs.addTab(self._build_profile_tab(), "Profile")
        
        # Sembunyikan tab Profile dari deretan tab utama agar tidak double
        profile_tab_index = self.tabs.count() - 1
        self.tabs.tabBar().setTabVisible(profile_tab_index, False)
        
        # Pojok kanan (Profile icon)
        from PyQt5.QtWidgets import QToolButton
        profile_btn = QToolButton()
        profile_btn.setText("👤 Profile")
        profile_btn.setToolTip("Go to Profile")
        profile_btn.clicked.connect(lambda: self.tabs.setCurrentIndex(profile_tab_index))
        self.tabs.setCornerWidget(profile_btn, Qt.TopRightCorner)

        layout.addWidget(self.tabs)
        self.setLayout(layout)

    def _build_main_tab(self):
        tab = QWidget()
        tab_layout = QVBoxLayout(tab)

        status_layout = QHBoxLayout()
        self.meeting_status = QLabel("Meeting: Idle")
        self.assist_status = QLabel("Assist: Idle")
        status_layout.addWidget(self.meeting_status)
        status_layout.addWidget(self.assist_status)
        status_layout.addStretch()
        tab_layout.addLayout(status_layout)

        controls_layout = QHBoxLayout()
        self.assist_btn = QPushButton("Start Record")
        self.assist_btn.clicked.connect(self.start_stop_assist)
        controls_layout.addWidget(self.assist_btn)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.clicked.connect(self.clear_logs)
        controls_layout.addWidget(self.clear_btn)

        self.top_save_btn = QPushButton("Save")
        self.top_save_btn.clicked.connect(self.on_active_tab_save)
        controls_layout.addWidget(self.top_save_btn)

        self.top_pdf_btn = QPushButton("PDF")
        # self.top_pdf_btn.setIcon(self.style().standardIcon(QStyle.SP_FileIcon))
        self.top_pdf_btn.setToolTip("PDF")
        self.top_pdf_btn.clicked.connect(self.on_active_tab_save_pdf)
        controls_layout.addWidget(self.top_pdf_btn)
        controls_layout.addStretch()
        tab_layout.addLayout(controls_layout)

        top_panels_layout = QHBoxLayout()
        top_panels_layout.addWidget(self._build_transcript_panel())
        top_panels_layout.addWidget(self._build_ai_panel())
        tab_layout.addLayout(top_panels_layout)
        tab_layout.addWidget(self._build_audio_playback_panel())
        return tab

    def _build_settings_tab(self):
        tab = QWidget()
        tab_layout = QVBoxLayout(tab)

        top_layout = QHBoxLayout()
        top_layout.addWidget(QLabel("Theme:"))
        self.theme_dropdown = QComboBox()
        self.theme_dropdown.addItems(["Light", "Dark"])
        self.theme_dropdown.currentTextChanged.connect(self.apply_theme)
        top_layout.addWidget(self.theme_dropdown)

        top_layout.addSpacing(20)
        self.pre_meeting_form_btn = QPushButton("Pre Meeting Form")
        self.pre_meeting_form_btn.clicked.connect(self.show_pre_meeting_form)
        top_layout.addWidget(self.pre_meeting_form_btn)

        top_layout.addStretch()
        tab_layout.addLayout(top_layout)

        input_device_content = QWidget()
        devices_layout = QHBoxLayout(input_device_content)
        devices_layout.addWidget(QLabel("Device Input:"))
        self.assist_input_dropdown = QComboBox()
        self.assist_input_dropdown.currentIndexChanged.connect(
            self.on_assist_input_changed
        )
        devices_layout.addWidget(self.assist_input_dropdown)

        self.refresh_devices_btn = QPushButton("Refresh Devices")
        self.refresh_devices_btn.setFixedWidth(150)
        self.refresh_devices_btn.clicked.connect(self.refresh_input_devices)
        devices_layout.addWidget(self.refresh_devices_btn)

        input_section = QGroupBox("Input Device Settings")
        input_section_layout = QVBoxLayout(input_section)
        input_section_layout.addWidget(input_device_content)
        tab_layout.addWidget(input_section)

        behavior_section = QGroupBox("Knowledge & Behaviour")
        behavior_section_layout = QVBoxLayout(behavior_section)
        behavior_section_layout.addWidget(self._build_behavior_panel())
        tab_layout.addWidget(behavior_section)
        tab_layout.addStretch()
        return tab

    def _build_mom_tab(self):
        tab = QWidget()
        tab_layout = QVBoxLayout(tab)
        panel = QGroupBox("Minutes of Meeting")
        panel_layout = QVBoxLayout(panel)
        self.mom = QTextEdit()
        self.mom.setPlaceholderText("Hasil Minutes of Meeting otomatis...")
        panel_layout.addWidget(self.mom)
        (
            self.mom_save_edit_btn,
            self.mom_save_pdf_btn,
            _mom_actions_row,
        ) = self._build_editor_actions(
            panel_layout,
            "Save Edit",
            self.on_mom_save_edit,
            self.on_mom_save_pdf,
        )
        tab_layout.addWidget(panel)
        return tab

    def _build_summary_tab(self):
        tab = QWidget()
        tab_layout = QVBoxLayout(tab)
        panel = QGroupBox("Meeting Summary")
        panel_layout = QVBoxLayout(panel)
        self.summary = QTextEdit()
        self.summary.setPlaceholderText("Ringkasan meeting otomatis...")
        panel_layout.addWidget(self.summary)
        (
            self.summary_save_edit_btn,
            self.summary_save_pdf_btn,
            _summary_actions_row,
        ) = self._build_editor_actions(
            panel_layout,
            "Save Edit",
            self.on_summary_save_edit,
            self.on_summary_save_pdf,
        )
        tab_layout.addWidget(panel)
        return tab

    def _build_transcript_panel(self):
        panel = QGroupBox("Transcript")
        panel_layout = QVBoxLayout(panel)
        self.transcript = QTextEdit()
        self.transcript.setPlaceholderText("Transkrip interviewer...")
        panel_layout.addWidget(self.transcript)
        (
            self.transcript_save_edit_btn,
            self.transcript_save_pdf_btn,
            transcript_actions_row,
        ) = self._build_editor_actions(
            panel_layout,
            "Save Edit",
            self.on_transcript_save_edit,
            self.on_transcript_save_pdf,
        )
        self.transcript_save_edit_btn.setVisible(False)
        self.transcript_save_pdf_btn.setVisible(False)
        return panel

    def _build_editor_actions(self, parent_layout, save_label, save_handler, pdf_handler):
        actions_row = QWidget()
        actions_layout = QHBoxLayout(actions_row)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        save_btn = QPushButton(save_label)
        save_btn.clicked.connect(save_handler)
        actions_layout.addWidget(save_btn)

        pdf_btn = QPushButton("PDF")
        # pdf_btn.setIcon(self.style().standardIcon(QStyle.SP_FileIcon))
        pdf_btn.setToolTip("PDF")
        pdf_btn.clicked.connect(pdf_handler)
        actions_layout.addWidget(pdf_btn)
        actions_layout.addStretch()
        parent_layout.addWidget(actions_row)
        return save_btn, pdf_btn, actions_row

    def _build_audio_playback_panel(self):
        panel = QGroupBox("Audio Playback")
        panel_layout = QVBoxLayout(panel)
        file_label = QLabel("-")
        panel_layout.addWidget(file_label)

        controls_layout = QHBoxLayout()
        refresh_btn = QPushButton("Load Latest")
        refresh_btn.clicked.connect(self.load_latest_recording)
        controls_layout.addWidget(refresh_btn)

        play_pause_btn = QPushButton("Play")
        play_pause_btn.clicked.connect(self.toggle_audio_playback)
        play_pause_btn.setEnabled(False)
        controls_layout.addWidget(play_pause_btn)

        stop_btn = QPushButton("Stop")
        stop_btn.clicked.connect(self.stop_audio_playback)
        stop_btn.setEnabled(False)
        controls_layout.addWidget(stop_btn)

        self.upload_cloud_btn = QPushButton("Upload to Cloud")
        self.upload_cloud_btn.clicked.connect(self.handle_audio_upload)
        self.upload_cloud_btn.setEnabled(False) # Aktif saat file di-load
        controls_layout.addWidget(self.upload_cloud_btn)

        controls_layout.addStretch()
        panel_layout.addLayout(controls_layout)

        seek_slider = QSlider(Qt.Horizontal)
        seek_slider.setRange(0, 0)
        seek_slider.sliderMoved.connect(self.seek_audio_playback)
        panel_layout.addWidget(seek_slider)

        time_label = QLabel("00:00 / 00:00")
        panel_layout.addWidget(time_label)

        control_set = {
            "file_label": file_label,
            "refresh_btn": refresh_btn,
            "play_pause_btn": play_pause_btn,
            "stop_btn": stop_btn,
            "seek_slider": seek_slider,
            "time_label": time_label,
        }
        self.audio_control_sets.append(control_set)

        self.audio_file_label = file_label
        self.refresh_audio_btn = refresh_btn
        self.play_pause_audio_btn = play_pause_btn
        self.stop_audio_btn = stop_btn
        self.audio_seek_slider = seek_slider
        self.audio_time_label = time_label

        return panel

    def _init_audio_player(self):
        if QMediaPlayer is None:
            self.audio_file_label.setText("Playback unavailable (QtMultimedia not installed)")
            self._set_audio_controls_enabled(refresh=False, play_pause=False, stop=False)
            return

        self.audio_player = QMediaPlayer(self)
        self.audio_player.durationChanged.connect(self._on_audio_duration_changed)
        self.audio_player.positionChanged.connect(self._on_audio_position_changed)
        self.audio_player.stateChanged.connect(self._on_audio_state_changed)

    def _recordings_dir(self) -> Path:
        return Path(".") / "recordings"

    def load_latest_recording(self):
        latest_path = pick_latest_audio_recording(self._recordings_dir())
        if not latest_path:
            self._reset_audio_state()
            return

        self._load_recording_path(latest_path)

    def toggle_audio_playback(self):
        if not self.audio_player or not self.current_audio_path:
            return
        if self.audio_player.state() == QMediaPlayer.PlayingState:
            self.audio_player.pause()
            return
        self.audio_player.play()

    def stop_audio_playback(self):
        if not self.audio_player:
            return
        self.audio_player.stop()
        self.audio_player.setPosition(0)

    def seek_audio_playback(self, position: int):
        if self.audio_player:
            self.audio_player.setPosition(max(0, int(position)))

    def _on_audio_duration_changed(self, duration: int):
        self.audio_duration_ms = max(0, int(duration or 0))
        for control_set in self.audio_control_sets:
            control_set["seek_slider"].setRange(0, self.audio_duration_ms)
        current_position = self.audio_player.position() if self.audio_player else 0
        self._set_audio_time_text(current_position)

    def _on_audio_position_changed(self, position: int):
        safe_position = max(0, int(position or 0))
        for control_set in self.audio_control_sets:
            control_set["seek_slider"].blockSignals(True)
            control_set["seek_slider"].setValue(safe_position)
            control_set["seek_slider"].blockSignals(False)
        self._set_audio_time_text(safe_position)

    def _on_audio_state_changed(self, state):
        if state == QMediaPlayer.PlayingState:
            self._set_play_pause_text("Pause")
            self._set_audio_controls_enabled(stop=True)
            return
        if state == QMediaPlayer.PausedState:
            self._set_play_pause_text("Play")
            self._set_audio_controls_enabled(stop=True)
            return
        self._set_play_pause_text("Play")
        self._set_audio_controls_enabled(stop=False)

    def _build_ai_panel(self):
        panel = QGroupBox("AI Assistant")
        panel_layout = QVBoxLayout(panel)
        self.ai = QTextEdit()
        self.ai.setPlaceholderText("Saran AI...")
        self.ai.setReadOnly(True)
        panel_layout.addWidget(self.ai)
        return panel

    def _set_audio_time_text(self, position_ms: int):
        text = f"{format_millis_to_mmss(position_ms)} / {format_millis_to_mmss(self.audio_duration_ms)}"
        for control_set in self.audio_control_sets:
            control_set["time_label"].setText(text)

    def _set_play_pause_text(self, text: str):
        for control_set in self.audio_control_sets:
            control_set["play_pause_btn"].setText(text)

    def _set_audio_controls_enabled(self, refresh=None, play_pause=None, stop=None):
        for control_set in self.audio_control_sets:
            if refresh is not None:
                control_set["refresh_btn"].setEnabled(bool(refresh))
            if play_pause is not None:
                control_set["play_pause_btn"].setEnabled(bool(play_pause))
            if stop is not None:
                control_set["stop_btn"].setEnabled(bool(stop))

    def _reset_audio_state(self):
        self.current_audio_path = None
        self.audio_duration_ms = 0
        for control_set in self.audio_control_sets:
            control_set["file_label"].setText("-")
            control_set["seek_slider"].setRange(0, 0)
            control_set["seek_slider"].setValue(0)
        self._set_audio_time_text(0)
        self._set_play_pause_text("Play")
        if self.audio_player:
            self.audio_player.stop()
            self._set_audio_controls_enabled(play_pause=False, stop=False)
        else:
            self._set_audio_controls_enabled(play_pause=False, stop=False)

    def _load_recording_path(self, audio_path: Path):
        if not audio_path or not audio_path.exists():
            self._reset_audio_state()
            return

        self.current_audio_path = audio_path
        if hasattr(self, "upload_cloud_btn"):
            self.upload_cloud_btn.setEnabled(True)
        for control_set in self.audio_control_sets:
            control_set["file_label"].setText(audio_path.name)
            control_set["seek_slider"].setRange(0, 0)
            control_set["seek_slider"].setValue(0)
        self._set_audio_time_text(0)
        self._set_play_pause_text("Play")

        if not self.audio_player:
            return

        self.audio_player.stop()
        try:
            self.audio_player.setMedia(QMediaContent())
            media_url = QUrl.fromLocalFile(str(audio_path.resolve()))
            self.audio_player.setMedia(QMediaContent(media_url))
            self.audio_player.setPosition(0)
            self._set_audio_controls_enabled(play_pause=True, stop=False)
        except Exception as exc:
            self.update_assist_status(f"Assist: Load Error ({exc})")
            self._reset_audio_state()

    def on_assist_recording_ready(self, audio_path: str):
        target_path = Path(audio_path) if audio_path else None
        self._try_load_recording_path_with_retry(target_path, attempt=0)

    def _try_load_recording_path_with_retry(self, audio_path: Path | None, attempt: int):
        if not audio_path or not audio_path.exists():
            self._reset_audio_state()
            return
        try:
            with open(audio_path, "rb"):
                pass
            self._load_recording_path(audio_path)
        except (PermissionError, Exception):
            if attempt >= 15:
                return
            QTimer.singleShot(
                200, lambda: self._try_load_recording_path_with_retry(audio_path, attempt + 1)
            )

    def _build_behavior_panel(self):
        panel = QFrame()
        panel_layout = QVBoxLayout(panel)
        self.behavior_panel_layout = panel_layout

        scope_layout = QHBoxLayout()
        scope_layout.addWidget(QLabel("Scope:"))
        self.behavior_scope_dropdown = QComboBox()
        self.behavior_scope_dropdown.addItems(["session", "global"])
        self.behavior_scope_dropdown.currentTextChanged.connect(
            self.load_behavior_for_scope
        )
        scope_layout.addWidget(self.behavior_scope_dropdown)
        scope_layout.addStretch()
        panel_layout.addLayout(scope_layout)

        panel_layout.addWidget(QLabel("Speaker Alias Mapping (contoh: 0=Interviewer)"))
        self.speaker_aliases_edit = QTextEdit()
        self.speaker_aliases_edit.setPlaceholderText(
            "0=Interviewer\n1=Candidate\n# boleh pakai ':' juga, contoh 0: Interviewer"
        )
        self.speaker_aliases_edit.setFixedHeight(80)
        panel_layout.addWidget(self.speaker_aliases_edit)

        panel_layout.addWidget(QLabel("Deepgram Keywords (booster, pisahkan dengan koma)"))
        self.deepgram_keywords_edit = QLineEdit()
        self.deepgram_keywords_edit.setPlaceholderText("Contoh: ai:1,developer:1,naufal:1,deepgram:1")
        panel_layout.addWidget(self.deepgram_keywords_edit)

        # Meeting Context button is now in top settings tab

        prompt_editor = QWidget()
        prompt_layout = QVBoxLayout(prompt_editor)
        prompt_layout.setContentsMargins(0, 0, 0, 0)
        prompt_layout.setSpacing(6)
        self.assist_prompt_edit = QTextEdit()
        self.assist_prompt_edit.setPlaceholderText(
            "Prompt untuk assist realtime interview..."
        )
        self.assist_prompt_edit.setFixedHeight(250)
        prompt_layout.addWidget(self.assist_prompt_edit)
        prompt_section, self.assist_prompt_toggle_btn = self._build_collapsible_section(
            "OpenAI Assist System Prompt",
            prompt_editor,
            expanded=False,
        )
        self.assist_prompt_section = prompt_section
        panel_layout.addWidget(prompt_section)

        buttons_layout = QHBoxLayout()
        self.behavior_apply_btn = QPushButton("Terapkan (Apply)")
        self.behavior_apply_btn.setMaximumWidth(160)
        self.behavior_apply_btn.clicked.connect(self.apply_behavior_scope)
        buttons_layout.addWidget(self.behavior_apply_btn)

        self.behavior_save_global_btn = QPushButton("Simpan Global")
        self.behavior_save_global_btn.setMaximumWidth(160)
        self.behavior_save_global_btn.clicked.connect(self.save_global_behavior)
        buttons_layout.addWidget(self.behavior_save_global_btn)

        self.behavior_apply_global_btn = QPushButton("Default Global")
        self.behavior_apply_global_btn.setMaximumWidth(160)
        self.behavior_apply_global_btn.clicked.connect(
            self.apply_global_to_session_behavior
        )
        buttons_layout.addWidget(self.behavior_apply_global_btn)

        self.behavior_reload_global_btn = QPushButton("Muat Ulang File")
        self.behavior_reload_global_btn.setMaximumWidth(160)
        self.behavior_reload_global_btn.clicked.connect(self.reload_global_behavior)
        buttons_layout.addWidget(self.behavior_reload_global_btn)
        buttons_layout.addStretch()
        panel_layout.addLayout(buttons_layout)
        return panel

    def _build_collapsible_section(self, title: str, content_widget: QWidget, expanded: bool):
        section = QFrame()
        section_layout = QVBoxLayout(section)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(4)

        toggle_btn = QToolButton()
        toggle_btn.setText(title)
        toggle_btn.setCheckable(True)
        toggle_btn.setChecked(bool(expanded))
        toggle_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        toggle_btn.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)

        def _on_toggle(checked: bool):
            toggle_btn.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
            content_widget.setVisible(bool(checked))

        toggle_btn.toggled.connect(_on_toggle)
        content_widget.setVisible(bool(expanded))

        section_layout.addWidget(toggle_btn)
        section_layout.addWidget(content_widget)
        return section, toggle_btn

    def start_stop_assist(self):
        if self.assist_btn.text() == "Start Record":
            # Check if pre-meeting form is empty
            ctx = self.current_meeting_context or {}
            is_empty = not ctx.get("company") and not ctx.get("location") and not ctx.get("topic")
            
            if is_empty:
                reply = QMessageBox.warning(
                    self,
                    "Pre-Meeting Form Kosong",
                    "Anda belum mengisi Pre-Meeting Form.\n\n"
                    "Apakah Anda ingin mengisi form sekarang?\n"
                    "(Klik 'No' untuk tetap lanjut dengan nama file default)",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No
                )
                if reply == QMessageBox.Yes:
                    self.show_pre_meeting_form()
                    # After showing form, we check again if they actually filled it
                    ctx = self.current_meeting_context or {}
                    # If still empty (user cancelled or left blank), we let them proceed if they try again

            self.assist_btn.setText("Stop Record")
            self.update_assist_status("Assist: Listening")
            if self.assist_callback:
                self.assist_callback(True)
        else:
            self.assist_btn.setText("Start Record")
            self.update_assist_status("Assist: Idle")
            if self.assist_callback:
                self.assist_callback(False)

    def set_input_devices(self, devices):
        self.assist_input_dropdown.blockSignals(True)
        prev_assist = self.assist_input_dropdown.currentData()
        self.assist_input_dropdown.clear()

        for item in devices:
            self.assist_input_dropdown.addItem(item["label"], item["value"])

        self._set_dropdown_data(self.assist_input_dropdown, prev_assist, "default")
        self.assist_input_dropdown.blockSignals(False)

        self.on_assist_input_changed()

    def _set_dropdown_data(self, dropdown, target_data, fallback_data):
        if target_data is not None:
            idx = dropdown.findData(target_data)
            if idx >= 0:
                dropdown.setCurrentIndex(idx)
                return
        fallback_idx = dropdown.findData(fallback_data)
        if fallback_idx >= 0:
            dropdown.setCurrentIndex(fallback_idx)

    def on_assist_input_changed(self):
        if self.assist_input_callback:
            self.assist_input_callback(self.assist_input_dropdown.currentData())

    def refresh_input_devices(self):
        if not self.refresh_devices_callback:
            return
        devices = self.refresh_devices_callback()
        if devices:
            self.set_input_devices(devices)

    def show_pre_meeting_form(self):
        dialog = PreMeetingFormDialog(self, initial_data=self.current_meeting_context)
        if dialog.exec_() == QDialog.Accepted:
            self.current_meeting_context = dialog.get_data()
            # Automatically apply to current session scope
            self.apply_behavior_scope()

    def _collect_behavior_from_form(self):
        return {
            "openai": {
                "assist_system_prompt": self.assist_prompt_edit.toPlainText().strip(),
                "meeting_context": self.current_meeting_context,
            },
            "deepgram": {
                "speaker_aliases": parse_speaker_aliases(
                    self.speaker_aliases_edit.toPlainText()
                ),
                "keywords": self.deepgram_keywords_edit.text().strip()
            },
        }

    def _render_behavior_to_form(self, behavior):
        openai_cfg = (behavior or {}).get("openai", {})
        deepgram_cfg = (behavior or {}).get("deepgram", {})
        self.assist_prompt_edit.setPlainText(openai_cfg.get("assist_system_prompt", ""))
        self.current_meeting_context = openai_cfg.get("meeting_context", {})
        self.speaker_aliases_edit.setPlainText(
            format_speaker_aliases(deepgram_cfg.get("speaker_aliases", {}))
        )
        self.deepgram_keywords_edit.setText(deepgram_cfg.get("keywords", ""))

    def load_behavior_for_scope(self, scope=None):
        if not self.behavior_load_callback:
            return
        selected_scope = scope or self.behavior_scope_dropdown.currentText()
        behavior = self.behavior_load_callback(selected_scope)
        self._render_behavior_to_form(behavior)

    def apply_behavior_scope(self):
        if not self.behavior_apply_callback:
            return
        scope = self.behavior_scope_dropdown.currentText()
        payload = self._collect_behavior_from_form()
        previous_aliases = {}
        if scope == "session" and self.behavior_load_callback:
            current_behavior = self.behavior_load_callback("session") or {}
            deepgram_cfg = current_behavior.get("deepgram", {})
            aliases = deepgram_cfg.get("speaker_aliases", {})
            previous_aliases = aliases if isinstance(aliases, dict) else {}
        next_aliases = payload.get("deepgram", {}).get("speaker_aliases", {})
        next_aliases = next_aliases if isinstance(next_aliases, dict) else {}

        self.behavior_apply_callback(scope, payload)
        if scope == "session":
            aliases_changed = previous_aliases != next_aliases
            if aliases_changed and self.alias_reapply_callback:
                self.alias_reapply_callback()
            else:
                self.update_assist_status("Assist: Behavior Session Updated")
        else:
            self.update_meeting_status("Meeting: Behavior Global Draft Updated")

    def save_global_behavior(self):
        if not self.behavior_save_global_callback:
            return
        self.behavior_save_global_callback(self._collect_behavior_from_form())
        self.update_meeting_status("Meeting: Global behavior saved")

    def apply_global_to_session_behavior(self):
        if self.behavior_apply_global_to_session_callback:
            self.behavior_apply_global_to_session_callback()
        self.behavior_scope_dropdown.setCurrentText("session")
        self.load_behavior_for_scope("session")
        self.update_assist_status("Assist: Session behavior reset to global")

    def reload_global_behavior(self):
        if self.behavior_reload_global_callback:
            self.behavior_reload_global_callback()
        self.behavior_scope_dropdown.setCurrentText("global")
        self.load_behavior_for_scope("global")
        self.update_meeting_status("Meeting: Global behavior reloaded")

    def _run_save_callback(self, callback, text: str, success_prefix: str):
        if not callback:
            self.update_assist_status(f"Assist: {success_prefix} callback missing")
            return
        result = callback(text)
        if isinstance(result, tuple):
            ok = bool(result[0])
            message = str(result[1]) if len(result) > 1 else ""
        else:
            ok = bool(result)
            message = ""
        if ok:
            is_empty_content = not str(text or "").strip()
            if is_empty_content:
                self.update_assist_status(
                    message or f"Assist: {success_prefix} saved (empty content)"
                )
            else:
                self.update_assist_status(message or f"Assist: {success_prefix} saved")
        else:
            self.update_assist_status(message or f"Assist: Failed to save {success_prefix}")

    def _export_text_to_pdf(self, text: str, callback, kind_label: str):
        if not callback:
            self.update_assist_status(f"Assist: {kind_label} PDF callback missing")
            return
        result = callback(text)
        ok = False
        target_path = None
        message = ""
        if isinstance(result, tuple):
            ok = bool(result[0])
            if len(result) > 1:
                target_path = result[1]
            if len(result) > 2:
                message = str(result[2])
        else:
            ok = bool(result)
        if not ok or not target_path:
            self.update_assist_status(message or f"Assist: Failed to export {kind_label} PDF")
            return
        export_ok, export_message = self._write_pdf_file(Path(target_path), text)
        if export_ok:
            self.update_assist_status(f"Assist: PDF saved ({Path(target_path).name})")
        else:
            self.update_assist_status(export_message)

    def _write_pdf_file(self, target_path: Path, text: str):
        if QTextDocument is None or QPrinter is None:
            return False, "Assist: PDF export unavailable"
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            document = QTextDocument(self)
            document.setPlainText(text or "")
            printer = QPrinter(QPrinter.HighResolution)
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(str(target_path))
            document.print_(printer)
            return True, str(target_path)
        except Exception as exc:
            return False, f"Assist: Failed to export PDF ({exc})"

    def on_transcript_save_edit(self):
        self._run_save_callback(
            self.transcript_save_edit_callback,
            self.transcript.toPlainText(),
            "Transcript",
        )

    def on_transcript_save_pdf(self):
        self._export_text_to_pdf(
            self.transcript.toPlainText(),
            self.transcript_pdf_export_callback,
            "Transcript",
        )

    def on_mom_save_edit(self):
        self._run_save_callback(
            self.mom_save_edit_callback,
            self.mom.toPlainText(),
            "MOM",
        )

    def on_mom_save_pdf(self):
        self._export_text_to_pdf(
            self.mom.toPlainText(),
            self.mom_pdf_export_callback,
            "MOM",
        )

    def on_summary_save_edit(self):
        self._run_save_callback(
            self.summary_save_edit_callback,
            self.summary.toPlainText(),
            "Summary",
        )

    def on_summary_save_pdf(self):
        self._export_text_to_pdf(
            self.summary.toPlainText(),
            self.summary_pdf_export_callback,
            "Summary",
        )

    def on_active_tab_save(self):
        self.on_transcript_save_edit()

    def on_active_tab_save_pdf(self):
        self.on_transcript_save_pdf()

    def update_transcript(self, text):
        self.transcript.append(format_timestamped_transcript_line(text))

    def set_transcript_content(self, text):
        self.transcript.setPlainText(text or "")

    def update_ai(self, text):
        cursor = self.ai.textCursor()
        cursor.movePosition(cursor.End)
        self.ai.setTextCursor(cursor)
        self.ai.insertPlainText(text)
        self.ai.ensureCursorVisible()

    def update_meeting_status(self, text):
        self.meeting_status.setText(text)

    def update_assist_status(self, text):
        self.assist_status.setText(text)
        lower_text = text.lower()
        self._set_audio_controls_enabled(refresh="listening" not in lower_text)
        
        # Determine button text based on active vs terminal states
        if "recording" in lower_text or "listening" in lower_text:
            self.assist_btn.setText("Stop Record")
        elif "idle" in lower_text or "ready" in lower_text or "error" in lower_text:
            # Note: "error" in "recording (offline - error...)" is handled by the first IF
            self.assist_btn.setText("Start Record")

    def update_mom(self, text):
        self.mom.setPlainText(text or "")

    def update_summary(self, text):
        self.summary.setPlainText(text or "")

    def clear_logs(self):
        self.transcript.clear()
        self.ai.clear()

    def apply_theme(self, theme_name):
        resolved_theme = resolve_theme_name(theme_name)
        self.current_theme = resolved_theme
        self.setStyleSheet(build_stylesheet(THEMES[resolved_theme]))
        if self.theme_dropdown.currentText() != resolved_theme:
            self.theme_dropdown.blockSignals(True)
            self.theme_dropdown.setCurrentText(resolved_theme)
            self.theme_dropdown.blockSignals(False)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = App()
    w.show()
    sys.exit(app.exec_())

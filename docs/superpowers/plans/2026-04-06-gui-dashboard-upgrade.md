# GUI Dashboard Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Meningkatkan GUI PyQt5 menjadi modern dashboard dengan pilihan tema Light/Dark serta UX tambahan tanpa mengubah integrasi callback backend.

**Architecture:** `App` di `gui.py` akan direfaktor menjadi struktur UI terpisah (header, control bar, panel konten, footer status), lalu styling dipusatkan melalui token tema dan generator stylesheet. Signal bridge, callback start/stop/provider, serta alur update existing dipertahankan agar kompatibel.

**Tech Stack:** Python 3, PyQt5, pytest (unit/smoke test ringan)

---

## File Structure

- Modify: `gui.py`
  - Tanggung jawab: layout dashboard baru, theme switcher, status chip, clear action, timestamp transcript, style system.
- Modify: `test.py`
  - Tanggung jawab: smoke test entry-level untuk helper behavior tanpa mengubah pipeline backend.

### Task 1: Add Failing Tests For New GUI Behavior

**Files:**
- Modify: `test.py`
- Test: `test.py`

- [ ] **Step 1: Write the failing test**

```python
import re
from gui import format_timestamped_transcript_line, resolve_theme_name, STATUS_COLORS


def test_format_transcript_adds_hh_mm_ss_prefix():
    line = format_timestamped_transcript_line("hello world")
    assert re.match(r"^\[\d{2}:\d{2}:\d{2}\] hello world$", line)


def test_resolve_theme_name_falls_back_to_light():
    assert resolve_theme_name("Dark") == "Dark"
    assert resolve_theme_name("InvalidTheme") == "Light"


def test_status_colors_have_required_states():
    for state in ["idle", "listening", "stopped", "error"]:
        assert state in STATUS_COLORS
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest test.py -v`  
Expected: FAIL dengan error import (`format_timestamped_transcript_line`/`resolve_theme_name` belum ada).

- [ ] **Step 3: Write minimal implementation**

Tambahkan helper awal di `gui.py`:

```python
from datetime import datetime

STATUS_COLORS = {
    "idle": "#6b7280",
    "listening": "#0ea5e9",
    "stopped": "#f59e0b",
    "error": "#ef4444",
}


def resolve_theme_name(theme_name: str) -> str:
    return theme_name if theme_name in {"Light", "Dark"} else "Light"


def format_timestamped_transcript_line(text: str) -> str:
    ts = datetime.now().strftime("%H:%M:%S")
    return f"[{ts}] {text}"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest test.py -v`  
Expected: PASS untuk 3 test baru.

- [ ] **Step 5: Commit**

```bash
git add gui.py test.py
git commit -m "test: add gui helper coverage for theme fallback and transcript timestamp"
```

### Task 2: Refactor Layout Into Modern Dashboard Structure

**Files:**
- Modify: `gui.py`
- Test: `test.py`

- [ ] **Step 1: Write the failing test**

Tambahkan test struktur widget:

```python
from PyQt5.QtWidgets import QApplication
from gui import App


def test_app_has_theme_and_clear_controls():
    app = QApplication.instance() or QApplication([])
    window = App()
    assert hasattr(window, "theme_dropdown")
    assert hasattr(window, "clear_btn")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest test.py -v`  
Expected: FAIL karena `theme_dropdown` dan `clear_btn` belum dibuat.

- [ ] **Step 3: Write minimal implementation**

Refactor `App.__init__` untuk memanggil `build_ui()` dan definisikan control baru:

```python
def __init__(self):
    super().__init__()
    self.setWindowTitle("AI Interview Copilot")
    self.setMinimumSize(920, 620)
    self.is_running = False
    self.current_theme = "Light"
    self.start_callback = None
    self.stop_callback = None
    self.provider_callback = None
    self.build_ui()
    self.apply_theme(self.current_theme)
    bridge.transcript_signal.connect(self.update_transcript)
    bridge.ai_signal.connect(self.update_ai)
    bridge.status_signal.connect(self.update_status)
```

Di `build_ui()`, buat:

- `self.provider_dropdown`
- `self.theme_dropdown` (items: `Light`, `Dark`)
- `self.btn` (start/stop)
- `self.clear_btn`
- `self.transcript` dan `self.ai` di panel terpisah
- `self.status_chip` dan `self.status_text`

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest test.py -v`  
Expected: PASS untuk test kontrol baru.

- [ ] **Step 5: Commit**

```bash
git add gui.py test.py
git commit -m "feat: refactor app layout into dashboard structure with theme and clear controls"
```

### Task 3: Implement Theme System And Status Chip Styling

**Files:**
- Modify: `gui.py`
- Test: `test.py`

- [ ] **Step 1: Write the failing test**

Tambahkan test fallback tema dan status state:

```python
from PyQt5.QtWidgets import QApplication
from gui import App


def test_invalid_theme_applies_light():
    app = QApplication.instance() or QApplication([])
    window = App()
    window.apply_theme("Unknown")
    assert window.current_theme == "Light"


def test_set_status_updates_state_marker():
    app = QApplication.instance() or QApplication([])
    window = App()
    window.set_status("listening", "Listening (deepgram)")
    assert window.status_state == "listening"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest test.py -v`  
Expected: FAIL karena `set_status` dan `status_state` belum implement final.

- [ ] **Step 3: Write minimal implementation**

Implement di `gui.py`:

```python
THEMES = {
    "Light": {
        "bg_app": "#f3f6fb",
        "bg_card": "#ffffff",
        "border": "#d6deeb",
        "text_primary": "#0f172a",
        "text_muted": "#475569",
        "accent": "#0f766e",
        "accent_hover": "#115e59",
        "input_bg": "#ffffff",
    },
    "Dark": {
        "bg_app": "#0b1220",
        "bg_card": "#121a2b",
        "border": "#24324a",
        "text_primary": "#e2e8f0",
        "text_muted": "#94a3b8",
        "accent": "#14b8a6",
        "accent_hover": "#0d9488",
        "input_bg": "#0f172a",
    },
}

def apply_theme(self, theme_name):
    name = resolve_theme_name(theme_name)
    self.current_theme = name
    theme = THEMES[name]
    self.setStyleSheet(build_stylesheet(theme))
    self.update_status_chip_style()

def set_status(self, state, detail):
    self.status_state = state if state in STATUS_COLORS else "idle"
    self.status_text.setText(detail)
    self.update_status_chip_style()
```

Pastikan `build_stylesheet(theme)` menghasilkan QSS lengkap untuk container, panel, tombol, combobox, textarea.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest test.py -v`  
Expected: PASS untuk test tema/status.

- [ ] **Step 5: Commit**

```bash
git add gui.py test.py
git commit -m "feat: add light-dark theme system and stateful status chip styling"
```

### Task 4: Add UX Behavior (Timestamp, Clear, Start/Stop and Provider Status Text)

**Files:**
- Modify: `gui.py`
- Test: `test.py`

- [ ] **Step 1: Write the failing test**

Tambahkan test UX behavior:

```python
from PyQt5.QtWidgets import QApplication
from gui import App


def test_clear_logs_empties_both_textareas():
    app = QApplication.instance() or QApplication([])
    window = App()
    window.transcript.setPlainText("a")
    window.ai.setPlainText("b")
    window.clear_logs()
    assert window.transcript.toPlainText() == ""
    assert window.ai.toPlainText() == ""
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest test.py -v`  
Expected: FAIL karena `clear_logs` belum mengosongkan keduanya sesuai test.

- [ ] **Step 3: Write minimal implementation**

Implement dan wire behavior:

```python
def clear_logs(self):
    self.transcript.clear()
    self.ai.clear()

def update_transcript(self, text):
    self.transcript.append(format_timestamped_transcript_line(text))

def start_system(self):
    if not self.is_running:
        self.is_running = True
        self.btn.setText("Stop")
        self.set_status("listening", f"Listening ({self.provider_dropdown.currentText()})")
        if self.start_callback:
            threading.Thread(target=self.start_callback, daemon=True).start()
    else:
        self.is_running = False
        self.btn.setText("Start")
        self.set_status("stopped", "Stopped")
        if self.stop_callback:
            self.stop_callback()

def on_provider_changed(self, provider_name):
    if self.provider_callback:
        self.provider_callback(provider_name)
    if not self.is_running:
        self.set_status("idle", f"Idle ({provider_name})")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest test.py -v`  
Expected: PASS untuk clear logs dan behavior lain tetap lulus.

- [ ] **Step 5: Commit**

```bash
git add gui.py test.py
git commit -m "feat: add clear action, transcript timestamps, and improved status updates"
```

### Task 5: Final Verification

**Files:**
- Modify: none
- Test: `test.py`

- [ ] **Step 1: Run full test suite**

Run: `python -m pytest -v`  
Expected: PASS semua test.

- [ ] **Step 2: Manual smoke run**

Run: `python main.py`  
Expected:
- Jendela dashboard muncul dengan layout baru
- Theme switch `Light/Dark` langsung mengubah gaya
- Start/Stop toggle dan status chip berubah state
- Provider switch saat idle update status text
- Clear button mengosongkan dua panel

- [ ] **Step 3: Commit**

```bash
git add gui.py test.py
git commit -m "chore: verify dashboard gui upgrade with theme selection and ux improvements"
```

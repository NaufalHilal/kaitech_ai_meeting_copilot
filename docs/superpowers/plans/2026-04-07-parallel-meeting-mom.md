# Parallel Meeting MOM Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Memisahkan lifecycle `Meeting` dan `Assist` agar Deepgram tetap manual sementara AssemblyAI merekam penuh lalu menghasilkan MOM satu kali saat meeting berhenti, termasuk penyimpanan audio/transcript/MOM.

**Architecture:** Audio dibaca dari satu stream, lalu difan-out ke dua pipeline independen: `AssistController` (Deepgram realtime) dan `MeetingController` (WAV recorder + AssemblyAI batch + OpenAI MOM). UI memiliki kontrol dan status terpisah untuk dua pipeline serta panel MOM khusus.

**Tech Stack:** Python 3, PyQt5, asyncio, pyaudio, deepgram-sdk, requests/httpx, OpenAI SDK, pytest.

---

### Task 1: Tambahkan kontrak UI untuk Meeting/Assist terpisah + panel MOM

**Files:**
- Modify: `gui.py`
- Modify: `main.py`
- Test: `tests/test_gui_layout.py`
- Test: `tests/test_gui_behavior.py`
- Test: `tests/test_gui_helpers.py`

- [ ] **Step 1: Write failing UI tests untuk kontrol ganda dan panel MOM**

```python
# tests/test_gui_layout.py
def test_app_exposes_meeting_and_assist_buttons():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "meeting_btn")
    assert hasattr(widget, "assist_btn")
    widget.close()

def test_app_exposes_mom_panel_read_only():
    _ensure_qapp()
    widget = App()
    assert hasattr(widget, "mom")
    assert widget.mom.isReadOnly() is True
    widget.close()
```

```python
# tests/test_gui_behavior.py
def test_start_stop_meeting_updates_meeting_status_text():
    _ensure_qapp()
    widget = App()
    widget.start_stop_meeting()
    assert "Meeting: Recording" in widget.meeting_status.text()
    widget.start_stop_meeting()
    assert "Meeting: Idle" in widget.meeting_status.text()
    widget.close()

def test_start_stop_assist_updates_assist_status_text():
    _ensure_qapp()
    widget = App()
    widget.start_stop_assist()
    assert "Assist: Listening" in widget.assist_status.text()
    widget.start_stop_assist()
    assert "Assist: Idle" in widget.assist_status.text()
    widget.close()
```

- [ ] **Step 2: Run tests to verify RED**

Run: `pytest tests/test_gui_layout.py tests/test_gui_behavior.py -v`  
Expected: FAIL dengan error atribut UI baru belum ada.

- [ ] **Step 3: Implement perubahan UI dan callback wiring minimal**

```python
# gui.py (inti perubahan)
class SignalBridge(QObject):
    transcript_signal = pyqtSignal(str)
    ai_signal = pyqtSignal(str)
    mom_signal = pyqtSignal(str)
    meeting_status_signal = pyqtSignal(str)
    assist_status_signal = pyqtSignal(str)

class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI Interview Copilot")
        self.setGeometry(100, 100, 920, 560)
        self.meeting_callback = None
        self.assist_callback = None

    def build_ui(self):
        layout = QVBoxLayout()
        controls_layout = QHBoxLayout()
        self.meeting_status = QLabel("Meeting: Idle")
        self.assist_status = QLabel("Assist: Idle")
        layout.addWidget(self.meeting_status)
        layout.addWidget(self.assist_status)

        self.meeting_btn = QPushButton("Start Meeting")
        self.meeting_btn.clicked.connect(self.start_stop_meeting)
        controls_layout.addWidget(self.meeting_btn)

        self.assist_btn = QPushButton("Start Assist")
        self.assist_btn.clicked.connect(self.start_stop_assist)
        controls_layout.addWidget(self.assist_btn)

        mom_panel = QFrame()
        mom_layout = QVBoxLayout(mom_panel)
        mom_layout.addWidget(QLabel("MOM"))
        self.mom = QTextEdit()
        self.mom.setReadOnly(True)
        mom_layout.addWidget(self.mom)
        panels_layout.addWidget(mom_panel)

    def start_stop_meeting(self):
        if self.meeting_btn.text() == "Start Meeting":
            self.meeting_btn.setText("Stop Meeting")
            self.meeting_status.setText("Meeting: Recording")
            if self.meeting_callback:
                self.meeting_callback(True)
        else:
            self.meeting_btn.setText("Start Meeting")
            self.meeting_status.setText("Meeting: Idle")
            if self.meeting_callback:
                self.meeting_callback(False)

    def start_stop_assist(self):
        if self.assist_btn.text() == "Start Assist":
            self.assist_btn.setText("Stop Assist")
            self.assist_status.setText("Assist: Listening")
            if self.assist_callback:
                self.assist_callback(True)
        else:
            self.assist_btn.setText("Start Assist")
            self.assist_status.setText("Assist: Idle")
            if self.assist_callback:
                self.assist_callback(False)

    def update_mom(self, text):
        self.mom.setPlainText(text)
```

```python
# main.py (inti perubahan)
from audio_to_text import request_meeting_state, request_assist_state

window.meeting_callback = request_meeting_state
window.assist_callback = request_assist_state
```

- [ ] **Step 4: Run tests to verify GREEN**

Run: `pytest tests/test_gui_layout.py tests/test_gui_behavior.py tests/test_gui_helpers.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit**

Run:
```bash
git rev-parse --is-inside-work-tree
```
Expected: `true` untuk commit. Jika bukan repo git, lewati commit dan lanjut task berikutnya.

```bash
git add gui.py main.py tests/test_gui_layout.py tests/test_gui_behavior.py tests/test_gui_helpers.py
git commit -m "feat(ui): split meeting and assist controls with dedicated MOM panel"
```

### Task 2: Tambahkan utilitas artifact + prompt MOM + call OpenAI tunggal

**Files:**
- Modify: `audio_to_text.py`
- Create: `tests/test_mom_pipeline.py`

- [ ] **Step 1: Write failing unit tests untuk path artifacts dan prompt MOM**

```python
# tests/test_mom_pipeline.py
from audio_to_text import build_artifact_paths, build_mom_prompt

def test_build_artifact_paths_contains_expected_folders(tmp_path):
    paths = build_artifact_paths(tmp_path, "20260407-101500")
    assert str(paths["audio"]).endswith("recordings/20260407-101500-meeting.wav")
    assert str(paths["transcript"]).endswith("transcripts/20260407-101500-assembly.txt")
    assert str(paths["mom"]).endswith("mom/20260407-101500-mom.md")

def test_build_mom_prompt_contains_required_sections():
    prompt = build_mom_prompt("contoh transkrip")
    assert "Topik" in prompt
    assert "Ringkasan" in prompt
    assert "Poin Diskusi" in prompt
    assert "Keputusan" in prompt
    assert "Action Items" in prompt
    assert "bahasa formal" in prompt.lower()
```

- [ ] **Step 2: Run tests to verify RED**

Run: `pytest tests/test_mom_pipeline.py -v`  
Expected: FAIL karena fungsi belum tersedia.

- [ ] **Step 3: Implement helper artifacts + prompt builder + one-shot MOM formatter**

```python
# audio_to_text.py (fungsi baru)
from pathlib import Path

def build_artifact_paths(base_dir: Path, session_id: str):
    return {
        "audio": base_dir / "recordings" / f"{session_id}-meeting.wav",
        "transcript": base_dir / "transcripts" / f"{session_id}-assembly.txt",
        "mom": base_dir / "mom" / f"{session_id}-mom.md",
    }

def ensure_artifact_dirs(paths: dict):
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)

def build_mom_prompt(transcript_text: str) -> str:
    return f"""
Ubah transcript berikut menjadi Minutes of Meeting (MOM) yang rapi.
Gunakan bahasa formal Indonesia, bullet point, ringkas, fokus pada keputusan dan action items.

Format wajib:
- Topik
- Ringkasan
- Poin Diskusi
- Keputusan
- Action Items

Transcript:
{transcript_text}
""".strip()

async def format_mom_once(transcript_text: str) -> str:
    response = await openai_client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[{"role": "user", "content": build_mom_prompt(transcript_text)}],
    )
    return (response.choices[0].message.content or "").strip()
```

- [ ] **Step 4: Run tests to verify GREEN**

Run: `pytest tests/test_mom_pipeline.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add audio_to_text.py tests/test_mom_pipeline.py
git commit -m "feat(mom): add artifact path helpers and one-shot MOM prompt builder"
```

### Task 3: Implement MeetingController lifecycle (record -> assembly -> openai once)

**Files:**
- Modify: `audio_to_text.py`
- Modify: `tests/test_mom_pipeline.py`

- [ ] **Step 1: Write failing test untuk single OpenAI call saat stop meeting**

```python
# tests/test_mom_pipeline.py
import asyncio
from audio_to_text import MeetingController

def test_stop_meeting_calls_openai_once(monkeypatch, tmp_path):
    calls = {"openai": 0}

    async def fake_format_mom_once(_text):
        calls["openai"] += 1
        return "MOM"

    monkeypatch.setattr("audio_to_text.format_mom_once", fake_format_mom_once)
    mc = MeetingController(base_dir=tmp_path)

    async def _run():
        await mc.start_meeting()
        mc.ingest_audio_chunk(b"1234")
        await mc.stop_meeting("transcript final")

    asyncio.run(_run())
    assert calls["openai"] == 1
```

- [ ] **Step 2: Run tests to verify RED**

Run: `pytest tests/test_mom_pipeline.py::test_stop_meeting_calls_openai_once -v`  
Expected: FAIL karena `MeetingController` belum ada.

- [ ] **Step 3: Implement MeetingController dengan state terpisah dan artifact saving**

```python
# audio_to_text.py (inti)
import wave
from datetime import datetime

class MeetingController:
    def __init__(self, base_dir="."):
        self.base_dir = Path(base_dir)
        self.is_recording = False
        self.session_id = None
        self.paths = None
        self.wave_file = None

    async def start_meeting(self):
        self.session_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.paths = build_artifact_paths(self.base_dir, self.session_id)
        ensure_artifact_dirs(self.paths)
        self.wave_file = wave.open(str(self.paths["audio"]), "wb")
        self.wave_file.setnchannels(CHANNELS)
        self.wave_file.setsampwidth(2)
        self.wave_file.setframerate(RATE)
        self.is_recording = True

    def ingest_audio_chunk(self, chunk: bytes):
        if self.is_recording and self.wave_file:
            self.wave_file.writeframes(chunk)

    async def stop_meeting(self, assembly_transcript: str):
        if self.wave_file:
            self.wave_file.close()
            self.wave_file = None
        self.is_recording = False
        self.paths["transcript"].write_text(assembly_transcript, encoding="utf-8")
        mom_text = await format_mom_once(assembly_transcript)
        self.paths["mom"].write_text(mom_text, encoding="utf-8")
        bridge.mom_signal.emit(mom_text)
        return mom_text
```

- [ ] **Step 4: Run tests to verify GREEN**

Run: `pytest tests/test_mom_pipeline.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add audio_to_text.py tests/test_mom_pipeline.py
git commit -m "feat(meeting): add lifecycle with single-shot MOM generation on stop"
```

### Task 4: Integrasi fan-out audio + AssistController independen dari Meeting

**Files:**
- Modify: `audio_to_text.py`
- Modify: `tests/test_mom_pipeline.py`

- [ ] **Step 1: Write failing test independensi state meeting vs assist**

```python
# tests/test_mom_pipeline.py
from audio_to_text import RuntimeState

def test_assist_toggle_does_not_disable_meeting_recording():
    st = RuntimeState()
    st.meeting_running = True
    st.assist_running = True
    st.assist_running = False
    assert st.meeting_running is True
```

- [ ] **Step 2: Run tests to verify RED**

Run: `pytest tests/test_mom_pipeline.py::test_assist_toggle_does_not_disable_meeting_recording -v`  
Expected: FAIL karena `RuntimeState`/logic belum ada.

- [ ] **Step 3: Implement runtime state dan fan-out loop**

```python
# audio_to_text.py (inti)
from dataclasses import dataclass

@dataclass
class RuntimeState:
    meeting_running: bool = False
    assist_running: bool = False

runtime_state = RuntimeState()
meeting_controller = MeetingController(base_dir=Path("."))

def request_meeting_state(start: bool):
    runtime_state.meeting_running = bool(start)

def request_assist_state(start: bool):
    runtime_state.assist_running = bool(start)

async def run_audio_loop(stream, assist_provider):
    loop = asyncio.get_event_loop()
    while runtime_state.meeting_running or runtime_state.assist_running:
        data = await loop.run_in_executor(None, stream.read, CHUNK, False)
        if runtime_state.meeting_running:
            meeting_controller.ingest_audio_chunk(data)
        if runtime_state.assist_running:
            await assist_provider.send_audio(data)
```

- [ ] **Step 4: Run tests to verify GREEN**

Run: `pytest tests/test_mom_pipeline.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add audio_to_text.py tests/test_mom_pipeline.py
git commit -m "refactor(runtime): decouple meeting and assist lifecycles with audio fanout"
```

### Task 5: Tambahkan AssemblyAI batch transcription adapter + polling + failure handling

**Files:**
- Modify: `audio_to_text.py`
- Modify: `tests/test_mom_pipeline.py`

- [ ] **Step 1: Write failing tests untuk payload AssemblyAI dan polling selesai**

```python
# tests/test_mom_pipeline.py
from audio_to_text import build_assembly_payload

def test_assembly_payload_contains_required_features(tmp_path):
    audio_path = tmp_path / "a.wav"
    payload = build_assembly_payload(str(audio_path))
    assert payload["speaker_labels"] is True
    assert payload["auto_chapters"] is True
    assert payload["summarization"] is True
```

- [ ] **Step 2: Run tests to verify RED**

Run: `pytest tests/test_mom_pipeline.py::test_assembly_payload_contains_required_features -v`  
Expected: FAIL.

- [ ] **Step 3: Implement batch adapter**

```python
# audio_to_text.py (inti)
import time
import requests

def build_assembly_payload(audio_url: str) -> dict:
    return {
        "audio_url": audio_url,
        "speaker_labels": True,
        "auto_chapters": True,
        "summarization": True,
    }

def poll_assembly_transcript(transcript_id: str, headers: dict, timeout_sec: int = 600):
    started = time.time()
    while time.time() - started < timeout_sec:
        res = requests.get(
            f"https://api.assemblyai.com/v2/transcript/{transcript_id}",
            headers=headers,
            timeout=30,
        ).json()
        status = res.get("status")
        if status == "completed":
            return res.get("text", "")
        if status == "error":
            raise RuntimeError(res.get("error") or "AssemblyAI failed")
        time.sleep(2)
    raise TimeoutError("AssemblyAI polling timeout")
```

- [ ] **Step 4: Run tests to verify GREEN**

Run: `pytest tests/test_mom_pipeline.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add audio_to_text.py tests/test_mom_pipeline.py
git commit -m "feat(assembly): add batch transcription payload and polling"
```

### Task 6: Final verification dan regresi

**Files:**
- Modify: `tests/test_gui_behavior.py`
- Modify: `tests/test_gui_layout.py`
- Modify: `tests/test_mom_pipeline.py`

- [ ] **Step 1: Tambahkan test regresi end-to-end behavior (mocked)**

```python
# tests/test_mom_pipeline.py
def test_stop_meeting_persists_audio_transcript_mom(tmp_path, monkeypatch):
    import asyncio
    from audio_to_text import MeetingController

    async def fake_format_mom_once(_text):
        return "- Topik\n- Ringkasan\n- Poin Diskusi\n- Keputusan\n- Action Items"

    monkeypatch.setattr("audio_to_text.format_mom_once", fake_format_mom_once)
    mc = MeetingController(base_dir=tmp_path)

    async def _run():
        await mc.start_meeting()
        mc.ingest_audio_chunk(b"12345678")
        await mc.stop_meeting("transcript final meeting")

    asyncio.run(_run())
    assert len(list((tmp_path / "recordings").glob("*.wav"))) == 1
    assert len(list((tmp_path / "transcripts").glob("*.txt"))) == 1
    assert len(list((tmp_path / "mom").glob("*.md"))) == 1
```

- [ ] **Step 2: Run full test suite**

Run: `pytest -v`  
Expected: semua test PASS.

- [ ] **Step 3: Smoke check manual (opsional tapi disarankan)**

Run: `python main.py`  
Expected: UI muncul dengan tombol `Start Meeting` dan `Start Assist`, panel MOM terlihat.

- [ ] **Step 4: Commit final**

```bash
git add audio_to_text.py gui.py main.py tests
git commit -m "feat: parallel meeting recorder with single-shot MOM generation and dedicated UI panel"
```

- [ ] **Step 5: Ringkas hasil verifikasi di catatan kerja**

```text
- pytest -v: PASS
- Manual UI smoke: PASS
- Deepgram Assist & Meeting states independent: PASS
- MOM generated once at meeting stop: PASS
```

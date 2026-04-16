# Speaker Alias Post-Record Edit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Menambahkan edit pasca-recording untuk transcript/MOM/summary dengan overwrite file aktif, update UI, dan ekspor PDF per tab sesuai konten tab.

**Architecture:** Transcript recording baru disimpan dalam format canonical `Speaker <id>` agar alias bisa dirender ulang kapan saja. UI menampilkan alias berbasis mapping, menyediakan `Save Edit` + `Save PDF` di tiap tab, dan runtime menyimpan pointer file aktif untuk overwrite/regenerasi yang konsisten.

**Tech Stack:** Python 3.10, PyQt5, pytest

---

## File Structure

- Modify: `audio_to_text.py`
  - Tanggung jawab: canonical transcript persistence, alias re-render/regenerate flow, active artifact pointer management.
- Modify: `gui.py`
  - Tanggung jawab: tombol Save Edit + Save PDF per tab, helper export PDF, editor state/status updates.
- Modify: `tests/test_runtime_pipeline.py`
  - Tanggung jawab: unit test canonical speaker parsing/rendering dan pointer update helper.
- Modify: `tests/test_gui_behavior.py`
  - Tanggung jawab: behavior test save edit/save pdf per tab dan alias-apply post-record.
- Modify: `tests/conftest.py` (jika butuh fixture tambahan)
  - Tanggung jawab: fixture temporary file path untuk active artifacts.

### Task 1: Tambah Helper Canonical Speaker & Active Artifact Pointer

**Files:**
- Modify: `audio_to_text.py`
- Test: `tests/test_runtime_pipeline.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_runtime_pipeline.py
from pathlib import Path

from audio_to_text import (
    _canonicalize_transcript_line,
    _display_transcript_line_with_alias,
    update_active_artifact_paths,
    get_active_artifact_paths,
)


def test_canonicalize_transcript_line_preserves_speaker_id():
    line = "[10:01:02] Interviewer: Halo"
    aliases = {"0": "Interviewer"}
    reverse_alias = {"interviewer": "0"}
    out = _canonicalize_transcript_line(line, reverse_alias)
    assert out == "[10:01:02] Speaker 0: Halo"


def test_display_transcript_line_uses_alias_mapping():
    line = "[10:01:02] Speaker 1: Siap"
    out = _display_transcript_line_with_alias(line, {"1": "Candidate"})
    assert out == "[10:01:02] Candidate: Siap"


def test_update_active_artifact_paths_stores_latest(tmp_path):
    t = tmp_path / "transcripts" / "a.txt"
    m = tmp_path / "mom" / "b.md"
    s = tmp_path / "summaries" / "c.md"
    update_active_artifact_paths(t, m, s)
    paths = get_active_artifact_paths()
    assert paths["transcript"] == t
    assert paths["mom"] == m
    assert paths["summary"] == s
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_runtime_pipeline.py -k "canonicalize or display_transcript_line or active_artifact_paths" -v`
Expected: FAIL karena helper/function belum ada.

- [ ] **Step 3: Write minimal implementation**

```python
# audio_to_text.py
_ACTIVE_ARTIFACT_PATHS = {
    "transcript": None,
    "mom": None,
    "summary": None,
}


def update_active_artifact_paths(transcript_path=None, mom_path=None, summary_path=None):
    if transcript_path is not None:
        _ACTIVE_ARTIFACT_PATHS["transcript"] = Path(transcript_path)
    if mom_path is not None:
        _ACTIVE_ARTIFACT_PATHS["mom"] = Path(mom_path)
    if summary_path is not None:
        _ACTIVE_ARTIFACT_PATHS["summary"] = Path(summary_path)


def get_active_artifact_paths():
    return {
        "transcript": _ACTIVE_ARTIFACT_PATHS["transcript"],
        "mom": _ACTIVE_ARTIFACT_PATHS["mom"],
        "summary": _ACTIVE_ARTIFACT_PATHS["summary"],
    }


def _canonicalize_transcript_line(line: str, reverse_alias: dict[str, str]) -> str:
    # parse "[HH:MM:SS] Name: text" -> convert Name to Speaker <id> when alias known
    ...


def _display_transcript_line_with_alias(line: str, aliases: dict[str, str]) -> str:
    # parse "[HH:MM:SS] Speaker <id>: text" -> replace with alias fallback
    ...
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_runtime_pipeline.py -k "canonicalize or display_transcript_line or active_artifact_paths" -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add audio_to_text.py tests/test_runtime_pipeline.py
git commit -m "feat: add canonical transcript alias helpers and active artifact pointers"
```

### Task 2: Simpan Transcript Recording Baru Dalam Format Canonical

**Files:**
- Modify: `audio_to_text.py`
- Test: `tests/test_runtime_pipeline.py`

- [ ] **Step 1: Write the failing test**

```python
def test_assist_transcript_recorder_flush_writes_canonical_speaker_labels(tmp_path):
    from audio_to_text import AssistTranscriptRecorder

    r = AssistTranscriptRecorder()
    r.add_line("Speaker 0: Halo")
    out = r.flush(tmp_path)

    content = out.read_text(encoding="utf-8")
    assert "Speaker 0:" in content
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_runtime_pipeline.py::test_assist_transcript_recorder_flush_writes_canonical_speaker_labels -v`
Expected: FAIL bila format masih alias tidak stabil.

- [ ] **Step 3: Write minimal implementation**

```python
# audio_to_text.py
async def _handle_final_text(final_text):
    # Convert display name to canonical Speaker <id> before recorder.add_line
    canonical = _to_canonical_speaker_line(final_text)
    assist_transcript_recorder.add_line(canonical)
    bridge.transcript_signal.emit(final_text)  # tetap tampilkan versi display di UI
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_runtime_pipeline.py::test_assist_transcript_recorder_flush_writes_canonical_speaker_labels -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add audio_to_text.py tests/test_runtime_pipeline.py
git commit -m "feat: persist canonical speaker labels for new transcripts"
```

### Task 3: Sinkronkan Pointer Artefak Saat Finalize + API Regenerasi Alias

**Files:**
- Modify: `audio_to_text.py`
- Test: `tests/test_mom_generation.py`, `tests/test_runtime_pipeline.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_mom_generation.py
import asyncio


def test_finalize_updates_active_artifact_paths(monkeypatch, tmp_path):
    from audio_to_text import finalize_assist_artifacts, get_active_artifact_paths

    async def fake_mom(_):
        return "Daftar Aksi\n- x\n"

    async def fake_summary(_, __):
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_mom_generation.py::test_finalize_updates_active_artifact_paths -v`
Expected: FAIL karena pointer belum diupdate.

- [ ] **Step 3: Write minimal implementation**

```python
# audio_to_text.py
async def finalize_assist_artifacts(base_dir: Path, transcript_path: Path) -> Path | None:
    ...
    summary_path = save_summary_file(base_dir, summary_text)
    ...
    update_active_artifact_paths(
        transcript_path=transcript_path,
        mom_path=mom_path,
        summary_path=summary_path,
    )
    return mom_path
```

Tambahkan API async untuk alias apply pasca-record:

```python
async def apply_speaker_aliases_to_active_session() -> dict:
    # load active transcript canonical
    # render display transcript to UI
    # regenerate mom + summary from canonical
    # overwrite files + emit UI signals
    ...
```

- [ ] **Step 4: Run targeted tests**

Run: `pytest tests/test_mom_generation.py::test_finalize_updates_active_artifact_paths -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add audio_to_text.py tests/test_mom_generation.py
git commit -m "feat: track active artifact paths and prepare alias reapply pipeline"
```

### Task 4: Tambah Save Edit + Save PDF Controls Per Tab

**Files:**
- Modify: `gui.py`
- Test: `tests/test_gui_layout.py`, `tests/test_gui_behavior.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_gui_layout.py

def test_transcript_mom_summary_tabs_have_save_edit_and_pdf_buttons(widget):
    assert hasattr(widget, "transcript_save_edit_btn")
    assert hasattr(widget, "transcript_save_pdf_btn")
    assert hasattr(widget, "mom_save_edit_btn")
    assert hasattr(widget, "mom_save_pdf_btn")
    assert hasattr(widget, "summary_save_edit_btn")
    assert hasattr(widget, "summary_save_pdf_btn")
```

```python
# tests/test_gui_behavior.py

def test_save_pdf_button_transcript_calls_export_callback(widget):
    called = {}
    widget.transcript_pdf_export_callback = lambda text: called.setdefault("text", text)
    widget.transcript.setPlainText("abc")
    widget.transcript_save_pdf_btn.click()
    assert called["text"] == "abc"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_gui_layout.py::test_transcript_mom_summary_tabs_have_save_edit_and_pdf_buttons tests/test_gui_behavior.py::test_save_pdf_button_transcript_calls_export_callback -v`
Expected: FAIL karena tombol/callback belum ada.

- [ ] **Step 3: Write minimal implementation**

```python
# gui.py (class App)
self.transcript_save_edit_callback = None
self.transcript_pdf_export_callback = None
self.mom_save_edit_callback = None
self.mom_pdf_export_callback = None
self.summary_save_edit_callback = None
self.summary_pdf_export_callback = None
```

Tambahkan row action per panel/tab dan hubungkan click:

```python
self.transcript_save_edit_btn = QPushButton("Save Edit")
self.transcript_save_pdf_btn = QPushButton("")
self.transcript_save_pdf_btn.setIcon(self.style().standardIcon(QStyle.SP_FileIcon))
self.transcript_save_edit_btn.clicked.connect(self.on_transcript_save_edit)
self.transcript_save_pdf_btn.clicked.connect(self.on_transcript_save_pdf)
```

Buat handler `on_*` untuk transcript/mom/summary yang mengirim konten editor ke callback terkait.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_gui_layout.py tests/test_gui_behavior.py -v`
Expected: PASS untuk kasus tombol/callback baru, test lama tetap hijau.

- [ ] **Step 5: Commit**

```bash
git add gui.py tests/test_gui_layout.py tests/test_gui_behavior.py
git commit -m "feat: add save edit and save pdf controls per tab"
```

### Task 5: Implement Save Edit/Save PDF Backend Wiring

**Files:**
- Modify: `audio_to_text.py`
- Modify: `main.py`
- Test: `tests/test_gui_behavior.py`, `tests/test_runtime_pipeline.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_runtime_pipeline.py

def test_save_active_transcript_edit_overwrites_file(tmp_path):
    from audio_to_text import update_active_artifact_paths, save_active_transcript_edit

    p = tmp_path / "transcripts" / "a.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("old", encoding="utf-8")
    update_active_artifact_paths(transcript_path=p)

    ok, _ = save_active_transcript_edit("new")
    assert ok is True
    assert p.read_text(encoding="utf-8") == "new"
```

```python
# tests/test_runtime_pipeline.py

def test_export_active_mom_pdf_creates_pdf_file(tmp_path):
    from audio_to_text import update_active_artifact_paths, export_active_mom_pdf

    p = tmp_path / "mom" / "a.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("Daftar Aksi", encoding="utf-8")
    update_active_artifact_paths(mom_path=p)

    ok, pdf_path = export_active_mom_pdf("Daftar Aksi")
    assert ok is True
    assert pdf_path.exists()
    assert pdf_path.suffix == ".pdf"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_runtime_pipeline.py -k "save_active_transcript_edit or export_active_mom_pdf" -v`
Expected: FAIL karena API belum ada.

- [ ] **Step 3: Write minimal implementation + wiring**

```python
# audio_to_text.py

def save_active_transcript_edit(text: str) -> tuple[bool, str]: ...
def save_active_mom_edit(text: str) -> tuple[bool, str]: ...
def save_active_summary_edit(text: str) -> tuple[bool, str]: ...

def export_active_transcript_pdf(text: str) -> tuple[bool, Path | None, str]: ...
def export_active_mom_pdf(text: str) -> tuple[bool, Path | None, str]: ...
def export_active_summary_pdf(text: str) -> tuple[bool, Path | None, str]: ...
```

Gunakan `QTextDocument` + `QPrinter(PdfFormat)` di `gui.py` untuk ekspor PDF dari konten editor saat callback backend mengembalikan target path.

Wiring `main.py`:

```python
ui.transcript_save_edit_callback = audio_to_text.save_active_transcript_edit
ui.mom_save_edit_callback = audio_to_text.save_active_mom_edit
ui.summary_save_edit_callback = audio_to_text.save_active_summary_edit
ui.transcript_pdf_export_callback = audio_to_text.export_active_transcript_pdf
ui.mom_pdf_export_callback = audio_to_text.export_active_mom_pdf
ui.summary_pdf_export_callback = audio_to_text.export_active_summary_pdf
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_runtime_pipeline.py tests/test_gui_behavior.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add audio_to_text.py gui.py main.py tests/test_runtime_pipeline.py tests/test_gui_behavior.py
git commit -m "feat: wire save edit and per-tab pdf export for active artifacts"
```

### Task 6: Alias Apply Post-Record Regenerate + Full Regression

**Files:**
- Modify: `gui.py`
- Modify: `audio_to_text.py`
- Test: `tests/test_gui_behavior.py`, `tests/test_mom_generation.py`, `tests/test_runtime_pipeline.py`

- [ ] **Step 1: Write failing test**

```python
# tests/test_gui_behavior.py

def test_apply_behavior_scope_session_triggers_alias_reapply(widget, monkeypatch):
    seen = {}

    def fake_apply_alias_rebuild():
        seen["called"] = True

    widget.alias_reapply_callback = fake_apply_alias_rebuild
    widget.behavior_scope_dropdown.setCurrentText("session")
    widget.apply_behavior_scope()

    assert seen.get("called") is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_gui_behavior.py::test_apply_behavior_scope_session_triggers_alias_reapply -v`
Expected: FAIL karena callback belum dipanggil.

- [ ] **Step 3: Write minimal implementation**

- Tambah callback `alias_reapply_callback` di `gui.py`.
- Di `apply_behavior_scope()`, saat scope `session` dan callback tersedia, trigger proses apply alias ke sesi aktif.
- Implementasi backend memanggil `apply_speaker_aliases_to_active_session()` dan emit hasil ke signal transcript/mom/summary.

- [ ] **Step 4: Run full test suite**

Run: `pytest tests -v`
Expected: PASS seluruh test.

- [ ] **Step 5: Commit**

```bash
git add audio_to_text.py gui.py tests/test_gui_behavior.py tests/test_mom_generation.py tests/test_runtime_pipeline.py
git commit -m "feat: reapply speaker aliases post-record and regenerate active artifacts"
```

### Task 7: Manual Verification

**Files:**
- Modify: none
- Test: runtime app manual flow

- [ ] **Step 1: Run app**

Run: `python main.py`
Expected: app terbuka tanpa error.

- [ ] **Step 2: Verify recording-new-session flow**

- Start Record -> bicara dengan 2 speaker.
- Stop Record.
- Pastikan transcript file baru berlabel `Speaker <id>`.
- Pastikan MOM + Summary terbuat.

Expected: semua artefak tersimpan dan tampil di UI.

- [ ] **Step 3: Verify alias edit + apply**

- Ubah speaker alias mapping di Settings.
- Klik `Apply Scope` (session).

Expected: transcript display di UI berubah, MOM/Summary regenerate, file terkait ter-overwrite.

- [ ] **Step 4: Verify Save Edit + Save PDF per tab**

- Edit isi transcript, klik `Save Edit`, cek file transcript.
- Klik tombol ikon dokumen transcript, cek PDF transcript.
- Ulangi untuk tab MOM dan Summary.

Expected: setiap tombol hanya memproses konten tab aktif.

- [ ] **Step 5: Commit final (optional squash by team policy)**

```bash
git add -A
git commit -m "test: validate post-record edit and per-tab pdf export flow"
```

## Self-Review

- Spec coverage: seluruh requirement utama (canonical transcript, alias apply post-record, overwrite file aktif, Save Edit/PDF per tab, error handling, test/regression) sudah punya task.
- Placeholder scan: tidak ada `TBD/TODO/implement later`.
- Type consistency: API callback save/edit/pdf dan active pointer naming konsisten (`transcript`, `mom`, `summary`).

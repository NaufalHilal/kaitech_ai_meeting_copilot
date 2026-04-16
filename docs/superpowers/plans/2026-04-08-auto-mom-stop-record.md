# Auto MOM Stop-Record Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Automatically generate and persist MOM after `Stop Record` from full-session transcript, and render it in a new `MOM` tab.

**Architecture:** Add a two-pass OpenAI MOM pipeline in backend (`Topic Mapping` -> `Topic Expansion` -> `Compose`) triggered asynchronously when Assist stops. Persist generated MOM to `mom/*.md` and publish UI updates via a new Qt signal. Keep the UI responsive by scheduling MOM generation in background.

**Tech Stack:** Python 3.10, PyQt5, asyncio, OpenAI Chat Completions API, pytest.

---

## File Structure and Responsibilities

- Modify: `audio_to_text.py`
  - Add MOM signal emission helpers.
  - Add transcript parsing + timestamp normalization.
  - Add OpenAI pass-1/pass-2 prompt builders and calls.
  - Add final MOM composer and file persistence.
  - Trigger async MOM generation after `Stop Record`.
- Modify: `gui.py`
  - Add new `MOM` tab (after `Main`) and read-only viewer.
  - Subscribe to backend MOM signal and render result/error.
- Modify: `main.py`
  - No functional change expected; keep existing callback wiring.
- Create: `tests/test_mom_generation.py`
  - Unit tests for parser, composer, and timestamp formatting.
  - Integration-style tests for stop-record trigger with mocked OpenAI.
- Modify: `tests/test_gui_layout.py`
  - Assert tab order `Main`, `MOM`, `Settings`.
- Modify: `tests/test_gui_behavior.py`
  - Assert `update_mom` updates MOM viewer text.

---

### Task 1: Add Failing Tests for MOM Backend Pipeline

**Files:**
- Create: `tests/test_mom_generation.py`
- Test: `tests/test_mom_generation.py`

- [ ] **Step 1: Write the failing test file**

```python
import asyncio
from pathlib import Path

from audio_to_text import (
    _format_mmss,
    _parse_timestamped_transcript_lines,
    compose_mom_document,
    save_mom_file,
)


def test_format_mmss_from_seconds():
    assert _format_mmss(0) == "00:00"
    assert _format_mmss(101) == "01:41"


def test_parse_timestamped_transcript_lines_extracts_time_and_text():
    text = (
        "[22:01:09] Speaker 1: Top Persahabatanmu yang palsu\n"
        "[22:02:06] Naufal: apa yang menjadi kelemahan Anda"
    )
    rows = _parse_timestamped_transcript_lines(text)
    assert len(rows) == 2
    assert rows[0]["second_of_day"] == (22 * 3600 + 1 * 60 + 9)
    assert "Top Persahabatanmu" in rows[0]["content"]


def test_compose_mom_document_contains_required_sections():
    actions = ["@Andri - Menarik informasi mingguan"]
    decisions = ["Sistem memakai meeting plan terstruktur"]
    details = [
        {
            "start_sec": 0,
            "end_sec": 101,
            "topic_title": "Meeting plan terstruktur",
            "bullets": ["Tujuan rapat wajib didefinisikan", "Entitas peserta harus dicatat"],
        }
    ]
    mom = compose_mom_document(actions, decisions, details)
    assert "Daftar Aksi" in mom
    assert "Keputusan Kunci" in mom
    assert "Rincian Notulen" in mom
    assert "[00:00-01:41] Meeting plan terstruktur" in mom


def test_save_mom_file_writes_markdown(tmp_path):
    out = save_mom_file(tmp_path, "contoh mom")
    assert out.exists()
    assert out.parent.name == "mom"
    assert out.suffix == ".md"
    assert out.read_text(encoding="utf-8") == "contoh mom"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q tests/test_mom_generation.py -v`  
Expected: FAIL with import errors for missing helpers in `audio_to_text.py`.

- [ ] **Step 3: Commit failing tests**

```bash
git add tests/test_mom_generation.py
git commit -m "test: add failing tests for automatic MOM pipeline"
```

---

### Task 2: Implement Core MOM Helpers and Persistence

**Files:**
- Modify: `audio_to_text.py`
- Test: `tests/test_mom_generation.py`

- [ ] **Step 1: Implement minimal helpers to satisfy Task 1 tests**

```python
def _format_mmss(total_seconds: int) -> str:
    safe = max(0, int(total_seconds))
    mm = safe // 60
    ss = safe % 60
    return f"{mm:02d}:{ss:02d}"


def _parse_timestamped_transcript_lines(transcript_text: str) -> list[dict]:
    rows = []
    for line in (transcript_text or "").splitlines():
        line = line.strip()
        if not line.startswith("[") or "]" not in line:
            continue
        ts = line[1:9]  # HH:MM:SS
        content = line[10:].strip()
        hh, mm, ss = [int(x) for x in ts.split(":")]
        rows.append({
            "second_of_day": hh * 3600 + mm * 60 + ss,
            "content": content,
        })
    return rows


def compose_mom_document(actions: list[str], decisions: list[str], details: list[dict]) -> str:
    lines = ["Daftar Aksi"]
    lines.extend([f"- {item}" for item in actions] or ["- @[Belum teridentifikasi] - Belum ada aksi eksplisit"])
    lines.append("")
    lines.append("Keputusan Kunci")
    lines.extend([f"- {item}" for item in decisions] or ["- Belum disebutkan eksplisit"])
    lines.append("")
    lines.append("Rincian Notulen")
    for topic in details:
        header = f"[{_format_mmss(topic['start_sec'])}-{_format_mmss(topic['end_sec'])}] {topic['topic_title']}"
        lines.append(header)
        for bullet in topic.get("bullets", []):
            lines.append(f"- {bullet}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def save_mom_file(base_dir: Path, mom_text: str) -> Path:
    out_dir = Path(base_dir) / "mom"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-mom.md"
    out.write_text(mom_text, encoding="utf-8")
    return out
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest -q tests/test_mom_generation.py -v`  
Expected: PASS.

- [ ] **Step 3: Commit helper implementation**

```bash
git add audio_to_text.py tests/test_mom_generation.py
git commit -m "feat: add MOM formatting, parsing, and persistence helpers"
```

---

### Task 3: Add Two-Pass OpenAI MOM Generation (Topic Mapping + Expansion)

**Files:**
- Modify: `audio_to_text.py`
- Test: `tests/test_mom_generation.py`

- [ ] **Step 1: Add failing test for two-pass orchestration**

Append to `tests/test_mom_generation.py`:

```python
from audio_to_text import generate_mom_from_transcript_text


def test_generate_mom_from_transcript_text_two_pass(monkeypatch):
    calls = {"map": 0, "expand": 0}

    async def fake_topic_map(_):
        calls["map"] += 1
        return [
            {"start_sec": 0, "end_sec": 101, "topic_title": "Meeting plan", "topic_summary": "Plan disiapkan"}
        ]

    async def fake_topic_expand(_rows, _topics):
        calls["expand"] += 1
        return [
            {"start_sec": 0, "end_sec": 101, "topic_title": "Meeting plan", "bullets": ["Tujuan dan peserta ditetapkan"]}
        ]

    monkeypatch.setattr("audio_to_text._openai_map_topics", fake_topic_map)
    monkeypatch.setattr("audio_to_text._openai_expand_topics", fake_topic_expand)

    mom = asyncio.run(generate_mom_from_transcript_text("[22:01:09] Speaker 1: test"))
    assert "Daftar Aksi" in mom
    assert "Keputusan Kunci" in mom
    assert "Rincian Notulen" in mom
    assert calls == {"map": 1, "expand": 1}
```

- [ ] **Step 2: Run targeted test to verify it fails**

Run: `pytest -q tests/test_mom_generation.py -k two_pass -v`  
Expected: FAIL because orchestration functions do not exist yet.

- [ ] **Step 3: Implement two-pass functions in `audio_to_text.py`**

```python
async def _openai_map_topics(transcript_text: str) -> list[dict]:
    prompt = (
        "Petakan transcript menjadi topik berurutan. "
        "Kembalikan JSON list dengan field: start_sec,end_sec,topic_title,topic_summary.\n\n"
        f"Transcript:\n{transcript_text}"
    )
    res = await openai_client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[{"role": "user", "content": prompt}],
    )
    raw = (res.choices[0].message.content or "[]").strip()
    return json.loads(raw)


async def _openai_expand_topics(rows: list[dict], topics: list[dict]) -> list[dict]:
    prompt = (
        "Dari topik berikut, buat rincian notulen per topik dengan bullets. "
        "Kembalikan JSON list: start_sec,end_sec,topic_title,bullets(list string).\n\n"
        f"Rows:\n{json.dumps(rows, ensure_ascii=False)}\n\n"
        f"Topics:\n{json.dumps(topics, ensure_ascii=False)}"
    )
    res = await openai_client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[{"role": "user", "content": prompt}],
    )
    raw = (res.choices[0].message.content or "[]").strip()
    return json.loads(raw)


def _derive_actions_from_topics(topics: list[dict]) -> list[str]:
    return ["@[Belum teridentifikasi] - Tinjau hasil diskusi dan tetapkan owner aksi"]


def _derive_decisions_from_topics(topics: list[dict]) -> list[str]:
    return [t.get("topic_summary", "Belum disebutkan eksplisit") for t in topics[:5]]


async def generate_mom_from_transcript_text(transcript_text: str) -> str:
    rows = _parse_timestamped_transcript_lines(transcript_text)
    topics = await _openai_map_topics(transcript_text)
    expanded = await _openai_expand_topics(rows, topics)
    actions = _derive_actions_from_topics(topics)
    decisions = _derive_decisions_from_topics(topics)
    return compose_mom_document(actions, decisions, expanded)
```

- [ ] **Step 4: Run tests for pass/fail verification**

Run: `pytest -q tests/test_mom_generation.py -v`  
Expected: PASS for two-pass test and helper tests.

- [ ] **Step 5: Commit two-pass logic**

```bash
git add audio_to_text.py tests/test_mom_generation.py
git commit -m "feat: add two-pass OpenAI topic mapping and MOM expansion"
```

---

### Task 4: Trigger MOM Generation Automatically on Stop Record

**Files:**
- Modify: `audio_to_text.py`
- Test: `tests/test_mom_generation.py`

- [ ] **Step 1: Add failing integration test for stop-triggered MOM save**

Append to `tests/test_mom_generation.py`:

```python
def test_finalize_assist_artifacts_generates_and_saves_mom(monkeypatch, tmp_path):
    async def fake_generate(_text):
        return "Daftar Aksi\n- @A - aksi\n\nKeputusan Kunci\n- keputusan\n\nRincian Notulen\n[00:00-00:10] Topik\n- detail\n"

    monkeypatch.setattr("audio_to_text.generate_mom_from_transcript_text", fake_generate)
    transcript_file = tmp_path / "transcripts" / "x-assist.txt"
    transcript_file.parent.mkdir(parents=True, exist_ok=True)
    transcript_file.write_text("[22:00:00] Speaker 1: test", encoding="utf-8")

    from audio_to_text import finalize_assist_artifacts
    out = asyncio.run(finalize_assist_artifacts(tmp_path, transcript_file))
    assert out is not None
    assert out.parent.name == "mom"
    assert "Daftar Aksi" in out.read_text(encoding="utf-8")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q tests/test_mom_generation.py -k finalize_assist_artifacts -v`  
Expected: FAIL because `finalize_assist_artifacts` missing.

- [ ] **Step 3: Implement finalization and runtime trigger**

```python
async def finalize_assist_artifacts(base_dir: Path, transcript_path: Path) -> Path | None:
    if not transcript_path or not transcript_path.exists():
        return None
    transcript_text = transcript_path.read_text(encoding="utf-8")
    if not transcript_text.strip():
        return None
    mom_text = await generate_mom_from_transcript_text(transcript_text)
    mom_path = save_mom_file(base_dir, mom_text)
    bridge.mom_signal.emit(mom_text)
    bridge.assist_status_signal.emit("Assist: MOM Ready")
    return mom_path
```

In `_runtime_loop`, replace immediate transcript flush with:

```python
transcript_path = assist_transcript_recorder.flush(Path("."))
if transcript_path:
    bridge.assist_status_signal.emit("Assist: Generating MOM...")
    asyncio.create_task(finalize_assist_artifacts(Path("."), transcript_path))
```

- [ ] **Step 4: Run tests for this task**

Run: `pytest -q tests/test_mom_generation.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit runtime trigger**

```bash
git add audio_to_text.py tests/test_mom_generation.py
git commit -m "feat: auto-generate MOM asynchronously when record stops"
```

---

### Task 5: Add MOM Tab in GUI and Wire Signal

**Files:**
- Modify: `gui.py`
- Modify: `tests/test_gui_layout.py`
- Modify: `tests/test_gui_behavior.py`

- [ ] **Step 1: Write failing UI tests**

Add to `tests/test_gui_layout.py`:

```python
def test_app_tab_order_includes_mom_after_main():
    _ensure_qapp()
    widget = App()
    assert widget.tabs.tabText(0) == "Main"
    assert widget.tabs.tabText(1) == "MOM"
    assert widget.tabs.tabText(2) == "Settings"
    widget.close()
```

Add to `tests/test_gui_behavior.py`:

```python
def test_update_mom_sets_mom_viewer_text():
    _ensure_qapp()
    widget = App()
    widget.update_mom("MOM final")
    assert widget.mom.toPlainText() == "MOM final"
    widget.close()
```

- [ ] **Step 2: Run UI tests to verify they fail**

Run: `pytest -q tests/test_gui_layout.py tests/test_gui_behavior.py -v`  
Expected: FAIL due to missing MOM tab/widget/method.

- [ ] **Step 3: Implement GUI tab and signal wiring**

In `SignalBridge`:

```python
mom_signal = pyqtSignal(str)
```

In `build_ui()`:

```python
self.tabs.addTab(self._build_main_tab(), "Main")
self.tabs.addTab(self._build_mom_tab(), "MOM")
self.tabs.addTab(self._build_settings_tab(), "Settings")
```

Add tab builder:

```python
def _build_mom_tab(self):
    tab = QWidget()
    layout = QVBoxLayout(tab)
    frame = QFrame()
    frame_layout = QVBoxLayout(frame)
    frame_layout.addWidget(QLabel("MOM"))
    self.mom = QTextEdit()
    self.mom.setReadOnly(True)
    self.mom.setPlaceholderText("Hasil Minutes of Meeting otomatis...")
    frame_layout.addWidget(self.mom)
    layout.addWidget(frame)
    return tab
```

Wire signal in `__init__`:

```python
bridge.mom_signal.connect(self.update_mom)
```

Add updater:

```python
def update_mom(self, text):
    self.mom.setPlainText(text or "")
```

- [ ] **Step 4: Run UI tests**

Run: `pytest -q tests/test_gui_layout.py tests/test_gui_behavior.py -v`  
Expected: PASS.

- [ ] **Step 5: Commit UI MOM tab**

```bash
git add gui.py tests/test_gui_layout.py tests/test_gui_behavior.py
git commit -m "feat: add MOM tab and display generated MOM content"
```

---

### Task 6: Full Verification and Final Polish

**Files:**
- Modify: `audio_to_text.py` (only if fixes needed)
- Modify: `gui.py` (only if fixes needed)
- Test: `tests/test_mom_generation.py`, `tests/test_runtime_pipeline.py`, `tests/test_gui_behavior.py`, `tests/test_gui_layout.py`

- [ ] **Step 1: Run full suite**

Run: `pytest -q`  
Expected: all tests pass.

- [ ] **Step 2: Manual smoke run**

Run app:

```bash
python main.py
```

Manual expected:
- Click `Start Record`, speak, then `Stop Record`.
- `transcripts/*-assist.txt` exists.
- `recordings/*-assist.wav` exists.
- `mom/*-mom.md` exists.
- Tab `MOM` populated automatically.

- [ ] **Step 3: Commit final integration**

```bash
git add audio_to_text.py gui.py tests/test_mom_generation.py tests/test_gui_behavior.py tests/test_gui_layout.py
git commit -m "feat: automatic two-pass MOM generation with MOM tab and file persistence"
```

---

## Self-Review

### 1) Spec Coverage Check

- Trigger otomatis saat `Stop Record`: covered in Task 4.
- Two-pass OpenAI (mapping + expansion): covered in Task 3.
- Struktur MOM wajib 3 section: covered in Task 2 and Task 3 tests.
- Rincian notulen rentang waktu + detail per topik: covered in Task 2/3 composer + tests.
- Tab MOM setelah Main: covered in Task 5.
- Simpan file MOM: covered in Task 2 and Task 4.

### 2) Placeholder Scan

- Tidak ada `TBD/TODO/implement later`.
- Semua task memiliki command verifikasi eksplisit.

### 3) Type/Name Consistency

- `generate_mom_from_transcript_text` digunakan konsisten sebagai async entry.
- `finalize_assist_artifacts` konsisten untuk stop-record trigger.
- `mom_signal` dan `update_mom` konsisten untuk UI rendering.


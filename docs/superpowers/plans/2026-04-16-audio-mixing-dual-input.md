# Audio Mixing Dual Input Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Automatically mix Microphone audio with Virtual Cable audio when "CABLE Output" is selected as the primary input.

**Architecture:** Detect "CABLE" in the selected device name, identify the default Mic, open a secondary PyAudio stream, and use `audioop.add` to mix PCM buffers in the `_runtime_loop`.

**Tech Stack:** Python 3, PyAudio, audioop.

---

### Task 1: Setup and Helper Functions

**Files:**
- Modify: `audio_to_text.py`

- [ ] **Step 1: Add audioop import**
Add `import audioop` at the top of `audio_to_text.py`.

- [ ] **Step 2: Implement _find_secondary_microphone_index**
Create a helper function to find a microphone when a cable is selected.

```python
def _find_secondary_microphone_index(p, primary_index: int | None) -> int | None:
    """Finds a microphone device that is NOT the primary_index."""
    for i in range(p.get_device_count()):
        if i == primary_index:
            continue
        info = p.get_device_info_by_index(i)
        name = str(info.get("name", "")).lower()
        if ("microphone" in name or "internal mic" in name) and info.get("maxInputChannels", 0) > 0:
            return i
    return None
```

- [ ] **Step 3: Commit**
```bash
git add audio_to_text.py
git commit -m "feat: add audioop import and secondary mic lookup helper"
```

---

### Task 2: Update _runtime_loop for Dual Streams

**Files:**
- Modify: `audio_to_text.py`

- [ ] **Step 1: Initialize secondary stream state**
In `_runtime_loop`, add variables for `secondary_stream` and `secondary_index`.

- [ ] **Step 2: Detect if mixing is needed**
Before the `while True` loop or inside as needed, check if the selected device is a "CABLE".

- [ ] **Step 3: Manage secondary stream lifecycle**
Open/close the `secondary_stream` alongside the primary stream when "CABLE" is detected.

- [ ] **Step 4: Implement Mixing Logic**
In the reading section of the loop, if both streams are active, read from both and mix.

```python
# Inside _runtime_loop where data is read:
if meeting_stream and secondary_stream:
    data1 = await loop.run_in_executor(None, meeting_stream.read, CHUNK, False)
    try:
        data2 = await loop.run_in_executor(None, secondary_stream.read, CHUNK, False)
        # Mix buffers (2 = 16-bit depth)
        shared_data = audioop.add(data1, data2, 2)
    except Exception:
        shared_data = data1 # Fallback to single stream if mic fails
else:
    # ... existing single stream logic ...
```

- [ ] **Step 5: Ensure cleanup**
Close `secondary_stream` in the `finally` block and when streams are stopped.

- [ ] **Step 6: Commit**
```bash
git add audio_to_text.py
git commit -m "feat: implement dual stream mixing in runtime loop"
```

---

### Task 3: Verification and Error Handling

**Files:**
- Modify: `audio_to_text.py`

- [ ] **Step 1: Add logging/status updates**
Emit a status signal if mixing is active or if the secondary mic fails to open.

- [ ] **Step 2: Verify with mock/manual check**
Since automated testing of hardware streams is hard, add a debug print to confirm "Mixing Mic [index] with Cable [index]" appears in console.

- [ ] **Step 3: Commit**
```bash
git add audio_to_text.py
git commit -m "feat: add status logging for audio mixing"
```

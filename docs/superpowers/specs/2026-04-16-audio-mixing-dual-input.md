# Design: Audio Mixing Dual Input (Mic + Virtual Cable)

This design implements an automatic "Dual Mode" for audio capture. When a user selects a Virtual Cable (e.g., "CABLE Output") as their primary input device, the application will automatically attempt to open the default Microphone as a secondary input and mix them in real-time.

## Problem Statement
Users recording meetings via virtual cables (to capture system/browser audio) often lose their own voice because the app is only listening to the virtual output. Manually mixing these requires external software like Voicemeeter, which adds complexity.

## Proposed Solution
Automate the mixing process within the application's runtime loop.

### 1. Device Identification
We need to distinguish between "System/Cable" devices and "Microphone" devices.
- **Primary Device:** The one selected in the Settings tab.
- **Auto-Secondary:** If the primary's name contains "CABLE", search for a device containing "Microphone" or "Internal Mic" that is NOT the primary device.

### 2. Runtime Loop Modification (`_runtime_loop` in `audio_to_text.py`)
The loop currently manages `meeting_stream` and `assist_stream`. We will extend this:

- **State Management:** Track if a secondary stream is needed and active.
- **Mixing Logic:**
    - Use `audioop.add(fragment1, fragment2, 2)` to merge PCM buffers.
    - Handle potential `audioop` exceptions or buffer size mismatches.
    - Both streams must use the same `FORMAT` (paInt16), `CHANNELS` (1), and `RATE` (44100).

### 3. Error Handling
- If the Microphone fails to open (busy or not found), the app should fall back to recording ONLY the Virtual Cable and log the error to the UI status.
- Ensure proper cleanup of both streams on stop.

## Components

### `AudioMixer` Helper (Internal to `audio_to_text.py`)
A utility to handle the `audioop` mixing and buffer alignment.

### `_runtime_loop` Updates
- Detect "CABLE" in `meeting_input_index` name.
- Open `secondary_mic_stream`.
- Read from both, mix, and pass to `meeting_controller` and `assist_provider`.

## Success Criteria
- [ ] User selects "CABLE Output" in settings.
- [ ] User speaks into the Mic and plays audio on the PC.
- [ ] The resulting `.wav` file contains both voices.
- [ ] The Deepgram transcript contains both voices.
- [ ] Selecting a standard Microphone (not CABLE) does NOT trigger secondary mixing.

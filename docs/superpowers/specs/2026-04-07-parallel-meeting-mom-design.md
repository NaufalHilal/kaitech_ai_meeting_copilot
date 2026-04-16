# Parallel Deepgram Assist + Meeting MOM Design

**Date:** 2026-04-07  
**Status:** Approved in-chat, pending written-spec review

## 1. Goal
Memisahkan alur realtime assist (Deepgram) dari alur rekam meeting (AssemblyAI -> OpenAI MOM), sehingga:
- Deepgram tetap manual start/stop untuk membantu jawab pertanyaan interviewer.
- AssemblyAI merekam percakapan penuh selama sesi meeting.
- MOM hanya diproses 1x saat meeting berhenti.
- Audio meeting disimpan ke file lokal.

## 2. Scope
### In scope
- Dua lifecycle independen: `Meeting` dan `Assist`.
- Panel UI baru khusus MOM.
- Simpan file audio recording, transcript AssemblyAI, dan MOM.
- Prompt MOM formal, bullet points, fokus keputusan + action items.

### Out of scope
- Speaker diarization lokal non-AssemblyAI.
- Live streaming MOM incremental saat meeting berjalan.
- Otomasi deteksi siapa interviewer vs user pada pipeline assist.

## 3. User Experience
### Controls
- Tombol `Start/Stop Meeting` (global recording + MOM pipeline).
- Tombol `Start/Stop Assist` (Deepgram realtime only).

### Panels
- Panel `Transcript` (existing).
- Panel `AI Assist` (existing).
- Panel `MOM` (new, read-only).

### Status chips/labels
- Meeting: `Idle`, `Recording`, `Processing`, `Done`, `Error`.
- Assist: `Idle`, `Listening`, `Error`.

Kedua status harus independen. Error Assist tidak menghentikan Meeting.

## 4. Architecture
### 4.1 Runtime components
- `MeetingController`
  - Start/stop lifecycle meeting.
  - Menulis WAV lokal selama meeting aktif.
  - Menjalankan transcribe AssemblyAI saat stop.
  - Menjalankan 1x OpenAI request untuk format MOM.
- `AssistController`
  - Start/stop Deepgram realtime independen.
  - Mengirim transcript realtime ke UI + AI assist existing flow.
- `AudioFanout`
  - Satu source audio stream.
  - Fan-out chunk ke:
    - Meeting recorder (saat meeting ON)
    - Deepgram sender (saat assist ON)

### 4.2 End-to-end flow
1. User klik `Start Meeting`.
2. Sistem baca chunk audio kontinu.
3. Setiap chunk disimpan ke WAV meeting.
4. Jika `Assist ON`, chunk yang sama juga dikirim ke Deepgram.
5. User klik `Stop Meeting`.
6. WAV difinalisasi.
7. File audio ditranscribe oleh AssemblyAI (batch mode).
8. Transcript panjang dikirim sekali ke OpenAI untuk MOM.
9. MOM ditampilkan di panel MOM.
10. Transcript + MOM disimpan ke file.

## 5. External API usage
### 5.1 AssemblyAI (batch transcript)
Gunakan endpoint transcript dengan opsi:
- `speaker_labels=True`
- `auto_chapters=True`
- `summarization=True`

Polling status sampai `completed`, lalu ambil text transcript.

### 5.2 OpenAI (single request at meeting stop)
Prompt rules wajib:
- Gunakan bahasa formal Indonesia.
- Output bullet points.
- Ringkas, tidak terlalu panjang.
- Fokus pada keputusan dan action items.
- Struktur wajib:
  - Topik
  - Ringkasan
  - Poin Diskusi
  - Keputusan
  - Action Items

## 6. Output artifacts
- Audio recording:
  - `recordings/YYYYMMDD-HHMMSS-meeting.wav`
- Transcript AssemblyAI:
  - `transcripts/YYYYMMDD-HHMMSS-assembly.txt`
- MOM output:
  - `mom/YYYYMMDD-HHMMSS-mom.md`

Semua direktori dibuat otomatis jika belum ada.

## 7. Error handling
- Deepgram error -> set `Assist=Error`; Meeting tetap lanjut.
- Meeting stop tetapi AssemblyAI gagal -> WAV tetap tersimpan, status `Meeting=Error`, tampilkan pesan di panel MOM.
- AssemblyAI sukses tetapi OpenAI gagal -> transcript tetap disimpan, status `Meeting=Error`, tampilkan pesan kegagalan formatting MOM.
- Retry polling AssemblyAI dengan interval tetap dan timeout yang terukur.

## 8. Testing strategy (for implementation phase)
- Unit tests:
  - Filename/path generator output benar.
  - Prompt builder MOM memuat semua instruksi wajib.
  - State transition Meeting dan Assist independen.
- Integration-style tests (mocked network):
  - Stop Meeting memicu tepat 1 call OpenAI.
  - Assist toggle tidak memutus recording Meeting.
  - Artifact files dibuat sesuai alur sukses/error.
- UI tests:
  - Panel MOM tersedia dan bisa ter-update.
  - Dua tombol kontrol tidak saling override state.

## 9. Security and config notes
- API key tidak boleh hardcoded di source.
- Semua key dipindah ke environment variable:
  - `DEEPGRAM_API_KEY`
  - `ASSEMBLYAI_API_KEY`
  - `OPENAI_API_KEY`

## 10. Acceptance criteria
- User bisa menjalankan Meeting recording terpisah dari Assist.
- Assist bisa on/off manual tanpa menghentikan Meeting recording.
- Saat Stop Meeting, OpenAI dipanggil tepat 1x untuk MOM.
- Audio WAV, transcript, dan MOM tersimpan dengan nama timestamp.
- MOM muncul di panel khusus UI dengan format yang ditentukan.
- Error pada satu pipeline tidak menjatuhkan pipeline lain.

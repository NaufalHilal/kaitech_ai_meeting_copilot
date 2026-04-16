# Speaker Alias Post-Record Editing Design

Date: 2026-04-12
Project: `audio_to_text`
Owner: Codex + Naufal

## 1. Goal

Menambahkan fitur koreksi hasil setelah recording selesai, agar user bisa memperbaiki alias speaker yang tertukar dan mengedit hasil akhir langsung dari UI, dengan dampak konsisten ke:

- Transcript
- MOM
- Summary

Sistem harus meng-overwrite file hasil sesi aktif (bukan membuat versi baru) dan memperbarui tampilan UI.

## 2. Scope

### In Scope

- Berlaku untuk recording baru setelah fitur ini dirilis.
- Transcript sumber disimpan dengan label speaker stabil (`Speaker <id>`), bukan alias final.
- Alias mapping menjadi layer presentasi untuk UI dan generator artefak.
- Edit manual isi `Transcript`, `MOM`, dan `Summary` langsung dari tab masing-masing.
- Tombol `Save Edit` per tab untuk overwrite file artefak sesi aktif.
- Tombol `Save PDF` per tab (ikon dokumen saja) untuk ekspor konten tab yang sedang dipakai.
- Update UI status saat sukses/gagal.

### Out of Scope

- Migrasi file lama dari recording sebelum fitur ini.
- Versioning/riwayat edit (undo multi-versi lintas sesi).
- Export gabungan semua tab ke satu PDF.

## 3. Functional Requirements

1. Setelah stop recording, transcript sesi aktif harus tetap dapat diolah ulang berdasarkan speaker ID stabil.
2. User dapat mengubah speaker alias mapping di Settings, lalu apply ke sesi berjalan.
3. Perubahan alias mapping harus memperbarui:
- tampilan transcript di UI (render alias terbaru)
- hasil regenerasi MOM
- hasil regenerasi Summary
- file transcript/MOM/summary sesi aktif (overwrite)
4. Tab `Main` (Transcript), `MOM`, dan `Summary` masing-masing memiliki dua tombol:
- `Save Edit`
- tombol ikon dokumen (`Save PDF`, tanpa teks)
5. Tombol `Save Edit` di suatu tab hanya menyimpan isi tab itu ke file terkait sesi aktif.
6. Tombol ikon dokumen di suatu tab hanya mengekspor isi tab itu ke PDF terkait.
7. Jika file sesi aktif belum tersedia, sistem menampilkan error status ringkas dan tidak crash.

## 4. Architecture

### 4.1 Data Representation

- `Canonical transcript line`: `[HH:MM:SS] Speaker <id>: <utterance>`
- `Displayed transcript line`: `[HH:MM:SS] <alias_or_fallback>: <utterance>`
- Alias fallback: jika mapping kosong, gunakan `Speaker <id>`.

### 4.2 Runtime Session Pointers

Tambahkan pointer file sesi aktif di runtime:

- `current_transcript_path`
- `current_mom_path`
- `current_summary_path`

Pointer diperbarui saat pipeline finalize selesai membuat artefak.

### 4.3 UI Composition

- Transcript editor dibuat editable.
- Di bawah editor tiap tab, tambahkan action row:
- `Save Edit` button
- `Save PDF` icon-only button
- Ikon dokumen memakai ikon standar Qt (`QStyle.SP_FileIcon`).

## 5. Data Flow

### 5.1 Post-recording Normal Flow

1. Runtime menyimpan transcript canonical (speaker stabil) ke file transcript sesi aktif.
2. Runtime generate MOM + Summary dari transcript canonical.
3. Runtime simpan path file hasil ke session pointers.
4. UI menampilkan transcript versi display (alias mapping aktif), serta MOM dan Summary.

### 5.2 Alias Update Flow (after recording)

1. User ubah alias mapping di Settings, klik Apply.
2. Sistem memuat transcript canonical sesi aktif.
3. Sistem rerender transcript display ke UI sesuai mapping terbaru.
4. Sistem regenerasi MOM + Summary dari transcript canonical yang sama.
5. Sistem overwrite file transcript/MOM/summary sesi aktif.
6. UI status menunjukkan hasil update.

### 5.3 Manual Edit Flow per Tab

- Transcript tab `Save Edit`:
- simpan isi transcript editor ke file transcript sesi aktif (overwrite)
- update viewer tetap sinkron

- MOM tab `Save Edit`:
- simpan isi MOM editor ke file MOM sesi aktif (overwrite)

- Summary tab `Save Edit`:
- simpan isi Summary editor ke file summary sesi aktif (overwrite)

### 5.4 Save PDF Flow per Tab

- Tombol PDF di tab `Main` -> ekspor isi transcript editor ke PDF transcript.
- Tombol PDF di tab `MOM` -> ekspor isi editor MOM ke PDF MOM.
- Tombol PDF di tab `Summary` -> ekspor isi editor summary ke PDF summary.

Nama file PDF:
- berbasis file sumber tab aktif, suffix `-edited.pdf`.
- contoh: `20260412-101010-assist-edited.pdf`, `...-mom-edited.pdf`, `...-summary-edited.pdf`.

## 6. File Persistence Rules

- Transcript source canonical selalu disimpan plain text UTF-8.
- `Save Edit` selalu overwrite file target sesi aktif.
- `Save PDF` tidak overwrite file `.md/.txt`; hanya membuat/overwrite `.pdf` target.
- Lokasi PDF mengikuti folder artefak tab terkait (`transcripts/`, `mom/`, `summaries/`).

## 7. Error Handling

1. Session pointer kosong:
- tampilkan status `...: No active file`.
- aksi simpan/export dibatalkan aman.

2. Gagal write file:
- tampilkan status error ringkas dengan penyebab.
- tidak menutup aplikasi.

3. Konten kosong:
- `Save Edit` tetap diizinkan (overwrite kosong), dengan warning status.
- `Save PDF` menghasilkan PDF kosong/nyaris kosong sesuai isi editor.

## 8. Testing Strategy (TDD)

### Unit Tests

- parser/renderer canonical speaker label <-> display alias.
- resolusi fallback alias saat mapping tidak lengkap.
- helper penentuan nama/path PDF per tab.

### GUI Behavior Tests

- tombol `Save Edit` di tiap tab menulis ke file target yang benar.
- tombol `Save PDF` di tiap tab membuat PDF berisi konten tab aktif.
- alias apply memicu rerender transcript + regenerate MOM/summary.

### Regression Tests

- alur start/stop recording tetap berjalan.
- generation artefak setelah stop recording tetap sukses.
- tab order tetap: `Main`, `MOM`, `Summary`, `Settings`.

## 9. Risks and Mitigations

1. Ambiguitas transcript edit manual vs canonical format:
- mitigasi: helper normalisasi dan validasi baris saat `Save Edit` transcript.

2. Ketergantungan PDF engine Qt di environment:
- mitigasi: fallback error message yang jelas jika komponen Qt PDF tidak tersedia.

3. Inkonistensi antara UI content dan file pointer aktif:
- mitigasi: source-of-truth pointer diperbarui atomik tiap finalize/save sukses.

## 10. Implementation Notes

- Perubahan ini disengaja hanya untuk recording baru.
- File lama sebelum fitur ini tidak dimodifikasi otomatis.
- Tidak ada migrasi data historis.

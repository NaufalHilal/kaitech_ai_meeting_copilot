# Auto MOM Generation Design (Stop Record Trigger)

Date: 2026-04-08
Project: `audio_to_text`
Owner: Codex + Naufal

## 1. Goal

Menambahkan fitur pembuatan Minutes of Meeting (MOM) otomatis saat tombol `Stop Record` ditekan, berbasis keseluruhan transcript sesi, dengan keluaran:

- Daftar Aksi
- Keputusan Kunci
- Rincian Notulen

Bagian `Rincian Notulen` wajib menggunakan chunking per topik pembicaraan dengan rentang waktu dan penjelasan detail bertingkat.

## 2. Scope

### In Scope

- Trigger otomatis generate MOM pada stop Assist recording.
- Menambah tab `MOM` di UI, tepat setelah tab `Main`.
- Pipeline OpenAI dua tahap:
  - Pass 1: pemetaan topik + rentang waktu.
  - Pass 2: perluasan narasi detail per topik.
- Penyimpanan hasil MOM ke file `mom/YYYYMMDD-HHMMSS-mom.md`.
- Menampilkan hasil MOM final di tab MOM.
- Status proses di UI (`Generating MOM...`, `MOM Ready`, `MOM Error`).

### Out of Scope

- Edit manual MOM di UI.
- Streaming incremental MOM saat recording masih berjalan.
- Integrasi eksternal (AssemblyAI / knowledge base eksternal).

## 3. Functional Requirements

1. Saat user menekan `Stop Record`, sistem wajib:
- menutup rekaman audio assist.
- menyimpan transcript keseluruhan sesi (sudah ada).
- memulai proses generate MOM otomatis.

2. MOM akhir wajib memiliki tiga section utama:
- `Daftar Aksi`
- `Keputusan Kunci`
- `Rincian Notulen`

3. `Rincian Notulen` wajib:
- berbasis topik pembicaraan (bukan potongan kalimat acak).
- punya rentang waktu format `[MM:SS-MM:SS]`.
- punya judul topik per blok.
- punya bullet dan sub-bullet penjelasan seperti contoh pengguna.

4. `Daftar Aksi` wajib berformat:
- `- @<owner> - <aksi konkrit>`

5. Jika identitas owner tidak eksplisit di transcript:
- gunakan placeholder aman (contoh `@[Speaker 1]` atau `@[Belum teridentifikasi]`).

## 4. Architecture

### 4.1 Components

- `MomGenerator` (orchestrator async)
- `TopicMapper` (OpenAI Pass 1)
- `TopicExpander` (OpenAI Pass 2)
- `MomComposer` (format final markdown)
- `MomPersistence` (write file + emit signal UI)

### 4.2 Data Flow

1. `Stop Record` dipicu dari UI.
2. Runtime menutup provider + audio recorder + flush transcript.
3. Runtime memanggil `MomGenerator.generate_from_transcript(path)`.
4. Pass 1 menghasilkan topik terstruktur (JSON).
5. Pass 2 memperkaya setiap topik.
6. Composer menyusun 3 section final.
7. Hasil:
- diemit ke UI tab MOM.
- disimpan ke `mom/*.md`.

## 5. Two-Pass OpenAI Strategy

### Pass 1: Topic Mapping

Input:
- keseluruhan transcript yang memiliki timestamp dan speaker label.

Output JSON per topic:
- `start_sec` (int)
- `end_sec` (int)
- `topic_title` (str)
- `topic_summary` (str)
- `confidence` (optional float)

Rules:
- urutan waktu meningkat.
- topik tidak overlap besar.
- topik tanpa isi substansial dibuang.

### Pass 2: Topic Expansion

Input:
- data topik hasil Pass 1.
- potongan transcript relevan per topik.

Output per topic:
- narasi bullet bertingkat untuk section `Rincian Notulen`.
- detail keputusan, argumen, clarifikasi, dan next context bila ada.

Guardrails:
- hanya gunakan informasi dari transcript.
- jika data tidak eksplisit, tulis "belum disebutkan eksplisit".

## 6. MOM Output Template

```md
Daftar Aksi
- @Andri - ...
- @Aga - ...
- @[Speaker 1] - ...

Keputusan Kunci
- ...
- ...

Rincian Notulen
[00:00-01:41] <Topik 1>
- ...
  - ...

[01:54-04:44] <Topik 2>
- ...
  - ...
```

## 7. UI Changes

1. Urutan tab menjadi:
- `Main`
- `MOM`
- `Settings`

2. Tab MOM:
- `QTextEdit` read-only untuk menampilkan MOM final.

3. Status:
- ketika generate dimulai: `Assist: Generating MOM...`
- sukses: `Assist: MOM Ready`
- gagal: `Assist: MOM Error (<short reason>)`

## 8. Persistence

- Transcript: tetap di `transcripts/YYYYMMDD-HHMMSS-assist.txt`.
- Audio: tetap di `recordings/YYYYMMDD-HHMMSS-assist.wav`.
- MOM: baru di `mom/YYYYMMDD-HHMMSS-mom.md`.

Jika gagal total:
- simpan `mom/YYYYMMDD-HHMMSS-mom-error.md`.

## 9. Error Handling

1. Pass 1 gagal:
- retry 1x dengan prompt lebih ringkas.

2. Pass 2 gagal sebagian topic:
- fallback ke `topic_summary` dari Pass 1 untuk topic terkait.

3. OpenAI unavailable:
- tetap simpan file error MOM.
- UI status menandai error.

## 10. Non-Functional Constraints

- Pipeline MOM tidak memblok interaksi UI utama (async flow).
- Durasi proses harus terukur (log durasi).
- Prompt dan output harus bahasa Indonesia formal.

## 11. Test Strategy

### Unit

- format waktu `MM:SS`.
- normalisasi/merge topic.
- validasi parser JSON pass 1.
- composer memastikan 3 section wajib.

### Integration (mock OpenAI)

- stop record memicu pipeline MOM.
- tab MOM menerima hasil.
- file `mom/*.md` terbuat.

### UI Regression

- urutan tab benar (`Main`, `MOM`, `Settings`).
- transisi status generate/sukses/error benar.

## 12. Risks and Mitigations

1. Transcript panjang:
- pre-chunk sebelum pass 1, lalu merge topic timeline.

2. Halusinasi:
- guardrail prompt + fallback frasa "belum disebutkan eksplisit".

3. Format drift:
- composer lokal final memastikan template final selalu valid.


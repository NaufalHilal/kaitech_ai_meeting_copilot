# Compact UI Two-Tab Design (Main + Settings)

**Date:** 2026-04-07  
**Status:** Approved in-chat (option 1), pending written-spec review

## 1. Goal
Membuat UI lebih compact dengan memindahkan konfigurasi `Input Device` dan `Knowledge & Behaviour` ke tab terpisah, sehingga alur operasional meeting/interview tetap fokus di tab utama.

## 2. Scope
### In scope
- Ubah layout UI menjadi 2 tab:
  - `Main`
  - `Settings`
- Pindahkan seluruh kontrol settings berikut ke tab `Settings`:
  - Meeting/Assist input device + refresh
  - Behaviour scope global/session
  - Prompt/notes + checkbox assembly flags + tombol apply/save/reload/reset
- Pertahankan fungsi runtime/callback yang sudah ada (tanpa mengubah behavior backend).

### Out of scope
- Redesign visual tema besar.
- Perubahan pipeline audio/transkripsi.
- Menambah fitur baru di luar relokasi komponen UI.

## 3. User Experience
### Tab Main
- Menampilkan:
  - Status `Meeting` dan `Assist`
  - Tombol `Start/Stop Meeting`, `Start/Stop Assist`, `Clear`
  - Panel `Transcript`, `AI Assist`, `MOM`
- Tidak menampilkan control settings lanjutan agar tampilan ringkas.

### Tab Settings
- Section `Input Device`:
  - Dropdown `Meeting Input`
  - Dropdown `Assist Input` (+ opsi `Use same as Meeting`)
  - Tombol `Refresh Devices`
- Section `Knowledge & Behaviour`:
  - Dropdown scope (`session`/`global`)
  - Textarea `Assist System Prompt`
  - Textarea `MOM Instruction`
  - Textarea `Assembly Notes`
  - Checkbox `speaker_labels`, `auto_chapters`
  - Tombol `Apply Scope`, `Save Global`, `Global -> Session`, `Reset Session`, `Reload Global`

## 4. Architecture / UI Structure
- Gunakan `QTabWidget` sebagai root konten utama.
- `build_ui()` dipecah menjadi:
  - `_build_main_tab()`
  - `_build_settings_tab()`
- Semua widget settings tetap dibuat sebagai atribut class yang sama agar callback existing tidak berubah.
- Wiring callback di `main.py` tetap sama; hanya lokasi render widget yang berubah.

## 5. Data Flow & Behaviour
- Data flow config (`load/apply/save/reset`) tetap sama dengan implementasi saat ini.
- Flow refresh devices tetap sama.
- Start/stop meeting dan assist tidak dipengaruhi perpindahan tab.

## 6. Testing Strategy
- Update test layout:
  - Verifikasi `QTabWidget` tersedia dengan 2 tab (`Main`, `Settings`).
  - Verifikasi komponen core muncul di tab yang benar.
- Update test behavior:
  - Fungsi callback settings tetap terpanggil walau widget berada di tab settings.
  - Fungsi start/stop tetap berjalan dari tab main.

## 7. Acceptance Criteria
- UI memiliki tepat 2 tab: `Main` dan `Settings`.
- Tab `Main` berisi kontrol operasional + output panel saja.
- Tab `Settings` berisi input device + knowledge/behaviour control.
- Semua fungsi existing (start/stop, refresh devices, load/apply/save config) tetap bekerja.
- Test suite tetap hijau.

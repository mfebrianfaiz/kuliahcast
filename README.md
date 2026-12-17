# KuliahCast

Mengubah materi kuliah (.txt, .pdf, .docx) menjadi audio per bab yang ringkas, hemat kuota, dan aman.

## Alur pemakaian

1. **Unggah** dokumen, atur tingkat ringkasan, dan (opsional) cara membagi bab.
2. **Tinjau bab**: ganti judul, buang bab, atau gabungkan ke bab di atasnya. Judul materi dipakai sebagai nama file unduhan.
3. **Dengarkan**: beberapa bab dibuat bersamaan, dan bab yang sudah siap langsung bisa diputar atau diunduh
   (nama file: `<judul materi> - 01 <judul bab>.ogg`).

## Menjalankan

Syarat: Python 3.11+ dan **FFmpeg** terpasang (`ffmpeg -version`).

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:create_app --factory --reload
```

Buka http://127.0.0.1:8000. Suara default memakai `edge-tts` (butuh internet).
Untuk mesin offline: pasang `espeak-ng` lalu jalankan dengan `KC_TTS_ENGINE=espeak`.

## Pengujian

```bash
pytest
```

Pengujian memakai TTS tiruan, jadi tidak butuh internet; hanya FFmpeg.

## Empat modul sistem multimedia

| Modul | Berkas | Isi |
|---|---|---|
| Akuisisi & Pengolahan | `extraction.py`, `cleaning.py`, `segmentation.py`, `summarization.py`, `speech_text.py`, `tts.py`, `audio.py` | Baca dokumen (gaya Heading Word dan bookmark PDF dipakai sebagai bab), bersihkan teks, bagi bab di batas paragraf, ringkas, buat suara, normalisasi, potong hening |
| Kompresi | `audio.py`, `pipeline.py` | Opus 24/48/96 kbps per bab, tabel rasio ukuran vs WAV |
| Distribusi | `delivery.py`, `api/routes.py`, `static/app.js` | Audio per bab, pilihan bitrate otomatis sesuai jaringan |
| Keamanan | `crypto.py`, `watermark.py`, `delivery.py` | AES-256-GCM saat disimpan; watermark unik per pendengar dengan kunci rahasia server |

## Struktur

```
app/
  config.py        pengaturan (env KC_*)
  main.py          perakitan aplikasi (create_app)
  api/routes.py    endpoint HTTP (validasi saja)
  core/            logika bisnis, tanpa ketergantungan ke web
  static/          antarmuka web
tests/
```

## Endpoint

- `POST /api/jobs` (file, ratio, mode `auto|words|single`, words) -> `{id}`; dokumen dianalisis lalu menunggu di status `review`
- `GET /api/jobs/{id}` -> status, daftar bab hasil analisis (`outline`), dan hasil per bab (`chapters`)
- `POST /api/jobs/{id}/start` (daftar bab yang dipilih, judul materi) -> mulai membuat audio
- `GET /api/jobs/{id}/chapters/{n}/audio[/nama]?bitrate=48&listener=budi&download=1` -> audio Ogg/Opus, mendukung Range (watermark bila `listener` diisi)
- `POST /api/watermark/detect` (file, candidates) -> skor tiap kandidat

## Batasan yang diketahui

- Belum ada akun/login. `listener` masih parameter bebas; ganti dengan ID dari sesi login.
- Status pekerjaan disimpan di memori (hilang saat server restart).
- PDF hasil scan belum didukung (butuh OCR).
- Dokumen tanpa struktur (tanpa Heading/bookmark) dibagi dengan tebakan pola judul; gunakan pratinjau bab untuk memperbaikinya.
- Tabel di PDF tetap terbaca sebagai teks biasa (di DOCX, tabel dilewati).
- Watermark andal pada Opus >= 48 kbps; pada 24 kbps skornya turun di bawah ambang (uji sintetis: 6,1 vs ambang 7).
- Kunci di `data/*.key` dibuat otomatis. Jangan di-commit dan cadangkan; tanpa `vault.key`, audio tersimpan tidak bisa dibuka.

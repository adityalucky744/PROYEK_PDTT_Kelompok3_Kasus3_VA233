# SIPPJ Provinsi Bali

Sistem Informasi Pelaporan Warga dan Pendukung Keputusan Prioritas Pemeliharaan Jalan pada Dinas Pekerjaan Umum dan Penataan Ruang (PUPR) Provinsi Bali.

Proyek Kelompok Mata Kuliah **Pengolahan Data Tidak Terstruktur (PDTT)** — Semester Ganjil 2026/2027  
Program Studi Sistem Informasi, **ITB STIKOM Bali**  
Dosen Pengampu: **Ir. Putu Adi Guna Permana, S.Kom., M.Kom., IPM, ASEAN Eng.**

## Akses Langsung Sistem Web (GitHub Pages)

- **URL Aplikasi Live**: [https://adityalucky744.github.io/PROYEK_PDTT_Kelompok3_Kasus3_VA233/](https://adityalucky744.github.io/PROYEK_PDTT_Kelompok3_Kasus3_VA233/)

## Anggota Kelompok 3 (Studi Kasus 3)

| No | NIM | Nama Mahasiswa | Pembagian Tugas |
| :-: | :-: | :--- | :--- |
| 1 | 240030148 | LUCKY KRISNA ADITYA | Penyusunan kode eksperimen Notebook Google Colab (.ipynb), pembangunan sistem aplikasi web dan integrasi NoSQL/REST API, penyusunan laporan akhir, serta penyusunan artikel ilmiah |
| 2 | 240030219 | KOMANG PUTRI SINTA | Penyusunan naskah artikel ilmiah format jurnal beserta kajian pustaka dan pembahasan hasil evaluasi, serta perancangan materi salindia presentasi proyek (PPT) |
| 3 | 240030443 | DADANG IRAWAN | Pencarian sumber dataset citra jalan, pengolahan dataset mentah empat kelas, kurasi dan penyeimbangan dataset menjadi 750 citra tiga kelas, penyusunan artikel ilmiah, serta pembuatan salindia presentasi (PPT) |

## Sumber Dataset dan Lisensi

- **Sumber Dataset**: [Road Damage Classification and Assessment — Kaggle](https://www.kaggle.com/datasets/prudhvignv/road-damage-classification-and-assessment)
- **Lisensi**: EU ODP Legal Notice (*European Union Open Data Portal*)
- **Dataset Mentah (4 Kelas)**: [Google Drive Kelompok 3](https://drive.google.com/drive/folders/1cfCwhp2S0oFPwQMQCDnJoXfnFLdWbrwK?usp=sharing)
- **Dataset Terkurasi (3 Kelas, 750 Citra)**: [Google Drive Kelompok 3](https://drive.google.com/drive/folders/1Agi4eaMgmLMtEsn2JD-Xha--oRPJAXB1?usp=sharing) (`baik`, `rusak_ringan`, `rusak_berat`)

## Struktur Proyek

```text
.
├── app.py                                                  # Server utama Flask & rute REST API
├── backend/
│   ├── auth.py                                             # Autentikasi sesi & hak akses peran (Warga / Petugas PUPR)
│   ├── bali_regions.py                                     # Data geospasial 9 Kab/Kota & 57 Kecamatan Provinsi Bali
│   ├── database.py                                         # Koneksi MongoDB, koleksi NoSQL, agregasi IPPK, & backup
│   ├── inference_engine.py                                 # Pipeline CLAHE, HOG, Grad-CAM, & inferensi multi-model
│   ├── middleware.py                                       # Validasi input, rate limiter, & pencatatan audit log API
│   ├── models_arch.py                                      # Definisi arsitektur Custom CNN & MobileNetV2
│   └── privacy.py                                          # Anonimisasi SHA-256 pelapor, sensor PII, & pembersihan EXIF
├── data/
│   └── mongodb_local_store.json                            # Penyimpanan lokal persisten (315 laporan jalan se-Bali)
├── models/                                                 # Bobot model terlatih (.pt, .joblib) & metadata evaluasi
├── static/                                                 # Aset CSS, JS, SVG, grafik evaluasi, & citra laporan
├── templates/
│   ├── login.html                                          # Halaman login pengguna
│   └── index.html                                          # Antarmuka dashboard, pelaporan, & pemeliharaan
├── PROYEK_PDTT_Kelompok3_Kasus3_Deteksi_Jalan_Bali.ipynb   # Notebook Google Colab eksperimen & pelatihan model
├── train_from_notebook_pipeline.py                         # Skrip pelatihan ulang model secara lokal
├── populate_diverse_bali_reports.py                        # Skrip pengisian data laporan jalan dari dataset
├── requirements.txt                                        # Daftar dependensi Python
└── .env.example                                            # Contoh konfigurasi variabel lingkungan
```

## Cara Menjalankan Aplikasi

1. Clone repositori dan masuk ke direktori proyek:
   ```bash
   git clone https://github.com/adityalucky744/PROYEK_PDTT_Kelompok3_Kasus3_VA233.git
   cd PROYEK_PDTT_Kelompok3_Kasus3_VA233
   ```
2. Buat dan aktifkan *virtual environment*, lalu pasang dependensi:
   ```powershell
   python -m venv venv
   .\venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. *(Opsional)* Salin `.env.example` menjadi `.env` apabila ingin menghubungkan aplikasi ke klaster **MongoDB Atlas** atau server MongoDB lokal melalui `MONGO_URI`. Jika dikosongkan, sistem otomatis menggunakan penyimpanan NoSQL lokal persisten pada `data/mongodb_local_store.json`.
4. Jalankan server aplikasi:
   ```powershell
   python app.py
   ```
5. Buka browser dan akses `http://127.0.0.1:5000`.

## Akun Login Uji Coba

| Peran | Username | Password | Cakupan Menu |
| :--- | :--- | :--- | :--- |
| **Warga** | `warga.bali` | `warga2026` | Dashboard, Lapor Jalan, Data Laporan (baca-saja) |
| **Petugas PUPR** | `petugas.pupr` | `puprbali2026` | Akses penuh 5 menu (termasuk ubah status perbaikan, Evaluasi Model, & Pemeliharaan) |
| **Petugas Teknis** | `240030148` / `240030219` / `240030443` | `puprbali2026` | Akses penuh 5 menu |

## Daftar Endpoint REST API

| Method | Endpoint | Hak Akses | Keterangan |
| :---: | :--- | :---: | :--- |
| `POST` | `/api/auth/login` | Publik | Autentikasi akun Warga atau Petugas PUPR |
| `POST` | `/api/auth/logout` | Login | Mengakhiri sesi pengguna aktif |
| `GET` | `/api/auth/session` | Publik | Memeriksa status sesi login aktif |
| `POST` | `/api/predict` | Warga & Petugas | Unggah foto jalan + koordinat Bali, jalankan prediksi AI, dan simpan ke MongoDB |
| `GET` | `/api/reports` | Warga & Petugas | Daftar laporan kerusakan jalan dengan filter wilayah, tingkat kerusakan, dan status |
| `GET` | `/api/reports/<tiket_id>` | Warga & Petugas | Detail laporan, metrik preprocessing, dan dokumen koleksi NoSQL |
| `PATCH` | `/api/reports/<tiket_id>/status` | Petugas PUPR | Memperbarui status tindak lanjut perbaikan jalan |
| `GET` | `/api/statistics` | Warga & Petugas | Hasil agregasi MongoDB untuk peringkat prioritas 57 kecamatan & 9 kabupaten/kota |
| `GET` | `/api/model-metrics` | Petugas PUPR | Metrik pengujian keempat model, evaluasi CLAHE, dan ablation study |
| `GET` | `/api/maintenance/status` | Petugas PUPR | Status pemantauan *model drift*, ringkasan koleksi NoSQL, dan log audit API |
| `POST` | `/api/maintenance/backup` | Petugas PUPR | Membuat berkas snapshot backup JSON basis data NoSQL |
| `GET` | `/api/maintenance/backup/<file>` | Petugas PUPR | Mengunduh berkas snapshot backup JSON |
| `GET` | `/api/wilayah-bali` | Warga & Petugas | Referensi batas koordinat dan daftar kecamatan resmi Provinsi Bali |
| `GET` | `/api/health` | Publik | Pemeriksaan status server, koneksi database, dan model terpasang |

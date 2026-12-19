"""
Skrip Pengisian Data Laporan Kondisi Jalan Provinsi Bali (315 Laporan Citra)
----------------------------------------------------------------------------
- Memproses 315 citra jalan unik dari folder `dataset_kondisi_jalan` tanpa duplikasi.
- Menjalankan pipeline Resize 224x224 + CLAHE CIE-LAB + HOG + Grad-CAM + Multi-Model.
- Menyimpan titik koordinat daratan yang mencakup seluruh 57 Kecamatan di 9 Kabupaten/Kota Provinsi Bali.
"""

import glob
import math
import os
import shutil
from datetime import datetime, timedelta, timezone

from backend.bali_regions import WILAYAH_BALI, validasi_koordinat_bali
from backend.database import PUPRNoSQLDatabase
from backend.inference_engine import RoadDamageInferenceEngine
from backend.privacy import anonimkan_identitas_pelapor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOADS_DIR = os.path.join(BASE_DIR, "static", "uploads")
SEED_POOL_DIR = os.path.join(DATA_DIR, "seed_images")

DATASET_DIR = os.environ.get("DATASET_KONDISI_JALAN_DIR", os.path.join(BASE_DIR, "dataset_kondisi_jalan"))

# 85 Titik Koridor Utama Terkurasi (Sudah Terverifikasi 100% di Daratan Pulau Bali & Nusa Penida)
SKENARIO_UTAMA_85 = [
    # --- KABUPATEN BADUNG (18) ---
    ("rusak_berat", "Kab. Badung", "Kuta Utara", "Jl. Raya Canggu – Simpang Batu Bolong", "Lubang dalam di lajur kiri dekat tikungan padat kendaraan.", "Menunggu Verifikasi", -0.0018, 0.0015),
    ("rusak_berat", "Kab. Badung", "Kuta Utara", "Jl. Pantai Berawa – Tibubeneng", "Permukaan aspal pecah dan berlubang lebar akibat genangan drainase.", "Dalam Pengerjaan", -0.0042, 0.0031),
    ("rusak_berat", "Kab. Badung", "Kuta Utara", "Jl. Raya Semer – Kerobokan", "Amblas tepi perkerasan aspal pada jalur padat angkutan barang.", "Terjadwal Perbaikan", 0.0035, 0.0048),
    ("rusak_ringan", "Kab. Badung", "Kuta Utara", "Jl. Umalas I – Kerobokan Kelod", "Retak kulit buaya ringan memanjang sekitar 4 meter.", "Menunggu Verifikasi", -0.0029, 0.0062),
    ("rusak_ringan", "Kab. Badung", "Kuta Utara", "Jl. Raya Dalung – Permai", "Pengelupasan lapisan aus permukaan aspal di dekat persimpangan.", "Terjadwal Perbaikan", 0.0085, 0.0110),
    ("baik", "Kab. Badung", "Kuta Utara", "Jl. Sunset Road Utara – Kerobokan", "Kondisi perkerasan jalan mulus dan marka lajur terlihat jelas.", "Selesai Diperbaiki", -0.0065, 0.0145),
    ("rusak_berat", "Kab. Badung", "Kuta", "Jl. Sunset Road – Timur Simpang Dewa Ruci", "Lubang terbuka cukup dalam di lajur tengah arah Bandara.", "Dalam Pengerjaan", 0.0022, 0.0038),
    ("rusak_berat", "Kab. Badung", "Kuta", "Jl. Raya Tuban – Akses Kargo Bandara", "Kerusakan struktural aspal akibat beban truk logistik harian.", "Menunggu Verifikasi", -0.0085, -0.0012),
    ("rusak_ringan", "Kab. Badung", "Kuta", "Jl. Raya Legian – Simpang Patih Jelantik", "Retak memanjang ringan pada sambungan tambalan lama.", "Terjadwal Perbaikan", 0.0095, -0.0025),
    ("baik", "Kab. Badung", "Kuta", "Jl. Kartika Plaza – Kuta", "Permukaan aspal baru selesai pelapisan ulang dan layak dilalui.", "Selesai Diperbaiki", -0.0052, -0.0036),
    ("rusak_ringan", "Kab. Badung", "Kuta Selatan", "Jl. Raya Uluwatu – Ungasan", "Retak permukaan pada tanjakan dekat simpang Nirmala.", "Menunggu Verifikasi", -0.0145, -0.0048),
    ("baik", "Kab. Badung", "Kuta Selatan", "Jl. Bypass Ngurah Rai – Nusa Dua", "Kondisi aspal sangat mantap dengan drainase bahu jalan bersih.", "Selesai Diperbaiki", 0.0065, 0.0215),
    ("baik", "Kab. Badung", "Kuta Selatan", "Jl. Kampus Unud – Bukit Jimbaran", "Jalur utama mulus tanpa kerusakan struktural.", "Selesai Diperbaiki", 0.0018, 0.0085),
    ("rusak_berat", "Kab. Badung", "Mengwi", "Jl. Raya Lukluk – Sempidi", "Lubang cukup lebar di sisi kiri jalan provinsi arah Denpasar.", "Terjadwal Perbaikan", -0.0210, 0.0080),
    ("rusak_ringan", "Kab. Badung", "Mengwi", "Jl. Raya Munggu – Kapal", "Retak melintang ringan pada permukaan aspal jalan kabupaten.", "Menunggu Verifikasi", -0.0280, -0.0110),
    ("baik", "Kab. Badung", "Mengwi", "Jl. Raya Mengwitani – Simpang Terminal", "Perkerasan jalan nasional mantap pasca-pemeliharaan berkala.", "Selesai Diperbaiki", 0.0024, -0.0032),
    ("rusak_ringan", "Kab. Badung", "Abiansemal", "Jl. Raya Blahkiuh – Sangeh", "Aus agregat permukaan dan retak halus di depan pasar desa.", "Menunggu Verifikasi", 0.0042, 0.0018),
    ("rusak_ringan", "Kab. Badung", "Petang", "Jl. Raya Petang – Jembatan Tukad Bangkung", "Retakan tepi aspal akibat rembesan air hujan wilayah perbukitan.", "Terjadwal Perbaikan", 0.0120, 0.0045),

    # --- KOTA DENPASAR (13) ---
    ("rusak_berat", "Kota Denpasar", "Denpasar Selatan", "Jl. Bypass Ngurah Rai – Ruas Suwung Kauh", "Lubang aspal dalam di lajur truk kontainer menuju Pelabuhan Benoa.", "Dalam Pengerjaan", -0.0082, -0.0140),
    ("rusak_berat", "Kota Denpasar", "Denpasar Selatan", "Jl. Raya Sesetan – Selatan Pasar", "Kerusakan lubang bergelombang pada lajur padat komuter.", "Menunggu Verifikasi", 0.0045, -0.0125),
    ("rusak_berat", "Kota Denpasar", "Denpasar Selatan", "Jl. Tukad Yeh Aya – Panjer", "Permukaan jalan berlubang di dekat tutup saluran air hujan.", "Terjadwal Perbaikan", 0.0165, -0.0045),
    ("rusak_ringan", "Kota Denpasar", "Denpasar Selatan", "Jl. Danau Tamblingan – Sanur", "Retak halus memanjang di tepi lajur lambat kawasan wisata.", "Menunggu Verifikasi", -0.0035, 0.0150),
    ("baik", "Kota Denpasar", "Denpasar Selatan", "Jl. Raya Puputan – Renon", "Kondisi aspal rata dan terpelihara dengan sangat baik.", "Selesai Diperbaiki", 0.0235, -0.0020),
    ("rusak_berat", "Kota Denpasar", "Denpasar Barat", "Jl. Mahendradatta – Simpang Padangsambian", "Lubang dalam akibat genangan air berulang pada jalur arteri barat.", "Menunggu Verifikasi", 0.0055, -0.0085),
    ("rusak_ringan", "Kota Denpasar", "Denpasar Barat", "Jl. Teuku Umar Barat – Marlboro", "Retak sambungan aspal tengah jalan sepanjang beberapa meter.", "Terjadwal Perbaikan", -0.0095, -0.0062),
    ("rusak_ringan", "Kota Denpasar", "Denpasar Barat", "Jl. Imam Bonjol – Pemecutan Klod", "Pengelupasan tipis lapisan permukaan aspal.", "Menunggu Verifikasi", -0.0140, 0.0055),
    ("baik", "Kota Denpasar", "Denpasar Barat", "Jl. Diponegoro – Pusat Kota Denpasar", "Kondisi jalan kota baik dan bebas lubang.", "Selesai Diperbaiki", -0.0030, 0.0165),
    ("rusak_berat", "Kota Denpasar", "Denpasar Utara", "Jl. Cokroaminoto – Ubung Kaja", "Kerusakan berat berlubang pada jalur keluar masuk bus dan truk.", "Terjadwal Perbaikan", 0.0060, -0.0120),
    ("rusak_ringan", "Kota Denpasar", "Denpasar Utara", "Jl. Ahmad Yani Utara – Peguyangan", "Retak rambut di beberapa segmen lajur kiri.", "Menunggu Verifikasi", 0.0040, 0.0025),
    ("rusak_ringan", "Kota Denpasar", "Denpasar Timur", "Jl. WR Supratman – Tohpati", "Retakan permukaan ringan menjelang lampu lalu lintas.", "Menunggu Verifikasi", 0.0062, 0.0110),
    ("baik", "Kota Denpasar", "Denpasar Timur", "Jl. Gatot Subroto Timur – Kesiman", "Permukaan jalan arteri timur mulus dan marka jalan terang.", "Selesai Diperbaiki", 0.0115, -0.0040),

    # --- KABUPATEN GIANYAR (11) ---
    ("rusak_berat", "Kab. Gianyar", "Sukawati", "Jl. Raya Singapadu – Batubulan", "Lubang cukup dalam pada jalur wisata bus dan angkutan material.", "Menunggu Verifikasi", -0.0040, -0.0185),
    ("rusak_ringan", "Kab. Gianyar", "Sukawati", "Jl. Raya Ketewel – Guwang", "Retak permukaan aspal di jalur pendekat simpang.", "Terjadwal Perbaikan", -0.0140, 0.0045),
    ("baik", "Kab. Gianyar", "Sukawati", "Jl. Raya Celuk – Sukawati", "Kondisi aspal mantap setelah pemeliharaan rutin.", "Selesai Diperbaiki", 0.0032, -0.0045),
    ("rusak_berat", "Kab. Gianyar", "Ubud", "Jl. Raya Kedewatan – Lungsiakan", "Badan jalan berlubang dan bergelombang pada tikungan menurun.", "Terjadwal Perbaikan", 0.0145, -0.0155),
    ("rusak_ringan", "Kab. Gianyar", "Ubud", "Jl. Raya Peliatan – Mas", "Retak memanjang dan aus permukaan di jalur padat wisatawan.", "Menunggu Verifikasi", -0.0120, 0.0060),
    ("baik", "Kab. Gianyar", "Ubud", "Jl. Raya Campuhan – Sayan", "Lapisan perkerasan jalan rata dan drainase berfungsi baik.", "Selesai Diperbaiki", -0.0015, -0.0080),
    ("rusak_ringan", "Kab. Gianyar", "Tegallalang", "Jl. Raya Ceking – Tegallalang", "Retakan aspal ringan pada tanjakan kawasan terasering sawah.", "Menunggu Verifikasi", 0.0055, 0.0022),
    ("rusak_ringan", "Kab. Gianyar", "Tampaksiring", "Jl. Ir. Soekarno – Pejeng", "Retak kulit buaya ringan pada tepi perkerasan.", "Menunggu Verifikasi", -0.0210, -0.0110),
    ("baik", "Kab. Gianyar", "Gianyar", "Jl. Ngurah Rai – Alun-alun Kota Gianyar", "Jalan utama kota dalam kondisi sangat baik.", "Selesai Diperbaiki", 0.0018, 0.0020),
    ("baik", "Kab. Gianyar", "Blahbatuh", "Jl. Bypass Dharma Giri – Buruan", "Kondisi jalan lebar dan permukaan aspal mulus.", "Selesai Diperbaiki", 0.0045, 0.0035),
    ("rusak_ringan", "Kab. Gianyar", "Payangan", "Jl. Raya Melinggih – Payangan", "Retak permukaan ringan akibat kelembapan tinggi.", "Terjadwal Perbaikan", -0.0060, 0.0030),

    # --- KABUPATEN TABANAN (11) ---
    ("rusak_berat", "Kab. Tabanan", "Selemadeg", "Jl. Nasional Denpasar–Gilimanuk KM 42 (Bajera)", "Lubang jalan dalam pada lajur truk berat lintas Jawa–Bali.", "Dalam Pengerjaan", 0.0015, -0.0025),
    ("rusak_berat", "Kab. Tabanan", "Selemadeg", "Jl. Raya Berembeng – Selemadeg", "Kerusakan aspal mengelupas lebar dan berlubang.", "Menunggu Verifikasi", 0.0045, 0.0035),
    ("rusak_ringan", "Kab. Tabanan", "Selemadeg Timur", "Jl. Nasional Megati – Mambang", "Retakan memanjang pada lajur tanjakan kendaraan berat.", "Terjadwal Perbaikan", 0.0025, 0.0040),
    ("rusak_berat", "Kab. Tabanan", "Selemadeg Barat", "Jl. Raya Antosari – Lumbung", "Lubang struktural di tikungan jalur logistik barat.", "Menunggu Verifikasi", 0.0030, 0.0045),
    ("rusak_berat", "Kab. Tabanan", "Baturiti", "Jl. Raya Denpasar–Singaraja (Candikuning Bedugul)", "Aspal terkelupas membentuk lubang akibat curah hujan tinggi.", "Terjadwal Perbaikan", 0.0180, -0.0035),
    ("rusak_ringan", "Kab. Tabanan", "Baturiti", "Jl. Raya Luwus – Perean", "Retak melintang ringan pada permukaan jalan provinsi.", "Menunggu Verifikasi", -0.0320, 0.0060),
    ("rusak_ringan", "Kab. Tabanan", "Kediri", "Jl. Bypass Soekarno – Abiantuwung", "Retak halus pada permukaan lajur cepat.", "Menunggu Verifikasi", 0.0045, -0.0065),
    ("baik", "Kab. Tabanan", "Tabanan", "Jl. Pahlawan – Pusat Kota Tabanan", "Kondisi jalan kota mulus dan terawat baik.", "Selesai Diperbaiki", 0.0020, 0.0025),
    ("baik", "Kab. Tabanan", "Marga", "Jl. Raya Marga – Apuan", "Permukaan aspal baik tanpa lubang.", "Selesai Diperbaiki", 0.0065, 0.0015),
    ("rusak_ringan", "Kab. Tabanan", "Penebel", "Jl. Raya Wongaya Gede – Jatiluwih", "Pengelupasan ringan tepi jalan menuju kawasan warisan budaya.", "Menunggu Verifikasi", 0.0150, -0.0120),
    ("rusak_ringan", "Kab. Tabanan", "Pupuan", "Jl. Raya Pupuan – Belimbing Sari", "Retak permukaan ringan pada jalur berkelok.", "Terjadwal Perbaikan", -0.0110, 0.0085),

    # --- KABUPATEN BANGLI (7) ---
    ("rusak_berat", "Kab. Bangli", "Kintamani", "Jl. Raya Penelokan – Batur Tengah", "Lubang kawah pada jalur truk pasir dan wisata kaldera.", "Menunggu Verifikasi", -0.0035, 0.0042),
    ("rusak_berat", "Kab. Bangli", "Kintamani", "Jl. Raya Kintamani – Pinggan", "Permukaan aspal rusak berat dan berlubang di beberapa titik.", "Terjadwal Perbaikan", 0.0185, 0.0160),
    ("rusak_berat", "Kab. Bangli", "Kintamani", "Jl. Raya Catur – Kintamani Barat", "Kerusakan struktural badan jalan pada daerah berkabut.", "Menunggu Verifikasi", 0.0120, -0.0420),
    ("rusak_ringan", "Kab. Bangli", "Kintamani", "Jl. Raya Kintamani – Kayuambua", "Retak memanjang ringan di tengah lajur.", "Menunggu Verifikasi", -0.0350, 0.0050),
    ("rusak_ringan", "Kab. Bangli", "Susut", "Jl. Raya Susut – Tiga", "Retak rambut pada permukaan aspal lama.", "Terjadwal Perbaikan", 0.0120, 0.0030),
    ("rusak_ringan", "Kab. Bangli", "Tembuku", "Jl. Raya Tembuku – Besakih", "Pengelupasan tipis agregat permukaan jalan.", "Menunggu Verifikasi", 0.0045, 0.0025),
    ("baik", "Kab. Bangli", "Bangli", "Jl. Brigjen Ngurah Rai – Kota Bangli", "Kondisi aspal rata dan bersih pasca-perbaikan.", "Selesai Diperbaiki", 0.0022, -0.0018),

    # --- KABUPATEN KLUNGKUNG & NUSA PENIDA (7) ---
    ("rusak_berat", "Kab. Klungkung", "Nusa Penida", "Jl. Raya Toya Pakeh – Ped", "Lubang cukup lebar pada jalur utama kendaraan wisata pulau.", "Menunggu Verifikasi", 0.0320, -0.0220),
    ("rusak_berat", "Kab. Klungkung", "Nusa Penida", "Jl. Raya Bunga Mekar – Kelingking", "Kerusakan berat tepi aspal pada tanjakan sempit.", "Terjadwal Perbaikan", -0.0120, -0.0420),
    ("rusak_ringan", "Kab. Klungkung", "Nusa Penida", "Jl. Raya Sampalan – Kutampi", "Retakan permukaan aspal ringan dekat pelabuhan rakyat.", "Menunggu Verifikasi", 0.0340, 0.0110),
    ("rusak_ringan", "Kab. Klungkung", "Dawan", "Jl. Raya Kusamba – Pesinggahan", "Retak permukaan ringan pada jalur lintas timur.", "Menunggu Verifikasi", 0.0040, 0.0080),
    ("baik", "Kab. Klungkung", "Klungkung", "Jl. Untung Surapati – Semarapura", "Kondisi jalan protokol sangat baik.", "Selesai Diperbaiki", 0.0015, 0.0018),
    ("baik", "Kab. Klungkung", "Banjarangkan", "Jl. Bypass Ida Bagus Mantra – Negari", "Jalur dua lajur mantap dan bebas kerusakan.", "Selesai Diperbaiki", -0.0140, 0.0055),
    ("rusak_ringan", "Kab. Klungkung", "Banjarangkan", "Jl. Raya Tusan – Banjarangkan", "Retak halus pada bahu perkerasan jalan kabupaten.", "Menunggu Verifikasi", 0.0035, 0.0020),

    # --- KABUPATEN KARANGASEM (7) ---
    ("rusak_berat", "Kab. Karangasem", "Selat", "Jl. Raya Selat – Sebudi", "Lubang dalam pada jalur angkutan galian C lereng Agung.", "Menunggu Verifikasi", 0.0140, -0.0080),
    ("rusak_berat", "Kab. Karangasem", "Kubu", "Jl. Raya Tianyar – Tulamben", "Aspal pecah dan berlubang pada jalur lintas utara timur.", "Terjadwal Perbaikan", -0.0080, -0.0180),
    ("rusak_ringan", "Kab. Karangasem", "Manggis", "Jl. Raya Ulakan – Antiga", "Aus permukaan aspal ringan pada tikungan perbukitan.", "Menunggu Verifikasi", 0.0065, -0.0050),
    ("rusak_ringan", "Kab. Karangasem", "Rendang", "Jl. Raya Menanga – Besakih", "Retak melintang ringan pada jalur menanjak.", "Terjadwal Perbaikan", 0.0085, 0.0045),
    ("rusak_ringan", "Kab. Karangasem", "Bebandem", "Jl. Raya Sibetan – Bebandem", "Retakan halus permukaan jalan desa.", "Menunggu Verifikasi", -0.0040, -0.0060),
    ("baik", "Kab. Karangasem", "Karangasem", "Jl. Veteran – Pusat Kota Amlapura", "Kondisi jalan kota mulus dan layak operasi.", "Selesai Diperbaiki", 0.0020, -0.0060),
    ("baik", "Kab. Karangasem", "Abang", "Jl. Raya Culik – Abang", "Permukaan perkerasan jalan baik setelah pemeliharaan.", "Selesai Diperbaiki", -0.0060, -0.0080),

    # --- KABUPATEN BULELENG (7) ---
    ("rusak_berat", "Kab. Buleleng", "Sukasada", "Jl. Raya Gitgit – Wanagiri", "Lubang aspal pada tikungan tajam jalur penghubung utara–selatan.", "Dalam Pengerjaan", -0.0280, 0.0120),
    ("rusak_berat", "Kab. Buleleng", "Seririt", "Jl. Raya Seririt – Pengastulan", "Permukaan jalan berlubang cukup dalam pasca-hujan deras.", "Menunggu Verifikasi", -0.0045, -0.0065),
    ("rusak_ringan", "Kab. Buleleng", "Buleleng", "Jl. Udayana – Kampus Singaraja", "Retak sambungan aspal ringan di tepi lajur.", "Terjadwal Perbaikan", -0.0065, 0.0030),
    ("baik", "Kab. Buleleng", "Buleleng", "Jl. Ahmad Yani – Pusat Kota Singaraja", "Kondisi aspal rata dan marka penyeberangan jelas.", "Selesai Diperbaiki", -0.0040, -0.0035),
    ("baik", "Kab. Buleleng", "Banjar", "Jl. Raya Banjar – Dencarik", "Jalur penghubung kecamatan dalam kondisi baik.", "Selesai Diperbaiki", -0.0060, 0.0120),
    ("rusak_ringan", "Kab. Buleleng", "Gerokgak", "Jl. Nasional Celukan Bawang – Patas", "Retak permukaan ringan pada jalur lintas utara.", "Menunggu Verifikasi", -0.0055, 0.0220),
    ("rusak_ringan", "Kab. Buleleng", "Tejakula", "Jl. Raya Bondalem – Tejakula", "Pengelupasan ringan permukaan aspal lama.", "Menunggu Verifikasi", -0.0075, -0.0140),

    # --- KABUPATEN JEMBRANA (4) ---
    ("rusak_berat", "Kab. Jembrana", "Melaya", "Jl. Nasional Melaya – Sumbersari", "Lubang cukup dalam akibat beban antrean truk berat penyeberangan.", "Dalam Pengerjaan", 0.0065, 0.0085),
    ("rusak_ringan", "Kab. Jembrana", "Mendoyo", "Jl. Nasional Pohsanten – Mendoyo", "Retak memanjang ringan pada bahu lajur kiri.", "Terjadwal Perbaikan", 0.0055, -0.0080),
    ("rusak_ringan", "Kab. Jembrana", "Pekutatan", "Jl. Nasional Pulukan – Pekutatan", "Aus lapisan permukaan aspal pada tikungan landai.", "Menunggu Verifikasi", 0.0065, -0.0100),
    ("baik", "Kab. Jembrana", "Negara", "Jl. Ngurah Rai – Pusat Kota Negara", "Kondisi jalan arteri kota Negara sangat baik dan rata.", "Selesai Diperbaiki", 0.0038, 0.0035),
]

# Koridor Jalan Lokal & Arah Offset Daratan Aman (Inland Bias) untuk Seluruh 57 Kecamatan Bali
# Format: (kab, kec): (list_nama_koridor, dlat_min, dlat_max, dlon_min, dlon_max)
KORIDOR_57_KECAMATAN = {
    # Kota Denpasar (4)
    ("Kota Denpasar", "Denpasar Barat"): (["Jl. Gunung Agung", "Jl. Gatot Subroto Barat", "Jl. Pura Demak", "Jl. Hasanuddin"], -0.014, 0.016, -0.014, 0.014),
    ("Kota Denpasar", "Denpasar Selatan"): (["Jl. Tukad Badung – Renon", "Jl. Tukad Pakerisan", "Jl. Raya Pemogan", "Jl. Griya Anyar"], -0.008, 0.022, -0.018, 0.012),
    ("Kota Denpasar", "Denpasar Timur"): (["Jl. Hayam Wuruk", "Jl. Kenyeri", "Jl. Trenggana – Penatih", "Jl. Sekar Tunjong"], -0.012, 0.018, -0.012, 0.014),
    ("Kota Denpasar", "Denpasar Utara"): (["Jl. Gatot Subroto Tengah", "Jl. Nangka Utara", "Jl. Antasura – Peguyangan", "Jl. Pidada – Ubung"], -0.012, 0.020, -0.014, 0.014),

    # Kab. Badung (6)
    ("Kab. Badung", "Kuta"): (["Jl. Bypass Ngurah Rai – Simpang Siur", "Jl. Dewi Sri – Legian", "Jl. Kediri – Tuban", "Jl. Mertanadi"], -0.010, 0.016, 0.001, 0.015),
    ("Kab. Badung", "Kuta Selatan"): (["Jl. Raya Kampus Unud", "Jl. Goa Gong – Jimbaran", "Jl. Dharmawangsa – Kampial", "Jl. Siligita – Nusa Dua"], -0.016, 0.015, -0.012, 0.026),
    ("Kab. Badung", "Kuta Utara"): (["Jl. Raya Kerobokan", "Jl. Padang Luwih – Dalung", "Jl. Tegal Jaya", "Jl. Canggu Permai"], 0.001, 0.024, 0.003, 0.024),
    ("Kab. Badung", "Mengwi"): (["Jl. Raya Abianbase – Kapal", "Jl. Raya Sembung", "Jl. Raya Buduk – Mengwi", "Jl. Denpasar–Tabanan (Mengwitani)"], -0.018, 0.024, -0.014, 0.016),
    ("Kab. Badung", "Abiansemal"): (["Jl. Raya Darmasaba", "Jl. Raya Sibang Gede", "Jl. Raya Mambal – Abiansemal", "Jl. Raya Taman – Bongkasa"], -0.022, 0.022, -0.012, 0.014),
    ("Kab. Badung", "Petang"): (["Jl. Raya Carangsari – Petang", "Jl. Raya Pangsan", "Jl. Raya Sulangai", "Jl. Raya Pelaga – Nungnung"], -0.025, 0.028, -0.012, 0.012),

    # Kab. Gianyar (7)
    ("Kab. Gianyar", "Sukawati"): (["Jl. Raya Batuyang", "Jl. Raya Sakah – Batuan", "Jl. Pasekan – Batubulan", "Jl. Raya Kemenuh"], 0.002, 0.024, -0.016, 0.014),
    ("Kab. Gianyar", "Blahbatuh"): (["Jl. Raya Bona – Belega", "Jl. Raya Keramas – Medahan", "Jl. Wisma Gajah Mada", "Jl. Raya Bedulu"], 0.002, 0.022, -0.016, 0.014),
    ("Kab. Gianyar", "Gianyar"): (["Jl. Kesatrian – Gianyar", "Jl. Patih Jelantik", "Jl. Raya Samplangan", "Jl. Raya Lebih – Siyut"], 0.002, 0.024, -0.015, 0.018),
    ("Kab. Gianyar", "Tampaksiring"): (["Jl. Raya Manukaya – Tirta Empul", "Jl. Raya Sanding", "Jl. Raya Pejeng Kawan"], -0.020, 0.020, -0.014, 0.014),
    ("Kab. Gianyar", "Ubud"): (["Jl. Raya Andong – Petulu", "Jl. Sri Wedari", "Jl. Raya Pengosekan", "Jl. Raya Lodtunduh"], -0.020, 0.020, -0.016, 0.016),
    ("Kab. Gianyar", "Tegallalang"): (["Jl. Raya Pujung – Sebatu", "Jl. Raya Kedisan – Taro", "Jl. Raya Manuaba"], -0.020, 0.024, -0.012, 0.012),
    ("Kab. Gianyar", "Payangan"): (["Jl. Raya Payangan – Kerta", "Jl. Raya Buahan", "Jl. Raya Puhu – Bresela"], -0.020, 0.024, -0.012, 0.012),

    # Kab. Tabanan (10)
    ("Kab. Tabanan", "Kediri"): (["Jl. Ahmad Yani – Kediri", "Jl. Raya Nyanyi – Beraban", "Jl. Raya Pejaten", "Jl. Bypass Kediri"], 0.002, 0.022, -0.014, 0.014),
    ("Kab. Tabanan", "Tabanan"): (["Jl. Gajah Mada – Tabanan", "Jl. Diponegoro – Dauh Peken", "Jl. Raya Denbantas", "Jl. Rama – Delod Peken"], -0.008, 0.024, -0.014, 0.016),
    ("Kab. Tabanan", "Kerambitan"): (["Jl. Raya Sembung Gede", "Jl. Raya Samsam – Kerambitan", "Jl. Raya Meliling", "Jl. Raya Kelating"], 0.004, 0.024, -0.012, 0.014),
    ("Kab. Tabanan", "Marga"): (["Jl. Raya Kukuh – Marga", "Jl. Raya Tua – Baru", "Jl. Raya Payangan Marga"], -0.018, 0.022, -0.012, 0.012),
    ("Kab. Tabanan", "Penebel"): (["Jl. Raya Buruan – Penebel", "Jl. Raya Mengesta", "Jl. Raya Senganan – Babahan"], -0.018, 0.022, -0.016, 0.014),
    ("Kab. Tabanan", "Baturiti"): (["Jl. Raya Pacung – Baturiti", "Jl. Raya Mekarsari", "Jl. Raya Antapan – Mayungan"], -0.026, 0.016, -0.012, 0.014),
    ("Kab. Tabanan", "Selemadeg"): (["Jl. Nasional Bajera – Singin", "Jl. Raya Pupuan–Bajera", "Jl. Raya Wanagiri Kauh"], 0.004, 0.024, -0.012, 0.014),
    ("Kab. Tabanan", "Selemadeg Timur"): (["Jl. Raya Bantas – Mambang", "Jl. Raya Gadungan", "Jl. Raya Gunung Salak"], 0.004, 0.024, -0.010, 0.014),
    ("Kab. Tabanan", "Selemadeg Barat"): (["Jl. Nasional Lalanglinggah – Surabrata", "Jl. Raya Tiying Gading", "Jl. Raya Mundeh"], 0.005, 0.024, -0.010, 0.016),
    ("Kab. Tabanan", "Pupuan"): (["Jl. Raya Pujungan – Pupuan", "Jl. Raya Bantiran", "Jl. Raya Kebon Padangan"], -0.018, 0.020, -0.016, 0.016),

    # Kab. Klungkung (4)
    ("Kab. Klungkung", "Klungkung"): (["Jl. Puputan – Semarapura", "Jl. Flamboyan", "Jl. Raya Kamasan – Gelgel", "Jl. Kenyeri – Tojan"], -0.008, 0.020, -0.012, 0.012),
    ("Kab. Klungkung", "Banjarangkan"): (["Jl. Raya Aan – Tihingan", "Jl. Raya Nyalian", "Jl. Raya Banda – Takmung"], -0.006, 0.022, -0.014, 0.014),
    ("Kab. Klungkung", "Dawan"): (["Jl. Raya Dawan – Paksebali", "Jl. Raya Gunaksa", "Jl. Raya Pikat – Sampalan"], 0.003, 0.022, -0.016, 0.008),
    ("Kab. Klungkung", "Nusa Penida"): (["Jl. Raya Batumadeg – Salak", "Jl. Raya Klumpu – Tanglad", "Jl. Raya Sakti – Crystal Bay", "Jl. Raya Suana – Pejukutan"], -0.026, 0.026, -0.032, 0.032),

    # Kab. Bangli (4)
    ("Kab. Bangli", "Bangli"): (["Jl. Kusumayuda – Bangli", "Jl. Nusantara – Kubu", "Jl. Raya Penglipuran", "Jl. Raya Bunutin"], -0.020, 0.022, -0.014, 0.014),
    ("Kab. Bangli", "Susut"): (["Jl. Raya Demulih – Susut", "Jl. Raya Apuan – Penglumbaran", "Jl. Raya Sulahan"], -0.018, 0.022, -0.010, 0.010),
    ("Kab. Bangli", "Tembuku"): (["Jl. Raya Yangapi – Tembuku", "Jl. Raya Bangbang", "Jl. Raya Undisan – Jehem"], -0.016, 0.020, -0.012, 0.014),
    ("Kab. Bangli", "Kintamani"): (["Jl. Raya Kintamani – Singaraja", "Jl. Raya Belancan – Mangguh", "Jl. Raya Ulian – Gunungbau", "Jl. Raya Siakin"], -0.036, 0.024, -0.038, 0.016),

    # Kab. Karangasem (8)
    ("Kab. Karangasem", "Karangasem"): (["Jl. Gajah Mada – Amlapura", "Jl. Nenas – Subagan", "Jl. Raya Bukit – Seraya", "Jl. Untung Surapati"], -0.010, 0.018, -0.022, 0.004),
    ("Kab. Karangasem", "Manggis"): (["Jl. Raya Manggis – Ulakan", "Jl. Raya Selumbung", "Jl. Raya Ngis – Tenganan"], 0.004, 0.022, -0.018, 0.010),
    ("Kab. Karangasem", "Rendang"): (["Jl. Raya Nongan – Rendang", "Jl. Raya Pempatan", "Jl. Raya Pesaban"], -0.018, 0.022, -0.016, 0.016),
    ("Kab. Karangasem", "Sidemen"): (["Jl. Raya Sangkan Gunung", "Jl. Raya Telagatawang", "Jl. Raya Wisma Kerta – Sidemen"], -0.016, 0.018, -0.014, 0.014),
    ("Kab. Karangasem", "Selat"): (["Jl. Raya Duda – Putung", "Jl. Raya Muncan – Selat", "Jl. Raya Peringsari"], -0.016, 0.018, -0.016, 0.016),
    ("Kab. Karangasem", "Bebandem"): (["Jl. Raya Budakeling", "Jl. Raya Jungutan", "Jl. Raya Bungaya – Bebandem"], -0.016, 0.016, -0.018, 0.012),
    ("Kab. Karangasem", "Abang"): (["Jl. Raya Tirta Gangga – Ababi", "Jl. Raya Pidpid", "Jl. Raya Datah – Abang"], -0.020, 0.008, -0.024, 0.002),
    ("Kab. Karangasem", "Kubu"): (["Jl. Raya Kubu – Dukuh", "Jl. Raya Ban – Lereng Agung", "Jl. Raya Sukadana"], -0.026, -0.003, -0.026, 0.006),

    # Kab. Buleleng (9)
    ("Kab. Buleleng", "Buleleng"): (["Jl. Diponegoro – Singaraja", "Jl. Gajah Mada – Banjar Jawa", "Jl. WR Supratman – Penarukan", "Jl. Srikandi – Sambangan"], -0.024, -0.002, -0.016, 0.018),
    ("Kab. Buleleng", "Sukasada"): (["Jl. Jelantik Gingsir – Sukasada", "Jl. Raya Ambengan", "Jl. Raya Padangbulia", "Jl. Raya Pancasari"], -0.032, 0.012, -0.014, 0.018),
    ("Kab. Buleleng", "Sawan"): (["Jl. Raya Bungkulan – Giri Emas", "Jl. Raya Menyali – Jagaraga", "Jl. Raya Sudaji – Sawan"], -0.028, -0.002, -0.014, 0.016),
    ("Kab. Buleleng", "Kubutambahan"): (["Jl. Raya Tamblang – Bontihing", "Jl. Raya Bulian – Kubutambahan", "Jl. Raya Bukti – Yeh Sanih"], -0.032, -0.003, -0.016, 0.022),
    ("Kab. Buleleng", "Tejakula"): (["Jl. Raya Les – Penuktukan", "Jl. Raya Sembiran – Pacung", "Jl. Raya Sambirenteng"], -0.024, -0.003, -0.022, 0.020),
    ("Kab. Buleleng", "Banjar"): (["Jl. Raya Banjar – Pedawa", "Jl. Raya Munduk – Gobleg", "Jl. Raya Temukus – Tigawasa"], -0.036, -0.003, -0.016, 0.018),
    ("Kab. Buleleng", "Seririt"): (["Jl. Gajah Mada – Seririt", "Jl. Raya Bubunan – Sulanyah", "Jl. Raya Lokapaksa – Ularan"], -0.026, -0.002, -0.016, 0.016),
    ("Kab. Buleleng", "Busungbiu"): (["Jl. Raya Kekeran – Pelapuan", "Jl. Raya Sepang – Tista", "Jl. Raya Pucaksari – Busungbiu"], -0.022, 0.020, -0.018, 0.018),
    ("Kab. Buleleng", "Gerokgak"): (["Jl. Nasional Penyabangan – Musi", "Jl. Raya Pejarakan – Sumberkima", "Jl. Raya Tukadsumaga"], -0.018, -0.002, -0.032, 0.036),

    # Kab. Jembrana (5)
    ("Kab. Jembrana", "Negara"): (["Jl. Sudirman – Negara", "Jl. Udayana – Baler Bale Agung", "Jl. Raya Kaliakah – Berangbang"], 0.002, 0.026, -0.016, 0.016),
    ("Kab. Jembrana", "Jembrana"): (["Jl. Raya Dauhwaru – Batuagung", "Jl. Raya Dangintukadaya", "Jl. Raya Budeng – Sangkaragung"], 0.003, 0.028, -0.012, 0.018),
    ("Kab. Jembrana", "Mendoyo"): (["Jl. Nasional Pergung – Tegalcangkring", "Jl. Raya Penyaringan", "Jl. Raya Yeh Embang"], 0.004, 0.028, -0.018, 0.022),
    ("Kab. Jembrana", "Pekutatan"): (["Jl. Nasional Gumbrih – Pangyangan", "Jl. Raya Asahduren", "Jl. Raya Manggissari"], 0.005, 0.028, -0.020, 0.016),
    ("Kab. Jembrana", "Melaya"): (["Jl. Nasional Candikusuma – Tuwed", "Jl. Raya Nusasari – Ekasari", "Jl. Raya Manistutu"], 0.002, 0.024, 0.004, 0.036),
}

CATATAN_PER_KELAS = {
    "rusak_berat": [
        "Permukaan aspal berlubang cukup dalam dan membahayakan pengendara roda dua.",
        "Kerusakan struktural perkerasan jalan akibat genangan air dan beban kendaraan berat.",
        "Lapisan aspal pecah lebar pada lajur aktif sehingga laju kendaraan tersendat.",
        "Amblas lokal pada tepi perkerasan jalan yang memerlukan rekonstruksi segera.",
        "Lubang jalan terbuka dengan tepi tajam pada jalur padat lalu lintas harian.",
    ],
    "rusak_ringan": [
        "Retak memanjang ringan pada lapisan aus permukaan aspal sekitar 3–5 meter.",
        "Retak kulit buaya ringan pada permukaan jalan yang perlu penutupan celah (sealing).",
        "Pengelupasan agregat permukaan aspal tipis di sekitar sambungan tambalan lama.",
        "Permukaan aspal mulai aus dan retak rambut pada sisi kiri lajur jalan.",
        "Retakan melintang ringan pada permukaan jalan yang berpotensi melebar saat hujan.",
    ],
    "baik": [
        "Kondisi perkerasan aspal mulus, rata, dan marka jalan terlihat jelas.",
        "Permukaan jalan mantap serta drainase bahu jalan berfungsi dengan baik.",
        "Ruas jalan baru selesai pemeliharaan berkala dan sangat layak dilalui.",
        "Lapisan perkerasan aspal rata tanpa lubang maupun retakan struktural.",
    ],
}

STATUS_PER_KELAS = {
    "rusak_berat": ["Menunggu Verifikasi", "Dalam Pengerjaan", "Terjadwal Perbaikan", "Menunggu Verifikasi"],
    "rusak_ringan": ["Menunggu Verifikasi", "Terjadwal Perbaikan", "Dalam Pengerjaan", "Menunggu Verifikasi"],
    "baik": ["Selesai Diperbaiki", "Selesai Diperbaiki", "Terjadwal Perbaikan"],
}


def bangun_315_skenario_bali() -> list[tuple]:
    """
    Menggabungkan 85 skenario koridor utama + 230 skenario perluasan di seluruh 57 Kecamatan resmi
    Provinsi Bali sehingga total tepat 315 laporan unik dengan koordinat daratan berbeda.
    Target distribusi 315 laporan:
      - rusak_berat  : 102 laporan
      - rusak_ringan : 118 laporan
      - baik         : 95 laporan
    """
    skenario = list(SKENARIO_UTAMA_85)

    # Hitung komposisi kelas saat ini dari 85 laporan pertama
    target_total = {"rusak_berat": 102, "rusak_ringan": 118, "baik": 95}
    current_cnt = {"rusak_berat": 0, "rusak_ringan": 0, "baik": 0}
    for item in skenario:
        current_cnt[item[0]] += 1

    sisa_kelas: list[str] = []
    # Susun urutan selang-seling deterministik dari sisa kuota tiap kelas (total 230)
    rem = {k: target_total[k] - current_cnt[k] for k in target_total}
    while sum(rem.values()) > 0:
        for cls in ("rusak_ringan", "rusak_berat", "baik"):
            if rem[cls] > 0:
                sisa_kelas.append(cls)
                rem[cls] -= 1

    assert len(skenario) + len(sisa_kelas) == 315

    # Daftar seluruh 57 Kecamatan; beri bobot putaran ekstra pada koridor padat agar skor IPPK bervariasi alami
    daftar_57 = list(KORIDOR_57_KECAMATAN.keys())
    koridor_prioritas = [
        ("Kab. Badung", "Kuta Utara"),
        ("Kota Denpasar", "Denpasar Selatan"),
        ("Kab. Bangli", "Kintamani"),
        ("Kab. Badung", "Kuta"),
        ("Kab. Tabanan", "Selemadeg"),
        ("Kab. Buleleng", "Sukasada"),
        ("Kab. Gianyar", "Sukawati"),
        ("Kota Denpasar", "Denpasar Barat"),
        ("Kab. Klungkung", "Nusa Penida"),
        ("Kab. Karangasem", "Selat"),
        ("Kab. Jembrana", "Melaya"),
    ]
    urutan_lokasi: list[tuple[str, str]] = []
    # Pastikan seluruh 57 kecamatan mendapatkan minimal 3 laporan tambahan (57 * 3 = 171), sisanya 59 di koridor padat & merata
    for putaran in range(3):
        for kk in daftar_57:
            urutan_lokasi.append(kk)
    idx_extra = 0
    while len(urutan_lokasi) < len(sisa_kelas):
        if idx_extra % 2 == 0:
            urutan_lokasi.append(koridor_prioritas[(idx_extra // 2) % len(koridor_prioritas)])
        else:
            urutan_lokasi.append(daftar_57[(idx_extra * 7) % len(daftar_57)])
        idx_extra += 1

    seen_coords = set()
    for t_cls, kab, kec, _ruas, _cat, _st, dlat, dlon in skenario:
        b = WILAYAH_BALI[kab][kec]
        seen_coords.add((round(b["lat"] + dlat, 6), round(b["lon"] + dlon, 6)))

    per_kec_counter: dict[tuple[str, str], int] = {}
    for i, cls in enumerate(sisa_kelas):
        kab, kec = urutan_lokasi[i]
        cnt = per_kec_counter.get((kab, kec), 0) + 1
        per_kec_counter[(kab, kec)] = cnt

        daftar_jalan, lat_min, lat_max, lon_min, lon_max = KORIDOR_57_KECAMATAN[(kab, kec)]
        nama_koridor = daftar_jalan[(cnt - 1) % len(daftar_jalan)]
        segmen_km = f"Segmen KM {(cnt % 6) + 1}.{(i * 3) % 9}"
        nama_ruas = f"{nama_koridor} ({segmen_km})"

        # Gunakan deret Halton/kuasi-acak deterministik di dalam kotak daratan aman kecamatan tersebut
        u = ((i * 0.61803398875) + (cnt * 0.271828)) % 1.0
        v = ((i * 0.41421356237) + (cnt * 0.314159)) % 1.0
        dlat = round(lat_min + u * (lat_max - lat_min), 6)
        dlon = round(lon_min + v * (lon_max - lon_min), 6)

        b = WILAYAH_BALI[kab][kec]
        cand_coord = (round(b["lat"] + dlat, 6), round(b["lon"] + dlon, 6))
        step_nudge = 1
        while cand_coord in seen_coords:
            dlat = round(dlat + 0.00035 * math.sin(step_nudge), 6)
            dlon = round(dlon + 0.00035 * math.cos(step_nudge), 6)
            cand_coord = (round(b["lat"] + dlat, 6), round(b["lon"] + dlon, 6))
            step_nudge += 1
        seen_coords.add(cand_coord)

        catatan = CATATAN_PER_KELAS[cls][(i + cnt) % len(CATATAN_PER_KELAS[cls])]
        status = STATUS_PER_KELAS[cls][(i + cnt) % len(STATUS_PER_KELAS[cls])]
        skenario.append((cls, kab, kec, nama_ruas, catatan, status, dlat, dlon))

    return skenario


def main():
    skenario_315 = bangun_315_skenario_bali()
    total_target = len(skenario_315)
    assert total_target >= 300, f"Jumlah laporan harus >= 300, saat ini: {total_target}"

    os.makedirs(SEED_POOL_DIR, exist_ok=True)
    os.makedirs(UPLOADS_DIR, exist_ok=True)

    # Kumpulkan daftar citra unik dari dataset_kondisi_jalan per kelas (250 citra/kelas -> ambil indeks 5..249 = 245 kandidat/kelas)
    pool_per_kelas = {}
    for cls in ["baik", "rusak_ringan", "rusak_berat"]:
        cls_dir = os.path.join(DATASET_DIR, cls)
        files = sorted(
            [
                os.path.join(cls_dir, f)
                for f in os.listdir(cls_dir)
                if f.lower().endswith((".jpg", ".jpeg", ".png"))
            ]
        )
        # Sisakan 5 pertama yang dipakai contoh uji cepat sample_*.jpg, gunakan 245 citra asli lainnya
        pool_per_kelas[cls] = files[5:]

    cursor_kelas = {"baik": 0, "rusak_ringan": 0, "rusak_berat": 0}
    used_source_files: set[str] = set()

    # Bersihkan berkas upload lama agar folder uploads rapi
    for old_f in glob.glob(os.path.join(UPLOADS_DIR, "*.jpg")):
        try:
            os.remove(old_f)
        except OSError:
            pass

    for old_s in glob.glob(os.path.join(SEED_POOL_DIR, "*.jpg")):
        try:
            os.remove(old_s)
        except OSError:
            pass

    engine = RoadDamageInferenceEngine(models_dir=MODELS_DIR, uploads_dir=UPLOADS_DIR)

    persist_json = os.path.join(DATA_DIR, "mongodb_local_store.json")
    if os.path.exists(persist_json):
        os.remove(persist_json)

    db = PUPRNoSQLDatabase(data_dir=DATA_DIR)
    db.col_laporan.delete_many({})
    db.col_prediksi.delete_many({})

    now = datetime.now(timezone.utc)
    print(f"Memproses {total_target} laporan unik menggunakan citra asli dataset_kondisi_jalan...")

    for idx, (target_cls, kab, kec, ruas, catatan, status, dlat, dlon) in enumerate(skenario_315, start=1):
        base_info = WILAYAH_BALI[kab][kec]
        lat = round(base_info["lat"] + dlat, 6)
        lon = round(base_info["lon"] + dlon, 6)
        ok_coord, msg_coord = validasi_koordinat_bali(lat, lon)
        if not ok_coord:
            raise ValueError(f"Koordinat skenario #{idx} ({kab} - {kec}) tidak valid: {msg_coord}")

        candidates = pool_per_kelas[target_cls]
        chosen_src = None
        hasil = None
        tiket_id = f"PUPR-BALI-2026-{idx:04d}"
        file_prefix = f"seed_{idx:03d}"

        while cursor_kelas[target_cls] < len(candidates):
            src_path = candidates[cursor_kelas[target_cls]]
            cursor_kelas[target_cls] += 1
            if src_path in used_source_files:
                continue
            with open(src_path, "rb") as f_in:
                b_data = f_in.read()
            res_try = engine.analyze_image_bytes(b_data, file_prefix=file_prefix, selected_model="mobilenetv2")
            if res_try["prediksi_kelas"] == target_cls:
                chosen_src = src_path
                hasil = res_try
                break

        if hasil is None:
            # Ambil citra unik berikutnya yang belum pernah dipakai sama sekali
            for fallback_src in candidates:
                if fallback_src not in used_source_files:
                    with open(fallback_src, "rb") as f_in:
                        b_data = f_in.read()
                    chosen_src = fallback_src
                    hasil = engine.analyze_image_bytes(b_data, file_prefix=file_prefix, selected_model="mobilenetv2")
                    break

        assert chosen_src is not None and hasil is not None, f"Kehabisan citra unik pada laporan ke-{idx}"
        used_source_files.add(chosen_src)
        shutil.copy2(chosen_src, os.path.join(SEED_POOL_DIR, f"{file_prefix}_{target_cls}.jpg"))

        # Sebarkan waktu laporan sepanjang 45 hari terakhir secara natural
        minutes_ago = (total_target - idx) * 205 + ((idx * 17) % 95)
        ts_iso = (now - timedelta(minutes=minutes_ago)).isoformat()

        db.simpan_laporan_dan_prediksi(
            tiket_id=tiket_id,
            id_pelapor_anonim=anonimkan_identitas_pelapor(f"warga_bali_2026_{idx:04d}"),
            kabupaten_kota=kab,
            kecamatan=kec,
            nama_ruas_jalan=ruas,
            catatan_warga=catatan,
            pii_disamarkan=False,
            lat=lat,
            lon=lon,
            hasil_analisis=hasil,
            status_penanganan=status,
            waktu_lapor_iso=ts_iso,
            auto_flush=False,
        )

        if idx % 45 == 0 or idx == total_target:
            print(f"  -> Progres: {idx}/{total_target} laporan unik selesai diproses")

    # Simpan seluruh 315 dokumen sekaligus ke berkas persistensi NoSQL
    db._flush_to_disk()

    assert len(used_source_files) == total_target, "Terdapat duplikasi citra!"
    stats = db.agregasi_dashboard_statistik()
    r = stats["ringkasan_utama"]
    print("======================================================================")
    print(f"SELESAI! Total Laporan NoSQL : {r['total_laporan']} citra unik dari dataset")
    print(f"  - Rusak Berat              : {r['rusak_berat']} titik")
    print(f"  - Rusak Ringan             : {r['rusak_ringan']} titik")
    print(f"  - Kondisi Baik             : {r['baik']} titik")
    print(f"  - Kecamatan Terwakili      : {len(stats['peringkat_prioritas_kecamatan'])} / 57 Kecamatan di 9 Kab/Kota")
    print(f"  - Prioritas #1             : {r['kecamatan_prioritas_utama']} (IPPK = {r['ippk_tertinggi']})")
    print("======================================================================")


if __name__ == "__main__":
    main()

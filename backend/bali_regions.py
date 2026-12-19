"""
Data Referensi Geospasial Resmi 9 Kabupaten/Kota & 57 Kecamatan di Provinsi Bali
beserta Kebijakan Teknis Penanganan Kerusakan Jalan Dinas PUPR.
"""

BALI_BOUNDS = {
    "min_lat": -8.92,
    "max_lat": -8.04,
    "min_lon": 114.40,
    "max_lon": 115.75,
    "center_lat": -8.4550,
    "center_lon": 115.1889,
}

KEBIJAKAN_PUPR = {
    "baik": {
        "kode_kelas": 0,
        "label_tampil": "Baik",
        "skor_keparahan": 0,
        "status_prioritas": "Normal / Terkendali",
        "rekomendasi_pupr": "Pemeliharaan rutin berkala, inspeksi marka jalan, dan pembersihan saluran drainase tepi.",
        "target_sla_hari": 90,
        "estimasi_tindakan": "Pemeliharaan Rutin",
    },
    "rusak_ringan": {
        "kode_kelas": 1,
        "label_tampil": "Rusak Ringan",
        "skor_keparahan": 1,
        "status_prioritas": "Prioritas Menengah (Preventif)",
        "rekomendasi_pupr": "Penambalan permukaan lokal (patching aspal dingin/panas) dan penutupan celah retakan (crack sealing) agar air hujan tidak meresap ke fondasi.",
        "target_sla_hari": 14,
        "estimasi_tindakan": "Patching & Sealing",
    },
    "rusak_berat": {
        "kode_kelas": 2,
        "label_tampil": "Rusak Berat",
        "skor_keparahan": 3,
        "status_prioritas": "Prioritas Utama / Darurat",
        "rekomendasi_pupr": "Pemasangan rambu peringatan darurat segera, pembongkaran titik amblas/lubang dalam, dan rekonstruksi struktural lapisan perkerasan aspal (overlay/rekonstruksi).",
        "target_sla_hari": 3,
        "estimasi_tindakan": "Rekonstruksi Segera",
    },
}

# Seluruh 9 Kabupaten/Kota dan 57 Kecamatan resmi di Provinsi Bali
WILAYAH_BALI = {
    "Kota Denpasar": {
        "Denpasar Barat": {"lat": -8.6635, "lon": 115.1975, "contoh_ruas": "Jl. Teuku Umar – Simpang Imam Bonjol"},
        "Denpasar Selatan": {"lat": -8.6980, "lon": 115.2350, "contoh_ruas": "Jl. Bypass Ngurah Rai – Ruas Sanur"},
        "Denpasar Timur": {"lat": -8.6515, "lon": 115.2440, "contoh_ruas": "Jl. Gatot Subroto Timur – Tohpati"},
        "Denpasar Utara": {"lat": -8.6285, "lon": 115.2155, "contoh_ruas": "Jl. Ahmad Yani Utara – Peguyangan"},
    },
    "Kab. Badung": {
        "Kuta": {"lat": -8.7235, "lon": 115.1752, "contoh_ruas": "Jl. Raya Kuta – Simpang Sunset Road"},
        "Kuta Selatan": {"lat": -8.7982, "lon": 115.1628, "contoh_ruas": "Jl. Raya Uluwatu – Jimbaran"},
        "Kuta Utara": {"lat": -8.6478, "lon": 115.1385, "contoh_ruas": "Jl. Raya Canggu – Tibubeneng"},
        "Mengwi": {"lat": -8.5624, "lon": 115.1761, "contoh_ruas": "Jl. Raya Mengwitani – Terminal Mengwi"},
        "Abiansemal": {"lat": -8.5180, "lon": 115.2165, "contoh_ruas": "Jl. Raya Blahkiuh – Sangeh"},
        "Petang": {"lat": -8.3685, "lon": 115.2215, "contoh_ruas": "Jl. Raya Petang – Pelaga"},
    },
    "Kab. Gianyar": {
        "Sukawati": {"lat": -8.5965, "lon": 115.2825, "contoh_ruas": "Jl. Raya Batubulan – Pasar Sukawati"},
        "Blahbatuh": {"lat": -8.5710, "lon": 115.3080, "contoh_ruas": "Jl. Bypass Dharma Giri – Blahbatuh"},
        "Gianyar": {"lat": -8.5445, "lon": 115.3255, "contoh_ruas": "Jl. Ngurah Rai – Pusat Kota Gianyar"},
        "Tampaksiring": {"lat": -8.4310, "lon": 115.3150, "contoh_ruas": "Jl. Ir. Soekarno – Tampaksiring"},
        "Ubud": {"lat": -8.5069, "lon": 115.2625, "contoh_ruas": "Jl. Raya Ubud – Peliatan"},
        "Tegallalang": {"lat": -8.4335, "lon": 115.2790, "contoh_ruas": "Jl. Raya Tegallalang – Ceking"},
        "Payangan": {"lat": -8.4140, "lon": 115.2445, "contoh_ruas": "Jl. Raya Payangan – Melinggih"},
    },
    "Kab. Tabanan": {
        "Kediri": {"lat": -8.5620, "lon": 115.1490, "contoh_ruas": "Jl. Raya Tanah Lot – Kediri"},
        "Tabanan": {"lat": -8.5405, "lon": 115.1250, "contoh_ruas": "Jl. Bypass Ir. Soekarno – Tabanan"},
        "Kerambitan": {"lat": -8.5495, "lon": 115.0830, "contoh_ruas": "Jl. Raya Kerambitan – Tibubiu"},
        "Marga": {"lat": -8.4870, "lon": 115.1695, "contoh_ruas": "Jl. Wisnu Marga – Taman Pujaan Bangsa"},
        "Penebel": {"lat": -8.4265, "lon": 115.1480, "contoh_ruas": "Jl. Raya Penebel – Jatiluwih"},
        "Baturiti": {"lat": -8.3260, "lon": 115.1665, "contoh_ruas": "Jl. Raya Denpasar–Singaraja (Bedugul)"},
        "Selemadeg": {"lat": -8.5045, "lon": 115.0250, "contoh_ruas": "Jl. Nasional Denpasar–Gilimanuk (Bajera)"},
        "Selemadeg Timur": {"lat": -8.5175, "lon": 115.0525, "contoh_ruas": "Jl. Raya Megati – Selemadeg Timur"},
        "Selemadeg Barat": {"lat": -8.4785, "lon": 114.9780, "contoh_ruas": "Jl. Raya Antosari – Lalanglinggah"},
        "Pupuan": {"lat": -8.3595, "lon": 115.0210, "contoh_ruas": "Jl. Raya Antosari–Pupuan"},
    },
    "Kab. Klungkung": {
        "Klungkung": {"lat": -8.5365, "lon": 115.4035, "contoh_ruas": "Jl. Untung Surapati – Semarapura"},
        "Banjarangkan": {"lat": -8.5315, "lon": 115.3675, "contoh_ruas": "Jl. Raya Takmung – Banjarangkan"},
        "Dawan": {"lat": -8.5370, "lon": 115.4435, "contoh_ruas": "Jl. Raya Goa Lawah – Kusamba"},
        "Nusa Penida": {"lat": -8.7278, "lon": 115.5444, "contoh_ruas": "Jl. Raya Toya Pakeh – Ped (Nusa Penida)"},
    },
    "Kab. Bangli": {
        "Bangli": {"lat": -8.4545, "lon": 115.3545, "contoh_ruas": "Jl. Brigjen Ngurah Rai – Kota Bangli"},
        "Susut": {"lat": -8.4550, "lon": 115.3310, "contoh_ruas": "Jl. Raya Kayuambua – Susut"},
        "Tembuku": {"lat": -8.4355, "lon": 115.3885, "contoh_ruas": "Jl. Raya Penelokan–Rendang (Tembuku)"},
        "Kintamani": {"lat": -8.2425, "lon": 115.3260, "contoh_ruas": "Jl. Raya Penelokan – Kintamani"},
    },
    "Kab. Karangasem": {
        "Karangasem": {"lat": -8.4480, "lon": 115.6125, "contoh_ruas": "Jl. Veteran – Amlapura"},
        "Manggis": {"lat": -8.4985, "lon": 115.5125, "contoh_ruas": "Jl. Raya Candidasa – Padangbai"},
        "Rendang": {"lat": -8.4215, "lon": 115.4310, "contoh_ruas": "Jl. Raya Besakih – Rendang"},
        "Sidemen": {"lat": -8.4785, "lon": 115.4420, "contoh_ruas": "Jl. Raya Sidemen – Talibeng"},
        "Selat": {"lat": -8.4280, "lon": 115.4850, "contoh_ruas": "Jl. Raya Selat – Duda"},
        "Bebandem": {"lat": -8.4285, "lon": 115.5560, "contoh_ruas": "Jl. Raya Sibetan – Bebandem"},
        "Abang": {"lat": -8.3845, "lon": 115.6020, "contoh_ruas": "Jl. Raya Culik – Amed (Abang)"},
        "Kubu": {"lat": -8.2685, "lon": 115.5615, "contoh_ruas": "Jl. Raya Tulamben – Tianyar (Kubu)"},
    },
    "Kab. Buleleng": {
        "Buleleng": {"lat": -8.1120, "lon": 115.0882, "contoh_ruas": "Jl. Ahmad Yani – Pusat Kota Singaraja"},
        "Sukasada": {"lat": -8.1745, "lon": 115.1030, "contoh_ruas": "Jl. Raya Gitgit – Pancasari (Sukasada)"},
        "Sawan": {"lat": -8.1285, "lon": 115.1540, "contoh_ruas": "Jl. Raya Sangsit – Bungkulan"},
        "Kubutambahan": {"lat": -8.0960, "lon": 115.2065, "contoh_ruas": "Jl. Raya Air Sanih – Kubutambahan"},
        "Tejakula": {"lat": -8.1335, "lon": 115.3315, "contoh_ruas": "Jl. Raya Singaraja–Amlapura (Tejakula)"},
        "Banjar": {"lat": -8.1920, "lon": 114.9960, "contoh_ruas": "Jl. Raya Lovina – Dencarik"},
        "Seririt": {"lat": -8.1915, "lon": 114.9385, "contoh_ruas": "Jl. Jenderal Sudirman – Seririt"},
        "Busungbiu": {"lat": -8.2665, "lon": 114.9745, "contoh_ruas": "Jl. Raya Seririt–Pupuan (Busungbiu)"},
        "Gerokgak": {"lat": -8.1945, "lon": 114.7890, "contoh_ruas": "Jl. Raya Singaraja–Gilimanuk (Pemuteran)"},
    },
    "Kab. Jembrana": {
        "Negara": {"lat": -8.3570, "lon": 114.6255, "contoh_ruas": "Jl. Ngurah Rai – Kota Negara"},
        "Jembrana": {"lat": -8.3560, "lon": 114.6650, "contoh_ruas": "Jl. Raya Yeh Kuning – Batuagung"},
        "Mendoyo": {"lat": -8.3685, "lon": 114.7315, "contoh_ruas": "Jl. Nasional Denpasar–Gilimanuk (Mendoyo)"},
        "Pekutatan": {"lat": -8.4210, "lon": 114.8725, "contoh_ruas": "Jl. Raya Medewi – Pekutatan"},
        "Melaya": {"lat": -8.2585, "lon": 114.5120, "contoh_ruas": "Jl. Raya Denpasar–Pelabuhan Gilimanuk"},
    },
}

STATUS_TIKET_VALID = [
    "Menunggu Verifikasi",
    "Terjadwal Perbaikan",
    "Dalam Pengerjaan",
    "Selesai Diperbaiki",
]


def validasi_koordinat_bali(lat: float, lon: float) -> tuple[bool, str]:
    """Memeriksa apakah titik koordinat berada dalam rentang geografis Provinsi Bali."""
    in_lat = BALI_BOUNDS["min_lat"] <= lat <= BALI_BOUNDS["max_lat"]
    in_lon = BALI_BOUNDS["min_lon"] <= lon <= BALI_BOUNDS["max_lon"]
    if in_lat and in_lon:
        return True, "Koordinat valid berada dalam wilayah Provinsi Bali."
    return (
        False,
        f"Koordinat ({lat:.5f}, {lon:.5f}) berada di luar batas geografis Provinsi Bali "
        f"(Lintang {BALI_BOUNDS['min_lat']} s/d {BALI_BOUNDS['max_lat']}, "
        f"Bujur {BALI_BOUNDS['min_lon']} s/d {BALI_BOUNDS['max_lon']}).",
    )

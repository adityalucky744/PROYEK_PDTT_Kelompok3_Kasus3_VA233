"""
Modul Basis Data NoSQL MongoDB:
- Mendukung koneksi langsung ke MongoDB Atlas / Server MongoDB Lokal melalui MONGO_URI.
- Fallback otomatis ke PyMongo In-Memory Engine (mongomock) dengan persistensi berkas JSON otomatis,
  sehingga data laporan tetap tersimpan permanen di laptop meskipun tanpa instalasi mongod lokal.
- Mengelola 3 Koleksi NoSQL:
    1. `laporan_warga`   (Data input laporan, koordinat GeoJSON, kecamatan/kabupaten di Bali, pelapor anonim)
    2. `hasil_prediksi`  (Hasil prediksi model ML/DL, skor keyakinan, perbandingan model, rekomendasi PUPR)
    3. `api_audit_logs`  (Catatan audit middleware REST API untuk pemantauan keamanan & performa)
- Menyediakan Pipeline Agregasi MongoDB (`$lookup`, `$unwind`, `$group`, `$project`, `$sort`)
  untuk Dashboard Pendukung Keputusan Prioritas Perbaikan Jalan per Kecamatan (Skor IPPK).
"""

import json
import os
import threading
from datetime import datetime, timedelta, timezone

import mongomock
import pymongo

from backend.bali_regions import STATUS_TIKET_VALID, WILAYAH_BALI
from backend.privacy import anonimkan_identitas_pelapor


class PUPRNoSQLDatabase:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.backups_dir = os.path.join(data_dir, "backups")
        self.persist_path = os.path.join(data_dir, "mongodb_local_store.json")
        os.makedirs(self.backups_dir, exist_ok=True)
        self._lock = threading.Lock()

        mongo_uri = os.environ.get("MONGO_URI", "").strip()
        db_name = os.environ.get("MONGO_DB_NAME", "db_pupr_jalan_bali").strip()

        self.is_live_mongo = False
        self.mode_label = "MongoDB Local Engine (PyMongo/mongomock + JSON Persistence)"

        if mongo_uri:
            try:
                client = pymongo.MongoClient(mongo_uri, serverSelectionTimeoutMS=4000)
                client.server_info()
                self.client = client
                self.db = client[db_name]
                self.is_live_mongo = True
                self.mode_label = "MongoDB Atlas / Server Live (PyMongo)"
            except Exception as exc:
                print(f"[DB-WARN] Gagal menghubungi MONGO_URI ({exc}). Menggunakan engine lokal persisten.")
                self.client = mongomock.MongoClient()
                self.db = self.client[db_name]
        else:
            self.client = mongomock.MongoClient()
            self.db = self.client[db_name]

        self.col_laporan = self.db["laporan_warga"]
        self.col_prediksi = self.db["hasil_prediksi"]
        self.col_logs = self.db["api_audit_logs"]

        self.col_laporan.create_index("tiket_id", unique=True)
        self.col_prediksi.create_index("tiket_id", unique=True)

        if not self.is_live_mongo:
            self._load_from_disk()

    # ------------------------------------------------------------------
    # Persistensi Lokal (Hanya saat berjalan di mode mongomock tanpa mongod)
    # ------------------------------------------------------------------
    def _load_from_disk(self):
        if not os.path.exists(self.persist_path):
            return
        try:
            with open(self.persist_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            if payload.get("laporan_warga"):
                self.col_laporan.delete_many({})
                self.col_laporan.insert_many(payload["laporan_warga"])
            if payload.get("hasil_prediksi"):
                self.col_prediksi.delete_many({})
                self.col_prediksi.insert_many(payload["hasil_prediksi"])
            if payload.get("api_audit_logs"):
                self.col_logs.delete_many({})
                self.col_logs.insert_many(payload["api_audit_logs"][-300:])
        except Exception as exc:
            print(f"[DB-WARN] Gagal memuat persistensi lokal: {exc}")

    def _flush_to_disk(self):
        if self.is_live_mongo:
            return
        with self._lock:
            payload = {
                "updated_at_utc": datetime.now(timezone.utc).isoformat(),
                "laporan_warga": list(self.col_laporan.find({}, {"_id": 0})),
                "hasil_prediksi": list(self.col_prediksi.find({}, {"_id": 0})),
                "api_audit_logs": list(self.col_logs.find({}, {"_id": 0}).sort("timestamp_utc", -1).limit(300)),
            }
            tmp_path = self.persist_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, self.persist_path)

    # ------------------------------------------------------------------
    # Operasi CRUD 2 Koleksi Utama + Koleksi Audit Log
    # ------------------------------------------------------------------
    def next_ticket_id(self) -> str:
        count = self.col_laporan.count_documents({})
        candidate_num = count + 1
        while True:
            tid = f"PUPR-BALI-2026-{candidate_num:04d}"
            if self.col_laporan.count_documents({"tiket_id": tid}) == 0:
                return tid
            candidate_num += 1

    def simpan_laporan_dan_prediksi(
        self,
        tiket_id: str,
        id_pelapor_anonim: str,
        kabupaten_kota: str,
        kecamatan: str,
        nama_ruas_jalan: str,
        catatan_warga: str,
        pii_disamarkan: bool,
        lat: float,
        lon: float,
        hasil_analisis: dict,
        status_penanganan: str = "Menunggu Verifikasi",
        waktu_lapor_iso: str | None = None,
        auto_flush: bool = True,
    ) -> dict:
        ts = waktu_lapor_iso or datetime.now(timezone.utc).isoformat()

        dok_laporan = {
            "tiket_id": tiket_id,
            "id_pelapor_anonim": id_pelapor_anonim,
            "kabupaten_kota": kabupaten_kota,
            "kecamatan": kecamatan,
            "nama_ruas_jalan": nama_ruas_jalan,
            "catatan_warga": catatan_warga,
            "pii_disamarkan": bool(pii_disamarkan),
            "lokasi_geojson": {
                "type": "Point",
                "coordinates": [round(float(lon), 6), round(float(lat), 6)],
            },
            "latitude": round(float(lat), 6),
            "longitude": round(float(lon), 6),
            "resolusi_asli": hasil_analisis["resolusi_asli"],
            "citra_urls": hasil_analisis["citra_urls"],
            "metrik_preprocessing": hasil_analisis["metrik_preprocessing"],
            "ringkasan_hog": hasil_analisis["ringkasan_hog"],
            "status_penanganan": status_penanganan,
            "waktu_lapor_utc": ts,
        }

        dok_prediksi = {
            "tiket_id": tiket_id,
            "kode_model_utama": hasil_analisis["kode_model_utama"],
            "nama_model_utama": hasil_analisis["nama_model_utama"],
            "prediksi_kelas": hasil_analisis["prediksi_kelas"],
            "label_tampil": hasil_analisis["label_tampil"],
            "skor_keyakinan": hasil_analisis["skor_keyakinan"],
            "probabilitas_kelas": hasil_analisis["probabilitas_kelas"],
            "skor_keparahan": hasil_analisis["skor_keparahan"],
            "status_prioritas": hasil_analisis["status_prioritas"],
            "estimasi_tindakan": hasil_analisis["estimasi_tindakan"],
            "rekomendasi_pupr": hasil_analisis["rekomendasi_pupr"],
            "target_sla_hari": hasil_analisis["target_sla_hari"],
            "waktu_inferensi_ms": hasil_analisis["waktu_inferensi_ms"],
            "perlu_verifikasi_manual": hasil_analisis["perlu_verifikasi_manual"],
            "perbandingan_model": hasil_analisis["perbandingan_model"],
            "waktu_prediksi_utc": ts,
        }

        self.col_laporan.insert_one(dict(dok_laporan))
        self.col_prediksi.insert_one(dict(dok_prediksi))
        if auto_flush:
            self._flush_to_disk()

        return {"laporan_warga": dok_laporan, "hasil_prediksi": dok_prediksi}

    def ambil_daftar_laporan(
        self,
        kabupaten: str = "",
        kecamatan: str = "",
        kelas: str = "",
        status: str = "",
        q: str = "",
        limit: int = 1000,
    ) -> list[dict]:
        match_laporan: dict = {}
        if kabupaten:
            match_laporan["kabupaten_kota"] = kabupaten
        if kecamatan:
            match_laporan["kecamatan"] = kecamatan
        if status:
            match_laporan["status_penanganan"] = status

        pipeline: list[dict] = []
        if match_laporan:
            pipeline.append({"$match": match_laporan})

        pipeline.extend(
            [
                {
                    "$lookup": {
                        "from": "hasil_prediksi",
                        "localField": "tiket_id",
                        "foreignField": "tiket_id",
                        "as": "prediksi",
                    }
                },
                {"$unwind": "$prediksi"},
            ]
        )

        if kelas:
            pipeline.append({"$match": {"prediksi.prediksi_kelas": kelas}})

        pipeline.extend(
            [
                {"$project": {"_id": 0, "prediksi._id": 0}},
                {"$sort": {"waktu_lapor_utc": -1}},
            ]
        )

        rows = list(self.col_laporan.aggregate(pipeline))
        if q:
            q_low = q.lower().strip()
            rows = [
                r
                for r in rows
                if q_low in r["tiket_id"].lower()
                or q_low in r["nama_ruas_jalan"].lower()
                or q_low in r["kecamatan"].lower()
                or q_low in r["kabupaten_kota"].lower()
                or q_low in r.get("catatan_warga", "").lower()
            ]
        return rows[: int(limit)]

    def ambil_detail_tiket(self, tiket_id: str) -> dict | None:
        lap = self.col_laporan.find_one({"tiket_id": tiket_id}, {"_id": 0})
        if not lap:
            return None
        pred = self.col_prediksi.find_one({"tiket_id": tiket_id}, {"_id": 0})
        return {"laporan_warga": lap, "hasil_prediksi": pred}

    def perbarui_status_tiket(self, tiket_id: str, status_baru: str) -> dict | None:
        if status_baru not in STATUS_TIKET_VALID:
            raise ValueError(f"Status tidak valid. Pilihan: {', '.join(STATUS_TIKET_VALID)}")
        res = self.col_laporan.update_one(
            {"tiket_id": tiket_id},
            {
                "$set": {
                    "status_penanganan": status_baru,
                    "waktu_update_status_utc": datetime.now(timezone.utc).isoformat(),
                }
            },
        )
        if res.matched_count == 0:
            return None
        self._flush_to_disk()
        return self.ambil_detail_tiket(tiket_id)

    # ------------------------------------------------------------------
    # Pipeline Agregasi MongoDB untuk Dashboard Pendukung Keputusan PUPR
    # ------------------------------------------------------------------
    def agregasi_dashboard_statistik(self) -> dict:
        # Pipeline Agregasi 1: Indeks Prioritas Perbaikan per Kecamatan (IPPK)
        pipeline_kecamatan = [
            {
                "$lookup": {
                    "from": "hasil_prediksi",
                    "localField": "tiket_id",
                    "foreignField": "tiket_id",
                    "as": "analitik",
                }
            },
            {"$unwind": "$analitik"},
            {
                "$group": {
                    "_id": {"kabupaten_kota": "$kabupaten_kota", "kecamatan": "$kecamatan"},
                    "total_laporan": {"$sum": 1},
                    "baik": {"$sum": {"$cond": [{"$eq": ["$analitik.prediksi_kelas", "baik"]}, 1, 0]}},
                    "rusak_ringan": {"$sum": {"$cond": [{"$eq": ["$analitik.prediksi_kelas", "rusak_ringan"]}, 1, 0]}},
                    "rusak_berat": {"$sum": {"$cond": [{"$eq": ["$analitik.prediksi_kelas", "rusak_berat"]}, 1, 0]}},
                    "belum_selesai": {
                        "$sum": {"$cond": [{"$ne": ["$status_penanganan", "Selesai Diperbaiki"]}, 1, 0]}
                    },
                    "indeks_prioritas_ippk": {"$sum": "$analitik.skor_keparahan"},
                    "rata_keyakinan": {"$avg": "$analitik.skor_keyakinan"},
                    "rata_latensi_ms": {"$avg": "$analitik.waktu_inferensi_ms"},
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "kabupaten_kota": "$_id.kabupaten_kota",
                    "kecamatan": "$_id.kecamatan",
                    "total_laporan": 1,
                    "baik": 1,
                    "rusak_ringan": 1,
                    "rusak_berat": 1,
                    "belum_selesai": 1,
                    "indeks_prioritas_ippk": 1,
                    "rata_keyakinan": 1,
                    "rata_latensi_ms": 1,
                }
            },
            {"$sort": {"indeks_prioritas_ippk": -1, "rusak_berat": -1, "total_laporan": -1}},
        ]

        peringkat_kecamatan = list(self.col_laporan.aggregate(pipeline_kecamatan))
        for idx, row in enumerate(peringkat_kecamatan, start=1):
            row["peringkat"] = idx
            row["rata_keyakinan_persen"] = round(float(row["rata_keyakinan"] or 0.0) * 100.0, 2)
            row["rata_latensi_ms"] = round(float(row["rata_latensi_ms"] or 0.0), 2)
            ippk = row["indeks_prioritas_ippk"]
            rb = row["rusak_berat"]
            if ippk >= 12 or rb >= 3:
                row["kategori_prioritas"] = "Prioritas I — Darurat"
                row["rekomendasi_keputusan"] = "Kerahkan tim teknis rekonstruksi aspal & pasang rambu pengaman segera (SLA ≤ 3 hari)."
            elif ippk >= 5 or row["rusak_ringan"] >= 2:
                row["kategori_prioritas"] = "Prioritas II — Preventif"
                row["rekomendasi_keputusan"] = "Jadwalkan unit pemeliharaan patching & crack sealing mingguan (SLA ≤ 14 hari)."
            else:
                row["kategori_prioritas"] = "Prioritas III — Rutin"
                row["rekomendasi_keputusan"] = "Kondisi relatif mantap; lanjutkan inspeksi drainase & pemeliharaan berkala."

        # Pipeline Agregasi 2: Rekapitulasi per Kabupaten/Kota se-Provinsi Bali
        pipeline_kabupaten = [
            {
                "$lookup": {
                    "from": "hasil_prediksi",
                    "localField": "tiket_id",
                    "foreignField": "tiket_id",
                    "as": "analitik",
                }
            },
            {"$unwind": "$analitik"},
            {
                "$group": {
                    "_id": "$kabupaten_kota",
                    "total_laporan": {"$sum": 1},
                    "baik": {"$sum": {"$cond": [{"$eq": ["$analitik.prediksi_kelas", "baik"]}, 1, 0]}},
                    "rusak_ringan": {"$sum": {"$cond": [{"$eq": ["$analitik.prediksi_kelas", "rusak_ringan"]}, 1, 0]}},
                    "rusak_berat": {"$sum": {"$cond": [{"$eq": ["$analitik.prediksi_kelas", "rusak_berat"]}, 1, 0]}},
                    "total_ippk": {"$sum": "$analitik.skor_keparahan"},
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "kabupaten_kota": "$_id",
                    "total_laporan": 1,
                    "baik": 1,
                    "rusak_ringan": 1,
                    "rusak_berat": 1,
                    "total_ippk": 1,
                }
            },
            {"$sort": {"total_ippk": -1, "rusak_berat": -1}},
        ]
        rekap_kabupaten = list(self.col_laporan.aggregate(pipeline_kabupaten))

        total_laporan = sum(r["total_laporan"] for r in peringkat_kecamatan)
        total_baik = sum(r["baik"] for r in peringkat_kecamatan)
        total_ringan = sum(r["rusak_ringan"] for r in peringkat_kecamatan)
        total_berat = sum(r["rusak_berat"] for r in peringkat_kecamatan)
        total_aktif = sum(r["belum_selesai"] for r in peringkat_kecamatan)

        all_preds = list(self.col_prediksi.find({}, {"_id": 0, "skor_keyakinan": 1, "waktu_inferensi_ms": 1, "perlu_verifikasi_manual": 1}))
        avg_conf = round(float(sum(p["skor_keyakinan"] for p in all_preds) / max(len(all_preds), 1)) * 100.0, 2)
        avg_lat = round(float(sum(p["waktu_inferensi_ms"] for p in all_preds) / max(len(all_preds), 1)), 2)
        low_conf_count = sum(1 for p in all_preds if p.get("perlu_verifikasi_manual"))

        kec_teratas = peringkat_kecamatan[0] if peringkat_kecamatan else None

        return {
            "ringkasan_utama": {
                "total_laporan": total_laporan,
                "baik": total_baik,
                "rusak_ringan": total_ringan,
                "rusak_berat": total_berat,
                "laporan_aktif_belum_selesai": total_aktif,
                "rata_keyakinan_persen": avg_conf,
                "rata_waktu_inferensi_ms": avg_lat,
                "perlu_verifikasi_manual": low_conf_count,
                "kecamatan_prioritas_utama": (
                    f"{kec_teratas['kecamatan']} ({kec_teratas['kabupaten_kota']})" if kec_teratas else "-"
                ),
                "ippk_tertinggi": kec_teratas["indeks_prioritas_ippk"] if kec_teratas else 0,
            },
            "peringkat_prioritas_kecamatan": peringkat_kecamatan,
            "rekap_kabupaten_kota": rekap_kabupaten,
        }

    # ------------------------------------------------------------------
    # Pemeliharaan Sistem: Audit Log, Deteksi Model Drift, & Backup NoSQL
    # ------------------------------------------------------------------
    def catat_audit_log(self, log_doc: dict):
        self.col_logs.insert_one(dict(log_doc))
        # Tidak mem-flush disk pada setiap GET statis agar ringan; flush dilakukan berkala / pada mutasi
        if log_doc.get("method") in ("POST", "PATCH", "PUT", "DELETE"):
            self._flush_to_disk()

    def evaluasi_kesehatan_dan_drift(self) -> dict:
        preds = list(self.col_prediksi.find({}, {"_id": 0, "skor_keyakinan": 1, "prediksi_kelas": 1, "waktu_inferensi_ms": 1}))
        n = len(preds)
        if n == 0:
            avg_conf, min_conf, low_ratio, avg_lat = 0.0, 0.0, 0.0, 0.0
        else:
            confs = [float(p["skor_keyakinan"]) for p in preds]
            avg_conf = sum(confs) / n
            min_conf = min(confs)
            low_ratio = sum(1 for c in confs if c < 0.70) / n
            avg_lat = sum(float(p["waktu_inferensi_ms"]) for p in preds) / n

        drift_alert = low_ratio >= 0.20
        backups = sorted(
            [f for f in os.listdir(self.backups_dir) if f.endswith(".json")],
            reverse=True,
        )
        recent_logs = list(self.col_logs.find({}, {"_id": 0}).sort("timestamp_utc", -1).limit(25))

        return {
            "database_mode": self.mode_label,
            "koleksi": {
                "laporan_warga": self.col_laporan.count_documents({}),
                "hasil_prediksi": self.col_prediksi.count_documents({}),
                "api_audit_logs": self.col_logs.count_documents({}),
            },
            "model_drift_monitor": {
                "jumlah_sampel_produksi": n,
                "rata_confidence_persen": round(avg_conf * 100.0, 2),
                "min_confidence_persen": round(min_conf * 100.0, 2),
                "rasio_low_confidence_persen": round(low_ratio * 100.0, 2),
                "ambang_toleransi_drift_persen": 20.0,
                "rata_latensi_ms": round(avg_lat, 2),
                "status_drift": (
                    "PERINGATAN DRIFT — Jadwalkan Kurasi Data Baru & Fine-Tuning Ulang"
                    if drift_alert
                    else "STABIL / TERKALIBRASI BAIK"
                ),
                "is_drift_detected": drift_alert,
            },
            "backup_terakhir": backups[0] if backups else "Belum ada snapshot manual",
            "daftar_backup": backups[:10],
            "audit_logs_terbaru": recent_logs,
        }

    def buat_backup_snapshot(self) -> dict:
        ts_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        fname = f"backup_pupr_bali_{ts_str}.json"
        fpath = os.path.join(self.backups_dir, fname)

        snapshot = {
            "backup_created_utc": datetime.now(timezone.utc).isoformat(),
            "database_mode": self.mode_label,
            "counts": {
                "laporan_warga": self.col_laporan.count_documents({}),
                "hasil_prediksi": self.col_prediksi.count_documents({}),
            },
            "collections": {
                "laporan_warga": list(self.col_laporan.find({}, {"_id": 0})),
                "hasil_prediksi": list(self.col_prediksi.find({}, {"_id": 0})),
            },
        }
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, indent=2, ensure_ascii=False)

        return {
            "filename": fname,
            "size_kb": round(os.path.getsize(fpath) / 1024.0, 2),
            "created_utc": snapshot["backup_created_utc"],
            "counts": snapshot["counts"],
        }


def seed_initial_bali_reports_if_empty(db: PUPRNoSQLDatabase, engine, seed_pool_dir: str):
    """
    Mengisi 18 laporan awal yang tersebar realistis di 9 Kabupaten/Kota Provinsi Bali
    menggunakan citra jalan ASLI dari Unseen Test Set apabila database masih kosong.
    """
    if db.col_laporan.count_documents({}) > 0:
        return
    if not os.path.isdir(seed_pool_dir):
        return

    skenario_bali = [
        # Rusak Berat (6 titik kritis di jalur padat wisata & logistik Bali)
        ("bali_seed_rusak_berat_01.jpg", "Kab. Badung", "Kuta Utara", "Jl. Raya Canggu – Simpang Batu Bolong", "Lubang cukup dalam di lajur kiri dekat tikungan, berbahaya bagi pengendara motor saat hujan.", "Menunggu Verifikasi", -0.0032, 0.0021),
        ("bali_seed_rusak_berat_02.jpg", "Kab. Badung", "Kuta", "Jl. Sunset Road – Timur Simpang Dewa Ruci", "Permukaan aspal amblas dan berlubang akibat beban kendaraan berat.", "Terjadwal Perbaikan", 0.0025, -0.0018),
        ("bali_seed_rusak_berat_03.jpg", "Kota Denpasar", "Denpasar Selatan", "Jl. Bypass Ngurah Rai – Ruas Suwung", "Kerusakan struktural lubang terbuka pada jalur utama menuju pelabuhan Benoa.", "Dalam Pengerjaan", -0.0041, 0.0034),
        ("bali_seed_rusak_berat_04.jpg", "Kab. Tabanan", "Selemadeg", "Jl. Nasional Denpasar–Gilimanuk KM 42", "Lubang jalan lebar pada jalur truk logistik lintas barat Bali.", "Menunggu Verifikasi", 0.0019, -0.0030),
        ("bali_seed_rusak_berat_05.jpg", "Kab. Bangli", "Kintamani", "Jl. Raya Penelokan – Jalur Truk Material", "Aspal terkelupas parah membentuk kawah di tanjakan berkabut.", "Menunggu Verifikasi", -0.0028, 0.0024),
        ("bali_seed_rusak_berat_06.jpg", "Kab. Klungkung", "Nusa Penida", "Jl. Raya Toya Pakeh – Crystal Bay", "Kerusakan berat badan jalan pada akses wisata harian Nusa Penida.", "Menunggu Verifikasi", 0.0035, -0.0029),
        # Rusak Ringan (6 titik retakan permukaan / aus awal)
        ("bali_seed_rusak_ringan_01.jpg", "Kota Denpasar", "Denpasar Barat", "Jl. Teuku Umar Barat – Marlboro", "Retak memanjang pada sambungan aspal tengah lajur kendaraan.", "Menunggu Verifikasi", 0.0022, 0.0015),
        ("bali_seed_rusak_ringan_02.jpg", "Kab. Gianyar", "Ubud", "Jl. Raya Peliatan – Teges Kanginan", "Retak rambut dan pengelupasan agregat halus di depan akses parkir.", "Terjadwal Perbaikan", -0.0021, 0.0028),
        ("bali_seed_rusak_ringan_03.jpg", "Kab. Gianyar", "Sukawati", "Jl. Raya Batubulan – Pasekan", "Retakan permukaan aspal mulai melebar setelah genangan hujan.", "Menunggu Verifikasi", 0.0030, -0.0020),
        ("bali_seed_rusak_ringan_04.jpg", "Kab. Badung", "Kuta Utara", "Jl. Raya Kerobokan – Umalas", "Retak kulit buaya ringan pada tepi bahu jalan, perlu patching preventif.", "Menunggu Verifikasi", -0.0050, 0.0042),
        ("bali_seed_rusak_ringan_05.jpg", "Kab. Buleleng", "Sukasada", "Jl. Raya Denpasar–Singaraja (Gitgit)", "Retak melintang ringan pada tikungan menurun wilayah perbukitan.", "Terjadwal Perbaikan", 0.0027, -0.0019),
        ("bali_seed_rusak_ringan_06.jpg", "Kab. Karangasem", "Manggis", "Jl. Raya Ulakan – Pelabuhan Padangbai", "Aus permukaan aspal ringan pada jalur angkutan penyeberangan.", "Menunggu Verifikasi", -0.0018, 0.0031),
        # Baik (6 titik verifikasi jalan mantap / pasca-pemeliharaan)
        ("bali_seed_baik_01.jpg", "Kota Denpasar", "Denpasar Timur", "Jl. Gatot Subroto Timur – Kesiman", "Laporan verifikasi berkala: lapis ulang aspal masih mulus dan marka jelas.", "Selesai Diperbaiki", 0.0014, -0.0022),
        ("bali_seed_baik_02.jpg", "Kab. Badung", "Kuta Selatan", "Jl. Nusa Dua Selatan – Kawasan ITDC", "Permukaan perkerasan jalan dalam kondisi baik dan drainase lancar.", "Selesai Diperbaiki", -0.0025, 0.0020),
        ("bali_seed_baik_03.jpg", "Kab. Badung", "Mengwi", "Jl. Raya Mengwitani – Simpang Kapal", "Kondisi aspal mantap pasca-pemeliharaan rutin triwulan lalu.", "Selesai Diperbaiki", 0.0021, 0.0017),
        ("bali_seed_baik_04.jpg", "Kab. Jembrana", "Negara", "Jl. Ngurah Rai – Pusat Kota Negara", "Permukaan jalan rata tanpa retakan struktural.", "Selesai Diperbaiki", -0.0016, 0.0025),
        ("bali_seed_baik_05.jpg", "Kab. Buleleng", "Buleleng", "Jl. Ahmad Yani – Pusat Kota Singaraja", "Inspeksi warga: kondisi jalan kota mulus dan layak dilalui.", "Selesai Diperbaiki", 0.0019, -0.0015),
        ("bali_seed_baik_06.jpg", "Kab. Klungkung", "Klungkung", "Jl. Untung Surapati – Semarapura", "Permukaan jalan baik dan bersih dari kerusakan.", "Selesai Diperbaiki", -0.0020, 0.0018),
    ]

    now = datetime.now(timezone.utc)
    print("[SEED] Menginisialisasi 18 laporan awal Provinsi Bali dari citra jalan asli Test Set...")
    for idx, (fname, kab, kec, ruas, catatan, status, dlat, dlon) in enumerate(skenario_bali, start=1):
        fpath = os.path.join(seed_pool_dir, fname)
        if not os.path.exists(fpath):
            continue
        with open(fpath, "rb") as f:
            img_bytes = f.read()

        kec_info = WILAYAH_BALI[kab][kec]
        lat = kec_info["lat"] + dlat
        lon = kec_info["lon"] + dlon
        tiket_id = f"PUPR-BALI-2026-{idx:04d}"
        file_prefix = f"seed_{idx:03d}"

        hasil = engine.analyze_image_bytes(img_bytes, file_prefix=file_prefix, selected_model="mobilenetv2")
        ts = (now - timedelta(hours=(len(skenario_bali) - idx) * 5)).isoformat()

        db.simpan_laporan_dan_prediksi(
            tiket_id=tiket_id,
            id_pelapor_anonim=anonimkan_identitas_pelapor(f"pelapor_bali_{idx}"),
            kabupaten_kota=kab,
            kecamatan=kec,
            nama_ruas_jalan=ruas,
            catatan_warga=catatan,
            pii_disamarkan=False,
            lat=lat,
            lon=lon,
            hasil_analisis=hasil,
            status_penanganan=status,
            waktu_lapor_iso=ts,
        )
    print("[SEED] Selesai menyimpan 18 laporan jalan asli ke koleksi MongoDB.")

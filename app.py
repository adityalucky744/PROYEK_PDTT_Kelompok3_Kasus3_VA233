"""
Aplikasi Web & REST API Sistem Informasi Pelaporan dan Prioritas Pemeliharaan Jalan (SIPPJ)
Dinas Pekerjaan Umum dan Penataan Ruang (PUPR) Provinsi Bali
------------------------------------------------------------------------------------------
Proyek Kelompok PDTT — Kelompok 3 (Studi Kasus 3: Deteksi Kerusakan Jalan dari Foto Warga)
Anggota Kelompok (Urut NIM Terkecil ke Terbesar):
  1. 240030148 - LUCKY KRISNA ADITYA
  2. 240030219 - KOMANG PUTRI SINTA
  3. 240030443 - DADANG IRAWAN
"""

import os
from dotenv import load_dotenv
from flask import Flask, g, jsonify, redirect, render_template, request, send_from_directory, session, url_for

from backend.auth import (
    ambil_pengguna_aktif,
    buat_token_pengguna,
    verifikasi_kredensial,
    wajib_login_api,
    wajib_petugas_pupr,
)
from backend.bali_regions import BALI_BOUNDS, KEBIJAKAN_PUPR, STATUS_TIKET_VALID, WILAYAH_BALI
from backend.database import PUPRNoSQLDatabase, seed_initial_bali_reports_if_empty
from backend.inference_engine import RoadDamageInferenceEngine
from backend.middleware import MAX_UPLOAD_BYTES, pasang_middleware_api, validasi_input_prediksi
from backend.privacy import anonimkan_identitas_pelapor, bersihkan_pii_teks

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")
DATA_DIR = os.path.join(BASE_DIR, "data")
SAMPLES_DIR = os.path.join(BASE_DIR, "static", "samples")
UPLOADS_DIR = os.path.join(BASE_DIR, "static", "uploads")
SEED_POOL_DIR = os.path.join(DATA_DIR, "seed_images")


def create_app() -> Flask:
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.secret_key = os.environ.get(
        "FLASK_SECRET_KEY", "sippj-pupr-bali-kelompok3-pdtt-2026-secret-key"
    )
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    app.config["JSON_AS_ASCII"] = False
    app.config["TEMPLATES_AUTO_RELOAD"] = True

    engine = RoadDamageInferenceEngine(models_dir=MODELS_DIR, uploads_dir=UPLOADS_DIR)
    db = PUPRNoSQLDatabase(data_dir=DATA_DIR)

    # Inisialisasi laporan awal Provinsi Bali berbasis citra jalan asli apabila database masih kosong
    seed_initial_bali_reports_if_empty(db=db, engine=engine, seed_pool_dir=SEED_POOL_DIR)

    # Pasang Middleware Validasi, Rate Limiter, & Audit Logging REST API
    pasang_middleware_api(app, db)

    # ------------------------------------------------------------------
    # Halaman Login & Antarmuka Web Utama (Berbasis Role Login)
    # ------------------------------------------------------------------
    @app.get("/login")
    def login_page():
        pengguna = ambil_pengguna_aktif()
        if pengguna:
            return redirect(url_for("index"))
        return render_template("login.html")

    @app.get("/")
    def index():
        pengguna = ambil_pengguna_aktif()
        if not pengguna:
            return redirect(url_for("login_page"))
        return render_template(
            "index.html",
            current_user=pengguna,
            is_petugas=(pengguna.get("role") == "petugas_pupr"),
            metadata=engine.metadata,
            wilayah_bali=WILAYAH_BALI,
            bali_bounds=BALI_BOUNDS,
            status_list=STATUS_TIKET_VALID,
            kebijakan_pupr=KEBIJAKAN_PUPR,
            db_mode=db.mode_label,
        )

    # ------------------------------------------------------------------
    # Endpoint REST API & Autentikasi Sesi
    # ------------------------------------------------------------------
    @app.get("/api/health")
    def api_health():
        return jsonify(
            {
                "ok": True,
                "service": "SIPPJ Dinas PUPR Provinsi Bali",
                "database_mode": db.mode_label,
                "models_loaded": {
                    "mobilenetv2": engine.mobilenet is not None,
                    "svm_hog": engine.svm_model is not None,
                    "rf_hog": engine.rf_model is not None,
                },
            }
        )

    @app.get("/api/auth/session")
    def api_auth_session():
        pengguna = ambil_pengguna_aktif()
        if pengguna:
            return jsonify(
                {
                    "ok": True,
                    "authenticated": True,
                    "role": pengguna["role"],
                    "role_label": pengguna["role_label"],
                    "user": pengguna,
                }
            )
        return jsonify(
            {
                "ok": True,
                "authenticated": False,
                "role": None,
                "role_label": None,
                "user": None,
            }
        )

    @app.post("/api/auth/login")
    def api_auth_login():
        body = request.get_json(silent=True) or {}
        username = (body.get("username") or "").strip()
        password = body.get("password") or ""

        profil = verifikasi_kredensial(username, password)
        if not profil:
            g.validation_note = "AUTH_LOGIN_FAILED"
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": "ID Pengguna atau kata sandi tidak sesuai.",
                    }
                ),
                401,
            )

        session.clear()
        session["sippj_user"] = profil
        token = buat_token_pengguna(profil)
        g.validation_note = f"AUTH_LOGIN_OK ({profil['username']}:{profil['role']})"
        return jsonify(
            {
                "ok": True,
                "message": f"Selamat datang, {profil['nama_lengkap']}.",
                "authenticated": True,
                "role": profil["role"],
                "role_label": profil["role_label"],
                "user": profil,
                "token": token,
            }
        )

    @app.post("/api/auth/logout")
    def api_auth_logout():
        prev = session.pop("sippj_user", None)
        session.clear()
        uname = prev["username"] if isinstance(prev, dict) and "username" in prev else "guest"
        g.validation_note = f"AUTH_LOGOUT ({uname})"
        return jsonify(
            {
                "ok": True,
                "message": "Anda telah keluar dari sistem.",
                "authenticated": False,
            }
        )

    @app.get("/api/wilayah-bali")
    @wajib_login_api
    def api_wilayah_bali():
        return jsonify(
            {
                "ok": True,
                "bounds": BALI_BOUNDS,
                "wilayah": WILAYAH_BALI,
                "status_valid": STATUS_TIKET_VALID,
                "kebijakan_pupr": KEBIJAKAN_PUPR,
            }
        )

    # Input Data Citra & Prediksi Model -> Simpan ke NoSQL
    @app.post("/api/predict")
    @wajib_login_api
    @validasi_input_prediksi
    def api_predict():
        kabupaten = request.form["kabupaten_kota"].strip()
        kecamatan = request.form["kecamatan"].strip()
        ruas_jalan = request.form["nama_ruas_jalan"].strip()
        lat = float(request.form["latitude"])
        lon = float(request.form["longitude"])
        selected_model = (request.form.get("model_pilihan") or "mobilenetv2").strip()

        identitas_input = request.form.get("identitas_pelapor", "")
        catatan_input = request.form.get("catatan_warga", "")
        id_anonim = anonimkan_identitas_pelapor(identitas_input)
        catatan_aman, pii_redacted = bersihkan_pii_teks(catatan_input)

        sample_name = os.path.basename((request.form.get("sample_filename") or "").strip())
        if sample_name:
            sample_path = os.path.join(SAMPLES_DIR, sample_name)
            if not os.path.isfile(sample_path):
                g.validation_note = "INVALID_SAMPLE_NAME"
                return jsonify({"ok": False, "error": "Berkas sampel uji tidak ditemukan."}), 404
            with open(sample_path, "rb") as f:
                img_bytes = f.read()
        else:
            img_bytes = request.files["foto"].read()

        tiket_id = db.next_ticket_id()
        file_prefix = tiket_id.lower().replace("-", "_")

        try:
            hasil_analisis = engine.analyze_image_bytes(
                image_bytes=img_bytes,
                file_prefix=file_prefix,
                selected_model=selected_model,
            )
        except ValueError as ve:
            g.validation_note = "INVALID_IMAGE_CONTENT"
            return jsonify({"ok": False, "error": str(ve)}), 400

        dok_tersimpan = db.simpan_laporan_dan_prediksi(
            tiket_id=tiket_id,
            id_pelapor_anonim=id_anonim,
            kabupaten_kota=kabupaten,
            kecamatan=kecamatan,
            nama_ruas_jalan=ruas_jalan,
            catatan_warga=catatan_aman,
            pii_disamarkan=pii_redacted,
            lat=lat,
            lon=lon,
            hasil_analisis=hasil_analisis,
        )

        return (
            jsonify(
                {
                    "ok": True,
                    "message": "Laporan kerusakan jalan berhasil dianalisis dan disimpan ke basis data NoSQL.",
                    "tiket_id": tiket_id,
                    "data": dok_tersimpan,
                }
            ),
            201,
        )

    # Daftar Data Laporan Warga & Hasil Prediksi
    @app.get("/api/reports")
    @wajib_login_api
    def api_reports():
        kabupaten = (request.args.get("kabupaten") or "").strip()
        kecamatan = (request.args.get("kecamatan") or "").strip()
        kelas = (request.args.get("kelas") or "").strip()
        status = (request.args.get("status") or "").strip()
        q = (request.args.get("q") or "").strip()
        try:
            limit = min(max(int(request.args.get("limit", "1000")), 1), 2000)
        except ValueError:
            limit = 1000

        daftar = db.ambil_daftar_laporan(
            kabupaten=kabupaten,
            kecamatan=kecamatan,
            kelas=kelas,
            status=status,
            q=q,
            limit=limit,
        )
        return jsonify({"ok": True, "count": len(daftar), "items": daftar})

    @app.get("/api/reports/<tiket_id>")
    @wajib_login_api
    def api_report_detail(tiket_id: str):
        detail = db.ambil_detail_tiket(tiket_id)
        if not detail:
            return jsonify({"ok": False, "error": f"Tiket '{tiket_id}' tidak ditemukan."}), 404
        return jsonify({"ok": True, "data": detail})

    @app.patch("/api/reports/<tiket_id>/status")
    @wajib_petugas_pupr
    def api_update_report_status(tiket_id: str):
        body = request.get_json(silent=True) or {}
        status_baru = (body.get("status_penanganan") or "").strip()
        try:
            updated = db.perbarui_status_tiket(tiket_id, status_baru)
        except ValueError as ve:
            g.validation_note = "INVALID_TICKET_STATUS"
            return jsonify({"ok": False, "error": str(ve)}), 400

        if not updated:
            return jsonify({"ok": False, "error": f"Tiket '{tiket_id}' tidak ditemukan."}), 404
        return jsonify(
            {
                "ok": True,
                "message": f"Status tiket {tiket_id} diperbarui menjadi '{status_baru}'.",
                "data": updated,
            }
        )

    # Statistik & Agregasi Prioritas Dashboard Keputusan
    @app.get("/api/statistics")
    @wajib_login_api
    def api_statistics():
        stats = db.agregasi_dashboard_statistik()
        return jsonify({"ok": True, "data": stats})

    # Endpoint 4: Metrik Evaluasi Pelatihan Model & Preprocessing (Khusus Petugas PUPR)
    @app.get("/api/model-metrics")
    @wajib_petugas_pupr
    def api_model_metrics():
        return jsonify({"ok": True, "metadata": engine.metadata})

    # Pemeliharaan Sistem, Model Drift, Audit Log & Backup NoSQL (Khusus Petugas PUPR)
    @app.get("/api/maintenance/status")
    @wajib_petugas_pupr
    def api_maintenance_status():
        return jsonify({"ok": True, "data": db.evaluasi_kesehatan_dan_drift()})

    @app.post("/api/maintenance/backup")
    @wajib_petugas_pupr
    def api_create_backup():
        info = db.buat_backup_snapshot()
        return jsonify({"ok": True, "message": "Snapshot backup basis data NoSQL berhasil dibuat.", "backup": info}), 201

    @app.get("/api/maintenance/backup/<filename>")
    @wajib_petugas_pupr
    def api_download_backup(filename: str):
        safe_name = os.path.basename(filename)
        fpath = os.path.join(db.backups_dir, safe_name)
        if not safe_name.endswith(".json") or not os.path.isfile(fpath):
            return jsonify({"ok": False, "error": "Berkas backup tidak ditemukan."}), 404
        return send_from_directory(db.backups_dir, safe_name, as_attachment=True)

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug_flag = os.environ.get("FLASK_DEBUG", "0") == "1"
    print(f"Menjalankan SIPPJ Dinas PUPR Provinsi Bali di http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, debug=debug_flag)

"""
Middleware Validasi, Rate Limiter, & Audit Log REST API:
1. Request ID & Latency Audit Middleware: Mengukur durasi setiap permintaan API, menyematkan header keamanan
   & observabilitas (`X-Request-ID`, `X-Response-Time-Ms`), serta mencatat ke koleksi NoSQL `api_audit_logs`.
2. Rate Limiting Middleware: Melindungi endpoint mutasi/inferensi dari penyalahgunaan spam/flooding.
3. Input & File Security Validator: Memvalidasi ukuran berkas, ekstensi citra, keberadaan wilayah resmi di Bali,
   dan batas koordinat geografis Provinsi Bali.
"""

import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from functools import wraps

from flask import g, jsonify, request

from backend.bali_regions import WILAYAH_BALI, validasi_koordinat_bali
from backend.privacy import anonimkan_ip_klien

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB


class SimpleRateLimiter:
    """Pembatas laju permintaan per alamat IP ter-hash (sliding window 60 detik)."""

    def __init__(self, max_requests: int = 30, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.buckets: dict[str, deque] = defaultdict(deque)

    def allow(self, client_key: str) -> bool:
        now = time.time()
        q = self.buckets[client_key]
        while q and (now - q[0]) > self.window_seconds:
            q.popleft()
        if len(q) >= self.max_requests:
            return False
        q.append(now)
        return True


rate_limiter = SimpleRateLimiter(max_requests=35, window_seconds=60)


def pasang_middleware_api(app, db):
    """Mendaftarkan before_request, after_request, dan error handlers standar JSON pada aplikasi Flask."""

    @app.before_request
    def _before_request():
        g.req_start_perf = time.perf_counter()
        g.request_id = f"req-{uuid.uuid4().hex[:10]}"
        g.validation_note = "OK"

        if request.path.startswith("/api/") and request.method in ("POST", "PATCH", "PUT", "DELETE"):
            ip_hash = anonimkan_ip_klien(request.remote_addr)
            if not rate_limiter.allow(ip_hash):
                g.validation_note = "RATE_LIMIT_EXCEEDED"
                return (
                    jsonify(
                        {
                            "ok": False,
                            "error": "Terlalu banyak permintaan dalam waktu singkat. Silakan tunggu beberapa detik.",
                            "request_id": g.request_id,
                        }
                    ),
                    429,
                )

    @app.after_request
    def _after_request(response):
        elapsed_ms = (time.perf_counter() - getattr(g, "req_start_perf", time.perf_counter())) * 1000.0
        req_id = getattr(g, "request_id", "req-unknown")

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.2f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"

        if request.path.startswith("/api/"):
            try:
                db.catat_audit_log(
                    {
                        "request_id": req_id,
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "method": request.method,
                        "endpoint": request.path,
                        "status_code": int(response.status_code),
                        "latency_ms": round(elapsed_ms, 2),
                        "client_ip_hash": anonimkan_ip_klien(request.remote_addr),
                        "note": getattr(g, "validation_note", "OK"),
                    }
                )
            except Exception:
                pass

        return response

    @app.errorhandler(413)
    def _err_too_large(_e):
        g.validation_note = "PAYLOAD_TOO_LARGE"
        return jsonify({"ok": False, "error": "Ukuran foto melebihi batas maksimum 8 MB."}), 413

    @app.errorhandler(404)
    def _err_not_found(e):
        if request.path.startswith("/api/"):
            g.validation_note = "NOT_FOUND"
            return jsonify({"ok": False, "error": "Endpoint atau sumber daya API tidak ditemukan."}), 404
        return e

    @app.errorhandler(500)
    def _err_internal(e):
        if request.path.startswith("/api/"):
            g.validation_note = f"INTERNAL_ERROR: {type(e).__name__}"
            return jsonify({"ok": False, "error": "Terjadi kesalahan internal pada server."}), 500
        return e


def validasi_input_prediksi(func):
    """Decorator middleware validasi form input laporan warga & berkas citra pada POST /api/predict."""

    @wraps(func)
    def _wrapper(*args, **kwargs):
        kabupaten = (request.form.get("kabupaten_kota") or "").strip()
        kecamatan = (request.form.get("kecamatan") or "").strip()
        ruas_jalan = (request.form.get("nama_ruas_jalan") or "").strip()
        sample_name = (request.form.get("sample_filename") or "").strip()

        if kabupaten not in WILAYAH_BALI:
            g.validation_note = "INVALID_KABUPATEN"
            return jsonify({"ok": False, "error": "Pilih Kabupaten/Kota yang valid di Provinsi Bali."}), 400

        if kecamatan not in WILAYAH_BALI[kabupaten]:
            g.validation_note = "INVALID_KECAMATAN"
            return jsonify({"ok": False, "error": f"Kecamatan '{kecamatan}' tidak terdaftar pada {kabupaten}."}), 400

        if len(ruas_jalan) < 3:
            g.validation_note = "INVALID_ROAD_NAME"
            return jsonify({"ok": False, "error": "Nama ruas jalan wajib diisi (minimal 3 karakter)."}), 400

        try:
            lat = float(request.form.get("latitude", ""))
            lon = float(request.form.get("longitude", ""))
        except ValueError:
            g.validation_note = "INVALID_COORDINATE_FORMAT"
            return jsonify({"ok": False, "error": "Koordinat Lintang (Latitude) dan Bujur (Longitude) harus berupa angka."}), 400

        valid_bali, msg_bali = validasi_koordinat_bali(lat, lon)
        if not valid_bali:
            g.validation_note = "OUTSIDE_BALI_BOUNDS"
            return jsonify({"ok": False, "error": msg_bali}), 400

        if not sample_name:
            if "foto" not in request.files or not request.files["foto"].filename:
                g.validation_note = "MISSING_IMAGE_FILE"
                return jsonify({"ok": False, "error": "Silakan unggah foto kondisi jalan atau pilih sampel uji."}), 400

            uploaded = request.files["foto"]
            import os
            ext = os.path.splitext(uploaded.filename)[1].lower()
            if ext not in ALLOWED_EXTENSIONS:
                g.validation_note = "UNSUPPORTED_FILE_TYPE"
                return (
                    jsonify(
                        {
                            "ok": False,
                            "error": f"Format berkas '{ext}' tidak didukung. Gunakan JPG, PNG, atau WEBP.",
                        }
                    ),
                    415,
                )

        return func(*args, **kwargs)

    return _wrapper

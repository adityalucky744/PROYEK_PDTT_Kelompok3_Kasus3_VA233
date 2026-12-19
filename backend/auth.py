"""
Modul Autentikasi & Pembatasan Hak Akses Berbasis Peran (RBAC)
--------------------------------------------------------------
Mendukung halaman login khusus (`/login`) dengan 2 peran pengguna:
1. `warga` (Label Role: `Warga`):
   - Hanya memiliki akses ke 3 menu: `Dashboard`, `Lapor Jalan`, dan `Data Laporan` (status baca-saja).
   - Identitas pelapor pada laporan tetap dianonimkan satu arah (SHA-256).
2. `petugas_pupr` (Label Role: `Petugas PUPR`):
   - Memiliki akses penuh ke 5 menu: `Dashboard`, `Lapor Jalan`, `Data Laporan` (ubah status perbaikan),
     `Evaluasi Model`, serta `Pemeliharaan & Log` (Model Drift, Backup NoSQL, & Audit Log Middleware).
"""

import os
from functools import wraps

from flask import current_app, g, jsonify, request, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

TOKEN_MAX_AGE_SECONDS = 8 * 3600  # Berlaku 8 jam


def _bangun_daftar_akun() -> dict[str, dict]:
    """Membangun daftar akun Warga dan Petugas Dinas PUPR dengan hash kata sandi Werkzeug."""
    admin_user = os.environ.get("PUPR_ADMIN_USER", "petugas.pupr").strip().lower()
    admin_pass = os.environ.get("PUPR_ADMIN_PASS", "puprbali2026").strip()
    warga_user = os.environ.get("PUPR_WARGA_USER", "warga.bali").strip().lower()
    warga_pass = os.environ.get("PUPR_WARGA_PASS", "warga2026").strip()

    admin_hash = generate_password_hash(admin_pass)
    warga_hash = generate_password_hash(warga_pass)

    return {
        # --- Akun Peran Warga / Masyarakat ---
        warga_user: {
            "username": warga_user,
            "password_hash": warga_hash,
            "nama_lengkap": "Warga Masyarakat Bali",
            "jabatan": "Pelapor Publik Kondisi Jalan",
            "role": "warga",
            "role_label": "Warga",
        },
        "warga": {
            "username": "warga",
            "password_hash": warga_hash,
            "nama_lengkap": "Warga Masyarakat Bali",
            "jabatan": "Pelapor Publik Kondisi Jalan",
            "role": "warga",
            "role_label": "Warga",
        },
        # --- Akun Peran Petugas Dinas PUPR ---
        admin_user: {
            "username": admin_user,
            "password_hash": admin_hash,
            "nama_lengkap": "Petugas Bina Marga",
            "jabatan": "Dinas PUPR Provinsi Bali",
            "role": "petugas_pupr",
            "role_label": "Petugas PUPR",
        },
        "240030148": {
            "username": "240030148",
            "password_hash": admin_hash,
            "nama_lengkap": "Lucky Krisna Aditya",
            "jabatan": "Petugas Teknis PUPR · 240030148",
            "role": "petugas_pupr",
            "role_label": "Petugas PUPR",
        },
        "240030219": {
            "username": "240030219",
            "password_hash": admin_hash,
            "nama_lengkap": "Komang Putri Sinta",
            "jabatan": "Petugas Teknis PUPR · 240030219",
            "role": "petugas_pupr",
            "role_label": "Petugas PUPR",
        },
        "240030443": {
            "username": "240030443",
            "password_hash": admin_hash,
            "nama_lengkap": "Dadang Irawan",
            "jabatan": "Petugas Teknis PUPR · 240030443",
            "role": "petugas_pupr",
            "role_label": "Petugas PUPR",
        },
    }


AKUN_SISTEM = _bangun_daftar_akun()


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.secret_key, salt="sippj-pupr-bali-rbac-v2")


def buat_token_pengguna(profil: dict) -> str:
    """Menerbitkan token bertanda tangan kriptografis untuk pengujian API."""
    payload = {
        "username": profil["username"],
        "nama_lengkap": profil["nama_lengkap"],
        "jabatan": profil["jabatan"],
        "role": profil["role"],
        "role_label": profil["role_label"],
    }
    return _serializer().dumps(payload)


def verifikasi_kredensial(username: str, password: str) -> dict | None:
    """Memvalidasi username dan kata sandi untuk peran Warga maupun Petugas PUPR."""
    key = (username or "").strip().lower()
    if not key or not password:
        return None
    record = AKUN_SISTEM.get(key)
    if not record:
        return None
    if not check_password_hash(record["password_hash"], password):
        return None
    return {
        "username": record["username"],
        "nama_lengkap": record["nama_lengkap"],
        "jabatan": record["jabatan"],
        "role": record["role"],
        "role_label": record["role_label"],
    }


def ambil_pengguna_aktif() -> dict | None:
    """Mengambil sesi pengguna aktif (Warga atau Petugas PUPR) dari cookie sesi atau header Bearer."""
    sess_user = session.get("sippj_user")
    if isinstance(sess_user, dict) and sess_user.get("role") in ("warga", "petugas_pupr"):
        return sess_user

    raw_token = ""
    auth_header = (request.headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        raw_token = auth_header[7:].strip()
    elif request.headers.get("X-PUPR-Token"):
        raw_token = request.headers.get("X-PUPR-Token", "").strip()

    if raw_token:
        try:
            data = _serializer().loads(raw_token, max_age=TOKEN_MAX_AGE_SECONDS)
            if isinstance(data, dict) and data.get("role") in ("warga", "petugas_pupr"):
                return data
        except (BadSignature, SignatureExpired):
            return None

    return None


def wajib_login_api(func):
    """Decorator Middleware: Mewajibkan sesi login aktif (baik Warga maupun Petugas PUPR)."""

    @wraps(func)
    def _wrapper(*args, **kwargs):
        pengguna = ambil_pengguna_aktif()
        if not pengguna:
            g.validation_note = "UNAUTHORIZED_NO_SESSION"
            return (
                jsonify(
                    {
                        "ok": False,
                        "code": "AUTH_REQUIRED",
                        "error": "Sesi belum aktif. Silakan login terlebih dahulu.",
                    }
                ),
                401,
            )
        g.pengguna_aktif = pengguna
        return func(*args, **kwargs)

    return _wrapper


def wajib_petugas_pupr(func):
    """Decorator Middleware: Membatasi endpoint khusus untuk peran `petugas_pupr`."""

    @wraps(func)
    def _wrapper(*args, **kwargs):
        pengguna = ambil_pengguna_aktif()
        if not pengguna:
            g.validation_note = "UNAUTHORIZED_NO_SESSION"
            return (
                jsonify(
                    {
                        "ok": False,
                        "code": "AUTH_REQUIRED",
                        "error": "Sesi belum aktif. Silakan login terlebih dahulu.",
                    }
                ),
                401,
            )
        if pengguna.get("role") != "petugas_pupr":
            g.validation_note = f"FORBIDDEN_ROLE ({pengguna.get('role')})"
            return (
                jsonify(
                    {
                        "ok": False,
                        "code": "PETUGAS_ONLY",
                        "error": "Akses ditolak. Fitur ini hanya tersedia untuk Petugas Dinas PUPR.",
                    }
                ),
                403,
            )

        g.pengguna_aktif = pengguna
        if request.method in ("POST", "PATCH", "PUT", "DELETE"):
            g.validation_note = f"OK (Petugas: {pengguna['username']})"
        return func(*args, **kwargs)

    return _wrapper

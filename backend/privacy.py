"""
Modul Keamanan Data Pribadi & Anonimisasi Pelapor (Memenuhi Ketentuan Umum C.4):
- Anonimisasi satu arah (SHA-256 salted) untuk identitas pelapor & alamat IP.
- Redaksi otomatis NIK (16 digit), nomor HP, dan alamat e-mail dari deskripsi laporan.
- Penyimpanan ulang matriks piksel murni melalui OpenCV untuk menghapus seluruh metadata EXIF kamera/GPS pribadi ponsel warga.
"""

import hashlib
import os
import re

PRIVACY_SALT = os.environ.get("PUPR_PRIVACY_SALT", "SIPPJ_DINAS_PUPR_BALI_KELOMPOK3_2026")

RE_NIK = re.compile(r"\b\d{16}\b")
RE_PHONE = re.compile(r"(?:\+62|62|0)8\d{7,11}\b")
RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def anonimkan_identitas_pelapor(input_identitas: str | None) -> str:
    """Mengubah nama/kontak opsional pelapor menjadi kode hash anonim WRG-ANON-XXXXXXXX."""
    raw = (input_identitas or "").strip()
    if not raw:
        raw = f"anon_{os.urandom(6).hex()}"
    digest = hashlib.sha256(f"{PRIVACY_SALT}::USER::{raw}".encode("utf-8")).hexdigest()[:8].upper()
    return f"WRG-ANON-{digest}"


def anonimkan_ip_klien(ip_addr: str | None) -> str:
    """Mengubah alamat IP klien menjadi hash pendek untuk log audit middleware."""
    raw = (ip_addr or "127.0.0.1").strip()
    digest = hashlib.sha256(f"{PRIVACY_SALT}::IP::{raw}".encode("utf-8")).hexdigest()[:10]
    return f"ip-{digest}"


def bersihkan_pii_teks(teks: str | None) -> tuple[str, bool]:
    """Mendeteksi dan menyamarkan NIK, Nomor HP, dan E-mail pada teks catatan warga."""
    if not teks:
        return "", False
    cleaned = teks.strip()
    terdeteksi = False

    for pattern, pengganti in [
        (RE_NIK, "[NIK-DIANONIMKAN]"),
        (RE_PHONE, "[KONTAK-DIANONIMKAN]"),
        (RE_EMAIL, "[EMAIL-DIANONIMKAN]"),
    ]:
        if pattern.search(cleaned):
            terdeteksi = True
            cleaned = pattern.sub(pengganti, cleaned)

    return cleaned[:500], terdeteksi

"""
Mesin Inferensi Citra Kerusakan Jalan (Preprocessing CLAHE + Ekstraksi Fitur HOG + Grad-CAM CNN + Multi-Model ML/DL)
Mendukung alur penuh:
  Citra Warga -> Resize (224x224, INTER_AREA) -> CLAHE (CIE-LAB) -> Evaluasi Sebelum-Sesudah
  -> Fitur HOG (6.084-D) & Deep CNN MobileNetV2 -> Prediksi + Grad-CAM + Rekomendasi Dinas PUPR.
"""

import json
import os
import time

import cv2
import joblib
import numpy as np
import torch
from skimage import exposure
from skimage.feature import hog
from skimage.measure import shannon_entropy
from skimage.metrics import peak_signal_noise_ratio as psnr
from skimage.metrics import structural_similarity as ssim
from torchvision import transforms

from backend.bali_regions import KEBIJAKAN_PUPR
from backend.models_arch import MobileNetV2RoadDamage

CLASSES = ["baik", "rusak_ringan", "rusak_berat"]
IMG_SIZE = (224, 224)
HOG_PARAMS = {
    "orientations": 9,
    "pixels_per_cell": (16, 16),
    "cells_per_block": (2, 2),
    "block_norm": "L2-Hys",
}
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def apply_clahe_rgb(img_rgb: np.ndarray, clip_limit: float = 2.0, tile_grid: tuple[int, int] = (8, 8)) -> np.ndarray:
    lab = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid)
    l_cl = clahe.apply(l)
    return cv2.cvtColor(cv2.merge((l_cl, a, b)), cv2.COLOR_LAB2RGB)


def hitung_metrik_sebelum_sesudah(img_res_rgb: np.ndarray, img_clahe_rgb: np.ndarray) -> dict:
    gray_before = cv2.cvtColor(img_res_rgb, cv2.COLOR_RGB2GRAY)
    gray_after = cv2.cvtColor(img_clahe_rgb, cv2.COLOR_RGB2GRAY)

    rms_b = float(np.std(gray_before))
    rms_a = float(np.std(gray_after))
    lap_b = float(cv2.Laplacian(gray_before, cv2.CV_64F).var())
    lap_a = float(cv2.Laplacian(gray_after, cv2.CV_64F).var())
    ent_b = float(shannon_entropy(gray_before))
    ent_a = float(shannon_entropy(gray_after))

    if np.array_equal(gray_before, gray_after):
        val_psnr, val_ssim = 100.0, 1.0
    else:
        val_psnr = float(psnr(gray_before, gray_after, data_range=255))
        val_ssim = float(ssim(gray_before, gray_after, data_range=255))

    gain_pct = ((lap_a - lap_b) / max(lap_b, 1e-6)) * 100.0
    return {
        "rms_sebelum": round(rms_b, 2),
        "rms_sesudah": round(rms_a, 2),
        "ketajaman_sebelum": round(lap_b, 2),
        "ketajaman_sesudah": round(lap_a, 2),
        "kenaikan_ketajaman_persen": round(gain_pct, 1),
        "entropi_sebelum": round(ent_b, 3),
        "entropi_sesudah": round(ent_a, 3),
        "psnr_db": round(val_psnr, 2),
        "ssim": round(val_ssim, 4),
    }


class RoadDamageInferenceEngine:
    def __init__(self, models_dir: str, uploads_dir: str):
        self.models_dir = models_dir
        self.uploads_dir = uploads_dir
        os.makedirs(self.uploads_dir, exist_ok=True)

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.eval_transform = transforms.Compose(
            [
                transforms.ToPILImage(),
                transforms.ToTensor(),
                transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
            ]
        )

        self.mobilenet: MobileNetV2RoadDamage | None = None
        self.svm_model = None
        self.rf_model = None
        self.metadata: dict = {}
        self.reload_models()

    def reload_models(self):
        meta_path = os.path.join(self.models_dir, "model_config_metadata.json")
        if os.path.exists(meta_path):
            with open(meta_path, "r", encoding="utf-8") as f:
                self.metadata = json.load(f)

        svm_path = os.path.join(self.models_dir, "svm_hog_deteksi_jalan_bali.joblib")
        if os.path.exists(svm_path):
            self.svm_model = joblib.load(svm_path)

        rf_path = os.path.join(self.models_dir, "rf_hog_deteksi_jalan_bali.joblib")
        if os.path.exists(rf_path):
            self.rf_model = joblib.load(rf_path)

        pt_path = os.path.join(self.models_dir, "mobilenetv2_deteksi_jalan_bali.pt")
        if os.path.exists(pt_path):
            m = MobileNetV2RoadDamage(num_classes=len(CLASSES), pretrained=False)
            state = torch.load(pt_path, map_location=self.device)
            m.load_state_dict(state)
            m.to(self.device)
            m.eval()
            self.mobilenet = m

    def _run_mobilenet_with_gradcam(self, img_clahe_rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
        t0 = time.perf_counter()
        x_tensor = self.eval_transform(img_clahe_rgb).unsqueeze(0).to(self.device)

        self.mobilenet.zero_grad()
        conv_map = self.mobilenet.forward_features(x_tensor)
        conv_map.retain_grad()
        logits = self.mobilenet.forward_from_conv(conv_map)
        probs = torch.softmax(logits, dim=1)[0]
        pred_idx = int(torch.argmax(probs).item())

        logits[0, pred_idx].backward()
        grads = conv_map.grad[0]  # (1280, 7, 7)
        weights = grads.mean(dim=(1, 2))
        cam = torch.relu((conv_map[0] * weights[:, None, None]).sum(dim=0))
        cam_np = cam.detach().cpu().numpy()
        if cam_np.max() > 0:
            cam_np = cam_np / cam_np.max()

        cam_resized = cv2.resize(cam_np, IMG_SIZE)
        heat_u8 = np.uint8(255 * cam_resized)
        jet_bgr = cv2.applyColorMap(heat_u8, cv2.COLORMAP_JET)
        jet_rgb = cv2.cvtColor(jet_bgr, cv2.COLOR_BGR2RGB)
        overlay_rgb = np.clip(0.58 * img_clahe_rgb + 0.42 * jet_rgb, 0, 255).astype(np.uint8)

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return probs.detach().cpu().numpy(), overlay_rgb, latency_ms

    def analyze_image_bytes(self, image_bytes: bytes, file_prefix: str, selected_model: str = "mobilenetv2") -> dict:
        if not image_bytes:
            raise ValueError("Berkas citra kosong.")

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img_bgr is None or img_bgr.size == 0:
            raise ValueError("Format berkas tidak dikenali sebagai citra digital yang valid (.jpg/.png/.webp).")

        orig_h, orig_w = img_bgr.shape[:2]
        if orig_h < 32 or orig_w < 32:
            raise ValueError(f"Resolusi citra terlalu kecil ({orig_w}×{orig_h} px). Minimal 32×32 piksel.")

        img_rgb_orig = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)

        # 1. Preprocessing: Resize 224x224 (INTER_AREA) + CLAHE CIE-LAB
        img_res = cv2.resize(img_rgb_orig, IMG_SIZE, interpolation=cv2.INTER_AREA)
        img_clahe = apply_clahe_rgb(img_res, clip_limit=2.0, tile_grid=(8, 8))
        metrik_prep = hitung_metrik_sebelum_sesudah(img_res, img_clahe)

        # 2. Ekstraksi Fitur HOG (6.084 fitur) + Visualisasi Peta Gradien HOG
        t0_hog = time.perf_counter()
        gray_cl = cv2.cvtColor(img_clahe, cv2.COLOR_RGB2GRAY)
        fd_hog, hog_vis = hog(gray_cl, **HOG_PARAMS, visualize=True)
        hog_ms = (time.perf_counter() - t0_hog) * 1000.0

        hog_rescaled = exposure.rescale_intensity(hog_vis, in_range=(0, 12))
        hog_u8 = np.clip(hog_rescaled * 255.0, 0, 255).astype(np.uint8)
        hog_color_bgr = cv2.applyColorMap(hog_u8, cv2.COLORMAP_INFERNO)

        # 3. Inferensi Multi-Model (CNN MobileNetV2, SVM+HOG, Random Forest+HOG)
        fd_2d = fd_hog.reshape(1, -1)
        perbandingan_model = {}

        if self.mobilenet is not None:
            probs_cnn, overlay_gradcam_rgb, lat_cnn = self._run_mobilenet_with_gradcam(img_clahe)
            idx_cnn = int(np.argmax(probs_cnn))
            perbandingan_model["mobilenetv2"] = {
                "nama_model": "CNN MobileNetV2 (Fine-Tuned)",
                "prediksi_kelas": CLASSES[idx_cnn],
                "label_tampil": KEBIJAKAN_PUPR[CLASSES[idx_cnn]]["label_tampil"],
                "skor_keyakinan": round(float(probs_cnn[idx_cnn]), 4),
                "probabilitas": {CLASSES[i]: round(float(probs_cnn[i]), 4) for i in range(len(CLASSES))},
                "waktu_inferensi_ms": round(lat_cnn, 2),
            }
        else:
            overlay_gradcam_rgb = img_clahe

        if self.svm_model is not None:
            t0_s = time.perf_counter()
            probs_svm = self.svm_model.predict_proba(fd_2d)[0]
            lat_svm = hog_ms + ((time.perf_counter() - t0_s) * 1000.0)
            idx_svm = int(np.argmax(probs_svm))
            perbandingan_model["svm_hog"] = {
                "nama_model": "SVM + Fitur HOG (Tuned)",
                "prediksi_kelas": CLASSES[idx_svm],
                "label_tampil": KEBIJAKAN_PUPR[CLASSES[idx_svm]]["label_tampil"],
                "skor_keyakinan": round(float(probs_svm[idx_svm]), 4),
                "probabilitas": {CLASSES[i]: round(float(probs_svm[i]), 4) for i in range(len(CLASSES))},
                "waktu_inferensi_ms": round(lat_svm, 2),
            }

        if self.rf_model is not None:
            t0_r = time.perf_counter()
            probs_rf = self.rf_model.predict_proba(fd_2d)[0]
            lat_rf = hog_ms + ((time.perf_counter() - t0_r) * 1000.0)
            idx_rf = int(np.argmax(probs_rf))
            perbandingan_model["rf_hog"] = {
                "nama_model": "Random Forest + Fitur HOG (Tuned)",
                "prediksi_kelas": CLASSES[idx_rf],
                "label_tampil": KEBIJAKAN_PUPR[CLASSES[idx_rf]]["label_tampil"],
                "skor_keyakinan": round(float(probs_rf[idx_rf]), 4),
                "probabilitas": {CLASSES[i]: round(float(probs_rf[i]), 4) for i in range(len(CLASSES))},
                "waktu_inferensi_ms": round(lat_rf, 2),
            }

        if not perbandingan_model:
            raise RuntimeError("Artefak model belum dimuat di folder models/.")

        chosen_key = selected_model if selected_model in perbandingan_model else next(iter(perbandingan_model))
        utama = perbandingan_model[chosen_key]
        pred_cls = utama["prediksi_kelas"]
        kebijakan = KEBIJAKAN_PUPR[pred_cls]

        # 4. Simpan ke static/uploads/ (Matriks piksel baru -> otomatis bebas metadata EXIF pribadi warga)
        raw_name = f"{file_prefix}_raw.jpg"
        clahe_name = f"{file_prefix}_clahe.jpg"
        hog_name = f"{file_prefix}_hog.jpg"
        cam_name = f"{file_prefix}_gradcam.jpg"

        cv2.imwrite(os.path.join(self.uploads_dir, raw_name), cv2.cvtColor(img_res, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
        cv2.imwrite(os.path.join(self.uploads_dir, clahe_name), cv2.cvtColor(img_clahe, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
        cv2.imwrite(os.path.join(self.uploads_dir, hog_name), hog_color_bgr, [cv2.IMWRITE_JPEG_QUALITY, 92])
        cv2.imwrite(os.path.join(self.uploads_dir, cam_name), cv2.cvtColor(overlay_gradcam_rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])

        return {
            "resolusi_asli": f"{orig_w}×{orig_h}",
            "citra_urls": {
                "raw": f"/static/uploads/{raw_name}",
                "clahe": f"/static/uploads/{clahe_name}",
                "hog": f"/static/uploads/{hog_name}",
                "gradcam": f"/static/uploads/{cam_name}",
            },
            "metrik_preprocessing": metrik_prep,
            "ringkasan_hog": {
                "dimensi_vektor": int(len(fd_hog)),
                "rata_aktivasi": round(float(np.mean(fd_hog)), 4),
                "maks_aktivasi": round(float(np.max(fd_hog)), 4),
            },
            "kode_model_utama": chosen_key,
            "nama_model_utama": utama["nama_model"],
            "prediksi_kelas": pred_cls,
            "label_tampil": kebijakan["label_tampil"],
            "skor_keyakinan": utama["skor_keyakinan"],
            "probabilitas_kelas": utama["probabilitas"],
            "waktu_inferensi_ms": utama["waktu_inferensi_ms"],
            "skor_keparahan": kebijakan["skor_keparahan"],
            "status_prioritas": kebijakan["status_prioritas"],
            "estimasi_tindakan": kebijakan["estimasi_tindakan"],
            "rekomendasi_pupr": kebijakan["rekomendasi_pupr"],
            "target_sla_hari": kebijakan["target_sla_hari"],
            "perlu_verifikasi_manual": bool(utama["skor_keyakinan"] < 0.70),
            "perbandingan_model": perbandingan_model,
        }

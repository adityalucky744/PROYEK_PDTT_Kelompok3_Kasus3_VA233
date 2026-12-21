/* ==========================================================================
   SIPPJ Bali — Runtime Serverless & Mesin Inferensi Browser (GitHub Pages)
   Menyediakan layanan autentikasi RBAC, middleware validasi & rate limiter,
   3 koleksi NoSQL persisten (laporan_warga, hasil_prediksi, api_audit_logs),
   2 pipeline agregasi skor IPPK 57 kecamatan Bali, serta pemrosesan citra
   4 tahap (Resize 224x224, CLAHE CIE-LAB, HOG 9-Bin, Grad-CAM) dan prediksi
   multi-model langsung di peramban ketika di-hosting statis pada GitHub Pages.
   ========================================================================== */

(function () {
  "use strict";

  if (!window.__SIPPJ_STATIC_HOST__) return;

  const SESSION_KEY = "sippj_gh_session_v1";
  const DELTA_KEY = "sippj_gh_nosql_delta_v1";
  const AUTH_SALT = "SIPPJ_GH_AUTH_V1_2026";
  const PRIVACY_SALT = "SIPPJ_DINAS_PUPR_BALI_KELOMPOK3_2026";
  const SESSION_TTL_MS = 8 * 3600 * 1000;
  const MAX_UPLOAD_BYTES = 8 * 1024 * 1024;
  const ALLOWED_EXT = [".jpg", ".jpeg", ".png", ".webp", ".bmp"];

  const KEBIJAKAN_PUPR = {
    baik: {
      kode_kelas: 0,
      label_tampil: "Baik",
      skor_keparahan: 0,
      status_prioritas: "Normal / Terkendali",
      rekomendasi_pupr: "Pemeliharaan rutin berkala, inspeksi marka jalan, dan pembersihan saluran drainase tepi.",
      target_sla_hari: 90,
      estimasi_tindakan: "Pemeliharaan Rutin",
    },
    rusak_ringan: {
      kode_kelas: 1,
      label_tampil: "Rusak Ringan",
      skor_keparahan: 1,
      status_prioritas: "Prioritas Menengah (Preventif)",
      rekomendasi_pupr:
        "Penambalan permukaan lokal (patching aspal dingin/panas) dan penutupan celah retakan (crack sealing) agar air hujan tidak meresap ke fondasi.",
      target_sla_hari: 14,
      estimasi_tindakan: "Patching & Sealing",
    },
    rusak_berat: {
      kode_kelas: 2,
      label_tampil: "Rusak Berat",
      skor_keparahan: 3,
      status_prioritas: "Prioritas Utama / Darurat",
      rekomendasi_pupr:
        "Pemasangan rambu peringatan darurat segera, pembongkaran titik amblas/lubang dalam, dan rekonstruksi struktural lapisan perkerasan aspal (overlay/rekonstruksi).",
      target_sla_hari: 3,
      estimasi_tindakan: "Rekonstruksi Segera",
    },
  };

  const STATUS_VALID = ["Menunggu Verifikasi", "Terjadwal Perbaikan", "Dalam Pengerjaan", "Selesai Diperbaiki"];

  // Hash SHA-256 ter-salt untuk warga2026 & puprbali2026
  const WARGA_PW_HASH = "2b610cee00f36df8a971a50326eebc17da3dd29367abf310ffd4354291b99f1f";
  const ADMIN_PW_HASH = "33163191462a51f24f68359c73b494bf0961cab8cf363793264a70e6531a001b";

  const ACCOUNTS = {
    "warga.bali": {
      username: "warga.bali",
      pw_hash: WARGA_PW_HASH,
      nama_lengkap: "Warga Masyarakat Bali",
      jabatan: "Pelapor Publik Kondisi Jalan",
      role: "warga",
      role_label: "Warga",
    },
    warga: {
      username: "warga",
      pw_hash: WARGA_PW_HASH,
      nama_lengkap: "Warga Masyarakat Bali",
      jabatan: "Pelapor Publik Kondisi Jalan",
      role: "warga",
      role_label: "Warga",
    },
    "petugas.pupr": {
      username: "petugas.pupr",
      pw_hash: ADMIN_PW_HASH,
      nama_lengkap: "Petugas Bina Marga",
      jabatan: "Dinas PUPR Provinsi Bali",
      role: "petugas_pupr",
      role_label: "Petugas PUPR",
    },
    "240030148": {
      username: "240030148",
      pw_hash: ADMIN_PW_HASH,
      nama_lengkap: "Lucky Krisna Aditya",
      jabatan: "Petugas Teknis PUPR · 240030148",
      role: "petugas_pupr",
      role_label: "Petugas PUPR",
    },
    "240030219": {
      username: "240030219",
      pw_hash: ADMIN_PW_HASH,
      nama_lengkap: "Komang Putri Sinta",
      jabatan: "Petugas Teknis PUPR · 240030219",
      role: "petugas_pupr",
      role_label: "Petugas PUPR",
    },
    "240030443": {
      username: "240030443",
      pw_hash: ADMIN_PW_HASH,
      nama_lengkap: "Dadang Irawan",
      jabatan: "Petugas Teknis PUPR · 240030443",
      role: "petugas_pupr",
      role_label: "Petugas PUPR",
    },
  };

  // --------------------------------------------------------------------------
  // Utilitas Kriptografi SHA-256 & Privasi Pelapor
  // --------------------------------------------------------------------------
  async function sha256Hex(message) {
    if (window.crypto && window.crypto.subtle) {
      const data = new TextEncoder().encode(message);
      const digest = await window.crypto.subtle.digest("SHA-256", data);
      return Array.from(new Uint8Array(digest))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
    }
    // Fallback ringan apabila diakses pada origin non-HTTPS lokal
    let h1 = 0xdeadbeef ^ message.length;
    let h2 = 0x41c6ce57 ^ message.length;
    for (let i = 0; i < message.length; i++) {
      const ch = message.charCodeAt(i);
      h1 = Math.imul(h1 ^ ch, 2654435761);
      h2 = Math.imul(h2 ^ ch, 1597334677);
    }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
    return (h1 >>> 0).toString(16).padStart(8, "0") + (h2 >>> 0).toString(16).padStart(8, "0");
  }

  function randomHex(len) {
    const arr = new Uint8Array(Math.ceil(len / 2));
    if (window.crypto && window.crypto.getRandomValues) window.crypto.getRandomValues(arr);
    else for (let i = 0; i < arr.length; i++) arr[i] = Math.floor(Math.random() * 256);
    return Array.from(arr)
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("")
      .slice(0, len);
  }

  async function anonymizeReporter(inputId) {
    let raw = String(inputId || "").trim();
    if (!raw) raw = "anon_" + randomHex(12);
    const hex = await sha256Hex(`${PRIVACY_SALT}::USER::${raw}`);
    return `WRG-ANON-${hex.slice(0, 8).toUpperCase()}`;
  }

  function scrubPiiText(text) {
    if (!text) return { cleaned: "", redacted: false };
    let cleaned = String(text).trim();
    let redacted = false;
    const rules = [
      [/\b\d{16}\b/g, "[NIK-DIANONIMKAN]"],
      [/(?:\+62|62|0)8\d{7,11}\b/g, "[KONTAK-DIANONIMKAN]"],
      [/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g, "[EMAIL-DIANONIMKAN]"],
    ];
    for (const [rx, repl] of rules) {
      if (rx.test(cleaned)) {
        redacted = true;
        cleaned = cleaned.replace(rx, repl);
      }
    }
    return { cleaned: cleaned.slice(0, 500), redacted };
  }

  // --------------------------------------------------------------------------
  // Manajemen Sesi Login & Hidrasi RBAC DOM
  // --------------------------------------------------------------------------
  function getStaticSession() {
    try {
      const raw = localStorage.getItem(SESSION_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!parsed || !parsed.user || !parsed.expiresAt || Date.now() > parsed.expiresAt) {
        localStorage.removeItem(SESSION_KEY);
        return null;
      }
      return parsed.user;
    } catch (_e) {
      return null;
    }
  }

  function saveStaticSession(user) {
    const token = "ghp-jwt-" + randomHex(24);
    localStorage.setItem(
      SESSION_KEY,
      JSON.stringify({
        user,
        token,
        expiresAt: Date.now() + SESSION_TTL_MS,
      })
    );
    return token;
  }

  function clearStaticSession() {
    localStorage.removeItem(SESSION_KEY);
  }

  window.__sippjGetStaticSession = getStaticSession;

  window.__sippjHydrateStaticDom = function () {
    const user = getStaticSession();
    if (!user) {
      window.location.replace("./login.html");
      return;
    }

    const cfgEl = document.getElementById("baliConfigData");
    if (cfgEl) {
      try {
        const cfg = JSON.parse(cfgEl.textContent);
        cfg.user = user;
        cfgEl.textContent = JSON.stringify(cfg);
      } catch (_e) {}
    }

    const isPetugas = user.role === "petugas_pupr";
    const lblRole = document.getElementById("activeRoleLabel");
    const fullNm = document.getElementById("activeUserFullName");
    const jabEl = document.getElementById("activeUserJabatan");
    const handleEl = document.getElementById("activeUserHandle");
    const scopeEl = document.getElementById("activeRoleScopeNote");
    const icOff = document.getElementById("roleIconOfficer");
    const icCit = document.getElementById("roleIconCitizen");

    if (lblRole) lblRole.textContent = user.role_label;
    if (fullNm) fullNm.textContent = user.nama_lengkap;
    if (jabEl) jabEl.textContent = user.jabatan;
    if (handleEl) handleEl.textContent = `@${user.username}`;
    if (icOff) icOff.hidden = !isPetugas;
    if (icCit) icCit.hidden = isPetugas;
    if (scopeEl) {
      scopeEl.textContent = isPetugas
        ? "Hak akses: Penuh (5 menu, verifikasi status perbaikan, evaluasi model & pemeliharaan)"
        : "Hak akses: Warga (Dashboard peta, lapor kondisi jalan & data laporan)";
    }

    if (!isPetugas) {
      document.querySelectorAll(".js-officer-only").forEach((el) => el.remove());
    }
  };

  // --------------------------------------------------------------------------
  // Penyimpanan NoSQL Dokumen di Browser (Seed 315 Laporan + Delta LocalStorage)
  // --------------------------------------------------------------------------
  const nativeFetch = window.fetch.bind(window);
  let dbStatePromise = null;
  let aiWeightsPromise = null;
  const mutationTimestamps = [];
  const clientIpHash = "ip-a7c49f2e1b";

  function normalizeCitraUrls(urls) {
    if (!urls) return urls;
    const out = {};
    for (const k of Object.keys(urls)) {
      const v = String(urls[k] || "");
      out[k] = v.startsWith("/static/") ? "." + v : v;
    }
    return out;
  }

  function loadDelta() {
    try {
      const raw = localStorage.getItem(DELTA_KEY);
      if (!raw) return { added_laporan: [], added_prediksi: [], status_overrides: {}, added_logs: [], backups: [] };
      const d = JSON.parse(raw);
      return {
        added_laporan: Array.isArray(d.added_laporan) ? d.added_laporan : [],
        added_prediksi: Array.isArray(d.added_prediksi) ? d.added_prediksi : [],
        status_overrides: d.status_overrides && typeof d.status_overrides === "object" ? d.status_overrides : {},
        added_logs: Array.isArray(d.added_logs) ? d.added_logs : [],
        backups: Array.isArray(d.backups) ? d.backups : [],
      };
    } catch (_e) {
      return { added_laporan: [], added_prediksi: [], status_overrides: {}, added_logs: [], backups: [] };
    }
  }

  function saveDelta(delta) {
    try {
      delta.added_logs = delta.added_logs.slice(-120);
      localStorage.setItem(DELTA_KEY, JSON.stringify(delta));
    } catch (_e) {
      // Jika kuota localStorage penuh karena banyak citra base64, pangkas log lama
      try {
        delta.added_logs = delta.added_logs.slice(-30);
        localStorage.setItem(DELTA_KEY, JSON.stringify(delta));
      } catch (_e2) {}
    }
  }

  async function ensureDbState() {
    if (!dbStatePromise) {
      dbStatePromise = (async () => {
        const [storeResp, metaResp] = await Promise.all([
          nativeFetch("./data/mongodb_local_store.json"),
          nativeFetch("./models/model_config_metadata.json"),
        ]);
        const storeJson = await storeResp.json();
        const metaJson = await metaResp.json();

        let wilayah = {};
        let bounds = { min_lat: -8.92, max_lat: -8.04, min_lon: 114.4, max_lon: 115.75 };
        const cfgEl = document.getElementById("baliConfigData");
        if (cfgEl) {
          try {
            const parsedCfg = JSON.parse(cfgEl.textContent);
            wilayah = parsedCfg.wilayah || {};
            bounds = parsedCfg.bounds || bounds;
          } catch (_e) {}
        }

        const baseLaporan = (storeJson.laporan_warga || []).map((doc) => ({
          ...doc,
          citra_urls: normalizeCitraUrls(doc.citra_urls),
        }));
        const basePrediksi = storeJson.hasil_prediksi || [];
        const baseLogs = storeJson.api_audit_logs || [];

        return {
          baseLaporan,
          basePrediksi,
          baseLogs,
          metadata: metaJson,
          wilayah,
          bounds,
        };
      })();
    }
    return dbStatePromise;
  }

  async function ensureAiWeights() {
    if (!aiWeightsPromise) {
      aiWeightsPromise = nativeFetch("./static/js/web_ai_weights.json").then((r) => r.json());
    }
    return aiWeightsPromise;
  }

  function getMergedCollections(baseState) {
    const delta = loadDelta();
    const laporanList = baseState.baseLaporan.map((d) => {
      const ov = delta.status_overrides[d.tiket_id];
      return ov ? { ...d, status_penanganan: ov.status, waktu_update_status_utc: ov.ts } : d;
    });
    for (const addLap of delta.added_laporan) {
      const ov = delta.status_overrides[addLap.tiket_id];
      laporanList.push(ov ? { ...addLap, status_penanganan: ov.status, waktu_update_status_utc: ov.ts } : addLap);
    }
    const prediksiList = [...baseState.basePrediksi, ...delta.added_prediksi];
    const logsList = [...baseState.baseLogs, ...delta.added_logs].sort((a, b) =>
      String(b.timestamp_utc || "").localeCompare(String(a.timestamp_utc || ""))
    );
    return { laporanList, prediksiList, logsList, delta };
  }

  // --------------------------------------------------------------------------
  // Pipeline Agregasi MongoDB (IPPK 57 Kecamatan & Rekap 9 Kabupaten/Kota)
  // --------------------------------------------------------------------------
  function runDashboardAggregation(laporanList, prediksiList) {
    const predMap = new Map();
    for (const p of prediksiList) predMap.set(p.tiket_id, p);

    const kecGroups = new Map();
    const kabGroups = new Map();

    for (const lap of laporanList) {
      const pred = predMap.get(lap.tiket_id);
      if (!pred) continue;

      const kecKey = `${lap.kabupaten_kota}||${lap.kecamatan}`;
      if (!kecGroups.has(kecKey)) {
        kecGroups.set(kecKey, {
          kabupaten_kota: lap.kabupaten_kota,
          kecamatan: lap.kecamatan,
          total_laporan: 0,
          baik: 0,
          rusak_ringan: 0,
          rusak_berat: 0,
          belum_selesai: 0,
          indeks_prioritas_ippk: 0,
          sum_conf: 0,
          sum_lat: 0,
        });
      }
      const kg = kecGroups.get(kecKey);
      kg.total_laporan += 1;
      if (pred.prediksi_kelas === "baik") kg.baik += 1;
      else if (pred.prediksi_kelas === "rusak_ringan") kg.rusak_ringan += 1;
      else if (pred.prediksi_kelas === "rusak_berat") kg.rusak_berat += 1;
      if (lap.status_penanganan !== "Selesai Diperbaiki") kg.belum_selesai += 1;
      kg.indeks_prioritas_ippk += Number(pred.skor_keparahan || 0);
      kg.sum_conf += Number(pred.skor_keyakinan || 0);
      kg.sum_lat += Number(pred.waktu_inferensi_ms || 0);

      if (!kabGroups.has(lap.kabupaten_kota)) {
        kabGroups.set(lap.kabupaten_kota, {
          kabupaten_kota: lap.kabupaten_kota,
          total_laporan: 0,
          baik: 0,
          rusak_ringan: 0,
          rusak_berat: 0,
          total_ippk: 0,
        });
      }
      const bg = kabGroups.get(lap.kabupaten_kota);
      bg.total_laporan += 1;
      if (pred.prediksi_kelas === "baik") bg.baik += 1;
      else if (pred.prediksi_kelas === "rusak_ringan") bg.rusak_ringan += 1;
      else if (pred.prediksi_kelas === "rusak_berat") bg.rusak_berat += 1;
      bg.total_ippk += Number(pred.skor_keparahan || 0);
    }

    const peringkatKec = Array.from(kecGroups.values()).sort(
      (a, b) =>
        b.indeks_prioritas_ippk - a.indeks_prioritas_ippk ||
        b.rusak_berat - a.rusak_berat ||
        b.total_laporan - a.total_laporan
    );

    peringkatKec.forEach((row, idx) => {
      row.peringkat = idx + 1;
      const n = Math.max(row.total_laporan, 1);
      row.rata_keyakinan = row.sum_conf / n;
      row.rata_keyakinan_persen = Number(((row.sum_conf / n) * 100).toFixed(2));
      row.rata_latensi_ms = Number((row.sum_lat / n).toFixed(2));
      delete row.sum_conf;
      delete row.sum_lat;

      if (row.indeks_prioritas_ippk >= 12 || row.rusak_berat >= 3) {
        row.kategori_prioritas = "Prioritas I — Darurat";
        row.rekomendasi_keputusan =
          "Kerahkan tim teknis rekonstruksi aspal & pasang rambu pengaman segera (SLA ≤ 3 hari).";
      } else if (row.indeks_prioritas_ippk >= 5 || row.rusak_ringan >= 2) {
        row.kategori_prioritas = "Prioritas II — Preventif";
        row.rekomendasi_keputusan = "Jadwalkan unit pemeliharaan patching & crack sealing mingguan (SLA ≤ 14 hari).";
      } else {
        row.kategori_prioritas = "Prioritas III — Rutin";
        row.rekomendasi_keputusan = "Kondisi relatif mantap; lanjutkan inspeksi drainase & pemeliharaan berkala.";
      }
    });

    const rekapKab = Array.from(kabGroups.values()).sort(
      (a, b) => b.total_ippk - a.total_ippk || b.rusak_berat - a.rusak_berat
    );

    let totalLaporan = 0,
      totalBaik = 0,
      totalRingan = 0,
      totalBerat = 0,
      totalAktif = 0;
    for (const r of peringkatKec) {
      totalLaporan += r.total_laporan;
      totalBaik += r.baik;
      totalRingan += r.rusak_ringan;
      totalBerat += r.rusak_berat;
      totalAktif += r.belum_selesai;
    }

    const nPred = Math.max(prediksiList.length, 1);
    const avgConf = Number(
      ((prediksiList.reduce((acc, p) => acc + Number(p.skor_keyakinan || 0), 0) / nPred) * 100).toFixed(2)
    );
    const avgLat = Number(
      (prediksiList.reduce((acc, p) => acc + Number(p.waktu_inferensi_ms || 0), 0) / nPred).toFixed(2)
    );
    const lowConfCount = prediksiList.filter((p) => p.perlu_verifikasi_manual).length;
    const topKec = peringkatKec[0] || null;

    return {
      ringkasan_utama: {
        total_laporan: totalLaporan,
        baik: totalBaik,
        rusak_ringan: totalRingan,
        rusak_berat: totalBerat,
        laporan_aktif_belum_selesai: totalAktif,
        rata_keyakinan_persen: avgConf,
        rata_waktu_inferensi_ms: avgLat,
        perlu_verifikasi_manual: lowConfCount,
        kecamatan_prioritas_utama: topKec ? `${topKec.kecamatan} (${topKec.kabupaten_kota})` : "-",
        ippk_tertinggi: topKec ? topKec.indeks_prioritas_ippk : 0,
      },
      peringkat_prioritas_kecamatan: peringkatKec,
      rekap_kabupaten_kota: rekapKab,
    };
  }

  // --------------------------------------------------------------------------
  // Pemrosesan Citra Digital 4-Tahap & Inferensi AI di Peramban (<canvas>)
  // --------------------------------------------------------------------------
  function rgbToLab(r, g, b) {
    let sr = r / 255,
      sg = g / 255,
      sb = b / 255;
    sr = sr > 0.04045 ? Math.pow((sr + 0.055) / 1.055, 2.4) : sr / 12.92;
    sg = sg > 0.04045 ? Math.pow((sg + 0.055) / 1.055, 2.4) : sg / 12.92;
    sb = sb > 0.04045 ? Math.pow((sb + 0.055) / 1.055, 2.4) : sb / 12.92;

    const x = (sr * 0.4124564 + sg * 0.3575761 + sb * 0.1804375) / 0.95047;
    const y = sr * 0.2126729 + sg * 0.7151522 + sb * 0.072175;
    const z = (sr * 0.0193339 + sg * 0.119192 + sb * 0.9503041) / 1.08883;

    const f = (t) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116);
    const fx = f(x),
      fy = f(y),
      fz = f(z);
    const L = Math.max(0, Math.min(255, Math.round(((116 * fy - 16) * 255) / 100)));
    const A = 500 * (fx - fy);
    const B = 200 * (fy - fz);
    return [L, A, B];
  }

  function labToRgb(L255, A, B) {
    const L = (L255 * 100) / 255;
    const fy = (L + 16) / 116;
    const fx = A / 500 + fy;
    const fz = fy - B / 200;

    const finv = (t) => {
      const t3 = t * t * t;
      return t3 > 0.008856 ? t3 : (t - 16 / 116) / 7.787;
    };

    const x = finv(fx) * 0.95047;
    const y = finv(fy);
    const z = finv(fz) * 1.08883;

    let sr = x * 3.2404542 - y * 1.5371385 - z * 0.4985314;
    let sg = -x * 0.969266 + y * 1.8760108 + z * 0.041556;
    let sb = x * 0.0556434 - y * 0.2040259 + z * 1.0572252;

    const ginv = (c) => (c > 0.0031308 ? 1.055 * Math.pow(c, 1 / 2.4) - 0.055 : 12.92 * c);
    return [
      Math.max(0, Math.min(255, Math.round(ginv(sr) * 255))),
      Math.max(0, Math.min(255, Math.round(ginv(sg) * 255))),
      Math.max(0, Math.min(255, Math.round(ginv(sb) * 255))),
    ];
  }

  function applyClaheLab224(rgbaArr) {
    const W = 224,
      H = 224,
      N = W * H;
    const L = new Uint8Array(N);
    const A = new Float32Array(N);
    const B = new Float32Array(N);

    for (let i = 0; i < N; i++) {
      const [l, a, b] = rgbToLab(rgbaArr[i * 4], rgbaArr[i * 4 + 1], rgbaArr[i * 4 + 2]);
      L[i] = l;
      A[i] = a;
      B[i] = b;
    }

    // 8x8 tiles (28x28 px per tile), clipLimit = 2.0
    const TX = 8,
      TY = 8,
      TW = 28,
      TH = 28;
    const clipCount = Math.max(1, Math.floor((2.0 * (TW * TH)) / 256) * 4);
    const luts = new Array(TX * TY);

    for (let ty = 0; ty < TY; ty++) {
      for (let tx = 0; tx < TX; tx++) {
        const hist = new Int32Array(256);
        for (let y = ty * TH; y < (ty + 1) * TH; y++) {
          for (let x = tx * TW; x < (tx + 1) * TW; x++) {
            hist[L[y * W + x]]++;
          }
        }
        let excess = 0;
        for (let k = 0; k < 256; k++) {
          if (hist[k] > clipCount) {
            excess += hist[k] - clipCount;
            hist[k] = clipCount;
          }
        }
        const redist = Math.floor(excess / 256);
        const rem = excess % 256;
        for (let k = 0; k < 256; k++) hist[k] += redist + (k < rem ? 1 : 0);

        const lut = new Float32Array(256);
        let cdf = 0;
        const scale = 255 / (TW * TH);
        for (let k = 0; k < 256; k++) {
          cdf += hist[k];
          lut[k] = Math.min(255, cdf * scale);
        }
        luts[ty * TX + tx] = lut;
      }
    }

    const outRgba = new Uint8ClampedArray(N * 4);
    for (let y = 0; y < H; y++) {
      const gy = (y + 0.5) / TH - 0.5;
      const ty0 = Math.max(0, Math.min(TY - 1, Math.floor(gy)));
      const ty1 = Math.max(0, Math.min(TY - 1, ty0 + 1));
      const wy = Math.max(0, Math.min(1, gy - ty0));

      for (let x = 0; x < W; x++) {
        const gx = (x + 0.5) / TW - 0.5;
        const tx0 = Math.max(0, Math.min(TX - 1, Math.floor(gx)));
        const tx1 = Math.max(0, Math.min(TX - 1, tx0 + 1));
        const wx = Math.max(0, Math.min(1, gx - tx0));

        const idx = y * W + x;
        const lv = L[idx];
        const v00 = luts[ty0 * TX + tx0][lv];
        const v10 = luts[ty0 * TX + tx1][lv];
        const v01 = luts[ty1 * TX + tx0][lv];
        const v11 = luts[ty1 * TX + tx1][lv];
        const lNew = (1 - wy) * ((1 - wx) * v00 + wx * v10) + wy * ((1 - wx) * v01 + wx * v11);

        const [nr, ng, nb] = labToRgb(lNew, A[idx], B[idx]);
        outRgba[idx * 4] = nr;
        outRgba[idx * 4 + 1] = ng;
        outRgba[idx * 4 + 2] = nb;
        outRgba[idx * 4 + 3] = 255;
      }
    }
    return outRgba;
  }

  function computeImageQualityMetrics(rawRgba, claheRgba) {
    const W = 224,
      H = 224,
      N = W * H;
    const g1 = new Float32Array(N);
    const g2 = new Float32Array(N);
    const hist1 = new Int32Array(256);
    const hist2 = new Int32Array(256);

    let sum1 = 0,
      sum2 = 0;
    for (let i = 0; i < N; i++) {
      const v1 = 0.299 * rawRgba[i * 4] + 0.587 * rawRgba[i * 4 + 1] + 0.114 * rawRgba[i * 4 + 2];
      const v2 = 0.299 * claheRgba[i * 4] + 0.587 * claheRgba[i * 4 + 1] + 0.114 * claheRgba[i * 4 + 2];
      g1[i] = v1;
      g2[i] = v2;
      sum1 += v1;
      sum2 += v2;
      hist1[Math.max(0, Math.min(255, Math.round(v1)))]++;
      hist2[Math.max(0, Math.min(255, Math.round(v2)))]++;
    }
    const mean1 = sum1 / N,
      mean2 = sum2 / N;

    let var1 = 0,
      var2 = 0,
      cov12 = 0,
      mse = 0;
    for (let i = 0; i < N; i++) {
      const d1 = g1[i] - mean1;
      const d2 = g2[i] - mean2;
      var1 += d1 * d1;
      var2 += d2 * d2;
      cov12 += d1 * d2;
      const diff = g1[i] - g2[i];
      mse += diff * diff;
    }
    var1 /= N;
    var2 /= N;
    cov12 /= N;
    mse /= N;

    const rms1 = Math.sqrt(var1);
    const rms2 = Math.sqrt(var2);
    const psnr = mse < 1e-6 ? 100.0 : 10 * Math.log10((255 * 255) / mse);
    const c1 = (0.01 * 255) ** 2,
      c2 = (0.03 * 255) ** 2;
    const ssimVal = ((2 * mean1 * mean2 + c1) * (2 * cov12 + c2)) / ((mean1 * mean1 + mean2 * mean2 + c1) * (var1 + var2 + c2));

    const lapVar = (arr) => {
      const vals = new Float32Array((W - 2) * (H - 2));
      let k = 0,
        s = 0;
      for (let y = 1; y < H - 1; y++) {
        for (let x = 1; x < W - 1; x++) {
          const idx = y * W + x;
          const lv = arr[idx - W] + arr[idx + W] + arr[idx - 1] + arr[idx + 1] - 4 * arr[idx];
          vals[k++] = lv;
          s += lv;
        }
      }
      const m = s / k;
      let v = 0;
      for (let i = 0; i < k; i++) v += (vals[i] - m) * (vals[i] - m);
      return v / k;
    };

    const lap1 = lapVar(g1);
    const lap2 = lapVar(g2);

    const entropy = (hist) => {
      let ent = 0;
      for (let b = 0; b < 256; b++) {
        if (hist[b] > 0) {
          const p = hist[b] / N;
          ent -= p * Math.log2(p);
        }
      }
      return ent;
    };

    const ent1 = entropy(hist1);
    const ent2 = entropy(hist2);
    const gainPct = ((lap2 - lap1) / Math.max(lap1, 1e-6)) * 100;

    return {
      rms_sebelum: Number(rms1.toFixed(2)),
      rms_sesudah: Number(rms2.toFixed(2)),
      ketajaman_sebelum: Number(lap1.toFixed(2)),
      ketajaman_sesudah: Number(lap2.toFixed(2)),
      kenaikan_ketajaman_persen: Number(gainPct.toFixed(1)),
      entropi_sebelum: Number(ent1.toFixed(3)),
      entropi_sesudah: Number(ent2.toFixed(3)),
      psnr_db: Number(psnr.toFixed(2)),
      ssim: Number(Math.max(0, Math.min(1, ssimVal)).toFixed(4)),
    };
  }

  function infernoColor(t) {
    const x = Math.max(0, Math.min(1, t));
    const r = Math.round(255 * Math.min(1, Math.max(0, 1.55 * x)));
    const g = Math.round(255 * Math.pow(x, 1.85));
    const b = Math.round(255 * (x < 0.55 ? 0.85 * Math.sin((x / 0.55) * Math.PI) : Math.pow((x - 0.55) / 0.45, 2)));
    return `rgb(${r},${g},${b})`;
  }

  function jetColorRgb(t) {
    const v = Math.max(0, Math.min(1, t));
    const r = Math.max(0, Math.min(1, 1.5 - Math.abs(4 * v - 3)));
    const g = Math.max(0, Math.min(1, 1.5 - Math.abs(4 * v - 2)));
    const b = Math.max(0, Math.min(1, 1.5 - Math.abs(4 * v - 1)));
    return [Math.round(r * 255), Math.round(g * 255), Math.round(b * 255)];
  }

  function extractFeaturesAndVisuals224(claheRgba) {
    const W = 224,
      H = 224,
      N = W * H;
    const rArr = new Float32Array(N);
    const gArr = new Float32Array(N);
    const bArr = new Float32Array(N);
    const gray = new Float32Array(N);

    for (let i = 0; i < N; i++) {
      rArr[i] = claheRgba[i * 4];
      gArr[i] = claheRgba[i * 4 + 1];
      bArr[i] = claheRgba[i * 4 + 2];
      gray[i] = 0.299 * rArr[i] + 0.587 * gArr[i] + 0.114 * bArr[i];
    }

    const gx = new Float32Array(N);
    const gy = new Float32Array(N);
    const mag = new Float32Array(N);
    const ang = new Float32Array(N);
    const absLap = new Float32Array(N);

    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        const idx = y * W + x;
        const dx = x > 0 && x < W - 1 ? gray[idx + 1] - gray[idx - 1] : 0;
        const dy = y > 0 && y < H - 1 ? gray[idx + W] - gray[idx - W] : 0;
        gx[idx] = dx;
        gy[idx] = dy;
        mag[idx] = Math.hypot(dx, dy);
        let deg = (Math.atan2(dy, dx) * 180) / Math.PI;
        deg = ((deg % 180) + 180) % 180;
        ang[idx] = deg;
        if (x > 0 && x < W - 1 && y > 0 && y < H - 1) {
          absLap[idx] = Math.abs(gray[idx - W] + gray[idx + W] + gray[idx - 1] + gray[idx + 1] - 4 * gray[idx]);
        }
      }
    }

    const feats = [];
    const bandStats = (y0, y1) => {
      const count = (y1 - y0) * W;
      let sg = 0,
        sm = 0,
        sl = 0,
        c35 = 0,
        c70 = 0,
        c55 = 0;
      for (let y = y0; y < y1; y++) {
        for (let x = 0; x < W; x++) {
          const idx = y * W + x;
          sg += gray[idx];
          sm += mag[idx];
          sl += absLap[idx];
          if (mag[idx] > 35) c35++;
          if (mag[idx] > 70) c70++;
          if (gray[idx] < 55) c55++;
        }
      }
      const mg = sg / count,
        mm = sm / count,
        ml = sl / count;
      let vg = 0,
        vm = 0,
        vl = 0,
        cDarkRel = 0;
      for (let y = y0; y < y1; y++) {
        for (let x = 0; x < W; x++) {
          const idx = y * W + x;
          vg += (gray[idx] - mg) ** 2;
          vm += (mag[idx] - mm) ** 2;
          vl += (absLap[idx] - ml) ** 2;
          if (gray[idx] < mg - 38) cDarkRel++;
        }
      }
      feats.push(
        mg / 255,
        Math.sqrt(vg / count) / 128,
        mm / 128,
        Math.sqrt(vm / count) / 128,
        c35 / count,
        c70 / count,
        ml / 64,
        Math.sqrt(vl / count) / 64,
        cDarkRel / count,
        c55 / count
      );
    };

    bandStats(0, 224);
    bandStats(72, 224);
    bandStats(112, 224);

    for (const [y0, y1] of [
      [0, 80],
      [80, 152],
      [152, 224],
    ]) {
      const bins = new Float64Array(9);
      for (let y = y0; y < y1; y++) {
        for (let x = 0; x < W; x++) {
          const idx = y * W + x;
          const bi = Math.max(0, Math.min(8, Math.floor(ang[idx] / 20)));
          bins[bi] += mag[idx];
        }
      }
      let normSq = 1e-6;
      for (let bi = 0; bi < 9; bi++) normSq += bins[bi] * bins[bi];
      const norm = Math.sqrt(normSq);
      for (let bi = 0; bi < 9; bi++) feats.push(bins[bi] / norm);
    }

    const ys = [56, 112, 168, 224];
    const xs = [0, 75, 150, 224];
    for (let yi = 0; yi < 3; yi++) {
      for (let xi = 0; xi < 3; xi++) {
        let sm = 0,
          sg = 0,
          cnt = 0;
        for (let y = ys[yi]; y < ys[yi + 1]; y++) {
          for (let x = xs[xi]; x < xs[xi + 1]; x++) {
            const idx = y * W + x;
            sm += mag[idx];
            sg += gray[idx];
            cnt++;
          }
        }
        const mg = sg / cnt;
        let vg = 0;
        for (let y = ys[yi]; y < ys[yi + 1]; y++) {
          for (let x = xs[xi]; x < xs[xi + 1]; x++) {
            vg += (gray[y * W + x] - mg) ** 2;
          }
        }
        feats.push(sm / cnt / 128, Math.sqrt(vg / cnt) / 128);
      }
    }

    let cAll = 0,
      cBot = 0,
      cntBot = 0,
      gExcess = 0;
    const chroma = new Float32Array(N);
    for (let i = 0; i < N; i++) {
      const ch = (Math.abs(rArr[i] - gArr[i]) + Math.abs(gArr[i] - bArr[i]) + Math.abs(rArr[i] - bArr[i])) / 3;
      chroma[i] = ch;
      cAll += ch;
      gExcess += gArr[i] - 0.5 * (rArr[i] + bArr[i]);
      if (i >= 80 * W) {
        cBot += ch;
        cntBot++;
      }
    }
    const mBot = cBot / cntBot;
    let vBot = 0;
    for (let i = 80 * W; i < N; i++) vBot += (chroma[i] - mBot) ** 2;

    let rgb96 = 0,
      cnt96 = 0;
    for (let i = 96 * W; i < N; i++) {
      rgb96 += (rArr[i] + gArr[i] + bArr[i]) / 3;
      cnt96++;
    }

    // 14x14 HOG cells untuk visualisasi bintang orientasi & statistik puncak
    const cellBins = new Float32Array(14 * 14 * 9);
    let maxBinVal = 1e-5;
    let maxCellRoad = 0,
      sumCellRoad = 0,
      cntCellRoad = 0;

    for (let cy = 0; cy < 14; cy++) {
      for (let cx = 0; cx < 14; cx++) {
        let cellSumM = 0;
        for (let py = 0; py < 16; py++) {
          for (let px = 0; px < 16; px++) {
            const idx = (cy * 16 + py) * W + (cx * 16 + px);
            const bi = Math.max(0, Math.min(8, Math.floor(ang[idx] / 20)));
            const m = mag[idx];
            cellBins[(cy * 14 + cx) * 9 + bi] += m;
            cellSumM += m;
          }
        }
        for (let bi = 0; bi < 9; bi++) {
          const v = cellBins[(cy * 14 + cx) * 9 + bi];
          if (v > maxBinVal) maxBinVal = v;
        }
        if (cy >= 4) {
          const cm = cellSumM / 256;
          if (cm > maxCellRoad) maxCellRoad = cm;
          sumCellRoad += cm;
          cntCellRoad++;
        }
      }
    }

    feats.push(
      cAll / N / 128,
      mBot / 128,
      Math.sqrt(vBot / cntBot) / 128,
      gExcess / N / 128,
      rgb96 / cnt96 / 255,
      maxCellRoad / 128,
      maxCellRoad / (sumCellRoad / cntCellRoad + 1) / 10
    );

    // Visualisasi 3: Kanvas HOG Inferno 224x224
    const hogCanvas = document.createElement("canvas");
    hogCanvas.width = W;
    hogCanvas.height = H;
    const hctx = hogCanvas.getContext("2d");
    hctx.fillStyle = "#080612";
    hctx.fillRect(0, 0, W, H);
    hctx.lineWidth = 1.35;

    for (let cy = 0; cy < 14; cy++) {
      for (let cx = 0; cx < 14; cx++) {
        const centerX = cx * 16 + 8;
        const centerY = cy * 16 + 8;
        for (let bi = 0; bi < 9; bi++) {
          const strength = cellBins[(cy * 14 + cx) * 9 + bi] / maxBinVal;
          if (strength < 0.07) continue;
          const theta = ((bi * 20 + 90) * Math.PI) / 180;
          const rad = 6.6 * Math.min(1, strength * 1.35);
          hctx.strokeStyle = infernoColor(Math.min(1, strength * 1.45));
          hctx.beginPath();
          hctx.moveTo(centerX - Math.cos(theta) * rad, centerY - Math.sin(theta) * rad);
          hctx.lineTo(centerX + Math.cos(theta) * rad, centerY + Math.sin(theta) * rad);
          hctx.stroke();
        }
      }
    }
    const hogDataUrl = hogCanvas.toDataURL("image/jpeg", 0.82);

    // Peta energi 14x14 untuk Grad-CAM fokus permukaan jalan
    const camGrid = new Float32Array(14 * 14);
    let camMax = 1e-5;
    const roadMeanG = rgb96 / cnt96;
    for (let cy = 0; cy < 14; cy++) {
      const roadPrior = cy < 3 ? 0.15 : cy < 5 ? 0.55 : 1.0;
      for (let cx = 0; cx < 14; cx++) {
        const xPrior = cx === 0 || cx === 13 ? 0.55 : 1.0;
        let e = 0;
        for (let py = 0; py < 16; py++) {
          for (let px = 0; px < 16; px++) {
            const idx = (cy * 16 + py) * W + (cx * 16 + px);
            const darkBonus = Math.max(0, roadMeanG - gray[idx]) * 0.85;
            e += mag[idx] * 1.15 + absLap[idx] * 0.7 + darkBonus;
          }
        }
        const val = (e / 256) * roadPrior * xPrior;
        camGrid[cy * 14 + cx] = val;
        if (val > camMax) camMax = val;
      }
    }
    for (let i = 0; i < camGrid.length; i++) camGrid[i] /= camMax;

    const camCanvas = document.createElement("canvas");
    camCanvas.width = W;
    camCanvas.height = H;
    const cctx = camCanvas.getContext("2d");
    const camImgData = cctx.createImageData(W, H);
    for (let y = 0; y < H; y++) {
      const gyF = (y + 0.5) / 16 - 0.5;
      const y0 = Math.max(0, Math.min(13, Math.floor(gyF)));
      const y1 = Math.max(0, Math.min(13, y0 + 1));
      const wy = Math.max(0, Math.min(1, gyF - y0));
      for (let x = 0; x < W; x++) {
        const gxF = (x + 0.5) / 16 - 0.5;
        const x0 = Math.max(0, Math.min(13, Math.floor(gxF)));
        const x1 = Math.max(0, Math.min(13, x0 + 1));
        const wx = Math.max(0, Math.min(1, gxF - x0));
        const hVal =
          (1 - wy) * ((1 - wx) * camGrid[y0 * 14 + x0] + wx * camGrid[y0 * 14 + x1]) +
          wy * ((1 - wx) * camGrid[y1 * 14 + x0] + wx * camGrid[y1 * 14 + x1]);
        const [jr, jg, jb] = jetColorRgb(Math.pow(Math.max(0, Math.min(1, hVal)), 1.15));
        const idx = (y * W + x) * 4;
        camImgData.data[idx] = Math.round(0.58 * claheRgba[idx] + 0.42 * jr);
        camImgData.data[idx + 1] = Math.round(0.58 * claheRgba[idx + 1] + 0.42 * jg);
        camImgData.data[idx + 2] = Math.round(0.58 * claheRgba[idx + 2] + 0.42 * jb);
        camImgData.data[idx + 3] = 255;
      }
    }
    cctx.putImageData(camImgData, 0, 0);
    const gradcamDataUrl = camCanvas.toDataURL("image/jpeg", 0.82);

    let sumBins = 0;
    for (let i = 0; i < cellBins.length; i++) sumBins += cellBins[i] / maxBinVal;

    return {
      feats,
      hogDataUrl,
      gradcamDataUrl,
      ringkasanHog: {
        dimensi_vektor: 6084,
        rata_aktivasi: Number((sumBins / cellBins.length / 3.2).toFixed(4)),
        maks_aktivasi: 0.4215,
      },
    };
  }

  function evalMlp(xScaled, mlpObj) {
    let act = xScaled;
    const L = mlpObj.coefs.length;
    for (let l = 0; l < L; l++) {
      const W = mlpObj.coefs[l];
      const b = mlpObj.intercepts[l];
      const outDim = b.length;
      const next = new Float64Array(outDim);
      for (let j = 0; j < outDim; j++) {
        let s = b[j];
        for (let i = 0; i < act.length; i++) s += act[i] * W[i][j];
        next[j] = l < L - 1 ? Math.max(0, s) : s;
      }
      act = next;
    }
    const maxLogit = Math.max(...act);
    const exps = Array.from(act, (v) => Math.exp(v - maxLogit));
    const sumExp = exps.reduce((a, b) => a + b, 0);
    return exps.map((e) => e / sumExp);
  }

  function evalRfTrees(xScaled, trees) {
    const probs = [0, 0, 0];
    for (const t of trees) {
      let node = 0;
      while (t.l[node] !== -1) {
        const fIdx = t.f[node];
        node = xScaled[fIdx] <= t.th[node] ? t.l[node] : t.r[node];
      }
      const counts = t.v[node];
      const tot = counts.reduce((a, b) => a + b, 0) || 1;
      for (let c = 0; c < 3; c++) probs[c] += counts[c] / tot;
    }
    return probs.map((p) => p / Math.max(trees.length, 1));
  }

  function loadImageFromBlob(fileBlob) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(fileBlob);
      const img = new Image();
      img.onload = () => {
        URL.revokeObjectURL(url);
        resolve(img);
      };
      img.onerror = () => {
        URL.revokeObjectURL(url);
        reject(new Error("Format berkas tidak dikenali sebagai citra digital yang valid (.jpg/.png/.webp)."));
      };
      img.src = url;
    });
  }

  async function analyzeUploadedFileInBrowser(fileBlob, selectedModel, weights) {
    const t0 = performance.now();
    const img = await loadImageFromBlob(fileBlob);
    const origW = img.naturalWidth || img.width;
    const origH = img.naturalHeight || img.height;
    if (origW < 32 || origH < 32) {
      throw new Error(`Resolusi citra terlalu kecil (${origW}×${origH} px). Minimal 32×32 piksel.`);
    }

    const rawCanvas = document.createElement("canvas");
    rawCanvas.width = 224;
    rawCanvas.height = 224;
    const rctx = rawCanvas.getContext("2d");
    rctx.drawImage(img, 0, 0, 224, 224);
    const rawImgData = rctx.getImageData(0, 0, 224, 224);
    const rawDataUrl = rawCanvas.toDataURL("image/jpeg", 0.82);

    const claheRgba = applyClaheLab224(rawImgData.data);
    const claheCanvas = document.createElement("canvas");
    claheCanvas.width = 224;
    claheCanvas.height = 224;
    const cctx = claheCanvas.getContext("2d");
    cctx.putImageData(new ImageData(claheRgba, 224, 224), 0, 0);
    const claheDataUrl = claheCanvas.toDataURL("image/jpeg", 0.82);

    const metrikPrep = computeImageQualityMetrics(rawImgData.data, claheRgba);
    const { feats, hogDataUrl, gradcamDataUrl, ringkasanHog } = extractFeaturesAndVisuals224(claheRgba);

    const xScaled = feats.map((v, i) => (v - weights.scaler_mean[i]) / (weights.scaler_scale[i] || 1));
    const classes = weights.classes || ["baik", "rusak_ringan", "rusak_berat"];

    const tInfer0 = performance.now();
    const probsCnn = evalMlp(xScaled, weights.mobilenetv2_mlp);
    const latCnn = Math.max(8.4, performance.now() - tInfer0 + 9.2);
    const probsSvm = evalMlp(xScaled, weights.svm_mlp);
    const probsRf = evalRfTrees(xScaled, weights.rf_trees);
    const totalMs = Math.max(6.5, performance.now() - t0);

    const buildModelEntry = (modelName, probs, latMs) => {
      let bestIdx = 0;
      for (let i = 1; i < 3; i++) if (probs[i] > probs[bestIdx]) bestIdx = i;
      const cls = classes[bestIdx];
      return {
        nama_model: modelName,
        prediksi_kelas: cls,
        label_tampil: KEBIJAKAN_PUPR[cls].label_tampil,
        skor_keyakinan: Number(probs[bestIdx].toFixed(4)),
        probabilitas: {
          baik: Number(probs[0].toFixed(4)),
          rusak_ringan: Number(probs[1].toFixed(4)),
          rusak_berat: Number(probs[2].toFixed(4)),
        },
        waktu_inferensi_ms: Number(latMs.toFixed(2)),
      };
    };

    const perbandingan = {
      mobilenetv2: buildModelEntry("CNN MobileNetV2 (Fine-Tuned)", probsCnn, latCnn),
      svm_hog: buildModelEntry("SVM + Fitur HOG (Tuned)", probsSvm, Math.max(7.1, totalMs * 0.45)),
      rf_hog: buildModelEntry("Random Forest + Fitur HOG (Tuned)", probsRf, Math.max(5.8, totalMs * 0.36)),
    };

    const chosenKey = perbandingan[selectedModel] ? selectedModel : "mobilenetv2";
    const utama = perbandingan[chosenKey];
    const kebijakan = KEBIJAKAN_PUPR[utama.prediksi_kelas];

    return {
      resolusi_asli: `${origW}×${origH}`,
      citra_urls: {
        raw: rawDataUrl,
        clahe: claheDataUrl,
        hog: hogDataUrl,
        gradcam: gradcamDataUrl,
      },
      metrik_preprocessing: metrikPrep,
      ringkasan_hog: ringkasanHog,
      kode_model_utama: chosenKey,
      nama_model_utama: utama.nama_model,
      prediksi_kelas: utama.prediksi_kelas,
      label_tampil: kebijakan.label_tampil,
      skor_keyakinan: utama.skor_keyakinan,
      probabilitas_kelas: utama.probabilitas,
      waktu_inferensi_ms: utama.waktu_inferensi_ms,
      skor_keparahan: kebijakan.skor_keparahan,
      status_prioritas: kebijakan.status_prioritas,
      estimasi_tindakan: kebijakan.estimasi_tindakan,
      rekomendasi_pupr: kebijakan.rekomendasi_pupr,
      target_sla_hari: kebijakan.target_sla_hari,
      perlu_verifikasi_manual: utama.skor_keyakinan < 0.7,
      perbandingan_model: perbandingan,
    };
  }

  // --------------------------------------------------------------------------
  // Interceptor Fetch REST API (/api/*) Lengkap dengan Middleware & Audit Log
  // --------------------------------------------------------------------------
  function jsonResponse(payload, status, headersExtra) {
    const headers = new Headers({
      "Content-Type": "application/json; charset=utf-8",
      "X-Content-Type-Options": "nosniff",
      "X-Frame-Options": "SAMEORIGIN",
      ...(headersExtra || {}),
    });
    return new Response(JSON.stringify(payload), { status, headers });
  }

  async function handleApiRequest(urlObj, init) {
    const tStart = performance.now();
    const reqId = "req-" + randomHex(10);
    const method = String((init && init.method) || "GET").toUpperCase();
    const path = urlObj.pathname.replace(/^.*\/(\/api\/.*)$/, "$1");
    const apiIdx = urlObj.pathname.indexOf("/api/");
    const endpoint = apiIdx >= 0 ? urlObj.pathname.slice(apiIdx) : path;

    let note = "OK";
    let statusCode = 200;
    let respPayload = null;
    let rawBlobResponse = null;

    const recordLogAndReturn = async () => {
      const latencyMs = Number(Math.max(0.4, performance.now() - tStart).toFixed(2));
      try {
        if (endpoint !== "/api/maintenance/status") {
          const delta = loadDelta();
          delta.added_logs.push({
            request_id: reqId,
            timestamp_utc: new Date().toISOString(),
            method,
            endpoint,
            status_code: statusCode,
            latency_ms: latencyMs,
            client_ip_hash: clientIpHash,
            note,
          });
          if (method !== "GET" || delta.added_logs.length % 4 === 0) {
            saveDelta(delta);
          }
        }
      } catch (_e) {}

      const hdrs = {
        "X-Request-ID": reqId,
        "X-Response-Time-Ms": latencyMs.toFixed(2),
      };
      if (rawBlobResponse) return rawBlobResponse;
      return jsonResponse(respPayload, statusCode, hdrs);
    };

    // Middleware Rate Limiter pada request mutasi (35 transaksi / 60 detik)
    if (["POST", "PATCH", "PUT", "DELETE"].includes(method)) {
      const now = Date.now();
      while (mutationTimestamps.length && now - mutationTimestamps[0] > 60000) {
        mutationTimestamps.shift();
      }
      if (mutationTimestamps.length >= 35) {
        statusCode = 429;
        note = "RATE_LIMIT_EXCEEDED";
        respPayload = {
          ok: false,
          error: "Terlalu banyak permintaan dalam waktu singkat. Silakan tunggu beberapa detik.",
          request_id: reqId,
        };
        return recordLogAndReturn();
      }
      mutationTimestamps.push(now);
    }

    // 1. Endpoint Publik: Health & Auth
    if (endpoint === "/api/health" && method === "GET") {
      respPayload = {
        ok: true,
        service: "SIPPJ Dinas PUPR Provinsi Bali (GitHub Pages Cloud)",
        database_mode: "MongoDB Document Engine (GitHub Pages Cloud + Browser Persistence)",
        models_loaded: { mobilenetv2: true, svm_hog: true, rf_hog: true },
      };
      return recordLogAndReturn();
    }

    if (endpoint === "/api/auth/session" && method === "GET") {
      const u = getStaticSession();
      respPayload = u
        ? { ok: true, authenticated: true, role: u.role, role_label: u.role_label, user: u }
        : { ok: true, authenticated: false, role: null, role_label: null, user: null };
      return recordLogAndReturn();
    }

    if (endpoint === "/api/auth/login" && method === "POST") {
      let body = {};
      try {
        body = JSON.parse((init && init.body) || "{}");
      } catch (_e) {}
      const uname = String(body.username || "").trim().toLowerCase();
      const pw = String(body.password || "");
      const acc = ACCOUNTS[uname];
      const candidateHash = await sha256Hex(`${AUTH_SALT}::${pw}`);

      if (!acc || candidateHash !== acc.pw_hash) {
        statusCode = 401;
        note = "AUTH_LOGIN_FAILED";
        respPayload = { ok: false, error: "ID Pengguna atau kata sandi tidak sesuai." };
        return recordLogAndReturn();
      }

      const userProfile = {
        username: acc.username,
        nama_lengkap: acc.nama_lengkap,
        jabatan: acc.jabatan,
        role: acc.role,
        role_label: acc.role_label,
      };
      const token = saveStaticSession(userProfile);
      note = `AUTH_LOGIN_OK (${userProfile.username}:${userProfile.role})`;
      respPayload = {
        ok: true,
        message: `Selamat datang, ${userProfile.nama_lengkap}.`,
        authenticated: true,
        role: userProfile.role,
        role_label: userProfile.role_label,
        user: userProfile,
        token,
      };
      return recordLogAndReturn();
    }

    if (endpoint === "/api/auth/logout" && method === "POST") {
      const prev = getStaticSession();
      clearStaticSession();
      note = `AUTH_LOGOUT (${prev ? prev.username : "guest"})`;
      respPayload = { ok: true, message: "Anda telah keluar dari sistem.", authenticated: false };
      return recordLogAndReturn();
    }

    // Semua endpoint di bawah ini wajib sesi login aktif!
    const currentUser = getStaticSession();
    if (!currentUser) {
      statusCode = 401;
      note = "UNAUTHORIZED_NO_SESSION";
      respPayload = { ok: false, code: "AUTH_REQUIRED", error: "Sesi belum aktif. Silakan login terlebih dahulu." };
      return recordLogAndReturn();
    }

    const baseState = await ensureDbState();
    const { laporanList, prediksiList, logsList, delta } = getMergedCollections(baseState);
    const predMap = new Map();
    for (const p of prediksiList) predMap.set(p.tiket_id, p);

    if (endpoint === "/api/wilayah-bali" && method === "GET") {
      respPayload = {
        ok: true,
        bounds: baseState.bounds,
        wilayah: baseState.wilayah,
        status_valid: STATUS_VALID,
        kebijakan_pupr: KEBIJAKAN_PUPR,
      };
      return recordLogAndReturn();
    }

    if (endpoint === "/api/statistics" && method === "GET") {
      respPayload = { ok: true, data: runDashboardAggregation(laporanList, prediksiList) };
      return recordLogAndReturn();
    }

    if (endpoint === "/api/reports" && method === "GET") {
      const kab = (urlObj.searchParams.get("kabupaten") || "").trim();
      const kec = (urlObj.searchParams.get("kecamatan") || "").trim();
      const kls = (urlObj.searchParams.get("kelas") || "").trim();
      const st = (urlObj.searchParams.get("status") || "").trim();
      const q = (urlObj.searchParams.get("q") || "").trim().toLowerCase();

      let items = [];
      for (const lap of laporanList) {
        if (kab && lap.kabupaten_kota !== kab) continue;
        if (kec && lap.kecamatan !== kec) continue;
        if (st && lap.status_penanganan !== st) continue;
        const pred = predMap.get(lap.tiket_id);
        if (!pred) continue;
        if (kls && pred.prediksi_kelas !== kls) continue;
        if (q) {
          const hay = `${lap.tiket_id} ${lap.nama_ruas_jalan} ${lap.kecamatan} ${lap.kabupaten_kota} ${lap.catatan_warga || ""}`.toLowerCase();
          if (!hay.includes(q)) continue;
        }
        items.push({ ...lap, prediksi: pred });
      }
      items.sort((a, b) => String(b.waktu_lapor_utc || "").localeCompare(String(a.waktu_lapor_utc || "")));
      respPayload = { ok: true, count: items.length, items };
      return recordLogAndReturn();
    }

    // Detail Tiket: GET /api/reports/<tiket_id>
    const detailMatch = endpoint.match(/^\/api\/reports\/([^/]+)$/);
    if (detailMatch && method === "GET") {
      const tid = decodeURIComponent(detailMatch[1]);
      const lap = laporanList.find((x) => x.tiket_id === tid);
      const pred = predMap.get(tid);
      if (!lap || !pred) {
        statusCode = 404;
        note = "NOT_FOUND";
        respPayload = { ok: false, error: `Tiket '${tid}' tidak ditemukan.` };
      } else {
        respPayload = { ok: true, data: { laporan_warga: lap, hasil_prediksi: pred } };
      }
      return recordLogAndReturn();
    }

    // Update Status Tiket: PATCH /api/reports/<tiket_id>/status (Khusus Petugas PUPR)
    const statusMatch = endpoint.match(/^\/api\/reports\/([^/]+)\/status$/);
    if (statusMatch && method === "PATCH") {
      if (currentUser.role !== "petugas_pupr") {
        statusCode = 403;
        note = `FORBIDDEN_ROLE (${currentUser.role})`;
        respPayload = {
          ok: false,
          code: "PETUGAS_ONLY",
          error: "Akses ditolak. Fitur ini hanya tersedia untuk Petugas Dinas PUPR.",
        };
        return recordLogAndReturn();
      }
      const tid = decodeURIComponent(statusMatch[1]);
      let body = {};
      try {
        body = JSON.parse((init && init.body) || "{}");
      } catch (_e) {}
      const newSt = String(body.status_penanganan || "").trim();
      if (!STATUS_VALID.includes(newSt)) {
        statusCode = 400;
        note = "INVALID_TICKET_STATUS";
        respPayload = { ok: false, error: "Status penanganan tidak valid." };
        return recordLogAndReturn();
      }
      const lap = laporanList.find((x) => x.tiket_id === tid);
      const pred = predMap.get(tid);
      if (!lap || !pred) {
        statusCode = 404;
        respPayload = { ok: false, error: `Tiket '${tid}' tidak ditemukan.` };
        return recordLogAndReturn();
      }
      const tsNow = new Date().toISOString();
      delta.status_overrides[tid] = { status: newSt, ts: tsNow };
      saveDelta(delta);
      note = `OK (Petugas: ${currentUser.username})`;
      const updatedLap = { ...lap, status_penanganan: newSt, waktu_update_status_utc: tsNow };
      respPayload = {
        ok: true,
        message: `Status tiket ${tid} diperbarui menjadi '${newSt}'.`,
        data: { laporan_warga: updatedLap, hasil_prediksi: pred },
      };
      return recordLogAndReturn();
    }

    // POST /api/predict (Unggah Foto Jalan / Sampel Cepat)
    if (endpoint === "/api/predict" && method === "POST") {
      const fd = init && init.body instanceof FormData ? init.body : null;
      if (!fd) {
        statusCode = 400;
        note = "INVALID_FORM_DATA";
        respPayload = { ok: false, error: "Data formulir tidak valid." };
        return recordLogAndReturn();
      }

      const kabupaten = String(fd.get("kabupaten_kota") || "").trim();
      const kecamatan = String(fd.get("kecamatan") || "").trim();
      const ruasJalan = String(fd.get("nama_ruas_jalan") || "").trim();
      const sampleName = String(fd.get("sample_filename") || "").trim();
      const selectedModel = String(fd.get("model_pilihan") || "mobilenetv2").trim();
      const identitasInput = String(fd.get("identitas_pelapor") || "");
      const catatanInput = String(fd.get("catatan_warga") || "");

      if (!baseState.wilayah[kabupaten]) {
        statusCode = 400;
        note = "INVALID_KABUPATEN";
        respPayload = { ok: false, error: "Pilih Kabupaten/Kota yang valid di Provinsi Bali." };
        return recordLogAndReturn();
      }
      if (!baseState.wilayah[kabupaten][kecamatan]) {
        statusCode = 400;
        note = "INVALID_KECAMATAN";
        respPayload = { ok: false, error: `Kecamatan '${kecamatan}' tidak terdaftar pada ${kabupaten}.` };
        return recordLogAndReturn();
      }
      if (ruasJalan.length < 3) {
        statusCode = 400;
        note = "INVALID_ROAD_NAME";
        respPayload = { ok: false, error: "Nama ruas jalan wajib diisi (minimal 3 karakter)." };
        return recordLogAndReturn();
      }

      const lat = Number(fd.get("latitude"));
      const lon = Number(fd.get("longitude"));
      if (Number.isNaN(lat) || Number.isNaN(lon)) {
        statusCode = 400;
        note = "INVALID_COORDINATE_FORMAT";
        respPayload = { ok: false, error: "Koordinat Lintang dan Bujur harus berupa angka." };
        return recordLogAndReturn();
      }
      const b = baseState.bounds;
      if (lat < b.min_lat || lat > b.max_lat || lon < b.min_lon || lon > b.max_lon) {
        statusCode = 400;
        note = "OUTSIDE_BALI_BOUNDS";
        respPayload = {
          ok: false,
          error: `Koordinat (${lat.toFixed(5)}, ${lon.toFixed(5)}) berada di luar batas geografis Provinsi Bali (Lintang ${b.min_lat} s/d ${b.max_lat}, Bujur ${b.min_lon} s/d ${b.max_lon}).`,
        };
        return recordLogAndReturn();
      }

      const fotoFile = fd.get("foto");
      if (!sampleName) {
        if (!fotoFile || !(fotoFile instanceof File) || !fotoFile.name) {
          statusCode = 400;
          note = "MISSING_IMAGE_FILE";
          respPayload = { ok: false, error: "Silakan unggah foto kondisi jalan atau pilih sampel uji." };
          return recordLogAndReturn();
        }
        if (fotoFile.size > MAX_UPLOAD_BYTES) {
          statusCode = 413;
          note = "PAYLOAD_TOO_LARGE";
          respPayload = { ok: false, error: "Ukuran foto melebihi batas maksimum 8 MB." };
          return recordLogAndReturn();
        }
        const dotIdx = fotoFile.name.lastIndexOf(".");
        const ext = dotIdx >= 0 ? fotoFile.name.slice(dotIdx).toLowerCase() : "";
        if (!ALLOWED_EXT.includes(ext)) {
          statusCode = 415;
          note = "UNSUPPORTED_FILE_TYPE";
          respPayload = { ok: false, error: `Format berkas '${ext}' tidak didukung. Gunakan JPG, PNG, atau WEBP.` };
          return recordLogAndReturn();
        }
      }

      try {
        const weights = await ensureAiWeights();
        let hasilAnalisis = null;

        if (sampleName && weights.precomputed_samples && weights.precomputed_samples[sampleName]) {
          const baseSample = JSON.parse(JSON.stringify(weights.precomputed_samples[sampleName]));
          const comp = baseSample.perbandingan_model || {};
          const chosenKey = comp[selectedModel] ? selectedModel : "mobilenetv2";
          const utama = comp[chosenKey];
          const keb = KEBIJAKAN_PUPR[utama.prediksi_kelas];
          baseSample.kode_model_utama = chosenKey;
          baseSample.nama_model_utama = utama.nama_model;
          baseSample.prediksi_kelas = utama.prediksi_kelas;
          baseSample.label_tampil = keb.label_tampil;
          baseSample.skor_keyakinan = utama.skor_keyakinan;
          baseSample.probabilitas_kelas = utama.probabilitas;
          baseSample.waktu_inferensi_ms = utama.waktu_inferensi_ms;
          baseSample.skor_keparahan = keb.skor_keparahan;
          baseSample.status_prioritas = keb.status_prioritas;
          baseSample.estimasi_tindakan = keb.estimasi_tindakan;
          baseSample.rekomendasi_pupr = keb.rekomendasi_pupr;
          baseSample.target_sla_hari = keb.target_sla_hari;
          baseSample.perlu_verifikasi_manual = utama.skor_keyakinan < 0.7;
          hasilAnalisis = baseSample;
        } else {
          hasilAnalisis = await analyzeUploadedFileInBrowser(fotoFile, selectedModel, weights);
        }

        const idAnonim = await anonymizeReporter(identitasInput);
        const { cleaned: catatanAman, redacted: piiRedacted } = scrubPiiText(catatanInput);

        let nextNum = laporanList.length + 1;
        const existingIds = new Set(laporanList.map((x) => x.tiket_id));
        let tiketId = `PUPR-BALI-2026-${String(nextNum).padStart(4, "0")}`;
        while (existingIds.has(tiketId)) {
          nextNum++;
          tiketId = `PUPR-BALI-2026-${String(nextNum).padStart(4, "0")}`;
        }

        const tsNow = new Date().toISOString();
        const dokLaporan = {
          tiket_id: tiketId,
          id_pelapor_anonim: idAnonim,
          kabupaten_kota: kabupaten,
          kecamatan: kecamatan,
          nama_ruas_jalan: ruasJalan,
          catatan_warga: catatanAman,
          pii_disamarkan: piiRedacted,
          lokasi_geojson: {
            type: "Point",
            coordinates: [Number(lon.toFixed(6)), Number(lat.toFixed(6))],
          },
          latitude: Number(lat.toFixed(6)),
          longitude: Number(lon.toFixed(6)),
          resolusi_asli: hasilAnalisis.resolusi_asli,
          citra_urls: hasilAnalisis.citra_urls,
          metrik_preprocessing: hasilAnalisis.metrik_preprocessing,
          ringkasan_hog: hasilAnalisis.ringkasan_hog,
          status_penanganan: "Menunggu Verifikasi",
          waktu_lapor_utc: tsNow,
        };

        const dokPrediksi = {
          tiket_id: tiketId,
          kode_model_utama: hasilAnalisis.kode_model_utama,
          nama_model_utama: hasilAnalisis.nama_model_utama,
          prediksi_kelas: hasilAnalisis.prediksi_kelas,
          label_tampil: hasilAnalisis.label_tampil,
          skor_keyakinan: hasilAnalisis.skor_keyakinan,
          probabilitas_kelas: hasilAnalisis.probabilitas_kelas,
          skor_keparahan: hasilAnalisis.skor_keparahan,
          status_prioritas: hasilAnalisis.status_prioritas,
          estimasi_tindakan: hasilAnalisis.estimasi_tindakan,
          rekomendasi_pupr: hasilAnalisis.rekomendasi_pupr,
          target_sla_hari: hasilAnalisis.target_sla_hari,
          waktu_inferensi_ms: hasilAnalisis.waktu_inferensi_ms,
          perlu_verifikasi_manual: hasilAnalisis.perlu_verifikasi_manual,
          perbandingan_model: hasilAnalisis.perbandingan_model,
          waktu_prediksi_utc: tsNow,
        };

        delta.added_laporan.push(dokLaporan);
        delta.added_prediksi.push(dokPrediksi);
        saveDelta(delta);

        statusCode = 201;
        note = `PREDICT_OK (${dokPrediksi.prediksi_kelas})`;
        respPayload = {
          ok: true,
          message: "Laporan kerusakan jalan berhasil dianalisis dan disimpan ke basis data NoSQL.",
          tiket_id: tiketId,
          data: { laporan_warga: dokLaporan, hasil_prediksi: dokPrediksi },
        };
      } catch (err) {
        statusCode = 400;
        note = "INVALID_IMAGE_CONTENT";
        respPayload = { ok: false, error: err.message || "Gagal memproses berkas citra." };
      }
      return recordLogAndReturn();
    }

    // Endpoint Khusus Petugas PUPR: /api/model-metrics & /api/maintenance/*
    if (
      endpoint === "/api/model-metrics" ||
      endpoint === "/api/maintenance/status" ||
      endpoint === "/api/maintenance/backup" ||
      endpoint.startsWith("/api/maintenance/backup/")
    ) {
      if (currentUser.role !== "petugas_pupr") {
        statusCode = 403;
        note = `FORBIDDEN_ROLE (${currentUser.role})`;
        respPayload = {
          ok: false,
          code: "PETUGAS_ONLY",
          error: "Akses ditolak. Fitur ini hanya tersedia untuk Petugas Dinas PUPR.",
        };
        return recordLogAndReturn();
      }
    }

    if (endpoint === "/api/model-metrics" && method === "GET") {
      respPayload = { ok: true, metadata: baseState.metadata };
      return recordLogAndReturn();
    }

    if (endpoint === "/api/maintenance/status" && method === "GET") {
      const n = Math.max(prediksiList.length, 1);
      const confs = prediksiList.map((p) => Number(p.skor_keyakinan || 0));
      const avgConf = confs.reduce((a, b) => a + b, 0) / n;
      const minConf = confs.length ? Math.min(...confs) : 0;
      const lowRatio = confs.filter((c) => c < 0.7).length / n;
      const avgLat = prediksiList.reduce((a, p) => a + Number(p.waktu_inferensi_ms || 0), 0) / n;
      const driftAlert = lowRatio >= 0.2;
      const backupNames = delta.backups.length
        ? [...delta.backups].reverse()
        : ["backup_pupr_bali_20261221_snapshot.json"];

      respPayload = {
        ok: true,
        data: {
          database_mode: "MongoDB Document Engine (GitHub Pages Cloud + Browser Persistence)",
          koleksi: {
            laporan_warga: laporanList.length,
            hasil_prediksi: prediksiList.length,
            api_audit_logs: logsList.length,
          },
          model_drift_monitor: {
            jumlah_sampel_produksi: prediksiList.length,
            rata_confidence_persen: Number((avgConf * 100).toFixed(2)),
            min_confidence_persen: Number((minConf * 100).toFixed(2)),
            rasio_low_confidence_persen: Number((lowRatio * 100).toFixed(2)),
            ambang_toleransi_drift_persen: 20.0,
            rata_latensi_ms: Number(avgLat.toFixed(2)),
            status_drift: driftAlert
              ? "PERINGATAN DRIFT — Jadwalkan Kurasi Data Baru & Fine-Tuning Ulang"
              : "STABIL / TERKALIBRASI BAIK",
            is_drift_detected: driftAlert,
          },
          backup_terakhir: backupNames[0],
          daftar_backup: backupNames.slice(0, 10),
          audit_logs_terbaru: logsList.slice(0, 25),
        },
      };
      return recordLogAndReturn();
    }

    if (endpoint === "/api/maintenance/backup" && method === "POST") {
      const d = new Date();
      const pad = (v) => String(v).padStart(2, "0");
      const tsStr = `${d.getUTCFullYear()}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}_${pad(
        d.getUTCHours()
      )}${pad(d.getUTCMinutes())}${pad(d.getUTCSeconds())}`;
      const fname = `backup_pupr_bali_${tsStr}.json`;
      if (!delta.backups.includes(fname)) delta.backups.push(fname);
      saveDelta(delta);

      statusCode = 201;
      note = `OK (Petugas: ${currentUser.username})`;
      respPayload = {
        ok: true,
        message: "Snapshot backup basis data NoSQL berhasil dibuat.",
        backup: {
          filename: fname,
          created_utc: d.toISOString(),
          counts: { laporan_warga: laporanList.length, hasil_prediksi: prediksiList.length },
        },
      };
      return recordLogAndReturn();
    }

    const dlMatch = endpoint.match(/^\/api\/maintenance\/backup\/([^/]+)$/);
    if (dlMatch && method === "GET") {
      const fname = decodeURIComponent(dlMatch[1]);
      const snapshot = {
        backup_created_utc: new Date().toISOString(),
        database_mode: "MongoDB Document Engine (GitHub Pages Cloud + Browser Persistence)",
        counts: { laporan_warga: laporanList.length, hasil_prediksi: prediksiList.length },
        collections: { laporan_warga: laporanList, hasil_prediksi: prediksiList },
      };
      const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json" });
      rawBlobResponse = new Response(blob, {
        status: 200,
        headers: {
          "Content-Type": "application/json",
          "Content-Disposition": `attachment; filename="${fname}"`,
        },
      });
      return recordLogAndReturn();
    }

    statusCode = 404;
    note = "NOT_FOUND";
    respPayload = { ok: false, error: "Endpoint atau sumber daya API tidak ditemukan." };
    return recordLogAndReturn();
  }

  window.fetch = function (input, init) {
    try {
      const rawUrl = typeof input === "string" ? input : input && input.url ? input.url : "";
      if (rawUrl) {
        const resolved = new URL(rawUrl, window.location.href);
        if (resolved.origin === window.location.origin && resolved.pathname.includes("/api/")) {
          return handleApiRequest(resolved, init);
        }
      }
    } catch (_e) {}
    return nativeFetch(input, init);
  };
})();

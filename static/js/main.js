/* ==========================================================================
   SIPPJ Bali — Skrip Antarmuka Pengguna & Peta Geospasial
   ========================================================================== */

(function () {
  "use strict";

  const configEl = document.getElementById("baliConfigData");
  const BALI_CONFIG = configEl ? JSON.parse(configEl.textContent) : { wilayah: {}, bounds: {}, status_list: {}, user: null };
  const WILAYAH_BALI = BALI_CONFIG.wilayah || {};
  const STATUS_LIST = BALI_CONFIG.status_list || [];
  const CURRENT_USER = BALI_CONFIG.user || { role: "warga", role_label: "Warga" };
  const IS_PETUGAS = CURRENT_USER.role === "petugas_pupr";
  const ASSET_PREFIX = window.__SIPPJ_ASSET_PREFIX__ || "";
  const LOGIN_URL = window.__SIPPJ_LOGIN_URL__ || "/login";

  function resolveAssetUrl(u) {
    const s = String(u || "");
    if (!s || s.startsWith("data:") || s.startsWith("blob:") || s.startsWith("http://") || s.startsWith("https://") || s.startsWith("./")) {
      return s;
    }
    if (ASSET_PREFIX && s.startsWith("/")) {
      return ASSET_PREFIX + s;
    }
    return s;
  }

  const PAGE_TITLES = {
    "tab-dashboard": "Dashboard · SIPPJ Bali",
    "tab-lapor": "Lapor Jalan · SIPPJ Bali",
    "tab-daftar": "Data Laporan · SIPPJ Bali",
    "tab-evaluasi": "Evaluasi Model · SIPPJ Bali",
    "tab-pemeliharaan": "Pemeliharaan & Log · SIPPJ Bali",
  };

  const KELAS_COLOR = {
    baik: "#16a34a",
    rusak_ringan: "#eab308",
    rusak_berat: "#dc2626",
  };

  let baliMap = null;
  let baliMarkersLayer = null;
  let pickerMap = null;
  let pickerMarker = null;
  let chartKecamatan = null;
  let chartKabupaten = null;

  function isOfficerLoggedIn() {
    return IS_PETUGAS;
  }

  function statusReadonlyHtml(st) {
    const val = st || "Menunggu Verifikasi";
    const cls =
      val === "Selesai Diperbaiki"
        ? "st-done"
        : val === "Dalam Pengerjaan"
          ? "st-work"
          : val === "Terjadwal Perbaikan"
            ? "st-sched"
            : "st-wait";
    return `<span class="status-readonly-pill ${cls}">${escHtml(val)}</span>`;
  }

  function escHtml(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatWaktuLokal(isoStr) {
    if (!isoStr) return "–";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return isoStr;
    return d.toLocaleString("id-ID", {
      timeZone: "Asia/Makassar",
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function badgeKelasHtml(kelas, labelTampil) {
    const lbl =
      labelTampil ||
      (kelas === "rusak_berat" ? "Rusak Berat" : kelas === "rusak_ringan" ? "Rusak Ringan" : "Baik");
    const kind = kelas === "rusak_berat" ? "bad" : kelas === "rusak_ringan" ? "warn" : "good";
    return `<span class="badge ${kind}">${escHtml(lbl)}</span>`;
  }

  function updateWitaClock() {
    const el = document.getElementById("witaDateLabel");
    if (!el) return;
    const formatted = new Intl.DateTimeFormat("id-ID", {
      weekday: "long",
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "Asia/Makassar",
    }).format(new Date());
    el.textContent = `${formatted} · WITA`;
  }

  // ------------------------------------------------------------------------
  // Paginasi Tabel
  // ------------------------------------------------------------------------
  function applyPagination(tbodyId, controlsId, size = 8) {
    const tbody = document.getElementById(tbodyId);
    const controls = document.getElementById(controlsId);
    if (!tbody || !controls) return;

    const rows = [...tbody.querySelectorAll("tr")].filter((tr) => !tr.querySelector(".empty-cell"));
    if (rows.length <= size) {
      rows.forEach((r) => (r.hidden = false));
      controls.innerHTML = rows.length
        ? `<span class="pagination-summary">Menampilkan 1–${rows.length} dari ${rows.length} data</span>`
        : "";
      return;
    }

    const total = Math.ceil(rows.length / size);
    let page = 1;

    const prevSvg = `<svg class="icon" style="width:15px;height:15px;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="m15 6-6 6 6 6"/></svg>`;
    const nextSvg = `<svg class="icon" style="width:15px;height:15px;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="m9 6 6 6-6 6"/></svg>`;

    function renderPager() {
      rows.forEach((row, idx) => {
        row.hidden = idx < (page - 1) * size || idx >= page * size;
      });
      const pages = Array.from(new Set([1, Math.max(1, page - 1), page, Math.min(total, page + 1), total])).sort(
        (a, b) => a - b
      );
      const btnHtml = (target, label, content, disabled = false) =>
        `<button type="button" class="page-button${target === page && /^\d+$/.test(label) ? " active" : ""}" data-page="${target}" aria-label="${label}"${
          disabled ? " disabled" : ""
        }>${content}</button>`;

      const startNum = (page - 1) * size + 1;
      const endNum = Math.min(page * size, rows.length);

      controls.innerHTML = `
        <span class="pagination-summary">${startNum}–${endNum} dari ${rows.length} data</span>
        <div class="page-numbers">
          ${btnHtml(page - 1, "Sebelumnya", prevSvg, page === 1)}
          ${pages
            .map(
              (v, i) =>
                `${i && v - pages[i - 1] > 1 ? '<span aria-hidden="true">…</span>' : ""}${btnHtml(
                  v,
                  String(v),
                  String(v)
                )}`
            )
            .join("")}
          ${btnHtml(page + 1, "Berikutnya", nextSvg, page === total)}
        </div>
      `;
    }

    controls.onclick = (ev) => {
      const btn = ev.target.closest("[data-page]");
      if (!btn || btn.disabled) return;
      page = Math.min(total, Math.max(1, Number(btn.dataset.page)));
      renderPager();
    };

    renderPager();
  }

  // ------------------------------------------------------------------------
  // Navigasi Sidebar & Collapse Drawer
  // ------------------------------------------------------------------------
  function switchTab(tabId) {
    document.querySelectorAll(".nav-link").forEach((btn) => {
      const active = btn.dataset.tab === tabId;
      btn.classList.toggle("active", active);
      if (active) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
    });

    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === tabId);
    });

    document.title = PAGE_TITLES[tabId] || "SIPPJ Bali";
    document.body.classList.remove("menu-open");

    if (tabId === "tab-dashboard" && baliMap) {
      setTimeout(() => baliMap.invalidateSize(), 90);
    }
    if (tabId === "tab-lapor" && pickerMap) {
      setTimeout(() => pickerMap.invalidateSize(), 90);
    }
    if (tabId === "tab-pemeliharaan" && isOfficerLoggedIn()) {
      loadMaintenanceStatus();
    }
  }

  function setupSidebarToggle() {
    const layout = document.getElementById("appLayout");
    const btnToggle = document.getElementById("btnMenuToggle");
    const btnClose = document.getElementById("btnCloseSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");

    btnToggle.addEventListener("click", () => {
      if (window.matchMedia("(max-width: 840px)").matches) {
        document.body.classList.toggle("menu-open");
      } else {
        layout.classList.toggle("sidebar-collapsed");
        setTimeout(() => {
          if (baliMap) baliMap.invalidateSize();
          if (pickerMap) pickerMap.invalidateSize();
        }, 210);
      }
    });

    btnClose.addEventListener("click", () => document.body.classList.remove("menu-open"));
    backdrop.addEventListener("click", () => document.body.classList.remove("menu-open"));
  }

  // ------------------------------------------------------------------------
  // Peta GIS Provinsi Bali
  // ------------------------------------------------------------------------
  function initMaps() {
    const baliBounds = L.latLngBounds([-9.02, 114.32], [-7.95, 115.82]);

    baliMap = L.map("baliMap", {
      center: [-8.48, 115.18],
      zoom: 10,
      maxBounds: baliBounds,
      maxBoundsViscosity: 0.7,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: "&copy; OpenStreetMap",
    }).addTo(baliMap);

    baliMarkersLayer = L.layerGroup().addTo(baliMap);

    pickerMap = L.map("pickerMap", {
      center: [-8.6478, 115.1385],
      zoom: 12,
      maxBounds: baliBounds,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: "&copy; OpenStreetMap",
    }).addTo(pickerMap);

    pickerMarker = L.marker([-8.6478, 115.1385], { draggable: true }).addTo(pickerMap);

    pickerMap.on("click", (ev) => setPickerCoords(ev.latlng.lat, ev.latlng.lng, false));
    pickerMarker.on("dragend", () => {
      const pos = pickerMarker.getLatLng();
      setPickerCoords(pos.lat, pos.lng, false);
    });
  }

  function setPickerCoords(lat, lon, panMap = true) {
    const latFixed = Number(lat).toFixed(6);
    const lonFixed = Number(lon).toFixed(6);
    document.getElementById("inputLatitude").value = latFixed;
    document.getElementById("inputLongitude").value = lonFixed;
    if (pickerMarker) pickerMarker.setLatLng([Number(latFixed), Number(lonFixed)]);
    if (panMap && pickerMap) pickerMap.setView([Number(latFixed), Number(lonFixed)], 13);
  }

  // ------------------------------------------------------------------------
  // Halaman 1: Dashboard & Peta Prioritas
  // ------------------------------------------------------------------------
  async function loadDashboardAndMap() {
    try {
      const kabFilter = document.getElementById("mapFilterKabupaten").value;
      const klsFilter = document.getElementById("mapFilterKelas").value;

      const [statsResp, reportsResp] = await Promise.all([
        fetch("/api/statistics"),
        fetch(`/api/reports?kabupaten=${encodeURIComponent(kabFilter)}&kelas=${encodeURIComponent(klsFilter)}`),
      ]);

      const statsJson = await statsResp.json();
      const reportsJson = await reportsResp.json();

      if (statsJson.ok) renderDashboardStats(statsJson.data);
      if (reportsJson.ok) renderMapMarkers(reportsJson.items);
    } catch (err) {
      console.error("Gagal memuat dashboard:", err);
    }
  }

  function renderDashboardStats(data) {
    const r = data.ringkasan_utama;
    document.getElementById("kpiTotalLaporan").textContent = r.total_laporan;
    document.getElementById("kpiLaporanAktif").textContent = r.laporan_aktif_belum_selesai;
    document.getElementById("kpiRusakBerat").textContent = r.rusak_berat;
    document.getElementById("kpiAvgConfidence").textContent = `${r.rata_keyakinan_persen}%`;
    document.getElementById("kpiAvgLatency").textContent = r.rata_waktu_inferensi_ms;
    document.getElementById("kpiTopKecamatan").textContent = r.kecamatan_prioritas_utama;
    document.getElementById("kpiTopIppk").textContent = r.ippk_tertinggi;

    // Sinkronkan juga angka pill filter pada halaman Data Laporan
    document.getElementById("pillCountAll").textContent = r.total_laporan;
    document.getElementById("pillCountBerat").textContent = r.rusak_berat;
    document.getElementById("pillCountRingan").textContent = r.rusak_ringan;
    document.getElementById("pillCountBaik").textContent = r.baik;

    const tbody = document.getElementById("tbodyPrioritasKecamatan");
    const listKec = data.peringkat_prioritas_kecamatan || [];

    if (!listKec.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">Belum ada data laporan jalan.</td></tr>`;
    } else {
      tbody.innerHTML = listKec
        .map((item) => {
          const isDarurat = item.kategori_prioritas.includes("Prioritas I ");
          const isMenengah = item.kategori_prioritas.includes("Prioritas II");
          const prioKind = isDarurat ? "bad" : isMenengah ? "warn" : "good";
          const prioLabel = isDarurat ? "Prioritas I · Darurat" : isMenengah ? "Prioritas II · Menengah" : "Prioritas III · Rutin";

          const pills = [];
          if (item.rusak_berat > 0) pills.push(`<span class="badge bad">${item.rusak_berat} Berat</span>`);
          if (item.rusak_ringan > 0) pills.push(`<span class="badge warn">${item.rusak_ringan} Ringan</span>`);
          if (item.baik > 0) pills.push(`<span class="badge good">${item.baik} Baik</span>`);

          return `
            <tr>
              <td class="mono muted">${item.peringkat}</td>
              <td><strong>${escHtml(item.kecamatan)}</strong></td>
              <td>${escHtml(item.kabupaten_kota)}</td>
              <td><div class="cond-pills">${pills.join("") || "–"}</div></td>
              <td class="num mono"><strong>${item.indeks_prioritas_ippk}</strong></td>
              <td><span class="badge ${prioKind}">${prioLabel}</span></td>
              <td>${escHtml(item.rekomendasi_keputusan)}</td>
            </tr>
          `;
        })
        .join("");
    }
    applyPagination("tbodyPrioritasKecamatan", "paginationKecamatan", 8);

    // Grafik 1: Skor Prioritas Kecamatan
    const topKec = listKec.slice(0, 7);
    const ctxKec = document.getElementById("chartPrioritasKecamatan").getContext("2d");
    if (chartKecamatan) chartKecamatan.destroy();
    chartKecamatan = new Chart(ctxKec, {
      type: "bar",
      data: {
        labels: topKec.map((k) => k.kecamatan),
        datasets: [
          {
            label: "Skor Prioritas",
            data: topKec.map((k) => k.indeks_prioritas_ippk),
            backgroundColor: topKec.map((k) =>
              k.indeks_prioritas_ippk >= 6 ? "#dc2626" : k.indeks_prioritas_ippk >= 2 ? "#eab308" : "#16a34a"
            ),
            borderRadius: 5,
            barThickness: 15,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { beginAtZero: true, grid: { color: "#eceef3" }, ticks: { precision: 0, color: "#717987" } },
          y: { grid: { display: false }, ticks: { color: "#0e1014", font: { size: 11.5 } } },
        },
      },
    });

    // Grafik 2: Sebaran Kabupaten/Kota
    const kabList = data.rekap_kabupaten_kota || [];
    const ctxKab = document.getElementById("chartRekapKabupaten").getContext("2d");
    if (chartKabupaten) chartKabupaten.destroy();
    chartKabupaten = new Chart(ctxKab, {
      type: "bar",
      data: {
        labels: kabList.map((k) => k.kabupaten_kota.replace("Kab. ", "").replace("Kota ", "")),
        datasets: [
          { label: "Berat", data: kabList.map((k) => k.rusak_berat), backgroundColor: "#dc2626" },
          { label: "Ringan", data: kabList.map((k) => k.rusak_ringan), backgroundColor: "#eab308" },
          { label: "Baik", data: kabList.map((k) => k.baik), backgroundColor: "#16a34a" },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: "bottom",
            labels: { boxWidth: 9, usePointStyle: true, pointStyle: "circle", font: { size: 11 } },
          },
        },
        scales: {
          x: { stacked: true, grid: { display: false }, ticks: { font: { size: 10.5 }, color: "#4b5260" } },
          y: { stacked: true, beginAtZero: true, grid: { color: "#eceef3" }, ticks: { precision: 0, color: "#717987" } },
        },
      },
    });
  }

  function renderMapMarkers(items) {
    if (!baliMarkersLayer) return;
    baliMarkersLayer.clearLayers();

    items.forEach((it) => {
      const kls = it.prediksi.prediksi_kelas;
      const color = KELAS_COLOR[kls] || "#13161c";
      const marker = L.circleMarker([it.latitude, it.longitude], {
        radius: kls === "rusak_berat" ? 8.5 : 7,
        fillColor: color,
        color: "#ffffff",
        weight: 2,
        opacity: 1,
        fillOpacity: 0.92,
      });

      const confPct = (it.prediksi.skor_keyakinan * 100).toFixed(1);
      const popupHtml = `
        <div class="map-popup-box">
          <img src="${escHtml(it.citra_urls.raw)}" alt="Foto jalan" />
          <div class="map-popup-title">${escHtml(it.nama_ruas_jalan)}</div>
          <div class="map-popup-meta">
            Kec. ${escHtml(it.kecamatan)}, ${escHtml(it.kabupaten_kota)}<br/>
            ${escHtml(it.status_penanganan)}
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            ${badgeKelasHtml(kls, it.prediksi.label_tampil)}
            <span class="mono" style="font-size:11.5px;font-weight:700;">${confPct}%</span>
          </div>
          <button type="button" class="btn secondary sm" style="width:100%;margin-top:8px;"
            onclick="window.openTicketDetail('${escHtml(it.tiket_id)}')">
            Lihat Detail
          </button>
        </div>
      `;
      marker.bindPopup(popupHtml);
      baliMarkersLayer.addLayer(marker);
    });
  }

  // ------------------------------------------------------------------------
  // Halaman 2: Lapor & Deteksi Foto Jalan
  // ------------------------------------------------------------------------
  function populateKecamatanDropdown(kabupaten, preferredKec = "") {
    const selKec = document.getElementById("selectKecamatan");
    const kecMap = WILAYAH_BALI[kabupaten] || {};
    const names = Object.keys(kecMap);

    selKec.innerHTML = names.map((nm) => `<option value="${escHtml(nm)}">${escHtml(nm)}</option>`).join("");
    if (preferredKec && kecMap[preferredKec]) selKec.value = preferredKec;
    onKecamatanChange();
  }

  function onKecamatanChange() {
    const kab = document.getElementById("selectKabupaten").value;
    const kec = document.getElementById("selectKecamatan").value;
    const info = (WILAYAH_BALI[kab] || {})[kec];
    if (!info) return;

    const inputRuas = document.getElementById("inputRuasJalan");
    if (!inputRuas.value.trim() || inputRuas.dataset.autofilled === "1") {
      inputRuas.value = info.contoh_ruas;
      inputRuas.dataset.autofilled = "1";
    }
    setPickerCoords(info.lat, info.lon, true);
  }

  function setupUploadAndForm() {
    const dropzone = document.getElementById("dropzoneFoto");
    const fileInput = document.getElementById("inputFotoJalan");
    const sampleHidden = document.getElementById("inputSampleFilename");
    const placeholder = document.getElementById("uploadPlaceholder");
    const previewWrap = document.getElementById("uploadPreviewWrap");
    const imgPreview = document.getElementById("imgPreviewInput");
    const previewName = document.getElementById("previewFileName");

    function showFilePreview(file) {
      sampleHidden.value = "";
      document.querySelectorAll(".chip-btn[data-sample]").forEach((b) => b.classList.remove("active"));
      const reader = new FileReader();
      reader.onload = (ev) => {
        imgPreview.src = ev.target.result;
        previewName.textContent = `${file.name} (${(file.size / 1024).toFixed(0)} KB)`;
        placeholder.hidden = true;
        previewWrap.hidden = false;
      };
      reader.readAsDataURL(file);
    }

    dropzone.addEventListener("click", (ev) => {
      if (ev.target.closest("#btnClearFoto")) return;
      fileInput.click();
    });

    fileInput.addEventListener("change", () => {
      if (fileInput.files && fileInput.files[0]) showFilePreview(fileInput.files[0]);
    });

    dropzone.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (ev) => {
      ev.preventDefault();
      dropzone.classList.remove("dragover");
      if (ev.dataTransfer.files && ev.dataTransfer.files[0]) {
        fileInput.files = ev.dataTransfer.files;
        showFilePreview(ev.dataTransfer.files[0]);
      }
    });

    document.getElementById("btnClearFoto").addEventListener("click", (ev) => {
      ev.stopPropagation();
      fileInput.value = "";
      sampleHidden.value = "";
      placeholder.hidden = false;
      previewWrap.hidden = true;
      document.querySelectorAll(".chip-btn[data-sample]").forEach((b) => b.classList.remove("active"));
    });

    document.querySelectorAll(".chip-btn[data-sample]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".chip-btn[data-sample]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");

        const sFile = btn.dataset.sample;
        fileInput.value = "";
        sampleHidden.value = sFile;
        imgPreview.src = resolveAssetUrl(`/static/samples/${sFile}`);
        previewName.textContent = sFile;
        placeholder.hidden = true;
        previewWrap.hidden = false;

        const kab = btn.dataset.kab;
        const kec = btn.dataset.kec;
        const ruas = btn.dataset.ruas;
        if (kab && WILAYAH_BALI[kab]) {
          document.getElementById("selectKabupaten").value = kab;
          populateKecamatanDropdown(kab, kec);
          const inputRuas = document.getElementById("inputRuasJalan");
          inputRuas.value = ruas;
          inputRuas.dataset.autofilled = "1";
        }
      });
    });

    document.getElementById("inputRuasJalan").addEventListener("input", (ev) => {
      ev.target.dataset.autofilled = "0";
    });
    document.getElementById("selectKabupaten").addEventListener("change", (ev) => {
      populateKecamatanDropdown(ev.target.value);
    });
    document.getElementById("selectKecamatan").addEventListener("change", onKecamatanChange);

    document.getElementById("btnUseBrowserGps").addEventListener("click", () => {
      if (!navigator.geolocation) {
        alert("Peramban ini tidak mendukung GPS.");
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => setPickerCoords(pos.coords.latitude, pos.coords.longitude, true),
        () => alert("Izin lokasi belum aktif. Silakan klik titik jalan langsung pada peta.")
      );
    });

    document.getElementById("formLaporJalan").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const errBox = document.getElementById("formErrorBox");
      errBox.hidden = true;

      const btnSubmit = document.getElementById("btnSubmitPrediksi");
      const origText = btnSubmit.textContent;
      btnSubmit.disabled = true;
      btnSubmit.textContent = "Memproses citra & model AI...";

      try {
        const formData = new FormData(ev.target);
        const resp = await fetch("/api/predict", { method: "POST", body: formData });
        const resJson = await resp.json();

        if (!resp.ok || !resJson.ok) {
          errBox.textContent = resJson.error || "Gagal memproses laporan.";
          errBox.hidden = false;
          return;
        }

        renderPredictionOutput(resJson.data);
        await Promise.all([loadDashboardAndMap(), loadReportsTable()]);
      } catch (err) {
        errBox.textContent = `Tidak dapat terhubung ke server: ${err.message}`;
        errBox.hidden = false;
      } finally {
        btnSubmit.disabled = false;
        btnSubmit.textContent = origText;
      }
    });
  }

  function renderPredictionOutput(bundle) {
    const lap = bundle.laporan_warga;
    const pred = bundle.hasil_prediksi;

    document.getElementById("prediksiEmptyState").hidden = true;
    document.getElementById("prediksiResultWrap").hidden = false;

    document.getElementById("resTicketId").textContent = lap.tiket_id;
    document.getElementById("resAnonId").textContent = lap.id_pelapor_anonim;

    const kind = pred.prediksi_kelas === "rusak_berat" ? "bad" : pred.prediksi_kelas === "rusak_ringan" ? "warn" : "good";
    document.getElementById("resKelasBadge").outerHTML = `<span id="resKelasBadge" class="badge ${kind}">${escHtml(
      pred.label_tampil
    )}</span>`;

    document.getElementById("resConfidence").textContent = `${(pred.skor_keyakinan * 100).toFixed(1)}%`;
    document.getElementById("resSeverity").textContent = `${pred.skor_keparahan} poin`;
    document.getElementById("resSla").textContent = `SLA ≤ ${pred.target_sla_hari} hari`;
    document.getElementById("resLatency").textContent = `${pred.waktu_inferensi_ms} ms`;
    document.getElementById("resRekomendasiText").textContent = pred.rekomendasi_pupr;
    document.getElementById("resLowConfWarn").hidden = !pred.perlu_verifikasi_manual;

    const withBust = (u) => {
      const resolved = resolveAssetUrl(u);
      if (!resolved || resolved.startsWith("data:") || resolved.startsWith("blob:")) return resolved;
      return `${resolved}${resolved.includes("?") ? "&" : "?"}t=${Date.now()}`;
    };
    document.getElementById("resImgRaw").src = withBust(lap.citra_urls.raw);
    document.getElementById("resImgClahe").src = withBust(lap.citra_urls.clahe);
    document.getElementById("resImgHog").src = withBust(lap.citra_urls.hog);
    document.getElementById("resImgGradcam").src = withBust(lap.citra_urls.gradcam);

    const probs = pred.probabilitas_kelas;
    const order = [
      ["baik", "Baik"],
      ["rusak_ringan", "Rusak Ringan"],
      ["rusak_berat", "Rusak Berat"],
    ];
    document.getElementById("resProbBars").innerHTML = order
      .map(([k, lbl]) => {
        const pct = ((probs[k] || 0) * 100).toFixed(1);
        return `
          <div class="prob-row">
            <span><strong>${lbl}</strong></span>
            <div class="prob-track"><div class="prob-fill fill-${k}" style="width:${pct}%"></div></div>
            <span class="mono num">${pct}%</span>
          </div>
        `;
      })
      .join("");

    const mp = lap.metrik_preprocessing;
    document.getElementById("tbodyResPrep").innerHTML = `
      <tr><td>Kontras RMS</td><td class="num mono">${mp.rms_sebelum}</td><td class="num mono"><strong>${mp.rms_sesudah}</strong></td></tr>
      <tr><td>Ketajaman Tepi</td><td class="num mono">${mp.ketajaman_sebelum}</td><td class="num mono"><strong>${mp.ketajaman_sesudah}</strong></td></tr>
      <tr><td>Entropi (bit)</td><td class="num mono">${mp.entropi_sebelum}</td><td class="num mono"><strong>${mp.entropi_sesudah}</strong></td></tr>
      <tr><td>SSIM</td><td class="num mono">1.000</td><td class="num mono"><strong>${Number(mp.ssim).toFixed(3)}</strong></td></tr>
    `;

    const comp = pred.perbandingan_model || {};
    document.getElementById("tbodyResModels").innerHTML = Object.values(comp)
      .map(
        (m) => `
        <tr>
          <td>${escHtml(m.nama_model.replace(" (Fine-Tuned)", "").replace(" (Tuned)", ""))}</td>
          <td>${badgeKelasHtml(m.prediksi_kelas, m.label_tampil)}</td>
          <td class="num mono">${(m.skor_keyakinan * 100).toFixed(1)}%</td>
        </tr>
      `
      )
      .join("");
  }

  // ------------------------------------------------------------------------
  // Keluar dari Sesi Akun (Kembali ke Halaman Login /login)
  // ------------------------------------------------------------------------
  function setupLogoutAndTopbarMenus() {
    const btnLogout = document.getElementById("btnLogoutAccount");
    if (btnLogout) {
      btnLogout.addEventListener("click", async () => {
        btnLogout.disabled = true;
        try {
          await fetch("/api/auth/logout", { method: "POST" });
        } finally {
          window.location.href = LOGIN_URL;
        }
      });
    }

    const bellMenu = document.getElementById("teamBellMenu");
    const roleMenu = document.getElementById("roleProfileMenu");

    if (bellMenu && roleMenu) {
      bellMenu.addEventListener("toggle", () => {
        if (bellMenu.open) roleMenu.open = false;
      });
      roleMenu.addEventListener("toggle", () => {
        if (roleMenu.open) bellMenu.open = false;
      });
    }

    document.addEventListener("click", (ev) => {
      if (bellMenu && bellMenu.open && !bellMenu.contains(ev.target)) bellMenu.open = false;
      if (roleMenu && roleMenu.open && !roleMenu.contains(ev.target)) roleMenu.open = false;
    });
  }

  // ------------------------------------------------------------------------
  // Halaman 3: Data Laporan & Pill Filter
  // ------------------------------------------------------------------------
  function syncQuickPills(selectedKelas) {
    document.querySelectorAll("#quickClassPills .stock-group").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.kelas === selectedKelas);
    });
  }

  async function loadReportsTable() {
    const kab = document.getElementById("filterKabupaten").value;
    const kls = document.getElementById("filterKelas").value;
    const st = document.getElementById("filterStatus").value;
    const q = document.getElementById("filterSearch").value;

    syncQuickPills(kls);

    const params = new URLSearchParams({ kabupaten: kab, kelas: kls, status: st, q });
    try {
      const resp = await fetch(`/api/reports?${params.toString()}`);
      const resJson = await resp.json();
      if (!resJson.ok) return;

      document.getElementById("daftarCountLabel").textContent = `${resJson.count} laporan`;
      const tbody = document.getElementById("tbodyDaftarLaporan");

      if (!resJson.items.length) {
        tbody.innerHTML = `<tr><td colspan="6" class="empty-cell">Belum ada data laporan yang sesuai filter.</td></tr>`;
        document.getElementById("paginationReports").innerHTML = "";
        return;
      }

      const canEditStatus = isOfficerLoggedIn();

      tbody.innerHTML = resJson.items
        .map((it) => {
          const p = it.prediksi;
          let statusCellHtml = statusReadonlyHtml(it.status_penanganan);
          if (canEditStatus) {
            const opts = STATUS_LIST.map(
              (s) => `<option value="${escHtml(s)}" ${s === it.status_penanganan ? "selected" : ""}>${escHtml(s)}</option>`
            ).join("");
            statusCellHtml = `
              <select class="input input-compact status-updater" data-tiket="${escHtml(it.tiket_id)}" aria-label="Status ${escHtml(it.tiket_id)}">
                ${opts}
              </select>
            `;
          }

          return `
            <tr>
              <td><img src="${escHtml(it.citra_urls.raw)}" alt="${escHtml(it.tiket_id)}" class="thumb-road" loading="lazy" /></td>
              <td>
                <strong>${escHtml(it.nama_ruas_jalan)}</strong>
                <div class="muted">Kec. ${escHtml(it.kecamatan)}, ${escHtml(it.kabupaten_kota)} &middot; <span class="mono">${it.latitude.toFixed(4)}, ${it.longitude.toFixed(4)}</span></div>
              </td>
              <td>
                <strong class="mono">${escHtml(it.tiket_id)}</strong>
                <div class="muted">${escHtml(formatWaktuLokal(it.waktu_lapor_utc))} &middot; <span class="mono">${escHtml(it.id_pelapor_anonim)}</span></div>
              </td>
              <td>
                ${badgeKelasHtml(p.prediksi_kelas, p.label_tampil)}
                <div class="muted mono" style="margin-top:2px;">${(p.skor_keyakinan * 100).toFixed(1)}%</div>
              </td>
              <td>
                ${statusCellHtml}
              </td>
              <td>
                <button type="button" class="btn secondary sm" onclick="window.openTicketDetail('${escHtml(it.tiket_id)}')">
                  Detail
                </button>
              </td>
            </tr>
          `;
        })
        .join("");

      applyPagination("tbodyDaftarLaporan", "paginationReports", 8);

      tbody.querySelectorAll(".status-updater").forEach((sel) => {
        sel.addEventListener("change", async (ev) => {
          const tid = ev.target.dataset.tiket;
          const newStatus = ev.target.value;
          ev.target.disabled = true;
          try {
            const r = await fetch(`/api/reports/${encodeURIComponent(tid)}/status`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ status_penanganan: newStatus }),
            });
            if (r.status === 401 || r.status === 403) {
              window.location.href = LOGIN_URL;
              return;
            }
            if (r.ok) await loadDashboardAndMap();
          } finally {
            ev.target.disabled = false;
          }
        });
      });
    } catch (err) {
      console.error("Gagal memuat laporan:", err);
    }
  }

  // ------------------------------------------------------------------------
  // Dialog Detail Tiket
  // ------------------------------------------------------------------------
  window.openTicketDetail = async function (tiketId) {
    const modal = document.getElementById("modalDetailTiket");
    const body = document.getElementById("modalBodyContent");
    document.getElementById("modalTitleTiket").textContent = `Detail Tiket ${tiketId}`;
    document.getElementById("modalSubtitleTiket").textContent = "Memuat dokumen NoSQL...";
    body.innerHTML = "";
    modal.hidden = false;

    try {
      const resp = await fetch(`/api/reports/${encodeURIComponent(tiketId)}`);
      const resJson = await resp.json();
      if (!resJson.ok) {
        body.innerHTML = `<p class="alert error">${escHtml(resJson.error)}</p>`;
        return;
      }

      const lap = resJson.data.laporan_warga;
      const pred = resJson.data.hasil_prediksi;
      document.getElementById("modalSubtitleTiket").textContent = `${lap.nama_ruas_jalan} · Kec. ${lap.kecamatan}, ${lap.kabupaten_kota}`;

      body.innerHTML = `
        <div class="stage-grid">
          <figure class="stage-card">
            <img src="${escHtml(lap.citra_urls.raw)}" alt="Input" />
            <figcaption>1. Input (224&times;224)</figcaption>
          </figure>
          <figure class="stage-card">
            <img src="${escHtml(lap.citra_urls.clahe)}" alt="CLAHE" />
            <figcaption>2. Kontras CLAHE</figcaption>
          </figure>
          <figure class="stage-card">
            <img src="${escHtml(lap.citra_urls.hog)}" alt="HOG" />
            <figcaption>3. Fitur HOG</figcaption>
          </figure>
          <figure class="stage-card">
            <img src="${escHtml(lap.citra_urls.gradcam)}" alt="Grad-CAM" />
            <figcaption>4. Fokus Grad-CAM</figcaption>
          </figure>
        </div>

        <div class="summary summary-highlight">
          <div class="summary-row">
            <span>Klasifikasi &amp; Keyakinan</span>
            <span>${badgeKelasHtml(pred.prediksi_kelas, pred.label_tampil)} <strong class="mono">${(pred.skor_keyakinan * 100).toFixed(1)}%</strong></span>
          </div>
          <div class="summary-row">
            <span>Status &amp; SLA Penanganan</span>
            <strong>${escHtml(lap.status_penanganan)} &middot; SLA &le; ${pred.target_sla_hari} hari</strong>
          </div>
          <div class="summary-row">
            <span>Pelapor Anonim &amp; Koordinat</span>
            <strong class="mono">${escHtml(lap.id_pelapor_anonim)} (${lap.latitude.toFixed(5)}, ${lap.longitude.toFixed(5)})</strong>
          </div>
          ${
            lap.catatan_warga
              ? `<div class="summary-row"><span>Catatan Lapangan</span><strong>${escHtml(lap.catatan_warga)}</strong></div>`
              : ""
          }
          <div class="summary-row summary-total">
            <span>Rekomendasi PUPR</span>
            <strong>${escHtml(pred.rekomendasi_pupr)}</strong>
          </div>
        </div>

        <details class="kpi-details">
          <summary>Lihat dokumen mentah basis data NoSQL (MongoDB JSON)</summary>
          <div class="form-grid">
            <div>
              <strong>Koleksi: <span class="mono">laporan_warga</span></strong>
              <pre class="json-pre">${escHtml(JSON.stringify(lap, null, 2))}</pre>
            </div>
            <div>
              <strong>Koleksi: <span class="mono">hasil_prediksi</span></strong>
              <pre class="json-pre">${escHtml(JSON.stringify(pred, null, 2))}</pre>
            </div>
          </div>
        </details>
      `;
    } catch (err) {
      body.innerHTML = `<p class="alert error">Gagal mengambil detail: ${escHtml(err.message)}</p>`;
    }
  };

  // ------------------------------------------------------------------------
  // Halaman 4 & 5: Evaluasi Model & Pemeliharaan / Log Middleware
  // ------------------------------------------------------------------------
  async function loadModelMetrics() {
    try {
      const resp = await fetch("/api/model-metrics");
      const resJson = await resp.json();
      if (!resJson.ok || !resJson.metadata) return;

      const meta = resJson.metadata;
      const models = meta.hasil_evaluasi_test_set || [];
      const bestF1 = Math.max(...models.map((m) => m.f1_weighted || 0));

      document.getElementById("tbodyEvalModels").innerHTML = models
        .map((m) => {
          const isBest = m.f1_weighted === bestF1;
          return `
            <tr>
              <td><strong>${escHtml(m.nama_model)}</strong> ${isBest ? '<span class="badge good" style="margin-left:6px;">Terbaik</span>' : ""}</td>
              <td>${escHtml(m.paradigma)}</td>
              <td class="num mono"><strong>${Number(m.akurasi).toFixed(2)}%</strong></td>
              <td class="num mono">${Number(m.presisi).toFixed(2)}%</td>
              <td class="num mono">${Number(m.recall).toFixed(2)}%</td>
              <td class="num mono"><strong>${Number(m.f1_weighted).toFixed(2)}%</strong></td>
              <td class="num mono">${Number(m.roc_auc).toFixed(2)}%</td>
              <td class="num mono">${Number(m.waktu_latih_detik).toFixed(1)}</td>
              <td class="num mono">${Number(m.waktu_inferensi_ms).toFixed(2)}</td>
            </tr>
          `;
        })
        .join("");

      const prepTeknik = (meta.preprocessing && meta.preprocessing.perbandingan_teknik) || [];
      document.getElementById("tbodyEvalPrepTeknik").innerHTML = prepTeknik
        .map(
          (p) => `
          <tr>
            <td><strong>${escHtml(p.teknik)}</strong></td>
            <td class="num mono">${p.rms}</td>
            <td class="num mono">${p.ketajaman_laplacian}</td>
            <td class="num mono">${p.entropi_bit}</td>
            <td class="num mono">${Number(p.ssim).toFixed(3)}</td>
          </tr>
        `
        )
        .join("");

      const ablation = meta.ablation_study_clahe || [];
      document.getElementById("tbodyEvalAblation").innerHTML = ablation
        .map(
          (a) => `
          <tr>
            <td><strong>${escHtml(a.algoritma)}</strong></td>
            <td class="num mono">${Number(a.f1_tanpa_clahe).toFixed(2)}%</td>
            <td class="num mono"><strong>${Number(a.f1_dengan_clahe).toFixed(2)}%</strong></td>
            <td class="num mono">${a.selisih_f1 >= 0 ? "+" : ""}${Number(a.selisih_f1).toFixed(2)}%</td>
          </tr>
        `
        )
        .join("");
    } catch (err) {
      console.error("Gagal memuat metrik model:", err);
    }
  }

  async function loadMaintenanceStatus() {
    if (!isOfficerLoggedIn()) return;
    try {
      const resp = await fetch("/api/maintenance/status");
      if (resp.status === 401 || resp.status === 403) return;
      const resJson = await resp.json();
      if (!resJson.ok) return;

      const d = resJson.data;
      const drift = d.model_drift_monitor;

      document.getElementById("maintDriftStatus").textContent = drift.is_drift_detected
        ? "Peringatan Drift"
        : "Stabil & Terkalibrasi";
      document.getElementById("maintAvgConf").textContent = `${drift.rata_confidence_persen}%`;
      document.getElementById("maintLowRatio").textContent = `${drift.rasio_low_confidence_persen}%`;

      document.getElementById("maintCountsInfo").textContent =
        `${d.koleksi.laporan_warga} laporan · ${d.koleksi.api_audit_logs} log`;
      document.getElementById("maintDbEngineInfo").textContent = d.database_mode;
      document.getElementById("maintLastBackup").textContent = d.backup_terakhir;

      document.getElementById("maintBackupLinks").innerHTML = (d.daftar_backup || [])
        .slice(0, 2)
        .map((fn) => `<a href="/api/maintenance/backup/${encodeURIComponent(fn)}" class="js-backup-dl" data-fn="${escHtml(fn)}">Unduh ${escHtml(fn)}</a>`)
        .join("");

      document.querySelectorAll("#maintBackupLinks .js-backup-dl").forEach((link) => {
        if (!window.__SIPPJ_STATIC_HOST__) return;
        link.addEventListener("click", async (ev) => {
          ev.preventDefault();
          const fn = link.dataset.fn;
          const r = await fetch(`/api/maintenance/backup/${encodeURIComponent(fn)}`);
          if (!r.ok) return;
          const blob = await r.blob();
          const objUrl = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = objUrl;
          a.download = fn;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(objUrl), 1500);
        });
      });

      const logsTbody = document.getElementById("tbodyAuditLogs");
      const logs = d.audit_logs_terbaru || [];
      if (!logs.length) {
        logsTbody.innerHTML = `<tr><td colspan="8" class="empty-cell">Belum ada catatan middleware.</td></tr>`;
      } else {
        logsTbody.innerHTML = logs
          .slice(0, 18)
          .map((lg) => {
            const codeKind = lg.status_code >= 400 ? "bad" : "good";
            return `
              <tr>
                <td>${escHtml(lg.timestamp_utc.replace("T", " ").slice(0, 19))}</td>
                <td>${escHtml(lg.request_id)}</td>
                <td><strong>${escHtml(lg.method)}</strong></td>
                <td>${escHtml(lg.endpoint)}</td>
                <td class="num"><span class="badge ${codeKind}">${lg.status_code}</span></td>
                <td class="num">${lg.latency_ms} ms</td>
                <td>${escHtml(lg.client_ip_hash)}</td>
                <td>${escHtml(lg.note)}</td>
              </tr>
            `;
          })
          .join("");
      }
    } catch (err) {
      console.error("Gagal memuat status pemeliharaan:", err);
    }
  }

  // ------------------------------------------------------------------------
  // Bootstrap
  // ------------------------------------------------------------------------
  document.addEventListener("DOMContentLoaded", () => {
    updateWitaClock();
    setupSidebarToggle();

    document.querySelectorAll(".nav-link").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    document.querySelector(".brand-link").addEventListener("click", (ev) => {
      ev.preventDefault();
      switchTab("tab-dashboard");
    });

    document.getElementById("btnGoLaporFromDash").addEventListener("click", () => switchTab("tab-lapor"));
    setupLogoutAndTopbarMenus();

    initMaps();
    populateKecamatanDropdown(document.getElementById("selectKabupaten").value, "Kuta Utara");
    setupUploadAndForm();

    document.getElementById("mapFilterKabupaten").addEventListener("change", loadDashboardAndMap);
    document.getElementById("mapFilterKelas").addEventListener("change", loadDashboardAndMap);
    document.getElementById("btnResetMap").addEventListener("click", () => {
      document.getElementById("mapFilterKabupaten").value = "";
      document.getElementById("mapFilterKelas").value = "";
      if (baliMap) baliMap.setView([-8.48, 115.18], 10);
      loadDashboardAndMap();
    });

    // Pill Filter Kondisi pada Data Laporan
    document.querySelectorAll("#quickClassPills .stock-group").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("filterKelas").value = btn.dataset.kelas;
        loadReportsTable();
      });
    });

    document.getElementById("filterKabupaten").addEventListener("change", loadReportsTable);
    document.getElementById("filterKelas").addEventListener("change", loadReportsTable);
    document.getElementById("filterStatus").addEventListener("change", loadReportsTable);
    document.getElementById("filterSearch").addEventListener("input", loadReportsTable);
    document.getElementById("btnRefreshReports").addEventListener("click", loadReportsTable);

    const btnRefreshMaint = document.getElementById("btnRefreshMaint");
    if (btnRefreshMaint) {
      btnRefreshMaint.addEventListener("click", loadMaintenanceStatus);
    }

    const btnCreateBackup = document.getElementById("btnCreateBackup");
    if (btnCreateBackup) {
      btnCreateBackup.addEventListener("click", async (ev) => {
        const btn = ev.currentTarget;
        btn.disabled = true;
        try {
          const resp = await fetch("/api/maintenance/backup", { method: "POST" });
          const resJson = await resp.json();
          if (resJson.ok) await loadMaintenanceStatus();
        } finally {
          btn.disabled = false;
        }
      });
    }

    const closeDialog = () => {
      document.getElementById("modalDetailTiket").hidden = true;
    };
    document.getElementById("btnCloseModal").addEventListener("click", closeDialog);
    document.getElementById("btnCloseModalFoot").addEventListener("click", closeDialog);
    document.getElementById("modalDetailTiket").addEventListener("click", (ev) => {
      if (ev.target.id === "modalDetailTiket") closeDialog();
    });

    loadDashboardAndMap();
    loadReportsTable();
    if (IS_PETUGAS) {
      loadModelMetrics();
    }
  });
})();

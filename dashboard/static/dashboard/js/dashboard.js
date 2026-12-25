/* =========================================================
   SmartSense AI — Dashboard (Chart.js)
   Lit /api/stats/ toutes les 10 secondes.
   ========================================================= */
(function () {
  "use strict";

  var CFG = window.SMARTSENSE || {};
  var STATS_URL = (CFG.statsUrl || "/api/stats/") + "?limit=60";
  var REFRESH_MS = 10000;
  var THRESHOLD = Number(CFG.threshold || 25);
  var THRESHOLD_MIN = null;
  var lastDt = null, clockOffset = 0;   // pour faire avancer « il y a ... min » entre deux actualisations

  var COLORS = {
    temp: "#2dd4bf",
    hum: "#3b82f6",
    warn: "#f59e0b",
    grid: "rgba(156, 195, 207, 0.12)",
    text: "#9cc3cf"
  };

  var STATUS_TEXT = {
    normal: { live: "En ligne", sensor: "En ligne", cls: "ok" },
    warning: { live: "En ligne", sensor: "En ligne", cls: "ok" },
    critical: { live: "En ligne", sensor: "En ligne", cls: "ok" },
    offline: { live: "Capteur hors ligne", sensor: "Hors ligne", cls: "err" },
    no_data: { live: "En attente de données", sensor: "Aucune donnée", cls: "err" }
  };

  function $(id) { return document.getElementById(id); }

  function fmt(v, digits) {
    if (v === null || v === undefined || isNaN(v)) return "--";
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  function setText(id, value) {
    var el = $(id);
    if (!el) return;
    if (el.textContent !== String(value)) {
      el.textContent = value;
      el.classList.remove("value-flash");
      void el.offsetWidth; // relance l'animation
      el.classList.add("value-flash");
    }
  }

  function timeLabel(iso) {
    var d = new Date(iso);
    return d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  function ago(seconds) {
    var m = Math.floor(seconds / 60);
    if (m < 1) return "il y a moins d'une min";
    if (m < 60) return "il y a " + m + " min";
    if (m < 1440) return "il y a " + Math.floor(m / 60) + " h " + (m % 60) + " min";
    return "il y a " + Math.floor(m / 1440) + " j";
  }

  function refreshAge() {
    $("last-age").textContent = lastDt === null ? "—" : ago(Math.max(0, (Date.now() + clockOffset - lastDt) / 1000));
  }

  function rowState(temp, hum) {
    if (temp > THRESHOLD || (THRESHOLD_MIN !== null && temp < THRESHOLD_MIN)) return '<span class="badge err">Critique</span>';
    if (temp > THRESHOLD - 2 || hum > 70) return '<span class="badge warn">Vigilance</span>';
    return '<span class="badge ok">Normal</span>';
  }

  /* ---------- Graphiques ---------- */
  var charts = {};

  function baseOptions(unit) {
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 500 },
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#0a3442",
          borderColor: "#1a5566",
          borderWidth: 1,
          titleColor: "#ffffff",
          bodyColor: "#ffffff",
          padding: 10,
          callbacks: {
            label: function (ctx) { return " " + ctx.dataset.label + " : " + fmt(ctx.parsed.y) + " " + unit; }
          }
        }
      },
      scales: {
        x: { grid: { color: COLORS.grid }, ticks: { color: COLORS.text, maxTicksLimit: 8, maxRotation: 0 } },
        y: { grid: { color: COLORS.grid }, ticks: { color: COLORS.text } }
      }
    };
  }

  function gradient(ctx, color) {
    var g = ctx.createLinearGradient(0, 0, 0, 280);
    g.addColorStop(0, color + "55");
    g.addColorStop(1, color + "00");
    return g;
  }

  function initCharts() {
    if (typeof Chart === "undefined") {
      console.error("Chart.js introuvable : verifie dashboard/static/dashboard/vendor/chart.umd.min.js");
      return;
    }
    Chart.defaults.font.family = '"Segoe UI", system-ui, sans-serif';

    var ctxT = $("chart-temp").getContext("2d");
    charts.temp = new Chart(ctxT, {
      type: "line",
      data: {
        labels: [],
        datasets: [
          {
            label: "Température", data: [], borderColor: COLORS.temp,
            backgroundColor: gradient(ctxT, COLORS.temp), fill: true,
            tension: 0.35, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4
          },
          {
            label: "Seuil haut", data: [], borderColor: COLORS.warn, borderDash: [6, 4],
            borderWidth: 1.5, pointRadius: 0, fill: false
          },
          {
            label: "Seuil bas", data: [], borderColor: COLORS.hum, borderDash: [6, 4],
            borderWidth: 1.5, pointRadius: 0, fill: false
          }
        ]
      },
      options: baseOptions("°C")
    });

    var ctxH = $("chart-hum").getContext("2d");
    charts.hum = new Chart(ctxH, {
      type: "line",
      data: {
        labels: [],
        datasets: [{
          label: "Humidité", data: [], borderColor: COLORS.hum,
          backgroundColor: gradient(ctxH, COLORS.hum), fill: true,
          tension: 0.35, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4
        }]
      },
      options: baseOptions("%")
    });
  }

  function updateCharts(series) {
    if (!charts.temp) return;
    var labels = series.map(function (m) { return timeLabel(m.dt); });
    charts.temp.data.labels = labels;
    charts.temp.data.datasets[0].data = series.map(function (m) { return m.temp; });
    charts.temp.data.datasets[1].data = series.map(function () { return THRESHOLD; });
    charts.temp.data.datasets[2].data = THRESHOLD_MIN === null ? [] : series.map(function () { return THRESHOLD_MIN; });
    charts.temp.update();

    charts.hum.data.labels = labels;
    charts.hum.data.datasets[0].data = series.map(function (m) { return m.hum; });
    charts.hum.update();
  }

  /* ---------- Mise à jour de la page ---------- */
  function render(d) {
    THRESHOLD = Number(d.threshold);
    THRESHOLD_MIN = d.threshold_min;
    $("range").textContent = (THRESHOLD_MIN === null ? "" : THRESHOLD_MIN + " à ") + THRESHOLD + " °C" + (THRESHOLD_MIN === null ? " maximum" : "");
    var s = d.stats || {};
    var status = d.status || { code: "no_data", label: "—", detail: "" };
    var st = STATUS_TEXT[status.code] || STATUS_TEXT.no_data;

    // Bandeau
    $("status-banner").setAttribute("data-status", status.code);
    $("status-label").textContent = status.label;
    $("status-detail").textContent = status.detail;
    clockOffset = new Date(d.server_time).getTime() - Date.now();
    lastDt = d.latest ? new Date(d.latest.dt).getTime() : null;
    $("last-seen").textContent = d.latest ? new Date(d.latest.dt).toLocaleString("fr-FR") : "";
    refreshAge();

    // Indicateurs de connexion
    var pill = $("live-pill");
    pill.classList.remove("ok", "err");
    pill.classList.add(st.cls);
    $("live-text").textContent = st.live;
    var dot = $("sensor-dot");
    dot.classList.remove("ok", "err");
    dot.classList.add(st.cls);

    // Cartes
    if (d.latest) {
      setText("temp", fmt(d.latest.temp));
      setText("hum", fmt(d.latest.hum));
      $("temp-gauge").style.width = Math.max(0, Math.min(100, (d.latest.temp / 50) * 100)) + "%";
      $("hum-gauge").style.width = Math.max(0, Math.min(100, d.latest.hum)) + "%";
    }
    $("temp-mark").style.left = Math.min(100, (THRESHOLD / 50) * 100) + "%";

    setText("tmax", fmt(s.temp_max));
    setText("tmin", fmt(s.temp_min));
    setText("tavg", fmt(s.temp_avg));
    setText("havg", fmt(s.hum_avg));
    setText("hmin", fmt(s.hum_min));
    setText("hmax", fmt(s.hum_max));
    $("period-label").textContent = d.period === "24h" ? "dernières 24 h" : "tout l'historique";

    // KPI
    setText("total", d.total_measures);
    setText("count", s.count);
    setText("above", s.above_threshold);
    var sensor = $("sensor-state");
    sensor.textContent = st.sensor;
    sensor.className = "kpi-value " + st.cls;

    // Graphiques
    updateCharts(d.series || []);

    // Tableau
    var recent = (d.series || []).slice(-8).reverse();
    $("recent").innerHTML = recent.length === 0
      ? '<tr><td colspan="5" class="muted">Aucune mesure pour le moment.</td></tr>'
      : recent.map(function (m) {
          return "<tr><td>" + m.id + "</td><td>" + new Date(m.dt).toLocaleString("fr-FR") +
                 "</td><td>" + fmt(m.temp) + " °C</td><td>" + fmt(m.hum) + " %</td><td>" +
                 rowState(m.temp, m.hum) + "</td></tr>";
        }).join("");
  }

  function showError() {
    var pill = $("live-pill");
    pill.classList.remove("ok");
    pill.classList.add("err");
    $("live-text").textContent = "Serveur injoignable";
    $("status-detail").textContent = "Impossible de contacter l'API /api/stats/. Le serveur Django est-il lancé ?";
  }

  function load() {
    fetch(STATS_URL, { headers: { "Accept": "application/json" } })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(render)
      .catch(function (e) { console.error(e); showError(); });
  }

  // Boutons 📈 : la courbe s'affiche ou se cache
  document.querySelectorAll(".chart-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var kind = btn.getAttribute("data-chart"), card = $("card-" + kind);
      card.hidden = !card.hidden;
      btn.setAttribute("aria-expanded", String(!card.hidden));
      $("charts").hidden = $("card-temp").hidden && $("card-hum").hidden;
      if (!card.hidden && charts[kind]) { charts[kind].resize(); charts[kind].update(); }
    });
  });

  initCharts();
  load();
  setInterval(refreshAge, 5000);
  setInterval(load, REFRESH_MS);
})();

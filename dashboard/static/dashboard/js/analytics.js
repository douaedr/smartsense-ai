/* SmartSense AI — page AI Analytics */
(function () {
  "use strict";

  var URL = (window.SMARTSENSE_AI || {}).url || "/api/analytics/";
  var chart = null, impChart = null;

  function $(id) { return document.getElementById(id); }
  function fmt(v, d) { return v === null || v === undefined ? "--" : Number(v).toFixed(d === undefined ? 1 : d); }
  function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  function md(s) { return esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>"); }
  function t(iso) { return new Date(iso).getTime(); }
  function hm(ms) { return new Date(ms).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }); }

  var RISK_COLORS = { "faible": "#22c55e", "modéré": "#f59e0b", "élevé": "#ef4444" };
  var REC_CLASS = { critical: "err", warning: "warn", info: "info", ok: "ok" };

  function setLive(ok) {
    var p = $("live-pill");
    p.classList.remove("ok", "err"); p.classList.add(ok ? "ok" : "err");
    $("live-text").textContent = ok ? "API connectée" : "Serveur injoignable";
  }

  function initCharts() {
    if (typeof Chart === "undefined") return;
    chart = new Chart($("chart-ai").getContext("2d"), {
      type: "line",
      data: {
        datasets: [
          { label: "Réel", data: [], borderColor: "#2dd4bf", borderWidth: 2, pointRadius: 0, tension: .3 },
          { label: "Prédit", data: [], borderColor: "#14b8a6", borderWidth: 2, borderDash: [5, 4], pointRadius: 0, tension: .3 },
          { label: "Anomalie", data: [], type: "scatter", backgroundColor: "#ef4444", borderColor: "#fff", borderWidth: 1, pointRadius: 6 },
          { label: "Seuil", data: [], borderColor: "#f59e0b", borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0 }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: { duration: 400 },
        interaction: { mode: "nearest", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: { callbacks: {
            title: function (items) { return items.length ? new Date(items[0].parsed.x).toLocaleString("fr-FR") : ""; },
            label: function (c) { return " " + c.dataset.label + " : " + fmt(c.parsed.y) + " °C"; }
          } }
        },
        scales: {
          x: { type: "linear", grid: { color: "rgba(156,195,207,.12)" },
               ticks: { color: "#9cc3cf", maxTicksLimit: 8, callback: function (v) { return hm(v); } } },
          y: { grid: { color: "rgba(156,195,207,.12)" }, ticks: { color: "#9cc3cf" } }
        }
      }
    });
  }

  function drawImportances(imp) {
    if (typeof Chart === "undefined" || !imp) return;
    var entries = Object.keys(imp).map(function (k) { return [k, imp[k]]; })
      .sort(function (a, b) { return b[1] - a[1]; }).slice(0, 6);
    var cfg = {
      type: "bar",
      data: { labels: entries.map(function (e) { return e[0]; }),
              datasets: [{ data: entries.map(function (e) { return e[1]; }), backgroundColor: "#14b8a6", borderRadius: 6 }] },
      options: { indexAxis: "y", responsive: true, maintainAspectRatio: false,
                 plugins: { legend: { display: false }, title: { display: true, text: "Importance des variables (Random Forest)", color: "#9cc3cf" } },
                 scales: { x: { ticks: { color: "#9cc3cf" }, grid: { color: "rgba(156,195,207,.12)" } },
                           y: { ticks: { color: "#ffffff" }, grid: { display: false } } } }
    };
    if (impChart) { impChart.data = cfg.data; impChart.update(); }
    else { impChart = new Chart($("chart-imp").getContext("2d"), cfg); }
  }

  function renderModels(m) {
    var iso = m.anomaly, rf = m.prediction;
    $("no-model").hidden = !!(iso || rf);
    var demo = (iso && iso.data_source === "DEMO_SIMULEE") || (rf && rf.data_source === "DEMO_SIMULEE");
    $("demo-warning").hidden = !demo;

    if (rf && rf.metrics) {
      var b = rf.baseline_metrics || {};
      $("metrics").innerHTML =
        "<tr><td><strong>Random Forest</strong></td><td>" + fmt(rf.metrics.MAE, 3) + " °C</td><td>" + fmt(rf.metrics.RMSE, 3) +
        " °C</td><td>" + fmt(rf.metrics.R2, 3) + "</td></tr>" +
        '<tr><td class="muted">Référence naïve</td><td class="muted">' + fmt(b.MAE, 3) + ' °C</td><td class="muted">' +
        fmt(b.RMSE, 3) + ' °C</td><td class="muted">' + fmt(b.R2, 3) + "</td></tr>";
      $("model-info").textContent = "Prédiction à +" + rf.horizon_minutes + " min · " + rf.n_trees + " arbres · entraîné sur " +
        rf.n_train + " mesures, testé sur " + rf.n_test + " (découpage chronologique).";
      $("model-date").textContent = "Entraîné le " + new Date(rf.trained_at).toLocaleString("fr-FR");
      drawImportances(rf.feature_importances);
    } else {
      $("metrics").innerHTML = '<tr><td colspan="4" class="muted">Modèle de prédiction non chargé.</td></tr>';
    }
    if (iso) {
      $("anom-foot").textContent = "Isolation Forest · " + iso.n_trees + " arbres · contamination " + (iso.contamination * 100) + " %";
    }
  }

  function render(d) {
    setLive(true);
    renderModels(d.models || {});
    if (!d.has_data) return;
    $("cadence-warning").hidden = d.models_used;

    var th = d.threshold, last = d.latest, rf = (d.models || {}).prediction;

    // Risque
    var color = RISK_COLORS[d.risk.level] || "#9cc3cf";
    $("risk-score").textContent = d.risk.score;
    $("risk-level").textContent = "Risque " + d.risk.level;
    $("risk-level").style.color = color;
    var ring = $("risk-ring");
    ring.style.setProperty("--p", d.risk.score);
    ring.style.setProperty("--c", color);

    // Prédiction
    if (last.pred !== null) {
      $("pred").textContent = fmt(last.pred);
      var over = d.latest_pred_out;
      var minutes = Math.round((t(last.pred_dt) - t(last.dt)) / 60000);
      $("pred-foot").innerHTML = esc(last.methode) + " · dans " + minutes + " min (vers " + hm(t(last.pred_dt)) + ") · " +
        (over ? '<strong style="color:var(--danger)">hors seuil</strong>' : "dans la plage");
    } else {
      $("pred").textContent = "--";
      $("pred-foot").textContent = rf ? "Historique insuffisant" : "Modèle non chargé";
    }

    // Dernière mesure + anomalie
    $("last-temp").textContent = fmt(last.temp);
    $("anomaly-state").innerHTML = last.anomaly_score === null
      ? (d.models_used ? "Pas encore assez de mesures" : "Isolation Forest non utilisé à ce rythme")
      : (last.is_anomaly ? '<span class="badge err">Anomalie</span>' : '<span class="badge ok">Normale</span>') +
        " · score " + fmt(last.anomaly_score, 3);

    $("anom-count").textContent = d.anomalies_count;

    // Graphique
    if (chart) {
      var s = d.series;
      chart.data.datasets[0].data = s.map(function (r) { return { x: t(r.dt), y: r.temp }; });
      chart.data.datasets[1].data = s.filter(function (r) { return r.pred !== null; })
        .map(function (r) { return { x: t(r.pred_dt), y: r.pred }; });
      chart.data.datasets[2].data = s.filter(function (r) { return r.is_anomaly; })
        .map(function (r) { return { x: t(r.dt), y: r.temp }; });
      var xs = chart.data.datasets[0].data.concat(chart.data.datasets[1].data).map(function (p) { return p.x; });
      if (xs.length) {
        var xmin = Math.min.apply(null, xs), xmax = Math.max.apply(null, xs);
        chart.data.datasets[3].data = [{ x: xmin, y: th }, { x: xmax, y: th }];
      }
      chart.update();
    }

    // Recommandations
    $("recs").innerHTML = d.recommendations.map(function (r) {
      return '<div class="rec ' + (REC_CLASS[r.level] || "") + '"><strong>' + esc(r.title) + "</strong><div>" + esc(r.text) + "</div></div>";
    }).join("");
    $("trend").innerHTML = d.trend.text ? md(d.trend.text) : "Pas assez de mesures récentes.";

    // Anomalies
    $("anom-body").innerHTML = d.anomalies.length
      ? d.anomalies.map(function (r) {
          return "<tr><td>" + new Date(r.dt).toLocaleString("fr-FR") + "</td><td>" + fmt(r.temp) + " °C</td><td>" +
                 fmt(r.hum) + " %</td><td>" + fmt(r.anomaly_score, 3) + "</td></tr>";
        }).join("")
      : '<tr><td colspan="4" class="muted">Aucune anomalie sur la période analysée.</td></tr>';
  }

  function load() {
    fetch(URL + "?limit=200")
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(render)
      .catch(function (e) { console.error(e); setLive(false); });
  }

  initCharts();
  load();
  setInterval(load, 15000);
})();

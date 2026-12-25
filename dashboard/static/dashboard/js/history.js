/* SmartSense AI — page History & Statistics */
(function () {
  "use strict";

  var CFG = window.SMARTSENSE_HISTORY || {};
  var state = { from: "", to: "", page: 1, period: "day" };
  var threshold = 25, thresholdMin = null;
  var chart = null;

  function $(id) { return document.getElementById(id); }
  function fmt(v) { return v === null || v === undefined ? "--" : Number(v).toFixed(1); }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function isoDate(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }

  function query(extra) {
    var p = new URLSearchParams();
    if (state.from) p.set("from", state.from);
    if (state.to) p.set("to", state.to);
    Object.keys(extra || {}).forEach(function (k) { p.set(k, extra[k]); });
    var s = p.toString();
    return s ? "?" + s : "";
  }

  function setLive(ok) {
    var pill = $("live-pill");
    pill.classList.remove("ok", "err");
    pill.classList.add(ok ? "ok" : "err");
    $("live-text").textContent = ok ? "API connectée" : "Serveur injoignable";
  }

  function updateExportLinks() {
    $("btn-csv").href = CFG.csvUrl + query();
    $("btn-pdf").href = CFG.printUrl + query();
  }

  function periodLabel(iso, period) {
    var d = new Date(iso);
    if (period === "month") return d.toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
    if (period === "week") return "Semaine du " + d.toLocaleDateString("fr-FR");
    return d.toLocaleDateString("fr-FR", { weekday: "short", day: "2-digit", month: "2-digit" });
  }

  function badge(temp, hum) {
    if (temp > threshold || (thresholdMin !== null && temp < thresholdMin)) return '<span class="badge err">Critique</span>';
    if (temp > threshold - 2 || hum > 70) return '<span class="badge warn">Vigilance</span>';
    return '<span class="badge ok">Normal</span>';
  }

  /* ---------- Historique paginé ---------- */
  function loadHistory() {
    fetch(CFG.historyUrl + query({ page: state.page, page_size: 25 }))
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        setLive(true);
        threshold = d.threshold;
        thresholdMin = d.threshold_min;
        var s = d.summary;
        $("h-count").textContent = s.count;
        $("h-temp").textContent = fmt(s.temp_min) + " / " + fmt(s.temp_avg) + " / " + fmt(s.temp_max) + " °C";
        $("h-hum").textContent = fmt(s.hum_min) + " / " + fmt(s.hum_avg) + " / " + fmt(s.hum_max) + " %";
        $("h-above").textContent = d.above_threshold;
        $("h-range").textContent = d.total + " mesures" +
          (d.from || d.to ? " · " + (d.from || "début") + " → " + (d.to || "aujourd'hui") : " · tout l'historique");

        $("h-body").innerHTML = d.items.length
          ? d.items.map(function (m) {
              return "<tr><td>" + m.id + "</td><td>" + new Date(m.dt).toLocaleString("fr-FR") +
                     "</td><td>" + fmt(m.temp) + " °C</td><td>" + fmt(m.hum) + " %</td><td>" + badge(m.temp, m.hum) + "</td></tr>";
            }).join("")
          : '<tr><td colspan="5" class="muted">Aucune mesure sur cette période.</td></tr>';

        state.page = d.page;
        $("p-info").textContent = "Page " + d.page + " / " + d.pages;
        $("p-prev").disabled = d.page <= 1;
        $("p-next").disabled = d.page >= d.pages;
      })
      .catch(function (e) { console.error(e); setLive(false); });
  }

  /* ---------- Statistiques agrégées ---------- */
  function initChart() {
    if (typeof Chart === "undefined") return;
    chart = new Chart($("chart-agg").getContext("2d"), {
      type: "line",
      data: {
        labels: [],
        datasets: [
          { label: "Temp. max", data: [], borderColor: "#2dd4bf", backgroundColor: "rgba(45,212,191,.12)", fill: "+1", tension: .3, pointRadius: 3, borderWidth: 1.5 },
          { label: "Temp. min", data: [], borderColor: "#99f6e4", borderDash: [4, 3], fill: false, tension: .3, pointRadius: 3, borderWidth: 1.5 },
          { label: "Temp. moyenne", data: [], borderColor: "#f59e0b", fill: false, tension: .3, pointRadius: 3, borderWidth: 2 },
          { label: "Hum. moyenne", data: [], borderColor: "#3b82f6", fill: false, tension: .3, pointRadius: 3, borderWidth: 2, yAxisID: "y2" }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { labels: { color: "#9cc3cf", boxWidth: 12 } } },
        scales: {
          x: { grid: { color: "rgba(156,195,207,.12)" }, ticks: { color: "#9cc3cf" } },
          y: { grid: { color: "rgba(156,195,207,.12)" }, ticks: { color: "#9cc3cf" }, title: { display: true, text: "°C", color: "#9cc3cf" } },
          y2: { position: "right", grid: { display: false }, ticks: { color: "#3b82f6" }, title: { display: true, text: "%", color: "#3b82f6" } }
        }
      }
    });
  }

  function loadAggregate() {
    fetch(CFG.aggUrl + query({ period: state.period }))
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        var rows = d.rows || [];
        var labels = rows.map(function (r) { return periodLabel(r.period_start, d.period); });
        if (chart) {
          chart.data.labels = labels;
          chart.data.datasets[0].data = rows.map(function (r) { return r.temp_max; });
          chart.data.datasets[1].data = rows.map(function (r) { return r.temp_min; });
          chart.data.datasets[2].data = rows.map(function (r) { return r.temp_avg; });
          chart.data.datasets[3].data = rows.map(function (r) { return r.hum_avg; });
          chart.update();
        }
        $("agg-body").innerHTML = rows.length
          ? rows.slice().reverse().map(function (r, i) {
              return "<tr><td>" + labels[rows.length - 1 - i] + "</td><td>" + r.count + "</td><td>" + fmt(r.temp_min) +
                     " °C</td><td>" + fmt(r.temp_avg) + " °C</td><td>" + fmt(r.temp_max) + " °C</td><td>" + fmt(r.hum_avg) + " %</td></tr>";
            }).join("")
          : '<tr><td colspan="6" class="muted">Aucune donnée sur cette période.</td></tr>';
      })
      .catch(function (e) { console.error(e); setLive(false); });
  }

  function reload() {
    state.from = $("f-from").value;
    state.to = $("f-to").value;
    updateExportLinks();
    loadHistory();
    loadAggregate();
  }

  /* ---------- Événements ---------- */
  $("btn-apply").addEventListener("click", function () {
    state.page = 1;
    document.querySelectorAll(".chip").forEach(function (c) { c.classList.remove("active"); });
    reload();
  });

  document.querySelectorAll(".chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      document.querySelectorAll(".chip").forEach(function (c) { c.classList.remove("active"); });
      chip.classList.add("active");
      var r = chip.getAttribute("data-range");
      if (r === "all") {
        $("f-from").value = ""; $("f-to").value = "";
      } else {
        var to = new Date(), from = new Date();
        from.setDate(to.getDate() - Number(r));
        $("f-from").value = isoDate(from); $("f-to").value = isoDate(to);
      }
      state.page = 1;
      reload();
    });
  });

  document.querySelectorAll(".tab").forEach(function (tab) {
    tab.addEventListener("click", function () {
      document.querySelectorAll(".tab").forEach(function (t) { t.classList.remove("active"); });
      tab.classList.add("active");
      state.period = tab.getAttribute("data-period");
      loadAggregate();
    });
  });

  $("p-prev").addEventListener("click", function () { if (state.page > 1) { state.page--; loadHistory(); } });
  $("p-next").addEventListener("click", function () { state.page++; loadHistory(); });

  initChart();
  reload();
})();

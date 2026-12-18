/* SmartSense AI — page Smart Alerts */
(function () {
  "use strict";

  var URL = (window.SMARTSENSE_ALERTS || {}).url || "/api/alerts/";

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s === null || s === undefined ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function fmt(v, u) { return v === null || v === undefined ? "--" : Number(v).toFixed(1) + " " + u; }

  var SEV_CLASS = { info: "ok", warning: "warn", critical: "err" };
  var TYPE_CLASS = { threshold: "type-thr", anomaly: "type-ano", prediction: "type-pred" };

  function channels(deliveries) {
    if (!deliveries || deliveries.length === 0) return '<span class="muted small">—</span>';
    return deliveries.map(function (d) {
      var ok = d.status === "sent";
      var tip = ok ? d.label + " : envoyé" : d.label + " : échec — " + d.error;
      return '<span class="chan ' + (ok ? "ok" : "err") + '" title="' + esc(tip) + '">' +
             (ok ? "✓ " : "✗ ") + esc(d.label) + "</span>";
    }).join(" ");
  }

  function render(d) {
    var s = d.summary || {};
    $("a-total").textContent = s.total;
    $("a-24h").textContent = s.last_24h;
    $("a-critical").textContent = s.critical;
    $("a-rate").textContent = s.delivery_rate === null ? "--" : s.delivery_rate + " %";
    $("r-threshold").textContent = d.threshold;
    $("r-cooldown").textContent = d.cooldown_minutes;

    var pill = $("live-pill");
    pill.classList.remove("err"); pill.classList.add("ok");
    $("live-text").textContent = "API connectée";

    var rows = (d.alerts || []).map(function (a) {
      return "<tr>" +
        "<td>" + new Date(a.created_at).toLocaleString("fr-FR") + "</td>" +
        '<td><span class="badge ' + (TYPE_CLASS[a.type] || "") + '">' + esc(a.type_label) + "</span></td>" +
        '<td><span class="badge ' + (SEV_CLASS[a.severity] || "") + '">' + esc(a.severity_label) + "</span></td>" +
        "<td>" + fmt(a.temp, "°C") + "</td>" +
        "<td>" + fmt(a.hum, "%") + "</td>" +
        "<td>" + channels(a.deliveries) + "</td>" +
        "</tr>";
    });
    $("alerts-body").innerHTML = rows.length
      ? rows.join("")
      : '<tr><td colspan="6" class="muted">Aucune alerte pour le moment. Elles apparaîtront ici dès qu\'une règle se déclenche.</td></tr>';
  }

  function load() {
    fetch(URL + "?limit=50")
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(render)
      .catch(function (e) {
        console.error(e);
        var pill = $("live-pill");
        pill.classList.remove("ok"); pill.classList.add("err");
        $("live-text").textContent = "Serveur injoignable";
      });
  }

  load();
  setInterval(load, 10000);
})();

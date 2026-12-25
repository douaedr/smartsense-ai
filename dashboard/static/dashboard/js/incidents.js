/* SmartSense AI — archives des incidents et test manuel de l'API */
(function () {
  "use strict";

  var CFG = window.SMARTSENSE_INC;

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function csrf() { var el = document.querySelector("[name=csrfmiddlewaretoken]"); return el ? el.value : ""; }
  function dt(iso) { return iso ? new Date(iso).toLocaleString("fr-FR") : "—"; }
  function fmt(v) { return v === null || v === undefined ? "--" : Number(v).toFixed(1); }
  function duration(s) {
    if (s < 60) return s + " s";
    if (s < 3600) return Math.floor(s / 60) + " min " + (s % 60) + " s";
    return Math.floor(s / 3600) + " h " + Math.floor((s % 3600) / 60) + " min";
  }
  function setLive(ok) {
    var p = $("live-pill"); p.classList.remove("ok", "err"); p.classList.add(ok ? "ok" : "err");
    $("live-text").textContent = ok ? "API connectée" : "Serveur injoignable";
  }

  /* ---------- Archives ---------- */
  function renderArchive(d) {
    var list = d.incidents || [];
    $("arch-count").textContent = list.length + " incident(s)";
    $("arch-body").innerHTML = list.length ? list.map(function (i) {
      var acks = i.operators.map(function (o) {
        return '<div class="small"><strong>' + esc(o.name) + "</strong> : " + (o.acknowledged ? "✓ accusé" : "non accusé") +
               (o.comment ? " — « " + esc(o.comment) + " »" : "") + "</div>";
      }).join("");
      return "<tr><td>#" + i.id + "</td><td>" + dt(i.started_at) + "</td><td>" + dt(i.ended_at) + "</td><td>" +
             duration(i.duration_seconds) + "</td><td>" + i.alert_count + "</td><td>" + fmt(i.temp_min) + " / " + fmt(i.temp_max) + " °C</td><td>" +
             (i.level || "—") + "</td><td>" + (acks || '<span class="muted">—</span>') +
             '</td><td class="actions-cell"><a class="btn ghost sm" href="/incidents/' + i.id + '/">Détails</a> ' +
             '<a class="btn ghost sm" target="_blank" href="/incidents/' + i.id + '/rapport/">Rapport</a></td></tr>';
    }).join("") : '<tr><td colspan="9" class="muted">Aucun incident archivé.</td></tr>';
  }

  function load() {
    fetch(CFG.archiveUrl).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { setLive(true); renderArchive(d); }).catch(function (e) { console.error(e); setLive(false); });
  }

  /* ---------- Test manuel de /post/ ---------- */
  $("test-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var body = { temp: Number($("t-temp").value), hum: Number($("t-hum").value) };
    $("test-result").textContent = "Envoi…";
    fetch(CFG.postUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
      body: JSON.stringify(body)
    })
      .then(function (r) {
        $("test-result").textContent = r.ok ? "Mesure enregistrée (HTTP " + r.status + ")." : "Erreur HTTP " + r.status;
        setTimeout(load, 800);
      })
      .catch(function () { $("test-result").textContent = "Serveur injoignable."; });
  });

  load();
  setInterval(load, 5000);
})();

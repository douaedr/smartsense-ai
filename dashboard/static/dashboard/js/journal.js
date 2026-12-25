/* SmartSense AI — page Journal & rapports */
(function () {
  "use strict";

  var CFG = window.SMARTSENSE_JOURNAL;
  var CLS = { ouverture: "err", mesure: "warn", notification: "warn", appel: "warn", accuse: "ok", commentaire: "ok", cloture: "ok", message: "type-ano" };

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function query(withKind) {
    var p = new URLSearchParams();
    ["from", "to"].concat(withKind ? ["kind"] : []).forEach(function (n) { var v = $("j-" + n).value; if (v) p.set(n, v); });
    var s = p.toString();
    return s ? "?" + s : "";
  }

  function load() {
    $("j-csv").href = CFG.csv + query(true);
    $("j-report").href = CFG.report + query(false);
    var pill = $("live-pill");
    fetch(CFG.url + query(true))
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) {
        pill.className = "live-pill ok"; $("live-text").textContent = "API connectée";
        $("j-count").textContent = d.total + " ligne(s)" + (d.total > d.entries.length ? " · " + d.entries.length + " affichées, tout est dans l'export" : "");
        $("j-body").innerHTML = d.entries.length ? d.entries.map(function (e) {
          return "<tr><td>" + new Date(e.created_at).toLocaleString("fr-FR") + '</td><td><span class="badge ' + (CLS[e.kind] || "") + '">' +
            esc(e.kind_label) + "</span></td><td>" + (e.incident ? '<a class="link" href="/incidents/' + e.incident + '/">#' + e.incident + "</a>" : "—") +
            "</td><td>" + esc(e.author) + "</td><td>" + esc(e.text) + "</td></tr>";
        }).join("") : '<tr><td colspan="5" class="muted">Aucun événement pour ces critères.</td></tr>';
      })
      .catch(function (e) { console.error(e); pill.className = "live-pill err"; $("live-text").textContent = "Serveur injoignable"; });
  }

  $("j-form").addEventListener("change", load);
  $("j-form").addEventListener("submit", function (e) { e.preventDefault(); load(); });
  load();
  setInterval(load, 10000);
})();

/* SmartSense AI — notification à l'écran quand une nouvelle alerte arrive (toutes les pages) */
(function () {
  "use strict";

  var URL = "/api/alerts/?limit=1";
  var KEY = "smartsense_last_alert_id";
  var lastId = null;

  function readLast() { try { var v = sessionStorage.getItem(KEY); return v ? Number(v) : null; } catch (e) { return null; } }
  function saveLast(id) { try { sessionStorage.setItem(KEY, String(id)); } catch (e) { /* ignore */ } }
  function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }

  function container() {
    var c = document.getElementById("toasts");
    if (!c) { c = document.createElement("div"); c.id = "toasts"; document.body.appendChild(c); }
    return c;
  }

  function show(a) {
    var sev = a.severity === "critical" ? "err" : (a.severity === "warning" ? "warn" : "ok");
    var chans = (a.deliveries || []).map(function (d) {
      return (d.status === "sent" ? "✓ " : "✗ ") + d.label;
    }).join(" · ");
    var t = document.createElement("a");
    t.href = "/alerts/";
    t.className = "toast " + sev;
    t.innerHTML =
      '<div class="toast-title">🔔 ' + esc(a.title) + " · " + esc(a.severity_label) + "</div>" +
      '<div class="toast-body">' + esc(a.message) + "</div>" +
      (chans ? '<div class="toast-chans">' + esc(chans) + "</div>" : "");
    container().appendChild(t);
    setTimeout(function () { t.classList.add("hide"); }, 9000);
    setTimeout(function () { t.remove(); }, 9600);
  }

  function badge(count) {
    var b = document.getElementById("alerts-badge");
    if (!b) return;
    if (count > 0) { b.textContent = count; b.hidden = false; } else { b.hidden = true; }
  }

  function poll() {
    fetch(URL)
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) {
        badge((d.summary || {}).last_24h || 0);
        var a = (d.alerts || [])[0];
        if (lastId === null) {
          // Première lecture : on mémorise la dernière alerte connue sans l'afficher
          var saved = readLast();
          lastId = saved !== null ? saved : (a ? a.id : 0);
          saveLast(lastId);
        }
        if (a && a.id > lastId) { lastId = a.id; saveLast(a.id); show(a); }
      })
      .catch(function () { /* silencieux */ });
  }

  // Badge "!" sur Incidents quand un incident est en cours
  function pollIncident() {
    fetch("/api/incidents/current/")
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) { var b = document.getElementById("incident-badge"); if (b) b.hidden = !d.incident; })
      .catch(function () { /* silencieux */ });
  }

  poll();
  pollIncident();
  setInterval(poll, 10000);
  setInterval(pollIncident, 10000);
})();

/* SmartSense AI — messages entre opérateurs et dernières lignes du journal (Dashboard) */
(function () {
  "use strict";

  var CFG = window.SMARTSENSE_MSG;
  var lastId = null;

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function get(url) { return fetch(url).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }); }
  function day(iso) {
    var d = new Date(iso);
    return d.toDateString() === new Date().toDateString() ? "" : d.toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit" }) + " ";
  }

  function loadMessages() {
    get(CFG.messagesUrl).then(function (d) {
      var list = d.messages, box = $("msgs"), newest = list.length ? list[list.length - 1].id : 0;
      if (newest === lastId) return;
      lastId = newest;
      box.innerHTML = list.length ? list.map(function (m) {
        return '<div class="msg-line' + (m.author === CFG.me ? " mine" : "") + '"><span class="msg-time">' + day(m.created_at) + "à " + m.time +
          "</span> <strong>" + esc(m.author) + "</strong> : " + esc(m.text) +
          (m.incident ? ' <a class="link small" href="/incidents/' + m.incident + '/">#' + m.incident + "</a>" : "") + "</div>";
      }).join("") : '<p class="muted">Aucun message. Le premier apparaîtra ici pour tous les opérateurs.</p>';
      box.scrollTop = box.scrollHeight;
    }).catch(function (e) { console.error(e); });
  }

  function loadJournal() {
    get(CFG.journalUrl + "?limit=8").then(function (d) {
      $("mini-journal").innerHTML = d.entries.length ? d.entries.map(function (e) {
        return '<li class="k-' + e.kind + '"><span class="msg-time">' + day(e.created_at) + e.time + "</span> <strong>" + esc(e.author) +
          "</strong> : " + esc(e.text) + "</li>";
      }).join("") : '<li class="muted">Aucun événement enregistré.</li>';
    }).catch(function (e) { console.error(e); });
  }

  function load() { loadMessages(); loadJournal(); }

  var form = $("msg-form");
  if (form) form.addEventListener("submit", function (e) {
    e.preventDefault();
    var input = $("msg-text"), btn = form.querySelector("button");
    btn.disabled = true;
    $("msg-error").textContent = "";
    fetch(CFG.messagesUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": window.CSRF },
      body: JSON.stringify({ text: input.value })
    })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || "Erreur"); }); })
      .then(function () { input.value = ""; load(); })
      .catch(function (err) { $("msg-error").textContent = "Message non envoyé : " + err.message; })
      .finally(function () { btn.disabled = false; input.focus(); });
  });

  document.addEventListener("smartsense:journal", loadJournal);
  load();
  setInterval(load, 5000);
})();

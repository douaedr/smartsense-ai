/* SmartSense AI — Incidents & opérateurs */
(function () {
  "use strict";

  var CFG = window.SMARTSENSE_INC;
  var shownIncidentId = null;   // pour ne pas effacer ce que l'opérateur est en train d'écrire
  var me = null;

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function csrf() { var el = document.querySelector("[name=csrfmiddlewaretoken]"); return el ? el.value : ""; }
  function dt(iso) { return iso ? new Date(iso).toLocaleString("fr-FR") : "—"; }
  function hm(iso) { return iso ? new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : ""; }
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

  /* ---------- Blocs opérateurs ---------- */
  function opBlock(op, inc) {
    var mine = me && me.id === op.id;
    var notified = op.notified_at ? '<span class="badge warn">Prévenu à ' + hm(op.notified_at) + "</span>"
                                  : '<span class="badge">Pas encore prévenu</span>';
    var acked = op.acknowledged ? '<span class="badge ok">✓ Accusé à ' + hm(op.acknowledged_at) + "</span>" : "";
    var body;
    if (mine) {
      body =
        '<label class="check"><input type="checkbox" id="my-ack"' + (op.acknowledged ? " checked" : "") + "> Accusé de réception</label>" +
        '<textarea id="my-comment" rows="3" placeholder="Commentaire opérateur…">' + esc(op.comment) + "</textarea>" +
        '<button class="btn" id="my-save">Valider mon commentaire</button>' +
        '<div class="small muted" id="my-msg"></div>';
    } else {
      body =
        '<div class="small">' + (op.acknowledged ? "✓ Accusé de réception" : "☐ Accusé de réception") + "</div>" +
        '<div class="comment-ro">' + (op.comment ? esc(op.comment) : '<span class="muted">Aucun commentaire</span>') + "</div>";
    }
    return '<div class="op-block' + (mine ? " mine" : "") + (op.acknowledged ? " acked" : "") + '">' +
      '<div class="op-head"><div><strong>' + esc(op.name) + "</strong>" + (mine ? ' <span class="badge type-ano">Vous</span>' : "") +
      '<div class="muted small">' + esc(op.role) + " · niveau " + op.level + "</div></div></div>" +
      '<div class="op-badges">' + notified + " " + acked + "</div>" + body + "</div>";
  }

  function renderOps(inc) {
    $("ops").innerHTML = inc.operators.length
      ? inc.operators.map(function (op) { return opBlock(op, inc); }).join("")
      : '<p class="muted">Aucun opérateur. Le responsable doit en créer depuis la page Opérateurs.</p>';
    var save = $("my-save");
    if (save) save.addEventListener("click", function () { saveAck(inc.id); });
  }

  function saveAck(incId) {
    var btn = $("my-save");
    btn.disabled = true;
    fetch(CFG.ackUrl.replace("ID", incId), {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
      body: JSON.stringify({ acknowledged: $("my-ack").checked, comment: $("my-comment").value })
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (!res.ok) { $("my-msg").textContent = res.d.error || "Erreur"; return; }
        shownIncidentId = null;   // forcer le réaffichage
        render({ incident: res.d.incident, me: me, levels: lastLevels });
        var m = $("my-msg"); if (m) m.textContent = "Enregistré ✓";
      })
      .catch(function () { $("my-msg").textContent = "Serveur injoignable."; })
      .finally(function () { var b = $("my-save"); if (b) b.disabled = false; });
  }

  /* ---------- Incident en cours ---------- */
  var lastLevels = null;

  function render(d) {
    setLive(true);
    me = d.me;
    lastLevels = d.levels;
    var inc = d.incident;

    // Niveaux sans opérateur
    var per = (d.levels || {}).operators_per_level || {};
    var missing = [1, 2, 3].filter(function (l) { return !per[l]; });
    $("levels-warning").hidden = missing.length === 0;
    $("levels-warning-text").textContent = "Aucun opérateur actif au(x) niveau(x) " + missing.join(", ") +
      ". Le responsable peut en ajouter depuis la page Opérateurs.";

    if (d.levels) {
      $("esc-l1").textContent = "alertes 1 à " + d.levels.n2;
      $("esc-l2").textContent = "alertes " + (d.levels.n2 + 1) + " à " + d.levels.n3;
      $("esc-l3").textContent = "à partir de " + (d.levels.n3 + 1);
    }

    var badge = document.getElementById("incident-badge");
    if (badge) badge.hidden = !inc;

    if (!inc) {
      $("inc-status").className = "badge ok"; $("inc-status").textContent = "Aucun incident";
      $("inc-none").hidden = false; $("inc-info").hidden = true; $("ops-card").hidden = true;
      shownIncidentId = null;
      return;
    }
    $("inc-status").className = "badge err"; $("inc-status").textContent = "Incident en cours";
    $("inc-none").hidden = true; $("inc-info").hidden = false; $("ops-card").hidden = false;
    $("inc-id").textContent = "#" + inc.id;
    $("inc-start").textContent = dt(inc.started_at);
    $("inc-duration").textContent = duration(inc.duration_seconds);
    $("inc-count").textContent = inc.alert_count;
    $("inc-temp").textContent = fmt(inc.temp_last) + " / " + fmt(inc.temp_max) + " °C";
    $("inc-ack").textContent = inc.acknowledged_by || "personne";
    document.querySelectorAll(".esc-step").forEach(function (s) {
      var lv = Number(s.getAttribute("data-level"));
      s.classList.toggle("done", lv <= inc.level);
    });

    // On ne réaffiche les blocs que si l'incident change (sinon on effacerait la saisie en cours)
    var typing = document.activeElement && document.activeElement.id === "my-comment";
    if (shownIncidentId !== inc.id || !typing) {
      var keep = $("my-comment") ? $("my-comment").value : null;
      var keepAck = $("my-ack") ? $("my-ack").checked : null;
      var same = shownIncidentId === inc.id;
      renderOps(inc);
      if (same && keep !== null && $("my-comment")) { $("my-comment").value = keep; $("my-ack").checked = keepAck; }
      shownIncidentId = inc.id;
    }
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
             duration(i.duration_seconds) + "</td><td>" + i.alert_count + "</td><td>" + fmt(i.temp_max) + " °C</td><td>" +
             (i.level || "—") + "</td><td>" + (acks || '<span class="muted">—</span>') + "</td></tr>";
    }).join("") : '<tr><td colspan="8" class="muted">Aucun incident archivé.</td></tr>';
  }

  function load() {
    fetch(CFG.currentUrl).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(render).catch(function (e) { console.error(e); setLive(false); });
    fetch(CFG.archiveUrl).then(function (r) { return r.json(); }).then(renderArchive).catch(function () {});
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

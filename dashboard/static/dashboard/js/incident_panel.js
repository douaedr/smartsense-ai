/* SmartSense AI — incident en cours et accusés de réception (Dashboard) */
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

  /* ---------- Blocs opérateurs ---------- */
  function opBlock(op, inc) {
    var mine = me && me.id === op.id;
    var notified = op.notified_at ? '<span class="badge warn">Prévenu à ' + hm(op.notified_at) + "</span>"
                                  : '<span class="badge">Pas encore prévenu</span>';
    var acked = op.acknowledged ? '<span class="badge ok">✓ Accusé à ' + hm(op.acknowledged_at) + "</span>" : "";
    var body;
    if (mine && !(op.acknowledged && op.comment)) {
      body =
        '<label class="check"><input type="checkbox" id="my-ack"' + (op.acknowledged ? " checked disabled" : "") + "> J'ai vu l'alerte (accusé de réception)</label>" +
        '<textarea id="my-comment" rows="3" maxlength="1000" placeholder="Votre commentaire (définitif une fois validé)…"></textarea>' +
        '<button class="btn" id="my-save">Valider</button>' +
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
      : '<p class="muted">Aucun opérateur actif : à créer dans /admin/.</p>';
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
        $("my-comment").value = "";
        $("my-comment").blur();
        render({ incident: res.d.incident, me: me, levels: lastLevels });
        document.dispatchEvent(new Event("smartsense:journal"));
        var m = $("my-msg"); if (m) m.textContent = "Enregistré ✓";
      })
      .catch(function () { $("my-msg").textContent = "Serveur injoignable."; })
      .finally(function () { var b = $("my-save"); if (b) b.disabled = false; });
  }

  /* ---------- Incident en cours ---------- */
  var lastLevels = null;

  function render(d) {
    me = d.me;
    lastLevels = d.levels;
    var inc = d.incident;

    // Niveaux sans opérateur
    var per = (d.levels || {}).operators_per_level || {};
    var missing = [1, 2, 3].filter(function (l) { return !per[l]; });
    $("levels-warning").hidden = missing.length === 0;
    $("levels-warning-text").textContent = "Aucun opérateur actif au(x) niveau(x) " + missing.join(", ") +
      ". L'administrateur peut en ajouter dans /admin/.";

    if (d.levels) {
      $("esc-l1").textContent = "mesures 1 à " + d.levels.n2;
      $("esc-l2").textContent = "mesures " + (d.levels.n2 + 1) + " à " + d.levels.n3;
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
    $("inc-temp").textContent = fmt(inc.temp_last) + " °C · " + fmt(inc.temp_min) + " / " + fmt(inc.temp_max) + " °C";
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
      if (same && keep !== null && $("my-comment")) { $("my-comment").value = keep; $("my-ack").checked = keepAck || $("my-ack").checked; }
      shownIncidentId = inc.id;
    }
  }

  function load() {
    fetch(CFG.currentUrl).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(render).catch(function (e) { console.error(e); });
  }

  load();
  setInterval(load, 5000);
})();

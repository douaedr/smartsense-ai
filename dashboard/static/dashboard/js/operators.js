/* SmartSense AI — gestion des comptes opérateurs (responsable) */
(function () {
  "use strict";

  var CFG = window.SMARTSENSE_OPS;
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function csrf() { var el = document.querySelector("[name=csrfmiddlewaretoken]"); return el ? el.value : ""; }

  function post(url, data) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
      body: JSON.stringify(data || {})
    }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }

  function errorsText(d) {
    if (d.errors) return Object.keys(d.errors).map(function (k) { return d.errors[k]; }).join(" ");
    return d.error || "Erreur";
  }

  function row(o) {
    var mine = o.id === CFG.meId;
    return "<tr>" +
      "<td><strong>" + esc(o.name) + "</strong>" + (mine ? ' <span class="badge type-ano">Vous</span>' : "") + "</td>" +
      "<td>" + esc(o.username || "—") + "</td>" +
      "<td>" + esc(o.role) + "</td>" +
      '<td><select data-act="level" data-id="' + o.id + '">' +
        [1, 2, 3].map(function (l) { return '<option value="' + l + '"' + (o.level === l ? " selected" : "") + ">" + l + "</option>"; }).join("") +
      "</select></td>" +
      '<td class="small">' + (o.email ? esc(o.email) : '<span class="muted">Gmail du projet</span>') + "<br>" +
        (o.telegram_chat_id ? "Telegram " + esc(o.telegram_chat_id) : '<span class="muted">Telegram du projet</span>') + "</td>" +
      "<td>" + (o.is_manager ? '<span class="badge type-ano">Responsable</span>' : '<span class="badge">Opérateur</span>') + "</td>" +
      "<td>" + (o.active ? '<span class="badge ok">Actif</span>' : '<span class="badge err">Désactivé</span>') + "</td>" +
      '<td class="small">' + (o.last_login ? new Date(o.last_login).toLocaleString("fr-FR") : '<span class="muted">jamais</span>') + "</td>" +
      '<td class="actions-cell">' +
        (mine ? '<span class="muted small">—</span>' :
          '<button class="btn ghost sm" data-act="toggle" data-id="' + o.id + '" data-active="' + o.active + '">' + (o.active ? "Désactiver" : "Activer") + "</button>" +
          '<button class="btn ghost sm" data-act="manager" data-id="' + o.id + '" data-manager="' + o.is_manager + '">' + (o.is_manager ? "Retirer droits" : "Donner droits") + "</button>" +
          '<button class="btn ghost sm" data-act="password" data-id="' + o.id + '">Mot de passe</button>' +
          '<button class="btn ghost sm danger" data-act="delete" data-id="' + o.id + '" data-name="' + esc(o.name) + '">Supprimer</button>') +
      "</td></tr>";
  }

  function load() {
    fetch(CFG.url).then(function (r) { return r.json(); }).then(function (d) {
      var list = d.operators || [];
      $("op-count").textContent = list.length + " compte(s)";
      $("op-body").innerHTML = list.length ? list.map(row).join("") : '<tr><td colspan="9" class="muted">Aucun opérateur.</td></tr>';
      var p = $("live-pill"); p.classList.add("ok"); $("live-text").textContent = "API connectée";
    }).catch(function () {
      var p = $("live-pill"); p.classList.add("err"); $("live-text").textContent = "Serveur injoignable";
    });
  }

  // Création
  $("op-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var f = e.target, data = {};
    ["name", "role", "level", "username", "password", "email", "telegram_chat_id"].forEach(function (k) { data[k] = f.elements[k].value; });
    data.is_manager = f.elements.is_manager.checked;
    $("op-errors").hidden = true; $("op-ok").textContent = "";
    post(CFG.url, data).then(function (res) {
      if (!res.ok) { $("op-errors").textContent = errorsText(res.d); $("op-errors").hidden = false; return; }
      $("op-ok").textContent = "Compte « " + res.d.operator.username + " » créé ✓ — communiquez-lui son identifiant et son mot de passe.";
      f.reset();
      load();
    });
  });

  // Actions sur la liste
  $("op-body").addEventListener("click", function (e) {
    var b = e.target.closest("button[data-act]");
    if (!b) return;
    var id = b.getAttribute("data-id"), act = b.getAttribute("data-act"), url = CFG.url + id + "/", req = null;

    if (act === "toggle") req = post(url, { active: b.getAttribute("data-active") !== "true" });
    if (act === "manager") req = post(url, { is_manager: b.getAttribute("data-manager") !== "true" });
    if (act === "password") {
      var pwd = window.prompt("Nouveau mot de passe (8 caractères minimum) :");
      if (!pwd) return;
      req = post(url, { password: pwd });
    }
    if (act === "delete") {
      if (!window.confirm("Supprimer le compte de " + b.getAttribute("data-name") + " ?")) return;
      req = post(url + "delete/");
    }
    if (req) req.then(function (res) { if (!res.ok) window.alert(errorsText(res.d)); load(); });
  });

  $("op-body").addEventListener("change", function (e) {
    var s = e.target.closest("select[data-act=level]");
    if (!s) return;
    post(CFG.url + s.getAttribute("data-id") + "/", { level: Number(s.value) })
      .then(function (res) { if (!res.ok) window.alert(errorsText(res.d)); load(); });
  });

  load();
})();

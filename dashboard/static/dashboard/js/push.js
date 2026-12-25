/* SmartSense AI — notifications du navigateur (Web Push) */
(function () {
  "use strict";

  var btn = document.getElementById("push-btn"), msg = document.getElementById("push-msg");
  if (!btn) return;
  var API = "/api/push/";

  function say(t) { msg.textContent = t || ""; }
  function label(on) { btn.textContent = on ? "🔔 Notifications activées" : "🔔 Activer les notifications"; btn.classList.toggle("on", on); }
  function post(data) {
    return fetch(API, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": window.CSRF }, body: JSON.stringify(data) })
      .then(function (r) { if (!r.ok) throw new Error("serveur : HTTP " + r.status); });
  }
  function key(b64) {
    var s = atob((b64 + "===".slice((b64.length + 3) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(s, function (c) { return c.charCodeAt(0); });
  }

  if (!window.isSecureContext || !("serviceWorker" in navigator) || !("PushManager" in window)) {
    btn.disabled = true;
    say(window.isSecureContext
      ? "Navigateur non compatible. Sur iPhone : Partager, puis « Sur l'écran d'accueil »."
      : "Il faut ouvrir le site en HTTPS ou sur http://localhost:8000.");
    return;
  }

  var ready = navigator.serviceWorker.register("/sw.js").then(function () { return navigator.serviceWorker.ready; });
  ready.then(function (reg) { return reg.pushManager.getSubscription(); })
    .then(function (sub) {
      label(!!sub);
      if (sub) return post({ subscription: sub });  // rattache ce navigateur au compte connecté
    })
    .catch(function (e) { say("Notifications indisponibles (" + e.message + ")."); });

  btn.addEventListener("click", function () {
    btn.disabled = true;
    say("");
    ready.then(function (reg) {
      return reg.pushManager.getSubscription().then(function (sub) {
        if (sub) {
          return post({ unsubscribe: sub.endpoint }).then(function () { return sub.unsubscribe(); }).then(function () { label(false); });
        }
        return Notification.requestPermission().then(function (p) {
          if (p !== "granted") throw new Error("autorisation refusée dans le navigateur");
          return fetch(API).then(function (r) { return r.json(); });
        }).then(function (d) {
          return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key(d.public_key) });
        }).then(function (s) { return post({ subscription: s }); }).then(function () { label(true); });
      });
    })
      .catch(function (e) { say("Échec : " + e.message + "."); })
      .finally(function () { btn.disabled = false; });
  });
})();

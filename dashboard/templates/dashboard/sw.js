{% load static %}/* Service worker : affiche les notifications même quand l'onglet est fermé. */
self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (e) { e.waitUntil(self.clients.claim()); });

self.addEventListener("push", function (e) {
  var d = {};
  try { d = e.data.json(); } catch (err) { d = { title: "SmartSense AI", body: e.data ? e.data.text() : "" }; }
  e.waitUntil(self.registration.showNotification(d.title || "SmartSense AI", {
    body: d.body, tag: d.tag, requireInteraction: !!d.critical, data: { url: d.url || "/" },
    icon: "{% static 'dashboard/img/icon-192.png' %}"
  }));
});

self.addEventListener("notificationclick", function (e) {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: "window" }).then(function (list) {
    for (var i = 0; i < list.length; i++) { if ("focus" in list[i]) return list[i].focus(); }
    return self.clients.openWindow(e.notification.data.url);
  }));
});

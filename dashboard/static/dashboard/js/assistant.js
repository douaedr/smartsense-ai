/* SmartSense AI — AI Assistant */
(function () {
  "use strict";

  var URL = (window.SMARTSENSE_ASSISTANT || {}).url || "/api/assistant/";
  var chat = document.getElementById("chat");
  var form = document.getElementById("chat-form");
  var input = document.getElementById("question");
  var sendBtn = document.getElementById("send");

  function csrf() {
    var el = document.querySelector("[name=csrfmiddlewaretoken]");
    return el ? el.value : "";
  }

  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  // Mise en forme minimale : **gras**, _italique_, retours à la ligne
  function format(text) {
    return esc(text)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|\s)_(.+?)_(?=\s|$)/g, '$1<em class="muted">$2</em>')
      .replace(/\n/g, "<br>");
  }

  function add(role, html) {
    var row = document.createElement("div");
    row.className = "msg " + role;
    row.innerHTML = (role === "bot" ? '<div class="avatar">AI</div>' : "") + '<div class="bubble">' + html + "</div>";
    chat.appendChild(row);
    chat.scrollTop = chat.scrollHeight;
    return row;
  }

  function ask(question) {
    question = question.trim();
    if (!question) return;
    add("user", esc(question));
    input.value = "";
    sendBtn.disabled = true;
    var typing = add("bot", '<span class="typing"><i></i><i></i><i></i></span>');

    fetch(URL, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
      body: JSON.stringify({ question: question })
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        typing.remove();
        add("bot", format(res.d.answer || res.d.error || "Réponse vide."));
        var pill = document.getElementById("live-pill");
        pill.classList.remove("err"); pill.classList.add("ok");
        document.getElementById("live-text").textContent = "API connectée";
      })
      .catch(function () {
        typing.remove();
        add("bot", "Impossible de contacter le serveur. Le serveur Django est-il lancé ?");
      })
      .finally(function () { sendBtn.disabled = false; input.focus(); });
  }

  form.addEventListener("submit", function (e) { e.preventDefault(); ask(input.value); });
  document.querySelectorAll(".sugg").forEach(function (b) {
    b.addEventListener("click", function () { ask(b.textContent); });
  });

  input.focus();
})();

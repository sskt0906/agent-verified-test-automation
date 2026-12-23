// 二重送信防止: 送信時にボタンを無効化する（04-technical-design.md 第6章）
document.querySelectorAll("form").forEach(function (form) {
  form.addEventListener("submit", function () {
    var button = form.querySelector("button[type=submit]");
    if (button) { button.disabled = true; }
  });
});

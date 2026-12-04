// Pagina de resultados: indexar ficheiros do GitHub por AJAX (sem recarregar a pagina).
(function () {
  var button = document.getElementById("gh-index");
  if (!button) return;
  var box = document.querySelector(".github");
  var status = document.getElementById("gh-status");
  var list = document.getElementById("gh-files");

  button.addEventListener("click", function () {
    button.disabled = true;
    status.textContent = "A pesquisar no GitHub...";
    list.textContent = "";
    var body = new URLSearchParams({ q: box.dataset.query });
    fetch("/api/github/index", { method: "POST", body: body })
      .then(function (r) { return r.json().then(function (data) { return { ok: r.ok, status: r.status, data: data }; }); })
      .then(function (res) {
        if (res.status === 401 && res.data.login_url) { window.location.href = res.data.login_url; return; }
        if (!res.ok) { status.textContent = res.data.error || "Erro."; return; }
        status.textContent = res.data.indexed + " ficheiro(s) enviado(s) para indexação.";
        res.data.files.forEach(function (f) {
          var li = document.createElement("li");
          var a = document.createElement("a");
          a.href = f.url; a.target = "_blank"; a.rel = "noopener";
          a.textContent = f.repo + "/" + f.path;      // textContent: nada do GitHub vira HTML
          li.appendChild(a); list.appendChild(li);
        });
      })
      .catch(function () { status.textContent = "Falha de rede."; })
      .finally(function () { button.disabled = false; });
  });
})();

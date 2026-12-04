// Pagina de resultados, tudo por AJAX (fetch) para a pagina nao recarregar:
//   1. analise do LLM, pedida assim que a pagina abre (o modelo pode demorar);
//   2. botao "Indexar 5 ficheiros do GitHub".
// O texto que vem do servidor (LLM, GitHub) e sempre inserido com textContent, nunca como HTML.
(function () {
  function post(url, params) {
    return fetch(url, { method: "POST", body: new URLSearchParams(params) })
      .then(function (r) { return r.json().then(function (data) { return { ok: r.ok, status: r.status, data: data }; }); });
  }

  // --- 1. analise ---------------------------------------------------------------------
  var box = document.getElementById("analysis");
  if (box) {
    var text = document.getElementById("analysis-text");
    post("/api/analysis", { q: box.dataset.query, page: box.dataset.page })
      .then(function (res) {
        if (!res.ok) { text.textContent = res.data.error || "Não foi possível gerar a análise."; return; }
        text.classList.remove("muted");
        text.textContent = res.data.analysis || res.data.message;
        if (res.data.model) {
          var small = document.createElement("div");
          small.className = "meta";
          small.textContent = "Gerado por " + res.data.model + " (" + res.data.provider + ")";
          box.appendChild(small);
        }
      })
      .catch(function () { text.textContent = "Falha de rede ao pedir a análise."; });
  }

  // --- 2. indexar ficheiros do GitHub ---------------------------------------------------
  var button = document.getElementById("gh-index");
  if (button) {
    var gh = document.querySelector(".github");
    var status = document.getElementById("gh-status");
    var list = document.getElementById("gh-files");
    button.addEventListener("click", function () {
      button.disabled = true;
      status.textContent = "A pesquisar no GitHub...";
      list.textContent = "";
      post("/api/github/index", { q: gh.dataset.query })
        .then(function (res) {
          if (res.status === 401 && res.data.login_url) { window.location.href = res.data.login_url; return; }
          if (!res.ok) { status.textContent = res.data.error || "Erro."; return; }
          status.textContent = res.data.indexed + " ficheiro(s) enviado(s) para indexação.";
          res.data.files.forEach(function (f) {
            var li = document.createElement("li");
            var a = document.createElement("a");
            a.href = f.url; a.target = "_blank"; a.rel = "noopener";
            a.textContent = f.repo + "/" + f.path;
            li.appendChild(a); list.appendChild(li);
          });
        })
        .catch(function () { status.textContent = "Falha de rede."; })
        .finally(function () { button.disabled = false; });
    });
  }
})();

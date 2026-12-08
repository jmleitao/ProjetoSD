(function () {
  var status = document.getElementById("stats-status");
  var topSearches = document.getElementById("top-searches");
  var noSearches = document.getElementById("no-searches");
  var barrels = document.getElementById("barrels");

  function showStats(data) {
    if (!data.online) {
      status.textContent = "Gateway indisponível. A tentar de novo...";
      return;
    }
    status.textContent = "Atualizado em tempo real.";

    topSearches.textContent = "";
    data.top_searches.forEach(function (search) {
      var li = document.createElement("li");
      li.textContent = search;
      topSearches.appendChild(li);
    });
    noSearches.style.display = data.top_searches.length ? "none" : "";

    barrels.textContent = "";
    data.barrels.forEach(function (b) {
      var row = barrels.insertRow();
      row.insertCell(0).textContent = b.name;
      row.insertCell(1).textContent = b.index_size;
      row.insertCell(2).textContent = b.avg_response_time.toFixed(2);
    });
    if (!data.barrels.length) {
      barrels.insertRow().insertCell(0).textContent = "Nenhum Barrel ativo.";
    }
  }

  function connect() {
    var protocol = window.location.protocol === "https:" ? "wss://" : "ws://";
    var socket = new WebSocket(protocol + window.location.host + "/ws/stats");

    socket.onmessage = function (event) {
      showStats(JSON.parse(event.data));
    };

    socket.onclose = function () {
      status.textContent = "Ligação ao servidor perdida. A tentar de novo...";
      setTimeout(connect, 5000);
    };
  }

  connect();
})();

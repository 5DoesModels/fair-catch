// Header search: players (every graded deal and free agent) and teams.
(function () {
  var input = document.getElementById("q"), list = document.getElementById("q-results");
  if (!input) return;
  var data = null, loading = false, sel = -1;
  function load() {
    if (data || loading) return;
    loading = true;
    fetch("/data/search.json").then(function (r) { return r.json(); }).then(function (d) { data = d; run(); })
      .catch(function () { loading = false; });  // a failed load can be retried on the next keystroke
  }
  function norm(s) { return s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/-/g, " ").replace(/[^a-z0-9 ]/g, "").replace(/ +/g, " "); }
  function run() {
    var q = norm(input.value.trim());
    if (!data || q.length < 2) { list.hidden = true; return; }
    var hits = [];
    for (var i = 0; i < data.length && hits.length < 10; i++) {
      var n = norm(data[i][0]);
      if (n.indexOf(q) === 0 || n.indexOf(" " + q) !== -1 || n.replace(/ /g, "").indexOf(q.replace(/ /g, "")) === 0) hits.push(data[i]);
    }
    list.textContent = "";
    hits.forEach(function (h) {
      var li = document.createElement("li"), a = document.createElement("a"), sm = document.createElement("span");
      a.href = h[2]; a.textContent = h[0];
      sm.className = "small"; sm.textContent = " " + h[1];
      a.appendChild(sm); li.appendChild(a); list.appendChild(li);
    });
    if (!hits.length) { var li = document.createElement("li"); li.className = "small"; li.textContent = "No matches"; list.appendChild(li); }
    sel = -1; list.hidden = false;
  }
  input.addEventListener("focus", function () { load(); if (data && input.value.trim().length >= 2) run(); });
  input.addEventListener("input", function () { load(); run(); });
  input.addEventListener("keydown", function (e) {
    var items = list.querySelectorAll("a");
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      sel = Math.max(0, Math.min(items.length - 1, sel + (e.key === "ArrowDown" ? 1 : -1)));
      items.forEach(function (a, i) { a.classList.toggle("on", i === sel); });
    } else if (e.key === "Enter") {
      var a = items[sel >= 0 ? sel : 0]; if (a) location.href = a.href;
    } else if (e.key === "Escape") { list.hidden = true; }
  });
  document.addEventListener("click", function (e) { if (!e.target.closest(".search")) list.hidden = true; });
})();

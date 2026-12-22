// Sortable, filterable position board.
(function () {
  var table = document.getElementById("board");
  if (!table) return;
  var tbody = table.tBodies[0];
  var rows = Array.prototype.slice.call(tbody.rows);
  var heads = table.tHead.rows[0].cells;
  var def = parseInt(table.getAttribute("data-default") || "6", 10);
  var state = { col: def, dir: -1 };

  function val(row, i, kind) {
    var cell = row.cells[i];
    var v = cell.getAttribute("data-v");
    if (v === null) v = cell.textContent.trim();
    return kind === "num" ? parseFloat(v) || 0 : v.toLowerCase();
  }
  function sort(i) {
    var kind = heads[i].getAttribute("data-sort");
    state.dir = state.col === i ? -state.dir : (kind === "num" ? -1 : 1);
    state.col = i;
    rows.sort(function (a, b) {
      var x = val(a, i, kind), y = val(b, i, kind);
      return x < y ? -state.dir : x > y ? state.dir : 0;
    });
    rows.forEach(function (r) { tbody.appendChild(r); });
    for (var j = 0; j < heads.length; j++) heads[j].classList.remove("sorted-asc", "sorted-desc");
    heads[i].classList.add(state.dir === 1 ? "sorted-asc" : "sorted-desc");
    for (j = 0; j < heads.length; j++) heads[j].removeAttribute("aria-sort");
    heads[i].setAttribute("aria-sort", state.dir === 1 ? "ascending" : "descending");
  }
  for (var i = 0; i < heads.length; i++) {
    if (heads[i].hasAttribute("data-sort")) {
      (function (i) {
        heads[i].tabIndex = 0;
        heads[i].addEventListener("click", function () { sort(i); });
        heads[i].addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sort(i); } });
      })(i);
    }
  }
  heads[def].classList.add("sorted-desc");
  heads[def].setAttribute("aria-sort", "descending");

  // Phones show the main columns. Start sorted by one of those, and let the
  // button bring back the rest.
  var phoneDef = table.getAttribute("data-phone-default");
  if (phoneDef && matchMedia("(max-width: 720px)").matches) { state.col = -1; sort(parseInt(phoneDef, 10)); }
  var btn = document.querySelector(".cols-btn");
  if (btn) btn.addEventListener("click", function () {
    var all = table.classList.toggle("all-cols");
    btn.setAttribute("aria-pressed", all ? "true" : "false");
  });

  // Filters: any <select data-filter="attr"> matches the row's data-attr
  var sels = Array.prototype.slice.call(document.querySelectorAll("select[data-filter]"));
  var fc = document.getElementById("f-count");
  function filter() {
    var n = 0;
    rows.forEach(function (r) {
      var ok = sels.every(function (s) { return !s.value || r.getAttribute("data-" + s.getAttribute("data-filter")) === s.value; });
      r.hidden = !ok; if (ok) n++;
    });
    if (fc) fc.textContent = n + " " + (table.getAttribute("data-noun") || "deals");
  }
  sels.forEach(function (s) { s.addEventListener("change", filter); });
  filter();
  // Coming back with the Back button, the browser refills the menus after this
  // script has run, so apply them again.
  addEventListener("pageshow", filter);
})();

// Glossary page: filter terms as you type, and flash the entry you jumped to.
(function () {
  var q = document.getElementById("gl-q"), none = document.getElementById("gl-none");
  if (!q) return;
  var items = Array.prototype.slice.call(document.querySelectorAll(".gl-item"));
  var groups = Array.prototype.slice.call(document.querySelectorAll(".gl-group"));
  q.addEventListener("input", function () {
    var v = q.value.trim().toLowerCase(), shown = 0;
    items.forEach(function (it) { var on = !v || it.textContent.toLowerCase().indexOf(v) !== -1; it.hidden = !on; if (on) shown++; });
    groups.forEach(function (g) { g.hidden = !g.querySelector(".gl-item:not([hidden])"); });
    none.hidden = shown > 0;
  });
  function flash() {
    var el = location.hash && document.getElementById(location.hash.slice(1));
    if (!el || !el.classList.contains("gl-item")) return;
    el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash");
  }
  addEventListener("hashchange", flash); flash();
})();

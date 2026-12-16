// Team page tabs. Without JavaScript every section shows in order.
(function () {
  var nav = document.querySelector("nav.tabs");
  var wrap = document.querySelector(".tabpanels");
  if (!nav || !wrap) return;
  var links = nav.querySelectorAll("a[data-tab]");
  var panels = wrap.querySelectorAll(".tabpanel");
  wrap.classList.add("js");
  function show(id, push) {
    var found = false;
    panels.forEach(function (p) { if (p.id === id) found = true; });
    if (!found) id = wrap.getAttribute("data-default");
    panels.forEach(function (p) {
      var on = p.id === id;
      p.hidden = !on;
      if (on) p.querySelectorAll(".reveal").forEach(function (r) { r.classList.add("in"); });
    });
    links.forEach(function (a) { a.setAttribute("aria-selected", a.getAttribute("data-tab") === id ? "true" : "false"); });
    if (push) history.replaceState(null, "", "#" + id);
  }
  nav.addEventListener("click", function (e) {
    var a = e.target.closest("a[data-tab]"); if (!a) return;
    e.preventDefault(); show(a.getAttribute("data-tab"), true);
  });
  document.addEventListener("click", function (e) {
    var a = e.target.closest("a[href^='#']"); if (!a || a.closest("nav.tabs")) return;
    var id = a.getAttribute("href").slice(1);
    if (wrap.querySelector(".tabpanel#" + CSS.escape(id))) { e.preventDefault(); show(id, true); nav.scrollIntoView({ behavior: "smooth" }); }
  });
  window.addEventListener("hashchange", function () { show(location.hash.slice(1), false); });
  show(location.hash.slice(1), false);
})();

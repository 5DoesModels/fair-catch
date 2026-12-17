// Tabs on team and player pages. Without JavaScript every section shows in order.
// Switching is instant: the new panel's charts, numbers and sections are shown
// right away (no scroll-in animation to wait for), with one quick fade, and a
// red bar slides under the chosen tab.
(function () {
  var nav = document.querySelector("nav.tabs");
  var wrap = document.querySelector(".tabpanels");
  if (!nav || !wrap) return;
  var root = document.documentElement;
  var links = Array.prototype.slice.call(nav.querySelectorAll("a[data-tab]"));
  var panels = Array.prototype.slice.call(wrap.querySelectorAll(".tabpanel"));
  var ids = {};
  panels.forEach(function (p) { ids[p.id] = p; });
  wrap.classList.add("js");
  var ink = document.createElement("i");
  ink.className = "tab-ink";
  ink.setAttribute("aria-hidden", "true");
  nav.appendChild(ink);
  var current = null;

  function moveInk(a, animate) {
    if (!a) return;
    if (!animate) ink.style.transition = "none";
    ink.style.width = a.offsetWidth + "px";
    ink.style.transform = "translate(" + a.offsetLeft + "px," + a.offsetTop + "px)";
    if (!animate) { void ink.offsetWidth; ink.style.transition = ""; }
  }

  function show(id, user) {
    if (!ids[id]) id = wrap.getAttribute("data-default");
    if (id === current) return;
    current = id;
    var p = ids[id];
    // Show this panel's content now: a tab switch shouldn't wait for scroll-in motion.
    if (user) p.querySelectorAll(".reveal, .chart, .stamps").forEach(function (r) { r.classList.add("in"); });
    panels.forEach(function (q) { q.hidden = q !== p; });
    if (user) {
      p.classList.remove("snap");
      void p.offsetWidth;
      p.classList.add("snap");
    }
    var on = null;
    links.forEach(function (a) {
      var sel = a.getAttribute("data-tab") === id;
      a.setAttribute("aria-selected", sel ? "true" : "false");
      a.tabIndex = sel ? 0 : -1;
      if (sel) on = a;
    });
    moveInk(on, user);
    if (user) {
      history.replaceState(null, "", "#" + id);
      // If the tab row has scrolled off the top, bring it back so the new panel starts in view.
      var top = nav.getBoundingClientRect().top;
      if (top < 0) {
        var hdr = document.getElementById("top");
        var off = (hdr ? hdr.offsetHeight : 0) + 8;
        scrollTo({ top: scrollY + top - off, behavior: root.classList.contains("calm") ? "auto" : "smooth" });
      }
    }
  }

  // Mouse: switch on press, not release, so it feels immediate. Touch and keyboard use click.
  nav.addEventListener("pointerdown", function (e) {
    if (e.pointerType !== "mouse" || e.button !== 0) return;
    var a = e.target.closest("a[data-tab]"); if (!a) return;
    show(a.getAttribute("data-tab"), true);
  });
  nav.addEventListener("click", function (e) {
    var a = e.target.closest("a[data-tab]"); if (!a) return;
    e.preventDefault(); show(a.getAttribute("data-tab"), true);
  });
  nav.addEventListener("keydown", function (e) {
    var i = links.indexOf(document.activeElement); if (i === -1) return;
    var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? links.length - 1 : null;
    if (j === null) return;
    e.preventDefault();
    var a = links[(j + links.length) % links.length];
    a.focus(); show(a.getAttribute("data-tab"), true);
  });
  // In-page links to a tab ("see the Offseason tab") open that tab.
  document.addEventListener("click", function (e) {
    var a = e.target.closest("a[href^='#']"); if (!a || a.closest("nav.tabs")) return;
    var id = a.getAttribute("href").slice(1);
    if (ids[id]) { e.preventDefault(); current = null; show(id, true); }
  });
  addEventListener("hashchange", function () { show(location.hash.slice(1), false); });
  addEventListener("resize", function () { moveInk(links.filter(function (a) { return a.getAttribute("aria-selected") === "true"; })[0], false); });
  show(location.hash.slice(1), false);
  // Fonts load after first paint and change tab widths.
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { show(current, false); moveInk(links.filter(function (a) { return a.getAttribute("aria-selected") === "true"; })[0], false); });
})();

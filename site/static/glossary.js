// Hover definitions: the first time a glossary term appears in a page's
// text, it gets a dotted underline. Hover, focus or tap it for a short
// definition and a link to the full glossary entry.
(function () {
  var main = document.getElementById("main"), pop = document.getElementById("gpop");
  if (!main || !pop || /^\/glossary\//.test(location.pathname)) return;
  var SKIP = "a,button,h1,h2,h3,h4,summary,label,select,option,script,style,svg,table,thead,th,code,kbd,.stamp,.chip,.kicker,.opinion,.terms,.tsv-nums,.legend,.g-term,.no-gloss,input,textarea,nav,figure";
  var MAX = 40;  // across the page; each term once per chapter, so it is there whichever chapter you open

  fetch("/data/glossary.json").then(function (r) { return r.json(); }).then(mark).catch(function () {});

  function esc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

  function mark(G) {
    var byWord = {}, acr = {}, words = [];
    G.forEach(function (g) { g.w.forEach(function (w) { byWord[w.toLowerCase()] = g; if (/^[A-Z]{2,}$/.test(w)) acr[w.toLowerCase()] = 1; words.push(w); }); });
    words.sort(function (a, b) { return b.length - a.length; });
    var re = new RegExp("(^|[^A-Za-z0-9-])(" + words.map(esc).join("|") + ")(?![A-Za-z0-9])", "i");
    var used = {}, n = 0, scopes = [], scopeOf = function (el) { var d = el.closest("details") || main, i = scopes.indexOf(d); if (i < 0) { scopes.push(d); i = scopes.length - 1; } return i; };
    var walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT, {
      acceptNode: function (node) {
        if (!node.nodeValue || node.nodeValue.length < 3) return NodeFilter.FILTER_REJECT;
        var p = node.parentElement;
        return p && !p.closest(SKIP) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      }
    });
    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (var i = 0; i < nodes.length && n < MAX; i++) {
      var node = nodes[i], guard = 0;
      while (node && n < MAX && guard++ < 6) {
        var m = re.exec(node.nodeValue);
        if (!m) break;
        var g = byWord[m[2].toLowerCase()];
        var start = m.index + m[1].length;
        var low = m[2].toLowerCase(), key = g && (scopeOf(node.parentElement) + ":" + g.id);
        if (!g || used[key] || (acr[low] && m[2] !== m[2].toUpperCase())) {
          // already explained on this page, or "war" the word rather than WAR: look further along
          var restNode = node.splitText(start + m[2].length);
          node = restNode; continue;
        }
        used[key] = 1; n++;
        var hit = node.splitText(start);
        var rest = hit.splitText(m[2].length);
        var b = document.createElement("button");
        b.type = "button"; b.className = "g-term"; b.dataset.g = g.id;
        b.setAttribute("aria-describedby", "gpop");
        b.textContent = hit.nodeValue;
        hit.parentNode.replaceChild(b, hit);
        node = rest;
      }
    }
    var defs = {};
    G.forEach(function (g) { defs[g.id] = g; });
    wire(defs);
  }

  function wire(defs) {
    var cur = null, t = null;
    function show(el) {
      var g = defs[el.dataset.g]; if (!g) return;
      clearTimeout(t);
      pop.textContent = "";
      var h = document.createElement("b"); h.textContent = g.t;
      var p = document.createElement("span"); p.textContent = g.d;
      var a = document.createElement("a"); a.href = "/glossary/#" + g.id; a.textContent = "Full entry in the glossary";
      pop.appendChild(h); pop.appendChild(p); pop.appendChild(a);
      pop.hidden = false;
      var r = el.getBoundingClientRect(), w = pop.offsetWidth, ht = pop.offsetHeight;
      pop.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + "px";
      pop.style.top = (r.top - ht - 10 < 8 ? r.bottom + 10 : r.top - ht - 10) + "px";
      pop.classList.remove("on"); void pop.offsetWidth; pop.classList.add("on");
      cur = el;
    }
    function hide() { t = setTimeout(function () { pop.classList.remove("on"); pop.hidden = true; cur = null; }, 120); }
    main.addEventListener("mouseover", function (e) { var el = e.target.closest(".g-term"); if (el) show(el); });
    main.addEventListener("mouseout", function (e) { if (e.target.closest(".g-term")) hide(); });
    pop.addEventListener("mouseenter", function () { clearTimeout(t); });
    pop.addEventListener("mouseleave", hide);
    main.addEventListener("focusin", function (e) { var el = e.target.closest(".g-term"); if (el) show(el); });
    main.addEventListener("focusout", function (e) { if (e.target.closest(".g-term") && !pop.contains(e.relatedTarget)) hide(); });
    main.addEventListener("click", function (e) {
      var el = e.target.closest(".g-term"); if (!el) return;
      e.preventDefault(); e.stopPropagation();
      if (cur === el && !pop.hidden) { hide(); } else show(el);
    });
    document.addEventListener("click", function (e) { if (cur && !pop.contains(e.target)) hide(); });
    addEventListener("keydown", function (e) { if (e.key === "Escape" && cur) { var c = cur; hide(); c.focus(); } });
    addEventListener("scroll", function () { if (cur) { pop.classList.remove("on"); pop.hidden = true; cur = null; } }, { passive: true });
  }
})();

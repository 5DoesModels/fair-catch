// Contract pages: chapters that open in place (all open in Analyst view),
// chapter links, and "Drag the price".
(function () {
  var root = document.documentElement;
  var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };
  var still = function () { return root.classList.contains("calm") || matchMedia("(prefers-reduced-motion: reduce)").matches; };

  // ---- chapters
  var chapters = $$("details.chapter, details#ch-comps, details#calculation");
  function setAll(open) { chapters.forEach(function (d) { d.open = open; }); }
  function openHash() {
    var id = location.hash.slice(1), el = id && document.getElementById(id);
    if (!el) return;
    var d = el.closest("details");
    if (d && !d.open) d.open = true;
  }
  document.addEventListener("fc-mode", function (e) { setAll(e.detail === "deep"); openHash(); });
  setAll(!root.classList.contains("fan"));
  openHash();
  addEventListener("hashchange", openHash);
  $$(".chap-nav a").forEach(function (a) {
    a.addEventListener("click", function (e) {
      var el = document.getElementById(a.getAttribute("href").slice(1));
      if (!el) return;
      e.preventDefault();
      el.open = true;
      history.replaceState(null, "", a.getAttribute("href"));
      el.scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "start" });
    });
  });

  // ---- drag the price (same money formula as pipeline/valuation.py grade())
  $$(".drag").forEach(function (box) {
    var c; try { c = JSON.parse(box.getAttribute("data-cfg")); } catch (e) { return; }
    var input = box.querySelector(".drag-range"), out = box.querySelector(".drag-apy"), vs = box.querySelector(".drag-vs");
    var stamps = box.querySelector(".drag-stamps"), reset = box.querySelector(".drag-reset");
    var clip = function (x) { return Math.max(0, Math.min(100, x)); };
    var letter = function (s) { for (var i = 0; i < c.letters.length; i++) if (s >= c.letters[i][0]) return c.letters[i][1]; return "F"; };
    var verdict = function (n) { for (var i = 0; i < c.verdicts.length; i++) if (n >= c.verdicts[i][0]) return c.verdicts[i][1]; return "BARGAIN"; };
    var fmt = function (m) { return m >= 1 ? "$" + m.toFixed(1) + "M" : "$" + Math.round(m * 1000) + "K"; };
    function tanh(x) { var e = Math.exp(2 * x); return (e - 1) / (e + 1); }
    var last = c.pg + c.tg + c.v;
    function grade(apy) {
      if (Math.abs(apy - c.apy) < 0.05) return [c.pg, c.tg, c.v];  // what was published
      var z = Math.log((apy / c.cap * 100) / c.mid) / c.spread;
      var money = 50 + 50 * tanh(z / 1.5);
      return [letter(clip(money + c.ps)), letter(clip(100 - money + c.ts)), verdict(money + 0.5 * (c.ps - c.ts))];
    }
    function stamp(side, g) {
      return '<div class="stamp ' + side + '"><span class="side">' + (side === "player" ? "Player" : "Team") + '</span><span class="grade">' + g + "</span></div>";
    }
    function draw() {
      var apy = parseFloat(input.value), g = grade(apy);
      out.textContent = fmt(apy) + " a year";
      var d = (apy / c.cap * 100 / c.mid - 1) * 100;
      vs.textContent = (Math.abs(d) < 0.5 ? "right at" : (d > 0 ? "+" : "\u2212") + Math.abs(d).toFixed(0) + "% vs") + " the fair middle (" + fmt(c.midm) + ")";
      input.style.setProperty("--fill", ((apy - c.min) / (c.max - c.min) * 100).toFixed(2) + "%");
      reset.hidden = Math.abs(apy - c.apy) < 0.05;
      var key = g.join("");
      if (key === last) return;
      last = key;
      stamps.innerHTML = stamp("player", g[0]) + stamp("team", g[1]) + '<div class="stamp verdict ' + (c.vclass[g[2]] || "") + '">' + g[2] + "</div>";
      if (!still()) $$(".stamp", stamps).forEach(function (s, i) { s.style.animationDelay = (i * 0.08) + "s"; s.classList.add("restamp"); });
    }
    input.addEventListener("input", draw);
    reset.addEventListener("click", function () { input.value = c.apy; draw(); input.focus(); });
    draw();
  });
})();

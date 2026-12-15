// Fair Catch deal builder. Same comp math as pipeline/valuation.py.
(function () {
  var D = null;
  var form = document.getElementById("builder");
  var out = document.getElementById("b-result");
  var nameIn = document.getElementById("b-player");
  var list = document.getElementById("b-suggest");
  var TYPE = { rookie_ext: "Rookie extension", free_agent: "Free agent", re_sign: "Re-sign / extension" };
  var POS = {};
  Array.prototype.forEach.call(document.getElementById("b-pos").options, function (o) { POS[o.value] = o.text; });

  fetch("/data/builder.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d;
    // /builder/?player=Name fills in that player and runs the builder
    var q = new URLSearchParams(location.search).get("player");
    if (q) {
      var p = D.players.filter(function (x) { return x[0].toLowerCase() === q.toLowerCase(); })[0];
      if (p) { pick(p); form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit")); }
    }
  });
  function pick(p) {
    nameIn.value = p[0];
    document.getElementById("b-pos").value = p[1];
    document.getElementById("b-age").value = p[2];
    document.getElementById("b-prod").value = Math.round(p[3]);
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function money(m) { return m >= 1 ? "$" + m.toFixed(1) + "M" : "$" + Math.round(m * 1000) + "K"; }

  function wquantile(v, w, qs) {
    var idx = v.map(function (_, i) { return i; }).sort(function (a, b) { return v[a] - v[b]; });
    var sv = idx.map(function (i) { return v[i]; }), sw = idx.map(function (i) { return w[i]; });
    var tot = sw.reduce(function (a, b) { return a + b; }, 0), cum = 0, cw = [];
    for (var i = 0; i < sw.length; i++) { cw.push((cum + sw[i] / 2) / tot); cum += sw[i]; }
    return qs.map(function (q) {
      if (q <= cw[0]) return sv[0];
      for (var i = 1; i < cw.length; i++) if (q <= cw[i]) {
        var t = (q - cw[i - 1]) / (cw[i] - cw[i - 1]); return sv[i - 1] + t * (sv[i] - sv[i - 1]);
      }
      return sv[sv.length - 1];
    });
  }

  function compute(t) {
    var P = D.params, g = D.growth[t.pos] || 0, comps = [];
    D.deals.forEach(function (d) {
      var pos = d[1], year = d[2];
      if (year > t.year || year <= t.year - P.COMP_YEARS) return;
      if (pos !== t.pos && pos !== P.SIBLINGS[t.pos]) return;
      var w = (pos === t.pos ? 1 : 0.5) *
        Math.exp(-0.5 * Math.pow((d[4] - t.age) / 2.5, 2)) *
        Math.exp(-0.5 * Math.pow((d[5] - t.prod) / P.PROD_BW, 2)) *
        (d[3] === t.type ? 1 : ((d[3] === "rookie_ext") !== (t.type === "rookie_ext") ? 0.15 : 0.4)) *
        Math.pow(P.RECENCY, t.year - year);
      if (w > 0.01) comps.push({ d: d, w: w });
    });
    if (comps.length < 5) return null;
    comps.sort(function (a, b) { return b.w - a.w; });
    var w = comps.map(function (c) { return c.w; });
    var x = comps.map(function (c) { return c.d[5]; });
    var ly = comps.map(function (c) { return Math.log(Math.max(c.d[6], 0.05)) + (t.year - c.d[2]) * Math.log(1 + g); });
    var sw = w.reduce(function (a, b) { return a + b; }, 0);
    var neff = sw * sw / w.reduce(function (a, b) { return a + b * b; }, 0);
    var slope = 0, xmin = Math.min.apply(null, x), xmax = Math.max.apply(null, x);
    if (neff >= 6 && xmax - xmin > 8) {
      var xm = 0, ym = 0;
      for (var i = 0; i < w.length; i++) { xm += w[i] * x[i]; ym += w[i] * ly[i]; }
      xm /= sw; ym /= sw;
      var num = 0, den = 0;
      for (i = 0; i < w.length; i++) { num += w[i] * (x[i] - xm) * (ly[i] - ym); den += w[i] * (x[i] - xm) * (x[i] - xm); }
      slope = Math.min(Math.max(num / den, 0), P.MAX_SLOPE);
    }
    var adj = ly.map(function (l, i) {
      var s = Math.min(Math.max(slope * (t.prod - x[i]), -P.MAX_SHIFT), P.MAX_SHIFT); return Math.exp(l + s);
    });
    var q = wquantile(adj, w, [0.25, 0.5, 0.75]), lo = q[0], mid = q[1], hi = q[2];
    var same = ly.filter(function (_, i) { return comps[i].d[1] === t.pos; });
    var ceiling = Math.exp(Math.max.apply(null, same.length ? same : ly));
    mid = Math.min(mid, ceiling); hi = Math.min(hi, ceiling * 1.05); lo = Math.min(lo, mid);
    return {
      comps: comps, adj: adj, lo: lo, mid: mid, hi: hi, n: comps.length,
      gtd: wquantile(comps.map(function (c) { return c.d[7]; }), w, [0.25, 0.5, 0.75]),
      yrs: wquantile(comps.map(function (c) { return c.d[8]; }), w, [0.25, 0.5, 0.75])
    };
  }

  function render(t, r) {
    if (!r) {
      out.innerHTML = '<p class="note">Fewer than 5 comparable deals. Try a nearby age or production level, or another kind of deal.</p>';
      return;
    }
    var m = function (p) { return money(p * t.cap / 100); };
    var rows = r.comps.slice(0, 12).map(function (c, i) {
      var d = c.d;
      return "<tr><td>" + esc(d[0]) + "</td><td>" + esc(d[9]) + "</td><td class='num'>" + d[2] + "</td><td>" + TYPE[d[3]] +
        "</td><td class='num'>" + d[4].toFixed(1) + "</td><td class='num'>" + d[5].toFixed(0) + "</td><td class='num'>" + money(d[10]) +
        "</td><td class='num'>" + d[6].toFixed(1) + "%</td><td class='num'>" + r.adj[i].toFixed(1) + "%</td><td><span class='weight' style='width:" +
        Math.round(60 * c.w / r.comps[0].w) + "px'></span></td></tr>";
    }).join("");
    out.innerHTML =
      "<h2>Fair deal" + (t.name ? " for " + esc(t.name) : "") + "</h2>" +
      "<p class='small'>" + esc(POS[t.pos]) + ", age " + t.age.toFixed(1) + ", production " + t.prod.toFixed(0) + ", " + TYPE[t.type].toLowerCase() + ", " + t.year + " league year.</p>" +
      "<div class='grid-2'><div><p class='kicker'>APY</p><p class='result-figure'>" + m(r.lo) + " &ndash; " + m(r.hi) + "</p>" +
      "<p>Middle: <span class='money'>" + m(r.mid) + "</span> (<span class='money'>" + r.mid.toFixed(1) + "%</span> of the cap)</p></div>" +
      "<div><p class='kicker'>Full guarantee at signing</p><p class='result-figure'>" + r.gtd[0].toFixed(0) + "% &ndash; " + r.gtd[2].toFixed(0) + "%</p>" +
      "<p>of total value. Length: <span class='money'>" + r.yrs[0].toFixed(0) + "&ndash;" + r.yrs[2].toFixed(0) + "</span> years.</p></div></div>" +
      "<h3>The comps behind it</h3><p class='small'>The 12 closest of " + r.n + " comparable deals. \"Adjusted\" moves each one to this production level and the " + t.year + " market.</p>" +
      "<div class='table-wrap'><table><thead><tr><th>Player</th><th>Team</th><th class='num'>Signed</th><th>Type</th><th class='num'>Age</th><th class='num'>Prod.</th><th class='num'>APY</th><th class='num'>% cap</th><th class='num'>Adjusted</th><th>Closeness</th></tr></thead><tbody>" +
      rows + "</tbody></table></div>";
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (!D) { out.innerHTML = "<p>Loading data, try again in a second.</p>"; return; }
    var t = {
      name: nameIn.value.trim(),
      pos: document.getElementById("b-pos").value,
      age: parseFloat(document.getElementById("b-age").value),
      prod: parseFloat(document.getElementById("b-prod").value),
      type: document.getElementById("b-type").value,
      year: parseInt(document.getElementById("b-year").value, 10),
      cap: parseFloat(document.getElementById("b-cap").value)
    };
    render(t, compute(t));
  });

  nameIn.addEventListener("input", function () {
    var q = nameIn.value.trim().toLowerCase();
    if (!D || q.length < 2) { list.hidden = true; return; }
    var hits = D.players.filter(function (p) { return p[0].toLowerCase().indexOf(q) !== -1; }).slice(0, 12);
    list.innerHTML = hits.map(function (p, i) {
      return "<li data-i='" + D.players.indexOf(p) + "'>" + esc(p[0]) + " <span class='small'>" + esc(p[1]) + ", age " + p[2] + ", production " + p[3].toFixed(0) + "</span></li>";
    }).join("");
    list.hidden = hits.length === 0;
  });
  list.addEventListener("click", function (e) {
    var li = e.target.closest("li"); if (!li) return;
    pick(D.players[parseInt(li.getAttribute("data-i"), 10)]);
    list.hidden = true;
  });
})();

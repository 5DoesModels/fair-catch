// Compare two graded deals side by side. Data: /data/deals.json
// row: [player, pos, team, year, apy, apy_pct, years, gtd_share, verdict, pgrade, tgrade, fair_mid, fair_lo, fair_hi, prod, age, url, type]
(function () {
  var D = null, picked = [null, null], out = document.getElementById("cmp-out");
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function money(m) { return m == null ? "–" : (m >= 1 ? "$" + m.toFixed(1) + "M" : "$" + Math.round(m * 1000) + "K"); }
  var VC = { "OVERPAID": "v-over", "PLAYER-FRIENDLY": "v-pf", "FAIR": "v-fair", "TEAM-FRIENDLY": "v-tf", "BARGAIN": "v-bar" };
  fetch("/data/deals.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d;
    var q = new URLSearchParams(location.search);
    ["a", "b"].forEach(function (k, i) {
      var u = q.get(k); if (!u) return;
      var hit = D.filter(function (r) { return r[16] === u; })[0];
      if (hit) { picked[i] = hit; document.getElementById("cmp-" + (i + 1)).value = label(hit); }
    });
    render();
  });
  function label(r) { return r[0] + ", " + r[3] + " " + r[2].split("/").pop(); }
  [1, 2].forEach(function (i) {
    var inp = document.getElementById("cmp-" + i), list = document.getElementById("cmp-" + i + "-list");
    inp.addEventListener("input", function () {
      var q = inp.value.trim().toLowerCase();
      if (!D || q.length < 2) { list.hidden = true; return; }
      var hits = D.filter(function (r) { return r[0].toLowerCase().indexOf(q) !== -1; }).slice(0, 15);
      list.innerHTML = hits.map(function (r) {
        return "<li data-u='" + esc(r[16]) + "'>" + esc(r[0]) + " <span class='small'>" + esc(r[1]) + ", " + r[3] + " " + esc(r[2].split("/").pop()) + ", " + money(r[4]) + "/yr</span></li>";
      }).join("");
      if (!hits.length) list.innerHTML = "<li class='small'>No graded deal for that name. Players on rookie or minimum deals aren't graded.</li>";
      list.hidden = false;
    });
    list.addEventListener("click", function (e) {
      var li = e.target.closest("li[data-u]"); if (!li) return;
      var r = D.filter(function (x) { return x[16] === li.getAttribute("data-u"); })[0];
      picked[i - 1] = r; inp.value = label(r); list.hidden = true; render();
    });
  });
  // close a suggestion list when clicking anywhere else
  document.addEventListener("click", function (e) {
    [1, 2].forEach(function (i) {
      var box = document.getElementById("cmp-" + i), list = document.getElementById("cmp-" + i + "-list");
      if (e.target !== box && !list.contains(e.target)) list.hidden = true;
    });
  });
  function bar(r) {
    // position of the actual deal inside its fair range, as a share of cap
    var lo = r[12], hi = r[13], v = r[5], a = Math.min(lo, v) * 0.8, b = Math.max(hi, v) * 1.15;
    var x = function (p) { return ((p - a) / (b - a) * 100).toFixed(1) + "%"; };
    return "<div class='cmp-bar'><span class='cmp-range' style='left:" + x(lo) + ";width:calc(" + x(hi) + " - " + x(lo) + ")'></span>" +
      "<span class='cmp-dot' style='left:" + x(v) + "' title='Signed: " + v.toFixed(1) + "% of cap'></span></div>";
  }
  function render() {
    if (!picked[0] && !picked[1]) { out.innerHTML = ""; return; }
    var rows = [
      ["Signed", function (r) { return r[3] + ", " + esc(r[2]) + " (" + esc(r[17]) + ")"; }],
      ["APY", function (r) { return "<span class='money'>" + money(r[4]) + "</span>"; }],
      ["Share of the cap", function (r) { return r[5].toFixed(1) + "%"; }],
      ["Years", function (r) { return r[6] == null ? "–" : r[6]; }],
      ["Guaranteed", function (r) { return r[7] == null ? "–" : r[7] + "% of total"; }],
      ["Age, production", function (r) { return (+r[15]).toFixed(1) + ", " + Math.round(r[14]); }],
      ["Fair range (cap share)", function (r) { return r[12].toFixed(1) + "–" + r[13].toFixed(1) + "%, middle " + r[11].toFixed(1) + "%"; }],
      ["vs fair middle", function (r) { var d = (r[5] / r[11] - 1) * 100; return (d >= 0 ? "+" : "") + d.toFixed(0) + "%"; }],
      ["Where it landed", function (r) { return bar(r); }],
      ["Verdict", function (r) { return "<span class='chip " + (VC[r[8]] || "") + "'>" + esc(r[8]) + "</span>"; }],
      ["Grade: player / team", function (r) { return esc(r[9]) + " / " + esc(r[10]); }],
      ["", function (r) { return "<a href='" + esc(r[16]) + "'>Full grade</a>"; }]
    ];
    var head = "<tr><th></th>" + picked.map(function (r) { return "<th>" + (r ? esc(r[0]) + " <span class='small'>" + esc(r[1]) + "</span>" : "Pick a deal") + "</th>"; }).join("") + "</tr>";
    var body = rows.map(function (row) {
      return "<tr><th scope='row'>" + row[0] + "</th>" + picked.map(function (r) { return "<td>" + (r ? row[1](r) : "") + "</td>"; }).join("") + "</tr>";
    }).join("");
    var share = picked[0] && picked[1] ? "<p class='small'>Link to this comparison: <a href='?a=" + encodeURIComponent(picked[0][16]) + "&b=" + encodeURIComponent(picked[1][16]) + "'>copy this link</a>.</p>" : "";
    out.innerHTML = "<div class='table-wrap'><table class='cmp'><thead>" + head + "</thead><tbody>" + body + "</tbody></table></div>" + share;
  }
})();

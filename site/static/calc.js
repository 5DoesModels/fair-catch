// Fair Catch contract calculators: rookie scale, tag vs long-term, restructure, incentive check.
(function () {
  var D = JSON.parse(document.getElementById("calc-data").textContent);
  var $ = function (id) { return document.getElementById(id); };
  var num = function (id) { var v = parseFloat($(id).value); return isNaN(v) ? 0 : v; };
  var m = function (v) { if (!isFinite(v)) return "&ndash;"; if (Math.abs(v) < 0.0005) return "$0"; var s = v < 0 ? "&minus;" : ""; v = Math.abs(v); return s + (v >= 1 ? "$" + v.toFixed(1) + "M" : "$" + Math.round(v * 1000) + "K"); };
  var cell = function (k, v, note) { return "<div><span>" + k + "</span><b class='money'>" + v + "</b><em>" + (note || "&nbsp;") + "</em></div>"; };
  function on(ids, fn) { ids.forEach(function (i) { $(i).addEventListener("input", fn); $(i).addEventListener("change", fn); }); fn(); }

  // Rookie scale
  on(["rk-pick"], function () {
    var n = Math.max(1, Math.min(D.rookie.value.length, Math.round(num("rk-pick")) || 1));
    var v = D.rookie.value[n - 1], g = D.rookie.gtd[n - 1];
    var rnd = n <= 32 ? "First round" : n <= 64 ? "Second round" : n <= 100 ? "Third round" : "Day 3";
    $("rk-out").innerHTML = cell("Four-year total", m(v), rnd) + cell("Per year", m(v / 4), "average") +
      cell("Guaranteed", m(g), Math.round(100 * g / v) + "% of the deal") +
      cell("Fifth-year option", n <= 32 ? "Yes" : "No", n <= 32 ? "team decides after year three" : "first round only");
  });

  // Tag vs long-term
  on(["tg-pos", "tg-prev", "tg-apy", "tg-gtd"], function () {
    var base = D.tags[$("tg-pos").value] || 0, prev = num("tg-prev");
    var t1 = Math.max(base, 1.2 * prev), t2 = 1.2 * t1, t3 = Math.max(1.44 * t2, D.tags.Quarterback || 0);  // CBA Art. 10: third tag is 144% of the second, or the QB tag
    var apy = num("tg-apy"), gtd = num("tg-gtd");
    var rows = [[1, t1, t1], [2, t2, t1 + t2], [3, t3, t1 + t2 + t3]].map(function (r) {
      var lt = apy * r[0], diff = r[2] - lt;
      return "<tr><td>" + r[0] + " year" + (r[0] > 1 ? "s" : "") + "</td><td class='num'>" + m(r[1]) + "</td><td class='num'>" + m(r[2]) +
        "</td><td class='num'>" + m(lt) + "</td><td class='num'>" + (diff >= 0 ? "+" : "&minus;") + m(Math.abs(diff)) + "</td></tr>";
    }).join("");
    var read = t1 > apy * 1.05 ? "One tag already costs more than a year of the long-term offer: for the team, the long deal is cheaper from the first year."
      : t1 + t2 > 2 * apy ? "One tag is cheaper than a year of the offer, but tagging twice costs more than two years of it. The tag buys one year of time, not two."
      : "Tagging stays cheaper than the offer for two years. The player gives up long-term security for it: compare the " + m(gtd) + " guarantee with one tag's " + m(t1) + ".";
    $("tg-out").innerHTML = "<div class='table-wrap'><table><thead><tr><th>Years</th><th class='num'>Tag that year</th><th class='num'>Tags so far</th>" +
      "<th class='num'>Long-term so far</th><th class='num'>Tag minus long-term</th></tr></thead><tbody>" + rows + "</tbody></table></div><p>" + read + "</p>";
  });

  // Restructure
  on(["rx-base", "rx-amt", "rx-yrs"], function () {
    var base = num("rx-base"), yrs = parseInt($("rx-yrs").value, 10);
    var amt = Math.max(0, Math.min(num("rx-amt"), base - D.minSalary));
    var per = amt / yrs, save = amt - per;
    var line = [];
    for (var i = 0; i < yrs; i++) line.push("<tr><td>Year " + (i + 1) + (i === 0 ? " (this year)" : "") + "</td><td class='num'>" +
      (i === 0 ? "&minus;" + m(save) : "+" + m(per)) + "</td><td class='num'>" + m(amt - per * (i + 1)) + "</td></tr>");
    $("rx-out").innerHTML = "<div class='facts'>" + cell("Converted", m(amt), amt < num("rx-amt") ? "capped to keep the minimum salary" : "paid now as a bonus") +
      cell("Cap saved this year", m(save), "spread over " + yrs + " year" + (yrs > 1 ? "s" : "")) +
      cell("Added each later year", yrs > 1 ? m(per) : "&ndash;", yrs > 1 ? "until the deal ends" : "one year left: no savings") + "</div>" +
      "<div class='table-wrap'><table><thead><tr><th>Year</th><th class='num'>Cap change</th><th class='num as-is'>Dead money if cut after this year</th></tr></thead><tbody>" +
      line.join("") + "</tbody></table></div>";
  });

  // Incentive check
  on(["in-last", "in-mark", "in-amt", "in-dir"], function () {
    var dir = parseInt($("in-dir").value, 10), hit = dir * (num("in-last") - num("in-mark")) >= 0, amt = num("in-amt");
    $("in-out").innerHTML = "<div class='facts'>" +
      cell("This incentive is", hit ? "Likely" : "Not likely", hit ? "he reached the mark last season" : "he fell short last season") +
      cell("Counts on this year's cap", hit ? m(amt) : "$0", hit ? "from day one" : "nothing now") +
      cell("If he earns it", hit ? "No change" : "+" + m(amt), hit ? "already counted" : "on next year's cap") +
      cell("If he misses", hit ? "&minus;" + m(amt) : "No change", hit ? "credit back next year" : "never counted") + "</div>" +
      "<p>" + (hit ? "A likely incentive costs cap space now, so it's a weaker lever for the team." : "A not-likely incentive costs no cap space now: a cheap way to bridge a price gap, paid only if he gets there.") + "</p>";
  });
})();

// Fair Catch matching, shared by the site search, the deal builder and compare.
// FC.find(entries, text, limit): entries are [name, label, ...], best known first.
// FC.suggest(input, list, options): a name box with suggestions and arrow keys.
var FC = (function () {
  // What people type -> the name on the site. Add a line here when a search comes up empty.
  var NICK = {
    // players
    "jsn": "Jaxon Smith-Njigba", "cmc": "Christian McCaffrey", "arsb": "Amon-Ra St. Brown", "sun god": "Amon-Ra St. Brown",
    "obj": "Odell Beckham Jr.", "mvs": "Marquez Valdes-Scantling", "cjgj": "Chauncey Gardner-Johnson Jr.", "cj gardner johnson": "Chauncey Gardner-Johnson Jr.", "btj": "Brian Thomas Jr.",
    "mhj": "Marvin Harrison Jr.", "ajb": "A.J. Brown", "cheetah": "Tyreek Hill", "scary terry": "Terry McLaurin",
    "hollywood brown": "Marquise Brown", "king henry": "Derrick Henry", "zeke": "Ezekiel Elliott", "gronk": "Rob Gronkowski",
    "big ben": "Ben Roethlisberger", "jimmy g": "Jimmy Garoppolo", "danny dimes": "Daniel Jones", "honey badger": "Tyrann Mathieu",
    "nuk": "DeAndre Hopkins", "tlaw": "Trevor Lawrence", "joe shiesty": "Joe Burrow", "deebo": "Deebo Samuel", "sauce": "Ahmad Gardner",
    // teams
    "niners": "San Francisco 49ers", "sf": "San Francisco 49ers", "kc": "Kansas City Chiefs", "philly": "Philadelphia Eagles",
    "bucs": "Tampa Bay Buccaneers", "tb": "Tampa Bay Buccaneers", "pats": "New England Patriots", "ne": "New England Patriots",
    "jags": "Jacksonville Jaguars", "jax": "Jacksonville Jaguars", "gb": "Green Bay Packers", "pack": "Green Bay Packers",
    "cards": "Arizona Cardinals", "commies": "Washington Commanders", "phins": "Miami Dolphins", "vikes": "Minnesota Vikings",
    "no": "New Orleans Saints", "lv": "Las Vegas Raiders", "nyg": "New York Giants", "nyj": "New York Jets", "lac": "Los Angeles Chargers",
    "lar": "Los Angeles Rams", "bolts": "Los Angeles Chargers", "indy": "Indianapolis Colts",
    // positions
    "qb": "Quarterbacks", "qbs": "Quarterbacks", "rb": "Running backs", "rbs": "Running backs", "halfback": "Running backs",
    "fb": "Fullbacks", "wr": "Wide receivers", "wrs": "Wide receivers", "wideout": "Wide receivers", "wideouts": "Wide receivers",
    "te": "Tight ends", "tes": "Tight ends", "lt": "Left tackles", "lg": "Left guards", "rg": "Right guards", "rt": "Right tackles",
    "dt": "Interior defensive linemen", "idl": "Interior defensive linemen", "nose tackle": "Interior defensive linemen",
    "defensive tackle": "Interior defensive linemen", "ed": "Edge rushers", "de": "Edge rushers", "edge": "Edge rushers",
    "defensive end": "Edge rushers", "pass rusher": "Edge rushers", "lb": "Linebackers", "lbs": "Linebackers",
    "cb": "Cornerbacks", "cbs": "Cornerbacks", "dbs": "Cornerbacks", "corner": "Cornerbacks", "ls": "Long snappers",
    // terms and pages
    "dead cap": "Dead money", "aav": "APY", "average annual value": "APY", "average per year": "APY", "a year": "APY",
    "cap number": "Cap hit", "cap charge": "Cap hit", "cap percentage": "Share of the cap", "cap percent": "Share of the cap",
    "comps": "Comparable deals (comps)", "gtd": "Guaranteed money", "guarantees": "Guaranteed money", "guarantee": "Guaranteed money",
    "post june 1": "June 1 release", "june 1st": "June 1 release", "out": "The team's way out", "potential out": "The team's way out",
    "fifth year option": "5th-year option", "fifth-year option": "5th-year option", "rfa": "Offer sheet", "restricted free agent": "Offer sheet",
    "ufa": "Free agent", "tagged": "Franchise tag", "wins above replacement": "WAR", "steal": "Verdict", "bargain": "Verdict",
    "overpaid": "Verdict", "calculator": "Contract calculators", "calc": "Contract calculators", "game": "Negotiation Game",
    "simulator": "Negotiation Game", "methodology": "How it works", "accuracy": "Track record"
  };
  // First names people swap. A shorter form that starts the longer one ("pat", "patrick") already matches as you type.
  var SAME = "mike michael|chris christopher christian|bob rob robert|bill will william|tom thomas|dan danny daniel|jim jimmy james|" +
    "tony anthony|steve steven stephen|jake jacob|ken kenny kenneth|andy drew andrew|jeff jeffrey|dave david|charlie chuck charles|" +
    "joe joey joseph|zach zack zac zachary|nick nicholas|matt matthew|josh joshua|pat patrick|rob robbie robert|alex alexander|" +
    "sam samuel|ben benjamin|jon jonathan jonathon|greg gregory|cam cameron|tim timothy|ed eddie edward|gabe gabriel";
  var same = {};
  SAME.split("|").forEach(function (g) {
    var names = g.split(" ");
    names.forEach(function (n) { same[n] = (same[n] || []).concat(names.filter(function (m) { return m !== n; })); });
  });

  function norm(s) {
    return String(s).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/-/g, " ").replace(/[^a-z0-9 ]/g, "").replace(/ +/g, " ").trim();
  }
  // Letters to change to turn a into b, counting two swapped letters as one. Stops caring past `max`.
  function gap(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return max + 1;
    var before = [], prev = [], row = [], i, j;
    for (j = 0; j <= b.length; j++) prev[j] = j;
    for (i = 1; i <= a.length; i++) {
      row = [i];
      for (j = 1; j <= b.length; j++) {
        row[j] = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], before[j - 2] + 1);
      }
      before = prev; prev = row;
    }
    return prev[b.length];
  }

  var nick = {};
  Object.keys(NICK).forEach(function (k) { nick[norm(k)] = norm(NICK[k]); });
  // The words typed, plus the same words with a nickname swapped for the full name.
  function readings(q) {
    var out = [q];
    Object.keys(nick).forEach(function (k) {
      if (q === k) out.push(nick[k]);
      else if (k.length > 2 && (" " + q + " ").indexOf(" " + k + " ") !== -1) out.push((" " + q + " ").replace(" " + k + " ", " " + nick[k] + " ").trim());
    });
    return out;
  }
  function starts(words, t) {
    return words.some(function (w) { return w.indexOf(t) === 0; }) ||
      (same[t] || []).some(function (s) { return words.indexOf(s) !== -1; });
  }
  function key(e) {
    // only a player's position, team and year count from the label ("QB \u00b7 Chiefs \u00b7 ...")
    var name = norm(e[0]), label = String(e[1] || "");
    return { name: name, tight: name.replace(/ /g, ""), words: name.split(" "),
      facts: label.indexOf("\u00b7") === -1 ? [] : norm(label.split("\u00b7").slice(0, 2).join(" ")).split(" ") };
  }
  var cache = typeof WeakMap === "function" ? new WeakMap() : null;
  function keys(entries) {
    var k = cache && cache.get(entries);
    if (!k) { k = entries.map(key); if (cache) cache.set(entries, k); }
    return k;
  }
  // 0 = the nickname or whole name, 0.5 = whole words of it, 1 = a name starts with it, 2 = every word starts a name,
  // 3 = inside a name, 4 = needs the position or team. null = no match.
  function score(k, qs) {
    var best = null;
    qs.forEach(function (q, n) {
      var s = null, ts = q.split(" ");
      if (k.name === q) s = 0;
      else if (ts.every(function (t) { return k.words.indexOf(t) !== -1; })) s = 0.5;
      else if (n === 0 && ((" " + k.name).indexOf(" " + q) !== -1 || k.tight.indexOf(q.replace(/ /g, "")) === 0)) s = 1;
      else if (n > 0 && k.name.indexOf(q) === 0) s = 1;
      else if (ts.every(function (t) { return starts(k.words, t); })) s = 2;
      else if (n === 0 && q.length >= 3 && k.name.indexOf(q) !== -1) s = 3;
      else if (k.facts.length && ts.every(function (t) { return starts(k.words, t) || k.facts.indexOf(t) !== -1; })) s = 4;
      if (s !== null && (best === null || s < best)) best = s;
    });
    return best;
  }
  function near(k, ts) {
    var sum = 0;
    for (var i = 0; i < ts.length; i++) {
      var t = ts[i], max = t.length < 4 ? 0 : t.length < 7 ? 1 : 2, best = 99;
      if (starts(k.words, t)) continue;
      if (!max) return null;
      k.words.forEach(function (w) {
        if (w.length < 3) return;
        var g = gap(t, w, max);
        if (w.length > t.length) g = Math.min(g, gap(t, w.slice(0, t.length), max));
        if (g <= max) best = Math.min(best, g + (w[0] === t[0] ? 0 : 0.5));
      });
      if (best === 99) return null;
      sum += best;
    }
    return sum;
  }
  // Returns the matching entries, best first. The array's `close` is true when only close spellings matched.
  function find(entries, text, limit) {
    var q = norm(text), out = [], ks = keys(entries);
    out.close = false;
    if (!q) return out;
    var qs = readings(q);
    ks.forEach(function (k, i) { var s = score(k, qs); if (s !== null) out.push([s, i]); });
    if (!out.length) {
      out.close = true;
      var ts = q.split(" ");
      ks.forEach(function (k, i) { var s = near(k, ts); if (s !== null) out.push([s, i]); });
    }
    var close = out.close;
    out = out.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; }).slice(0, limit || 14)
      .map(function (x) { var e = entries[x[1]].slice(); e.score = x[0]; e.at = x[1]; return e; });
    out.close = close;
    return out;
  }

  // options: entries() -> list, row(entry) -> html, pick(entry), none -> html shown when nothing matches
  function suggest(input, list, options) {
    var hits = [], sel = -1;
    list.setAttribute("role", "listbox");
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", list.id);
    input.setAttribute("aria-expanded", "false");
    function close() { list.hidden = true; hits = []; sel = -1; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); }
    function mark() {
      Array.prototype.forEach.call(list.children, function (li, i) {
        var on = i === sel;
        li.classList.toggle("active", on);
        if (hits.length) li.setAttribute("aria-selected", on ? "true" : "false");
        if (on) { input.setAttribute("aria-activedescendant", li.id); li.scrollIntoView({ block: "nearest" }); }
      });
    }
    function show() {
      var data = options.entries();
      if (!data || norm(input.value).length < 2) { close(); return; }
      hits = find(data, input.value, 12);
      sel = hits.length ? 0 : -1;
      list.innerHTML = hits.map(function (h, i) { return "<li role='option' id='" + list.id + "-" + i + "'>" + options.row(h) + "</li>"; }).join("") ||
        "<li class='small'>" + options.none + "</li>";
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      mark();
    }
    function choose(i) { var h = hits[i]; if (!h) return; close(); options.pick(options.entries()[h.at]); }
    input.addEventListener("input", show);
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (list.hidden) { show(); if (!list.hidden) e.preventDefault(); return; }
        e.preventDefault();
        if (hits.length) { sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + hits.length) % hits.length; mark(); }
      } else if (e.key === "Enter" && !list.hidden) { e.preventDefault(); choose(sel); }
      else if (e.key === "Escape" && !list.hidden) { e.preventDefault(); e.stopPropagation(); close(); }
    });
    input.addEventListener("blur", close);
    // keep the focus in the box while a name is clicked, so the blur above doesn't close the list first
    list.addEventListener("mousedown", function (e) { e.preventDefault(); });
    list.addEventListener("click", function (e) {
      var li = e.target.closest("li[role=option]");
      if (li) choose(Array.prototype.indexOf.call(list.children, li));
    });
  }
  return { find: find, suggest: suggest, norm: norm, nicknames: NICK };
})();

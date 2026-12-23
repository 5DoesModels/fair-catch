"""Check every deal photo against its page: run after a build.

    python tests/check_share_photo.py site/public

Each contract page carries the numbers for its "Save deal photo" image in a
data-share payload. This makes sure each one matches what the page prints:
grades, verdict, APY, years, the gap to fair, total value, guarantee, % of cap,
age, fair range, comp count and the three players most like him.
"""
import glob, html, json, re, sys
root = sys.argv[1]
bad = n = 0
for f in glob.glob(root + "/deals/*/index.html"):
    t = open(f).read()
    m = re.search(r"data-share='([^']*)'", t)
    if not m:
        continue
    n += 1
    c = json.loads(html.unescape(m.group(1)))
    U = html.unescape
    errs = []
    nums = re.findall(r'<div class="tsv-nums">\s*<div><b[^>]*>([^<]*)</b>.*?<div><b[^>]*>(\d+)</b>.*?<div><b>([^<]*)</b>', t, re.S)[0]
    if U(nums[0]) != c["apy"]: errs.append(("apy", nums[0], c["apy"]))
    if int(nums[1]) != c["yrs"]: errs.append(("yrs", nums[1], c["yrs"]))
    if U(nums[2]) != c["diff"]: errs.append(("diff", nums[2], c["diff"]))
    terms = dict(re.findall(r"<dt>([^<]*)</dt><dd>([^<]*)</dd>", t.split('<dl class="terms">')[1].split("</dl>")[0]))
    for k, key in [("Total value", "value"), (f"% of {c['capYear']} cap", "capPct"), ("Full guarantee at signing", "gtd"), ("Age at signing", "age")]:
        if U(terms[k]) != c[key]: errs.append((k, terms[k], c[key]))
    fr = re.search(r'put a fair price at <span class="money">([^<]*)</span> to <span class="money">([^<]*)</span>, with the middle at <span class="money">([^<]*)</span>', t)
    if (U(fr.group(1)), U(fr.group(2)), U(fr.group(3))) != (c["lo"], c["hi"], c["mid"]): errs.append(("fair", fr.groups(), c["lo"], c["hi"], c["mid"]))
    st = re.search(r'stamp player[^>]*><span class="side">Player</span><span class="grade">([^<]*)</span>.*?stamp team[^>]*><span class="side">Team</span><span class="grade">([^<]*)</span>.*?stamp verdict[^>]*>([^<]*)<', t, re.S)
    if (U(st.group(1)), U(st.group(2)), st.group(3)) != (c["pg"], c["tg"], c["v"]): errs.append(("stamps", st.groups()))
    nc = re.search(r"closest of (\d+) comparable deals", t)
    if int(nc.group(1)) != c["nComps"]: errs.append(("ncomps", nc.group(1), c["nComps"]))
    num, cell = r'<td class="num">([^<]*)</td>', r"<td>([^<]*)</td>"
    rows = re.findall(r"<tr><td>(?:<a [^>]*>)?([^<]*)(?:</a>)?</td>" + num * 4 + r"\s*" + num + cell + num, t.split('id="ch-similar"')[1].split("</table>")[0])[:3]
    want = [(U(p), U(team), int(y), U(apy), U(share)) for p, _, _, apy, _, share, team, y in rows]
    got = [(x["p"], x["t"], x["y"], x["apy"], x["pc"]) for x in c["comps"]]
    if not want or want != got: errs.append(("players like him", want, got))
    lo, mid, hi, act = c["r"]
    if not (lo <= mid <= hi): errs.append(("range order", c["r"]))
    if errs:
        bad += 1
        if bad <= 5: print(f, errs)
print(f"{n} deal photos checked, {bad} with a mismatch")
sys.exit(1 if bad or not n else 0)  # a mismatch, or no photos at all, stops the release

"""Render the static dashboard (docs/index.html), published via GitHub Pages."""
from __future__ import annotations

import datetime as dt
import html
import json
from zoneinfo import ZoneInfo

from .history import clv


def _line(home_margin):
    """Projected margin -> spread notation on the home team (home by 5 -> -5.0)."""
    return None if home_margin is None else round(-home_margin, 1)


# KenPom "ConfShort" abbreviations -> full conference names (summary.txt home-dog section).
CONF_NAMES = {
    "ACC": "ACC", "A10": "Atlantic 10", "AE": "America East", "Amer": "American",
    "ASun": "ASUN", "B10": "Big Ten", "B12": "Big 12", "BE": "Big East",
    "BSky": "Big Sky", "BSth": "Big South", "BW": "Big West", "CAA": "CAA",
    "CUSA": "Conference USA", "Horz": "Horizon", "Ivy": "Ivy League",
    "MAAC": "MAAC", "MC": "MAAC", "MAC": "MAC", "MEAC": "MEAC",
    "MVC": "Missouri Valley", "MWC": "Mountain West", "NEC": "NEC",
    "OVC": "Ohio Valley", "Pat": "Patriot League", "SB": "Sun Belt",
    "SC": "Southern (SoCon)", "SEC": "SEC", "Slnd": "Southland", "Sum": "Summit League",
    "SWAC": "SWAC", "WAC": "WAC", "WCC": "West Coast",
    "PL": "Patriot League", "P12": "Pac-12", "UAC": "United Athletic", "ASUN": "ASUN",
}


def conf_name(short):
    """Full conference name for a KenPom ConfShort; unknown codes are returned as-is."""
    return CONF_NAMES.get(short, short)


def _r(x, n=1):
    return None if x is None else round(x, n)


def render(rows: list[dict], picks: list[dict], cfg: dict, now: dt.datetime, notes: list[str]) -> str:
    tz = ZoneInfo(cfg["display"]["timezone"])
    games = []
    for r in rows:
        se, te = r.get("spread_edge") or {}, r.get("total_edge") or {}
        games.append({
            "time": r["start"].astimezone(tz).strftime("%a %-I:%M %p"),
            "away": r["torvik_away"], "home": r["torvik_home"], "neutral": r["neutral"],
            "spread": r["spread"], "total": r["total"], "books": r["books"],
            "tv_spread": _line(r["torvik_margin"]), "kp_spread": _line(r["kp_margin"]),
            "bl_spread": _line(r["blend_margin"]),
            "tv_total": _r(r["torvik_total"]), "kp_total": _r(r["kp_total"]), "bl_total": _r(r["blend_total"]),
            "s_edge": _r(se.get("blend")), "t_edge": _r(te.get("blend")),
            "s_flag": r["spread_flag"], "t_flag": r["total_flag"], "s_star": r.get("spread_star", False),
            "tv_edge": _r(se.get("torvik")), "kp_edge": _r(se.get("kp")),
            "s_side": r.get("spread_side"), "t_side": r.get("total_side"),
            "kp_src": r.get("kp_source"),
            "pod": r.get("podcast"),
            "best": {k: r[k] for k in ("best_home", "best_away", "best_over", "best_under")},
        })
    plist = []
    markets = cfg["thresholds"].get("markets", ["spread", "total"])
    picks = [p for p in picks if p["market"] in markets]  # e.g. hide old totals once totals are turned off
    for p in picks:
        plist.append({**p, "clv": clv(p)})
    graded = [p for p in picks if p["status"] in ("win", "loss", "push")]
    w = sum(p["status"] == "win" for p in graded)
    l = sum(p["status"] == "loss" for p in graded)
    pu = sum(p["status"] == "push" for p in graded)
    units = sum(float(p["units"]) for p in graded) if graded else 0.0
    clvs = [clv(p) for p in graded if clv(p) is not None]
    kp_src = sorted({r.get("kp_source") for r in rows if r.get("kp_source")})
    summary = {
        "updated": now.astimezone(tz).strftime("%b %-d, %Y %-I:%M %p ET"),
        "today_plays": sum(g["s_flag"] + g["t_flag"] for g in games),
        "games": len(games),
        "record": f"{w}-{l}" + (f"-{pu}" if pu else ""),
        "win_pct": None if w + l == 0 else round(100 * w / (w + l), 1),
        "units": round(units, 2),
        "avg_clv": None if not clvs else round(sum(clvs) / len(clvs), 2),
        "kp_source": ", ".join(kp_src) if kp_src else "unavailable",
        "thresholds": cfg["thresholds"],
    }
    payload = json.dumps({"games": games, "picks": plist, "summary": summary, "notes": notes}, default=str)
    title = html.escape(cfg["display"]["title"])
    return TEMPLATE.replace("__TITLE__", title).replace("__DATA__", payload.replace("</", "<\\/"))


def bold(text: str) -> str:
    """Unicode bold letters/digits, so team names show bold in any email app (plain-text emails can't use HTML bold)."""
    out = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr(0x1D400 + ord(ch) - ord("A")))
        elif "a" <= ch <= "z":
            out.append(chr(0x1D41A + ord(ch) - ord("a")))
        elif "0" <= ch <= "9":
            out.append(chr(0x1D7CE + ord(ch) - ord("0")))
        else:
            out.append(ch)
    return "".join(out)


def text_summary(rows: list[dict], picks: list[dict], cfg: dict, now: dt.datetime, notes: list[str]) -> str:
    """Phone-friendly plain-text version of the dashboard for the morning email (docs/summary.txt).
    Short lines, one block per game; the team to bet (per the models) is in bold."""
    tz = ZoneInfo(cfg["display"]["timezone"])
    th = cfg["thresholds"]
    star_edge = th.get("star_edge", 5.0)
    min_edge = th["min_single_model_edge"]
    sp = lambda x: "—" if x is None else ("PK" if round(x * 2) == 0 else f"{round(x * 2) / 2:+.1f}".replace(".0", ""))  # market lines
    pr = lambda p: f"{p:+d}" if isinstance(p, int) else str(p)  # American price, e.g. +100 / -110
    mp = lambda x: "—" if x is None else f"{x:+.1f}"  # model lines keep one decimal
    tip = lambda r: r["start"].astimezone(tz).strftime("%a %-I:%M %p")
    ml = lambda x: "—" if x is None else f"{x:+d}"
    rule = "─" * 24

    def side_vals(r, side):
        k = 1 if side == "home" else -1
        f = lambda m: None if m is None else k * -m  # home margin -> line from that side
        return (k * r["spread"] if r["spread"] is not None else None), f(r["torvik_margin"]), f(r["kp_margin"])

    def opp(r, side):
        other = r["torvik_home"] if side == "away" else r["torvik_away"]
        if r.get("neutral"):
            return f"vs {other} (neutral)"
        return f"at {other}" if side == "away" else f"vs {other} (home)"

    plays = [r for r in rows if r.get("spread_flag")]
    agree = lambda r: bool(r.get("podcast")) and r["podcast"]["side"] == r["spread_side"]
    top = sorted([r for r in plays if agree(r)], key=lambda r: (r["podcast"]["category"] != "3/3 lock", r["start"]))
    rest = sorted([r for r in plays if not agree(r)], key=lambda r: (not r.get("spread_star"), r["start"]))
    pods = [r for r in rows if r.get("podcast")]
    dogs = sorted([r for r in rows if r.get("conf_home") and r.get("conf_home") == r.get("conf_away")
                   and not r.get("neutral") and r.get("spread") is not None and r["spread"] > 0], key=lambda r: r["start"])
    nc_dogs = sorted([r for r in rows if not r.get("neutral") and r.get("spread") is not None and r["spread"] > 0
                      and r not in dogs], key=lambda r: r["start"])

    out = [f"🏀 CBB SCREENER · {now.astimezone(tz).strftime('%a %b %-d')}",
           f"{len(plays)} plays · {len(top)} with podcast lock · {len(dogs)} conf home dogs · {len(nc_dogs)} non-conf home dogs",
           "Dashboard: https://wheehawk.github.io/CBB_Mispricing/", ""]

    def play_block(r):
        side = r["spread_side"]
        team = r["torvik_home"] if side == "home" else r["torvik_away"]
        mkt, tv, kp = side_vals(r, side)
        e = r["spread_edge"]
        best = r.get("best_" + side)
        pod = r.get("podcast")
        lines = [f"{'★ ' if r.get('spread_star') else ''}{bold(team)} {sp(mkt)}",
                 f"   {opp(r, side)} · {tip(r)}"]
        if best:
            lines.append(f"   Best {sp(best[0])} ({pr(best[1])}) {best[2]}")
        lines.append(f"   Torvik {mp(tv)} (edge {abs(e['torvik']):.1f})")
        lines.append(f"   KenPom {mp(kp)} (edge {abs(e['kp']):.1f})")
        if pod:
            lines.append(f"   🎙 Podcast {'AGREES' if pod['side'] == side else 'OPPOSES'}: {pod['category']} {pod['team']}")
        return lines + [""]

    if top:
        out += [rule, "🔥 TOP PLAYS — models + podcast lock", rule]
        for r in top:
            out += play_block(r)
    out += [rule, f"📊 {'OTHER ' if top else ''}PLAYS ({len(rest)})", f"Both models {min_edge:g}+ off · ★ = both {star_edge:g}+", rule]
    for r in rest:
        out += play_block(r)
    if not plays:
        out += ["No plays clear the thresholds.", ""]

    if pods:
        order = {"3/3 lock": 0, "2/3 lock": 1, "2/2 agree": 2}
        pods.sort(key=lambda r: (order.get(r["podcast"]["category"], 9), r["start"]))
        out += [rule, f"🎙 PODCAST LOCKS ({len(pods)})", rule]
        for r in pods:
            pod = r["podcast"]
            mkt, _, _ = side_vals(r, pod["side"])
            e = r.get("spread_edge") or {}
            if r.get("spread_flag"):
                view = "✅ models agree" if r["spread_side"] == pod["side"] else "❌ models on other side"
            elif e.get("torvik") is not None and e.get("kp") is not None:
                lean = lambda x: (x > 0) == (pod["side"] == "home")
                view = f"models: Torvik {'+' if lean(e['torvik']) else '-'}{abs(e['torvik']):.1f}, KenPom {'+' if lean(e['kp']) else '-'}{abs(e['kp']):.1f}"
            else:
                view = "models: n/a"
            out += [f"{pod['category']}: {pod['team']} {sp(mkt)}", f"   {tip(r)} · {view}", ""]

    out += [rule, f"🏠 CONF GAMES, HOME UNDERDOG ({len(dogs)})", rule]
    for r in dogs:
        out += [f"{r['torvik_away']} at {r['torvik_home']} ({conf_name(r['conf_home'])})",
                f"   {tip(r)} · {r['torvik_home']} {sp(r['spread'])}",
                f"   ML: {r['torvik_away']} {ml(r.get('ml_away'))} / {r['torvik_home']} {ml(r.get('ml_home'))}", ""]
    if not dogs:
        out += ["None on today's slate.", ""]

    out += [rule, f"🏠 NON-CONF HOME UNDERDOG ({len(nc_dogs)})", rule]
    for r in nc_dogs:
        ca, ch = r.get("conf_away"), r.get("conf_home")
        confs = f" ({conf_name(ca)} at {conf_name(ch)})" if ca and ch else ""
        out += [f"{r['torvik_away']} at {r['torvik_home']}{confs}",
                f"   {tip(r)} · {r['torvik_home']} {sp(r['spread'])}",
                f"   ML: {r['torvik_away']} {ml(r.get('ml_away'))} / {r['torvik_home']} {ml(r.get('ml_home'))}", ""]
    if not nc_dogs:
        out += ["None on today's slate.", ""]

    graded = [p for p in picks if p["status"] in ("win", "loss", "push") and p["market"] in th.get("markets", ["spread"])]
    w = sum(p["status"] == "win" for p in graded); l = sum(p["status"] == "loss" for p in graded)
    units = sum(float(p["units"]) for p in graded) if graded else 0.0
    yday = (now.astimezone(tz).date() - dt.timedelta(days=1)).isoformat()
    yd = [p for p in graded if p["game_date"] == yday]
    out += [rule, "📈 RESULTS", rule, f"Season: {w}-{l} · {units:+.2f}u"]

    def rec(ps):
        pw = sum(p["status"] == "win" for p in ps); pl = sum(p["status"] == "loss" for p in ps)
        pp = sum(p["status"] == "push" for p in ps)
        pct = f" ({100 * pw / (pw + pl):.0f}%)" if pw + pl else ""
        return f"{pw}-{pl}" + (f"-{pp}" if pp else "") + pct + f" · {sum(float(p['units']) for p in ps):+.2f}u"

    since = str(cfg["display"].get("results_since", "2026-11-15"))
    sd = dt.date.fromisoformat(since).strftime("%-m/%-d/%Y")
    recent = [p for p in graded if p["game_date"] >= since]
    # GAS games = model plays the podcast also locked on the same side (podcast tag without "vs ").
    gsince = str(cfg["display"].get("gas_since", "2026-11-17"))  # first GAS email
    gsd = dt.date.fromisoformat(gsince).strftime("%-m/%-d/%Y")
    gas_ps = [p for p in graded if p["game_date"] >= gsince and p.get("podcast") and not p["podcast"].startswith("vs ")]
    out.append(f"Since {sd}: {rec(recent)}")
    out.append(f"GAS games since {gsd}: {rec(gas_ps)}")
    for cat in ("3/3 lock", "2/2 agree", "2/3 lock"):  # GAS split by podcast agreement
        cps = [p for p in gas_ps if p["podcast"] == cat]
        if cps:
            out.append(f"   {cat}: {rec(cps)}")
    if yd:
        yw = sum(p["status"] == "win" for p in yd); yl = sum(p["status"] == "loss" for p in yd)
        out.append(f"Yesterday: {yw}-{yl} · {sum(float(p['units']) for p in yd):+.2f}u")
        icon = {"win": "✅", "loss": "❌", "push": "➖"}
        for p in yd:
            out.append(f"{icon[p['status']]} {p['pick_label']} ({p.get('final_away', '')}-{p.get('final_home', '')})"
                       + (f" · 🎙 {p['podcast']}" if p.get("podcast") else ""))
    out.append("")
    if notes:
        out += ["Notes:"] + [f"• {n}" for n in notes]
    return "\n".join(out) + "\n"


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
:root{
  --bg:#f6f5f1; --panel:#ffffff; --ink:#16181d; --muted:#666b75; --line:#e3e1da;
  --accent:#d9480f; --accent-soft:#fff0e8; --good:#2b8a3e; --good-soft:#e9f7ec;
  --bad:#c92a2a; --bad-soft:#fdecec; --chip:#efeee9;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --bg:#111317; --panel:#1a1d23; --ink:#eceae4; --muted:#9aa0aa; --line:#2b2f37;
    --accent:#ff7a3d; --accent-soft:#2c1c13; --good:#51cf66; --good-soft:#15291a;
    --bad:#ff6b6b; --bad-soft:#2e1617; --chip:#23272e;
  }
}
:root[data-theme="dark"]{
  --bg:#111317; --panel:#1a1d23; --ink:#eceae4; --muted:#9aa0aa; --line:#2b2f37;
  --accent:#ff7a3d; --accent-soft:#2c1c13; --good:#51cf66; --good-soft:#15291a;
  --bad:#ff6b6b; --bad-soft:#2e1617; --chip:#23272e;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 "IBM Plex Sans",system-ui,sans-serif}
.wrap{max-width:1240px;margin:0 auto;padding:28px 16px 60px}
header{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:12px;border-bottom:3px solid var(--ink);padding-bottom:14px}
h1{font-size:28px;letter-spacing:-.02em;margin:0;font-weight:700}
h1 span{color:var(--accent)}
.meta{color:var(--muted);font-size:13px;text-align:right}
.mono,td.n,.tile b{font-family:"IBM Plex Mono",ui-monospace,monospace}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:20px 0}
.tile{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px}
.tile small{display:block;color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.06em}
.tile b{font-size:24px;font-weight:600}
.pos{color:var(--good)} .neg{color:var(--bad)}
nav{display:flex;gap:6px;margin:8px 0 12px;flex-wrap:wrap}
nav button{font:inherit;font-weight:500;border:1px solid var(--line);background:var(--panel);color:var(--ink);padding:7px 14px;border-radius:999px;cursor:pointer}
nav button[aria-selected="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
section{display:none} section.on{display:block}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:9px 8px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
th{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);font-weight:600;background:var(--panel);position:sticky;top:0}
td.n,th.n{text-align:right}
td.pod{white-space:nowrap;font-size:13px}
tr:last-child td{border-bottom:0}
.flag{background:var(--accent-soft);color:var(--accent);font-weight:600}
.pick{font-weight:600}
td.star,th.star{text-align:center} td.star{color:var(--accent);font-weight:700;font-size:18px;line-height:1}
.chip{display:inline-block;background:var(--chip);border-radius:4px;padding:1px 6px;font-size:11px;color:var(--muted);margin-left:6px}
.st-win{color:var(--good);font-weight:600} .st-loss{color:var(--bad);font-weight:600} .st-open{color:var(--muted)}
.empty{padding:28px;text-align:center;color:var(--muted)}
.notes{margin-top:16px;font-size:13px;color:var(--muted)}
.notes li{margin:2px 0}
.filter{display:flex;gap:10px;align-items:center;margin-bottom:10px;font-size:14px;color:var(--muted)}
.filter #q{font:inherit;padding:6px 10px;border:1px solid var(--line);border-radius:6px;background:var(--panel);color:var(--ink);min-width:200px}
footer{margin-top:28px;font-size:12px;color:var(--muted);border-top:1px solid var(--line);padding-top:12px}
@media (max-width:640px){ h1{font-size:22px} .meta{text-align:left} }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>CBB <span>Mispricing</span> Screener</h1>
    <div class="meta" id="meta"></div>
  </header>
  <div class="tiles" id="tiles"></div>
  <nav role="tablist">
    <button role="tab" aria-selected="true" data-t="plays">Today's plays</button>
    <button role="tab" aria-selected="false" data-t="all">All games</button>
    <button role="tab" aria-selected="false" data-t="results">Results</button>
  </nav>
  <section id="plays" class="on"><div class="card" id="playsT"></div></section>
  <section id="all">
    <div class="filter"><input id="q" placeholder="Filter by team…" aria-label="Filter by team"><label><input type="checkbox" id="fo"> Flagged only</label></div>
    <div class="card" id="allT"></div>
  </section>
  <section id="results"><div class="card" id="resT"></div></section>
  <ul class="notes" id="notes"></ul>
  <footer>
    Model lines are shown like the market: on the home team (−5.5 = home favored). Edges = points each model disagrees with the consensus (median) line; a play needs both models at 3+ on the same side.
    A play is locked at the line when first flagged and graded at −110 from Torvik final scores. CLV = points the line moved toward the pick before tip-off.
    For information only, not betting advice.
  </footer>
</div>
<script>
const D = __DATA__;
const S = D.summary;
const f = (x, d=1) => x === null || x === undefined ? "—" : (+x).toFixed(d);
const sp = x => { if (x === null || x === undefined || isNaN(x)) return "—"; const r = Math.round(x * 10) / 10;
  return (r > 0 ? "+" : r < 0 ? "−" : "") + Math.abs(r).toFixed(1).replace(/\.0$/, ""); };
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const best = (b, tot) => b ? `${tot ? f(b[0]) : sp(b[0])} (${b[1] > 0 ? "+" : ""}${b[1]}) <span class="chip">${esc(b[2])}</span>` : "—";

document.getElementById("meta").innerHTML =
  `Updated ${esc(S.updated)}<br>KenPom source: ${esc(S.kp_source)} · Rule: both models ${S.thresholds.min_single_model_edge}+ pts on the same side · * = both ${S.thresholds.star_edge ?? 5}+`;

const tile = (k, v, cls="") => `<div class="tile"><small>${k}</small><b class="${cls}">${v}</b></div>`;
document.getElementById("tiles").innerHTML =
  tile("Plays today", S.today_plays) + tile("Games screened", S.games) + tile("Season record", S.record) +
  tile("Win %", S.win_pct === null ? "—" : S.win_pct + "%") +
  tile("Units", (S.units > 0 ? "+" : "") + S.units.toFixed(2), S.units > 0 ? "pos" : S.units < 0 ? "neg" : "") +
  tile("Avg CLV (pts)", S.avg_clv === null ? "—" : sp(S.avg_clv), S.avg_clv >= 0.05 ? "pos" : S.avg_clv <= -0.05 ? "neg" : "");

const matchup = g => `${esc(g.away)} ${g.neutral ? "vs" : "at"} ${esc(g.home)}${g.neutral ? '<span class="chip">neutral</span>' : ""}`;

// Podcast column: category + team; on a model play, ✓ = same side, ✗ = podcast took the other side.
const podCell = (pod, side) => {
  if (!pod) return `<td class="pod">—</td>`;
  const mark = side ? (pod.side === side ? '<span class="pos">✓</span> ' : '<span class="neg">✗</span> ') : "";
  const hosts = pod.hosts && pod.hosts.length ? ` title="${esc(pod.hosts.join(", "))}${pod.line ? " · " + esc(pod.line) : ""}"` : "";
  return `<td class="pod"${hosts}>${mark}<b>${esc(pod.category)}</b> ${esc(pod.team)}</td>`;
};

// Today's plays
const plays = [];
for (const g of D.games) {
  if (g.s_flag) {
    // Show every number from the picked team's side (Louisville −2 next to market −2, not +2).
    const home = g.s_side === "home", k = home ? 1 : -1, side = x => x === null ? null : k * x;
    plays.push({g, market: "Spread", pick: `${home ? g.home : g.away} ${sp(side(g.spread))}`, mkt: sp(side(g.spread)),
      tv: sp(side(g.tv_spread)), kp: sp(side(g.kp_spread)), edge: Math.abs(g.s_edge), star: g.s_star,
      tve: Math.abs(g.tv_edge), kpe: Math.abs(g.kp_edge), best: best(home ? g.best.best_home : g.best.best_away)});
  }
}
plays.sort((a, b) => (b.star - a.star) || (Math.min(b.tve, b.kpe) - Math.min(a.tve, a.kpe)));
const starCell = s => `<td class="star">${s ? "*" : ""}</td>`;
document.getElementById("playsT").innerHTML = plays.length ? `<table><thead><tr>
  <th>Tip</th><th>Game</th><th>Play</th><th class="star">${S.thresholds.star_edge ?? 5}+ both</th>
  <th class="n">Market</th><th class="n">Torvik line</th><th class="n">Torvik edge</th><th class="n">KenPom line</th><th class="n">KenPom edge</th><th>Podcast</th><th>Best available</th></tr></thead><tbody>` +
  plays.map(p => `<tr><td>${esc(p.g.time)}</td><td>${matchup(p.g)}</td>
  <td class="pick">${esc(p.pick)}</td>${starCell(p.star)}
  <td class="n">${p.mkt}</td><td class="n">${p.tv}</td><td class="n flag">${f(p.tve)}</td><td class="n">${p.kp}</td><td class="n flag">${f(p.kpe)}</td>${podCell(p.g.pod, p.g.s_side)}<td class="mono">${p.best}</td></tr>`).join("") +
  "</tbody></table>" : `<div class="empty">No plays clear the thresholds right now${D.games.length ? "" : " — no upcoming games with lines"}.</div>`;

// All games
const MIN = S.thresholds.min_single_model_edge;
function renderAll() {
  const q = document.getElementById("q").value.toLowerCase(), fo = document.getElementById("fo").checked;
  const gs = D.games.filter(g => (!q || (g.home + " " + g.away).toLowerCase().includes(q)) && (!fo || g.s_flag));
  document.getElementById("allT").innerHTML = gs.length ? `<table><thead><tr><th>Tip</th><th>Game</th>
    <th class="n">Spread (home)</th><th class="n">Torvik line</th><th class="n">Torvik edge</th>
    <th class="n">KenPom line</th><th class="n">KenPom edge</th><th>Model side</th><th class="star">${S.thresholds.star_edge ?? 5}+ both</th><th>Podcast</th><th class="n">Books</th></tr></thead><tbody>` +
    gs.map(g => {
      // Edge cells: points each model disagrees with the market; highlighted when 3+.
      const hit = e => e !== null && Math.abs(e) >= MIN ? "flag" : "";
      const sideOf = e => e === null ? "—" : e > 0 ? esc(g.home) : esc(g.away);
      const agree = g.tv_edge !== null && g.kp_edge !== null && (g.tv_edge > 0) === (g.kp_edge > 0);
      return `<tr><td>${esc(g.time)}</td><td>${matchup(g)}</td>
      <td class="n">${sp(g.spread)}</td><td class="n">${sp(g.tv_spread)}</td>
      <td class="n ${hit(g.tv_edge)}">${g.tv_edge === null ? "—" : f(Math.abs(g.tv_edge))}</td>
      <td class="n">${sp(g.kp_spread)}</td>
      <td class="n ${hit(g.kp_edge)}">${g.kp_edge === null ? "—" : f(Math.abs(g.kp_edge))}</td>
      <td>${agree ? sideOf(g.tv_edge) : g.tv_edge === null || g.kp_edge === null ? "—" : "split"}</td>
      ${starCell(g.s_star)}${podCell(g.pod, agree ? (g.tv_edge > 0 ? "home" : "away") : null)}<td class="n">${g.books}</td></tr>`; }).join("") +
    "</tbody></table>" : `<div class="empty">No games to show.</div>`;
}
document.getElementById("q").addEventListener("input", renderAll);
document.getElementById("fo").addEventListener("change", renderAll);
renderAll();

// Results
const ml = (p, v) => v === "" || v === undefined || v === null ? "—" : p.market === "spread" ? sp(+v) : f(+v);
const ps = [...D.picks].sort((a, b) => (b.start_utc || "").localeCompare(a.start_utc || ""));
document.getElementById("resT").innerHTML = ps.length ? `<table><thead><tr><th>Date</th><th>Game</th><th>Play</th><th class="star">${S.thresholds.star_edge ?? 5}+ both</th>
  <th class="n">Line</th><th class="n">Torvik line</th><th class="n">Torvik edge</th><th class="n">KenPom line</th><th class="n">KenPom edge</th><th class="n">Last line</th><th>Podcast</th><th class="n">CLV</th><th>Final</th><th>Result</th><th class="n">Units</th></tr></thead><tbody>` +
  ps.map(p => `<tr><td>${esc((p.game_date || "").slice(5).replace("-", "/"))}</td><td>${esc(p.torvik_away || p.away)} at ${esc(p.torvik_home || p.home)}</td><td class="pick">${esc(p.pick_label)}</td>${starCell(p.both_5plus === "*")}
  <td class="n">${ml(p, p.line)}</td><td class="n">${ml(p, p.torvik_line)}</td><td class="n">${p.torvik_edge === "" ? "—" : f(Math.abs(p.torvik_edge))}</td>
  <td class="n">${ml(p, p.kp_line)}</td><td class="n">${p.kp_edge === "" ? "—" : f(Math.abs(p.kp_edge))}</td><td class="n">${p.market === "spread" ? sp(+p.last_line) : f(p.last_line)}</td>
  <td class="pod">${p.podcast ? (p.podcast.startsWith("vs ") ? '<span class="neg">✗</span> ' + esc(p.podcast.slice(3)) : '<span class="pos">✓</span> ' + esc(p.podcast)) : "—"}</td>
  <td class="n ${p.clv > 0 ? "pos" : p.clv < 0 ? "neg" : ""}">${p.clv === null ? "—" : sp(p.clv)}</td>
  <td class="mono">${p.final_away !== "" && p.final_away !== undefined ? esc(p.final_away) + "–" + esc(p.final_home) : "—"}</td>
  <td class="st-${esc(p.status)}">${esc(p.status)}</td><td class="n">${p.units === "" ? "—" : f(p.units, 2)}</td></tr>`).join("") +
  "</tbody></table>" : `<div class="empty">No plays logged yet. Results appear here once flagged games finish.</div>`;

document.getElementById("notes").innerHTML = D.notes.map(n => `<li>${esc(n)}</li>`).join("");

document.querySelectorAll("nav button").forEach(b => b.addEventListener("click", () => {
  document.querySelectorAll("nav button").forEach(x => x.setAttribute("aria-selected", x === b));
  document.querySelectorAll("section").forEach(s => s.classList.toggle("on", s.id === b.dataset.t));
}));
</script>
</body>
</html>
"""

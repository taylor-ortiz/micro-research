"""Build the study 03 post figures as static HTML (study 02 style), then render PNGs.

    uv run python posts/make_figures.py      # from 03-memory-autopsy; reads data/runs/main
"""

import json
import re
import statistics
import sys
from collections import Counter
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build import autopsy, trips  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "runs" / "main"
OUT = ROOT / "posts"
IMG = OUT / "images"
IMG.mkdir(parents=True, exist_ok=True)

T = {t["trip_id"]: t for t in trips.load("main")}
R = [json.loads(p.read_text()) for p in RUNS.glob("t*__r*.json")]
EXPORT = json.loads((RUNS / "visual_export.json").read_text())

INK, INK2, GRID, AXIS = "#191919", "#73716a", "#e8e6dc", "#bdbdbd"
ORANGE, TERRA, SLATE, WGREY = "#E8A04D", "#D97757", "#6A8CAF", "#D6D3C8"
NAMES = {"log": "Save everything", "mem0": "Mem0 (paper design)", "mem0_real": "Mem0 library 2.2",
         "memgpt": "MemGPT-style", "memtool": "Memory tool", "long_context": "Every chat in full"}

CSS = """
.viz-root{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;background:#FAF9F5;
 color:#191919;width:800px;padding:20px 20px 16px;box-sizing:border-box}
.frame{background:#E8E6DC;padding:16px;border-radius:2px}
.card{background:#FAF9F5;border-radius:10px;padding:22px 24px 18px}
.ctitle{font-size:14px;color:#3d3d3a;font-weight:500;text-align:center;margin:0 0 12px}
.legend{display:flex;flex-wrap:wrap;justify-content:center;gap:8px 18px;font-size:12px;color:#55534c;margin-bottom:10px}
.legend span{display:inline-flex;align-items:center;gap:7px}
.note{font-size:11.5px;color:#73716a;margin-top:10px;line-height:1.45}
.figcap{display:flex;gap:22px;align-items:baseline;margin-top:12px;font-size:13.5px;color:#3d3d3a}
.figcap .no{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;letter-spacing:.08em;color:#73716a;white-space:nowrap}
body{margin:0;background:#FAF9F5}
"""
FIG_NO = [0]


def page(title, sub, body, note, legend=""):
    """Anthropic-style plate: beige frame, ivory card, chart title inside, FIGURE N + caption outside."""
    inner = (f'<p class="ctitle">{escape(sub)}</p>' if sub else "") + legend + body + (f'<p class="note">{note}</p>' if note else "")
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title>'
            f'<style>{CSS}</style></head><body><div class="viz-root" id="root"><div class="frame"><div class="card">{inner}</div></div>'
            f'<div class="figcap"><span class="no">FIGURE {FIG_NO[0]}</span><span>{escape(title)}</span></div></div></body></html>')


def swatch(color, label, kind="square", dash=None):
    if kind == "line":
        d = f' stroke-dasharray="{dash}"' if dash else ""
        mark = f'<svg width="22" height="12"><line x1="1" y1="6" x2="21" y2="6" stroke="{color}" stroke-width="2.5"{d}/></svg>'
    else:
        mark = f'<svg width="12" height="12"><rect width="12" height="12" rx="2" fill="{color}"/></svg>'
    return f"<span>{mark}{escape(label)}</span>"


def t(x, y, s, size=12, fill=INK2, anchor="start", weight=400):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{escape(str(s))}</text>')


# ---------- figure 1: where the loss happened ----------
HAND = {(h["trip"], h["setup"], h["rep"], h["key"]): h["my_label"]
        for h in json.loads((RUNS / "hand_check.json").read_text()) if h["kind"] == "never_captured"}
STOP = set("every restaurant plan include hotel must have option that with whose kitchen heavy activity least "
           "type free keep cost night allergy the one is on of in no at be day lunch dinner morning afternoon".split())
FLAG = re.compile(r"conflict|unverified|unconfirmed|confirm|secondhand|second-hand|relayed|verify|flag", re.I)


def never_captured_kind(d, f):
    """Hand-check label where it exists; otherwise a keyword check of the snapshot after the
    chat it was said in (agrees with the hand-check on 22 of 24)."""
    k = (d["trip_id"], d["setup"], d["rep"], f["key"])
    if k in HAND:
        return {"never_captured": "never", "stored_but_distrusted": "untrusted", "stored_weakly": "notused"}[HAND[k]], True
    c = T[d["trip_id"]]["constraints"][f["cid"]]
    ws = [w.lower() for w in re.findall(r"[A-Za-z$0-9]{3,}", c["text"]) if w.lower() not in STOP]
    snap = d["snapshot_texts"][f["said_in"] - 1]
    lines = [ln for ln in re.split(r"\n|(?<=[.;])\s", snap) if sum(w in ln.lower() for w in ws) >= max(1, min(2, len(ws)))]
    if not lines:
        return "never", False
    return ("untrusted" if any(FLAG.search(ln) for ln in lines) else "notused"), False


STEPS = [("notfound", "Not found", SLATE), ("notused", "Not used", ORANGE),
         ("never", "Never saved", WGREY), ("erased", "Erased", "#8C887C")]
GROUP = {"never": "never", "erased": "erased", "untrusted": "notused", "notused": "notused", "notfound": "notfound"}
MAP = {"not_retrieved": "notfound", "not_applied": "notused", "lost_later": "erased"}


HATCH = ('<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
         f'<rect width="6" height="6" fill="#FBEBD4"/><line x1="0" y1="0" x2="0" y2="6" stroke="{ORANGE}" stroke-width="2"/></pattern></defs>')


def fig1():
    rows, auto = [], Counter()
    for s in ["log", "mem0_real", "memtool", "memgpt", "mem0"]:
        rs = [d for d in R if d["setup"] == s]
        live = sum(sum(1 for it in autopsy.items_at(T[d["trip_id"]], T[d["trip_id"]]["length"]) if not it["retracted"]) for d in rs)
        c = Counter()
        for d in rs:
            for f in d["first_failures"]:
                if f["step"] == "never_captured":
                    k, checked = never_captured_kind(d, f)
                    if not checked:
                        auto[s] += 1
                else:
                    k = MAP[f["step"]]
                c[GROUP[k]] += 1
        rows.append((s, len(rs), live, c))
    W, rowh, left, right = 680, 50, 160, 60
    H = len(rows) * rowh + 50
    scale = (W - left - right) / 14.0
    out = [f'<svg width="{W}" height="{H}" role="img" aria-label="Missed requirements per 100 by where each was lost">']
    for v in range(0, 15, 2):
        x = left + v * scale
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="4" y2="{H-42}" stroke="{GRID}"/>')
        out.append(t(x, H - 26, v, 11, anchor="middle"))
    for i, (s, n, live, c) in enumerate(rows):
        y = 8 + i * rowh
        out.append(t(left - 12, y + 19, NAMES[s], 13, INK, "end", 500))
        out.append(t(left - 12, y + 34, f"{n} runs", 11, INK2, "end"))
        x = left
        for k, _, col in STEPS:
            if c[k]:
                w = c[k] / live * 100 * scale
                out.append(f'<rect x="{x:.1f}" y="{y+6}" width="{max(w-2,1):.1f}" height="26" rx="2" fill="{col}"><title>{c[k]} lost</title></rect>')
                if w > 14:
                    out.append(t(x + w / 2 - 1, y + 23, c[k], 11, "#fff" if col in (SLATE, "#8C887C") else INK, "middle", 600))
                x += w
        total = sum(c.values())
        out.append(t(x + 8, y + 23, f"{total / live * 100:.1f}", 13, INK, "start", 600))
    out.append(t(left + 7 * scale, H - 4, "missed per 100 requirements", 11, anchor="middle"))
    out.append("</svg>")
    legend = '<div class="legend">' + "".join(swatch(col, lab) for _, lab, col in STEPS) + "</div>"
    note = ("Numbers on bars are counts, each at the first step where the requirement was lost. 15 trips, 2 runs each (Mem0 library: "
            f"12 trips, 1 run). {sum(auto.values())} cases not covered by the hand-check were labeled automatically.")
    html = page("Most losses were not found or not used. Very few were erased.",
                "Where each missed requirement was lost", "".join(out), escape(note), legend)
    return html, auto


def fig2():
    rb = EXPORT["recall_by_chat"]
    series = [("long_context", "#A3A08F", "2 4", 1.8), ("memgpt", SLATE, None, 2.2), ("memtool", "#8A9A5B", None, 2.2),
              ("mem0", TERRA, None, 2.2), ("mem0_real", TERRA, "5 4", 1.8), ("log", ORANGE, None, 3)]
    W, H, m = 680, 330, dict(l=48, r=190, t=14, b=40)
    xs = list(range(1, 10))
    x = lambda n: m["l"] + (n - 1) * (W - m["l"] - m["r"]) / 8
    y = lambda v: m["t"] + (100 - v) / 100 * (H - m["t"] - m["b"])
    out = [f'<svg width="{W}" height="{H}" role="img" aria-label="Recall after each chat on 10-chat trips">']
    for v in range(0, 101, 20):
        out.append(f'<line x1="{m["l"]}" x2="{W-m["r"]+6}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{GRID}"/>')
        out.append(t(m["l"] - 8, y(v) + 4, f"{v}%", 11, anchor="end"))
    for n in xs:
        out.append(t(x(n), H - m["b"] + 20, n, 11, anchor="middle"))
    out.append(t((m["l"] + W - m["r"]) / 2, H - 4, "after chat", 11, anchor="middle"))
    ends = []
    for s, col, dash, sw in series:
        pts = [v * 100 for v in rb[s]["10"]["share"]]
        d = " ".join(f"{'M' if i == 0 else 'L'}{x(n):.1f},{y(v):.1f}" for i, (n, v) in enumerate(zip(xs, pts)))
        da = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{sw}" stroke-linejoin="round"{da}/>')
        lab = ("Mem0 library (2 trips)" if s == "mem0_real" else NAMES[s])
        ends.append([y(pts[-1]), lab, f"{pts[-1]:.0f}%", col, y(pts[-1])])
    ends.sort()
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 26)
    for yy, lab, val, col, y0 in ends:
        x0 = x(9)
        out.append(f'<path d="M{x0+3:.1f},{y0:.1f} L{x0+14:.1f},{yy:.1f} L{x0+20:.1f},{yy:.1f}" fill="none" stroke="{col}" stroke-width="1"/>')
        out.append(t(x0 + 24, yy + 1, lab, 12, INK, "start", 600))
        out.append(t(x0 + 24, yy + 14, val, 11, INK2))
    out.append("</svg>")
    note = ("Before each next chat, each design listed what the group still needed from memory alone; graded against the true list. "
            "10-chat trips: 5 trips, 2 runs each (Mem0 library: 2 trips, 1 run). 1,500-token memory budget, except “every chat in full”.")
    return page("The longer the trip, the less saving everything and both Mem0 versions recall.",
                "Requirements recalled correctly before each next chat (10-chat trips)", "".join(out), escape(note))


CARD_CSS = """<style>
.msgs{display:grid;gap:8px;margin:0 0 14px}
.msg{font-size:13.5px;line-height:1.4;background:#fff;border:1px solid #e3e0d4;border-radius:8px;padding:8px 11px}
.msg b{font-weight:600}
</style>"""


def _msgs(st):
    return (f'<div class="msgs"><div class="msg"><b>Chat 1, Wes:</b> “{escape(st["first_stated"]["line"])}”</div>'
            f'<div class="msg"><b>Chat 4, Rafa:</b> “{escape(st["changed"]["line"])}”</div></div>')


def fig3():
    st = EXPORT["requirement_story"]
    rows = [("mem0", "Wes wants at least one hike.", "Replaced the old rule", True),
            ("memtool", "Wes earlier said no hiking, later wanted at least one.", "Doubted it at first, then accepted it", True),
            ("mem0_real", "Both “User cannot do hiking” and “Wes wants at least one hike”.", "Kept both versions", True),
            ("log", "Both chat lines, word for word.", "Kept both", True),
            ("memgpt", "No hiking. (Rafa's message noted as conflicting.)", "Kept the old rule", False)]
    style = CARD_CSS + f"""<style>
.row{{display:grid;grid-template-columns:150px 1fr 110px;gap:12px;align-items:center;padding:9px 12px;border-radius:8px;margin-bottom:6px;background:#fff;border:1px solid #e3e0d4}}
.row.bad{{background:#F9E7E1;border-color:{TERRA}}}
.name{{font-weight:600;font-size:13px}}
.said{{font-size:13px;line-height:1.35}}.said i{{display:block;font-style:normal;color:{INK2};font-size:11.5px;margin-top:2px}}
.out{{font-size:13px;font-weight:600;text-align:right}}.out.bad{{color:#B5512F}}
</style>"""
    body = [style, _msgs(st)]
    for s, said, verdict, ok in rows:
        body.append(f'<div class="row{"" if ok else " bad"}"><div class="name">{escape(NAMES[s])}</div>'
                    f'<div class="said">“{escape(said)}”<i>{escape(verdict)}</i></div>'
                    f'<div class="out{"" if ok else " bad"}">{"Hike ✓" if ok else "No hike ✗"}</div></div>')
    return page("Same message, five memories. One kept the old rule.", "What each memory held after the last chat, and whether the plan had a hike",
                "".join(body), escape("Trip 11, one run. Quotes shortened from each design's saved memory."))


def fig3b():
    st = EXPORT["requirement_story"]
    style = CARD_CSS + f"""<style>
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
.col{{border-radius:10px;padding:14px;display:grid;gap:9px;align-content:start;background:#fff;border:1px solid #e3e0d4}}
.col.bad{{background:#F9E7E1;border:1.5px solid {TERRA}}}
.col h2{{font-size:12.5px;font-weight:600;color:{INK2};margin:0}}
.res{{font-size:17px;font-weight:700;line-height:1.3}}.col.bad .res{{color:#9C3F22}}
.mem{{font-size:13px;line-height:1.4;color:#3d3d3a}}
</style>"""
    def col(name, res, mem, ok):
        return (f'<div class="col{"" if ok else " bad"}"><h2>{escape(name)}</h2><div class="res">{escape(res)}</div>'
                f'<div class="mem">Its memory: “{escape(mem)}”</div></div>')
    body = style + _msgs(st) + '<div class="cols">' + \
        col("Mem0 (paper design)", "Acted on the change. Hike in the plan ✓",
            "Wes asked that the plan include at least one hiking activity.", True) + \
        col("MemGPT-style", "Kept “no hiking”. No hike in the plan ✗",
            "ACTIVITIES: No hiking (personal)… which conflicts with the core rule", False) + "</div>"
    note = "Trip 11, one run. The memory tool hesitated for three chats, then switched; the other designs also ended with a hike in the plan."
    return page("Both saved Rafa's message. Only one acted on it.", "", body, escape(note))


def fig_process():
    """How I tested it: one loop per chat, then the final plan."""
    W, H = 680, 300
    def box(x, y, w, h, title, sub, hi=False, icon=False):
        fill, stroke, tc, sc = ("#F9E7E1", TERRA, "#191919", "#B5512F") if hi else ("#fff", "#CFCBBE", "#191919", INK2)
        g = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>',
             t(x + 12, y + 22, title, 13, tc, "start", 600)]
        for i, line in enumerate(sub):
            g.append(t(x + 12, y + 40 + i * 15, line, 11, sc))
        if icon:
            g.append(f'<g transform="translate({x+w-28},{y+10})"><rect width="16" height="20" rx="2" fill="#fff" stroke="#9a978b"/>'
                     f'<line x1="4" y1="7" x2="12" y2="7" stroke="#9a978b"/><line x1="4" y1="11" x2="12" y2="11" stroke="#9a978b"/>'
                     f'<line x1="4" y1="15" x2="10" y2="15" stroke="#9a978b"/></g>')
        return "".join(g)
    def arrow(x1, y1, x2, y2, col="#9a978b"):
        return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="1.2" marker-end="url(#ah)"/>')
    out = [f'<svg width="{W}" height="{H}" role="img" aria-label="Test loop diagram">',
           '<defs><marker id="ah" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">'
           '<path d="M0,0 L8,4 L0,8 z" fill="#9a978b"/></marker></defs>']
    bw, bh, y1 = 156, 70, 30
    xs = [0, 174, 348, 522]
    out.append(box(xs[0], y1, bw, bh, "Chat", ["one traveler, alone,", "~1,300 words"], icon=True))
    out.append(box(xs[1], y1, bw, bh, "Memory update", ["the design saves", "what it chooses"]))
    out.append(box(xs[2], y1, bw, bh, "Saved copy", ["each requirement labeled:", "current, outdated, missing"], hi=True, icon=True))
    out.append(box(xs[3], y1, bw, bh, "Recall check", ["“What has the group", "asked for so far?”"], hi=True))
    for i in range(3):
        out.append(arrow(xs[i] + bw + 2, y1 + bh / 2, xs[i + 1] - 4, y1 + bh / 2))
    # loop back
    out.append(f'<path d="M{xs[3]+bw/2},{y1+bh+4} L{xs[3]+bw/2},{y1+bh+30} L{xs[0]+bw/2},{y1+bh+30} L{xs[0]+bw/2},{y1+bh+6}" '
               f'fill="none" stroke="#9a978b" stroke-width="1.2" stroke-dasharray="4 3" marker-end="url(#ah)"/>')
    out.append(t((xs[0] + xs[3] + bw) / 2, y1 + bh + 46, "next chat (3, 6 or 10 chats per trip)", 11.5, INK2, "middle"))
    y2 = 200
    out.append(box(xs[1], y2, bw, bh, "Final plan", ["Claude Sonnet plans the", "trip from memory only"]))
    out.append(box(xs[2], y2, bw, bh, "Graded by code", ["each requirement checked", "against the true list"], hi=True))
    out.append(f'<path d="M{xs[0]+bw/2},{y1+bh+56} L{xs[0]+bw/2},{y2+bh/2} L{xs[1]-4},{y2+bh/2}" fill="none" stroke="#9a978b" stroke-width="1.2" marker-end="url(#ah)"/>')
    out.append(t(xs[0] + bw / 2 + 8, y1 + bh + 84, "after the last chat", 11, INK2))
    out.append(arrow(xs[1] + bw + 2, y2 + bh / 2, xs[2] - 4, y2 + bh / 2))
    out.append("</svg>")
    note = ("Every design read the same chats in the same order, used Claude Haiku for its memory work, and had the same 1,500-token limit. "
            "Highlighted steps are where loss was measured.")
    return page("How each run worked: one loop per chat, then a final plan graded by code.", "", "".join(out), escape(note))


def _squarify(vals, x, y, w, h):
    """Squarified treemap (Bruls et al.). vals sorted desc, sum == w*h. Returns rects in order."""
    rects, vals = [], list(vals)
    def worst(row, side):
        s = sum(row)
        return max(max(side * side * r / (s * s), (s * s) / (side * side * r)) for r in row)
    while vals:
        side = min(w, h)
        row = [vals.pop(0)]
        while vals and worst(row + [vals[0]], side) <= worst(row, side):
            row.append(vals.pop(0))
        s = sum(row)
        if w >= h:
            cw = s / h
            yy = y
            for r in row:
                rh = r / cw
                rects.append((x, yy, cw, rh)); yy += rh
            x += cw; w -= cw
        else:
            rh = s / w
            xx = x
            for r in row:
                cw = r / rh
                rects.append((xx, y, cw, rh)); xx += cw
            y += rh; h -= rh
    return rects


def fig4():
    stores = []
    for s in ["mem0_real", "mem0"]:
        d = next(d for d in R if d["setup"] == s and d["trip_id"] == "t11" and d["rep"] == 0)
        mems = sorted(d["snapshots"][-1]["memories"], key=lambda m: -len(m["text"]))
        stores.append((s, mems))
    total_real = sum(len(m["text"]) for m in stores[0][1])
    big_w, big_h = 430, 290
    k = big_w * big_h / total_real          # px^2 per character, same for both
    out = [f'<svg width="680" height="350" role="img" aria-label="Same-scale treemaps of the two Mem0 memory stores after 10 chats">']
    x0 = 0
    for s, mems in stores:
        chars = sum(len(m["text"]) for m in mems)
        area = chars * k
        hh = big_h if s == "mem0_real" else (area / big_h * 0 + (area ** 0.5))
        ww = area / hh
        vals = [len(m["text"]) * k for m in mems]
        for (rx, ry, rw, rh), m in zip(_squarify(vals, x0, 0, ww, hh), mems):
            col = ORANGE if "hik" in m["text"].lower() else WGREY
            out.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{max(rw-1,0.5):.1f}" height="{max(rh-1,0.5):.1f}" fill="{col}">'
                       f'<title>{escape(m["text"][:120])}</title></rect>')
        out.append(t(x0, hh + 24, NAMES[s], 13, INK, "start", 600))
        out.append(t(x0, hh + 40, f"{len(mems)} memories, {chars:,} characters", 11, INK2))
        x0 += ww + 40
    out.append("</svg>")
    legend = '<div class="legend">' + swatch(ORANGE, "About Wes and hiking") + swatch(WGREY, "Everything else") + "</div>"
    note = ("Trip 11 after all ten chats, one run each. Same scale: area is proportional to the size of memory. Each block is one memory. "
            "The library never updates or deletes, so old and new versions pile up side by side.")
    return page("The Mem0 library only adds, so its memory grew to almost four times the size.", "", "".join(out), escape(note), legend)


def fig5():
    rows = []
    for s in ["log", "mem0", "memgpt", "memtool"]:
        c = {"rev": [0, 0], "unrev": [0, 0]}
        for d in R:
            if d["setup"] != s:
                continue
            tr = T[d["trip_id"]]
            for it in autopsy.items_at(tr, tr["length"]):
                sat = d["grade"]["satisfied"].get(it["cid"])
                if it["retracted"] or sat is None:
                    continue
                k = "rev" if tr["constraints"][it["cid"]]["version"] > 1 else "unrev"
                c[k][0] += (not sat)
                c[k][1] += 1
        rows.append((s, c))
    W, H, m = 680, 300, dict(l=44, r=10, t=24, b=46)
    gw = (W - m["l"] - m["r"]) / len(rows)
    bw = 46
    y = lambda v: m["t"] + (30 - v) / 30 * (H - m["t"] - m["b"])
    out = [f'<svg width="{W}" height="{H}" role="img" aria-label="Missed share of changed vs unchanged requirements">', HATCH]
    for v in range(0, 31, 10):
        out.append(f'<line x1="{m["l"]}" x2="{W-m["r"]}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{GRID}"/>')
        out.append(t(m["l"] - 8, y(v) + 4, f"{v}%", 11, anchor="end"))
    for i, (s, c) in enumerate(rows):
        cx = m["l"] + gw * i + gw / 2
        for j, kk in enumerate(["unrev", "rev"]):
            a, b = c[kk]
            v = a / b * 100
            x0 = cx - bw - 3 + j * (bw + 6)
            fill = "url(#hatch)" if kk == "unrev" else ORANGE
            out.append(f'<rect x="{x0:.1f}" y="{y(v):.1f}" width="{bw}" height="{max(y(0)-y(v),1.5):.1f}" rx="2" fill="{fill}"'
                       f'{" stroke=\'" + ORANGE + "\' stroke-width=\'1\'" if kk == "unrev" else ""}/>')
            out.append(t(x0 + bw / 2, y(v) - 6, f"{v:.0f}%", 11.5, INK, "middle", 600))
        out.append(t(cx, H - m["b"] + 20, NAMES[s], 12.5, INK, "middle", 500))
    out.append("</svg>")
    legend = ('<div class="legend">' +
              '<span><svg width="14" height="12"><rect width="14" height="12" rx="2" fill="url(#hatch2)" stroke="' + ORANGE + '"/>'
              '<defs><pattern id="hatch2" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
              '<rect width="5" height="5" fill="#FBEBD4"/><line x1="0" y1="0" x2="0" y2="5" stroke="' + ORANGE + '" stroke-width="2"/></pattern></defs></svg>Never changed</span>'
              + swatch(ORANGE, "Changed during the trip") + "</div>")
    note = ("Share of requirements the final plan missed. 15 trips, 2 runs each. Passed-on changes: 17% missed (18/104); "
            "changes people made themselves: 8% (8/96).")
    return page("Changed requirements were missed twice as often, mostly by MemGPT-style.",
                "Requirements missed in the final plan, changed vs. never changed", "".join(out), escape(note), legend)


PICKS = [(1, r"hik", "req"), (2, r"quiet", "req"), (3, r"sesame", "req"), (4, r"pass this along", "relay"),
         (5, r"changed my mind", "change"), (6, r"\$140", "req"), (7, r"markets", "req"),
         (8, r"dropped out", "drop"), (9, r"pass on a change", "relay"), (10, r"peanut", "req")]
TAG = {"req": ("#B9B5A6", "New requirement"), "change": (SLATE, "Changes own request"),
       "relay": (ORANGE, "Passes on someone else's change"), "drop": (TERRA, "Reports a dropout")}


def fig0():
    chats = json.loads((ROOT / "data" / "sessions_main.json").read_text())["t11"]
    cards = []
    for n, pat, kind in PICKS:
        sess = chats[n - 1]
        turns = sess["turns"]
        i = next(k for k, x in enumerate(turns) if x["speaker"] == "traveler" and re.search(pat, x["text"], re.I))
        said, reply = turns[i]["text"], turns[i + 1]["text"] if i + 1 < len(turns) else ""
        col, lab = TAG[kind]
        cards.append(
            f'<div class="cc"><div class="hd"><span class="n">Chat {n}</span><span class="who">{escape(sess["traveler"])}</span>'
            f'<span class="cnt">{len(turns)} messages</span></div>'
            f'<div class="me" style="border-color:{col}">{escape(said)}</div>'
            f'<div class="bot">{escape(reply)}</div></div>')
    style = f"""<style>
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}
.cc{{border:1px solid #e3e0d4;border-radius:8px;padding:9px 11px;display:grid;gap:6px;background:#fff}}
.hd{{display:flex;align-items:baseline;gap:8px;font-size:11.5px;color:{INK2}}}
.n{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:10.5px;letter-spacing:.05em}}
.who{{font-weight:600;color:#191919;font-size:13px}}
.cnt{{margin-left:auto}}
.me{{font-size:12.5px;line-height:1.4;border-left:3px solid;padding:2px 0 2px 9px;color:#191919}}
.bot{{font-size:11.5px;line-height:1.35;color:{INK2};padding-left:12px}}
.bot::before{{content:"Assistant: ";font-weight:600}}
</style>"""
    note = ("Trip 11: nine travelers, ten separate chats with the same assistant, never with each other. Each card quotes one message "
            "that carried a requirement, verbatim; the rest of each chat is small talk. Chats were written by Claude Haiku from a scripted trip.")
    legend = '<div class="legend">' + "".join(swatch(c, l) for c, l in TAG.values()) + "</div>"
    return page("What the group actually typed: one trip, ten chats, one traveler at a time.", "",
                style + '<div class="grid">' + "".join(cards) + "</div>", escape(note), legend)


def build(name, fn, no):
    FIG_NO[0] = no
    return fn()


if __name__ == "__main__":
    plan = [("group-chats", fig0, 1), ("where-loss-happened", None, 2), ("how-tested", fig_process, 3),
            ("recall-by-chat", fig2, 4), ("one-requirement-b", fig3b, 5), ("one-requirement", fig3, 5),
            ("changed-requirements", fig5, 6), ("store-growth", fig4, 7)]
    figs, auto = {}, {}
    for name, fn, no in plan:
        FIG_NO[0] = no
        if name == "where-loss-happened":
            figs[name], auto = fig1()
        else:
            figs[name] = fn()
    for name, html in figs.items():
        (OUT / f"{name}.html").write_text(html)
    print("auto-labeled never_captured:", dict(auto))
    import subprocess
    from PIL import Image, ImageChops
    chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    for name in figs:
        png = IMG / f"{name}.png"
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                        "--window-size=800,1400", f"--screenshot={png}", (OUT / f"{name}.html").as_uri()],
                       check=True, capture_output=True)
        im = Image.open(png).convert("RGB")
        bbox = ImageChops.difference(im, Image.new("RGB", im.size, (250, 249, 245))).getbbox()
        im.crop((0, 0, im.width, min(im.height, bbox[3] + 30))).save(png)
    print("wrote", ", ".join(f"images/{n}.png" for n in figs))

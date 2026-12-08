#!/usr/bin/env python3
"""Regression checks for the clock kiosk collection.

Zero-build: serves the repo with Python's http.server and drives Chromium via
Playwright. No external services, no network fonts, no build step.

Usage:
    python verify.py            # full sweep (~6-8 min)
    python verify.py --quick    # 2 themes x 2 viewports (~1-2 min)
    python verify.py --only sweep,params
    python verify.py --json     # machine-readable summary on stdout

Exit code 0 only if every selected check passed.

Checks
    syntax      every inline <script> block parses (needs node; skipped otherwise)
    sweep       all clocks x themes x viewports: no page/console errors, no
                scrollbars, no clipped clock element
    invariants  matrix + splitflap stay single-line; eink theme uses no
                box-shadow, filter, blur or running animation
    params      ?scale, ?ox, ?oy, ?anchor and ?vanchor visibly change the render
                on the pages that document them (frozen clock, animations off)
    fonts       bundled Space Grotesk / Inter load with HTTP 200 and ?font=tech
                and ?font=grotesk change the measured text width
    lollipop    swiss second hand: the shaft never crosses the ring interior, a
                separate short tip sits beyond the ring, the centre dot stays and
                nothing is painted in the dial colour; proven by hiding the
                minute hand and requiring a visible change inside the ring
                (needs Pillow, otherwise skipped)
"""

import argparse
import contextlib
import functools
import http.server
import json
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parent

THEMES_ALL = ["light", "dark", "oled", "amber", "phosphor", "blueprint", "eink"]
THEMES_QUICK = ["light", "eink"]
VIEWS_ALL = [(800, 300), (1074, 672), (1280, 720), (1920, 1080)]
VIEWS_QUICK = [(800, 300), (1074, 672)]

# Pages that consume ?scale / ?ox / ?oy / ?anchor / ?vanchor per README.
PARAM_PAGES = ["digital", "nixie", "radar", "regulator", "swiss", "world", "wortuhr"]
PARAM_STATES = {
    "scale=0.7": "scale=0.7",
    "ox=20": "ox=20",
    "oy=20": "oy=20",
    "anchor=left": "anchor=left",
    "anchor=right": "anchor=right",
    "vanchor=top": "vanchor=top",
    "vanchor=bottom": "vanchor=bottom",
}

# Documented values in README: anchor=left|center|right, vanchor=top|middle|bottom.
PARAM_VALUE_GUARD = {
    "anchor=left": ("left", "center", "right"),
    "anchor=right": ("left", "center", "right"),
    "vanchor=top": ("top", "middle", "bottom"),
    "vanchor=bottom": ("top", "middle", "bottom"),
}

# Primary visual element per page, used for the scale ratio assertion.
PRIMARY = {
    "digital": "#c",
    "nixie": "#stage",
    "radar": "#stage",
    "regulator": "#wrap",
    "swiss": "#wrap",
    "world": ".stage",
    "wortuhr": ".kiosk-stage",
}

PAGE_SELECTORS = [
    "#clock", "#wrap", "#stage", ".kiosk-stage", ".stage", "#face", "svg",
]

FREEZE_JS = """(() => {
  const FIXED = Date.UTC(2026, 11, 8, 12, 34, 56);
  const RealDate = Date;
  function Frozen(...args) {
    if (args.length === 0) return new RealDate(FIXED);
    return new RealDate(...args);
  }
  Frozen.prototype = RealDate.prototype;
  Frozen.now = () => FIXED;
  Frozen.parse = RealDate.parse;
  Frozen.UTC = RealDate.UTC;
  window.Date = Frozen;
  const raf = window.requestAnimationFrame;
  window.requestAnimationFrame = (cb) => raf(() => cb(performance.now()));
})();"""

STATIC_CSS = "*,*::before,*::after{animation:none!important;transition:none!important}"

LAYOUT_JS = """(SEL) => {
  const de = document.documentElement, b = document.body;
  let el = null;
  for (const s of SEL) { el = document.querySelector(s); if (el) break; }
  const r = el ? el.getBoundingClientRect() : null;
  const csH = getComputedStyle(de), csB = getComputedStyle(b);
  const canScroll = (cs) => cs !== 'hidden' && cs !== 'clip';
  return {
    sw: de.scrollWidth, cw: de.clientWidth,
    sh: de.scrollHeight, ch: de.clientHeight,
    bodySw: b.scrollWidth, bodyCw: b.clientWidth,
    bodySh: b.scrollHeight, bodyCh: b.clientHeight,
    htmlScrollX: canScroll(csH.overflowX), htmlScrollY: canScroll(csH.overflowY),
    bodyOverX: b.scrollWidth > b.clientWidth + 1 && canScroll(csB.overflowX),
    bodyOverY: b.scrollHeight > b.clientHeight + 1 && canScroll(csB.overflowY),
    // hidden overflow is also a defect: content wider/taller than viewport gets clipped silently
    overflowX: de.scrollWidth > de.clientWidth + 2 || b.scrollWidth > b.clientWidth + 2,
    overflowY: de.scrollHeight > de.clientHeight + 2 || b.scrollHeight > b.clientHeight + 2,
    sel: el ? SEL.find(s => document.querySelector(s)) : null,
    box: r ? {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height} : null,
  };
}"""

MEASURE_JS = """(sel) => {
  const el = document.querySelector(sel);
  if (!el) return null;
  if (sel === '#c') {  // digital: the text span is a block, measure the glyph run
    const range = document.createRange();
    range.selectNodeContents(el);
    const b = range.getBoundingClientRect();
    return {w: b.width, h: b.height};
  }
  const b = el.getBoundingClientRect();
  return {w: b.width, h: b.height};
}"""

INVARIANTS_JS = """() => {
  const out = {};
  const line = document.querySelector('#clock');
  if (line) {
    const r = line.getBoundingClientRect();
    const kids = [...line.children].filter(k => k.getBoundingClientRect().height > 0);
    const tops = new Set(kids.map(k => Math.round(k.getBoundingClientRect().top)));
    out.lineBox = {w: +r.width.toFixed(1), h: +r.height.toFixed(1)};
    out.distinctRows = tops.size;
    out.childCount = kids.length;
  }
  const bad = [];
  for (const el of document.querySelectorAll('*')) {
    const cs = getComputedStyle(el);
    const shadow = cs.boxShadow && cs.boxShadow !== 'none';
    const filter = cs.filter && cs.filter !== 'none';
    const blur = (cs.backdropFilter || cs.webkitBackdropFilter || 'none') !== 'none';
    const anim = cs.animationName && cs.animationName !== 'none' &&
                 parseFloat(cs.animationDuration) > 0;
    if (shadow || filter || blur || anim) {
      bad.push({tag: el.tagName.toLowerCase(), id: el.id || null,
                shadow: !!shadow, filter: !!filter, blur: !!blur, anim: !!anim});
    }
  }
  out.einkViolations = bad.slice(0, 10);
  out.einkViolationCount = bad.length;
  return out;
}"""


FONTS_JS = """async () => {
  const res = {loaded: {}, widths: {}, family: null};
  for (const spec of ['700 100px "Space Grotesk"', '700 100px "Inter"', '400 100px "Inter"']) {
    try { await document.fonts.load(spec); } catch (e) {}
  }
  res.loaded['Space Grotesk'] = {
    w700: document.fonts.check('700 100px "Space Grotesk"'),
    w400: document.fonts.check('400 100px "Space Grotesk"'),
  };
  res.loaded['Inter'] = {
    w700: document.fonts.check('700 100px "Inter"'),
    w400: document.fonts.check('400 100px "Inter"'),
  };
  const el = document.querySelector('#c') || document.querySelector('#clock') ||
             document.querySelector('#stage') || document.querySelector('#wrap') ||
             document.querySelector('.kiosk-stage') || document.querySelector('.stage');
  if (el) {
    const range = document.createRange();
    range.selectNodeContents(el);
    res.widths.text = +range.getBoundingClientRect().width.toFixed(2);
    res.family = getComputedStyle(el).fontFamily;
  }
  return res;
}"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401 - intentional silence
        pass

    def guess_type(self, path):
        # Keep glyph/font responses consistent across platforms.
        if str(path).endswith(".woff2"):
            return "font/woff2"
        return super().guess_type(path)


@contextlib.contextmanager
def serve(root: Path):
    handler = functools.partial(QuietHandler, directory=str(root))
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{port}"
        finally:
            httpd.shutdown()
            httpd.server_close()


def pages(root: Path):
    return sorted(p.stem for p in root.glob("*.html")
                  if not p.name.startswith("_") and ".before" not in p.name)


def check_syntax(root: Path, findings):
    node = shutil.which("node")
    if not node:
        findings["syntax"] = {"status": "skipped", "reason": "node not found"}
        return
    bad = []
    blocks = 0
    for page in sorted(root.glob("*.html")):
        text = page.read_text(encoding="utf-8", errors="replace")
        for i, body in enumerate(re.findall(
                r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", text, re.S | re.I)):
            blocks += 1
            if not body.strip():
                continue
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False,
                                             encoding="utf-8") as fh:
                fh.write(body)
                tmp = fh.name
            try:
                res = subprocess.run([node, "--check", tmp], capture_output=True, text=True)
                if res.returncode != 0:
                    bad.append({"file": page.name, "block": i,
                                "error": (res.stderr or "").strip().splitlines()[:3]})
            finally:
                Path(tmp).unlink(missing_ok=True)
    for js in sorted(root.glob("*.js")):
        blocks += 1
        res = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
        if res.returncode != 0:
            bad.append({"file": js.name, "block": "file",
                        "error": (res.stderr or "").strip().splitlines()[:3]})
    findings["syntax"] = {"status": "failed" if bad else "passed",
                          "blocks": blocks, "failures": bad}


def check_sweep(page, base, root, themes, views, findings):
    fails, errs, combos = [], [], 0
    for pg in pages(root):
        for theme in themes:
            for (w, h) in views:
                combos += 1
                tab = page.context.new_page()
                tab.set_viewport_size({"width": w, "height": h})
                seen = []
                tab.on("pageerror", lambda e: seen.append(f"pageerror: {str(e)[:200]}"))
                tab.on("console", lambda m: seen.append(f"console: {m.text[:160]}")
                       if m.type == "error" else None)
                tag = f"{pg}/{theme}/{w}x{h}"
                try:
                    tab.goto(f"{base}/{pg}.html?src=local&theme={theme}",
                             wait_until="domcontentloaded", timeout=20000)
                    tab.wait_for_timeout(400)
                    d = tab.evaluate(LAYOUT_JS, PAGE_SELECTORS)
                except Exception as exc:  # noqa: BLE001 - report, do not abort
                    fails.append({"case": tag, "kind": "load", "detail": str(exc)[:160]})
                    tab.close()
                    continue
                # Any content overflow is a defect (scrollbar or silently clipped by overflow:hidden).
                if d.get("overflowX") or d.get("overflowY"):
                    fails.append({"case": tag, "kind": "overflow",
                                  "detail": (f"html {d['sw']}x{d['sh']} vs {d['cw']}x{d['ch']}; "
                                             f"body {d.get('bodySw')}x{d.get('bodySh')} vs {d.get('bodyCw')}x{d.get('bodyCh')}")})
                bx = d["box"]
                if bx and (bx["t"] < -0.5 or bx["b"] > h + 0.5
                           or bx["l"] < -0.5 or bx["r"] > w + 0.5):
                    fails.append({"case": tag, "kind": f"clip({d['sel']})",
                                  "detail": json.dumps({k: round(v, 1) for k, v in bx.items()})})
                if seen:
                    errs.append({"case": tag, "errors": seen[:3]})
                tab.close()
    findings["sweep"] = {
        "status": "failed" if (fails or errs) else "passed",
        "combos": combos, "layout_failures": fails[:25], "layout_failure_count": len(fails),
        "error_cases": errs[:15], "error_case_count": len(errs),
    }


def check_invariants(page, base, findings):
    results = {}
    ok = True
    for pg in ("matrix", "splitflap"):
        tab = page.context.new_page()
        tab.set_viewport_size({"width": 1074, "height": 672})
        try:
            tab.goto(f"{base}/{pg}.html?src=local&theme=dark",
                     wait_until="domcontentloaded", timeout=20000)
            tab.wait_for_timeout(400)
            d = tab.evaluate(INVARIANTS_JS)
            single = d["distinctRows"] <= 1
            ok = ok and single
            results[pg] = {"singleLine": single, "lineBox": d["lineBox"],
                           "distinctRows": d["distinctRows"]}
        except Exception as exc:  # noqa: BLE001
            ok = False
            results[pg] = {"error": str(exc)[:160]}
        tab.close()

    flat = {}
    for pg in ("analog", "digital", "matrix", "splitflap"):
        tab = page.context.new_page()
        tab.set_viewport_size({"width": 1074, "height": 672})
        try:
            tab.goto(f"{base}/{pg}.html?src=local&theme=eink",
                     wait_until="domcontentloaded", timeout=20000)
            tab.wait_for_timeout(400)
            d = tab.evaluate(INVARIANTS_JS)
            clean = d["einkViolationCount"] == 0
            ok = ok and clean
            flat[pg] = {"flat": clean, "violationCount": d["einkViolationCount"],
                        "violations": d["einkViolations"]}
        except Exception as exc:  # noqa: BLE001
            ok = False
            flat[pg] = {"error": str(exc)[:160]}
        tab.close()
    results["eink"] = flat

    findings["invariants"] = {"status": "passed" if ok else "failed", "details": results}


def check_params(page, base, findings):
    fails = []
    detail = {}
    for pg in PARAM_PAGES:
        sel = PRIMARY[pg]
        tab = page.context.new_page()
        tab.set_viewport_size({"width": 1074, "height": 672})
        tab.add_init_script(FREEZE_JS)
        try:
            tab.goto(f"{base}/{pg}.html?src=local&theme=dark",
                     wait_until="domcontentloaded", timeout=20000)
            tab.add_style_tag(content=STATIC_CSS)
            tab.wait_for_timeout(800)  # anchor placement settles at 100/500 ms
            base_shot = tab.screenshot(animations="disabled")
            base_box = tab.evaluate(MEASURE_JS, sel)
        except Exception as exc:  # noqa: BLE001
            fails.append({"page": pg, "kind": "load", "detail": str(exc)[:160]})
            tab.close()
            continue
        detail[pg] = {"changed": {}, "scaleRatio": None}
        for name, qs in PARAM_STATES.items():
            try:
                tab.goto(f"{base}/{pg}.html?src=local&theme=dark&{qs}",
                         wait_until="domcontentloaded", timeout=20000)
                tab.add_style_tag(content=STATIC_CSS)
                tab.wait_for_timeout(800)
                shot = tab.screenshot(animations="disabled")
                changed = shot != base_shot
                detail[pg]["changed"][name] = changed
                if not changed:
                    fails.append({"page": pg, "kind": "no-effect", "param": name})
                if name == "scale=0.7" and base_box:
                    box = tab.evaluate(MEASURE_JS, sel)
                    if box and base_box["w"] > 0:
                        ratio = box["w"] / base_box["w"]
                        detail[pg]["scaleRatio"] = round(ratio, 3)
                        if not (0.62 <= ratio <= 0.78):
                            fails.append({"page": pg, "kind": "scale-ratio",
                                          "ratio": round(ratio, 3)})
            except Exception as exc:  # noqa: BLE001
                fails.append({"page": pg, "kind": "param-load", "param": name,
                              "detail": str(exc)[:160]})
        tab.close()
    findings["params"] = {"status": "failed" if fails else "passed",
                          "failures": fails[:25], "failure_count": len(fails),
                          "details": detail}


def check_nav(page, base, findings):
    """Manual navigation: keys, swipe, edge clicks, guards (nav=0 / setup=1)."""
    fails, cases = [], 0
    tab = page.context.new_page()
    tab.set_viewport_size({"width": 1200, "height": 800})

    def goto(qs=""):
        url = f"{base}/index.html?src=local&theme=dark" + (("&" + qs) if qs else "")
        tab.goto(url, wait_until="load", timeout=20000)
        tab.wait_for_timeout(300)

    def do(action, pattern):
        nonlocal cases
        cases += 1
        try:
            action()
            tab.wait_for_url(re.compile(pattern), timeout=5000)
            tab.wait_for_load_state("load")
            return tab.url
        except Exception as exc:  # noqa: BLE001 - report, do not abort
            fails.append({"kind": "no-navigation", "expected": pattern,
                          "url": tab.url, "detail": str(exc)[:120]})
            return None

    def no_nav(action, kind):
        nonlocal cases
        cases += 1
        before = tab.url
        try:
            action()
        except Exception as exc:  # noqa: BLE001
            fails.append({"kind": kind + "-action", "detail": str(exc)[:120]})
            return
        tab.wait_for_timeout(500)
        if tab.url != before:
            fails.append({"kind": kind, "url": tab.url})

    # Arrow keys: next, prev (wrap), params preserved, setup never carried
    goto("font=tech&scale=1.05")
    url = do(lambda: tab.keyboard.press("ArrowRight"), r"/analog\.html")
    if url:
        for needle in ("theme=dark", "font=tech", "scale=1.05"):
            if needle not in url:
                fails.append({"kind": "params-lost", "missing": needle, "url": url})
        if "setup=" in url:
            fails.append({"kind": "setup-carried", "url": url})
    goto()
    do(lambda: tab.keyboard.press("ArrowLeft"), r"/studio\.html")

    # Edge clicks: right = next, left = previous (wrap)
    goto()
    do(lambda: tab.mouse.click(1080, 400), r"/analog\.html")
    goto()
    do(lambda: tab.mouse.click(120, 400), r"/studio\.html")

    # Swipe: drag left = next, drag right = previous
    def swipe(dx):
        tab.mouse.move(600 - dx // 2, 400)
        tab.mouse.down()
        tab.mouse.move(600 + dx // 2, 400, steps=10)
        tab.mouse.up()

    goto()
    do(lambda: swipe(-160), r"/analog\.html")
    goto()
    do(lambda: swipe(160), r"/studio\.html")

    # nav=0 disables all three input paths
    goto("nav=0")
    no_nav(lambda: tab.keyboard.press("ArrowRight"), "nav0-key")
    no_nav(lambda: tab.mouse.click(1080, 400), "nav0-click")

    # setup=1: navigation stays off, arrows still move the clock
    goto("setup=1")
    x0 = tab.evaluate("() => document.getElementById('clock').getBoundingClientRect().x")
    no_nav(lambda: tab.keyboard.press("ArrowRight"), "setup-key")
    x1 = tab.evaluate("() => document.getElementById('clock').getBoundingClientRect().x")
    cases += 1
    if abs((x1 - x0) - 6.0) > 2:
        fails.append({"kind": "setup-arrow-broken", "dx": round(x1 - x0, 1)})

    # Clicking an interactive element in the edge zone must not navigate
    goto()
    tab.evaluate("""() => {
      const b = document.createElement('button');
      b.id = 'zz-nav-btn';
      b.style.cssText = 'position:fixed;right:0;top:0;width:140px;height:100%;z-index:99999';
      document.body.appendChild(b);
    }""")
    no_nav(lambda: tab.click("#zz-nav-btn"), "interactive-click")

    tab.close()
    findings["nav"] = {"status": "failed" if fails else "passed",
                       "cases": cases, "failures": fails}


def check_fonts(page, base, findings):
    """The bundled webfonts must load and visibly change the render."""
    fails, detail = [], {}
    font_pages = ["digital", "studio", "balken", "splitflap"]
    wanted = {"tech": "Space Grotesk", "grotesk": "Inter"}
    for pg in font_pages:
        detail[pg] = {}
        shots = {}
        for state in ("default", "tech", "grotesk"):
            qs = "" if state == "default" else f"&font={state}"
            tab = page.context.new_page()
            tab.set_viewport_size({"width": 1074, "height": 672})
            tab.add_init_script(FREEZE_JS)
            woff = []
            tab.on("response", lambda r: woff.append((r.url.split("/")[-1], r.status))
                   if ".woff2" in r.url else None)
            try:
                tab.goto(f"{base}/{pg}.html?src=local&theme=dark{qs}",
                         wait_until="load", timeout=20000)
                tab.add_style_tag(content=STATIC_CSS)
                tab.wait_for_timeout(800)
                d = tab.evaluate(FONTS_JS)
                shots[state] = tab.screenshot(animations="disabled")
            except Exception as exc:  # noqa: BLE001
                fails.append({"page": pg, "state": state, "kind": "load",
                              "detail": str(exc)[:160]})
                tab.close()
                continue
            detail[pg][state] = {"width": d["widths"].get("text"), "family": d["family"],
                                 "woff2": sorted(set(woff))}
            bad = [w for w in woff if w[1] != 200]
            if bad:
                fails.append({"page": pg, "state": state, "kind": "font-http",
                              "detail": bad[:4]})
            if state in wanted:
                fam = wanted[state]
                if not d["loaded"].get(fam, {}).get("w700"):
                    fails.append({"page": pg, "state": state, "kind": "not-loaded",
                                  "detail": fam})
            tab.close()
        for state in ("tech", "grotesk"):
            if state in shots and "default" in shots and shots[state] == shots["default"]:
                fails.append({"page": pg, "kind": f"{state}-no-visual-change"})
    findings["fonts"] = {"status": "failed" if fails else "passed",
                         "failures": fails[:20], "failure_count": len(fails),
                         "details": detail}


FREEZE_AT_JS = """(iso) => {
  const FIXED = Date.parse(iso);
  const RealDate = Date;
  function Frozen(...args) {
    if (args.length === 0) return new RealDate(FIXED);
    return new RealDate(...args);
  }
  Frozen.prototype = RealDate.prototype;
  Frozen.now = () => FIXED;
  Frozen.parse = RealDate.parse;
  Frozen.UTC = RealDate.UTC;
  window.Date = Frozen;
}"""

LOLLIPOP_JS = """() => {
  const g = document.getElementById('sHand');
  if (!g) return null;
  const circles = [...g.querySelectorAll('circle')];
  const ring = circles.find(c => c.getAttribute('fill') === 'none');
  if (!ring) return null;
  const ringCy = +ring.getAttribute('cy');
  const ringR = +ring.getAttribute('r');
  const ringStroke = +(ring.getAttribute('stroke-width') || 0);
  const m = ring.getScreenCTM();
  const rc = {x: m.a * 50 + m.c * ringCy + m.e, y: m.b * 50 + m.d * ringCy + m.f};
  const near = circles.filter(c => Math.abs(+c.getAttribute('cy') - ringCy) < 0.01);
  const dot = near.find(c => +c.getAttribute('r') <= 1.2 &&
                             getComputedStyle(c).fill !== 'none');
  const face = document.getElementById('face');
  const probe = (v) => {
    const e = document.createElement('span');
    e.style.color = v; e.style.display = 'none';
    face.appendChild(e);
    const c = getComputedStyle(e).color;
    e.remove();
    return c;
  };
  const dial = probe(getComputedStyle(face).getPropertyValue('--swiss-dial'));
  const painted = [...g.querySelectorAll('circle,rect,path,polygon,ellipse')]
    .map(e => getComputedStyle(e).fill)
    .filter(f => f && f !== 'none');
  const innerTop = ringCy - ringR + ringStroke / 2;
  const innerBottom = ringCy + ringR - ringStroke / 2;
  const tipEdge = ringCy - ringR - ringStroke / 2;
  const lines = [...g.querySelectorAll('line')].map(l => {
    const a = +l.getAttribute('y1'), b = +l.getAttribute('y2');
    return {lo: Math.min(a, b), hi: Math.max(a, b)};
  });
  const polys = [...g.querySelectorAll('polygon,rect,path,ellipse')].map(el => {
    const bb = el.getBBox();
    return {lo: bb.y, hi: bb.y + bb.height};
  });
  const shapes = lines.concat(polys);
  // any stroke/shape that overlaps the interior band at all is a crossing
  const crossing = shapes.filter(l => l.lo < innerBottom - 0.001 &&
                                      l.hi > innerTop + 0.001).length;
  // the tip is a separate element entirely beyond the ring, reaching past its rim
  const tip = shapes.some(l => l.hi <= innerTop + 0.01 && l.lo <= tipEdge + 0.25);
  const shaft = lines.filter(l => l.hi > innerBottom + 0.5);
  return {
    ringCenter: rc,
    unitPx: Math.hypot(m.a, m.b),
    ringR: ringR,
    ringCy: ringCy,
    ringStroke: ringStroke,
    tipEdge: tipEdge,
    innerTop: innerTop,
    innerBottom: innerBottom,
    crossing: crossing,
    tip: tip,
    shaftEnd: shaft.length ? Math.min(...shaft.map(l => l.lo)) : null,
    dialFill: painted.filter(f => f === dial).length,
    dotR: dot ? +dot.getAttribute('r') : null,
    minuteFill: getComputedStyle(document.querySelector('#mHand polygon')).fill,
    transform: g.getAttribute('transform')
  };
}"""


def check_lollipop(page, base, findings):
    """Swiss lollipop: tip and centre dot stay, the shaft never crosses the ring.

    Contract (owner, 2026-12-08): the shaft stops at the ring, the tip is a short
    separate stroke beyond the ring, the centre dot stays, and nothing inside the
    ring is painted in the dial colour. The decisive test is differential: hide
    #mHand and the ring interior must visibly change when the minute hand sits
    under the ring. A dial-coloured disc or a shaft across the interior hides it.
    """
    fails, detail = [], {}
    try:
        from PIL import Image  # optional: only the differential pixel test needs it
        import io as _io
    except ImportError:  # noqa: N818 - optional
        Image = None
    cases = (("over_minute_hand", "2026-12-08T12:00:00Z", "hand"),
             ("over_empty_dial", "2026-12-08T12:00:30Z", "dial"))
    # Freeze the browser zone as well as the instant. The page draws the local
    # time, so on a +05:30 host the frozen 12:00Z would put the minute hand at
    # 17:30 and the ring next to an empty dial: the check would report a false
    # failure there. Measured 2026-12-08: ?tz does not move the hands, the
    # browser zone does, so pin the context.
    ctx = page.context.browser.new_context(
        timezone_id="UTC", viewport={"width": 1074, "height": 672})
    try:
        for theme in ("dark", "light", "eink"):
            detail[theme] = {}
            for name, iso, expect in cases:
                tab = ctx.new_page()
                try:
                    tab.add_init_script(f"({FREEZE_AT_JS})('{iso}')")
                    tab.goto(f"{base}/swiss.html?src=local&tz=UTC&theme={theme}",
                             wait_until="load", timeout=20000)
                    tab.add_style_tag(content=STATIC_CSS)
                    tab.wait_for_timeout(700)
                    d = tab.evaluate(LOLLIPOP_JS)
                    if not d:
                        fails.append({"theme": theme, "case": name, "kind": "no-sHand"})
                        continue
                    if d["dialFill"]:
                        fails.append({"theme": theme, "case": name,
                                      "kind": "dial-coloured-fill-in-ring",
                                      "detail": {"shapes": d["dialFill"]}})
                    if d["crossing"]:
                        fails.append({"theme": theme, "case": name,
                                      "kind": "shaft-crosses-ring-interior",
                                      "detail": {"crossing_strokes": d["crossing"],
                                                 "shaftEnd": d["shaftEnd"]}})
                    if not d["tip"]:
                        fails.append({"theme": theme, "case": name, "kind": "tip-missing",
                                      "detail": {"tipEdge": round(d["tipEdge"], 3)}})
                    if d["dotR"] is None:
                        fails.append({"theme": theme, "case": name,
                                      "kind": "centre-dot-missing"})
                    rec = {"ringCy": d["ringCy"], "ringR": d["ringR"],
                           "tipEdge": round(d["tipEdge"], 3),
                           "interior": [round(d["innerTop"], 3), round(d["innerBottom"], 3)],
                           "crossing": d["crossing"], "tip": d["tip"],
                           "shaftEnd": d["shaftEnd"], "dialFill": d["dialFill"],
                           "dotR": d["dotR"], "transform": d["transform"]}
                    if Image is not None:
                        before = Image.open(_io.BytesIO(
                            tab.screenshot(animations="disabled"))).convert("RGB")
                        tab.add_style_tag(content="#mHand{visibility:hidden}")
                        tab.wait_for_timeout(150)
                        after = Image.open(_io.BytesIO(
                            tab.screenshot(animations="disabled"))).convert("RGB")
                        a, b = before.load(), after.load()
                        u, cx, cy = d["unitPx"], d["ringCenter"]["x"], d["ringCenter"]["y"]
                        rad = 2.4 * u               # inside the ring stroke (2.725)
                        changed = 0
                        for yy in range(int(cy - rad), int(cy + rad) + 1):
                            for xx in range(int(cx - rad), int(cx + rad) + 1):
                                if (xx - cx) ** 2 + (yy - cy) ** 2 > rad * rad:
                                    continue
                                if max(abs(a[xx, yy][i] - b[xx, yy][i]) for i in range(3)) > 25:
                                    changed += 1
                        rec["minute_hand_px_in_ring"] = changed
                        if expect == "hand" and changed < 8:
                            fails.append({"theme": theme, "case": name,
                                          "kind": "minute-hand-not-visible-through-ring",
                                          "detail": {"changed_px": changed}})
                        if expect == "dial" and changed > 2:
                            fails.append({"theme": theme, "case": name,
                                          "kind": "ring-interior-not-empty",
                                          "detail": {"changed_px": changed}})
                    detail[theme][name] = rec
                except Exception as exc:  # noqa: BLE001
                    fails.append({"theme": theme, "case": name, "kind": "load",
                                  "detail": str(exc)[:160]})
                finally:
                    tab.close()
    finally:
        ctx.close()
    if fails:
        findings["lollipop"] = {"status": "failed", "failures": fails[:20],
                                "failure_count": len(fails), "details": detail}
    elif Image is None:
        findings["lollipop"] = {"status": "skipped", "details": detail,
                                "reason": "Pillow missing: the differential pixel test "
                                          "did not run, transparency is unproven"}
    else:
        findings["lollipop"] = {"status": "passed", "failures": [],
                                "failure_count": 0, "details": detail}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Clock kiosk regression checks")
    ap.add_argument("--quick", action="store_true", help="2 themes x 2 viewports")
    ap.add_argument("--only", default="syntax,sweep,invariants,params,fonts,lollipop,nav",
                    help="comma list of checks")
    ap.add_argument("--json", action="store_true", help="print JSON summary")
    ap.add_argument("--headed", action="store_true", help="show the browser")
    args = ap.parse_args(argv)

    selected = [c.strip() for c in args.only.split(",") if c.strip()]
    unknown = set(selected) - {"syntax", "sweep", "invariants", "params", "fonts", "lollipop", "nav"}
    if unknown:
        print(f"unknown checks: {sorted(unknown)}", file=sys.stderr)
        return 2

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is required: pip install playwright && playwright install chromium",
              file=sys.stderr)
        return 2

    findings = {}
    with serve(REPO) as base, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        ctx = browser.new_context()
        page = ctx.new_page()
        try:
            if "syntax" in selected:
                check_syntax(REPO, findings)
            if "sweep" in selected:
                check_sweep(page, base, REPO,
                            THEMES_QUICK if args.quick else THEMES_ALL,
                            VIEWS_QUICK if args.quick else VIEWS_ALL, findings)
            if "invariants" in selected:
                check_invariants(page, base, findings)
            if "params" in selected:
                check_params(page, base, findings)
            if "fonts" in selected:
                check_fonts(page, base, findings)
            if "lollipop" in selected:
                check_lollipop(page, base, findings)
            if "nav" in selected:
                check_nav(page, base, findings)
        finally:
            ctx.close()
            browser.close()

    failed = [k for k, v in findings.items() if v.get("status") == "failed"]
    summary = {"ok": not failed, "failed": failed, "checks": findings}

    if args.json:
        print(json.dumps(summary, indent=2, default=str))
    else:
        for name, res in findings.items():
            mark = {"passed": "PASS", "failed": "FAIL", "skipped": "SKIP"}.get(
                res.get("status"), "?")
            print(f"[{mark}] {name}: {json.dumps(res, default=str)[:600]}")
        print("RESULT:", "PASS" if not failed else "FAIL " + ",".join(failed))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())

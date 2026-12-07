"""penpot-v1: design in Penpot through its MCP server, the way DropBox's mini does (skills/penpot).

Written on 2026-11-30 (user: "give mini the Penpot tools and add benches to make sure it knows how to use it
properly"). The model gets `penpot.py` (the same tool as mini's skill: Penpot's guide, API docs, run JavaScript in the
open file, export a shape) and a design brief. Each task runs on a fresh page of the Penpot file that
penpot-mcp-keeper keeps open; one task (edit-invite) starts from a design already on the page.

Grading reads the page back through Penpot's MCP (every shape: name, type, geometry, fills, text, layout) and checks
what a designer would: the boards asked for at the sizes asked for, the texts, exact colours, alignment and spacing,
flex layout settings, nothing overlapping that should not, nothing sticking out of its board, and, when editing, that
what had to stay is unchanged. One point per check; the score is checks passed / checks.

Needs Penpot (http://localhost:9001) with a connected tab (penpot-mcp-keeper) and an MCP key:
PENPOT_MCP_URL, else ~/.config/dropbox/penpot-mcp-url. Tasks run one at a time (one Penpot tab).

    python3 benches/penpot-v1/tasks.py     # check the setup and the grader on a hand-made design
"""
import json, os, re, sys, time, urllib.request
from pathlib import Path

PORTS = [9001]
HERE = Path(__file__).resolve().parent


def mcp_url():
    return os.environ.get("PENPOT_MCP_URL") or (Path.home() / ".config/dropbox/penpot-mcp-url").read_text().strip()


ENV = {}
try:
    ENV = {"PENPOT_MCP_URL": mcp_url()}   # agent_bench passes ENV into the sandboxed run
except OSError:
    pass


def _post(url, body, sid=None):
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if sid:
        h["mcp-session-id"] = sid
    r = urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers=h), timeout=300)
    m = re.search(r"^data: (.*)$", r.read().decode(errors="replace"), re.M)
    return r.headers.get("mcp-session-id"), (json.loads(m.group(1)) if m else None)


_woken = False


def wake():
    """Penpot sleeps when unused (penpot-mcp-keeper on-demand.py): start it before the first call; a no-op if always on."""
    global _woken
    if _woken:
        return
    _woken = True
    base = os.environ.get("PENPOT_ON_DEMAND", "http://127.0.0.1:9010")
    try:
        urllib.request.urlopen(urllib.request.Request(base + "/wake", data=b"", method="POST"), timeout=300).read()
    except OSError:
        return
    def keep_awake():   # a model may think longer than Penpot's idle limit between two tool calls
        import threading
        while True:
            time.sleep(300)
            try:
                urllib.request.urlopen(urllib.request.Request(base + "/touch", data=b"", method="POST"), timeout=10).read()
            except OSError:
                pass
    import threading
    threading.Thread(target=keep_awake, daemon=True).start()


def run_js(code):
    """Run code in the Penpot tab; returns its `return` value (raises on a Penpot error)."""
    wake()
    url = mcp_url()
    sid, _ = _post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "penpot-v1", "version": "1"}}})
    _post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    _, res = _post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "execute_code", "arguments": {"code": code}}}, sid)
    text = "\n".join(c.get("text", "") for c in res["result"]["content"] if c.get("type") == "text")
    if text.startswith("Tool execution failed"):
        raise RuntimeError(text[:400])
    return json.loads(text)["result"]


TOOL = (HERE / "penpot.py").read_text()
README = """# Penpot

You design in Penpot, a design app, through `penpot.py`:

```bash
python3 penpot.py guide                  # Penpot's API guide: read it first
python3 penpot.py api Board [member]     # one type's API documentation
python3 penpot.py run design.js          # run JavaScript (Penpot Plugin API) in the open file; prints its return value
python3 penpot.py export ID out.png      # a shape as a picture (ID 'page' = the whole page), to check your work
```

Work on the current page (it is yours for this task). Read BRIEF.md and deliver exactly what it asks.
Positions are absolute page coordinates; `width`/`height` are read-only (use `resize`). Colours are hex in capitals.
"""

TASKS = {}


def task(name, area, brief, checks, setup=None, timeout=3600):
    TASKS[name] = dict(area=area, timeout=timeout, checks=checks, setup=setup,
                       instruction="Read README.md and BRIEF.md in this folder, then make the design in Penpot with penpot.py.",
                       files={"penpot.py": TOOL, "README.md": README, "BRIEF.md": brief})


task("poster", "a poster to an exact spec", """# Brief: market poster

One board named `Poster`, 600 wide and 800 tall, background colour #FDE68A.
On it: the title `Summer Market` (at least 48 px), the date `12 July` below the title, and at least one decorative
shape (rectangle or ellipse). Everything inside the poster; texts must not overlap each other.
""", [("board", "Poster", 600, 800), ("fill", "Poster", "#FDE68A"), ("text", "Poster", "Summer Market"),
      ("text", "Poster", "12 July"), ("below", "Poster", "Summer Market", "12 July"), ("fontsize", "Poster", "Summer Market", 48),
      ("hasshape", "Poster", ("rectangle", "ellipse")), ("inside", "Poster"), ("nooverlap_text", "Poster")])

task("buttons", "a row of components, aligned and spaced", """# Brief: button set

A board named `Buttons` containing three buttons in one row, left to right: `Primary`, `Secondary`, `Danger`.
Each button is a board with that name, 160 wide and 48 tall, corner radius 8, its name as a centred text label.
The three are top-aligned, 24 px apart. Colours: Primary #2563EB, Secondary #E5E7EB, Danger #DC2626.
""", [("board", "Buttons", None, None), *[c for n, col in (("Primary", "#2563EB"), ("Secondary", "#E5E7EB"), ("Danger", "#DC2626"))
      for c in (("board", n, 160, 48), ("fill", n, col), ("radius", n, 8), ("text", n, n))],
      ("row", ["Primary", "Secondary", "Danger"], 24), ("inside", "Buttons")])

task("profile-card", "flex layout", """# Brief: profile card

A board named `Profile card`, 360 wide and 480 tall, white (#FFFFFF), laid out with a vertical flex layout: gap 16,
padding 24 on every side. Its children, top to bottom: a circle (ellipse) 96 by 96 named `Avatar`, the text `Aiko Tanaka`,
the text `Product designer`, and a board named `Follow` (a button, 120 by 40) with the text `Follow` in it.
""", [("board", "Profile card", 360, 480), ("fill", "Profile card", "#FFFFFF"), ("flex", "Profile card", "column", 16, 24),
      ("shape", "Avatar", "ellipse", 96, 96), ("text", "Profile card", "Aiko Tanaka"), ("text", "Profile card", "Product designer"),
      ("board", "Follow", 120, 40), ("text", "Follow", "Follow"),
      ("order", "Profile card", ["Avatar", "Aiko Tanaka", "Product designer", "Follow"]), ("inside", "Profile card")])

INVITE_SETUP = """
const b = penpot.createBoard(); b.name = "Invite"; b.x = 0; b.y = 0; b.resize(480, 320); b.fills = [{ fillColor: "#FFFFFF", fillOpacity: 1 }];
const t = penpot.createText("Party at 5pm"); t.name = "Title"; t.fontSize = "32"; t.fills = [{ fillColor: "#DC2626", fillOpacity: 1 }];
b.appendChild(t); t.x = 40; t.y = 40;
const s = penpot.createText("Bring snacks"); s.name = "Subtitle"; b.appendChild(s); s.x = 40; s.y = 100;
const logo = penpot.createRectangle(); logo.name = "Logo"; logo.resize(64, 64); logo.fills = [{ fillColor: "#111827", fillOpacity: 1 }];
b.appendChild(logo); logo.x = 376; logo.y = 216;
return { logo: { id: logo.id, x: logo.x, y: logo.y, w: logo.width, h: logo.height } };
"""
task("edit-invite", "changing an existing design without breaking it", """# Brief: fix the invitation

The page already has a board `Invite`. Change it:
- the title text `Party at 5pm` must say `Party at 7pm`, in blue #2563EB;
- add the text `RSVP by Friday` under the subtitle `Bring snacks`, inside the board;
- do not move, resize, recolour or delete the `Logo` rectangle, and keep the board 480 by 320.
""", [("textexact", "Invite", "Party at 7pm"), ("notext", "Invite", "Party at 5pm"), ("textfill", "Party at 7pm", "#2563EB"),
      ("text", "Invite", "RSVP by Friday"), ("below", "Invite", "Bring snacks", "RSVP by Friday"), ("board", "Invite", 480, 320),
      ("unchanged", "logo"), ("inside", "Invite")], setup=INVITE_SETUP)

task("login-wireframe", "a phone screen with no overlaps", """# Brief: login screen wireframe

A phone screen: board `Login`, 390 by 844, background #F9FAFB. Top to bottom: the title `Welcome back`, an input box
for `Email` and one for `Password` (each a rectangle at least 300 wide and 44 to 56 tall, with its placeholder text
inside it), and a button board `Sign in` (at least 300 wide) with the text `Sign in`. Inputs and button left-aligned
with each other. Nothing overlaps except a text on its own box; everything inside the screen.
""", [("board", "Login", 390, 844), ("fill", "Login", "#F9FAFB"), ("text", "Login", "Welcome back"),
      ("inputbox", "Login", "Email"), ("inputbox", "Login", "Password"), ("boardmin", "Sign in", 300), ("text", "Sign in", "Sign in"),
      ("below", "Login", "Welcome back", "Email"), ("below", "Login", "Email", "Password"), ("below", "Login", "Password", "Sign in"),
      ("leftaligned", "Login", ["Email", "Password", "Sign in"]), ("nooverlap", "Login"), ("inside", "Login")])

task("palette", "colours and labels, exact", """# Brief: brand palette

A board named `Palette` with five square swatches (rectangles, 80 by 80) in one row, 16 px apart, named and coloured:
`Ink` #111827, `Sky` #0EA5E9, `Leaf` #22C55E, `Sun` #FACC15, `Coral` #FB7185. Under each swatch, its hex code as text
(`#111827` ...), left-aligned with the swatch. Everything inside the board.
""", [("board", "Palette", None, None),
      *[c for n, col in (("Ink", "#111827"), ("Sky", "#0EA5E9"), ("Leaf", "#22C55E"), ("Sun", "#FACC15"), ("Coral", "#FB7185"))
        for c in (("shape", n, "rectangle", 80, 80), ("fill", n, col), ("label", n, col))],
      ("row", ["Ink", "Sky", "Leaf", "Sun", "Coral"], 16), ("inside", "Palette")])


# ---- Setup and grading ----------------------------------------------------------------------------------------------
PAGES = {}   # workspace -> {page id, setup result}

DUMP = """
const page = penpot.currentFile.pages.find(p => p.id === "%s");
const fill = s => (s.fills && s.fills[0] && s.fills[0].fillColor) ? s.fills[0].fillColor.toUpperCase() : null;
return page.findShapes().filter(s => s.id !== "00000000-0000-0000-0000-000000000000").map(s => ({
  id: s.id, name: s.name, type: s.type, x: s.x, y: s.y, w: s.width, h: s.height, parent: s.parent ? s.parent.id : null,
  fill: fill(s), radius: s.borderRadius ?? null, text: s.type === "text" ? s.characters : null,
  fontSize: s.type === "text" ? Number(s.fontSize) || null : null,
  flex: s.flex ? { dir: s.flex.dir, gap: s.flex.rowGap || s.flex.columnGap || 0, rowGap: s.flex.rowGap, columnGap: s.flex.columnGap,
         pad: [s.flex.topPadding, s.flex.rightPadding, s.flex.bottomPadding, s.flex.leftPadding] } : null,
  children: s.children ? s.children.map(c => c.id) : null }));
"""


def write_files(task, dest):
    for rel, text in task["files"].items():
        Path(dest, rel).write_text(text)
    # A fresh page for the task (openPage applies after the call: the setup design goes in a second call)
    stamp = time.strftime("%m%d-%H%M%S")
    page = run_js(f'const p = penpot.createPage(); p.name = "bench {stamp} {Path(dest).parent.name}"; penpot.openPage(p); return p.id;')
    time.sleep(2)
    setup = run_js(task["setup"]) if task.get("setup") else None
    PAGES[str(Path(dest).resolve())] = {"page": page, "setup": setup}


def ov(a, b):
    return a["x"] < b["x"] + b["w"] - 0.5 and b["x"] < a["x"] + a["w"] - 0.5 and a["y"] < b["y"] + b["h"] - 0.5 and b["y"] < a["y"] + a["h"] - 0.5


def check(c, shapes, info):
    by_id = {s["id"]: s for s in shapes}
    named = lambda n: [s for s in shapes if s["name"] == n]
    def within(root):   # every shape under a board (by parent chain)
        out = []
        for s in shapes:
            p = s["parent"]
            while p and p in by_id:
                if p == root["id"]:
                    out.append(s)
                    break
                p = by_id[p]["parent"]
        return out
    def texts(root):
        return [s for s in within(root) if s["type"] == "text"]
    def find_text(root, t):
        return next((s for s in texts(root) if s["text"] and t.lower() in s["text"].lower()), None)
    def board(n):
        return next((s for s in named(n) if s["type"] == "board"), None)
    def thing(root, label):   # a child named label, else a text with that content
        return next((s for s in within(root) if s["name"] == label), None) or find_text(root, label)
    k = c[0]
    try:
        if k == "board":
            b = board(c[1])
            ok = b is not None and (c[2] is None or (abs(b["w"] - c[2]) < 1 and abs(b["h"] - c[3]) < 1))
            return ok, f"board {c[1]}" + (f" {c[2]}x{c[3]}" if c[2] else "") + (f" (got {b['w']:.0f}x{b['h']:.0f})" if b and c[2] else "" if b else " (missing)")
        if k == "boardmin":
            b = board(c[1])
            return bool(b and b["w"] >= c[2]), f"board {c[1]} at least {c[2]} wide"
        if k == "fill":
            s = next(iter(named(c[1])), None)
            return bool(s and s["fill"] == c[2]), f"{c[1]} filled {c[2]} (got {s and s['fill']})"
        if k == "radius":
            s = board(c[1])
            return bool(s and s["radius"] is not None and abs(s["radius"] - c[2]) < 0.5), f"{c[1]} corner radius {c[2]}"
        if k in ("text", "textexact"):
            b = board(c[1]) or next(iter(named(c[1])), None)
            t = b and find_text(b, c[2])
            ok = bool(t) and (k == "text" or t["text"].strip() == c[2])
            return ok, f"{c[1]} has the text '{c[2]}'"
        if k == "notext":
            b = board(c[1])
            return bool(b) and not find_text(b, c[2]), f"{c[1]} no longer says '{c[2]}'"
        if k == "textfill":
            t = next((s for s in shapes if s["type"] == "text" and s["text"] and s["text"].strip() == c[1]), None)
            return bool(t and t["fill"] == c[2]), f"'{c[1]}' is {c[2]} (got {t and t['fill']})"
        if k == "fontsize":
            b = board(c[1]); t = b and find_text(b, c[2])
            return bool(t and (t["fontSize"] or 0) >= c[3]), f"'{c[2]}' at least {c[3]} px (got {t and t['fontSize']})"
        if k == "below":
            b = board(c[1]); a, z = b and thing(b, c[2]), b and thing(b, c[3])
            return bool(a and z and z["y"] >= a["y"] + a["h"] - 0.5), f"'{c[3]}' below '{c[2]}'"
        if k == "hasshape":
            b = board(c[1])
            return bool(b and any(s["type"] in c[2] for s in within(b))), f"{c[1]} has a {' or '.join(c[2])}"
        if k == "inside":
            b = board(c[1])
            bad = [s["name"] for s in (within(b) if b else []) if s["x"] < b["x"] - 0.5 or s["y"] < b["y"] - 0.5
                   or s["x"] + s["w"] > b["x"] + b["w"] + 0.5 or s["y"] + s["h"] > b["y"] + b["h"] + 0.5]
            return bool(b) and not bad, f"everything inside {c[1]}" + (f" (outside: {bad[:4]})" if bad else "")
        if k == "nooverlap_text":
            b = board(c[1]); ts = texts(b) if b else []
            bad = [(x["text"], y["text"]) for i, x in enumerate(ts) for y in ts[i + 1:] if ov(x, y)]
            return bool(b) and not bad, f"texts in {c[1]} do not overlap" + (f" ({bad[:2]})" if bad else "")
        if k == "nooverlap":   # siblings directly under the board; a text may sit on the box that holds it
            b = board(c[1])
            kids = [by_id[i] for i in (b["children"] or []) if i in by_id] if b else []
            def holds(x, y):
                return x["type"] != "text" and y["type"] == "text" and y["x"] >= x["x"] - 0.5 and y["x"] + y["w"] <= x["x"] + x["w"] + 0.5 \
                    and y["y"] >= x["y"] - 0.5 and y["y"] + y["h"] <= x["y"] + x["h"] + 0.5
            bad = [(x["name"], y["name"]) for i, x in enumerate(kids) for y in kids[i + 1:] if ov(x, y) and not holds(x, y) and not holds(y, x)]
            return bool(b) and not bad, f"nothing overlaps in {c[1]}" + (f" ({bad[:3]})" if bad else "")
        if k == "row":
            items = [board(n) or next(iter(named(n)), None) for n in c[1]]
            if not all(items):
                return False, f"{', '.join(c[1])} in a row (missing)"
            same_top = max(i["y"] for i in items) - min(i["y"] for i in items) < 1
            gaps = [items[j + 1]["x"] - (items[j]["x"] + items[j]["w"]) for j in range(len(items) - 1)]
            ok = same_top and all(abs(g - c[2]) < 1 for g in gaps)
            return ok, f"{', '.join(c[1])} in a row, top-aligned, {c[2]} px apart (gaps {[round(g) for g in gaps]})"
        if k == "flex":
            b = board(c[1]); f = b and b["flex"]
            ok = bool(f) and f["dir"] == c[2] and abs((f["rowGap"] if c[2] == "column" else f["columnGap"]) - c[3]) < 0.5 \
                and all(abs((p or 0) - c[4]) < 0.5 for p in f["pad"])
            return ok, f"{c[1]} has a {c[2]} flex layout, gap {c[3]}, padding {c[4]} (got {f})"
        if k == "shape":
            s = next((x for x in named(c[1]) if x["type"] == c[2]), None)
            return bool(s and abs(s["w"] - c[3]) < 1 and abs(s["h"] - c[4]) < 1), f"{c[2]} {c[1]} {c[3]}x{c[4]}"
        if k == "order":
            b = board(c[1]); kids = [thing(b, n) for n in c[2]] if b else []
            ok = all(kids) and all(kids[j]["y"] < kids[j + 1]["y"] for j in range(len(kids) - 1))
            return ok, f"{c[1]}: {' / '.join(c[2])} top to bottom"
        if k == "label":
            sw = next(iter(named(c[1])), None)
            lab = next((s for s in shapes if s["type"] == "text" and s["text"] and s["text"].strip().upper() == c[2]), None)
            ok = bool(sw and lab and lab["y"] >= sw["y"] + sw["h"] - 0.5 and abs(lab["x"] - sw["x"]) < 2)
            return ok, f"'{c[2]}' under {c[1]}, left-aligned"
        if k == "inputbox":
            b = board(c[1]); t = b and find_text(b, c[2])
            box = t and next((s for s in within(b) if s["type"] in ("rectangle", "board") and s["w"] >= 300 and 44 <= s["h"] <= 56
                              and t["x"] >= s["x"] - 0.5 and t["x"] + t["w"] <= s["x"] + s["w"] + 0.5 and t["y"] >= s["y"] - 0.5 and t["y"] + t["h"] <= s["y"] + s["h"] + 0.5), None)
            return bool(box), f"an input box (>=300 x 44-56) holding '{c[2]}'"
        if k == "leftaligned":
            b = board(c[1])
            xs = []
            for n in c[2]:
                t = b and (board(n) or find_text(b, n))
                if t and t["type"] == "text":   # an input's text: use the box that holds it
                    box = next((s for s in within(b) if s["type"] in ("rectangle", "board") and s["w"] >= 300 and t["x"] >= s["x"] and t["x"] + t["w"] <= s["x"] + s["w"]
                                and t["y"] >= s["y"] - 0.5 and t["y"] + t["h"] <= s["y"] + s["h"] + 0.5), None)
                    t = box or t
                xs.append(t["x"] if t else None)
            ok = None not in xs and max(xs) - min(xs) < 1
            return ok, f"{', '.join(c[2])} left-aligned (x {[round(x) if x is not None else None for x in xs]})"
        if k == "unchanged":
            before = (info.get("setup") or {}).get(c[1])
            now = before and by_id.get(before["id"])
            ok = bool(now) and all(abs(now[a] - before[b]) < 0.5 for a, b in (("x", "x"), ("y", "y"), ("w", "w"), ("h", "h"))) and now["fill"] == "#111827"
            return ok, f"{c[1]} unchanged (same shape, place, size, colour)"
    except Exception as e:   # noqa: BLE001 - a broken design fails its check
        return False, f"{k} {c[1]}: {type(e).__name__}: {e}"[:300]
    raise ValueError(k)


def run_hidden(task, workspace, timeout=None):
    info = PAGES.get(str(Path(workspace).resolve()))
    if not info:
        return 0, len(task["checks"]), "no Penpot page was made for this run"
    try:
        shapes = run_js(DUMP % info["page"])
    except Exception as e:   # noqa: BLE001
        return 0, len(task["checks"]), f"could not read the page: {e}"
    Path(workspace, "penpot-page.json").write_text(json.dumps(shapes, indent=1))   # kept with the run
    results = [check(c, shapes, info) for c in task["checks"]]
    out = "\n".join(("ok   " if ok else "FAIL ") + what for ok, what in results)
    return int(sum(bool(ok) for ok, _ in results)), len(results), out


def run_visible(workspace, timeout=None):
    return True, "no visible tests: the brief is the spec"


def validate():
    """Set up the poster task, draw a correct poster by hand, grade it (every check should pass)."""
    import tempfile
    t = TASKS["poster"]
    with tempfile.TemporaryDirectory() as d:
        ws = Path(d, "workspace"); ws.mkdir()
        write_files(t, ws)
        run_js("""
const b = penpot.createBoard(); b.name = "Poster"; b.x = 0; b.y = 0; b.resize(600, 800); b.fills = [{ fillColor: "#FDE68A", fillOpacity: 1 }];
const t = penpot.createText("Summer Market"); t.fontSize = "56"; b.appendChild(t); t.x = 40; t.y = 60;
const d = penpot.createText("12 July"); d.fontSize = "28"; b.appendChild(d); d.x = 40; d.y = 160;
const e = penpot.createEllipse(); e.resize(200, 200); b.appendChild(e); e.x = 360; e.y = 560;
return b.id;""")
        print(run_hidden(t, ws)[2])


if __name__ == "__main__":
    validate()

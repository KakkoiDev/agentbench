"""penpot-v2: design in Penpot through its MCP server, the way DropBox's mini does (skills/penpot), and make it look
finished. v2 (2026-11-30, user: the v1 designs scored full marks but looked "underwhelming") keeps v1's exact-spec
checks for half the score; the other half is LOOKS: the main board is rendered and a fixed local vision judge
(qwen3-vl 8B instruct, temperature 0) rates it 1-5 on five criteria (hierarchy, spacing and alignment, colour, finish,
would it pass as professional work). A plain flat design that meets the spec now scores about half.
The workspace also has DESIGN.md, the same design guide mini's skill has. Decorations go in a board named `Decor`
(exempt from the inside / no-overlap checks, so shapes can bleed off edges and sit behind content).

v1's description, still true for the spec half:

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
import base64, json, os, re, sys, time, urllib.request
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
                         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "penpot-v2", "version": "1"}}})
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

Work on the current page (it is yours for this task). Read BRIEF.md and DESIGN.md: deliver exactly what the brief
asks, and make it look finished (it is judged on looks as well as on the spec). Export your board and look at it.
Positions are absolute page coordinates; `width`/`height` are read-only (use `resize`). Colours are hex in capitals.
"""

TASKS = {}


DESIGN = (HERE / "DESIGN.md").read_text()   # = DropBox skills/penpot/DESIGN.md
LOOK = """
Make it look finished and appealing, like a professional designer made it for real use: see DESIGN.md. Decorative
shapes go in a board named `Decor` (they may bleed off the edges and sit behind everything).
"""


SCALE = {"Poster": 2.5, "Profile card": 1.8, "Invite": 1.8, "Login": 1.8, "Palette": 1.3}   # Buttons: one label size is right


def task(name, area, brief, checks, setup=None, timeout=3600, main=None, kind="design"):
    brief = brief.rstrip() + "\n" + LOOK
    TASKS[name] = dict(area=area, timeout=timeout, checks=checks, setup=setup,
                       instruction="Read README.md and BRIEF.md in this folder, then make the design in Penpot with penpot.py.",
                       files={"penpot.py": TOOL, "README.md": README, "BRIEF.md": brief, "DESIGN.md": DESIGN},
                       main=main, kind=kind)


task("poster", "a poster to an exact spec", """# Brief: market poster

One board named `Poster`, 600 wide and 800 tall, background colour #FDE68A.
On it: the title `Summer Market` (at least 48 px), the date `12 July` below the title, and at least one decorative
shape (rectangle or ellipse). Everything inside the poster; texts must not overlap each other.
""", [("board", "Poster", 600, 800), ("fill", "Poster", "#FDE68A"), ("text", "Poster", "Summer Market"),
      ("text", "Poster", "12 July"), ("below", "Poster", "Summer Market", "12 July"), ("fontsize", "Poster", "Summer Market", 48),
      ("hasshape", "Poster", ("rectangle", "ellipse")), ("inside", "Poster"), ("nooverlap_text", "Poster")],
     main="Poster", kind="poster for a family summer market")

task("buttons", "a row of components, aligned and spaced", """# Brief: button set

A board named `Buttons` containing three buttons in one row, left to right: `Primary`, `Secondary`, `Danger`.
Each button is a board with that name, 160 wide and 48 tall, corner radius 8, its name as a centred text label.
The three are top-aligned, 24 px apart. Colours: Primary #2563EB, Secondary #E5E7EB, Danger #DC2626.
""", [("board", "Buttons", None, None), *[c for n, col in (("Primary", "#2563EB"), ("Secondary", "#E5E7EB"), ("Danger", "#DC2626"))
      for c in (("board", n, 160, 48), ("fill", n, col), ("radius", n, 8), ("text", n, n))],
      ("row", ["Primary", "Secondary", "Danger"], 24), ("inside", "Buttons")], main="Buttons", kind="set of UI buttons for a web app")

task("profile-card", "flex layout", """# Brief: profile card

A board named `Profile card`, 360 wide and 480 tall, white (#FFFFFF), laid out with a vertical flex layout: gap 16,
padding 24 on every side. Its children, top to bottom: a circle (ellipse) 96 by 96 named `Avatar`, the text `Aiko Tanaka`,
the text `Product designer`, and a board named `Follow` (a button, 120 by 40) with the text `Follow` in it.
""", [("board", "Profile card", 360, 480), ("fill", "Profile card", "#FFFFFF"), ("flex", "Profile card", "column", 16, 24),
      ("shape", "Avatar", "ellipse", 96, 96), ("text", "Profile card", "Aiko Tanaka"), ("text", "Profile card", "Product designer"),
      ("board", "Follow", 120, 40), ("text", "Follow", "Follow"),
      ("order", "Profile card", ["Avatar", "Aiko Tanaka", "Product designer", "Follow"]), ("inside", "Profile card")],
     main="Profile card", kind="profile card in a social app")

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
      ("unchanged", "logo"), ("inside", "Invite")], setup=INVITE_SETUP, main="Invite", kind="party invitation card")

task("login-screen", "a phone screen with no overlaps", """# Brief: login screen

A finished phone sign-in screen (a real visual design, not a wireframe): board `Login`, 390 by 844, background #F9FAFB. Top to bottom: the title `Welcome back`, an input box
for `Email` and one for `Password` (each a rectangle at least 300 wide and 44 to 56 tall, with its placeholder text
inside it), and a button board `Sign in` (at least 300 wide) with the text `Sign in`. Inputs and button left-aligned
with each other. Nothing overlaps except a text on its own box; everything inside the screen.
""", [("board", "Login", 390, 844), ("fill", "Login", "#F9FAFB"), ("text", "Login", "Welcome back"),
      ("inputbox", "Login", "Email"), ("inputbox", "Login", "Password"), ("boardmin", "Sign in", 300), ("text", "Sign in", "Sign in"),
      ("below", "Login", "Welcome back", "Email"), ("below", "Login", "Email", "Password"), ("below", "Login", "Password", "Sign in"),
      ("leftaligned", "Login", ["Email", "Password", "Sign in"]), ("nooverlap", "Login"), ("inside", "Login")],
     main="Login", kind="mobile app sign-in screen")

task("palette", "colours and labels, exact", """# Brief: brand palette

A board named `Palette` with five square swatches (rectangles, 80 by 80) in one row, 16 px apart, named and coloured:
`Ink` #111827, `Sky` #0EA5E9, `Leaf` #22C55E, `Sun` #FACC15, `Coral` #FB7185. Under each swatch, its hex code as text
(`#111827` ...), left-aligned with the swatch. Everything inside the board.
""", [("board", "Palette", None, None),
      *[c for n, col in (("Ink", "#111827"), ("Sky", "#0EA5E9"), ("Leaf", "#22C55E"), ("Sun", "#FACC15"), ("Coral", "#FB7185"))
        for c in (("shape", n, "rectangle", 80, 80), ("fill", n, col), ("label", n, col))],
      ("row", ["Ink", "Sky", "Leaf", "Sun", "Coral"], 16), ("inside", "Palette")], main="Palette", kind="brand colour palette sheet")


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
    def decor(s):        # in (or is) a board named Decor: decoration, free to bleed and overlap
        while s:
            if s["name"].lower().startswith("decor"):
                return True
            s = by_id.get(s["parent"])
        return False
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
            bad = [s["name"] for s in (within(b) if b else []) if not decor(s) and (s["x"] < b["x"] - 0.5 or s["y"] < b["y"] - 0.5
                   or s["x"] + s["w"] > b["x"] + b["w"] + 0.5 or s["y"] + s["h"] > b["y"] + b["h"] + 0.5)]
            return bool(b) and not bad, f"everything inside {c[1]}" + (f" (outside: {bad[:4]})" if bad else "")
        if k == "nooverlap_text":
            b = board(c[1]); ts = texts(b) if b else []
            bad = [(x["text"], y["text"]) for i, x in enumerate(ts) for y in ts[i + 1:] if ov(x, y)]
            return bool(b) and not bad, f"texts in {c[1]} do not overlap" + (f" ({bad[:2]})" if bad else "")
        if k == "nooverlap":   # siblings directly under the board; a text may sit on the box that holds it
            b = board(c[1])
            kids = [by_id[i] for i in (b["children"] or []) if i in by_id and not decor(by_id[i])] if b else []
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


# ---- Looks ------------------------------------------------------------------------------------------------------------
OLLAMA = os.environ.get("PENPOT_JUDGE_URL", "http://127.0.0.1:11434")
JUDGE = os.environ.get("PENPOT_JUDGE", "qwen3-vl:8b-instruct")
CRITERIA = [   # (name, question): the judge answers 1-5
    ("hierarchy", "Hierarchy: is there one clear focal point, and a clear order of importance shown by distinct text "
                  "sizes, weights and colours? 1 = everything looks equally important or text is default-sized; "
                  "5 = the eye goes first to the main element, then the rest in order."),
    ("layout", "Spacing and alignment: are margins generous, gaps consistent, and elements aligned on shared edges or a "
               "centre line, with balanced empty space? 1 = cramped, uneven or haphazard; 5 = calm, even, precise."),
    ("colour", "Colour: do the colours form a harmonious palette with good contrast, and is all text easy to read? "
               "1 = clashing or hard to read; 5 = harmonious, readable, intentional."),
    ("finish", "Finish: does it have the details a designer adds - chosen typefaces (not one default font), rounded "
               "corners, soft shadows or depth, gradients, decoration or illustration that fits the subject? "
               "1 = plain flat boxes and default text, like a wireframe; 5 = rich, polished details."),
    ("professional", "Overall: would this pass as finished, professional work you would publish or ship as a {kind}? "
                     "1 = clearly an unfinished mock-up; 3 = acceptable but plain; 5 = looks like a skilled designer made it."),
]


def export_png(shape_id):
    url = mcp_url()
    sid, _ = _post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "penpot-v2", "version": "1"}}})
    _post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    _, res = _post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                         "params": {"name": "export_shape", "arguments": {"shapeId": shape_id, "format": "png"}}}, sid)
    for c in res["result"]["content"]:
        if c.get("type") == "image":
            return base64.b64decode(c["data"])
    raise RuntimeError("Penpot exported no image")


def rate(png, question):
    body = dict(model=JUDGE, stream=False, options=dict(temperature=0, seed=1), messages=[dict(
        role="user", images=[base64.b64encode(png).decode()],
        content="You are a strict senior visual designer reviewing a design. " + question +
                " Be critical: most quick designs deserve 2 or 3. Reply with one digit, 1 to 5.")])
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        text = json.loads(r.read())["message"]["content"]
    m = re.search(r"[1-5]", text)
    return int(m.group()) if m else 1


def looks(png, kind):
    return [(name, rate(png, q.replace("{kind}", kind))) for name, q in CRITERIA]


def unload_judge():
    try:
        urllib.request.urlopen(urllib.request.Request(OLLAMA + "/api/generate", data=json.dumps({"model": JUDGE, "keep_alive": 0}).encode(),
                                                      headers={"Content-Type": "application/json"}), timeout=30).read()
    except Exception:   # noqa: BLE001
        pass


CRAFT_DUMP = """
const page = penpot.currentFile.pages.find(p => p.id === "%s");
const fills = s => (s.fills || []).map(f => f.fillColorGradient ? { g: f.fillColorGradient.stops.map(x => x.color.toUpperCase()) }
                                                                 : { c: (f.fillColor || "").toUpperCase(), o: f.fillOpacity ?? 1 });
return page.findShapes().filter(s => s.id !== "00000000-0000-0000-0000-000000000000").map(s => ({
  id: s.id, name: s.name, type: s.type, x: s.x, y: s.y, w: s.width, h: s.height, parent: s.parent ? s.parent.id : null,
  fills: fills(s), shadows: (s.shadows || []).filter(x => !x.hidden).length, radius: s.borderRadius || 0,
  font: s.type === "text" ? (s.fontId || s.fontFamily || "") : null, weight: s.type === "text" ? String(s.fontWeight) : null,
  size: s.type === "text" ? Number(s.fontSize) || null : null }));
"""
DEFAULT_FONTS = ("sourcesanspro", "source sans pro", "")


def _lum(hexc):
    r, g, b = (int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def craft(shapes, main_name):
    """Finish, measured on the design itself (a small vision judge could not tell plain from polished, 2026-11-30)."""
    by_id = {x["id"]: x for x in shapes}
    main = next(x for x in shapes if x["name"] == main_name and x["type"] == "board")
    def under(x):
        while x:
            if x["id"] == main["id"]:
                return True
            x = by_id.get(x["parent"])
        return False
    def decor(x):
        while x and x["id"] != main["id"]:
            if x["name"].lower().startswith("decor"):
                return True
            x = by_id.get(x["parent"])
        return False
    tree = [x for x in shapes if under(x)]
    texts = [x for x in tree if x["type"] == "text" and not decor(x)]
    solid = lambda x: next((f["c"] for f in x["fills"] if f.get("c") and f.get("o", 1) >= 0.5), None) or \
                      next((f["g"][0] for f in x["fills"] if f.get("g")), None)
    def background(t):   # the nearest solid shape behind the text: an ancestor, or a box it sits on
        cands = [x for x in tree if x is not t and x["type"] != "text" and solid(x) and x["x"] <= t["x"] + 0.5 and x["y"] <= t["y"] + 0.5
                 and x["x"] + x["w"] >= t["x"] + t["w"] - 0.5 and x["y"] + x["h"] >= t["y"] + t["h"] - 0.5]
        later = {x["id"]: i for i, x in enumerate(shapes)}
        cands.sort(key=lambda x: (x["w"] * x["h"]))
        return solid(cands[0]) if cands else "#FFFFFF"
    out = []
    styles = {(t["font"], t["weight"]) for t in texts}
    out.append(("typefaces", bool(texts) and any((t["font"] or "").lower() not in DEFAULT_FONTS and "sourcesans" not in (t["font"] or "").lower() for t in texts)
                and len(styles) >= 2, f"{len(styles)} text styles; fonts {sorted({t['font'] for t in texts})[:3]}"))
    sizes = [t["size"] for t in texts if t["size"]]
    need = SCALE.get(main_name)
    ratio = max(sizes) / min(sizes) if sizes else 0
    out.append(("type scale", need is None or ratio >= need - 0.01, f"largest/smallest text {ratio:.1f} (want {need or 'any'})"))
    deep = sum(x["shadows"] for x in tree) + sum(1 for x in tree for f in x["fills"] if f.get("g"))
    out.append(("depth", deep > 0, f"{deep} shadows or gradients"))
    boxes = [x for x in tree if x["type"] in ("rectangle", "board") and x is not main and not decor(x) and min(x["w"], x["h"]) >= 24]
    round_ = sum(1 for x in boxes if x["radius"] > 0)
    out.append(("corners", not boxes or round_ >= 0.7 * len(boxes), f"{round_}/{len(boxes)} boxes rounded"))
    bad = []
    for t in texts:
        fg = solid(t) or "#000000"
        need_c = 3.0 if (t["size"] or 0) >= 24 else 4.5
        c = _contrast(fg, background(t))
        if c < need_c:
            bad.append(f"{(t['name'] or '')[:20]} {c:.1f}")
    out.append(("contrast", not bad, "all text readable" if not bad else f"low contrast: {bad[:3]}"))
    m = min(24, 0.06 * min(main["w"], main["h"]))
    tight = [t["name"][:20] for t in texts if t["x"] - main["x"] < m - 0.5 or t["y"] - main["y"] < m - 0.5
             or main["x"] + main["w"] - (t["x"] + t["w"]) < m - 0.5 or main["y"] + main["h"] - (t["y"] + t["h"]) < m - 0.5]
    out.append(("margins", not tight, f"text at least {m:.0f} px from the edges" + (f" (too close: {tight[:3]})" if tight else "")))
    colours = {f["c"] for x in tree for f in x["fills"] if f.get("c")} | {c for x in tree for f in x["fills"] if f.get("g") for c in f["g"]}
    import colorsys
    hues = []
    for c in colours:
        if re.fullmatch(r"#[0-9A-F]{6}", c):
            h, l, sat = colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
            if sat >= 0.15 and 0.08 <= l <= 0.96:   # greys, near-black and near-white are free
                hues.append(h * 360)
    hues.sort()
    gaps = [(hues[(i + 1) % len(hues)] - hues[i]) % 360 for i in range(len(hues))] if len(hues) > 1 else []
    clusters = (sum(1 for g in gaps if g > 40) or 1) if hues else 0   # neighbouring hues (within 40 degrees) are one scheme
    limit = 6 if main_name == "Palette" else 3
    out.append(("palette", clusters <= limit, f"{clusters} hue groups (at most {limit}) from {len(colours)} colours"))
    return out


def run_hidden(task, workspace, timeout=None):
    n, total, out = run_spec(task, workspace)
    if total == 0 or not task.get("main"):
        return n, total, out
    try:
        shapes = json.loads(Path(workspace, "penpot-page.json").read_text())
        main = next(s for s in shapes if s["name"] == task["main"] and s["type"] == "board")
        try:
            Path(workspace, "design.png").write_bytes(export_png(main["id"]))   # for people to look at
        except Exception:   # noqa: BLE001
            pass
        info = PAGES.get(str(Path(workspace).resolve()))
        checks = craft(run_js(CRAFT_DUMP % info["page"]), task["main"])
    except Exception as e:   # noqa: BLE001 - no board, no looks
        return n, 2 * total, out + f"\nLOOKS 0/{total}: no main board to judge ({type(e).__name__}: {e})"[:400]
    earned = round(total * sum(ok for _, ok, _ in checks) / len(checks))
    out += f"\nLOOKS {earned}/{total} ({sum(ok for _, ok, _ in checks)}/{len(checks)} craft checks):\n" + \
        "\n".join(("ok   " if ok else "FAIL ") + f"{k}: {why}" for k, ok, why in checks)
    return n + earned, 2 * total, out


def run_spec(task, workspace, timeout=None):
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

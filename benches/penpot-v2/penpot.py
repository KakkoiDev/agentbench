#!/usr/bin/env python3
"""mini's penpot tool: design in Penpot (this Mac's design app) through Penpot's MCP server.

    python3 penpot.py guide                     Penpot's own guide to its API (read it once before designing)
    python3 penpot.py api Board [member]        the API documentation of a type (Board, Text, Fill, FlexLayout, ...)
    python3 penpot.py run design.js             run JavaScript in the open Penpot file (or `run -` to read stdin);
                                                the code's `return` value is printed as JSON
    python3 penpot.py export SHAPE_ID out.png   the shape as a PNG (out.svg: as SVG); 'page' exports the whole page
    python3 penpot.py link                      the address of the open Penpot file, for people on this Mac

Penpot's address with its MCP key comes from DROPBOX_PENPOT_URL (set by mini) or PENPOT_MCP_URL. Penpot must be
running with a connected tab (penpot-mcp-keeper). Written 2026-11-30.
"""
import base64, json, os, re, sys, urllib.error, urllib.request

URL = os.environ.get("DROPBOX_PENPOT_URL") or os.environ.get("PENPOT_MCP_URL") or ""
# In a DropBox design project, the project's Penpot file: penpot-mcp-keeper switches its tab to it first.
FILE, TEAM = os.environ.get("DROPBOX_PENPOT_FILE", ""), os.environ.get("DROPBOX_PENPOT_TEAM", "")
KEEPER = os.environ.get("PENPOT_KEEPER", "http://127.0.0.1:9011")
# Penpot sleeps when unused (penpot-mcp-keeper's on-demand.py): wake it, and switch files through it, first.
ON_DEMAND = os.environ.get("PENPOT_ON_DEMAND", "http://127.0.0.1:9010")
woken = False


def wake():
    """Start Penpot if it sleeps (about a minute) and wait until its tools answer. No-op where it is always on."""
    global woken
    if woken:
        return
    woken = True
    try:
        with urllib.request.urlopen(urllib.request.Request(ON_DEMAND + "/wake", data=b"", method="POST"), timeout=300) as r:
            r.read()
    except urllib.error.HTTPError as e:
        fail(f"UNAVAILABLE: Penpot could not start: {e.read().decode(errors='ignore')[:200]}")
    except OSError:
        pass   # no on-demand supervisor: Penpot is run by hand, always on


def use_project_file():
    wake()
    if not FILE:
        return
    body = json.dumps({"fileId": FILE, **({"teamId": TEAM} if TEAM else {})}).encode()
    try:
        try:   # through on-demand.py when it is there, else the keeper directly
            req = urllib.request.Request(ON_DEMAND + "/open", data=body, headers={"Content-Type": "application/json"})
            r = urllib.request.urlopen(req, timeout=300)
        except urllib.error.URLError as e:
            if isinstance(e, urllib.error.HTTPError):
                raise
            r = urllib.request.urlopen(urllib.request.Request(KEEPER + "/open", data=body, headers={"Content-Type": "application/json"}), timeout=180)
        with r:
            r.read()
    except urllib.error.HTTPError as e:
        fail(f"UNAVAILABLE: could not open this project's file: {e.read().decode(errors='ignore')[:200]}")
    except OSError as e:
        fail(f"UNAVAILABLE: penpot-mcp-keeper does not answer ({e})")


def fail(msg):
    sys.exit("PENPOT " + msg)


def post(body, sid=None):
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if sid:
        h["mcp-session-id"] = sid
    try:
        r = urllib.request.urlopen(urllib.request.Request(URL, data=json.dumps(body).encode(), headers=h), timeout=300)
    except urllib.error.HTTPError as e:
        fail(f"ERROR: HTTP {e.code}: {e.read().decode(errors='ignore')[:300]}")
    except OSError as e:
        fail(f"UNAVAILABLE: Penpot does not answer ({e}). Is it running (Colima, ~/Penpot)?")
    text = r.read().decode(errors="replace")
    m = re.search(r"^data: (.*)$", text, re.M)
    return r.headers.get("mcp-session-id"), (json.loads(m.group(1)) if m else (json.loads(text) if text.strip() else None))


def call(tool, args):
    if not URL:
        fail("UNAVAILABLE: no Penpot address with an MCP key (DROPBOX_PENPOT_URL / PENPOT_MCP_URL).")
    wake()
    sid, _ = post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "penpot.py", "version": "1"}}})
    post({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    _, res = post({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": args}}, sid)
    if not res or "result" not in res:
        fail("ERROR: " + json.dumps(res)[:500])
    return res["result"].get("content", []), res["result"].get("isError")


def text_of(content):
    return "\n".join(c.get("text", "") for c in content if c.get("type") == "text")


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd = a[0]
    if cmd in ("run", "export", "link"):
        use_project_file()
    if cmd == "guide":
        print(text_of(call("high_level_overview", {})[0]))
    elif cmd == "api" and len(a) >= 2:
        print(text_of(call("penpot_api_info", {"type": a[1], **({"member": a[2]} if len(a) > 2 else {})})[0]))
    elif cmd == "run" and len(a) >= 2:
        code = sys.stdin.read() if a[1] == "-" else open(a[1]).read()
        content, err = call("execute_code", {"code": code})
        out = text_of(content)
        print(out)
        if err or out.startswith("Tool execution failed"):
            sys.exit(1)
    elif cmd == "export" and len(a) >= 3:
        fmt = "svg" if a[2].lower().endswith(".svg") else "png"
        content, err = call("export_shape", {"shapeId": a[1], "format": fmt})
        for c in content:
            if c.get("type") == "image":
                open(a[2], "wb").write(base64.b64decode(c["data"]))
                print(f"saved {a[2]}")
                return
            if c.get("type") == "resource" and c.get("resource", {}).get("text"):
                open(a[2], "w").write(c["resource"]["text"])
                print(f"saved {a[2]}")
                return
        text = text_of(content)
        if fmt == "svg" and text.lstrip().startswith("<"):
            open(a[2], "w").write(text)
            print(f"saved {a[2]}")
            return
        fail("ERROR: no file in the answer: " + text[:300])
    elif cmd == "link":
        out = text_of(call("execute_code", {"code": "return { file: penpot.currentFile.id, page: penpot.currentPage.id, name: penpot.currentFile.name };"})[0])
        info = json.loads(out).get("result", {})
        base = URL.split("/mcp/")[0]
        print(f"{base}/#/workspace?file-id={info.get('file')}&page-id={info.get('page')}  ({info.get('name')})")
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main()

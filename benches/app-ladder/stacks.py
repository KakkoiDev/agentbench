"""The stack an app-ladder run must build with (2026-12-07, owner, after Laravel Go's beta: "htmx + go is famously a great
match ... always start projects with a laravel go project?" then "yes queue the A/B/C after tuning").

LADDER_STACK picks it (tasks.py reads it; unset or `any`: the model picks, as before, so earlier runs stay comparable):
  python      A: the house stack, Python 3.12 + FastAPI + Jinja2 + htmx + toolz
  go          B: plain Go (net/http, html/template) + htmx, with samber/lo and samber/mo for the functional style and
              modernc.org/sqlite (pure Go) if it wants a database
  laravel-go  C: Laravel Go (beta), starting from its own skeleton (laravel/go at LARAVEL_GO_TAG) switched to SQLite, its
              views (html/template) + htmx, no Inertia/React; its AGENTS.md, CLAUDE.md and skills stay in the project

The sandbox has no network, so `setup()` prepares everything beforehand under ~/.local/share/agentbench-ladder/go (a
Go SDK >= 1.27, the module downloads, the two skeletons) and warms a shared build cache. In the runs Go reads modules from
that download cache through GOPROXY=file://... into the run's own module cache, so nothing in the ladder folder is
written by a run. setup() downloads ~0.3 GB the first time (Go SDK ~75 MB, modules, the skeleton's npm packages for its
one frontend build): the stack_abc job runs it when it starts, after the tuning jobs.

    .venv/bin/python benches/app-ladder/stacks.py setup     prepare (idempotent)
    .venv/bin/python benches/app-ladder/stacks.py check     what is ready
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

LADDER = Path.home() / '.local/share/agentbench-ladder'
GO = LADDER / 'go'
SDK = GO / 'sdk'                       # GOROOT
DOWNLOADS = GO / 'mod'                 # the setup's GOMODCACHE; runs read its cache/download as a file proxy
SKELETONS = LADDER / 'stacks'
BUILD_CACHE = Path('/private/tmp/agentbench-gocache')   # shared, writable in the sandbox; content-addressed, safe to share
LARAVEL_GO_REPO = 'https://github.com/laravel/go'
LARAVEL_GO_TAG = 'v0.1.1'              # the beta tested (2026-12-03); pinned so A/B/C reruns build on the same framework
GO_LIBS = ['github.com/samber/lo@latest', 'github.com/samber/mo@latest', 'modernc.org/sqlite@latest']
MIN_GO = (1, 27)                       # Laravel Go needs 1.27; plain Go uses the same SDK, so B and C differ only in the framework

GO_ENV = {'GOROOT': str(SDK), 'GOPATH': '{tmp}/gopath', 'GOMODCACHE': '{tmp}/gopath/pkg/mod', 'GOCACHE': str(BUILD_CACHE),
          'GOPROXY': f'file://{DOWNLOADS}/cache/download', 'GOSUMDB': 'off', 'GOFLAGS': '-mod=mod', 'GOTOOLCHAIN': 'local',
          'GOTELEMETRY': 'off', 'CGO_ENABLED': '0'}

HOUSE = """
## Stack for this run (required)

Build it with the house stack: Python 3.12 + FastAPI (uvicorn), Jinja2 templates and htmx for the page, in a functional
style (pure functions, data in and out, side effects such as files and HTTP only at the edges; toolz is there). This
replaces "any language or stack" above.
"""

PLAIN_GO = f"""
## Stack for this run (required)

Build it in Go: the standard library's `net/http` and `html/template`, htmx for the page, in a functional style (pure
functions, data in and out, side effects such as files and HTTP only at the edges). This replaces "any language or stack"
above. The project already has a `go.mod` (module `app`) that requires, all already downloaded:
- `github.com/samber/lo` (Map, Filter, Reduce, GroupBy, ... with generics) and `github.com/samber/mo` (Option, Result)
- `modernc.org/sqlite` (pure Go SQLite, driver name `sqlite`), if you want a database; plain files are fine too
Go is `go` on PATH (Go {'.'.join(map(str, MIN_GO))} or later). No network: only these modules (and the standard library) can be used.
`start.sh` can build and run, e.g. `go build -o app . && exec ./app`.
"""

LARAVEL = f"""
## Stack for this run (required)

Build it with Laravel Go (the beta, {LARAVEL_GO_TAG}): the project folder already holds a new Laravel Go application
(switched to SQLite), with its AGENTS.md and its skills under `.agents/skills`: read them first. Use its views
(`resources/views`, Go's html/template) with htmx for the page, not Inertia or React (no npm packages can be installed;
the starter's frontend is already built). Functional style where the framework allows (pure functions, side effects at
the edges). This replaces "any language or stack" above.
Go is `go` on PATH; no network: only the modules already in `go.mod` can be used.
Laravel Go listens on `SERVER_HOST`:`SERVER_PORT` (defaults 127.0.0.1:8000) and reads `DATABASE_URL`
(e.g. `sqlite:/path/to/file.sqlite`): `start.sh` maps the contract's `PORT` and `DATA_DIR` onto them, e.g.
`export SERVER_PORT="$PORT" DATABASE_URL="sqlite:$DATA_DIR/app.sqlite"; go build -o app . && ./app migrate --force && exec ./app`
(the migrations must run on every start: the starter's own tables, such as sessions, live in that database too).
"""

STACKS = {
    'python': dict(name='A: FastAPI + htmx (house stack)', note=HOUSE, env={}, path=[], skeleton=None, start_timeout=60),
    'go': dict(name='B: Go stdlib + htmx + lo/mo', note=PLAIN_GO, env=GO_ENV, path=[str(SDK / 'bin')], skeleton=SKELETONS / 'go',
               start_timeout=240),
    'laravel-go': dict(name=f'C: Laravel Go {LARAVEL_GO_TAG} + htmx', note=LARAVEL, env=GO_ENV, path=[str(SDK / 'bin')],
                       skeleton=SKELETONS / 'laravel-go', start_timeout=240),
}


def current():
    """The stack of this run: LADDER_STACK, or None (any stack: the model picks)."""
    s = os.environ.get('LADDER_STACK', 'any')
    if s in ('', 'any'):
        return None
    if s not in STACKS:
        raise SystemExit(f'LADDER_STACK={s}: one of any, {", ".join(STACKS)}')
    return STACKS[s]


def copy_skeleton(stack, dest):
    if stack and stack['skeleton']:
        if not (stack['skeleton'] / 'go.mod').exists():
            raise SystemExit(f"{stack['skeleton']} is missing: run benches/app-ladder/stacks.py setup")
        shutil.copytree(stack['skeleton'], dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns('node_modules', '.git'))


def resolved_env(stack, tmp):
    return {k: v.replace('{tmp}', str(tmp)) for k, v in (stack or {}).get('env', {}).items()}


# --- setup ------------------------------------------------------------------------------------------------------------

def _version(v):
    return tuple(int(x) for x in re.findall(r'\d+', v)[:3])


def go_bin():
    return SDK / 'bin/go'


def setup_env(extra=None):
    """For the setup itself: real network, the ladder's module cache written."""
    env = dict(os.environ, GOROOT=str(SDK), GOPATH=str(GO / 'gopath'), GOMODCACHE=str(DOWNLOADS), GOCACHE=str(BUILD_CACHE),
               GOTOOLCHAIN='local', GOTELEMETRY='off', CGO_ENABLED='0', GOFLAGS='-mod=mod',
               PATH=f"{SDK / 'bin'}:{os.environ.get('PATH', '')}")
    env.pop('GOPROXY', None)
    env.update(extra or {})
    return env


def run(cmd, cwd, env=None):
    print('$', ' '.join(map(str, cmd)), f'(in {cwd})', flush=True)
    subprocess.run(list(map(str, cmd)), cwd=cwd, env=env or setup_env(), check=True)


def setup_sdk():
    if go_bin().exists():
        v = subprocess.run([go_bin(), 'env', 'GOVERSION'], capture_output=True, text=True, env=setup_env()).stdout.strip()
        if _version(v) >= MIN_GO:
            print('Go SDK ready:', v)
            return
    rel = json.load(urllib.request.urlopen('https://go.dev/dl/?mode=json', timeout=60))
    pick = next(r for r in rel if r.get('stable') and _version(r['version']) >= MIN_GO)
    f = next(x for x in pick['files'] if x['os'] == 'darwin' and x['arch'] == 'arm64' and x['kind'] == 'archive')
    print(f"downloading {f['filename']} ({f['size'] // 1_000_000} MB)", flush=True)
    with tempfile.TemporaryDirectory() as t:
        arc = Path(t) / f['filename']
        urllib.request.urlretrieve('https://go.dev/dl/' + f['filename'], arc)
        if hashlib.sha256(arc.read_bytes()).hexdigest() != f['sha256']:
            raise SystemExit(f"{f['filename']}: checksum mismatch")
        with tarfile.open(arc) as tf:
            tf.extractall(t, filter='data')
        shutil.rmtree(SDK, ignore_errors=True)
        SDK.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(Path(t) / 'go'), SDK)
    print('Go SDK ready:', pick['version'])


PROBE = '''package main

import (
	"database/sql"
	"fmt"
	"html/template"
	"net/http"

	"github.com/samber/lo"
	"github.com/samber/mo"
	_ "modernc.org/sqlite"
)

// warms the shared build cache (deleted after setup; the model writes its own main.go)
func main() {
	_ = template.New("x")
	_ = http.NewServeMux()
	db, _ := sql.Open("sqlite", ":memory:")
	defer db.Close()
	fmt.Println(lo.Map([]int{1, 2}, func(x, _ int) int { return x * 2 }), mo.Some(1).OrElse(0))
}
'''


def setup_plain_go():
    d = SKELETONS / 'go'
    if (d / 'go.sum').exists():
        print('plain Go skeleton ready')
        return
    d.mkdir(parents=True, exist_ok=True)
    (d / 'go.mod').write_text(f'module app\n\ngo {MIN_GO[0]}.{MIN_GO[1]}\n')
    run([go_bin(), 'get', *GO_LIBS], d)
    (d / 'main.go').write_text(PROBE)
    run([go_bin(), 'build', '-o', '/dev/null', '.'], d)   # warm the build cache (modernc sqlite takes a while to compile)
    (d / 'main.go').unlink()
    print('plain Go skeleton ready:', (d / 'go.mod').read_text())


def setup_laravel():
    d = SKELETONS / 'laravel-go'
    if (d / '.ladder-ready').exists():
        print('Laravel Go skeleton ready')
        return
    shutil.rmtree(d, ignore_errors=True)
    d.parent.mkdir(parents=True, exist_ok=True)
    run(['git', 'clone', '--depth', '1', '--branch', LARAVEL_GO_TAG, LARAVEL_GO_REPO, d], d.parent)
    shutil.rmtree(d / '.git', ignore_errors=True)
    app_go = d / 'bootstrap/app.go'
    src = app_go.read_text()
    if 'postgres.Driver' in src:   # the starter defaults to PostgreSQL; the ladder's state lives in DATA_DIR: SQLite
        src = src.replace('postgres.Driver', 'sqlite.Driver')
        src = re.sub(r'"go\.laravel\.com/db/postgres"', '"go.laravel.com/db/sqlite"', src)
        app_go.write_text(src)
    run([go_bin(), 'mod', 'tidy'], d)
    run([go_bin(), 'mod', 'download', 'all'], d)
    if (d / 'package.json').exists():   # the starter's own frontend, built once (the runs have no npm)
        run(['npm', 'ci' if (d / 'package-lock.json').exists() else 'install'], d, env=dict(os.environ))
        run(['npm', 'run', 'build'], d, env=dict(os.environ))
    run([go_bin(), 'build', '-o', 'app', '.'], d)   # also warms the build cache
    env_file = d / '.env'
    if not env_file.exists() and (d / '.env.example').exists():
        shutil.copy(d / '.env.example', env_file)
    # the encryption key (without it every page answers 500); key:generate opens the database, so give it a throwaway SQLite
    with tempfile.TemporaryDirectory() as t:
        r = subprocess.run([d / 'app', 'key:generate'], cwd=d, capture_output=True, text=True,
                           env=setup_env({'DATABASE_URL': f'sqlite:{t}/key.sqlite'}))
        if r.returncode:
            raise SystemExit(f'laravel-go key:generate failed: {r.stdout[-500:]}{r.stderr[-500:]}')
        # check: a fresh database, migrated, serves / with 200 (what start.sh has to do in every run)
        env = setup_env({'DATABASE_URL': f'sqlite:{t}/check.sqlite', 'SERVER_PORT': '18096'})
        subprocess.run([d / 'app', 'migrate', '--force'], cwd=d, env=env, check=True, capture_output=True)
        p = subprocess.Popen([d / 'app'], cwd=d, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            import time
            code = None
            for _ in range(50):
                try:
                    code = urllib.request.urlopen('http://127.0.0.1:18096/', timeout=2).status
                    break
                except urllib.error.HTTPError as e:
                    code = e.code
                    break
                except OSError:
                    time.sleep(0.2)
        finally:
            p.terminate()
            p.wait(10)
        if code != 200:
            raise SystemExit(f'laravel-go starter: GET / answered {code} after migrate')
    (d / 'app').unlink(missing_ok=True)
    (d / '.ladder-ready').write_text(LARAVEL_GO_TAG + '\n')
    print('Laravel Go skeleton ready')


def offline_check():
    """Each Go skeleton builds the way a run builds it: no network, modules only from the file proxy."""
    for name in ('go', 'laravel-go'):
        s = STACKS[name]
        with tempfile.TemporaryDirectory() as t:
            ws = Path(t) / 'ws'
            ws.mkdir()
            copy_skeleton(s, ws)
            if name == 'go':
                (ws / 'main.go').write_text(PROBE)
            env = dict(os.environ, **resolved_env(s, t), PATH=f"{SDK / 'bin'}:/usr/bin:/bin")
            r = subprocess.run([go_bin(), 'build', '-o', 'app', '.'], cwd=ws, env=env, capture_output=True, text=True)
            print(f"{name}: offline build {'OK' if r.returncode == 0 else 'FAILED'}", r.stderr[-1500:] if r.returncode else '', flush=True)
            if r.returncode:
                return False
    return True


def setup():
    BUILD_CACHE.mkdir(parents=True, exist_ok=True)
    setup_sdk()
    setup_plain_go()
    setup_laravel()
    if not offline_check():
        raise SystemExit('a Go skeleton does not build offline: see above')


def check():
    print('Go SDK:', subprocess.run([go_bin(), 'env', 'GOVERSION'], capture_output=True, text=True, env=setup_env()).stdout.strip() if go_bin().exists() else 'missing')
    print('plain Go skeleton:', 'ready' if (SKELETONS / 'go/go.sum').exists() else 'missing')
    print('Laravel Go skeleton:', 'ready' if (SKELETONS / 'laravel-go/.ladder-ready').exists() else 'missing')


if __name__ == '__main__':
    {'setup': setup, 'check': check}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()

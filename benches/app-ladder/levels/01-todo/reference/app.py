import json
import os
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import todos

HERE = Path(__file__).parent
DATA = Path(os.environ.get('DATA_DIR', HERE / 'data'))
STORE = DATA / 'todos.json'

app = FastAPI()
app.mount('/static', StaticFiles(directory=HERE / 'static'), name='static')
templates = Jinja2Templates(directory=HERE / 'templates')


def load():
    try:
        return json.loads(STORE.read_text())
    except (OSError, ValueError):
        return todos.empty()


def save(state):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix('.tmp')
    tmp.write_text(json.dumps(state))
    tmp.replace(STORE)


def back(request):
    f = request.query_params.get('filter')
    return RedirectResponse(f'/?filter={todos.normalize_filter(f)}' if f else '/', status_code=303)


def change(tid, fn):
    state = load()
    if not todos.find(state, tid):
        raise HTTPException(404, 'no such todo')
    save(fn(state))


@app.get('/')
def index(request: Request, filter: str = 'all'):
    state, f = load(), todos.normalize_filter(filter)
    return templates.TemplateResponse(request, 'index.html', dict(todos=todos.visible(state, f), filter=f,
                                                                    items_left=todos.items_left(state)))


@app.post('/todos')
def add(request: Request, text: str = Form('')):
    save(todos.add(load(), text))
    return back(request)


@app.post('/todos/{tid}/toggle')
def toggle(request: Request, tid: str):
    change(tid, lambda s: todos.toggle(s, tid))
    return back(request)


@app.post('/todos/{tid}/delete')
def delete(request: Request, tid: str):
    change(tid, lambda s: todos.delete(s, tid))
    return back(request)


@app.post('/todos/{tid}/edit')
def edit(request: Request, tid: str, text: str = Form('')):
    change(tid, lambda s: todos.edit(s, tid, text))
    return back(request)

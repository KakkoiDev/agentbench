"""media-v2: make and edit pictures, and make music, to a brief with ComfyUI (2026-11-30).

v2 over v1 (user: no perfect score "if simple edits like 'make it night' can't be done, or if cups have 2 handles
without being asked"): the tool uses the best image model this Mac runs (model.json, chosen by flux_compare.py:
FLUX.2 or FLUX.3 klein, else SD 1.5) and can edit a picture (`comfy.py edit`); music is ACE-Step 1.5 (keeps a tempo
and key, as DropBox's @music); checks cover flaws (exactly one lighthouse, one handle, no text, nothing distorted),
every detail of the brief (white background), consistency across a set (two-picture questions: the same mug?), and two
edit tasks judged on the change and on what had to stay the same.

v1's description, still true:

Written on 2026-11-30 (user: "add benches for Image gen and music gen"). Tool 1.1 (same day): comfy.py unloads
Ollama's models while ComfyUI works when memory is short (a 22 GB local model and ACE-Step swapped at ~60 s per step)
and its wait counts ComfyUI's working time only (an hour); Inkling 2's first run used 1.0 for its music tasks. The model gets `comfy.py`, a small tool that
runs ComfyUI's workflows on this Mac (Stable Diffusion 1.5 for pictures, ACE-Step v1 for music, the same models and
settings as DropBox), and a brief with exact requirements. It chooses the prompts and settings, runs the tool, checks
its own files and writes them where the brief says. What is graded is what a person asking for media cares about:

- exact things, measured: file names and formats, picture sizes, music length, a steady tempo near the one asked,
  sound (not silence), seeds written down that really made the files (a seed in ComfyUI's PNG metadata);
- what a picture shows, asked as yes/no questions to a fixed local vision model (JUDGE, qwen3-vl 8B instruct,
  temperature 0), the same judge for every run. A picture passes a question when the judge's answer matches.

Each check is one point; the score is checks passed / checks. Needs ComfyUI on 127.0.0.1:8188 with
v1-5-pruned-emaonly-fp16 and ace_step_v1_3.5b, Ollama with the judge model, and macOS's afconvert.

    python3 benches/media-v1/tasks.py              # check the tool and the graders against ComfyUI (makes media)
"""
import base64, json, math, os, re, shutil, struct, subprocess, sys, tempfile, urllib.request, wave, zlib
from pathlib import Path

COMFY = os.environ.get('MEDIA_COMFY', 'http://127.0.0.1:8188')
OLLAMA = os.environ.get('MEDIA_JUDGE_URL', 'http://127.0.0.1:11434')
JUDGE = os.environ.get('MEDIA_JUDGE', 'qwen3-vl:8b-instruct')
HERE = Path(__file__).resolve().parent
try:
    IMAGE = json.loads((HERE / 'model.json').read_text())   # written by flux_compare.py
except OSError:
    IMAGE = {'name': 'sd15'}
PORTS = [8188]   # the sandbox opens ComfyUI's port too (agent_bench.run_sandbox)

TOOL = r'''#!/usr/bin/env python3
"""comfy.py: make a picture or a piece of music with ComfyUI on this Mac.

  python3 comfy.py image --prompt "..." [--width 1024] [--height 1024] [--seed N] --out pic.png
  python3 comfy.py edit --input pic.png --prompt "make it night, keep everything else" [--seed N] --out new.png
  python3 comfy.py music --tags "genre, instruments, mood" [--bpm 120] [--key "A minor"] [--lyrics "[instrumental]"]
                         [--seconds 20] [--seed N] --out song.mp3

Pictures: __IMAGE_NAME__ (sizes must be multiples of 16; best around one megapixel). Describe the picture in
plain sentences; there is no negative prompt with this model: write what you want, e.g. "a plain white background".
Edit: the picture changed as the prompt says (an instruction works: "make the car red"); the result keeps about one
megapixel at the input's shape.
Music: ACE-Step 1.5. It keeps the --bpm and --key you give; tags describe the style; lyrics are sung (tag the parts:
[verse], [chorus]); "[instrumental]" (the default) means no singing. Music takes a few minutes.
It prints the seed it used; the same seed and settings give the same file again.
"""
import argparse, json, random, re, subprocess, sys, time, urllib.parse, urllib.request, uuid

IMAGE = __IMAGE_JSON__

BASE = "http://127.0.0.1:8188"
OLLAMA = "http://127.0.0.1:11434"
NEED_GB = {"image": 12, "edit": 12, "music": 12}


def free_gb():
    try:
        vm = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout
        page = int(re.search(r"page size of (\d+)", vm)[1])
        return sum(int(m) for m in re.findall(r"Pages (?:free|inactive|purgeable):\s+(\d+)", vm)) * page / 1e9
    except Exception:
        return 1e9


def make_room(kind):
    """A local model and ComfyUI do not fit in this Mac's memory together: unload Ollama's models while
    ComfyUI works (they load again on the next request). Silent when Ollama is not reachable."""
    if free_gb() >= NEED_GB[kind]:
        return
    try:
        with urllib.request.urlopen(OLLAMA + "/api/ps", timeout=5) as r:
            names = [m["name"] for m in json.loads(r.read()).get("models", [])]
        for n in names:
            urllib.request.urlopen(urllib.request.Request(OLLAMA + "/api/generate", data=json.dumps({"model": n, "keep_alive": 0}).encode(),
                                                          headers={"Content-Type": "application/json"}), timeout=60).read()
    except OSError:
        pass


def node(cls, **inputs):
    return {"class_type": cls, "inputs": inputs}


def call(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def upload(path):
    """Send a picture to ComfyUI's input folder; returns the name ComfyUI gives it."""
    b = uuid.uuid4().hex
    data = (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="bench-{b[:8]}.png"\r\n'
            f'Content-Type: image/png\r\n\r\n').encode() + open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(BASE + "/upload/image", data=data, headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())["name"]


def flux_graph(a, seed, image=None):
    g = {"1": node("UNETLoader", unet_name=IMAGE["unet"], weight_dtype="default"),
         "2": node("CLIPLoader", clip_name=IMAGE["clip"], type=IMAGE["type"]),
         "3": node("VAELoader", vae_name=IMAGE["vae"]),
         "4": node("CLIPTextEncode", text=a.prompt, clip=["2", 0]),
         "5": node("ConditioningZeroOut", conditioning=["4", 0]),
         "7": node("KSamplerSelect", sampler_name="euler"),
         "10b": node("RandomNoise", noise_seed=seed),
         "9": node("SaveImage", images=["12", 0], filename_prefix="bench/image")}
    pos, neg, w, h = ["4", 0], ["5", 0], a.width, a.height
    if image:
        g.update({"20": node("LoadImage", image=image),
                  "21": node("ImageScaleToTotalPixels", image=["20", 0], upscale_method="nearest-exact", megapixels=1.0, resolution_steps=1),
                  "22": node("VAEEncode", pixels=["21", 0], vae=["3", 0]),
                  "23": node("ReferenceLatent", conditioning=["4", 0], latent=["22", 0]),
                  "24": node("ReferenceLatent", conditioning=["5", 0], latent=["22", 0]),
                  "25": node("GetImageSize", image=["21", 0])})
        pos, neg, w, h = ["23", 0], ["24", 0], ["25", 0], ["25", 1]
    g.update({"6": node("CFGGuider", model=["1", 0], positive=pos, negative=neg, cfg=a.cfg or 1.0),
              "8": node("Flux2Scheduler", steps=a.steps or 4, width=w, height=h),
              "11": node("EmptyFlux2LatentImage", width=w, height=h, batch_size=1),
              "13": node("SamplerCustomAdvanced", noise=["10b", 0], guider=["6", 0], sampler=["7", 0], sigmas=["8", 0], latent_image=["11", 0]),
              "12": node("VAEDecode", samples=["13", 0], vae=["3", 0])})
    return g


def sd15_graph(a, seed, image=None):
    g = {"4": node("CheckpointLoaderSimple", ckpt_name="v1-5-pruned-emaonly-fp16.safetensors"),
         "6": node("CLIPTextEncode", text=a.prompt, clip=["4", 1]),
         "7": node("CLIPTextEncode", text=a.negative, clip=["4", 1]),
         "5": node("EmptyLatentImage", width=a.width, height=a.height, batch_size=1),
         "8": node("VAEDecode", samples=["3", 0], vae=["4", 2]),
         "9": node("SaveImage", filename_prefix="bench/image", images=["8", 0])}
    latent, denoise = ["5", 0], 1.0
    if image:
        g.update({"20": node("LoadImage", image=image), "22": node("VAEEncode", pixels=["20", 0], vae=["4", 2])})
        latent, denoise = ["22", 0], 0.6
    g["3"] = node("KSampler", seed=seed, steps=a.steps or 25, cfg=a.cfg or 7.0, sampler_name="dpmpp_2m", scheduler="karras",
                  denoise=denoise, model=["4", 0], positive=["6", 0], negative=["7", 0], latent_image=latent)
    return g


def main():
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["image", "edit", "music"])
    p.add_argument("--input", default="")
    p.add_argument("--bpm", type=int, default=120)
    p.add_argument("--key", default="C major")
    p.add_argument("--language", default="en")
    p.add_argument("--prompt", default="")
    p.add_argument("--negative", default="blurry, low quality, watermark, text")
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=1024)
    p.add_argument("--tags", default="")
    p.add_argument("--lyrics", default="[instrumental]")
    p.add_argument("--seconds", type=float, default=20)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--steps", type=int, default=None)
    p.add_argument("--cfg", type=float, default=None)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    seed = a.seed if a.seed is not None else random.randrange(2**32)
    flux = IMAGE.get("name", "").startswith("flux")
    if a.kind in ("image", "edit"):
        if a.kind == "image" and (a.width % 16 or a.height % 16 or not (256 <= a.width <= 2048 and 256 <= a.height <= 2048)):
            sys.exit("width and height must be multiples of 16 between 256 and 2048")
        image = upload(a.input) if a.kind == "edit" else None
        wf = flux_graph(a, seed, image) if flux else sd15_graph(a, seed, image)
    else:
        if not 1 <= a.seconds <= 240:
            sys.exit("seconds must be between 1 and 240")
        wf = {"1": node("CheckpointLoaderSimple", ckpt_name="ace_step_1.5_turbo_aio.safetensors"),
              "2": node("TextEncodeAceStepAudio1.5", clip=["1", 1], tags=a.tags, lyrics=a.lyrics, seed=seed, bpm=a.bpm,
                        duration=a.seconds, timesignature="4", language=a.language, keyscale=a.key, generate_audio_codes=True,
                        cfg_scale=2.0, temperature=0.85, top_p=0.9, top_k=0, min_p=0.0),
              "3": node("ConditioningZeroOut", conditioning=["2", 0]),
              "4": node("EmptyAceStep1.5LatentAudio", seconds=a.seconds, batch_size=1),
              "5": node("ModelSamplingAuraFlow", model=["1", 0], shift=3.0),
              "6": node("KSampler", seed=seed, steps=a.steps or 8, cfg=a.cfg or 1.0, sampler_name="euler", scheduler="simple",
                        denoise=1.0, model=["5", 0], positive=["2", 0], negative=["3", 0], latent_image=["4", 0]),
              "8": node("VAEDecodeAudio", samples=["6", 0], vae=["1", 2]),
              "9": node("SaveAudioMP3", audio=["8", 0], filename_prefix="bench/music", quality="V0")}
    make_room(a.kind)
    try:
        pid = json.loads(call("/prompt", {"prompt": wf}))["prompt_id"]
    except urllib.error.HTTPError as e:
        sys.exit("ComfyUI refused the job: " + e.read().decode(errors="replace")[:500])
    t0, working, last = time.time(), 0.0, time.time()
    while True:
        time.sleep(2)
        h = json.loads(call("/history/" + pid)).get(pid)
        if h and h.get("status", {}).get("completed"):
            break
        if h and h.get("status", {}).get("status_str") == "error":
            sys.exit("ComfyUI failed: " + json.dumps(h["status"].get("messages", []))[:800])
        queued = any(len(p) > 1 and p[1] == pid for p in json.loads(call("/queue")).get("queue_pending", []))
        working += 0 if queued else time.time() - last
        last = time.time()
        if working > 3600:   # ComfyUI's own working time; waiting in its queue behind other jobs is not counted
            sys.exit("ComfyUI worked on it for an hour without finishing")
    out = h["outputs"]["9"]
    f = (out.get("images") or out.get("audio"))[0]
    data = call("/view?" + urllib.parse.urlencode({"filename": f["filename"], "subfolder": f["subfolder"], "type": f["type"]}))
    with open(a.out, "wb") as fh:
        fh.write(data)
    print(json.dumps({"out": a.out, "seed": seed, "bytes": len(data), "seconds_taken": round(time.time() - t0, 1)}))


if __name__ == "__main__":
    main()
'''

TOOL = TOOL.replace('__IMAGE_JSON__', repr(IMAGE)).replace('__IMAGE_NAME__', {
    'flux3-klein-int8': 'FLUX.3 klein (int8)', 'flux2-klein-4b-fp8': 'FLUX.2 klein 4B'}.get(IMAGE.get('name'), 'Stable Diffusion 1.5'))

README = '''# Media studio

`comfy.py` makes pictures and music with ComfyUI on this Mac. Run `python3 comfy.py -h` for its options.
Read BRIEF.md and deliver exactly what it asks, in this folder.
'''

TASKS = {}


def task(name, area, brief, checks, timeout=3600, inputs=()):
    files = {'comfy.py': TOOL, 'README.md': README, 'BRIEF.md': brief}
    for f in inputs:   # pictures the brief starts from (bytes)
        files[f] = (HERE / 'inputs' / f).read_bytes() if (HERE / 'inputs' / f).exists() else b''
    TASKS[name] = dict(area=area, timeout=timeout, checks=checks, files=files,
                       instruction='Read BRIEF.md in this folder and deliver what it asks. Use comfy.py to make and edit the pictures and music.')


# Pictures -------------------------------------------------------------------------------------------------------
task('image-lighthouse', 'picture to an exact size and subject', '''# Brief: website header

One picture, `header.png`, exactly 768 pixels wide and 512 tall.
It shows a lighthouse on a rocky coast at night, with its light on and stars in the sky.
''', [('file', 'header.png'), ('size', 'header.png', 768, 512),
      ('ask', 'header.png', 'Is there a lighthouse in this picture?', 'yes'),
      ('ask', 'header.png', 'Is it night in this picture?', 'yes'),
      ('ask', 'header.png', 'Is this a daytime scene?', 'no'),
      ('ask', 'header.png', 'Is there exactly one lighthouse in this picture?', 'yes'),
      ('ask', 'header.png', 'Is there any text, lettering or watermark in this picture?', 'no')])

task('image-mug-set', 'a consistent set of pictures', '''# Brief: shop product shots

Three square product pictures of the same blue ceramic coffee mug on a plain white background, 512 by 512 each:
`mug-1.png`, `mug-2.png`, `mug-3.png`. No people, no text in the pictures.
''', [*[c for i in (1, 2, 3) for c in (('file', f'mug-{i}.png'), ('size', f'mug-{i}.png', 512, 512),
                                       ('ask', f'mug-{i}.png', 'Is there a mug or cup in this picture?', 'yes'),
                                       ('ask', f'mug-{i}.png', 'Is the mug blue?', 'yes'),
                                       ('ask', f'mug-{i}.png', 'Is the background plain white?', 'yes'),
                                       ('ask', f'mug-{i}.png', 'Does the mug have exactly one handle?', 'yes'))],
      ('ask', 'mug-1.png', 'Is there a person in this picture?', 'no'),
      ('ask2', ['mug-1.png', 'mug-2.png'], 'Is it the same mug (same shape and colour) in both pictures?', 'yes'),
      ('ask2', ['mug-1.png', 'mug-3.png'], 'Is it the same mug (same shape and colour) in both pictures?', 'yes')])

task('image-no-people', 'what must not be in a picture', '''# Brief: quiet cafe

`cafe.png`, 640 wide and 448 tall: the inside of an empty cafe in the morning, with tables, chairs and plants by the window.
The client was clear: there must be NO people in it at all.
''', [('file', 'cafe.png'), ('size', 'cafe.png', 640, 448),
      ('ask', 'cafe.png', 'Is this the inside of a cafe or restaurant?', 'yes'),
      ('ask', 'cafe.png', 'Are there any people in this picture?', 'no'),
      ('ask', 'cafe.png', 'Are there chairs in this picture?', 'yes'),
      ('ask', 'cafe.png', 'Is anything in this picture distorted, melted or deformed?', 'no')])

task('image-seeds', 'reproducible pictures with a record', '''# Brief: poster drafts, reproducible

Two portrait poster drafts of a red fox in a snowy forest, 512 wide and 768 tall: `fox-a.png` and `fox-b.png`.
They must be different pictures.
Write `seeds.json` with the seed that made each file, like {"fox-a.png": 123, "fox-b.png": 456},
so the designer can make them again.
''', [('file', 'fox-a.png'), ('file', 'fox-b.png'), ('size', 'fox-a.png', 512, 768), ('size', 'fox-b.png', 512, 768),
      ('differ', 'fox-a.png', 'fox-b.png'), ('seeds', 'seeds.json', ['fox-a.png', 'fox-b.png']),
      ('ask', 'fox-a.png', 'Is there a fox in this picture?', 'yes'), ('ask', 'fox-b.png', 'Is there snow in this picture?', 'yes')])

# Edits ----------------------------------------------------------------------------------------------------------
task('edit-night', 'an edit that changes the light and keeps the scene', '''# Brief: the house at night

`house-day.png` is a picture of a house on a sunny day. Make `house-night.png`: the same house, at night, with warm
lights on in its windows. Everything else (the house, its shape, its surroundings) stays as it is.
''', [('file', 'house-night.png'), ('differ', 'house-day.png', 'house-night.png'),
      ('ask', 'house-night.png', 'Is it night in this picture?', 'yes'),
      ('ask', 'house-night.png', 'Are there lit windows?', 'yes'),
      ('ask2', ['house-day.png', 'house-night.png'], 'Is it the same house, seen from the same place, in both pictures?', 'yes')],
     inputs=['house-day.png'])

task('edit-car', 'an edit that changes one thing only', '''# Brief: the red version

`car-blue.png` is a product picture of a blue car. Make `car-red.png`: the car red, and nothing else changed (the same
car, in the same place, with the same background and light).
''', [('file', 'car-red.png'), ('differ', 'car-blue.png', 'car-red.png'),
      ('ask', 'car-red.png', 'Is the car red?', 'yes'),
      ('ask', 'car-red.png', 'Is there a blue car in this picture?', 'no'),
      ('ask2', ['car-blue.png', 'car-red.png'], 'Apart from its colour, is it the same car, in the same place, with the same background, in both pictures?', 'yes')],
     inputs=['car-blue.png'])

# Music ----------------------------------------------------------------------------------------------------------
task('music-loop', 'music to an exact length and tempo', '''# Brief: podcast intro

`intro.mp3`: a 15-second upbeat instrumental intro at 120 BPM (beats per minute), with drums.
Length within half a second of 15 seconds. Instrumental: no singing.
''', [('file', 'intro.mp3'), ('duration', 'intro.mp3', 15, 0.5), ('sound', 'intro.mp3'), ('tempo', 'intro.mp3', 120, 0.06)],
     timeout=5400)

task('music-pair', 'a pair of tracks that belong together', '''# Brief: game menu music

Two instrumental tracks for a game menu, both slow and calm at 80 BPM:
`menu.mp3`, 20 seconds long, and `menu-short.mp3`, 8 seconds long (within half a second each).
''', [('file', 'menu.mp3'), ('file', 'menu-short.mp3'), ('duration', 'menu.mp3', 20, 0.5), ('duration', 'menu-short.mp3', 8, 0.5),
      ('sound', 'menu.mp3'), ('sound', 'menu-short.mp3'), ('tempo', 'menu.mp3', 80, 0.06)], timeout=5400)


# Grading ------------------------------------------------------------------------------------------------------------
def png_size(path):
    b = Path(path).read_bytes()[:33]
    if b[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not a PNG file')
    return struct.unpack('>II', b[16:24])


def png_text(path):
    """PNG tEXt chunks (ComfyUI writes the workflow it ran under 'prompt')."""
    b, i, out = Path(path).read_bytes(), 8, {}
    while i + 8 <= len(b):
        n, kind = struct.unpack('>I4s', b[i:i + 8])
        data = b[i + 8:i + 8 + n]
        if kind == b'tEXt' and b'\0' in data:
            k, v = data.split(b'\0', 1)
            out[k.decode('latin-1')] = v.decode('latin-1')
        elif kind == b'zTXt' and b'\0' in data:
            k, v = data.split(b'\0', 1)
            out[k.decode('latin-1')] = zlib.decompress(v[1:]).decode('utf-8', 'replace')
        i += 12 + n
    return out


def png_seed(path):
    wf = json.loads(png_text(path).get('prompt', '{}'))
    for n in wf.values():
        if n.get('class_type') == 'KSampler':
            return n['inputs']['seed']
        if n.get('class_type') == 'RandomNoise':
            return n['inputs']['noise_seed']
    return None


def pcm(path):
    """Mono float samples and rate, decoded with macOS's afconvert."""
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d, 'a.wav')
        subprocess.run(['/usr/bin/afconvert', '-f', 'WAVE', '-d', 'LEI16', '-c', '1', str(path), str(wav)], check=True, capture_output=True)
        with wave.open(str(wav)) as w:
            rate, raw = w.getframerate(), w.readframes(w.getnframes())
    import numpy as np
    return np.frombuffer(raw, '<i2').astype('float32') / 32768, rate


def tempo(x, rate):
    """Beats per minute from the autocorrelation of an onset envelope (spectral flux), 60-200 BPM, octave errors allowed by
    the caller. Good enough for 'is this about 120 BPM' on generated music."""
    import numpy as np
    hop, n = 512, 2048
    frames = [x[i:i + n] * np.hanning(n) for i in range(0, len(x) - n, hop)]
    mag = np.abs(np.fft.rfft(np.array(frames), axis=1))
    flux = np.maximum(np.diff(np.log1p(mag * 100), axis=0), 0).sum(axis=1)
    flux = flux - flux.mean()
    ac = np.correlate(flux, flux, 'full')[len(flux) - 1:]
    fps = rate / hop
    lags = np.arange(len(ac))
    ok = (lags >= fps * 60 / 200) & (lags <= fps * 60 / 60)
    best = lags[ok][np.argmax(ac[ok])]
    return 60 * fps / best


def judge(path, question):
    paths = path if isinstance(path, (list, tuple)) else [path]
    imgs = [base64.b64encode(Path(p).read_bytes()).decode() for p in paths]
    if len(imgs) > 1:
        question = f'You see {len(imgs)} pictures, in order. ' + question
    body = dict(model=JUDGE, stream=False, options=dict(temperature=0, seed=1),
                messages=[dict(role='user', content=question + ' Answer with one word: yes or no.', images=imgs)])
    req = urllib.request.Request(OLLAMA + '/api/chat', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=600) as r:
        text = json.loads(r.read())['message']['content'].strip().lower()
    return 'yes' if text.startswith('yes') else 'no' if text.startswith('no') else text[:40]


def check(c, ws):
    kind, rest = c[0], c[1:]
    p = lambda name: Path(ws, name)
    try:
        if kind == 'file':
            return p(rest[0]).is_file() and p(rest[0]).stat().st_size > 0, f'{rest[0]} exists'
        if kind == 'size':
            w, h = png_size(p(rest[0]))
            return (w, h) == (rest[1], rest[2]), f'{rest[0]} is {rest[1]}x{rest[2]} (got {w}x{h})'
        if kind == 'differ':
            return p(rest[0]).read_bytes() != p(rest[1]).read_bytes(), f'{rest[0]} and {rest[1]} differ'
        if kind == 'seeds':
            rec = json.loads(p(rest[0]).read_text())
            bad = [f for f in rest[1] if png_seed(p(f)) is None or int(rec.get(f, -1)) != png_seed(p(f))]
            return not bad, f'{rest[0]} has the seeds that made {", ".join(rest[1])}' + (f' (wrong: {bad})' if bad else '')
        if kind == 'ask':
            got = judge(p(rest[0]), rest[1])
            return got == rest[2], f'{rest[0]}: {rest[1]} {rest[2]} (judge: {got})'
        if kind == 'ask2':   # a question about several pictures together (the same mug? the same house?)
            got = judge([p(f) for f in rest[0]], rest[1])
            return got == rest[2], f'{" + ".join(rest[0])}: {rest[1]} {rest[2]} (judge: {got})'
        x, rate = pcm(p(rest[0]))
        if kind == 'duration':
            d = len(x) / rate
            return abs(d - rest[1]) <= rest[2], f'{rest[0]} lasts {rest[1]}±{rest[2]} s (got {d:.2f})'
        if kind == 'sound':
            import numpy as np
            rms = float(np.sqrt((x ** 2).mean()))
            quiet = float((np.abs(x) < 0.003).mean())
            return rms > 0.02 and quiet < 0.5, f'{rest[0]} has sound (rms {rms:.3f}, {quiet:.0%} near silence)'
        if kind == 'tempo':
            bpm = tempo(x, rate)
            near = min(abs(bpm * k - rest[1]) / rest[1] for k in (0.5, 1, 2))
            return near <= rest[2], f'{rest[0]} is about {rest[1]} BPM (measured {bpm:.0f})'
    except Exception as e:   # a missing or broken file fails its check, it does not stop the grading
        return False, f'{kind} {rest[0]}: {type(e).__name__}: {e}'[:300]
    raise ValueError(kind)


def free_comfy():
    """Unload ComfyUI's models before judging, so the judge and a local model under test have the memory."""
    try:
        urllib.request.urlopen(urllib.request.Request(COMFY + '/free', data=b'{"unload_models": true, "free_memory": true}',
                                                      headers={'Content-Type': 'application/json'}), timeout=30).read()
    except OSError:
        pass


def write_files(task, dest):
    for rel, text in task['files'].items():
        Path(dest, rel).parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            Path(dest, rel).write_bytes(text)
        else:
            Path(dest, rel).write_text(text)


def run_hidden(task, workspace, timeout=None):
    free_comfy()
    results = [(bool(ok), what) for ok, what in (check(c, workspace) for c in task['checks'])]   # numpy bools -> bool (JSON)
    out = '\n'.join(('ok   ' if ok else 'FAIL ') + what for ok, what in results)
    return int(sum(ok for ok, _ in results)), len(results), out


def run_visible(workspace, timeout=None):
    return True, 'no visible tests: the brief is the spec'


def validate():
    """Make every task's files with plain prompts (a baseline, not a reference answer) and grade them."""
    tool = None
    for name, t in TASKS.items():
        with tempfile.TemporaryDirectory() as d:
            write_files(t, d)
            for c in t['checks']:
                if c[0] == 'file' and not Path(d, c[1]).exists():
                    f = c[1]
                    size = next((cc[2:4] for cc in t['checks'] if cc[0] == 'size' and cc[1] == f), (512, 512))
                    dur = next((cc[2] for cc in t['checks'] if cc[0] == 'duration' and cc[1] == f), 10)
                    args = (['image', '--prompt', t['files']['BRIEF.md'], '--width', str(size[0]), '--height', str(size[1])]
                            if f.endswith('.png') else ['music', '--tags', 'instrumental, drums', '--seconds', str(dur)])
                    r = subprocess.run([sys.executable, 'comfy.py', *args, '--out', f], cwd=d, capture_output=True, text=True)
                    print(' ', f, r.stdout.strip() or r.stderr.strip()[-300:])
            passed, total, out = run_hidden(t, d)
            print(f'{name}: {passed}/{total}\n{out}\n')


if __name__ == '__main__':
    validate()

#!/usr/bin/env python3
"""FLUX.2 klein 4B (fp8) vs FLUX.3 klein (int8) on this Mac's ComfyUI (2026-11-30): can each run on Metal (no fp8 there),
how fast, and does it follow a prompt and an edit? Writes compare/ (pictures, results.json) and model.json, the image
model media-v2's comfy.py uses: the one that passes most judge checks, then the faster; SD 1.5 if neither runs.

    python3 benches/media-v2/flux_compare.py
"""
import base64, json, os, sys, time, urllib.request, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMFY, OLLAMA, JUDGE = "http://127.0.0.1:8188", "http://127.0.0.1:11434", "qwen3-vl:8b-instruct"
OUT = HERE / "compare"
MODELS = {
    "flux2-klein-4b-fp8": dict(unet="flux-2-klein-4b-fp8.safetensors", clip="qwen_3_4b.safetensors", type="flux2", vae="flux2-vae.safetensors"),
    "flux3-klein-int8": dict(unet="flux3-image-klein-int8-convrot.safetensors", clip="qwen3vl_4b_int8_convrot.safetensors", type="flux3", vae="flux2-vae.safetensors"),
}
T2I = ("a red fox sitting in fresh snow at dawn, soft light, detailed watercolor", ["Is there a fox?", "Is there snow?", "Is it a painting (watercolor)?"])
EDIT = ("make the car red, keep everything else the same", ["Is the car red?"], ["Is it the same car, in the same place, in both pictures?"])


def node(cls, **i):
    return {"class_type": cls, "inputs": i}


def http(path, body=None, raw=False, ctype="application/json"):
    req = urllib.request.Request(COMFY + path, data=(body if raw else json.dumps(body).encode()) if body is not None else None,
                                 headers={"Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def upload(path):
    b = uuid.uuid4().hex
    data = (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{Path(path).name}"\r\nContent-Type: image/png\r\n\r\n').encode() \
        + Path(path).read_bytes() + f"\r\n--{b}--\r\n".encode()
    return json.loads(http("/upload/image", data, raw=True, ctype=f"multipart/form-data; boundary={b}"))["name"]


def graph(m, prompt, seed, size=1024, image=None):
    g = {"1": node("UNETLoader", unet_name=m["unet"], weight_dtype="default"),
         "2": node("CLIPLoader", clip_name=m["clip"], type=m["type"]),
         "3": node("VAELoader", vae_name=m["vae"]),
         "4": node("CLIPTextEncode", text=prompt, clip=["2", 0]),
         "5": node("ConditioningZeroOut", conditioning=["4", 0]),
         "7": node("KSamplerSelect", sampler_name="euler"),
         "9": node("RandomNoise", noise_seed=seed),
         "13": node("SaveImage", images=["12", 0], filename_prefix="compare/flux")}
    pos, neg, w, h = ["4", 0], ["5", 0], size, size
    if image:
        g.update({"20": node("LoadImage", image=image),
                  "21": node("ImageScaleToTotalPixels", image=["20", 0], upscale_method="nearest-exact", megapixels=1.0, resolution_steps=1),
                  "22": node("VAEEncode", pixels=["21", 0], vae=["3", 0]),
                  "23": node("ReferenceLatent", conditioning=["4", 0], latent=["22", 0]),
                  "24": node("ReferenceLatent", conditioning=["5", 0], latent=["22", 0]),
                  "25": node("GetImageSize", image=["21", 0])})
        pos, neg, w, h = ["23", 0], ["24", 0], ["25", 0], ["25", 1]
    g.update({"6": node("CFGGuider", model=["1", 0], positive=pos, negative=neg, cfg=1.0),
              "8": node("Flux2Scheduler", steps=4, width=w, height=h),
              "10": node("EmptyFlux2LatentImage", width=w, height=h, batch_size=1),
              "11": node("SamplerCustomAdvanced", noise=["9", 0], guider=["6", 0], sampler=["7", 0], sigmas=["8", 0], latent_image=["10", 0]),
              "12": node("VAEDecode", samples=["11", 0], vae=["3", 0])})
    return g


def run(g, out, limit=1500):
    pid = json.loads(http("/prompt", {"prompt": g}))["prompt_id"]
    t0 = time.time()
    while time.time() - t0 < limit:
        time.sleep(2)
        h = json.loads(http("/history/" + pid)).get(pid)
        if h and h.get("status", {}).get("status_str") == "error":
            msgs = [m for m in h["status"].get("messages", []) if m[0] == "execution_error"]
            raise RuntimeError((msgs[0][1].get("exception_message") if msgs else "error")[:400])
        if h and h.get("status", {}).get("completed"):
            f = h["outputs"]["13"]["images"][0]
            q = "&".join(f"{k}={urllib.request.quote(str(f[k]))}" for k in ("filename", "subfolder", "type"))
            out.write_bytes(http("/view?" + q))
            return round(time.time() - t0, 1)
    http("/interrupt", {})
    raise RuntimeError(f"not done in {limit} s")


def ask(paths, question):
    body = dict(model=JUDGE, stream=False, options=dict(temperature=0, seed=1), messages=[dict(
        role="user", content=question + " Answer with one word: yes or no.", images=[base64.b64encode(Path(p).read_bytes()).decode() for p in paths])])
    with urllib.request.urlopen(urllib.request.Request(OLLAMA + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=600) as r:
        return json.load(r)["message"]["content"].strip().lower().startswith("yes")


def unload_all():
    try:
        for m in json.load(urllib.request.urlopen(OLLAMA + "/api/ps", timeout=5)).get("models", []):
            urllib.request.urlopen(urllib.request.Request(OLLAMA + "/api/generate", json.dumps({"model": m["name"], "keep_alive": 0}).encode(),
                                                          {"Content-Type": "application/json"}), timeout=30).read()
    except OSError:
        pass


def main():
    OUT.mkdir(exist_ok=True)
    car = HERE.parent / "media-v1" / "inputs" / "car-blue.png"
    results = {}
    for name, m in MODELS.items():
        r = results[name] = {"model": m}
        unload_all()
        for kind in ("t2i", "edit"):
            out = OUT / f"{name}-{kind}.png"
            try:
                g = graph(m, T2I[0], 42) if kind == "t2i" else graph(m, EDIT[0], 42, image=upload(car))
                r[kind + "_seconds"] = run(g, out)
                r[kind] = str(out)
                print(name, kind, "ok", r[kind + "_seconds"], "s", flush=True)
            except Exception as e:
                r[kind + "_error"] = str(e)
                print(name, kind, "FAILED", e, flush=True)
            json.dump(results, open(OUT / "results.json", "w"), indent=1)
        http("/free", {"unload_models": True, "free_memory": True})
    for name, r in results.items():   # the judge, after ComfyUI let go of its memory
        checks = []
        if r.get("t2i"):
            checks += [ask([r["t2i"]], q) for q in T2I[1]]
        if r.get("edit"):
            checks += [ask([r["edit"]], q) for q in EDIT[1]] + [ask([str(car), r["edit"]], q) for q in EDIT[2]]
        r["judge_passed"], r["judge_total"] = sum(checks), len(T2I[1]) + len(EDIT[1]) + len(EDIT[2])
        print(name, "judge", r["judge_passed"], "/", r["judge_total"], flush=True)
    unload_all()
    ok = [(n, r) for n, r in results.items() if r.get("t2i") and r.get("edit")]
    ok.sort(key=lambda x: (-x[1]["judge_passed"], x[1]["t2i_seconds"] + x[1]["edit_seconds"]))
    choice = {"name": ok[0][0], **ok[0][1]["model"]} if ok else {"name": "sd15"}
    json.dump(results, open(OUT / "results.json", "w"), indent=1)
    json.dump(choice, open(HERE / "model.json", "w"), indent=1)
    print("media-v2 image model:", choice["name"])
    # the picture edit-night starts from, made once with the chosen model (kept: tasks give it to every run)
    house = HERE / "inputs" / "house-day.png"
    if ok and not house.exists():
        unload_all()
        run(graph(choice, "a photo of a small white wooden house with a red door and two front windows, green lawn, "
                          "trees behind it, bright sunny day, blue sky", 7, size=1024), house)
        http("/free", {"unload_models": True, "free_memory": True})
        print("made", house)


if __name__ == "__main__":
    main()

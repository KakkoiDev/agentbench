"""music-code-v1: compose music as code with SuperCollider, the way DropBox's mini does (skills/supercollider).

Written 2026-12-01 (user: "would mini be able to do as good?" about ten genre pieces Claude wrote with the skill). The
model gets the skill's tool (sc.py: render offline, level, measure), its 12 instruments and its guide, but not the ten
example pieces (they are Claude's answers to these same briefs). Graded by measurement: the WAV and the song code
exist, the length is within 15 % of the brief, the tempo matches (half or double counts, as tempo detectors do), and
every 4-second stretch has sound. Taste is judged by people listening (the pieces are posted next to Claude's).
"""
import json, math, os, re, subprocess, sys, tempfile, wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = Path(os.environ.get("MUSIC_CODE_SKILL", str(Path.home() / "Documents/ChatGPT/DropBox/dropbox-remake/skills/supercollider")))
TOOL = (SKILL / "sc.py").read_text()
INSTRUMENTS = (SKILL / "instruments.scd").read_text()
GUIDE = re.sub(r"\n`\$DROPBOX_SKILLS/supercollider/example-song\.scd`.*?\n\n", "\n\n",
               re.sub(r"\n`\$DROPBOX_SKILLS/supercollider/examples/`.*?\n\n", "\n\n", (SKILL / "SKILL.md").read_text(), flags=re.S), flags=re.S)
GUIDE = GUIDE.replace('$DROPBOX_SKILLS/supercollider/', '').replace('"$DROPBOX_SKILLS/supercollider/sc.py"', 'sc.py')
README = "# Music as code\n\nYou compose with SuperCollider through `sc.py` in this folder (its guide below). Read BRIEF.md and deliver exactly what it asks.\n\n" + GUIDE

BRIEFS = [   # (name, genre and description, bpm, seconds)
    ("lofi-hip-hop", "a lo-fi hip hop beat in D minor: swung drums, soft electric piano chords, warm bass, a small melody", 82, 60),
    ("house", "a house track in A minor: four-on-the-floor kick, off-beat hi-hats, clap, chord stabs, a bassline, a breakdown", 124, 60),
    ("acid-techno", "acid techno in F minor: a driving kick and a resonant 303-style bassline whose filter opens over time", 132, 60),
    ("ambient", "an ambient piece in C: slow evolving pads and strings, distant bells, no drums", 64, 60),
    ("synthwave", "synthwave in E minor: 80s drums with a big snare, arpeggios, pads and a lead melody", 100, 60),
    ("drum-and-bass", "drum and bass in G minor: a fast two-step breakbeat, a deep rolling bass, an atmospheric pad", 172, 60),
    ("chiptune", "chiptune in C major: an 8-bit video game tune with fast arpeggios, a bright lead and simple drums", 150, 50),
    ("dub-reggae", "dub reggae in B flat major: one-drop drums, off-beat chord skanks, a deep bassline, a melodica-like lead", 76, 70),
    ("trap", "a trap beat in C minor, half-time feel: rolling hi-hats, a long 808-style sub bass, dark bells", 140, 45),
    ("cinematic", "a cinematic piece in D minor: building strings, a low pulse, big drum hits, a theme melody", 72, 75),
]

TASKS = {}
for name, desc, bpm, secs in BRIEFS:
    brief = (f"# Brief: {name}\n\nCompose {desc}. Tempo {bpm} BPM, about {secs} seconds long. Give it a structure (an intro, "
             f"a main part, a change or build, an ending), not one loop repeated.\n\nDeliver `song.scd` (the SuperCollider code) "
             f"and `song.wav` (rendered with `python3 sc.py render song.scd song.wav`) in this folder.\n")
    TASKS[name] = dict(area=f"code music: {name}", timeout=3600, bpm=bpm, seconds=secs,
                       instruction="Read README.md and BRIEF.md in this folder, then compose and render the piece with sc.py.",
                       files={"sc.py": TOOL, "instruments.scd": INSTRUMENTS, "README.md": README, "BRIEF.md": brief})


def write_files(task, dest):
    for rel, text in task["files"].items():
        Path(dest, rel).write_text(text)


def mono16k(path):
    with tempfile.TemporaryDirectory() as d:
        out = Path(d, "m.wav")
        subprocess.run(["/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(path), "-ac", "1", "-ar", "16000", str(out)], check=True)
        with wave.open(str(out)) as w:
            import numpy as np
            return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype("float32") / 32768, 16000


def tempo(x, rate):
    import numpy as np
    hop, n = 256, 1024
    frames = np.array([x[i:i + n] * np.hanning(n) for i in range(0, len(x) - n, hop)])
    flux = np.maximum(np.diff(np.log1p(np.abs(np.fft.rfft(frames, axis=1)) * 100), axis=0), 0).sum(axis=1)
    flux -= flux.mean()
    ac = np.correlate(flux, flux, "full")[len(flux) - 1:]
    fps, lags = rate / hop, np.arange(len(ac))
    ok = (lags >= fps * 60 / 220) & (lags <= fps * 60 / 50)
    return 60 * fps / lags[ok][np.argmax(ac[ok])]


def run_hidden(task, workspace, timeout=None):
    ws, res = Path(workspace), []
    wav, scd = ws / "song.wav", ws / "song.scd"
    res.append((scd.is_file() and scd.stat().st_size > 50, "song.scd exists"))
    res.append((wav.is_file() and wav.stat().st_size > 10000, "song.wav exists"))
    if not res[-1][0]:
        return sum(ok for ok, _ in res), 5, "\n".join(("ok   " if ok else "FAIL ") + w for ok, w in res)
    try:
        import numpy as np
        x, rate = mono16k(wav)
        secs = len(x) / rate
        res.append((abs(secs - task["seconds"]) <= 0.15 * task["seconds"], f"length {task['seconds']} s ±15% (got {secs:.1f})"))
        if task["bpm"] and not task["area"].endswith("ambient"):
            bpm = tempo(x, rate)
            near = min(abs(bpm * k - task["bpm"]) / task["bpm"] for k in (0.5, 1, 2))
            res.append((near <= 0.04, f"tempo about {task['bpm']} BPM, half or double allowed (measured {bpm:.1f})"))
        else:
            res.append((True, "tempo: not measured (no beat asked)"))
        seg = [20 * math.log10(float(np.sqrt((x[i:i + rate * 4] ** 2).mean())) + 1e-9) for i in range(0, len(x) - rate * 4, rate * 4)]
        quiet = [i * 4 for i, v in enumerate(seg) if v < -45]
        res.append((not quiet, "sound throughout (every 4 s above -45 dB)" + (f" (silent at {quiet[:4]} s)" if quiet else "")))
    except Exception as e:   # noqa: BLE001
        res.append((False, f"could not measure: {type(e).__name__}: {e}"[:200]))
    res = [(bool(ok), w) for ok, w in res]
    return sum(ok for ok, _ in res), len(res), "\n".join(("ok   " if ok else "FAIL ") + w for ok, w in res)


def run_visible(workspace, timeout=None):
    return True, "no visible tests: the brief is the spec"


if __name__ == "__main__":   # grade a folder: python3 tasks.py NAME DIR
    print(run_hidden(TASKS[sys.argv[1]], sys.argv[2])[2])

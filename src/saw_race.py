"""Saw Race: records one round of saw-race/index.html as a vertical short.

Writes output.mp4 and metadata.json, the same files src/simulator.py writes,
so the publishers work for both games. Optional environment: SEED.
"""
import base64, json, os, random, subprocess, wave
from pathlib import Path
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FPS, SR = 30, 44100
MIN_S, MAX_S = 35, 56      # length of the race, without the winner screen
END_FRAMES = FPS * 3       # winner screen

SEEDED = """k => { let s = k | 0; Math.random = () => {
  s = s + 0x6D2B79F5 | 0; let x = Math.imul(s ^ s >>> 15, 1 | s);
  x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x;
  return ((x ^ x >>> 14) >>> 0) / 4294967296; };
  wins = {}; round = 0; reset(); simT = 0; acc = 0; }"""
# Runs one round without drawing. A good round ends on the final block.
TRY = """() => { let n = 0;
  while (!winner && n < 30 * 90) { tick(1 / 30); n++; }
  return winner ? [n / 30, !!(fin && fin.hp <= 0)] : null; }"""
FRAME = "() => { tick(1/30); draw(); return [cv.toDataURL('image/jpeg', .92), !!winner]; }"


def pick_seed(page):
    rnd = random.Random(os.getenv("SEED") or None)
    for _ in range(200):
        seed = rnd.randrange(1, 2**31)
        page.evaluate(SEEDED, seed)
        result = page.evaluate(TRY)
        if result and result[1] and MIN_S <= result[0] <= MAX_S:
            return seed
    raise RuntimeError("No good round found in 200 tries")


def write_audio(sounds, seconds):
    out = np.zeros(int((seconds + 1) * SR))
    for at, freq, length, kind, vol in sounds:
        x = np.arange(int(length * SR)) / SR
        ph = (x * freq) % 1
        if kind == "sine":
            w = np.sin(2 * np.pi * ph)
        elif kind == "square":
            w = np.sign(.5 - ph)
        elif kind == "sawtooth":
            w = 2 * ph - 1
        else:
            w = 4 * np.abs(ph - .5) - 1
        i = int(at * SR)
        n = min(len(x), len(out) - i)
        if n > 0:
            out[i:i + n] += (w * vol * (.001 / vol) ** (x / length))[:n]
    pcm = (np.clip(out * .9, -1, 1) * 32767).astype("<i2")
    with wave.open("audio.wav", "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(pcm.tobytes())


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script("window.requestAnimationFrame = () => 0")  # we drive the clock
        page.goto((ROOT / "saw-race" / "index.html").as_uri())
        seed = pick_seed(page)
        page.evaluate(SEEDED, seed)
        page.evaluate("() => { log = []; }")
        ff = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
             "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
             "-pix_fmt", "yuv420p", "raw_video.mp4"], stdin=subprocess.PIPE)
        frames = after = 0
        while after < END_FRAMES:
            url, won = page.evaluate(FRAME)
            ff.stdin.write(base64.b64decode(url.split(",")[1]))
            frames += 1
            after += won
            if frames > FPS * 90:
                raise RuntimeError("The round never ended")
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("FFmpeg encoding failed")
        sounds = page.evaluate("log")
        winner = page.evaluate("winner.name")
        browser.close()
    if errors:
        raise RuntimeError("Game error: " + "; ".join(errors[:3]))

    seconds = frames / FPS
    write_audio(sounds, seconds)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "raw_video.mp4", "-i", "audio.wav",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
                    "-movflags", "+faststart", "output.mp4"], check=True)
    Path("raw_video.mp4").unlink(missing_ok=True)
    titles = ["Which color wins? Last ball survives! 👀",
              "Pick a color before the saw gets it! 🪚",
              "8 balls, 1 saw. Who survives? 🔥"]
    meta = {
        "title": f"{random.choice(titles)} #shorts",
        "description": "Pick your color and comment before the end!\n\n"
                       "An original physics simulation.\n#shorts #satisfying #physics #marblerace",
        "tags": ["satisfying", "physics", "simulation", "marble race", "shorts"],
        "game": "saw-race", "seed": seed, "duration_seconds": round(seconds, 2),
        "width": 1080, "height": 1920, "fps": FPS,
    }
    Path("metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generated output.mp4 game=saw-race seed={seed} seconds={seconds:.1f} winner={winner}")


if __name__ == "__main__":
    main()

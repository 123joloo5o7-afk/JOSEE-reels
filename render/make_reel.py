#!/usr/bin/env python3
"""
Beat -> Instagram Reel (1080x1920) – prod. by Josee

Nutzung:
  python3 make_reel.py                      # alle WAV/MP3 in ./in -> ./out
  python3 make_reel.py in/beat.wav --style ring --title "Goofy 808s"

Was das Skript macht:
  1. findet den Drop (größter Energiesprung) und startet 1 Takt davor,
     damit der Beat in den ersten ~2 Sekunden einschlägt (Hook)
  2. schneidet 8 Takte nach dem Drop (~15 s bei 130 BPM), mit Fade-out
  3. rendert beat-synchrone Visuals (Kick-Puls, Spektrum, Takt-Anzeige)
  4. Text: Hook-Frage bis zum Drop, danach Titel, BPM, prod. by Josee
  5. schreibt eine fertige Caption mit Hashtags als .txt daneben
BPM wird aus dem Dateinamen gelesen (z. B. "..._130bpm.wav"), sonst --bpm.
"""
import argparse, json, os, re, subprocess, sys, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
PRODUCER, HANDLE = "Josee", "@prodbyjosee"
FONT_DIR = "/usr/share/fonts/opentype/inter/"
F_BLACK = FONT_DIR + "Inter-Black.otf"
F_BOLD = FONT_DIR + "Inter-Bold.otf"
F_SEMI = FONT_DIR + "Inter-SemiBold.otf"

STYLES = {
    # Hintergrund oben, unten, Akzent, Text
    "ring":  dict(top=(22, 6, 10), bot=(58, 8, 14), acc=(255, 59, 47), ink=(246, 238, 232)),
    "bars":  dict(top=(8, 10, 26), bot=(30, 18, 70), acc=(150, 120, 255), ink=(240, 240, 250)),
    "wave":  dict(top=(6, 18, 14), bot=(10, 52, 40), acc=(80, 255, 170), ink=(236, 250, 244)),
}
HOOKS = [
    "Würdest du hier drauf rappen?",
    "Warte auf die 808…",
    "Rapper, die so einen Beat suchen:",
    "Dieser Switch nach 2 Sekunden",
    "Wer killt diesen Beat?",
]
HASHTAGS = ("#typebeat #trapbeat #beats #producer #beatmaker #rapbeat #hiphopbeats "
            "#undergroundrap #beatsforsale #prodbyjosee #808")


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.truetype(F_BOLD, size)


def load_audio(path):
    """Liest beliebiges Audio über ffmpeg als Mono-Float (44.1 kHz)."""
    sr = 44100
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).copy()
    return x / (np.abs(x).max() + 1e-9), sr


def find_drop(x, sr, bpm):
    bar = 4 * 60 / bpm
    n = int(len(x) / sr / bar)
    rms = np.array([np.sqrt(np.mean(x[int(i*bar*sr):int((i+1)*bar*sr)]**2)) for i in range(n)])
    best, bi = -1, 4
    for i in range(2, n - 8):
        jump = rms[i:i+2].mean() - rms[i-2:i].mean()
        if jump > best:
            best, bi = jump, i
    if best < 0.04:          # kein klarer Drop: lautesten 8-Takt-Abschnitt nehmen
        sums = [rms[i:i+8].sum() for i in range(max(1, n - 8))]
        bi = int(np.argmax(sums)) + 1
    return bi, bar


def analyse(clip, sr, nframes):
    hop = sr / FPS
    win = 4096
    hann = np.hanning(win)
    pad = np.concatenate([np.zeros(win), clip, np.zeros(win)])
    freqs = np.fft.rfftfreq(win, 1 / sr)
    edges = np.geomspace(35, 14000, 49)
    spec, bass, wave = [], [], []
    for f in range(nframes):
        c = int(f * hop) + win
        seg = pad[c - win // 2:c + win // 2]
        mag = np.abs(np.fft.rfft(seg * hann))
        bands = []
        for i in range(48):
            sel = mag[(freqs >= edges[i]) & (freqs < edges[i+1])]
            bands.append(sel.mean() if sel.size else mag[np.searchsorted(freqs, edges[i])])
        spec.append(bands)
        bass.append(mag[(freqs > 30) & (freqs < 140)].mean())
        wave.append(pad[c - 900:c + 900:3])
    spec = np.log1p(np.array(spec))
    lo, hi = np.percentile(spec, 10, axis=0), np.percentile(spec, 98, axis=0)
    spec = np.clip((spec - lo) / (hi - lo + 1e-9), 0, 1) ** 1.3   # jedes Band einzeln normiert
    bass = np.array(bass)
    bass = np.clip(bass / (np.percentile(bass, 97) + 1e-9), 0, 1.2)
    on = np.clip(np.diff(bass, prepend=bass[0]) * 3, 0, 1)
    pulse = np.zeros_like(on)            # Kick-Hüllkurve: schnell rauf, weich runter
    for i in range(len(on)):
        pulse[i] = max(on[i], (pulse[i-1] * 0.82) if i else 0)
    return spec, bass, pulse, wave


def gradient(st):
    t = np.linspace(0, 1, H)[:, None, None]
    g = np.array(st["top"])[None, None] * (1 - t) + np.array(st["bot"])[None, None] * t
    img = np.repeat(g, W, axis=1)
    rng = np.random.default_rng(3)
    img += rng.normal(0, 4, img.shape)    # Körnung, wirkt weniger digital
    return np.clip(img, 0, 255).astype(np.uint8)


def wrap(draw, text, fnt, maxw):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if draw.textlength(t, font=fnt) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = w_
    lines.append(cur)
    return lines


def text_block(draw, lines, fnt, y, fill, lh):
    for i, ln in enumerate(lines):
        tw = draw.textlength(ln, font=fnt)
        draw.text(((W - tw) / 2, y + i * lh), ln, font=fnt, fill=fill)


def render(path, out_dir, style=None, title=None, bpm=None, hook=None, bars=8, seed=None):
    name = os.path.splitext(os.path.basename(path))[0]
    if bpm is None:
        m = re.search(r"(\d{2,3})\s*bpm", name, re.I) or re.search(r"(?:^|_)(\d{2,3})(?:_|$)", name)
        bpm = float(m.group(1)) if m else 140.0
    if title is None:
        t = re.sub(r"\d{2,3}\s*bpm", "", name, flags=re.I)
        t = re.sub(r"(?:^|_)\d{2,3}(?=_|$)", " ", t)
        title = re.sub(r"[_\-]+", " ", t).strip().title() or "Untitled"
    rnd = random.Random(seed if seed is not None else name)
    style = style or rnd.choice(list(STYLES))
    hook = hook or rnd.choice(HOOKS)
    st = STYLES[style]

    x, sr = load_audio(path)
    drop_bar, bar = find_drop(x, sr, bpm)
    start = (drop_bar - 1) * bar
    dur = (bars + 1) * bar
    dur = min(dur, len(x) / sr - start)
    drop_t = bar                                  # Drop-Zeitpunkt im Clip
    clip = x[int(start * sr):int((start + dur) * sr)]
    nframes = int(dur * FPS)
    spec, bass, pulse, wave = analyse(clip, sr, nframes)

    bg = Image.fromarray(gradient(st))
    f_hook, f_title = font(F_BLACK, 92), font(F_BLACK, 130)
    f_meta, f_small = font(F_SEMI, 46), font(F_BOLD, 40)
    acc, ink = st["acc"], st["ink"]
    cx, cy = W // 2, 985

    os.makedirs(out_dir, exist_ok=True)
    base = f"{re.sub(r'[^a-z0-9]+', '_', title.lower()).strip('_')}_{style}"
    mp4 = os.path.join(out_dir, base + ".mp4")
    ff = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", path,
        "-filter:a", f"afade=t=out:st={max(0, dur - bar / 2):.3f}:d={bar / 2:.3f}",
        "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-shortest",
        "-movflags", "+faststart", mp4], stdin=subprocess.PIPE)

    beat_len = 60 / bpm
    for f in range(nframes):
        t = f / FPS
        p, b = float(pulse[f]), float(min(bass[f], 1))
        after = t >= drop_t
        img = bg.copy()
        glow = Image.new("RGB", (W, H), (0, 0, 0))
        gd = ImageDraw.Draw(glow)
        d = ImageDraw.Draw(img)
        k = 1.0 if after else 0.55                # vor dem Drop gedämpft

        if style == "ring":
            r = 190 + 50 * p * k
            for i, v in enumerate(spec[f]):
                for side in (1, -1):
                    a = -np.pi / 2 + side * (i + 0.5) / 48 * np.pi
                    ln = 25 + 170 * v * k
                    x0, y0 = cx + r * np.cos(a), cy + r * np.sin(a)
                    x1, y1 = cx + (r + ln) * np.cos(a), cy + (r + ln) * np.sin(a)
                    gd.line([x0, y0, x1, y1], fill=acc, width=14)
                    d.line([x0, y0, x1, y1], fill=acc, width=9)
            d.ellipse([cx - r + 12, cy - r + 12, cx + r - 12, cy + r - 12], outline=ink, width=6)
            rr = (r - 40) * (0.55 + 0.45 * b * k)
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=tuple(int(c * 0.35) for c in acc))
        elif style == "bars":
            n, gap = 24, 10
            bw = (W - 160 - gap * (n - 1)) / n
            for i in range(n):
                v = spec[f][i * 2:(i * 2) + 2].mean()
                h = 40 + 600 * v * k * (0.85 + 0.3 * p)
                x0 = 80 + i * (bw + gap)
                box = [x0, cy - h / 2, x0 + bw, cy + h / 2]
                gd.rounded_rectangle(box, radius=bw / 2, fill=acc)
                d.rounded_rectangle(box, radius=bw / 2, fill=acc if v > 0.35 else tuple(int(c * 0.6) for c in acc))
        else:  # wave
            wv = wave[f]
            amp = 330 * (0.6 + 0.6 * p) * k
            pts = [(80 + i * (W - 160) / (len(wv) - 1), cy + float(np.clip(s * amp, -360, 360))) for i, s in enumerate(wv)]
            gd.line(pts, fill=acc, width=22, joint="curve")
            d.line(pts, fill=acc, width=8, joint="curve")
            d.line([80, cy, W - 80, cy], fill=tuple(int(c * 0.4) for c in acc), width=2)

        glow = glow.filter(ImageFilter.GaussianBlur(28))
        img = Image.blend(img, Image.fromarray(np.maximum(np.asarray(img), np.asarray(glow))), 0.85)
        d = ImageDraw.Draw(img)

        # Kick-Blitz an den Rändern
        if after and p > 0.25:
            a = int(70 * p)
            d.rectangle([0, 0, W, 14], fill=acc)
            d.rectangle([0, H - 14, W, H], fill=acc)

        # Text: Hook bis zum Drop, dann Titel
        if not after:
            lines = wrap(d, hook, f_hook, W - 180)
            text_block(d, lines, f_hook, 300, ink, 108)
        else:
            s = min(1, (t - drop_t) * 6)          # kurzer Pop-in
            ft = font(F_BLACK, int(130 * (0.8 + 0.2 * s)))
            lines = wrap(d, title.upper(), ft, W - 160)
            text_block(d, lines, ft, 300 - (len(lines) - 1) * 70, ink, 140)
            meta = f"{int(bpm)} BPM  ·  prod. by {PRODUCER}"
            mw = d.textlength(meta, font=f_meta)
            d.text(((W - mw) / 2, 470 + (len(lines) - 1) * 70), meta, font=f_meta, fill=acc)

        # Takt-Anzeige: 4 Punkte leuchten im Beat
        beat_i = int(t / beat_len) % 4
        for i in range(4):
            px = cx - 105 + i * 70
            on = i == beat_i
            rad = 14 if on else 9
            d.ellipse([px - rad, 1428 - rad, px + rad, 1428 + rad], fill=acc if on else (90, 90, 96))

        cta = f"Lizenz: Link in Bio  ·  {HANDLE}"
        cw = d.textlength(cta, font=f_small)
        d.rounded_rectangle([(W - cw) / 2 - 34, 1474, (W + cw) / 2 + 34, 1554], radius=40, fill=ink)
        d.text(((W - cw) / 2, 1490), cta, font=f_small, fill=st["top"])

        ff.stdin.write(img.tobytes())
    ff.stdin.close()
    ff.wait()

    caption = (f"{hook}\n\n\"{title}\" – {int(bpm)} BPM\n"
               f"Lease & Exclusive: Link in Bio\nprod. by {PRODUCER} ({HANDLE})\n\n"
               f"Schreib 🔥 in die Kommentare, wenn du drauf rappen würdest.\n\n{HASHTAGS}")
    with open(os.path.join(out_dir, base + "_caption.txt"), "w") as fh:
        fh.write(caption)
    print(f"✓ {mp4}  (Start {start:.1f}s, Drop bei Takt {drop_bar}, Stil {style})")
    return mp4


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--style", choices=list(STYLES))
    ap.add_argument("--title"); ap.add_argument("--bpm", type=float); ap.add_argument("--hook")
    ap.add_argument("--bars", type=int, default=8)
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    files = a.files or sorted(os.path.join("in", f) for f in os.listdir("in")
                              if f.lower().endswith((".wav", ".mp3", ".aiff", ".flac")))
    meta = json.load(open("beats.json")) if os.path.exists("beats.json") else {}
    for fp in files:
        m = meta.get(os.path.basename(fp), {})
        render(fp, a.out, style=a.style or m.get("style"), title=a.title or m.get("title"),
               bpm=a.bpm or m.get("bpm"), hook=a.hook or m.get("hook"), bars=a.bars)

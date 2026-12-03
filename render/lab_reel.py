#!/usr/bin/env python3
"""
josee lab – Mess-Dashboard-Reel (1080x1920): 01 ROLL · 02 CLIP · 03 RACK

  python3 lab_reel.py beat.wav --bpm 130 --drop-bar 8 --bars 16 --title "sample lead"

01 ROLL : Piano Roll (Noten aus dem Audio erkannt), 4 Takte pro Seite, Playhead läuft,
          gespielte Note wird links markiert; darunter Drum-Spur (Kick/Hat).
02 CLIP : generatives Artwork aus der Melodie (12 Töne auf einem Kreis blühen auf), Halbton-Raster
03 RACK : Waveform + Lautheit, Scope, Spektrum mit Peak-Hold, Vektor; LUFS/Peak-Anzeigen
"""
import argparse, subprocess, sys, math
import numpy as np, cv2
from scipy.signal import lfilter
from PIL import Image, ImageDraw, ImageFont
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from make_reel import load_audio, analyse

W, H, FPS = 1080, 1920, 30
F_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
F_MONOB = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
LOGO = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "assets", "logo.png")
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def C(h):
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float64)


THEMES = {
    # name: bg, row_l, row_d, line, ink, mute, acc, acc_l, acc_xl, paper, art-style, note-style
    "lilac":     ("#e5e6ea", "#eef0f3", "#dadde2", "#b6bac2", "#272930", "#6b6f78", "#6d55f0", "#a998ff", "#c9bdff", "#f4f2ee", "halftone", "square"),
    "noir":      ("#0b0b0d", "#141418", "#0f0f12", "#2c2c33", "#f2f1f5", "#8a8a96", "#b9a8ff", "#7d6ad6", "#3d3566", "#111114", "ascii", "square"),
    "blueprint": ("#0d2a6b", "#123278", "#0f2d70", "#3d5da3", "#eef3ff", "#9fb3e0", "#7fe0ff", "#4fb0d8", "#2a5a9a", "#0b2460", "squares", "round"),
    "amber":     ("#14100b", "#1c1610", "#17120d", "#3a2e20", "#f6ead8", "#a8957a", "#ffaa33", "#c47a1d", "#5a3d17", "#100c08", "halftone", "round"),
    "blush":     ("#f6efe9", "#fbf6f2", "#efe5de", "#d6c6bb", "#2b1d1a", "#8b746b", "#e8424f", "#f08a92", "#f7c3c7", "#fffaf6", "ascii", "round"),
}
BG = ROW_L = ROW_D = LINE = INK = MUTE = ACC = ACC_L = ACC_XL = PAPER = None
ART = "halftone"; NOTE = "square"


def apply_theme(name):
    global BG, ROW_L, ROW_D, LINE, INK, MUTE, ACC, ACC_L, ACC_XL, PAPER, ART, NOTE
    t = THEMES[name]
    BG, ROW_L, ROW_D, LINE, INK, MUTE, ACC, ACC_L, ACC_XL, PAPER = [C(v) for v in t[:10]]
    ART, NOTE = t[10], t[11]


apply_theme("lilac")

_tc = {}
def tm(s, size, bold=False):
    k = (s, size, bold)
    if k not in _tc:
        f = ImageFont.truetype(F_MONOB if bold else F_MONO, size)
        d = ImageDraw.Draw(Image.new("L", (1, 1)))
        im = Image.new("L", (int(d.textlength(s, font=f)) + 4, int(size * 1.35) + 2), 0)
        ImageDraw.Draw(im).text((2, 0), s, font=f, fill=255)
        _tc[k] = np.asarray(im, np.float32) / 255
    return _tc[k]


def bl(img, m, x, y, col, a=1.0):
    h, w = m.shape; x, y = int(x), int(y)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(img.shape[1], x + w), min(img.shape[0], y + h)
    if x1 <= x0 or y1 <= y0:
        return
    mm = m[y0 - y:y1 - y, x0 - x:x1 - x][..., None] * a
    img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1 - mm) + np.asarray(col) * mm


def label(img, num, txt, x, y):
    bl(img, tm(num, 22, True), x, y, ACC)
    bl(img, tm(txt, 22, True), x + 46, y, INK)


def kweight(x, sr):
    """ITU-R BS.1770 K-Filter (Koeffizienten für 48 kHz, bei 44.1 kHz gute Näherung)."""
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]; a1 = [1.0, -1.69065929318241, 0.73248077421585]
    b2 = [1.0, -2.0, 1.0]; a2 = [1.0, -1.99004745483398, 0.99007225036621]
    return lfilter(b2, a2, lfilter(b1, a1, x))


def raw_audio(path, sr=44100):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


def estimate_key(chroma_sum):
    maj = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    mnr = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    best = (-9, "")
    for r in range(12):
        for prof, nm in ((maj, "maj"), (mnr, "min")):
            c = np.corrcoef(np.roll(prof, r), chroma_sum)[0, 1]
            if c > best[0]:
                best = (c, f"{NAMES[r]} {nm}")
    return best[1]


if __name__ == "__main__":
    print("helper module")

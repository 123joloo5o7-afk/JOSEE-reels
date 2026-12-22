#!/usr/bin/env python3
"""
card_reel.py – "Print"-Look nach Josees eigenem Schnitt:
grauer Hintergrund, weiße Karte mit weichem Schatten, darin die FL-Aufnahme.
Links ein schwarzer Streifen mit blauen Lissajous-Linien, im FL-Bereich ein weißes
Oszilloskop und grüne Pegel. Ganz dezent: eine feine Wellenlinie im weißen Kartenrand.

Zwei Quellen:
  --edit  VIDEO --rect x0 y0 x1 y1   Josees fertiger Schnitt; nur der Bildschirm-Ausschnitt
                                     wird übernommen (seine Visualizer sind schon drin)
  --fl    VIDEO --fl-start S --fl-crop x y w h --audio MP3 --text "Sample this|140 bpm c min"
                                     FL-Aufnahme + Audio; Visualizer werden ergänzt
"""
import argparse, subprocess, os
import numpy as np, cv2
from ornament import frame_layer
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
SERIF = "/usr/share/fonts/truetype/crimson/CrimsonText-Regular.ttf"
BG_TOP, BG_BOT = np.array([214, 219, 223]), np.array([193, 199, 204])
CARD = np.array([255, 255, 255])        # Weiß (Rahmen)
POWDER = np.array([190, 223, 242])      # Powder Blue (Hintergrund)
POPPY = (206, 46, 46)                   # Poppy Red
BLUE = np.array([150, 190, 255])


def find_serif():
    import glob
    own = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "CrimsonText-Regular.ttf")
    if os.path.exists(own):
        return own
    for p in glob.glob("/usr/share/fonts/**/CrimsonText-Regular.ttf", recursive=True):
        return p
    return "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"


def load_audio(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "2", "-ar", "44100", "-f", "f32le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2)
    return x / (np.abs(x).max() + 1e-9)


class Layout:
    def __init__(self, sw, sh):
        self.sw, self.sh = sw, sh
        self.mx, self.mt, self.mb = 16, 16, 16
        self.cw, self.ch = sw + 2 * self.mx, sh + self.mt + self.mb
        self.cx0 = (W - self.cw) // 2
        self.cy0 = int(960 - self.ch / 2)
        self.sx0, self.sy0 = self.cx0 + self.mx, self.cy0 + self.mt


def rrect_mask(w, h, r):
    m = np.zeros((h, w), np.uint8)
    cv2.rectangle(m, (r, 0), (w - 1 - r, h - 1), 255, -1); cv2.rectangle(m, (0, r), (w - 1, h - 1 - r), 255, -1)
    for cx, cy in ((r, r), (w - 1 - r, r), (r, h - 1 - r), (w - 1 - r, h - 1 - r)):
        cv2.circle(m, (cx, cy), r, 255, -1, cv2.LINE_AA)
    return m


def base_canvas(L):
    # fast schwarz, ganz leichter Lichtschein hinter der Karte
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cy = L.cy0 + L.ch / 2
    d = np.sqrt(((xx - W / 2) / 900) ** 2 + ((yy - cy) / 1100) ** 2)
    g = np.exp(-d ** 2 * 1.2)
    v = 0 * g + 2
    img = np.stack([v, v, v], -1)                                      # Schwarz, Mitte ganz leicht heller    # Schwarz -> zartes Babyblau in der Mitte
    rng = np.random.default_rng(7)
    # dunkler Schlagschatten unter der Karte
    sh = np.zeros((H, W), np.float32)
    cv2.rectangle(sh, (L.cx0 + 20, L.cy0 + 40), (L.cx0 + L.cw - 20, L.cy0 + L.ch + 36), 1, -1)
    sh = cv2.GaussianBlur(sh, (0, 0), 34) * 0.0
    img = img * (1 - sh[..., None])
    return np.clip(img, 0, 255).astype(np.uint8)


def margin_wave(img, L, x, t, sr=44100):
    """dezente Wellenlinie unter der Karte im Schwarz – kaum sichtbar"""
    i = int(t * sr); win = 4096
    seg = x[max(0, i - win):i, 0] + x[max(0, i - win):i, 1]
    if len(seg) < win:
        return
    n = L.cw - 160
    y = np.interp(np.linspace(0, win - 1, n), np.arange(win), seg / 2)
    env = np.sin(np.linspace(0, np.pi, n)) ** 1.5
    yc = L.cy0 + L.ch + 120
    xs = L.cx0 + 80 + np.arange(n); ys = yc - y * env * 40
    pts = np.stack([xs, ys], 1).astype(np.int32)
    col = (255, 255, 255)
    cv2.polylines(img, [pts], False, col, 1, cv2.LINE_AA)


def glow_add(dst, layer, col, gain=1.0):
    small = cv2.resize(layer, (layer.shape[1] // 3, layer.shape[0] // 3), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 3)
    g = cv2.resize(small, (layer.shape[1], layer.shape[0]))
    a = np.maximum(layer.astype(np.float32), g.astype(np.float32) * 1.4 * gain)[..., None] / 255
    dst[:] = np.clip(dst * (1 - a) + col * a, 0, 255).astype(np.uint8)


class Viz:
    """ergänzt Lissajous-Streifen, weißes Oszi und Pegel (für die neue Sample-Aufnahme)"""
    def __init__(self, x):
        self.x = x; self.sr = 44100
        self.env = np.zeros(4); self.lv = np.zeros(2); self.pk = np.zeros(2)
        m = x.mean(1)
        self.bands = []
        for lo, hi in ((40, 160), (160, 600), (600, 2500), (2500, 9000)):
            b, a = __import__("scipy.signal", fromlist=["butter"]).butter(2, [lo, hi], "bandpass", fs=self.sr)
            self.bands.append(__import__("scipy.signal", fromlist=["lfilter"]).lfilter(b, a, m).astype(np.float32))
        self.ref = []
        for bd in self.bands:
            fr = bd[:len(bd) // 2048 * 2048].reshape(-1, 2048)
            self.ref.append(np.percentile(np.sqrt((fr ** 2).mean(1)), 95) + 1e-6)

    def strip(self, scr, sw, t):
        h = scr.shape[0]
        layer = np.zeros((h, sw), np.uint8)
        i = int(t * self.sr)
        for k in range(4):
            seg = self.bands[k][max(0, i - 2048):i]
            r = np.sqrt((seg ** 2).mean()) if len(seg) else 0
            self.env[k] = max(r, self.env[k] * 0.9)
        rows = 4; rh = h / rows
        xs = np.arange(sw)
        for r in range(rows):
            yc = rh * (r + 0.5)
            e = 0.35 + 0.5 * np.clip(self.env[r] / self.ref[r], 0, 1.0)
            for c in range(6):
                f = 0.8 + r * 0.35 + c * 0.28
                ph = t * (0.35 + 0.15 * c) * (1 if c % 2 else -1) + c * 1.3
                ys = yc + np.sin(xs / sw * 2 * np.pi * f + ph) * rh * 0.62 * e * (0.6 + 0.4 * np.cos(ph * 0.7 + c))
                cv2.polylines(layer, [np.stack([xs, ys], 1).astype(np.int32)], False, 255, 2, cv2.LINE_AA)
        sub = scr[:, :sw]
        sub[:] = 0
        sub[:] = cv2.cvtColor(layer, cv2.COLOR_GRAY2RGB)

    def scope(self, scr, x0, x1, yc, amp, t):
        i = int(t * self.sr); win = 7000
        m = self.x.mean(1)
        seg = m[max(0, i - 2 * win):i + win]
        if len(seg) < 2 * win:
            return
        z = np.where((seg[:-1] <= 0) & (seg[1:] > 0))[0]; z = z[(z > win // 2) & (z < len(seg) - win)]
        st = z[len(z) // 2] if len(z) else win // 2
        y = seg[st:st + win]
        n = x1 - x0
        ys = np.interp(np.linspace(0, win - 1, n), np.arange(win), y)
        env = np.sin(np.linspace(0, np.pi, n)) ** 0.8
        pts = np.stack([x0 + np.arange(n), yc - ys * env * amp], 1).astype(np.int32)
        cv2.polylines(scr, [pts], False, (214, 234, 248), 1, cv2.LINE_AA)
        for p in (pts[0], pts[-1]):
            cv2.circle(scr, tuple(int(v) for v in p), 3, (200, 200, 200), -1, cv2.LINE_AA)

    def meters(self, scr, x, y0, y1, t):
        i = int(t * self.sr)
        seg = self.x[max(0, i - 1470):i]
        for ch in range(2):
            r = np.sqrt((seg[:, ch] ** 2).mean()) if len(seg) else 0
            db = 20 * np.log10(r + 1e-6)
            v = np.clip((db + 45) / 47, 0, 1)
            self.lv[ch] = max(v, self.lv[ch] - 0.03)
            xx = x + ch * 17
            cv2.rectangle(scr, (xx, y0), (xx + 12, y1), (40, 44, 40), -1)
            top = int(y1 - (y1 - y0) * self.lv[ch])
            cv2.rectangle(scr, (xx, top), (xx + 12, y1), POPPY, -1)
            cv2.rectangle(scr, (xx, top), (xx + 12, top + 2), (255, 190, 180), -1)


def text_overlay(lines, size):
    f = ImageFont.truetype(find_serif(), size)
    lh = int(size * 1.08)
    w = int(max(f.getlength(l) for l in lines)) + 20
    im = Image.new("RGBA", (w, lh * len(lines) + 20), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for k, l in enumerate(lines):
        d.text(((w - f.getlength(l)) / 2, k * lh), l, font=f, fill=(255, 255, 255, 255))
    a = np.array(im)
    sh = cv2.GaussianBlur(a[..., 3], (0, 0), 4)
    return a, sh


def pinkify(scr, x_from=0):
    """rot/lachs/creme Clip-Wellenformen -> FL-Pink; Blau und Grün bleiben"""
    sub = scr[:, x_from:]
    hsv = cv2.cvtColor(sub, cv2.COLOR_RGB2HSV_FULL)
    h, sat, val = hsv[..., 0].astype(np.int16), hsv[..., 1], hsv[..., 2]
    sel = ((h >= 196) | (h <= 54)) & (sat > 40) & (val > 70)
    w = np.clip((sat.astype(np.float32) - 40) / 40, 0, 1) * sel
    hsv2 = hsv.copy()
    hsv2[..., 0] = 0
    hsv2[..., 1] = np.clip(np.maximum(sat, 120) * 1.15, 0, 210).astype(np.uint8)
    pk = cv2.cvtColor(hsv2, cv2.COLOR_HSV2RGB_FULL)
    sub[:] = (sub * (1 - w[..., None]) + pk * w[..., None]).astype(np.uint8)
    return scr


# Gesamtpalette: Schwarz, Weiß, FL-Pink, Lila-Schein
LUT_STRIP = None


def strip_lut():
    stops = [(0.0, (4, 4, 4)), (0.25, (30, 30, 30)), (0.55, (110, 110, 110)), (0.82, (200, 200, 200)), (1.0, (250, 250, 250))]
    lut = np.zeros((256, 3), np.float32)
    for i in range(256):
        g = i / 255
        for (a0, c0), (a1, c1) in zip(stops, stops[1:]):
            if a0 <= g <= a1:
                k = (g - a0) / (a1 - a0); lut[i] = np.array(c0) * (1 - k) + np.array(c1) * k; break
    return lut.astype(np.uint8)


def soften_strip(scr, sw_):
    """blauen Visualizer weich, grob und in Lila/Pink"""
    global LUT_STRIP
    if LUT_STRIP is None:
        LUT_STRIP = strip_lut()
    sub = scr[:, :sw_]
    lum = sub.max(2)
    h, w = lum.shape
    small = cv2.resize(lum, (max(1, w // 6), max(1, h // 6)), interpolation=cv2.INTER_AREA)
    up = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    up = cv2.GaussianBlur(up, (0, 0), 6)
    soft = cv2.GaussianBlur(lum, (0, 0), 2.2)
    mix = cv2.addWeighted(up, 0.95, soft, 0.35, 0)
    sub[:] = LUT_STRIP[mix]
    return scr


def recolor_meters(scr, x_from):
    sub = scr[int(scr.shape[0] * 0.4):, x_from:x_from + 110]
    hsv = cv2.cvtColor(sub, cv2.COLOR_RGB2HSV_FULL)
    h, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    sel = (h >= 55) & (h <= 125) & (sat > 50) & (val > 30)
    if sel.any():
        hsv[..., 0][sel] = 0
        hsv[..., 1][sel] = 198
        hsv[..., 2][sel] = np.clip(val[sel].astype(np.int16) + 20, 0, 206).astype(np.uint8)
        sub[:] = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB_FULL)
    return scr


def grade(scr):
    # leichte Schärfe + etwas Kontrast, Farben unverändert
    bl = cv2.GaussianBlur(scr, (0, 0), 1.2)
    s = cv2.addWeighted(scr, 1.45, bl, -0.45, 0)
    return cv2.convertScaleAbs(s, alpha=1.06, beta=-6)


_RNG = np.random.default_rng(3)
_VIG = None


def vhs(img, f):
    """VHS-Look: weiche Horizontale, Farbversatz, Scanlines, Rauschen, Knistern, Tracking"""
    global _VIG
    if _VIG is None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.75)) ** 2)
        _VIG = np.clip(1.08 - 0.5 * d ** 2, 0.45, 1.0)[..., None]
    rng = np.random.default_rng(f * 7919 + 1)
    soft = cv2.resize(cv2.resize(img, (W // 2, H), interpolation=cv2.INTER_AREA), (W, H), interpolation=cv2.INTER_LINEAR)
    out = soft.astype(np.float32)
    # Farbversatz (Chroma Bleed)
    out[..., 0] = np.roll(out[..., 0], 4, 1)
    out[..., 2] = np.roll(out[..., 2], -3, 1)
    out[..., 0] = cv2.GaussianBlur(out[..., 0], (0, 0), sigmaX=2.5, sigmaY=0.3)
    out[..., 2] = cv2.GaussianBlur(out[..., 2], (0, 0), sigmaX=2.5, sigmaY=0.3)
    # Tracking-Band, das langsam durchs Bild wandert
    yb = int((f * 6) % (H + 300)) - 150
    if 0 < yb < H - 40:
        band = slice(yb, yb + 34)
        sh = rng.integers(-10, 10)
        out[band] = np.roll(out[band], sh, 1) * 1.08 + 10
    # leichtes Zeilenzittern
    jit = rng.normal(0, 0.6, H).astype(np.float32)
    mapx = (np.arange(W, dtype=np.float32)[None, :] + jit[:, None]).astype(np.float32)
    mapy = np.repeat(np.arange(H, dtype=np.float32)[:, None], W, 1)
    out = cv2.remap(out, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    # Scanlines
    out[::3] *= 0.86
    # Rauschen + Knistern (helle Störpunkte)
    out += rng.normal(0, 7, (H // 2, W // 2, 1)).repeat(2, 0).repeat(2, 1)
    n = rng.integers(20, 60)
    ys, xs = rng.integers(0, H, n), rng.integers(0, W, n)
    for y, x in zip(ys, xs):
        cv2.line(out, (int(x), int(y)), (int(x + rng.integers(3, 18)), int(y)), ((235,)*3 if DARK else (20,)*3), 1)
    g = out.mean(2, keepdims=True)
    out = out * 0.25 + g * 0.75                           # fast schwarz-weiß, nur Hauch Farbversatz
    out = out * _VIG if DARK else 255 - (255 - out) * _VIG
    out = out * 0.93 + 8                                # angehobene Schwärzen
    return np.clip(out, 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edit"); ap.add_argument("--rect", type=int, nargs=4)
    ap.add_argument("--fl"); ap.add_argument("--fl-start", type=float, default=0)
    ap.add_argument("--fl-crop", type=int, nargs=4); ap.add_argument("--audio")
    ap.add_argument("--text", default=""); ap.add_argument("--title", default="")
    ap.add_argument("--start", type=float, default=0.0); ap.add_argument("--dur", type=float, default=0.0)
    ap.add_argument("--dark", action="store_true"); ap.add_argument("--novhs", action="store_true"); ap.add_argument("--out", required=True)
    ap.add_argument("--stills", default="")
    ap.add_argument("--strip", type=float, default=0.177)
    a = ap.parse_args()
    stills = [float(s) for s in a.stills.split(",")] if a.stills else None
    global STRIP, DARK
    DARK = a.dark

    if a.edit:
        x0, y0, x1, y1 = a.rect
        sw0, sh0 = x1 - x0 + 1, y1 - y0 + 1
        sw = 820; sh = int(round(sh0 * sw / sw0))
        audio_src = a.edit
        vf = f"crop={sw0}:{sh0}:{x0}:{y0},scale={sw}:{sh}:flags=lanczos"
        src, ss = a.edit, 0
    elif not a.fl:
        sw, sh = 820, 497
        audio_src = a.audio
        vf = None; src, ss = None, 0
    else:
        sw, sh = 820, 497
        audio_src = a.audio
        cx, cy, cw, ch = a.fl_crop
        strip_w = int(round(sw * a.strip))
        vf = f"fps={FPS},crop={cw}:{ch}:{cx}:{cy},scale={sw - strip_w}:{sh}:flags=lanczos"
        src, ss = a.fl, a.fl_start
    x = load_audio(audio_src)
    dur = len(x) / 44100
    T0 = a.start
    if a.edit:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.edit],
                                   capture_output=True, text=True).stdout)
    STRIP = int(round(sw * a.strip))
    if a.dur:
        dur = min(a.dur, dur - T0)
    elif T0:
        dur = dur - T0
    L = Layout(sw, sh)
    CY0, SY0 = L.cy0, L.sy0
    OA, OK = frame_layer(W, H, (L.sx0, L.sy0, L.sx0 + sw, L.sy0 + sh), title=a.title.split('|') if a.title else None, font=find_serif())
    OA = OA.astype(np.float32)[..., None] / 255; OK = OK.astype(np.float32)[..., None] / 255
    global BW_BODY, BW_STRIP
    xg = np.arange(256, dtype=np.float32)
    BW_BODY = (255 / (1 + np.exp(-(xg - 92) / 1.6))).astype(np.uint8)    # fast binär: Schwarz oder Weiß
    BW_STRIP = (255 / (1 + np.exp(-(xg - 70) / 1.6))).astype(np.uint8)
    base = base_canvas(L)
    global FRAME_M, SCR_M, LOGO
    FRAME_M = rrect_mask(L.cw, L.ch, 44); SCR_M = np.full((sh, sw), 255, np.uint8)
    lg = cv2.imread(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "logo.png"), cv2.IMREAD_UNCHANGED)
    lw = 170; LOGO = cv2.resize(lg, (lw, int(lg.shape[0] * lw / lg.shape[1])), interpolation=cv2.INTER_AREA)
    V = Viz(x)
    txt = text_overlay(a.text.split("|"), 46) if a.text else None
    pw = sw if a.edit else sw - STRIP

    rd = None if src is None else subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{ss + T0:.3f}", "-i", src, "-t", f"{dur + 0.2:.3f}",
                           "-vf", vf, "-r", str(FPS), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    # Übersicht der ganzen Wellenform (für den Audio-only-Modus)
    ov_w = sw - STRIP - 60
    seg = np.abs(x.mean(1)); hop = max(1, len(seg) // ov_w)
    env = seg[:hop * ov_w].reshape(ov_w, hop).max(1); env = env / (env.max() + 1e-9)
    out = None
    if not stills:
        out = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                "-r", str(FPS), "-i", "-", "-ss", f"{T0:.3f}", "-i", audio_src, "-t", f"{dur:.3f}", "-af", f"afade=t=in:d=0.08,afade=t=out:st={max(0, dur - 0.6):.3f}:d=0.6", "-map", "0:v", "-map", "1:a",
                                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M",
                                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", a.out],
                               stdin=subprocess.PIPE)
    fsz = pw * sh * 3
    n = int(dur * FPS); last = None
    for f in range(n):
        raw = rd.stdout.read(fsz) if rd else b""
        if len(raw) == fsz:
            last = np.frombuffer(raw, np.uint8).reshape(sh, pw, 3)
        elif last is None:
            last = np.zeros((sh, pw, 3), np.uint8)
        t = f / FPS
        if stills and not any(abs(t - s) < 0.5 / FPS for s in stills):
            continue
        img = base.copy()
        L.cy0 = CY0
        margin_wave(img, L, x, t + T0)
        if a.edit:
            scr = pinkify(grade(last), STRIP)
            scr = recolor_meters(scr, STRIP)
            V.strip(scr, STRIP, t + T0)                 # Visualizer wie beim neuen Sample
            cv2.line(scr, (STRIP, 0), (STRIP, sh), (20, 20, 20), 2)
        elif rd is None:
            scr = np.zeros((sh, sw, 3), np.uint8)
            ox = STRIP + 30; oy = int(sh * 0.22); oh = int(sh * 0.16)
            played = int(ov_w * (t + T0) / (len(x) / 44100))
            for i, e in enumerate(env):
                hgt = int(e * oh)
                col = (255, 255, 255) if i <= played else (150, 150, 150)
                if i <= played or i % 3 == 0:
                    cv2.line(scr, (ox + i, oy - hgt), (ox + i, oy + hgt), col, 1)
            cv2.line(scr, (ox + played, oy - oh - 8), (ox + played, oy + oh + 8), (255, 255, 255), 2)
            V.strip(scr, STRIP, t + T0)
            V.meters(scr, STRIP + 30, int(sh * 0.47), sh - 26, t + T0)
            V.scope(scr, STRIP + 80, sw - 40, int(sh * 0.70), sh * 0.26, t + T0)
            cv2.line(scr, (STRIP, 0), (STRIP, sh), (20, 20, 20), 2)
        else:
            scr = np.zeros((sh, sw, 3), np.uint8)
            scr[:, STRIP:] = grade(last)
            pinkify(scr, STRIP)
            V.strip(scr, STRIP, t + T0)
            V.meters(scr, STRIP + 30, int(sh * 0.47), sh - 26, t + T0)
            V.scope(scr, STRIP + 80, sw - 40, int(sh * 0.74), sh * 0.30, t + T0)
            cv2.line(scr, (STRIP, 0), (STRIP, sh), (20, 20, 20), 2)
        if txt is not None and t < 3.0:
            al = 1.0 if t < 2.4 else max(0, (3.0 - t) / 0.6)
            ta, tsh = txt; th, tw = ta.shape[:2]
            ox, oy = (sw - tw) // 2, int(sh * 0.5 - th / 2)
            reg = scr[oy:oy + th, ox:ox + tw].astype(np.float32)
            reg *= 1 - (tsh[..., None] / 255 * 0.35 * al)
            aa = ta[..., 3:4] / 255 * al
            reg = reg * (1 - aa) + ta[..., :3] * aa
            scr[oy:oy + th, ox:ox + tw] = reg.astype(np.uint8)
        gsc = cv2.cvtColor(scr, cv2.COLOR_RGB2GRAY)
        body = gsc[:, STRIP:]
        body = cv2.addWeighted(body, 1.8, cv2.GaussianBlur(body, (0, 0), 1.0), -0.8, 0)   # extra Schärfe
        strip = gsc[:, :STRIP]
        gsc = np.concatenate([BW_STRIP[strip], BW_BODY[body]], 1)
        scr = cv2.cvtColor(gsc, cv2.COLOR_GRAY2RGB)
        dy = int(round(9 * np.sin(2 * np.pi * t / 6.5)))           # sanftes Schweben
        L.cy0, L.sy0 = CY0 + dy, SY0 + dy
        # Ambilight: weicher Farbschein der Aufnahme ins Schwarz
        sm = cv2.resize(scr, (sw // 16, sh // 16), interpolation=cv2.INTER_AREA)
        pad = 14
        smp = cv2.copyMakeBorder(sm, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
        smp = cv2.GaussianBlur(smp, (0, 0), 5)
        gw, gh = (sw // 16 + 2 * pad) * 16, (sh // 16 + 2 * pad) * 16
        amb = cv2.resize(smp, (gw, gh), interpolation=cv2.INTER_LINEAR).astype(np.float32)
        gx0 = L.sx0 + sw // 2 - gw // 2; gy0 = L.sy0 + sh // 2 - gh // 2
        ya, yb = max(0, gy0), min(H, gy0 + gh); xa, xb = max(0, gx0), min(W, gx0 + gw)
        reg = img[ya:yb, xa:xb].astype(np.float32)
        img[ya:yb, xa:xb] = np.clip(reg + amb[ya - gy0:yb - gy0, xa - gx0:xb - gx0] * 0.0, 0, 255).astype(np.uint8)
        # weißer Rahmen
        fr = img[L.cy0:L.cy0 + L.ch, L.cx0:L.cx0 + L.cw]
        pass
        si = img[L.sy0:L.sy0 + sh, L.sx0:L.sx0 + sw]
        a2 = (SCR_M[..., None] / 255.0)
        si[:] = (si * (1 - a2) + scr * a2).astype(np.uint8)
        lgx = (W - LOGO.shape[1]) // 2
        lgy = CY0 + L.ch + 210
        la = LOGO[..., 3:4] / 255.0 * 1.0
        img[lgy:lgy + LOGO.shape[0], lgx:lgx + LOGO.shape[1]] = (img[lgy:lgy + LOGO.shape[0], lgx:lgx + LOGO.shape[1]] * (1 - la) + 255 * la).astype(np.uint8)
        img = 255 - img                                                   # invertiert: Weiß <-> Schwarz
        oa, ok_ = (np.roll(OA, dy, 0), np.roll(OK, dy, 0)) if dy else (OA, OK)
        img = (img * (1 - ok_) + 255 * ok_)
        img = (img * (1 - oa)).astype(np.uint8)
        if a.dark:
            img = 255 - img
        if not a.novhs:
            img = vhs(img, f)
        if stills:
            Image.fromarray(img).save(f"/tmp/card_{t:05.2f}.jpg", quality=90)
        else:
            out.stdin.write(img.tobytes())
    if rd:
        rd.kill()
    if out:
        out.stdin.close(); out.wait(); print("✓", a.out)


if __name__ == "__main__":
    main()

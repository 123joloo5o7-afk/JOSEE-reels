#!/usr/bin/env python3
"""
josee lab – 10 Dashboard-Designs (Blueprint), nur Lead-Melodie als MIDI-Visual.

  python3 calm_designs.py beat.wav --bpm 180 --drop-bar 4 --bars 22 --title calm --design 1..10
"""
import argparse, subprocess, sys, math
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from make_reel import load_audio, analyse
import lab_reel as LR
from lead import lead_track, runs

W, H, FPS = 1080, 1920, 30
NAMES = LR.NAMES
F_ANTON = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "assets", "Anton-Regular.ttf")
LR.apply_theme("blueprint")
BG, LINE, INK, MUTE, ACC, ACC_L, ACC_XL, PAPER = LR.BG, LR.LINE, LR.INK, LR.MUTE, LR.ACC, LR.ACC_L, LR.ACC_XL, LR.PAPER
ROW_D = LR.ROW_D
tm, bl = LR.tm, LR.bl

_big = {}
def tbig(s, size):
    k = (s, size)
    if k not in _big:
        f = ImageFont.truetype(F_ANTON, size)
        d = ImageDraw.Draw(Image.new("L", (1, 1)))
        im = Image.new("L", (int(d.textlength(s, font=f)) + 8, int(size * 1.4)), 0)
        ImageDraw.Draw(im).text((4, 0), s, font=f, fill=255)
        m = np.asarray(im, np.float32) / 255
        ys, xs = np.where(m > 0)
        _big[k] = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1] if len(ys) else m
    return _big[k]


def nname(m):
    return f"{NAMES[m % 12]}{m // 12 - 1}"


# ---------------- Daten ----------------
def prepare(a):
    bar = 240 / a.bpm; beat = bar / 4
    t0 = a.drop_bar * bar; dur = a.bars * bar; n = int(dur * FPS)
    x, sr = load_audio(a.audio)
    clip = x[int(t0 * sr):int((t0 + dur) * sr)]
    spec, bass, pulse, wave = analyse(clip, sr, n)
    wave = [w_ / (np.abs(w_).max() + 0.08) for w_ in wave]
    pitch = lead_track(clip, sr, n)
    notes = runs(pitch)
    v = pitch[pitch >= 0]
    lo = int(v.min()) - 2 if len(v) else 60; hi = int(v.max()) + 2 if len(v) else 72
    while hi - lo < 11:
        lo -= 1; hi += 1
    chroma = np.zeros((n, 12))
    for s, e, m in notes:
        chroma[s:e, m % 12] = 1
    chs = np.zeros_like(chroma)
    for f in range(n):
        chs[f] = chroma[f] if f == 0 else chs[f - 1] * 0.9 + chroma[f] * 0.3
    xr = LR.raw_audio(a.audio, sr); kw = LR.kweight(xr, sr)
    hop = sr // 10
    mom_song = np.array([-0.691 + 10 * np.log10(np.mean(kw[max(0, i - int(0.4 * sr)):i] ** 2) + 1e-12)
                         for i in range(hop, len(kw), hop)])
    npk = 300; seg = len(xr) // npk
    peaks = np.array([np.abs(xr[i * seg:(i + 1) * seg]).max() for i in range(npk)]); peaks /= peaks.max()
    last = np.full(n, -1); cur = -1
    for f in range(n):
        if pitch[f] >= 0:
            cur = pitch[f]
        last[f] = cur
    # eigenes Spektrum ohne Clipping, jedes Band einzeln normiert
    nf = 2048; wn = np.hanning(nf); fr = np.fft.rfftfreq(nf, 1 / sr)
    edges = np.geomspace(40, 16000, 49)
    bidx = [np.where((fr >= edges[i]) & (fr < edges[i + 1]))[0] for i in range(48)]
    bidx = [b if len(b) else np.array([np.searchsorted(fr, edges[i])]) for i, b in enumerate(bidx)]
    padc = np.concatenate([np.zeros(nf), clip, np.zeros(nf)])
    raw = np.zeros((n, 48))
    for f in range(n):
        c = int(f * sr / FPS) + nf
        mg = np.abs(np.fft.rfft(padc[c - nf // 2:c + nf // 2] * wn))
        raw[f] = [mg[b].mean() for b in bidx]
    raw = 20 * np.log10(raw + 1e-6)
    lo_b = np.percentile(raw, 5, axis=0); hi_b = np.percentile(raw, 99.5, axis=0) + 3
    specn = np.clip((raw - lo_b) / (hi_b - lo_b + 1e-6), 0, 1) ** 1.6
    return dict(specn=specn, bar=bar, beat=beat, t0=t0, dur=dur, n=n, sr=sr, spec=spec, pulse=pulse, wave=wave, pitch=pitch,
                notes=notes, lo=lo, hi=hi, chs=chs, xr=xr, kw=kw, mom_song=mom_song, peaks=peaks,
                song_len=len(xr) / sr, last=last, bpm=a.bpm, drop_bar=a.drop_bar, title=a.title, spec_peak=np.zeros(48))


# ---------------- Grundelemente ----------------
def paper(kind):
    img = np.zeros((H, W, 3), np.float32) + BG
    if kind == "grid":
        for x in range(0, W, 30):
            img[:, x] = img[:, x] * 0.85 + LINE * 0.15
        for y in range(0, H, 30):
            img[y] = img[y] * 0.85 + LINE * 0.15
        for x in range(0, W, 150):
            img[:, x] = img[:, x] * 0.7 + LINE * 0.3
        for y in range(0, H, 150):
            img[y] = img[y] * 0.7 + LINE * 0.3
    elif kind == "dots":
        for y in range(15, H, 30):
            for x in range(15, W, 30):
                img[y:y + 2, x:x + 2] = LINE
    return img


def frame_box(img, r, num, title):
    x0, y0, x1, y1 = r
    cv2.rectangle(img, (x0, y0), (x1, y1), tuple(LINE), 1)
    L = 16
    for (cx, cy, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        cv2.line(img, (cx, cy), (cx + dx * L, cy), tuple(ACC_L), 2)
        cv2.line(img, (cx, cy), (cx, cy + dy * L), tuple(ACC_L), 2)
    bl(img, tm(num, 18, True), x0 + 14, y0 + 10, ACC)
    bl(img, tm(title, 18, True), x0 + 50, y0 + 10, INK)
    return (x0 + 14, y0 + 44, x1 - 14, y1 - 14)


def logo(img, x, y, w, D):
    if "logo" not in D or D["logo"][0] != w:
        lg = cv2.imread(LR.LOGO, cv2.IMREAD_UNCHANGED)
        lg = cv2.resize(lg, (w, int(lg.shape[0] * w / lg.shape[1])), interpolation=cv2.INTER_AREA)
        a = lg[..., 3].astype(np.float32) / 255
        tt = np.linspace(0, 1, a.shape[0])[:, None, None]
        D["logo"] = (w, a, INK * (1 - tt) + ACC * tt)
    _, a, col = D["logo"]
    h = a.shape[0]
    img[y:y + h, x:x + w] = img[y:y + h, x:x + w] * (1 - a[..., None]) + col * a[..., None]


# ---------------- Panels ----------------
def roll_h(img, r, D, f, style="block"):
    x0, y0, x1, y1 = r
    lo, hi = D["lo"], D["hi"]; K = hi - lo + 1
    keyw = 70
    gx0, gw = x0 + keyw, x1 - x0 - keyw
    rowh = (y1 - y0 - 30) / K
    ytop = y0 + 30
    page_frames = int(4 * D["bar"] * FPS)
    page = f // page_frames; pf0 = page * page_frames
    for k in range(K):
        m = hi - k; y = ytop + k * rowh
        if m % 12 in (1, 3, 6, 8, 10):
            cv2.rectangle(img, (gx0, int(y)), (x1, int(y + rowh)), tuple(ROW_D), -1)
        bl(img, tm(nname(m), 13), x0 + 4, y + rowh / 2 - 9, MUTE)
    for s in range(17):
        xg = int(gx0 + s * gw / 16)
        cv2.line(img, (xg, ytop), (xg, y1), tuple(LINE * (1.25 if s % 4 == 0 else 0.85)), 1)
    for b in range(4):
        bl(img, tm(str(D["drop_bar"] + page * 4 + b + 1), 16), gx0 + b * gw / 4 + 6, y0 + 4, MUTE)
    pts = []
    for s, e, m in D["notes"]:
        if e <= pf0 or s >= pf0 + page_frames:
            continue
        a_, b_ = max(s, pf0), min(e, pf0 + page_frames)
        xa = gx0 + (a_ - pf0) / page_frames * gw; xb = gx0 + (b_ - pf0) / page_frames * gw
        y = ytop + (hi - m) * rowh
        active = s <= f < e; played = s <= f
        col = ACC if active else (ACC_L if played else ACC_XL)
        if style == "block":
            if active:
                glow = np.zeros((int(rowh) + 40, int(xb - xa) + 40), np.float32)
                cv2.rectangle(glow, (20, 20), (20 + int(xb - xa), 20 + int(rowh)), 1, -1)
                glow = cv2.GaussianBlur(glow, (0, 0), 9)
                gy0, gx0_ = int(y) - 20, int(xa) - 20
                sub = img[max(0, gy0):gy0 + glow.shape[0], max(0, gx0_):gx0_ + glow.shape[1]]
                sub += glow[:sub.shape[0], :sub.shape[1], None] * ACC * 0.5
            rr = int(max(2, rowh * 0.3))
            cv2.rectangle(img, (int(xa) + 2, int(y + 2)), (max(int(xa) + 4, int(xb) - 2), int(y + rowh - 2)), tuple(col), -1, cv2.LINE_AA)
        elif style == "thin":
            cy = int(y + rowh / 2)
            cv2.line(img, (int(xa) + 3, cy), (max(int(xa) + 4, int(xb) - 3), cy), tuple(col), max(3, int(rowh * 0.35)), cv2.LINE_AA)
            cv2.circle(img, (int(xa) + 3, cy), max(3, int(rowh * 0.3)), tuple(col), -1, cv2.LINE_AA)
        if style == "contour":
            pts.append((xa, y + rowh / 2, xb, col, active))
    if style == "contour":
        for i in range(1, len(pts)):
            cv2.line(img, (int(pts[i - 1][2]), int(pts[i - 1][1])), (int(pts[i][0]), int(pts[i][1])), tuple(ACC_XL), 2, cv2.LINE_AA)
        for xa, cy, xb, col, active in pts:
            cv2.line(img, (int(xa), int(cy)), (int(xb), int(cy)), tuple(col), 3, cv2.LINE_AA)
            cv2.circle(img, (int(xa), int(cy)), 9 if active else 6, tuple(col), -1, cv2.LINE_AA)
            if active:
                cv2.circle(img, (int(xa), int(cy)), 16, tuple(ACC), 2, cv2.LINE_AA)
    m = D["pitch"][f]
    if m >= 0:
        y = ytop + (hi - m) * rowh
        cv2.rectangle(img, (x0, int(y)), (gx0 - 4, int(y + rowh)), tuple(ACC), -1)
        bl(img, tm(nname(m), 14, True), x0 + 4, y + rowh / 2 - 10, BG)
    px = int(gx0 + (f - pf0) / page_frames * gw)
    cv2.line(img, (px, ytop - 6), (px, y1), tuple(INK), 2)


def roll_v(img, r, D, f):
    x0, y0, x1, y1 = r
    lo, hi = D["lo"], D["hi"]; K = hi - lo + 1
    kb_h = 110
    kby = y1 - kb_h
    colw = (x1 - x0) / K
    span = int(3.0 * FPS)
    for k in range(K):
        m = lo + k; xa = x0 + k * colw
        if m % 12 in (1, 3, 6, 8, 10):
            cv2.rectangle(img, (int(xa), y0), (int(xa + colw), kby), tuple(ROW_D), -1)
        cv2.line(img, (int(xa), y0), (int(xa), kby), tuple(LINE * 0.8), 1)
    beat_f = D["beat"] * FPS
    k0 = int(f / beat_f)
    for k in range(k0, k0 + 14):
        yy = kby - (k * beat_f - f) / span * (kby - y0)
        if y0 <= yy <= kby:
            cv2.line(img, (x0, int(yy)), (x1, int(yy)), tuple(LINE * (1.3 if k % 4 == 0 else 0.9)), 1)
    for s, e, m in D["notes"]:
        if e < f or s > f + span:
            continue
        xa = x0 + (m - lo) * colw
        ya = kby - (e - f) / span * (kby - y0); yb = kby - (s - f) / span * (kby - y0)
        ya, yb = max(y0, ya), min(kby, yb)
        active = s <= f < e
        col = ACC if active else ACC_L
        cv2.rectangle(img, (int(xa + 4), int(ya)), (int(xa + colw - 4), int(yb)), tuple(col), -1, cv2.LINE_AA)
        if active:
            g = np.zeros((int(yb - ya) + 60, int(colw) + 60), np.float32)
            cv2.rectangle(g, (30, 30), (30 + int(colw), 30 + int(yb - ya)), 1, -1)
            g = cv2.GaussianBlur(g, (0, 0), 14)
            gy, gx = int(ya) - 30, int(xa) - 30
            sub = img[max(0, gy):gy + g.shape[0], max(0, gx):gx + g.shape[1]]
            sub += g[:sub.shape[0], :sub.shape[1], None] * ACC * 0.45
    for k in range(K):
        m = lo + k; xa = x0 + k * colw
        black = m % 12 in (1, 3, 6, 8, 10)
        on = D["pitch"][f] == m
        col = ACC if on else (ROW_D if black else INK * 0.92)
        cv2.rectangle(img, (int(xa + 2), kby + 6), (int(xa + colw - 2), y1 - (40 if black else 0)), tuple(col), -1)
        if m % 12 == 0:
            bl(img, tm(nname(m), 13), xa + 4, y1 - 22, BG)
    cv2.line(img, (x0, kby), (x1, kby), tuple(ACC), 2)


def big_note(img, r, D, f):
    x0, y0, x1, y1 = r
    m = D["pitch"][f]; last = D["last"][f]
    show = m if m >= 0 else last
    if show >= 0:
        txt = nname(show)
        size = int(min((y1 - y0) * 0.62, (x1 - x0) / (0.42 * len(txt) + 0.2)))
        g = tbig(txt, size)
        col = ACC if m >= 0 else ACC_XL
        bl(img, g, x0 + (x1 - x0 - g.shape[1]) / 2, y0 + (y1 - y0 - g.shape[0]) / 2 - 20, col)
    hist = [nn for nn in D["notes"] if nn[0] <= f][-7:]
    xs = x0 + 6
    for s, e, mm in hist:
        bl(img, tm(nname(mm), 16), xs, y1 - 26, MUTE); xs += 70


def circle(img, r, D, f):
    x0, y0, x1, y1 = r
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + 10
    R = min(x1 - x0, y1 - y0) / 2 - 40
    p = float(D["pulse"][f])
    cv2.circle(img, (int(cx), int(cy)), int(R), tuple(LINE), 1, cv2.LINE_AA)
    cv2.circle(img, (int(cx), int(cy)), int(R * (0.25 + 0.06 * p)), tuple(ACC_XL), 1, cv2.LINE_AA)
    pos = lambda pc: (cx + R * math.sin(pc / 12 * 2 * math.pi), cy - R * math.cos(pc / 12 * 2 * math.pi))
    for pc in range(12):
        px, py = pos(pc)
        e = float(D["chs"][f][pc])
        cv2.circle(img, (int(px), int(py)), int(6 + 14 * min(e, 1)), tuple(ACC if e > 0.5 else ACC_XL), -1, cv2.LINE_AA)
        lx, ly = cx + (R + 26) * math.sin(pc / 12 * 2 * math.pi), cy - (R + 26) * math.cos(pc / 12 * 2 * math.pi)
        bl(img, tm(NAMES[pc], 16), lx - 10, ly - 10, MUTE)
    hist = [nn for nn in D["notes"] if nn[0] <= f][-12:]
    for i in range(1, len(hist)):
        a_ = pos(hist[i - 1][2] % 12); b_ = pos(hist[i][2] % 12)
        k = i / len(hist)
        cv2.line(img, (int(a_[0]), int(a_[1])), (int(b_[0]), int(b_[1])), tuple(ACC_XL * (1 - k) + ACC * k), 2, cv2.LINE_AA)
    m = D["pitch"][f]
    if m >= 0:
        g = tbig(nname(m), int(R * 0.45))
        bl(img, g, cx - g.shape[1] / 2, cy - g.shape[0] / 2, INK)


def clip_art(img, r, D, f, style="dots"):
    x0, y0, x1, y1 = r
    AW, AH = x1 - x0, y1 - y0
    cell = 12
    key = (AW, AH)
    if D.get("artgrid", (None,))[0] != key:
        gy, gx = np.mgrid[0:AH // cell, 0:AW // cell].astype(np.float32)
        D["artgrid"] = (key, (gx + 0.5) * cell, (gy + 0.5) * cell)
    _, ccx, ccy = D["artgrid"]
    t = f / FPS; p = float(D["pulse"][f])
    field = np.zeros_like(ccx)
    cx_, cy_ = AW / 2, AH / 2
    for pc in range(12):
        e = float(D["chs"][f][pc]); ang = pc / 12 * 2 * math.pi + t * 0.2
        for ring, sc in ((0.3, 1.0), (0.16, 0.6)):
            bx = cx_ + math.cos(ang) * AW * ring; by = cy_ + math.sin(ang) * AH * ring
            rad = (14 + 34 * min(e, 1.2)) * sc
            field += (0.2 + e) * np.exp(-((ccx - bx) ** 2 + (ccy - by) ** 2) / (2 * rad ** 2))
    field += (0.3 + 0.8 * p) * np.exp(-((ccx - cx_) ** 2 + (ccy - cy_) ** 2) / (2 * (22 + 16 * p) ** 2))
    field = field + field[:, ::-1]
    field = (field / (field.max() + 1e-6)) ** 1.6
    sub = img[y0:y1, x0:x1]
    sub[:] = PAPER
    ramp = " .:-=+*#%@"
    for (yy, xx), v in np.ndenumerate(field):
        if v > 0.05:
            col = INK * (1 - v) * 0.6 + ACC * v
            cx, cy = int(ccx[yy, xx]), int(ccy[yy, xx])
            if style == "dots":
                cv2.circle(sub, (cx, cy), max(1, int(v * cell * 0.6)), tuple(col), -1, cv2.LINE_AA)
            elif style == "squares":
                hs = max(1, int(v * cell * 0.48)); cv2.rectangle(sub, (cx - hs, cy - hs), (cx + hs, cy + hs), tuple(col), -1)
            else:
                bl(sub, tm(ramp[min(9, int(v * 9.99))], cell + 3, True), cx - cell // 2, cy - cell // 2 - 2, col)


def scope(img, r, D, f):
    x0, y0, x1, y1 = r
    cy = (y0 + y1) // 2
    cv2.line(img, (x0, cy), (x1, cy), tuple(LINE), 1)
    ws = D["wave"][f]
    pts = np.stack([np.linspace(x0, x1, len(ws)), cy - np.clip(ws, -1, 1) * (y1 - y0) * 0.4], 1).astype(np.int32)
    cv2.polylines(img, [pts], False, tuple(ACC_XL), 1, cv2.LINE_AA)
    sm = np.convolve(ws, np.ones(21) / 21, mode="same"); sm /= np.abs(sm).max() + 0.15
    pts = np.stack([np.linspace(x0, x1, len(sm)), cy - np.clip(sm, -1, 1) * (y1 - y0) * 0.4], 1).astype(np.int32)
    cv2.polylines(img, [pts], False, tuple(ACC), 3, cv2.LINE_AA)


def spectrum(img, r, D, f):
    x0, y0, x1, y1 = r
    sp = D["specn"][f]; D["spec_peak"] = np.maximum(D["spec_peak"] * 0.96, sp)
    nb = 48; bw = (x1 - x0) / nb; hh = y1 - y0
    for i in range(nb):
        v = float(sp[i]) * hh * 0.9; pk = float(D["spec_peak"][i]) * hh * 0.9
        xa = int(x0 + i * bw)
        cv2.rectangle(img, (xa + 1, int(y1 - v)), (int(xa + bw - 2), y1), tuple(ACC_L), -1)
        cv2.rectangle(img, (xa + 1, int(y1 - pk - 3)), (int(xa + bw - 2), int(y1 - pk)), tuple(INK), -1)


def wave_loud(img, r, D, f):
    x0, y0, x1, y1 = r
    t = f / FPS; prog = (D["t0"] + t) / D["song_len"]
    pk = D["peaks"]; npk = len(pk); cy = (y0 + y1) // 2
    for i in range(npk):
        xx = int(x0 + i / npk * (x1 - x0)); v = pk[i] * (y1 - y0) * 0.38
        cv2.line(img, (xx, int(cy - v)), (xx, int(cy + v)), tuple(ACC_L if i / npk < prog else LINE), 1)
    ms = D["mom_song"]
    pts = np.stack([x0 + np.linspace(0, 1, len(ms)) * (x1 - x0), y1 - np.clip((ms + 40) / 40, 0, 1) * (y1 - y0)], 1).astype(np.int32)
    cv2.polylines(img, [pts], False, tuple(ACC), 2, cv2.LINE_AA)
    xp = int(x0 + prog * (x1 - x0)); cv2.line(img, (xp, y0), (xp, y1), tuple(INK), 2)


def vector(img, r, D, f):
    x0, y0, x1, y1 = r
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2; R = min(x1 - x0, y1 - y0) // 2 - 6
    cv2.circle(img, (cx, cy), R, tuple(LINE), 1, cv2.LINE_AA)
    ws = D["wave"][f]; d = 7
    for xv, yv in zip(ws[:-d:3], ws[d::3]):
        cv2.circle(img, (int(cx + (xv - yv) * R * 0.7), int(cy - (xv + yv) * R * 0.5)), 2, tuple(ACC), -1)


def readouts(img, r, D, f, items=("BAR", "TEMPO", "NOTE", "LUFS")):
    x0, y0, x1, y1 = r
    t = f / FPS
    m = D["pitch"][f]
    ci = int((D["t0"] + t) * D["sr"]); kw = D["kw"]
    mom = -0.691 + 10 * np.log10(np.mean(kw[max(0, ci - int(0.4 * D["sr"])):ci] ** 2) + 1e-12)
    vals = {"BAR": f"{D['drop_bar'] + int(t / D['bar']) + 1}.{int((t % D['bar']) / D['beat']) + 1}",
            "TEMPO": f"{int(D['bpm'])} BPM", "NOTE": nname(m) if m >= 0 else "-", "LUFS": f"{mom:.1f}"}
    w = (x1 - x0) / len(items)
    for i, k in enumerate(items):
        bl(img, tm(k, 15), x0 + i * w, y0, MUTE)
        bl(img, tm(vals[k], 28), x0 + i * w, y0 + 22, INK)


PANELS = {"roll": ("ROLL", roll_h), "roll_thin": ("ROLL", lambda i, r, D, f: roll_h(i, r, D, f, "thin")),
          "roll_contour": ("CONTOUR", lambda i, r, D, f: roll_h(i, r, D, f, "contour")), "fall": ("FALL", roll_v),
          "note": ("NOTE", big_note), "circle": ("CIRCLE", circle),
          "art": ("CLIP", clip_art), "art_sq": ("CLIP", lambda i, r, D, f: clip_art(i, r, D, f, "squares")),
          "art_ascii": ("CLIP", lambda i, r, D, f: clip_art(i, r, D, f, "ascii")),
          "scope": ("SCOPE", scope), "spectrum": ("SPECTRUM", spectrum), "wave": ("WAVEFORM / LOUDNESS", wave_loud),
          "vector": ("VECTOR", vector)}

# Designs: Hintergrund, Logo (x, y, Breite), Panels [(art, rect)], Readouts-Rect
DESIGNS = {
    1: ("grid", (850, 96, 180), [("roll", (40, 150, 1040, 1010)), ("art", (40, 1150, 525, 1650)),
                                 ("scope", (555, 1150, 1040, 1390)), ("spectrum", (555, 1410, 1040, 1650))], (60, 1035, 1020, 1100)),
    2: ("dots", (850, 96, 180), [("fall", (40, 150, 1040, 1230)), ("note", (40, 1270, 420, 1650)),
                                 ("scope", (440, 1270, 1040, 1450)), ("spectrum", (440, 1470, 1040, 1650))], None),
    3: ("grid", (450, 96, 180), [("circle", (90, 160, 990, 1060)), ("roll_thin", (40, 1100, 1040, 1480))], (60, 1510, 1020, 1580)),
    4: ("none", (850, 96, 180), [("art_ascii", (140, 150, 940, 950)), ("roll_contour", (40, 990, 1040, 1460))], (60, 1490, 1020, 1560)),
    5: ("grid", (850, 96, 180), [("roll_contour", (40, 150, 1040, 1100)), ("wave", (40, 1130, 1040, 1300)),
                                 ("scope", (40, 1320, 690, 1650)), ("vector", (710, 1320, 1040, 1650))], None),
    6: ("dots", (850, 96, 180), [("note", (40, 150, 1040, 640)), ("roll", (40, 670, 1040, 1360)), ("spectrum", (40, 1390, 1040, 1650))], None),
    7: ("grid", (850, 96, 180), [("roll_thin", (40, 150, 1040, 820)), ("art_sq", (40, 850, 530, 1240)),
                                 ("circle", (550, 850, 1040, 1240)), ("scope", (40, 1260, 530, 1650)), ("spectrum", (550, 1260, 1040, 1650))], None),
    8: ("none", (340, 260, 400), [("roll", (40, 520, 1040, 1250))], (60, 1300, 1020, 1370)),
    9: ("dots", (850, 96, 180), [("fall", (40, 150, 520, 1650)), ("note", (540, 150, 1040, 560)),
                                 ("art_sq", (540, 580, 1040, 1080)), ("scope", (540, 1100, 1040, 1370)), ("spectrum", (540, 1390, 1040, 1650))], None),
    10: ("grid", (850, 96, 180), [("scope", (40, 150, 1040, 520)), ("roll", (40, 550, 1040, 1150)),
                                  ("circle", (40, 1180, 520, 1650)), ("wave", (540, 1180, 1040, 1400)), ("vector", (540, 1420, 1040, 1650))], None),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio"); ap.add_argument("--bpm", type=float, default=180)
    ap.add_argument("--drop-bar", type=int, default=4); ap.add_argument("--bars", type=int, default=22)
    ap.add_argument("--title", default="beat"); ap.add_argument("--design", type=int, default=1)
    ap.add_argument("--out", default="josee_design.mp4")
    a = ap.parse_args()
    D = prepare(a)
    bgk, lg, panels, ro = DESIGNS[a.design]
    base = paper(bgk)
    out = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-ss", f"{D['t0']:.3f}", "-t", f"{D['dur']:.3f}", "-i", a.audio,
        "-filter:a", f"afade=t=out:st={D['dur'] - D['bar'] * 0.5:.3f}:d={D['bar'] * 0.5:.3f}",
        "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-maxrate", "10M", "-bufsize", "20M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k",
        "-shortest", "-movflags", "+faststart", a.out], stdin=subprocess.PIPE)
    eighth = D["beat"] / 2
    for f in range(D["n"]):
        t = f / FPS
        img = base.copy()
        logo(img, lg[0], lg[1], lg[2], D)
        reveal = []
        for i, (kind, rect) in enumerate(panels):
            title, fn = PANELS[kind]
            inner = frame_box(img, rect, f"{i + 1:02d}", title)
            fn(img, inner, D, f)
            reveal.append((rect, (t - i * eighth) / (eighth * 2)))
        if ro:
            readouts(img, ro, D, f)
        # Intro: Panels wischen nacheinander von oben auf
        for (x0, y0, x1, y1), k in reveal:
            if k < 1:
                yc = int(y0 + (y1 - y0) * max(0, k))
                img[yc:y1 + 1, x0:x1 + 1] = base[yc:y1 + 1, x0:x1 + 1]
                if k > 0:
                    cv2.line(img, (x0, yc), (x1, yc), tuple(ACC), 3)
        bi = int(t / D["bar"]); tb = t % D["bar"]
        if bi in (8, 16) and tb < 2 / FPS:
            img = 1 - img
        out.stdin.write((np.clip(img, 0, 1) * 255).astype(np.uint8).tobytes())
    out.stdin.close(); out.wait()
    print("✓", a.out)


if __name__ == "__main__":
    main()

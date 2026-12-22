#!/usr/bin/env python3
"""
ornament.py – eigener, verschnörkelter Blumenrahmen (Holzschnitt-Stil, schwarz auf transparent).
Alles prozedural gezeichnet: Rosen, Blätter, Ranken mit Locken, Beeren, Doppellinie.
"""
import numpy as np, cv2

S = 2  # Supersampling


def _pts(a):
    return np.round(np.asarray(a) * S).astype(np.int32)


class Ink:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.a = np.zeros((h * S, w * S), np.uint8)      # 255 = Tinte
        self.k = np.zeros((h * S, w * S), np.uint8)      # 255 = Papier (deckt ab)

    # Hilfen: Tinte / Papier zeichnen
    def fill(self, poly, ink=True):
        p = _pts(poly)
        if ink:
            cv2.fillPoly(self.a, [p], 255, cv2.LINE_AA); cv2.fillPoly(self.k, [p], 0, cv2.LINE_AA)
        else:
            cv2.fillPoly(self.a, [p], 0, cv2.LINE_AA); cv2.fillPoly(self.k, [p], 255, cv2.LINE_AA)

    def line(self, pts, wd, ink=True):
        p = _pts(pts)
        cv2.polylines(self.a, [p], False, 255 if ink else 0, max(1, int(wd * S)), cv2.LINE_AA)
        if not ink:
            cv2.polylines(self.k, [p], False, 255, max(1, int(wd * S)), cv2.LINE_AA)

    def circle(self, c, r, ink=True):
        cv2.circle(self.a, tuple(_pts(c)), int(r * S), 255 if ink else 0, -1, cv2.LINE_AA)
        if not ink:
            cv2.circle(self.k, tuple(_pts(c)), int(r * S), 255, -1, cv2.LINE_AA)

    def taper(self, pts, w0, w1):
        n = len(pts)
        for i in range(n - 1):
            wd = w0 + (w1 - w0) * i / (n - 1)
            self.line(pts[i:i + 2], wd)

    def result(self):
        a = cv2.resize(self.a, (self.w, self.h), interpolation=cv2.INTER_AREA)
        k = cv2.resize(self.k, (self.w, self.h), interpolation=cv2.INTER_AREA)
        return a, k


def bez(p0, p1, p2, p3, n=60):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def rot(v, a):
    c, s = np.cos(a), np.sin(a)
    return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c])


def petal(ink, c, ang, R, wid, rng, hatch=True):
    d = np.array([np.cos(ang), np.sin(ang)]); nrm = np.array([-d[1], d[0]])
    t = np.linspace(0, 1, 40)
    half = wid * np.sin(np.pi * t) ** 0.7 * (1 + 0.12 * np.sin(t * 9 + rng.uniform(0, 6)))
    side1 = c + np.outer(t * R, d) + np.outer(half, nrm)
    side2 = c + np.outer(t * R, d) - np.outer(half, nrm)
    poly = np.vstack([side1, side2[::-1]])
    ink.fill(poly, ink=False)
    ink.line(np.vstack([poly, poly[:1]]), 2.6)
    if hatch:  # Holzschnitt-Schraffur vom Blattrand nach innen
        for k in range(7):
            u = rng.uniform(0.35, 0.95)
            sgn = rng.choice([-1, 1])
            p0 = c + d * u * R + nrm * sgn * wid * np.sin(np.pi * u) ** 0.7 * 0.95
            p1 = p0 - nrm * sgn * wid * rng.uniform(0.25, 0.5) - d * R * 0.05
            ink.line([p0, p1], 1.6)


def rose(ink, c, R, rng):
    c = np.asarray(c, float)
    base = rng.uniform(0, 2 * np.pi)
    for i in range(6):                                   # äußere Blütenblätter
        a = base + i * 2 * np.pi / 6 + rng.uniform(-0.1, 0.1)
        petal(ink, c, a, R, R * 0.55, rng)
    for i in range(5):                                   # mittlerer Kranz
        a = base + 0.5 + i * 2 * np.pi / 5
        petal(ink, c, a, R * 0.72, R * 0.42, rng)
    ink.circle(c, R * 0.42, ink=False)
    # Spirale im Kern
    th = np.linspace(0, 5.2 * np.pi, 220)
    r = R * 0.4 * (1 - th / th[-1]) + 1.5
    sp = c + np.stack([np.cos(th + base) * r, np.sin(th + base) * r], 1)
    ink.taper(sp, 4.0, 2.0)
    ink.circle(c, R * 0.07)


def leaf(ink, base, ang, L, W, veins=True):
    base = np.asarray(base, float)
    d = np.array([np.cos(ang), np.sin(ang)]); nrm = np.array([-d[1], d[0]])
    t = np.linspace(0, 1, 40)
    half = W * np.sin(np.pi * t ** 0.85) ** 0.9
    s1 = base + np.outer(t * L, d) + np.outer(half, nrm)
    s2 = base + np.outer(t * L, d) - np.outer(half, nrm)
    ink.fill(np.vstack([s1, s2[::-1]]))
    if veins:
        ink.line([base + d * L * 0.05, base + d * L * 0.85], 1.8, ink=False)
        for u in (0.3, 0.45, 0.6, 0.72):
            for sg in (-1, 1):
                p0 = base + d * L * u
                p1 = p0 + d * L * 0.12 + nrm * sg * W * 0.7 * np.sin(np.pi * u)
                ink.line([p0, p1], 1.2, ink=False)


def curl(ink, start, ang, size, turns=1.6, sgn=1, w0=4, w1=1.5):
    th = np.linspace(0, turns * 2 * np.pi, 120)
    r = size * np.exp(-th / (turns * 2 * np.pi) * 1.6)
    pts = []
    p = np.asarray(start, float)
    a = ang
    for i in range(1, len(th)):
        a += sgn * (th[i] - th[i - 1]) * (size / (r[i] + 1e-3)) * 0.18
        step = r[i] * (th[i] - th[i - 1])
        p = p + step * np.array([np.cos(a), np.sin(a)])
        pts.append(p.copy())
    ink.taper(np.array(pts), w0, w1)
    ink.circle(pts[-1], w1 * 1.4)


def vine(ink, p0, p3, bend, rng, w0=5, w1=2):
    p0, p3 = np.asarray(p0, float), np.asarray(p3, float)
    d = p3 - p0; nrm = rot(d, np.pi / 2) / (np.linalg.norm(d) + 1e-6)
    p1 = p0 + d * 0.33 + nrm * bend
    p2 = p0 + d * 0.66 - nrm * bend * 0.6
    pts = bez(p0, p1, p2, p3)
    ink.taper(pts, w0, w1)
    return pts


def corner(ink, origin, ex, ey, scale, rng):
    """Eckgruppe; ex/ey = Einheitsvektoren entlang der beiden Kanten"""
    o = np.asarray(origin, float); ex = np.asarray(ex, float); ey = np.asarray(ey, float)
    P = lambda a, b: o + ex * a * scale + ey * b * scale
    ang = lambda v: np.arctan2(v[1], v[0])
    # Ranken entlang beider Kanten
    for (e1, e2) in ((ex, ey), (ey, ex)):
        start = o + (e1 * 40 + e2 * 18) * scale
        end = o + (e1 * rng.uniform(150, 180) + e2 * rng.uniform(-6, 10)) * scale
        pts = vine(ink, start, end, rng.uniform(14, 22) * scale, rng, 4.5 * scale, 2)
        dirv = end - pts[-6]
        curl(ink, end, ang(dirv), 22 * scale, 1.5, sgn=rng.choice([-1, 1]), w0=2.5 * scale, w1=1.4)
        for u in (0.35, 0.55, 0.78):
            i = int(u * (len(pts) - 1)); p = pts[i]; tg = pts[i + 1] - pts[i - 1]
            side = rng.choice([-1, 1])
            leaf(ink, p, ang(tg) + side * rng.uniform(0.6, 1.0), rng.uniform(30, 44) * scale, rng.uniform(9, 13) * scale)
        # kleine Beeren an dünnem Stiel
        i = int(0.65 * (len(pts) - 1)); p = pts[i]
        bstem = [p, p + rot(pts[i + 1] - pts[i - 1], -1.2) / 4 * 2.2 * scale]
        ink.line(bstem, 1.6)
        ink.circle(bstem[-1], 4.5 * scale)
    # große Blätter hinter der Rose
    for a_off in (-0.35, 0.15, 0.78, 1.42, 1.92):
        dv = ex * np.cos(a_off) + ey * np.sin(a_off)
        leaf(ink, P(24, 24), ang(dv), 96 * scale, 24 * scale)
    rose(ink, P(36, 36), 54 * scale, rng)
    rose(ink, P(122, 18), 22 * scale, rng)               # kleine Rose / Knospe an der Kante
    leaf(ink, P(138, 26), ang(ex * 0.9 + ey * 0.5), 36 * scale, 10 * scale)


def blossom(ink, c, r):
    """kleine offene Blüte: 5 Blätter, dunkle Mitte"""
    c = np.asarray(c, float)
    for i in range(5):
        a = i * 2 * np.pi / 5 - np.pi / 2
        pc = c + np.array([np.cos(a), np.sin(a)]) * r * 0.62
        ink.circle(pc, r * 0.5, ink=True)
        ink.circle(pc, r * 0.5 - 1.6, ink=False)
    ink.circle(c, r * 0.3)


def garland(ink, p0, p1, outward, rng, avoid=()):
    """kleine Ranke entlang einer Kante: Blättchen, Knospen, ab und zu eine Mini-Rose"""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0; L = np.linalg.norm(d); u = d / L; n = np.asarray(outward, float)
    t = np.linspace(0, 1, 200)
    pts = p0 + np.outer(t * L, u) + np.outer(np.sin(t * L / 38) * 5, n)
    ink.taper(pts, 2.4, 2.4)
    step = 34
    k = 0
    for s_ in np.arange(step / 2, L - step / 2, step):
        p = p0 + u * s_ + n * np.sin(s_ / 38) * 5
        if any(np.linalg.norm(p - np.asarray(a)) < 40 for a in avoid):
            continue
        side = 1 if k % 2 == 0 else -1
        k += 1
        if k % 5 == 0:
            blossom(ink, p + n * 8, 11)
            continue
        if k % 3 == 0:
            st = [p, p + n * side * 12 + u * 8]
            ink.line(st, 1.4); ink.circle(st[-1], 3.2)
        leaf(ink, p, np.arctan2(*(u * 0.6 + n * side * 0.8)[::-1]), 19, 5.5, veins=False)


def title_block(ink, cx, cy, lines, font, rng):
    """Titel in Schwarz + Blumenschmuck links/rechts und Ranke darunter"""
    from PIL import Image, ImageDraw, ImageFont
    sizes = [74, 40]
    f = [ImageFont.truetype(font, sz * S) for sz in sizes]
    im = Image.new("L", (ink.w * S, ink.h * S), 0); d = ImageDraw.Draw(im)
    y = cy * S
    widths = []
    for i, l in enumerate(lines[:2]):
        w = f[i].getlength(l); widths.append(w / S)
        d.text((cx * S - w / 2, y), l, font=f[i], fill=255)
        y += int(sizes[i] * S * 1.12)
    m = np.array(im)
    ink.a = np.maximum(ink.a, m)
    tw = max(widths); h = (y / S - cy)
    # Rosen links/rechts vom Titel
    for sg in (-1, 1):
        rc = np.array([cx + sg * (tw / 2 + 78), cy + 52])
        for a_off in (0.25, -0.45, 1.1):
            leaf(ink, rc, (a_off if sg > 0 else np.pi - a_off), 62, 15)
        rose(ink, rc, 36, rng)
        blossom(ink, rc + np.array([-sg * 44, 44]), 12)
        curl(ink, rc + np.array([sg * 34, 30]), (0.9 if sg > 0 else np.pi - 0.9), 18, 1.4, sgn=sg, w0=2.6, w1=1.2)
    # Ranke unter dem Titel
    yb = cy + h + 14
    for sg in (-1, 1):
        p0 = np.array([cx, yb]); p3 = np.array([cx + sg * (tw / 2 + 10), yb - 4])
        pts = vine(ink, p0, p3, 6 * sg, rng, 2.6, 1.4)
        curl(ink, p3, (0 if sg > 0 else np.pi), 10, 1.4, sgn=-sg, w0=1.8, w1=1.0)
        for u_ in (0.35, 0.7):
            i = int(u_ * (len(pts) - 1)); pp = pts[i]
            leaf(ink, pp, (-np.pi / 2 - sg * 0.5), 15, 4.5, veins=False)
    ink.fill(np.array([[cx, yb - 8], [cx + 6, yb], [cx, yb + 8], [cx - 6, yb]]))


def frame_layer(W, H, rect, seed=11, title=None, font=None):
    """rect = (x0, y0, x1, y1) der Bildfläche; liefert (alpha_ink, alpha_paper) in Vollgröße"""
    ink = Ink(W, H)
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = rect
    # Doppellinie
    for off, wd in ((10, 5.0), (22, 1.8)):
        box = np.array([[x0 - off, y0 - off], [x1 + off, y0 - off], [x1 + off, y1 + off], [x0 - off, y1 + off], [x0 - off, y0 - off]], float)
        ink.line(box, wd)
    # Rauten mittig an den Seiten
    for cx, cy in (((x0 - 19), (y0 + y1) / 2), ((x1 + 19), (y0 + y1) / 2), ((x0 + x1) / 2, y0 - 19), ((x0 + x1) / 2, y1 + 19)):
        dm = np.array([[cx, cy - 13], [cx + 9, cy], [cx, cy + 13], [cx - 9, cy]])
        ink.fill(dm)
    # Ecken (asymmetrisch: oben links & unten rechts größer)
    # Girlande rundherum (klein), außerhalb der Doppellinie
    mids = [((x0 - 21), (y0 + y1) / 2), ((x1 + 21), (y0 + y1) / 2), ((x0 + x1) / 2, y0 - 21), ((x0 + x1) / 2, y1 + 21)]
    g = 40
    garland(ink, (x0 + 60, y0 - g), (x1 - 60, y0 - g), (0, -1), rng, avoid=[(m[0], y0 - g) for m in mids[2:3]])
    garland(ink, (x0 + 60, y1 + g), (x1 - 60, y1 + g), (0, 1), rng, avoid=[(m[0], y1 + g) for m in mids[3:4]])
    garland(ink, (x0 - g, y0 + 60), (x0 - g, y1 - 60), (-1, 0), rng, avoid=[(x0 - g, mids[0][1])])
    garland(ink, (x1 + g, y0 + 60), (x1 + g, y1 - 60), (1, 0), rng, avoid=[(x1 + g, mids[1][1])])
    # Ecken etwas kleiner und weiter außen
    corner(ink, (x0 - 52, y0 - 52), (1, 0), (0, 1), 0.95, rng)
    corner(ink, (x1 + 52, y0 - 52), (-1, 0), (0, 1), 0.8, rng)
    corner(ink, (x0 - 52, y1 + 52), (1, 0), (0, -1), 0.8, rng)
    corner(ink, (x1 + 52, y1 + 52), (-1, 0), (0, -1), 0.95, rng)
    if title:
        title_block(ink, (x0 + x1) / 2, y0 - 250, title, font, rng)
    return ink.result()


if __name__ == "__main__":
    import sys
    from PIL import Image
    W, H = 1080, 1920
    a, k = frame_layer(W, H, (100, 620, 980, 1153))
    img = np.full((H, W), 255, np.uint8)
    img[k > 0] = 255
    img = (img * (1 - a / 255.0)).astype(np.uint8)
    Image.fromarray(img).save(sys.argv[1] if len(sys.argv) > 1 else "/tmp/orn.png")

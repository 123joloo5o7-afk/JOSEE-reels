"""Einstimmige Lead-Erkennung aus einer Audiodatei (harmonische Summation + Viterbi-Glättung)."""
import numpy as np

FPS = 30


def lead_track(clip, sr, n, lo=55, hi=96, reg_width=15, mode="top"):
    nfft = 8192
    hop = sr / FPS
    win = np.hanning(nfft)
    freqs = np.fft.rfftfreq(nfft, 1 / sr)
    notes = np.arange(lo, hi)
    f0s = 440 * 2 ** ((notes - 69) / 12)
    idx = []
    for f0 in f0s:
        hs = []
        for h in range(1, 3):
            fa, fb = h * f0 * 2 ** (-0.5 / 12), h * f0 * 2 ** (0.5 / 12)
            sel = np.where((freqs >= fa) & (freqs < fb))[0]
            hs.append((sel, 1.0 if h == 1 else 0.35))
        idx.append(hs)
    pad = np.concatenate([np.zeros(nfft), clip, np.zeros(nfft)])
    S = np.zeros((n, len(notes)))
    for f in range(n):
        c = int(f * hop) + nfft
        mag = np.abs(np.fft.rfft(pad[c - nfft // 2:c + nfft // 2] * win))
        for k, hs in enumerate(idx):
            S[f, k] = sum(w * (mag[sel].max() if len(sel) else 0) for sel, w in hs)
    S_lin = S.copy()
    S = np.log1p(S)
    S -= np.median(S, axis=0, keepdims=True)            # Flächen/Bass-Dauertöne raus
    S = np.clip(S, 0, None)
    if mode == "top":
        # oberste deutlich hörbare Stimme = Melodie
        L = S_lin
        peak = L.max(1)
        thr = np.percentile(peak, 35)
        pitch = np.full(n, -1)
        for f in range(n):
            if peak[f] < thr:
                continue
            cand = np.where(L[f] >= 0.4 * peak[f])[0]
            pitch[f] = notes[cand.max()]
        # glätten: Median über 5 Frames, dann Mini-Noten entfernen
        sm = pitch.copy()
        for f in range(2, n - 2):
            w = pitch[f - 2:f + 3]
            v = w[w >= 0]
            sm[f] = int(np.median(v)) if len(v) >= 3 else -1
        pitch = sm
        v = pitch[pitch >= 0]
        if len(v):
            med = np.median(v)
            pitch = np.where((pitch >= 0) & (pitch < med - 8), pitch + 12, pitch)
            pitch = np.where((pitch >= 0) & (pitch > med + 8), pitch - 12, pitch)
        f = 0
        while f < n:
            g = f
            while g < n and pitch[g] == pitch[f]:
                g += 1
            if pitch[f] >= 0 and g - f < 4:
                pitch[f:g] = -1
            f = g
        return pitch
    # Register des Leads: Fenster mit der meisten Energie
    tot = S.sum(0)
    best = max(range(0, len(notes) - reg_width), key=lambda i: tot[i:i + reg_width].sum())
    R = S[:, best:best + reg_width]
    rn = notes[best:best + reg_width]
    # Viterbi: Zustände = Noten + Stille
    K = R.shape[1]
    peak = R.max(1)
    thr = np.percentile(peak, 55)
    scale = np.percentile(peak, 95) + 1e-6
    E = np.concatenate([R / scale, np.full((n, 1), thr / scale)], 1)
    trans = np.zeros((K + 1, K + 1))
    for i in range(K):
        for j in range(K):
            trans[i, j] = 0 if i == j else 0.25 + 0.03 * abs(i - j)
        trans[i, K] = trans[K, i] = 0.3
    D = np.zeros((n, K + 1)); B = np.zeros((n, K + 1), int)
    D[0] = E[0]
    for f in range(1, n):
        cand = D[f - 1][:, None] - trans
        B[f] = cand.argmax(0)
        D[f] = cand.max(0) + E[f]
    path = np.zeros(n, int); path[-1] = D[-1].argmax()
    for f in range(n - 1, 0, -1):
        path[f - 1] = B[f, path[f]]
    pitch = np.where(path < K, rn[np.minimum(path, K - 1)], -1)
    # Mini-Noten entfernen
    f = 0
    while f < n:
        g = f
        while g < n and pitch[g] == pitch[f]:
            g += 1
        if pitch[f] >= 0 and g - f < 4:
            pitch[f:g] = -1
        f = g
    return pitch


def runs(pitch):
    out = []
    f = 0; n = len(pitch)
    while f < n:
        g = f
        while g < n and pitch[g] == pitch[f]:
            g += 1
        if pitch[f] >= 0:
            out.append((f, g, int(pitch[f])))
        f = g
    return out

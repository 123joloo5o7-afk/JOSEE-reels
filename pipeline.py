#!/usr/bin/env python3
"""
josee reels – Beat rein, Reel raus.

Läuft stündlich als GitHub Action:
  1. schaut in den Google-Drive-Ordner "0 – beats" (per Link freigegeben, nur lesen)
  2. lädt jeden neuen Beat herunter
  3. erkennt BPM und Drop automatisch
  4. rendert ein 30-Sekunden-Reel (Designs rotieren 1..10, gut für den Formattest)
  5. veröffentlicht das Reel als GitHub-Release (Video + fertige Caption)
     -> Zapier merkt das neue Release und schickt das Video als Reel an Buffer -> Instagram
  6. merkt sich verarbeitete Beats in processed.json

Lokal testen:  python3 pipeline.py --local pfad/zum/beat.wav
"""
import argparse, io, json, os, re, subprocess, sys, tempfile, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "render"))
from make_reel import load_audio, find_drop  # noqa: E402

AUDIO_EXT = (".wav", ".mp3", ".aiff", ".aif", ".flac", ".m4a", ".ogg")
STATE = os.path.join(HERE, "processed.json")
MAX_PER_RUN = 3
DESIGNS = list(range(1, 11))
HASHTAGS = "#typebeat #trapbeat #beatmaker #producer #beats #rapbeat #hiphopbeats #beatsforsale #prodbyjosee"


# ---------- Analyse ----------
def detect_bpm(path):
    """Tempo: kurzfristige Autokorrelation der Anschläge + Songlänge muss in ganze 4-Takt-Phrasen aufgehen."""
    x, sr = load_audio(path)
    dur = len(x) / sr
    hop = 256
    n = len(x) // hop
    e = np.add.reduceat(x[:n * hop] ** 2, np.arange(0, n * hop, hop))
    on = np.maximum(0, np.diff(np.log(e + 1e-6)))
    on = np.convolve(on, np.ones(3) / 3, "same"); on -= on.mean()
    ac = np.correlate(on, on, "full")[len(on) - 1:]; ac /= ac[0] + 1e-9
    fps = sr / hop

    def a(l):
        i = int(l); fr = l - i
        return ac[i] * (1 - fr) + ac[i + 1] * fr if i + 1 < len(ac) else 0

    S = {b: sum(a(k * 60 * fps / b) for k in (1, 2, 4)) for b in range(60, 201)}
    raw = np.maximum(0, np.diff(np.log(e + 1e-6)))

    def grid(b):  # liegen die Anschläge auf einem Achtel-Raster ab Dateianfang?
        st = 60 / b * fps / 2
        idx = np.arange(st, len(raw) - st - 2, st)
        on_ = np.mean([raw[int(round(i)) - 1:int(round(i)) + 2].max() for i in idx])
        off = np.mean([raw[int(round(i + st / 2)) - 1:int(round(i + st / 2)) + 2].max() for i in idx])
        return on_ / (off + 1e-9)

    cands = []
    for b in range(70, 181):
        bars = dur / (240 / b)
        if abs(bars - round(bars)) < 0.06 and int(round(bars)) % 4 == 0:
            cands.append((b, max(S[c] for c in range(b - 3, b + 4)), grid(b)))
    best, best_b = -9, None
    if cands:
        smax = max(c[1] for c in cands) + 1e-9
        for b, sw, g in cands:
            sc = g + 0.5 * sw / smax
            if sc > best:
                best, best_b = sc, b
    if best_b is None:                       # Fallback: bester Wert ohne Taktprüfung
        best_b = max(range(70, 181), key=lambda b: S[b])
    return best_b


def clean_title(name):
    t = os.path.splitext(name)[0]
    t = re.sub(r"(?i)[_\-\s@]*(prod\.?\s*by\s*)?@?josee", "", t)
    t = re.sub(r"(?i)\d{2,3}\s*bpm", "", t)
    t = re.sub(r"[_\-]+", " ", t).strip()
    return t or "untitled"


def caption(title, bpm):
    return (f"{title} – {bpm} BPM\n"
            f"comment \"josee\" for the free loops 🔗\n\n"
            f"prod. by josee (@prodbyjosee)\n\n{HASHTAGS}")


def brightness(x, sr):
    """Spektraler Schwerpunkt (Hz): dunkle, bassige Beats < ~1650 Hz bekommen die schwarze Version."""
    import numpy as np
    n = 4096
    m = x if x.ndim == 1 else x.mean(1)
    fr = m[:len(m) // n * n].reshape(-1, n) * np.hanning(n)
    S = np.abs(np.fft.rfft(fr, axis=1)); f = np.fft.rfftfreq(n, 1 / sr)
    e = S.sum(1); keep = e > np.percentile(e, 30) if len(e) else e
    S = S[keep] if len(e) else S
    return float(np.median((S * f).sum(1) / (S.sum(1) + 1e-9))) if len(S) else 2000.0


def render(beat_path, out_path, design, title, rec=None):
    """Rosen-Look (v4 clean): Schwarz-Weiß ohne VHS, je nach Beat hell oder invertiert.
    rec = FL-Bildschirmaufnahme zum Beat (Wiedergabe ab Takt 1), sonst nur Visualizer."""
    named = re.search(r"(?i)(\d{2,3})\s*_?bpm", os.path.basename(beat_path))
    bpm = int(named.group(1)) if named else detect_bpm(beat_path)   # BPM im Dateinamen hat Vorrang
    x, sr = load_audio(beat_path)
    bar = 240 / bpm
    total_bars = int(len(x) / sr / bar)
    bars = max(8, int(round(29 / bar)))
    drop_bar, _ = find_drop(x, sr, bpm)
    drop_bar = max(0, min(drop_bar, total_bars - bars))
    dark = brightness(x, sr) < 1650
    onset = None
    if rec:
        sys.path.insert(0, os.path.join(HERE, "render"))
        from fl_sync import play_onset
        onset = play_onset(rec)
        rec_dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                        "-of", "csv=p=0", rec], capture_output=True, text=True).stdout or 0)
        rec_bars = int((rec_dur - onset - 0.3) / bar)      # so viele Takte zeigt die Aufnahme
        if rec_bars >= bars:
            drop_bar = min(drop_bar, rec_bars - bars)        # Ausschnitt muss in der Aufnahme liegen
        else:
            print(f"  Aufnahme nur {rec_bars} Takte lang – Reel ohne Aufnahme")
            rec = None
    cmd = [sys.executable, os.path.join(HERE, "render", "card_reel.py"), "--audio", beat_path,
           "--title", f"{title}|{bpm} bpm", "--novhs", "--start", f"{drop_bar * bar:.3f}",
           "--dur", f"{bars * bar:.3f}", "--out", out_path] + (["--dark"] if dark else [])
    if rec:
        from fl_sync import default_crop
        cx, cy, cw, ch = default_crop(rec)
        cmd += ["--fl", rec, "--fl-start", f"{onset:.2f}", "--fl-crop", str(cx), str(cy), str(cw), str(ch)]
        print(f"  Aufnahme: Play bei {onset:.2f} s erkannt")
    subprocess.run(cmd, check=True)
    return bpm, drop_bar


# ---------- Google Drive (Ordner per Link freigegeben, kein Schlüssel nötig) ----------
def folder_id():
    v = os.environ["DRIVE_FOLDER"].strip()
    m = re.search(r"folders/([A-Za-z0-9_-]+)", v) or re.search(r"id=([A-Za-z0-9_-]+)", v)
    return m.group(1) if m else v


def list_beats(_svc, fid):
    """Liest die Dateiliste der freigegebenen Ordneransicht."""
    import requests, html
    r = requests.get(f"https://drive.google.com/embeddedfolderview?id={fid}", timeout=60,
                     headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    files = []
    for m in re.finditer(r'id="entry-([A-Za-z0-9_-]+)".*?class="flip-entry-title">(.*?)</div>', r.text, re.S):
        name = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
        files.append({"id": m.group(1), "name": name})
    if not files and "flip-entry" not in r.text:
        print("Hinweis: Ordner leer oder nicht per Link freigegeben ('Jeder mit dem Link: Betrachter').")
    return [f for f in files if f["name"].lower().endswith(AUDIO_EXT + VIDEO_EXT)]


VIDEO_EXT = (".mov", ".mp4", ".m4v")
WAIT_FOR_RECORDING_H = 12   # so lange wartet ein Beat auf seine Aufnahme, danach Reel ohne


SLOT_HOURS = (17, 20)


def next_slot(st):
    """nächster freier Posting-Termin (17 oder 20 Uhr Berlin), frühestens 90 min ab jetzt"""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Europe/Berlin")
    earliest = datetime.now(tz) + timedelta(minutes=90)
    last = st.get("_last_slot")
    if last:
        earliest = max(earliest, datetime.fromisoformat(last) + timedelta(minutes=1))
    day = earliest.replace(hour=0, minute=0, second=0, microsecond=0)
    while True:
        for h in SLOT_HOURS:
            c = day.replace(hour=h)
            if c >= earliest:
                st["_last_slot"] = c.isoformat()
                return c.isoformat()
        day += timedelta(days=1)


def match_key(name):
    return re.sub(r"[^a-z0-9]", "", clean_title(os.path.splitext(name)[0]).lower())


def download(_svc, file_id, path):
    import requests
    url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
    with requests.get(url, stream=True, timeout=300, headers={"User-Agent": "Mozilla/5.0"}) as r:
        r.raise_for_status()
        if "text/html" in r.headers.get("content-type", ""):
            raise RuntimeError("Drive hat eine Webseite statt der Audiodatei geliefert (Freigabe prüfen)")
        with open(path, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)


# ---------- GitHub Release ----------
def publish_release(mp4, title, design, cap, file_id, slot=None):
    import requests
    repo = os.environ["GITHUB_REPOSITORY"]
    tok = os.environ["GITHUB_TOKEN"]
    h = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}
    tag = f"reel-{time.strftime('%Y%m%d-%H%M%S')}-{file_id[:6]}"
    r = requests.post(f"https://api.github.com/repos/{repo}/releases", headers=h, json={
        "tag_name": tag, "name": f"{title} · design {design:02d}", "body": cap,
        "draft": True, "prerelease": False})
    r.raise_for_status()
    rel = r.json()
    up = rel["upload_url"].split("{")[0]
    fname = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") + f"_d{design:02d}.mp4"
    with open(mp4, "rb") as fh:
        u = requests.post(f"{up}?name={fname}", headers={**h, "Content-Type": "video/mp4"}, data=fh)
    u.raise_for_status()
    # erst nach dem Upload veröffentlichen, damit Zapier das Video sicher findet
    p = requests.patch(rel["url"], headers=h, json={"draft": False})
    p.raise_for_status()
    # nach dem Veröffentlichen hat das Video seinen endgültigen Link (mit Tag statt "untagged")
    asset_url = f"https://github.com/{repo}/releases/download/{tag}/{fname}"
    p = requests.patch(rel["url"], headers=h, json={"body": cap + (f"\n\nslot: {slot}" if slot else "") + f"\n\nvideo: {asset_url}"})
    p.raise_for_status()
    return asset_url


# ---------- Ablauf ----------
def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {}


def save_state(st):
    json.dump(st, open(STATE, "w"), indent=2, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", help="lokale Beat-Datei rendern (ohne Drive/GitHub)")
    ap.add_argument("--design", type=int)
    a = ap.parse_args()
    if a.local:
        title = clean_title(os.path.basename(a.local))
        design = a.design or 1
        out = os.path.splitext(a.local)[0] + f"_reel_d{design:02d}.mp4"
        bpm, drop = render(a.local, out, design, title)
        print(f"✓ {out}  ({bpm} BPM, Drop Takt {drop})\n\n{caption(title, bpm)}")
        return

    st = load_state()
    pend = st.setdefault("_pending", {})
    svc = None
    allf = list_beats(svc, folder_id())
    videos = {match_key(f["name"]): f for f in allf if f["name"].lower().endswith(VIDEO_EXT)}
    beats = [b for b in allf if b["name"].lower().endswith(AUDIO_EXT) and b["id"] not in st]
    print(f"{len(beats)} neue Beats, {len(videos)} Aufnahmen im Ordner")
    ready = []
    for b in beats:
        v = videos.get(match_key(b["name"]))
        first = pend.setdefault(b["id"], time.time())
        if v or time.time() - first > WAIT_FOR_RECORDING_H * 3600:
            ready.append((b, v))
        else:
            print(f"… {b['name']}: warte auf Bildschirmaufnahme (gleicher Name, .mov/.mp4)")
    save_state(st)
    for b, v in ready[:MAX_PER_RUN]:
        design = DESIGNS[len(st) % len(DESIGNS)]
        title = clean_title(b["name"])
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, b["name"])
            download(svc, b["id"], src)
            rec = None
            if v:
                rec = os.path.join(td, "rec" + os.path.splitext(v["name"])[1].lower())
                download(svc, v["id"], rec)
            out = os.path.join(td, "reel.mp4")
            try:
                bpm, drop = render(src, out, design, title, rec)
                cap = caption(title, bpm)
                slot = next_slot(st)
                url = publish_release(out, title, design, cap, b["id"], slot)
                st[b["id"]] = {"name": b["name"], "title": title, "bpm": bpm, "drop_bar": drop,
                               "design": design, "video": url, "slot": slot, "recording": v["name"] if v else None,
                               "at": time.strftime("%Y-%m-%d %H:%M")}
                pend.pop(b["id"], None)
                print(f"✓ {title}: {bpm} BPM, Design {design} -> {url}")
            except Exception as e:  # ein kaputter Beat soll die anderen nicht blockieren
                st[b["id"]] = {"name": b["name"], "error": str(e)[:300], "at": time.strftime("%Y-%m-%d %H:%M")}
                print(f"✗ {b['name']}: {e}")
        save_state(st)


if __name__ == "__main__":
    main()

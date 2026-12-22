"""Neues Payhip-Produkt -> Beat auf prodjosee.com.

Aufruf (GitHub Action, ausgelöst von Zapier):
  python shop.py   mit den Umgebungsvariablen P_NAME, P_URL, P_PRICE, P_IMAGE, P_ID

Sucht im Drive-Ordner "0 – beats" die Audiodatei mit dem gleichen Namen,
schneidet daraus eine 45-s-Hörprobe (128 kbps, mit Ein-/Ausblenden),
und trägt den Beat in beats.json des Branches "site" ein.
"""
import json, os, re, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pipeline as P  # noqa: E402

SITE = os.environ.get("SITE_DIR", os.path.join(HERE, "site"))
NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "beat"


def detect_key(x, sr):
    m = x if x.ndim == 1 else x.mean(1)
    n, hop = 8192, 4096
    fr = np.fft.rfftfreq(n, 1 / sr)
    sel = (fr > 55) & (fr < 2000)
    pc = ((np.round(12 * np.log2(fr[sel] / 440)) + 9) % 12).astype(int)
    chroma = np.zeros(12)
    win = np.hanning(n)
    for i in range(0, len(m) - n, hop * 4):
        s = np.abs(np.fft.rfft(m[i:i + n] * win))[sel] ** 2
        np.add.at(chroma, pc, s)
    chroma /= chroma.sum() + 1e-9
    best = max(((np.corrcoef(chroma, np.roll(p, k))[0, 1], f"{NOTES[k]} {nm}")
                for k in range(12) for p, nm in ((MAJ, "maj"), (MIN, "min"))), key=lambda t: t[0])
    return best[1]


def name_bpm(name):
    m = re.search(r"(?i)(\d{2,3})\s*_?bpm", name)
    return int(m.group(1)) if m else None


def name_key(name):
    m = re.search(r"(?i)\b([A-G][#b]?)\s*(min|maj|m)\b", name)
    if not m:
        return None
    q = "maj" if m.group(2).lower() == "maj" else "min"
    return f"{m.group(1).upper()[0]}{m.group(1)[1:]} {q}"


def find_audio(title):
    key = P.match_key(title)
    files = P.list_beats(None, P.folder_id())
    aud = [f for f in files if f["name"].lower().endswith(P.AUDIO_EXT)]
    for f in aud:                       # gleicher Name
        if P.match_key(f["name"]) == key:
            return f
    for f in aud:                       # Name steckt im Produktnamen oder umgekehrt
        k = P.match_key(f["name"])
        if k and (k in key or key in k):
            return f
    return None


def make_preview(src, dst, bpm):
    x, sr = P.load_audio(src)
    dur = len(x) / sr
    try:
        start = P.find_drop(x, sr, bpm)[0] * 4 * 60 / bpm
    except Exception:
        start = dur * 0.25
    start = max(0.0, min(start, dur - 45))
    length = min(45.0, dur)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", src,
                    "-af", f"afade=t=in:d=0.5,afade=t=out:st={length - 3:.2f}:d=3",
                    "-ac", "2", "-b:a", "128k", dst], check=True)
    return x, sr


def main():
    name = os.environ.get("P_NAME", "").strip()
    url = os.environ.get("P_URL", "").strip()
    if not name or not url:
        sys.exit("P_NAME und P_URL fehlen")
    price = os.environ.get("P_PRICE", "").strip()
    image = os.environ.get("P_IMAGE", "").strip()
    pid = slug(os.environ.get("P_ID", "") or name)

    db_path = os.path.join(SITE, "beats.json")
    beats = json.load(open(db_path)) if os.path.exists(db_path) else []
    beats = [b for b in beats if b.get("id") != pid]

    title = re.split(r"\s+[–-]\s+", name)[0].strip()   # "145 WEB – 145 BPM C min" -> "145 WEB"
    beat = {"id": pid, "t": P.clean_title(title) if P.clean_title(title) != "untitled" else title,
            "buy": url, "price": price, "img": image, "bpm": name_bpm(name), "key": name_key(name),
            "tags": "Trap"}

    f = find_audio(title) or find_audio(name)
    if f:
        print("Audio gefunden:", f["name"])
        with tempfile.TemporaryDirectory() as td:
            raw = os.path.join(td, f["name"])
            P.download(None, f["id"], raw)
            os.makedirs(os.path.join(SITE, "audio"), exist_ok=True)
            beat["bpm"] = beat["bpm"] or name_bpm(f["name"]) or P.detect_bpm(raw)
            x, sr = make_preview(raw, os.path.join(SITE, "audio", pid + ".mp3"), beat["bpm"])
            beat["src"] = f"audio/{pid}.mp3"
            beat["key"] = beat["key"] or name_key(f["name"]) or detect_key(x, sr)
    else:
        print("Keine passende Audiodatei im Drive-Ordner gefunden – Beat ohne Hörprobe eingetragen")

    beats.insert(0, beat)
    json.dump(beats, open(db_path, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(beat, ensure_ascii=False))


if __name__ == "__main__":
    main()

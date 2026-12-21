#!/usr/bin/env python3
"""
loops.py – postet neue Loops aus dem Drive-Ordner „3 – loops für telegram“
als abspielbare Audiodatei in den Telegram-Kanal @loopsbyjosee.

- Ordner ist per Link freigegeben → Dateiliste über die öffentliche Ordneransicht
- WAV/AIFF/FLAC → MP3 320 kbps (in Telegram abspielbar, unter dem 50-MB-Limit)
- ZIP-Dateien gehen als Dokument raus
- loops_posted.json merkt sich, was schon gepostet wurde
"""
import html
import json
import os
import re
import subprocess
import sys
import tempfile

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "loops_posted.json")
FOLDER = "1Jd52MbCXlVzTdE8QRQnZnHMTePf5EBSf"
CHANNEL = "@loopsbyjosee"
AUDIO_EXT = (".wav", ".mp3", ".aiff", ".aif", ".flac", ".m4a", ".ogg")
DOC_EXT = (".zip",)
MAX_PER_RUN = 5
UA = {"User-Agent": "Mozilla/5.0"}


def list_files():
    r = requests.get(f"https://drive.google.com/embeddedfolderview?id={FOLDER}", timeout=60, headers=UA)
    r.raise_for_status()
    out = []
    for fid, name in re.findall(r'id="entry-([A-Za-z0-9_-]+)".*?class="flip-entry-title">(.*?)</div>', r.text, re.S):
        name = html.unescape(name).strip()
        if name.lower().endswith(AUDIO_EXT + DOC_EXT):
            out.append({"id": fid, "name": name})
    return out


def download(fid, path):
    url = f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"
    with requests.get(url, stream=True, timeout=600, headers=UA) as r:
        r.raise_for_status()
        if "text/html" in r.headers.get("content-type", ""):
            raise RuntimeError("Drive lieferte HTML statt Datei – ist der Ordner per Link freigegeben?")
        with open(path, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)


def pretty(name):
    t = re.sub(r"\.[A-Za-z0-9]+$", "", name)
    t = re.sub(r"(?i)[_\-\s@]*(prod\.?\s*by\s*)?@?josee", " ", t)
    t = re.sub(r"[_]+", " ", t)
    return re.sub(r"\s+", " ", t).strip() or "new loop"


def caption(title):
    bpm = re.search(r"(?i)(\d{2,3})\s*bpm", title)
    line2 = "new loop by josee" + (f" · {bpm.group(1)} bpm" if bpm else "")
    return (f"🎹 <b>{html.escape(title)}</b>\n{line2}\n\n"
            f"free to use – tag me if you flip it: @prodbyjosee")


def tg(method, token, data, files=None):
    r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=data, files=files, timeout=600)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method}: {j.get('description')}")
    return j["result"]


def post(token, f, tmp):
    title = pretty(f["name"])
    src = os.path.join(tmp, "src" + os.path.splitext(f["name"])[1].lower())
    download(f["id"], src)
    base = {"chat_id": CHANNEL, "caption": caption(title), "parse_mode": "HTML"}
    if f["name"].lower().endswith(DOC_EXT):
        with open(src, "rb") as fh:
            return tg("sendDocument", token, base, {"document": (f["name"], fh)})
    mp3 = os.path.join(tmp, "loop.mp3")
    if src.endswith(".mp3"):
        mp3 = src
    else:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-c:a", "libmp3lame", "-b:a", "320k",
                        "-ar", "44100", mp3], check=True)
    data = dict(base, title=title, performer="josee")
    with open(mp3, "rb") as fh:
        return tg("sendAudio", token, data, {"audio": (re.sub(r"[^\w\- ]", "", title) + ".mp3", fh)})


def main():
    token = os.environ["TELEGRAM_BOT_TOKEN"].strip()
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    # alte Posts: Download-Button nachträglich entfernen
    for fid, st in state.items():
        if st.get("message_id") and not st.get("no_button"):
            try:
                tg("editMessageReplyMarkup", token, {"chat_id": CHANNEL, "message_id": st["message_id"],
                                                    "reply_markup": json.dumps({"inline_keyboard": []})})
            except Exception as e:
                print("Button entfernen:", e)
            st["no_button"] = True
    json.dump(state, open(STATE, "w"), indent=1, ensure_ascii=False)
    new = [f for f in list_files() if f["id"] not in state]
    print(f"{len(new)} neue Loop(s)")
    errors = 0
    for f in new[:MAX_PER_RUN]:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                msg = post(token, f, tmp)
                state[f["id"]] = {"name": f["name"], "message_id": msg.get("message_id"), "no_button": True}
                print("✓ gepostet:", f["name"])
            except Exception as e:  # einzelne Datei überspringen, nächster Lauf versucht es erneut
                errors += 1
                print("✗", f["name"], "–", e)
        json.dump(state, open(STATE, "w"), indent=1, ensure_ascii=False)
    sys.exit(1 if errors and errors == len(new[:MAX_PER_RUN]) else 0)


if __name__ == "__main__":
    main()

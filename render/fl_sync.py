#!/usr/bin/env python3
"""
fl_sync.py – findet in einer FL-Bildschirmaufnahme (ohne Ton) den Moment, in dem
die Wiedergabe startet: ab da bewegt sich der Playhead in jedem Frame.
"""
import subprocess, sys
import numpy as np


def video_size(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    w, h = out.strip().split(",")[:2]
    return int(w), int(h)


def default_crop(path):
    """rechte ~2/3 des Bildschirms (Playlist ohne Browser), Seitenverhältnis 1.36"""
    w, h = video_size(path)
    cw = int(w * 0.677); ch = min(int(cw / 1.36), h - int(h * 0.02))
    return int(w * 0.32), int(h * 0.02), cw, ch


def play_onset(path, search=40.0, fps=20):
    w, h = video_size(path)
    gw, gh = 480, int(480 * h / w)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-t", str(search), "-vf",
                          f"fps={fps},scale={gw}:{gh},format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    v = np.frombuffer(raw, np.uint8).reshape(-1, gh, gw).astype(np.int16)
    if len(v) < fps * 2:
        return 0.0
    # Die Zeitanzeige in der FL-Werkzeugleiste (oberes Band) ändert sich ab Play in jedem Frame
    top = v[:, :max(4, int(gh * 0.1)), :]
    moving = (np.abs(np.diff(top, axis=0)) > 12).sum((1, 2)) > 3
    need = fps                                                # 1 s lang durchgehend Bewegung
    run = 0
    for i, m in enumerate(moving):
        run = run + 1 if m else 0
        if run >= need:
            return round((i - need + 2) / fps, 2)   # Zeitpunkt des ersten bewegten Frames
    return 0.0


if __name__ == "__main__":
    print(play_onset(sys.argv[1]), default_crop(sys.argv[1]))

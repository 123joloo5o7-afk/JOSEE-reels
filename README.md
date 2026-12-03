# josee reels – Beat rein, Reel raus

Beat in den Google-Drive-Ordner **„josee reels / 0 – beats“** legen. Fertig.

```
Drive „0 – beats“ ──► GitHub Action (stündlich) ──► Reel als GitHub-Release ──► Zapier ──► Buffer ──► Instagram
```

Was pro Beat passiert:
- BPM und Drop werden automatisch erkannt (BPM im Dateinamen ist nicht nötig)
- 30-Sekunden-Reel ab dem Drop, Blueprint-Look, Piano Roll mit der Lead-Melodie
- die 10 Designs rotieren automatisch → Grundlage für den Formattest
- Caption mit Titel, BPM, @prodbyjosee und Hashtags
- verarbeitete Beats stehen in `processed.json`

## Einmalige Einrichtung

1. Google Drive: Ordner **„0 – beats“** → Teilen → **Jeder mit dem Link: Betrachter**
2. GitHub: Settings → Secrets and variables → Actions → **New repository secret**
   Name `DRIVE_FOLDER`, Wert: der Freigabelink des Ordners (bleibt geheim)
3. Test: Actions → „Beats zu Reels“ → **Run workflow**
4. Zapier: Zap **GitHub – New Release** → **Buffer – Add to Queue** (Instagram, Reel, Video aus dem Release, Text = Caption)

## Lokal testen
```
pip install -r requirements.txt
python3 pipeline.py --local beat.wav --design 3
```

Schrift „Anton“ unter SIL Open Font License (assets/Anton-OFL.txt).

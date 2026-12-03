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

### 1. Google-Zugang (damit GitHub den Beat-Ordner lesen darf)
1. https://console.cloud.google.com → neues Projekt „josee-reels“
2. „APIs & Dienste“ → „Bibliothek“ → **Google Drive API** → Aktivieren
3. „IAM & Verwaltung“ → „Dienstkonten“ → **Dienstkonto erstellen** (Name: josee-reels, keine Rollen nötig)
4. Dienstkonto öffnen → „Schlüssel“ → „Schlüssel hinzufügen“ → **JSON** → Datei wird heruntergeladen
5. In Google Drive den Ordner **„0 – beats“** mit der E-Mail des Dienstkontos teilen (…@….iam.gserviceaccount.com), Rolle **Betrachter**

### 2. GitHub
Im Repo → Settings → Secrets and variables → Actions:
- **Secrets** → New repository secret: `GDRIVE_SA_JSON` = kompletter Inhalt der JSON-Datei
- **Variables** → New repository variable: `DRIVE_FOLDER_ID` = `1oAl90q7hRB6DlmM_YSYrqHluqriWtWV7`

Test: Actions → „Beats zu Reels“ → **Run workflow**.

### 3. Zapier
Zap: **GitHub – New Release** (dieses Repo) → **Buffer – Add to Queue** (Instagram, Post-Typ Reel, Video = Link aus dem Release, Text = Caption).

## Lokal testen
```
pip install -r requirements.txt
python3 pipeline.py --local beat.wav --design 3
```

Schrift „Anton“ unter SIL Open Font License (assets/Anton-OFL.txt).

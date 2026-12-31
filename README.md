# Clock - Übersicht der Uhrmodi

Statische, eigenständige HTML-Seiten für einen Kiosk / Digital-Signage-Bildschirm. Jede URL ist eine komplette Seite für sich: kein Build, kein Framework, keine externen Assets zur Laufzeit. Die Schriftdatei liegt lokal unter `fonts/`.

**Basis:** `https://xxxn3m3s1sxxx.github.io/clock/`

## Signature-Presets (Klick & fertig)

| Preset | URL |
|---|---|
| OLED Night Control (Klappuhr, Burn-in-Schutz) | https://xxxn3m3s1sxxx.github.io/clock/?theme=oled&font=grotesk&sec=0&date=1&burnin=1 |
| E-Ink Desk & Lab (Studio, hoher Kontrast) | https://xxxn3m3s1sxxx.github.io/clock/studio.html?theme=eink&font=mono&sec=0&date=short |
| Control Room Rotation (Cycle) | https://xxxn3m3s1sxxx.github.io/clock/?theme=amber&font=tech&cycle=30&modes=index,nixie,radar,splitflap,world&burnin=1 |
| Broadcast & Ultra-Wide Bar (Phosphor) | https://xxxn3m3s1sxxx.github.io/clock/digital.html?theme=phosphor&font=mono&date=iso&scale=1.15 |
| Global Ops Wall (World Clock, Blueprint) | https://xxxn3m3s1sxxx.github.io/clock/world.html?theme=blueprint&font=tech&sec=0&date=short&burnin=1 |

> Hinweis: `?setup=1` zum visuellen Einrichten anhängen, für den Dauerbetrieb wieder entfernen. Bei Cache-Fenster (`max-age=600`) ggf. `&v=20261208` anhängen.

## Alle Uhren und Designs

| Modus | URL | Design / Einsatz |
|---|---|---|
| Klappuhr | https://xxxn3m3s1sxxx.github.io/clock/ | Split-Flap mit fallendem Oberblatt, statischer Naht und dezenten Scharnieren. Klassiker; braucht etwas mehr Rechenleistung für die 3D-Klappen. |
| Digitaluhr | https://xxxn3m3s1sxxx.github.io/clock/digital.html | Große, scharfe Monospace-Ziffern auf Weiß, klare Datumszeile darunter. Robust und schnell. |
| Studio-Uhr | https://xxxn3m3s1sxxx.github.io/clock/studio.html | Broadcast-Optik: große Zeit, kumulativer 60-Punkt-Sekundenring, ruhige Datumszeile. |
| Odometer | https://xxxn3m3s1sxxx.github.io/clock/odometer.html | Mechanische Zähler-Optik: vertikal rollende Ziffern, dezente 3D-Perspektive. |
| Punktmatrix | https://xxxn3m3s1sxxx.github.io/clock/matrix.html | Retro-Anzeigetafel: jede Ziffer aus einer 5x7-Punktmatrix, keine Glyphen. |
| Analoguhr | https://xxxn3m3s1sxxx.github.io/clock/analog.html | SVG-Zifferblatt mit sweependem Sekundenzeiger und digitaler `HH:mm:ss`-Anzeige darunter. |
| Sieben-Segment | https://xxxn3m3s1sxxx.github.io/clock/segment.html | Klassische LED-Digitaluhr aus sieben Segmenten pro Ziffer, rein mit CSS gezeichnet. |
| Fortschritt | https://xxxn3m3s1sxxx.github.io/clock/progress.html | Große Zeit plus dezente Balken für Minuten- und Tagesfortschritt. |
| Wortuhr | https://xxxn3m3s1sxxx.github.io/clock/wortuhr.html | Deutsche Wortuhr: aktive Wörter dunkel, Rest hell; Sekunden darunter. |
| Binäruhr | https://xxxn3m3s1sxxx.github.io/clock/binaer.html | Zeit als Binärraster (H,H,M,M,S,S / 8-4-2-1), dezente 3D-Tiefe. |
| Split-Flap | https://xxxn3m3s1sxxx.github.io/clock/splitflap.html | Split-Flap-Board: nur geänderte Karten klappen, dezente 3D-Perspektive. |
| Balkenuhr | https://xxxn3m3s1sxxx.github.io/clock/balken.html | Drei vertikale Säulen für Stunde, Minute, Sekunde, digitale Zeit darunter. |
| Ringuhr | https://xxxn3m3s1sxxx.github.io/clock/ring.html | Drei konzentrische Fortschrittsbögen (Stunde, Minute, Sekunde), digitale Zeit in der Mitte. |
| LCD/VFD | https://xxxn3m3s1sxxx.github.io/clock/lcd.html | Retro-Sieben-Segment-Anzeige im dunklen VFD-Panel auf weißem Grund (SVG). |
| Chronometer | https://xxxn3m3s1sxxx.github.io/clock/chronometer.html | Klassischer Chronometer: feine Indizes, HH:mm:ss-Zeiger, Mondphasen-Apertur und Datumsfenster, dezente 3D-Tiefe. |
| Nixie | https://xxxn3m3s1sxxx.github.io/clock/nixie.html | Nixie-Röhren-Look: leuchtende Ziffern in Glasröhren, warme Akzentfarbe, Datum darunter. |
| Radar | https://xxxn3m3s1sxxx.github.io/clock/radar.html | Radar/Polar-Uhr: Sweep-Sektor, konzentrische Ringe, Analogzeiger plus Digitalzeit. |
| World Clock | https://xxxn3m3s1sxxx.github.io/clock/world.html | Mehrere Zeitzonen gleichzeitig (`?zones=UTC,America/New_York,Asia/Tokyo`), lokale Hauptzeit groß. |
| Swiss Railway | https://xxxn3m3s1sxxx.github.io/clock/swiss.html | Schweizer Bahnhofsuhr: klare Indizes, Minuten-/Stundenzeiger und roter Sekundenzeiger, ruhiges Datum.
| Regulator | https://xxxn3m3s1sxxx.github.io/clock/regulator.html | Klassische Regulator-Optik: zentrale Minutenanzeige, getrennte Stunden-/Sekunden-Subdials, ruhige Datumszeile.

## Gemeinsames Verhalten

Alle Seiten teilen sich denselben Vertrag:

- **Zeitquelle:** HTTP-`Date`-Header der GitHub-Pages-Antwort (HEAD auf die eigene URL), nicht die Geräteuhr. RTT-Korrektur über die halbe Umlaufzeit, monoton laufende Anzeige, Resync alle 5 Minuten. `?src=local` erzwingt nur für Tests die Gerätezeit.
- **Format:** `HH:mm:ss`, führende Null, theme-abhängiger Hintergrund (`--bg`), keine Clipping- oder Layout-Sprünge.
- **Raster/Optik:** gemeinsamer Safe-Area-Rahmen (ca. 82% Breite / 66% Höhe), optisch zentriert; Datumszeile unter der Uhr im Format `MONTAG, 7. DEZEMBER 2026` (ausgenommen `index.html` Klappuhr).
- **Hardware:** Animationen/Effekte nur über `transform`/`opacity`; keine dauerhaften Layout-Jumps.
- **Zeitzone:** die angezeigte Stunde folgt der Zeitzone des Kiosks. Die Zeit selbst kommt korrekt vom Server.

## Feinjustierung am Bildschirm

Theme, Zeit-/Datums-Optionen, `scale`, `anchor`, `vanchor`, `ox`, `oy`, `src`, `setup`, `debug` und `nav` gelten auf allen Seiten. `?font` wirkt dort, wo Text oder Ziffern die Display-Schrift (`--font-display`) nutzen: auf 10 Seiten wechseln dadurch auch die Hauptziffern (`digital`, `studio`, `progress`, `wortuhr`, `binaer`, `nixie`, `splitflap`, `balken`, `radar`, `world`). Uhren mit fest gezeichneten SVG-Ziffern (`analog`, `chronometer`, `index`, `lcd`, `matrix`, `regulator`, `ring`, `segment`, `swiss`) bleiben unverändert.

| Parameter | Bedeutung |
|---|---|
| `?setup=1` | Overlay mit Pfeiltasten (verschieben), `+`/`-` (Größe), `0` (Reset). Zeigt die fertige URL zum Kopieren. |
| `?debug=1` | Status Overlay: `src`, `offset`, `rtt`, `tick`, Fenstergröße. |
| `?scale=0.8` | Größe multiplizieren (0.1 .. 5.0). Werte über 1.0 vergrößern die Uhr proportional; bei randfüllenden Motiven (z. B. `radar`, `wortuhr`, `world`) ist die Vergrößerung durch die Bildschirmkante begrenzt bzw. wird beschnitten (kein Scrollbalken). |
| `?font=mono|tech|grotesk` | Schrift für Display-Text/Ziffern dort, wo `--font-display` genutzt wird. `tech` = Space Grotesk, `grotesk` = Inter, `mono` = JetBrains Mono (nicht gebündelt), Fallback System-Monospace. Space Grotesk (700), Inter (400/700) und Roboto Mono (700, als `ClockMono`) liegen als WOFF2 unter `fonts/` bei (SIL OFL 1.1, Lizenztexte daneben); schlägt das Laden fehl, greift die jeweilige Fallback-Kette im CSS. Weil Inter auch die UI-Schrift (`--font-ui`) ist, rendern Captions/Labels/Setup-Overlay auf allen Seiten einheitlich in Inter statt in der Systemschrift. |
| `?anchor=left|center|right` | Horizontale Ausrichtung. |
| `?vanchor=top|middle|bottom` | Vertikale Ausrichtung. |
| `?ox=2.5`, `?oy=-1` | Feinverschiebung in Prozent der Fensterbreite/-höhe. |
| `?src=local` | Gerätezeit statt GitHub-Zeit (nur Diagnose). |
| `?nav=0` | Manuelle Navigation ausschalten. Standard: an — `←`/`→`, Swipe nach links/rechts und Klick in die linke/rechte 18 % der Breite wechseln zur nächsten/vorigen Uhr. Reihenfolge = `modes` (z. B. `?modes=digital,studio,analog`), sonst feste Standardreihenfolge. Bei `?setup=1` bleibt sie aus, damit die Pfeiltasten weiter die Uhr verschieben. |

Beispiel: `https://xxxn3m3s1sxxx.github.io/clock/studio.html?scale=0.9&oy=-2&setup=1`

**Nach dem Deploy:** GitHub Pages liefert HTML mit `Cache-Control: max-age=600`. Wenn der Kiosk alte Inhalte zeigt, die URL einmal mit `?v=2`, `?v=3`, ... aufrufen. Für den Dauerbetrieb danach die bereinigte URL ohne `setup`/`debug` eintragen.

## Lokal entwickeln und prüfen

Im Repo-Verzeichnis:

```powershell
python -m http.server 8900 --bind 127.0.0.1
# http://127.0.0.1:8900/digital.html  usw.
```

Danach: `node --check` auf dem extrahierten `<script>` jeder Seite, visuelle Prüfung auf 320x240, 800x300, 400x800, 1920x1080 und 3840x2160, Sync über `?debug=1` (`src=github`). Alle Seiten (inkl. `index.html`) nutzen `kiosk-core.css`/`kiosk-core.js`.

### Automatische Regression (`verify.py`)

`verify.py` bündelt die Prüfungen, die sonst einzeln von Hand laufen. Es startet einen lokalen Server auf dem Repo-Ordner und fährt Chromium über Playwright — kein Build, kein Netz, keine externen Dienste.

```powershell
pip install playwright pillow; playwright install chromium
python verify.py            # vollständig, ca. 6-8 Min (20 Uhren x 7 Themes x 4 Viewports)
python verify.py --quick    # 2 Themes x 2 Viewports, ca. 1-2 Min
python verify.py --only sweep,params --json
```

Geprüft wird:
- `syntax` — jeder Inline-`<script>` parst (`node --check`, wird ohne Node übersprungen)
- `sweep` — alle Uhren x Themes x Viewports: keine Seiten-/Konsolenfehler, kein Scrollbalken, kein abgeschnittenes Uhr-Element
- `invariants` — `matrix`/`splitflap` bleiben einzeilig; `eink` ohne `box-shadow`, `filter`, Blur und laufende Animation
- `params` — `?scale`, `?ox`, `?oy`, `?anchor` und `?vanchor` verändern das Bild sichtbar (eingefrorene Uhr, Animationen aus) und `scale=0.7` skaliert messbar auf ~70 %
- `fonts` – die gebündelten Webfonts (Space Grotesk, Inter) laden mit HTTP 200 und `?font=tech` / `?font=grotesk` ändern das gerenderte Bild
- `lollipop` – Swiss-Sekundenzeiger: die Welle endet am Ring und überquert das Ringinnere nicht, die Spitze ist ein eigenes, verjüngtes Element jenseits des Rings, in der Mitte bleibt der Punkt, und nichts im Ring ist zifferblattfarben gefüllt; entscheidend ist ein Differenzbild: Minutenzeiger ausblenden muss das Ringinnere sichtbar verändern (ohne Pillow übersprungen)
- `nav` – manuelle Navigation: `←`/`→`, Swipe links/rechts und Klick in die Seitenränder wechseln zur nächsten/vorigen Uhr (Wrap-around, alle URL-Parameter bleiben, `setup` wird nicht mitgenommen); `?nav=0` schaltet alles ab, `?setup=1` lässt die Pfeiltasten der Uhr unangetastet, Klicks auf interaktive Elemente navigieren nicht

Exit-Code 0 nur wenn alle gewählten Checks grün sind. Nicht abgedeckt: Geschmacksurteile, echte Geräte/Screenshots und `?cycle`-Rotationen über mehrere Minuten.


## Kiosk-Core (Enterprise Upgrade)

Neue gemeinsame Assets:
- `kiosk-core.css` - Theme/Font/Token-Variablen (`--bg/--fg/--fg-muted/--accent/--surface/--border/--font-display/...`)
- `kiosk-core.js` - URL-Config, HEAD-Zeit-Sync (RTT/2, 5min Resync, Cache-Fallback bei Fehler), Wake Lock, Cursor-Auto-Hide, Burn-in-Shift, Cycle, manuelle Navigation (Pfeiltasten/Swipe/Seitenklick), `kiosk:tick` Event.

Neue URL-Parameter (abwärtskompatibel):
- `?theme=light|dark|oled|amber|phosphor|blueprint|eink`
- `?font=default|mono|tech|grotesk`
- `?sec=0|1`
- `?date=0|1|iso|short`
- `?h12=1`
- `?tz=Europe/Berlin`
- `?burnin=1`
- `?cycle=30&modes=digital,studio,analog`
- `?nav=0` (manuelle Navigation abschalten; Standard an)

Neue Uhren:
- `nixie.html` - Nixie-Röhren
- `radar.html` - Radar/Polar
- `world.html` - World Clock (`?zones=UTC,America/New_York,Asia/Tokyo`)
- `swiss.html` - Swiss Railway (Bahnhofsuhr, stabiler Datums-Toggle)
- `regulator.html` - Regulator (Minuten-Hauptanzeige, getrennte Stunden-/Sekunden-Subdials)

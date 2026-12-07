# Clock — Übersicht der Uhrmodi

Statische, eigenständige HTML-Seiten für einen Kiosk / Digital-Signage-Bildschirm. Jede URL ist eine komplette Seite für sich: kein Build, kein Framework, keine externen Assets zur Laufzeit. Die Schriftdatei liegt lokal unter `fonts/`.

**Basis:** `https://xxxn3m3s1sxxx.github.io/clock/`

## Alle Uhren und Designs

| Modus | URL | Design / Einsatz |
|---|---|---|
| Klappuhr | https://xxxn3m3s1sxxx.github.io/clock/ | Split-Flap mit fallendem Oberblatt, statischer Naht und dezenten Scharnieren. Klassiker; braucht etwas mehr Rechenleistung für die 3D-Klappen. |
| Digitaluhr | https://xxxn3m3s1sxxx.github.io/clock/digital.html | Große, scharfe Monospace-Ziffern auf Weiß, kein Schatten, keine Animation. Robusteste und schnellste Variante für schwache Hardware. Referenz für Zentrierung und Feinjustierung. |
| Studio-Uhr | https://xxxn3m3s1sxxx.github.io/clock/studio.html | Broadcast-Optik: große Zeit, kumulativer 60-Punkt-Sekundenring (rot = vergangene Sekunden), Datum im deutschen Format `TT.MM.JJJJ`. Pro Sekunde ändert sich nur ein Punkt. |
| Odometer | https://xxxn3m3s1sxxx.github.io/clock/odometer.html | Mechanische Zähler-Optik: vertikal rollende Ziffern, es bewegt sich nur die Stelle, die sich wirklich ändert. |
| Punktmatrix | https://xxxn3m3s1sxxx.github.io/clock/matrix.html | Retro-Anzeigetafel: jede Ziffer aus einer 5×7-Punktmatrix, keine Glyphen. Gut lesbar aus der Ferne, sehr ruhiges Bild. |
| Analoguhr | https://xxxn3m3s1sxxx.github.io/clock/analog.html | SVG-Zifferblatt mit sanft sweependem Sekundenzeiger und großem digitalem `HH:mm:ss` darunter. Klassische Analog-Optik mit digitaler Ablesbarkeit. |
| Sieben-Segment | https://xxxn3m3s1sxxx.github.io/clock/segment.html | Klassische LED-Digitaluhr aus sieben Segmenten pro Ziffer, rein mit CSS gezeichnet — keine Schriftziffern. |
| Fortschritt | https://xxxn3m3s1sxxx.github.io/clock/progress.html | Große Zeit plus dezente Balken für Minuten- und Tagesfortschritt und Datum `TT.MM.JJJJ`. Informationsorientiert, fast ohne Bewegung. |
| Wortuhr | https://xxxn3m3s1sxxx.github.io/clock/wortuhr.html | Deutsche Wortuhr: `ES IST … UHR …` als Wortmatrix, nur die zur Zeit passenden Wörter sind dunkel, der Rest bleibt hell. Sekunden groß darunter. Ruhiges Bild, gut aus der Entfernung lesbar. |
| Binäruhr | https://xxxn3m3s1sxxx.github.io/clock/binaer.html | Zeit als Binärraster: sechs Spalten (H,H,M,M,S,S) mit den Bitwerten 8/4/2/1, klare 1/0-Logik, nicht mögliche Bits gedimmt. Dezimalzeit klein darunter. |
| Split-Flap | https://xxxn3m3s1sxxx.github.io/clock/splitflap.html | Split-Flap-Board: sechs Ziffernkarten, pro Sekunde klappt nur die Karte, deren Ziffer sich wirklich ändert. Nur `transform`/`opacity`, kein Layout-Sprung. |
| Balkenuhr | https://xxxn3m3s1sxxx.github.io/clock/balken.html | Drei vertikale Säulen für Stunde, Minute, Sekunde (`transform: scaleY`), digitale Zeit darunter. Sehr genügsam für schwache Hardware. |
| Ringuhr | https://xxxn3m3s1sxxx.github.io/clock/ring.html | Drei konzentrische Fortschrittsbögen (Stunde, Minute, Sekunde) über `stroke-dashoffset`, digitale Zeit in der Mitte. Ruhige, moderne Optik. |
| LCD/VFD | https://xxxn3m3s1sxxx.github.io/clock/lcd.html | Retro-Sieben-Segment-Anzeige im dunklen VFD-Panel auf weißem Grund, Segmente als SVG. Klassische Digitaluhr-Ästhetik mit moderner Schärfe. |

## Gemeinsames Verhalten

Alle Seiten teilen sich denselben Vertrag:

- **Zeitquelle:** HTTP-`Date`-Header der GitHub-Pages-Antwort (HEAD auf die eigene URL), nicht die Geräteuhr. RTT-Korrektur über die halbe Umlaufzeit, monoton laufende Anzeige, Resync alle 5 Minuten. `?src=local` erzwingt nur für Tests die Gerätezeit.
- **Format:** `HH:mm:ss`, führende Null, weißer Hintergrund, keine Clipping- oder Layout-Sprünge.
- **Zentrierung:** identisch zu `digital.html` — ein `inline-block` in der `100vh`-Zeilenbox des `body`.
- **Hardware:** Animationen nur über `transform`/`opacity` bzw. minimale Attribut-Updates; kein `box-shadow` pro Frame.
- **Zeitzone:** die angezeigte Stunde folgt der Zeitzone des Kiosks. Die Zeit selbst kommt korrekt vom Server.

## Feinjustierung am Bildschirm

Alle Parameter funktionieren auf allen Seiten:

| Parameter | Bedeutung |
|---|---|
| `?setup=1` | Overlay mit Pfeiltasten (verschieben), `+`/`-` (Größe), `0` (Reset). Zeigt die fertige URL zum Kopieren. |
| `?debug=1` | Status Overlay: `src`, `offset`, `rtt`, `tick`, Fenstergröße. |
| `?scale=0.8` | Größe multiplizieren (0.1 … 1.0). Werte über 1.0 werden auf 1.0 gedeckelt, damit die Anzeige nie angeschnitten wird. |
| `?anchor=left\|center\|right` | Horizontale Ausrichtung. |
| `?vanchor=top\|middle\|bottom` | Vertikale Ausrichtung. |
| `?ox=2.5`, `?oy=-1` | Feinverschiebung in Prozent der Fensterbreite/-höhe. |
| `?src=local` | Gerätezeit statt GitHub-Zeit (nur Diagnose). |

Beispiel: `https://xxxn3m3s1sxxx.github.io/clock/studio.html?scale=0.9&oy=-2&setup=1`

**Nach dem Deploy:** GitHub Pages liefert HTML mit `Cache-Control: max-age=600`. Wenn der Kiosk alte Inhalte zeigt, die URL einmal mit `?v=2`, `?v=3`, … aufrufen. Für den Dauerbetrieb danach die bereinigte URL ohne `setup`/`debug` eintragen.

## Lokal entwickeln und prüfen

Im Repo-Verzeichnis:

```powershell
python -m http.server 8900 --bind 127.0.0.1
# http://127.0.0.1:8900/digital.html  usw.
```

Danach: `node --check` auf dem extrahierten `<script>` jeder Seite, visuelle Prüfung auf 320×240, 800×300, 400×800 und 1920×1080, Sync über `?debug=1` (`src=github`), Resync über eine Testkopie mit `setInterval(syncTime,3000)`. Die etablierten Seiten `index.html`, `digital.html` und `studio.html` behalten Struktur und Sync-Vertrag bei.

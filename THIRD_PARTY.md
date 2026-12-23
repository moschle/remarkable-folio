# Fremde Teile / Third-party parts

- `geraet/seiten/Vazirmatn-Regular.ttf`: Vazirmatn, SIL Open Font License 1.1, siehe `geraet/seiten/OFL.txt`
- `zentrale/Vazirmatn-Regular.ttf`, `zentrale/EBGaramond-*.ttf`: Vazirmatn und EB Garamond, SIL Open Font License 1.1, siehe `zentrale/OFL.txt`
- `geraet/qmd/folio-links.qmd` (unverändert) und `geraet/qmd/folio-notizseiten.qmd` (geändert): aus
  [xovi-qmd-extensions](https://github.com/rmitchellscott/xovi-qmd-extensions), Copyright (C) 2025 Mitchell Scott,
  GPL-3.0-only, siehe `LICENSES/GPL-3.0-only.txt`. Diese beiden Dateien bleiben unter der GPL-3.0.
- `geraet/seiten/Kursdaten.js`, deutscher Teil: Wörter und Sätze aus dem „Deutschen Kurs für KTouch“ von Markus Frisch,
  [KTouch](https://github.com/KDE/ktouch), GPL-2.0-or-later, hier unter der GPL-3.0 verwendet. Gesiebt mit `geraet/kurs/bauen.py`.
- `geraet/seiten/Kursdaten.js`, persischer Teil: aus [Pilla](https://github.com/Amin-Moniry/Pilla), Copyright (c) 2026 Amin Moniry,
  MIT-Lizenz, siehe `LICENSES/Pilla-MIT.txt`
- `zentrale/woerterbuch.json.gz`: Auszug aus dem englischen und deutschen [Wiktionary](https://www.wiktionary.org/) über
  [kaikki.org](https://kaikki.org/), von den Autorinnen und Autoren des Wiktionary, CC BY-SA 4.0
  (https://creativecommons.org/licenses/by-sa/4.0/). Gekürzt und umgeformt mit `zentrale/werkzeug/woerterbuch.py`. Die Datei bleibt unter CC BY-SA 4.0.
- Wörterbücher von [FreeDict](https://freedict.org/) (Englisch, Französisch, Latein nach Deutsch) liegen nicht in diesem
  Repository. Das Dockerfile lädt die Debian-Pakete `dict-freedict-*-deu`; ihre Lizenzen stehen dort in `/usr/share/doc`.
- `zentrale/tests/rm/*.rm`: Testdateien aus [rmscene](https://github.com/ricklupton/rmscene), MIT-Lizenz:

```
MIT License

Copyright (c) 2023 Rick Lupton

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

Python-Pakete werden beim Bauen geladen, siehe `zentrale/requirements.txt`. xovi und qt-resource-rebuilder installierst du selbst.
reMarkable, Claude und Anki sind Marken ihrer Inhaber.

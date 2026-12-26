# AGENTS.md – Arbeitsanweisungen für VidFlow

Dieses Dokument beschreibt Architektur, Konventionen und Leitplanken für Coding-Agenten, die an **VidFlow** arbeiten.

## 1. Projekt-Überblick & Architektur

VidFlow ist eine **PySide6-Desktop-App** zur Ausführung eigenständiger HDR10 / HDR10+ / Dolby-Vision-Workflows (bewusst **ohne** Pipeline-Verkettung).

```text
ui_theme.py      (Styling / QSS / make_badge)
ui_main.py       (Reine View – keine Geschäftslogik)
       ▲
       │
vidflow_app.py   (Controller: Signale, Drag&Drop, Tabelle, Worker-Start)
       │
       ├──► settings_dialog.py ──► config.py
       ├──► analyzer.py (Datenmodell VideoItem + MediaInfo-Parsing)
       └──► workers.py (QThread: AnalyzeWorker, WorkflowWorker)
                 │
                 └──► workflows.py (CLI-Aufrufe, Temp-Ordner, Dispatch)
                           │
                           └──► analyzer.py, config.py
```

### Strikte Schichten-Regeln
- **`ui_main.py`** darf **keine** Geschäftslogik, keine Subprocess-Aufrufe und keine internen Imports enthalten.
- **`ui_theme.py`** enthält ausschließlich QSS und einfache Styling-Helper.
- **`workflows.py`** und **`analyzer.py`** müssen **Qt-frei** bleiben (keine `PySide6`-Imports), damit sie leicht testbar und von den `QThread`-Workern aus aufrufbar sind.
- **UI-Updates** dürfen niemals direkt aus einem `QThread` heraus erfolgen, sondern ausschließlich über Qt-`Signal`s in `workers.py`.

---

## 2. Wichtige Kopplungen & Fallstricke (Guardrails)

1. **Workflow-Synchronisation (4 Stellen!):**
   Die Reihenfolge und IDs der Workflows müssen synchron bleiben in:
   - `config.py` → `WORKFLOW_MODES`
   - `ui_main.py` → `self.cmb_workflow.addItems(...)` und die Reihenfolge in `self.options_stack` (`_build_*_panel()`)
   - `vidflow_app.py` → `WORKFLOW_ORDER` (Index-Mapping!) und `_collect_workflow_params()`
   - `workflows.py` → `WORKFLOW_DISPATCH`

2. **Track-IDs (`analyzer.py` ↔ `workflows.py`):**
   MediaInfo zählt Track-IDs **1-basiert**, `mkvextract` erwartet **0-basiert**. Die Umrechnung (`int(raw_id) - 1`) findet bereits in `analyzer.py` statt (`VideoItem.video_track_id`). Niemals doppelt abziehen!

3. **Einstellungen-Persistenz (`config.py`):**
   `AppSettings` wird als JSON in `~/.config/vidflow/settings.json` gespeichert. Neue Felder müssen immer mit **Default-Wert** versehen werden, damit bestehende `settings.json`-Dateien kompatibel bleiben.

4. **Temp-Ordner & Speicherplatz (`workflows.py`):**
   - `prepare_workdir()` prüft den freien Speicherplatz mit `min_factor=1.15` der Quelldateigröße.
   - Bei Fehlern entscheidet `temp_settings.keep_temp_on_error`, ob das Temp-Verzeichnis erhalten bleibt.
   - `run_hdr10plus_to_dv_existing()` überschreibt die Zieldatei per `shutil.move()`. Das `.bak`-Backup darf nicht entfernt werden, solange `create_backup=True` ist.

5. **QSS Dynamic Properties (`ui_theme.py` ↔ `vidflow_app.py`):**
   Änderungen an Dynamic Properties wie `dragActive` (auf `table`) oder `allOk` (auf `lbl_tools`) erfordern in Qt ein `unpolish()` + `polish()` auf dem Widget, um das Stylesheet neu anzuwenden.

---

## 3. Code-Konventionen

- **Sprache:** Code/Identifier auf Englisch, UI-Texte, Docstrings, Kommentare und Log-Ausgaben auf **Deutsch**.
- **Typisierung:** Durchgehend `from __future__ import annotations` und Type Hints nutzen.
- **Dataclasses:** Für Datenmodelle (`VideoItem`, `DiagnosisLine`, `AppSettings`, `TempSettings`, `WorkflowContext`).
- **Fehlerbehandlung:** In Workflows immer `WorkflowError` (erbt von `RuntimeError`) mit klarer deutscher Fehlermeldung werfen.
- **Subprocess-Ausgaben:** Neue CLI-Aufrufe in `workflows.py` immer über `_run_cmd(cmd, ctx.log)` laufen lassen, damit Stdout/Stderr live im Log-Fenster landen.

---

## 4. Checkliste für häufige Aufgaben

- **Neuen Workflow hinzufügen:**
  1. Key + Label in `config.py` (`WORKFLOW_MODES`) eintragen.
  2. Panel-Methode in `ui_main.py` bauen und an `options_stack` + `cmb_workflow` hängen.
  3. Key in `vidflow_app.py` (`WORKFLOW_ORDER`) ergänzen und Parameter in `_collect_workflow_params()` auslesen.
  4. `run_<name>(ctx, params) -> Path` in `workflows.py` implementieren und in `WORKFLOW_DISPATCH` registrieren.
- **Neues CLI-Tool einbinden:**
  1. Name in `config.py` (`REQUIRED_TOOLS`) ergänzen (ggf. Windows/Alias-Fallback in `find_tools()`).
  2. In `workflows.py` über `_require_tool(ctx.tools, "<name>")` abrufen.
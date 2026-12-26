# VidFlow

Desktop-GUI (PySide6) für eigenständige **HDR10 / HDR10+ / Dolby Vision**-Workflows auf Basis von CLI-Tools (`mediainfo`, `mkvextract`, `mkvmerge`, `dovi_tool`, `hdr10plus_tool`, `nvencc`, `ffmpeg`).

> **Für Coding-Agenten & gezielte KI-Anfragen:** Siehe [`AGENTS.md`](AGENTS.md) für Architektur-Regeln, Konventionen und Abhängigkeiten.

---

## Schnellübersicht: Welches Skript macht was?

Diese Tabelle dient als **Index**, um bei zukünftigen Änderungen sofort zu erkennen, welche Datei(en) relevant sind (z. B. um in einem neuen Chat gezielt nur diese Skripte hochzuladen).

| Datei | Rolle / Zuständigkeit | Importiert (intern) | Wird genutzt von |
| :--- | :--- | :--- | :--- |
| **`vidflow_app.py`** | **Einstiegspunkt & Controller** (`VidFlowWindow`). Verbindet UI-Signale, Drag & Drop, Tabellen-Handling, Diagnose-Anzeige, Settings-Dialog und Worker-Threads. | `analyzer`, `config`, `settings_dialog`, `ui_main`, `ui_theme`, `workers` | Direkter Start (`python vidflow_app.py`) |
| **`ui_main.py`** | **Reine UI-Definition (View)** (`Ui_VidFlowWindow`). Definiert Layout, Tabelle, Diagnose-Karte, Workflow-ComboBox, die 4 `QStackedWidget`-Panels, Temp-Optionen und Log-Ansicht. Keine Logik! | *(keine)* | `vidflow_app.py` |
| **`ui_theme.py`** | **Styling & Badges**. Enthält `DARK_QSS` (GitHub-Dark-Theme) und `make_badge()` für farbige HDR/DV-Status-Pills. | *(keine)* | `vidflow_app.py` |
| **`settings_dialog.py`** | **Subfenster für Einstellungen** (`SettingsDialog`). Bearbeitet Default-Input/-Output-Verzeichnisse und den Pfad zum NVEncC Option File. | `config` | `vidflow_app.py` |
| **`config.py`** | **Konfiguration & System-Helfer**. `REQUIRED_TOOLS`, `WORKFLOW_MODES`, `find_tools()`, Speicherplatz-Prüfung (`get_free_space_bytes`, `format_bytes`), `AppSettings` (JSON-Persistenz unter `~/.config/vidflow/settings.json`) und `TempSettings`. | *(keine)* | `vidflow_app.py`, `settings_dialog.py`, `workers.py`, `workflows.py` |
| **`analyzer.py`** | **MediaInfo-Analyse & Erkennung**. Führt `mediainfo --Output=JSON` aus, parst HDR10/HDR10+/DV-Profile sowie FEL/MEL und weist einem `VideoItem` Badges, Status und `DiagnosisLine`-Texte zu. | *(keine)* | `vidflow_app.py`, `workers.py`, `workflows.py` |
| **`workers.py`** | **Asynchrone QThreads**. `AnalyzeWorker` (Dateien im Hintergrund analysieren) und `WorkflowWorker` (Workflows sequenziell für alle angehakten Dateien ausführen). | `analyzer`, `config`, `workflows` | `vidflow_app.py` |
| **`workflows.py`** | **CLI-Ausführung & Fachlogik**. Enthält `WorkflowContext`, `prepare_workdir()`, `_run_cmd()`, `_extract_raw_hevc()` sowie die 4 Workflow-Funktionen + `WORKFLOW_DISPATCH`. | `analyzer`, `config` | `workers.py` |

---

## „Welche Skripte soll ich ändern / hochladen, wenn…?“

| Geplante Änderung / Problem | Benötigte Dateien |
| :--- | :--- |
| **Farben, Schriftarten, Abstände, Badges oder Drag-&-Drop-Optik ändern** | `ui_theme.py` |
| **Neues Eingabefeld, Checkbox oder Layout-Anpassung im Hauptfenster** | `ui_main.py`, `vidflow_app.py` *(falls das Feld ausgewertet wird)* |
| **Neue globale Einstellung hinzufügen (z. B. weiterer Tool-Pfad)** | `config.py`, `settings_dialog.py` *(+ `workflows.py`, falls dort genutzt)* |
| **Fehler/Verbesserung bei der HDR10/HDR10+/DV- oder FEL/MEL-Erkennung** | `analyzer.py` |
| **CLI-Befehl / Flags eines bestehenden Workflows anpassen (z. B. `dovi_tool`, `nvencc`)** | `workflows.py` |
| **Neuen 5. Workflow hinzufügen** | `config.py`, `ui_main.py`, `vidflow_app.py`, `workflows.py` |
| **Drag & Drop, Tabellen-Spalten, Kontextmenü oder Button-Verhalten ändern** | `vidflow_app.py` *(+ `ui_main.py` bei neuen Spalten/Widgets)* |
| **Abbruch-Button, Pause, parallele Jobs oder Fortschritts-Prozent-Parsing** | `workers.py`, `workflows.py`, `vidflow_app.py` |
| **Speicherplatz-Prüfung, Temp-Ordner-Verhalten oder JSON-Config-Pfad** | `config.py`, `workflows.py` |

---

## Die 4 integrierten Workflows

1. **`extract_metadata`** – Extrahiert DV-RPU (`dovi_tool extract-rpu`, optional mit `-m 2/3` und `--crop`) und/oder HDR10+ JSON (`hdr10plus_tool extract`).
2. **`nvenc_encode`** – Transcodiert mit `nvencc` (`--audio-copy --sub-copy --chapter-copy`), gesteuert über das globale `--option-file`, optional mit `--dolby-vision-rpu` / `--dhdr10-info`.
3. **`inject_metadata`** – Injiziert HDR10+ JSON und/oder DV-RPU in einen HEVC-Bitstream und muxt optional per `mkvmerge` mit den Original-Spuren zurück in MKV.
4. **`hdr10plus_to_dv_existing`** – Extrahiert HDR10+ aus einer Datei, konvertiert per `dovi_tool generate` zu DV 8.1 RPU, injiziert sie und ersetzt die Zieldatei (optional mit `.bak`-Backup).

---

## Voraussetzungen & Start

- **Python:** 3.10+ mit `PySide6`
- **CLI-Tools im `PATH`:** `mediainfo`, `mkvextract`, `mkvmerge`, `dovi_tool`, `hdr10plus_tool`, `nvencc` (oder `NVEncC64`/`nvencc64`), `ffmpeg`
- **Start:**
  ```bash
  python vidflow_app.py
  ```
- **Einstellungen:** Werden automatisch in `~/.config/vidflow/settings.json` gespeichert.
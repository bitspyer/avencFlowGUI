"""Konfiguration, Tool-Erkennung, Workflow-Modi und Speicherplatz-Prüfung."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional


REQUIRED_TOOLS = (
    "mediainfo",
    "mkvextract",
    "mkvmerge",
    "dovi_tool",
    "hdr10plus_tool",
    "nvencc",
    "ffmpeg",
)

SETTINGS_FILE = Path.home() / ".config" / "vidflow" / "settings.json"

WORKFLOW_MODES: Dict[str, str] = {
    "extract_metadata": "1. Metadaten extrahieren (DV / HDR10+)",
    "nvenc_encode": "2. Transcodieren (NVEncC)",
    "inject_metadata": "3. Metadaten injizieren (DV / HDR10+)",
    "hdr10plus_to_dv_existing": "4. HDR10+ → DV in bestehende Datei",
}


def find_tools() -> Dict[str, Optional[str]]:
    """Sucht alle relevanten CLI-Tools im System-PATH."""
    result: Dict[str, Optional[str]] = {}
    for name in REQUIRED_TOOLS:
        found = shutil.which(name)
        if not found and name == "nvencc":
            found = shutil.which("NVEncC64") or shutil.which("nvencc64")
        result[name] = found
    return result


def get_free_space_bytes(target_path: Path) -> int:
    """Gibt den freien Speicherplatz (in Bytes) für den Pfad oder das Elternverzeichnis zurück."""
    check = target_path if target_path.exists() else target_path.parent
    while not check.exists() and check != check.parent:
        check = check.parent
    try:
        return shutil.disk_usage(str(check)).free
    except OSError:
        return 0


def format_bytes(num_bytes: int) -> str:
    """Formatiert Bytes lesbar (z. B. 12.4 GB)."""
    val = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} PB"


@dataclass
class AppSettings:
    """Globale Benutzer-Einstellungen für VidFlow."""

    default_input_dir: str = ""
    default_output_dir: str = ""
    nvencc_options_file: str = ""


def load_app_settings(path: Path = SETTINGS_FILE) -> AppSettings:
    """Lädt gespeicherte Einstellungen oder liefert Defaults."""
    if not path.exists():
        return AppSettings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return AppSettings()
        return AppSettings(
            default_input_dir=str(data.get("default_input_dir", "") or ""),
            default_output_dir=str(data.get("default_output_dir", "") or ""),
            nvencc_options_file=str(data.get("nvencc_options_file", "") or ""),
        )
    except Exception:
        return AppSettings()


def save_app_settings(settings: AppSettings, path: Path = SETTINGS_FILE) -> None:
    """Speichert Einstellungen als JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "default_input_dir": settings.default_input_dir,
        "default_output_dir": settings.default_output_dir,
        "nvencc_options_file": settings.nvencc_options_file,
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


@dataclass
class TempSettings:
    mode: str = "source_subdir"  # "source_subdir" | "tmp_dir"
    tmp_root: Path = Path("/tmp/vidflow_work")
    keep_temp_on_error: bool = True
    cleanup_temp_on_success: bool = True
    
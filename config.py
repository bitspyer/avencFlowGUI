"""Konfiguration, Tool-Erkennung, Pipeline-Bausteine und Speicherplatz-Prüfung."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


REQUIRED_TOOLS = (
    "mediainfo",
    "mkvextract",
    "mkvmerge",
    "dovi_tool",
    "hdr10plus_tool",
    "nvencc",
    "ffmpeg",
)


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
class TempSettings:
    mode: str = "source_subdir"  # "source_subdir" | "tmp_dir"
    tmp_root: Path = Path("/tmp/vidflow_work")
    keep_temp_on_error: bool = True
    cleanup_temp_on_success: bool = True


@dataclass
class PipelineStep:
    """Ein einzelner, eigenständiger oder verkettbarer Workflow-Schritt."""

    step_id: str
    # Erlaubte step_ids:
    # - "extract_metadata"
    # - "nvenc_encode"
    # - "inject_metadata"
    # - "hdr10plus_to_dv_existing"
    enabled: bool = True
    use_previous_output: bool = True
    params: Dict[str, object] = field(default_factory=dict)


STEP_LABELS: Dict[str, str] = {
    "extract_metadata": "1. Metadaten extrahieren (DV / HDR10+)",
    "nvenc_encode": "2. Transcodieren (NVEncC)",
    "inject_metadata": "3. Metadaten injizieren (DV / HDR10+)",
    "hdr10plus_to_dv_existing": "4. HDR10+ → DV in bestehende Datei",
}


def default_pipeline_steps() -> List[PipelineStep]:
    """Erstellt die Standard-Liste aller 4 Bausteine (alle unabhängig konfigurierbar)."""
    return [
        PipelineStep(
            step_id="extract_metadata",
            enabled=False,
            use_previous_output=True,
            params={
                "extract_dv": True,
                "extract_hdr10plus": False,
                "dv_convert_mode": "2",  # "none" | "2" (P7->P8.1) | "3" (P7->P8.4)
                "crop_enabled": False,
                "crop_value": "0",
                "output_dir": "",
            },
        ),
        PipelineStep(
            step_id="nvenc_encode",
            enabled=False,
            use_previous_output=True,
            params={
                "codec": "hevc",
                "quality_preset": "hq",
                "cqp_or_qvbr": "20",
                "extra_args": "",
                "pass_dv_rpu": True,
                "pass_hdr10plus": True,
                "output_suffix": "_nvenc",
            },
        ),
        PipelineStep(
            step_id="inject_metadata",
            enabled=False,
            use_previous_output=True,
            params={
                "inject_dv": True,
                "inject_hdr10plus": False,
                "rpu_path": "",
                "hdr10plus_json_path": "",
                "target_video_path": "",
                "remux_to_mkv": True,
            },
        ),
        PipelineStep(
            step_id="hdr10plus_to_dv_existing",
            enabled=True,
            use_previous_output=False,
            params={
                "target_existing_file": "",
                "create_backup": True,
                "dv_mode": "8.1",
            },
        ),
    ]


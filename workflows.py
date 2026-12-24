"""Eigenständige VidFlow-Workflows (ohne Pipeline-Verkettung)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

from analyzer import VideoItem
from config import AppSettings, TempSettings, format_bytes, get_free_space_bytes

LogFn = Callable[[str], None]
ProgressFn = Callable[[str, int], None]


@dataclass
class WorkflowContext:
    """Laufzeitkontext für einen einzelnen Workflow-Durchlauf."""

    item: VideoItem
    workdir: Path
    tools: Dict[str, Optional[str]]
    temp_settings: TempSettings
    log: LogFn
    progress: ProgressFn
    app_settings: AppSettings = field(default_factory=AppSettings)


class WorkflowError(RuntimeError):
    """Fehler bei der Ausführung eines Workflows."""


def prepare_workdir(source_path: Path, temp_settings: TempSettings, min_factor: float = 1.15) -> Path:
    """Erstellt das Temp-Verzeichnis und prüft den verfügbaren Speicherplatz."""
    if temp_settings.mode == "tmp_dir":
        base = temp_settings.tmp_root
    else:
        base = source_path.parent / f".vidflow_tmp_{source_path.stem}"

    base.mkdir(parents=True, exist_ok=True)
    needed = int(source_path.stat().st_size * min_factor) if source_path.exists() else 0
    free = get_free_space_bytes(base)
    if needed > 0 and free < needed:
        raise WorkflowError(
            f"Zu wenig Speicherplatz in '{base}': benötigt ca. {format_bytes(needed)}, "
            f"frei sind {format_bytes(free)}."
        )
    return base


def _require_tool(tools: Dict[str, Optional[str]], name: str) -> str:
    path = tools.get(name)
    if not path:
        raise WorkflowError(f"Benötigtes CLI-Tool '{name}' wurde nicht im PATH gefunden.")
    return path


def _run_cmd(cmd: List[str], log: LogFn) -> None:
    log(f"$ {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        clean = line.rstrip()
        if clean:
            log(f"  {clean}")
    rc = proc.wait()
    if rc != 0:
        raise WorkflowError(f"Befehl fehlgeschlagen (Exit-Code {rc}): {cmd[0]}")


def _extract_raw_hevc(ctx: WorkflowContext, source_file: Path) -> Path:
    """Extrahiert die HEVC-Videospur per mkvextract, falls noch kein Rohstream vorliegt."""
    if source_file.suffix.lower() in {".hevc", ".h265"} and source_file.exists():
        return source_file

    mkvextract = _require_tool(ctx.tools, "mkvextract")
    track_id = ctx.item.video_track_id if ctx.item.video_track_id is not None else 0
    out_hevc = ctx.workdir / f"{source_file.stem}.hevc"
    ctx.log(f"Extrahiere Videospur (Track {track_id}) nach {out_hevc.name} ...")
    _run_cmd([mkvextract, str(source_file), "tracks", f"{track_id}:{out_hevc}"], ctx.log)
    return out_hevc


def run_extract_metadata(ctx: WorkflowContext, params: Dict[str, object]) -> Path:
    """Workflow 1: DV-RPU und/oder HDR10+-Metadaten extrahieren."""
    extract_dv = bool(params.get("extract_dv", True))
    extract_h10p = bool(params.get("extract_hdr10plus", False))
    dv_mode = str(params.get("dv_convert_mode", "none"))
    crop_enabled = bool(params.get("crop_enabled", False))
    crop_value = str(params.get("crop_value", "")).strip()
    out_dir_str = str(params.get("output_dir", "")).strip()

    if not extract_dv and not extract_h10p:
        raise WorkflowError("Bei 'Metadaten extrahieren' muss mindestens DV oder HDR10+ aktiv sein.")

    src = ctx.item.path
    if out_dir_str:
        out_dir = Path(out_dir_str)
    elif ctx.app_settings.default_output_dir.strip():
        out_dir = Path(ctx.app_settings.default_output_dir.strip())
    else:
        out_dir = src.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_hevc = _extract_raw_hevc(ctx, src)
    last_out = src

    if extract_dv:
        dovi_tool = _require_tool(ctx.tools, "dovi_tool")
        rpu_out = out_dir / f"{src.stem}.RPU.bin"
        cmd = [dovi_tool]
        if dv_mode in {"1", "2", "3"}:
            cmd.extend(["-m", dv_mode])
        if crop_enabled and crop_value:
            cmd.extend(["--crop", crop_value])
        cmd.extend(["extract-rpu", str(raw_hevc), "-o", str(rpu_out)])
        ctx.log(f"Extrahiere DV-RPU → {rpu_out.name}")
        _run_cmd(cmd, ctx.log)
        last_out = rpu_out

    if extract_h10p:
        hdr10plus_tool = _require_tool(ctx.tools, "hdr10plus_tool")
        json_out = out_dir / f"{src.stem}.hdr10plus.json"
        cmd = [hdr10plus_tool, "extract", str(raw_hevc), "-o", str(json_out)]
        ctx.log(f"Extrahiere HDR10+ JSON → {json_out.name}")
        _run_cmd(cmd, ctx.log)
        last_out = json_out

    return last_out


def run_nvenc_encode(ctx: WorkflowContext, params: Dict[str, object]) -> Path:
    """Workflow 2: Videospur mit NVEncC transcodieren (gesteuert über Option File)."""
    nvencc = _require_tool(ctx.tools, "nvencc")
    src = ctx.item.path

    suffix = str(params.get("output_suffix", "_nvenc")).strip() or "_nvenc"
    extra_args = str(params.get("extra_args", "")).strip()
    rpu_manual = str(params.get("rpu_path", "")).strip()
    h10p_manual = str(params.get("hdr10plus_json_path", "")).strip()

    out_dir_str = ctx.app_settings.default_output_dir.strip()
    out_dir = Path(out_dir_str) if out_dir_str else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    out_mkv = out_dir / f"{src.stem}{suffix}.mkv"

    cmd = [
        nvencc,
        "-i", str(src),
        "--audio-copy",
        "--sub-copy",
        "--chapter-copy",
    ]

    opts_file_str = ctx.app_settings.nvencc_options_file.strip()
    if opts_file_str:
        opts_path = Path(opts_file_str)
        if not opts_path.exists():
            raise WorkflowError(f"NVEncC Option File nicht gefunden: {opts_path}")
        cmd.extend(["--option-file", str(opts_path)])

    if rpu_manual:
        rpu_path = Path(rpu_manual)
        if not rpu_path.exists():
            raise WorkflowError(f"DV-RPU-Datei nicht gefunden: {rpu_path}")
        cmd.extend(["--dolby-vision-rpu", str(rpu_path)])

    if h10p_manual:
        json_path = Path(h10p_manual)
        if not json_path.exists():
            raise WorkflowError(f"HDR10+-JSON-Datei nicht gefunden: {json_path}")
        cmd.extend(["--dhdr10-info", str(json_path)])

    if extra_args:
        cmd.extend(extra_args.split())
    cmd.extend(["-o", str(out_mkv)])

    ctx.log(f"Starte NVEncC-Transcode → {out_mkv}")
    _run_cmd(cmd, ctx.log)
    return out_mkv


def run_inject_metadata(ctx: WorkflowContext, params: Dict[str, object]) -> Path:
    """Workflow 3: DV-RPU und/oder HDR10+-JSON in einen HEVC-Bitstream injizieren."""
    inject_dv = bool(params.get("inject_dv", True))
    inject_h10p = bool(params.get("inject_hdr10plus", False))
    remux_to_mkv = bool(params.get("remux_to_mkv", True))

    rpu_manual = str(params.get("rpu_path", "")).strip()
    json_manual = str(params.get("hdr10plus_json_path", "")).strip()
    target_manual = str(params.get("target_video_path", "")).strip()

    target_src = Path(target_manual) if target_manual else ctx.item.path
    rpu_file = Path(rpu_manual) if rpu_manual else None
    json_file = Path(json_manual) if json_manual else None

    if not inject_dv and not inject_h10p:
        raise WorkflowError("Bei 'Metadaten injizieren' muss DV oder HDR10+ ausgewählt sein.")
    if inject_dv and (not rpu_file or not rpu_file.exists()):
        raise WorkflowError(f"DV-RPU-Datei nicht gefunden: {rpu_file}")
    if inject_h10p and (not json_file or not json_file.exists()):
        raise WorkflowError(f"HDR10+-JSON-Datei nicht gefunden: {json_file}")

    work_hevc = _extract_raw_hevc(ctx, target_src)

    if inject_h10p and json_file:
        hdr10plus_tool = _require_tool(ctx.tools, "hdr10plus_tool")
        h10p_hevc = ctx.workdir / f"{target_src.stem}.h10p.hevc"
        ctx.log(f"Injiziere HDR10+ JSON → {h10p_hevc.name}")
        _run_cmd(
            [hdr10plus_tool, "inject", "-i", str(work_hevc), "-j", str(json_file), "-o", str(h10p_hevc)],
            ctx.log,
        )
        work_hevc = h10p_hevc

    if inject_dv and rpu_file:
        dovi_tool = _require_tool(ctx.tools, "dovi_tool")
        dv_hevc = ctx.workdir / f"{target_src.stem}.dv.hevc"
        ctx.log(f"Injiziere DV-RPU → {dv_hevc.name}")
        _run_cmd(
            [dovi_tool, "inject-rpu", "-i", str(work_hevc), "--rpu-in", str(rpu_file), "-o", str(dv_hevc)],
            ctx.log,
        )
        work_hevc = dv_hevc

    if remux_to_mkv:
        mkvmerge = _require_tool(ctx.tools, "mkvmerge")
        out_dir_str = ctx.app_settings.default_output_dir.strip()
        out_dir = Path(out_dir_str) if out_dir_str else target_src.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        out_mkv = out_dir / f"{target_src.stem}_injected.mkv"
        ctx.log(f"Muxe neuen Videostream mit Original-Spuren → {out_mkv.name}")
        _run_cmd([mkvmerge, "-o", str(out_mkv), str(work_hevc), "--no-video", str(target_src)], ctx.log)
        return out_mkv

    return work_hevc


def run_hdr10plus_to_dv_existing(ctx: WorkflowContext, params: Dict[str, object]) -> Path:
    """Workflow 4: HDR10+ → DV konvertieren und in eine bestehende Datei injizieren."""
    dovi_tool = _require_tool(ctx.tools, "dovi_tool")
    hdr10plus_tool = _require_tool(ctx.tools, "hdr10plus_tool")
    mkvmerge = _require_tool(ctx.tools, "mkvmerge")

    target_str = str(params.get("target_existing_file", "")).strip()
    create_backup = bool(params.get("create_backup", True))

    target_file = Path(target_str) if target_str else ctx.item.path
    if not target_file.exists():
        raise WorkflowError(f"Existierende Zieldatei wurde nicht gefunden: {target_file}")

    raw_hevc = _extract_raw_hevc(ctx, target_file)

    json_out = ctx.workdir / f"{target_file.stem}.hdr10plus.json"
    ctx.log(f"Extrahiere HDR10+ aus {target_file.name} ...")
    _run_cmd([hdr10plus_tool, "extract", str(raw_hevc), "-o", str(json_out)], ctx.log)

    rpu_out = ctx.workdir / f"{target_file.stem}.dv81.RPU.bin"
    ctx.log("Konvertiere HDR10+ JSON → Dolby Vision Profil 8.1 RPU ...")
    _run_cmd(
        [dovi_tool, "generate", "-j", str(json_out), "--hdr10plus-json", str(json_out), "-o", str(rpu_out)],
        ctx.log,
    )

    dv_hevc = ctx.workdir / f"{target_file.stem}.dv81.hevc"
    ctx.log("Injiziere erzeugte DV 8.1 RPU in HEVC-Stream ...")
    _run_cmd(
        [dovi_tool, "inject-rpu", "-i", str(raw_hevc), "--rpu-in", str(rpu_out), "-o", str(dv_hevc)],
        ctx.log,
    )

    temp_mkv = ctx.workdir / f"{target_file.stem}.dv81.tmp.mkv"
    ctx.log(f"Muxe Ergebnis in {temp_mkv.name} ...")
    _run_cmd([mkvmerge, "-o", str(temp_mkv), str(dv_hevc), "--no-video", str(target_file)], ctx.log)

    if create_backup:
        bak = target_file.with_suffix(target_file.suffix + ".bak")
        if not bak.exists():
            ctx.log(f"Erstelle Backup → {bak.name}")
            shutil.copy2(str(target_file), str(bak))

    shutil.move(str(temp_mkv), str(target_file))
    ctx.log(f"Fertig: {target_file.name} aktualisiert (HDR10+ → DV 8.1).")
    return target_file


WORKFLOW_DISPATCH = {
    "extract_metadata": run_extract_metadata,
    "nvenc_encode": run_nvenc_encode,
    "inject_metadata": run_inject_metadata,
    "hdr10plus_to_dv_existing": run_hdr10plus_to_dv_existing,
}


def execute_workflow(
    item: VideoItem,
    mode: str,
    params: Dict[str, object],
    tools: Dict[str, Optional[str]],
    temp_settings: TempSettings,
    log: LogFn,
    progress: ProgressFn,
    app_settings: Optional[AppSettings] = None,
) -> Path:
    """Führt einen einzelnen Workflow für ein VideoItem aus."""
    fn = WORKFLOW_DISPATCH.get(mode)
    if not fn:
        raise WorkflowError(f"Unbekannter Workflow-Modus: {mode}")

    workdir = prepare_workdir(item.path, temp_settings)
    ctx = WorkflowContext(
        item=item,
        workdir=workdir,
        tools=tools,
        temp_settings=temp_settings,
        log=log,
        progress=progress,
        app_settings=app_settings or AppSettings(),
    )

    try:
        progress(f"Läuft: {mode}", 25)
        out_path = fn(ctx, params)
        progress("Fertig", 100)
        if temp_settings.cleanup_temp_on_success and workdir.exists():
            shutil.rmtree(workdir, ignore_errors=True)
        return out_path
    except Exception:
        if not temp_settings.keep_temp_on_error and workdir.exists():
            shutil.rmtree(workdir, ignore_errors=True)
        raise
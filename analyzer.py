"""MediaInfo-Analyse und Dolby-Vision-FEL/MEL-Erkennung."""

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple


@dataclass
class DiagnosisLine:
    left_text: str
    left_color: str
    right_text: str
    right_color: str


@dataclass
class VideoItem:
    path: Path
    title: str
    size_bytes: int
    checked: bool = True

    # Erkannte Eigenschaften
    video_track_id: Optional[int] = None
    video_codec: str = "Unknown"
    has_hdr10: bool = False
    has_hdr10_plus: bool = False
    has_dv: bool = False
    hdr_combo: str = "SDR/Other"        # "HDR10", "HDR10 + DV", "HDR10 + HDR10+", "HDR10 + HDR10+ + DV", ...
    dv_profile: Optional[str] = None      # z. B. "dvhe.08.06" oder "dvhe.07.06"
    dv_profile_num: Optional[int] = None  # z. B. 7 oder 8
    dv_settings: Optional[str] = None     # z. B. "BL+RPU" oder "BL+EL+RPU"
    dv_el_type: Optional[str] = None      # "FEL", "MEL" oder None

    audio_summary: str = "-"
    sub_summary: str = "-"

    # Abgeleiteter Workflow
    workflow_id: str = "none"             # "hdr10plus_to_dv81", "dv7_extract_rpu", "none"
    dv_badge: Tuple[str, str, str] = ("Kein Workflow", "#8b949e", "#161b22")
    audio_badge: Tuple[str, str, str] = ("Kopieren", "#58a6ff", "#0f1e30")
    sub_badge: Tuple[str, str, str] = ("Kopieren", "#58a6ff", "#0f1e30")

    status_text: str = "Warteschlange"
    status_color: str = "#8b949e"
    diagnosis: List[DiagnosisLine] = field(default_factory=list)


def _split_first_token(raw_val: object) -> str:
    """Nimmt bei MediaInfo-Feldern wie 'dvhe.08 / ' den ersten sauberen Teil."""
    if raw_val is None:
        return ""
    text = str(raw_val).strip()
    if not text:
        return ""
    return text.split("/")[0].strip()


def _run_mediainfo_json(file_path: Path, mediainfo_bin: str) -> dict:
    cmd = [mediainfo_bin, "--Output=JSON", str(file_path)]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return json.loads(proc.stdout)


def _build_hdr_combo(has_hdr10: bool, has_hdr10_plus: bool, has_dv: bool) -> str:
    parts: List[str] = []
    if has_hdr10:
        parts.append("HDR10")
    if has_hdr10_plus:
        parts.append("HDR10+")
    if has_dv:
        parts.append("DV")
    return " + ".join(parts) if parts else "SDR/Other"


def _parse_hdr_and_dv(
    video_track: dict,
) -> Tuple[bool, bool, bool, str, Optional[str], Optional[int], Optional[str], Optional[str]]:
    hdr_fmt = str(video_track.get("HDR_Format", "") or "")
    hdr_profile_raw = _split_first_token(video_track.get("HDR_Format_Profile", ""))
    hdr_level_raw = _split_first_token(video_track.get("HDR_Format_Level", ""))
    hdr_settings_raw = _split_first_token(video_track.get("HDR_Format_Settings", ""))
    hdr_compat = str(video_track.get("HDR_Format_Compatibility", "") or "")
    codec_prof = str(video_track.get("Codec_Profile", "") or "")
    transfer_chars = str(video_track.get("transfer_characteristics", "") or "")

    combined = (
        f"{hdr_fmt} {hdr_profile_raw} {hdr_level_raw} "
        f"{hdr_settings_raw} {hdr_compat} {codec_prof} {transfer_chars}"
    ).lower()

    has_hdr10_plus = (
        "hdr10+" in combined
        or "smpte st 2094 app 4" in combined
        or "2094" in combined
    )

    prof_match = re.search(r"\b(dvhe|dvh1|dav1)\.0?(\d+)(?:\.(\d+))?", combined)
    dv_profile: Optional[str] = None
    dv_num: Optional[int] = None

    if prof_match:
        prefix = prof_match.group(1)
        num_str = prof_match.group(2)
        lvl_str = prof_match.group(3) or (hdr_level_raw if hdr_level_raw.isdigit() else None)
        dv_num = int(num_str)
        if lvl_str:
            dv_profile = f"{prefix}.{int(num_str):02d}.{int(lvl_str):02d}"
        else:
            dv_profile = f"{prefix}.{int(num_str):02d}"
    elif hdr_profile_raw:
        dv_profile = hdr_profile_raw
        num_match = re.search(r"(?:profile\s*|p|\.)0?([45789])\b", combined)
        if num_match:
            dv_num = int(num_match.group(1))

    has_dv = (
        dv_num is not None
        or "dolby vision" in combined
        or "dvhe" in combined
        or "dvh1" in combined
    )

    # HDR10 gilt als vorhanden, wenn explizit HDR10 / PQ (SMPTE ST 2084) angegeben ist
    # oder wenn HDR10+ / DV (außer reinem DV Profile 5 ohne HDR10-Kompatibilität) vorliegt.
    explicit_hdr10 = (
        "hdr10" in combined
        or "smpte st 2084" in combined
        or "pq" in re.findall(r"\bpq\b", combined)
    )
    has_hdr10 = explicit_hdr10 or has_hdr10_plus or (has_dv and dv_num != 5)

    dv_settings = hdr_settings_raw or None

    el_type: Optional[str] = None
    if "fel" in combined or "full enhancement" in combined:
        el_type = "FEL"
    elif "mel" in combined or "minimal enhancement" in combined:
        el_type = "MEL"

    hdr_combo = _build_hdr_combo(has_hdr10, has_hdr10_plus, has_dv)
    return has_hdr10, has_hdr10_plus, has_dv, hdr_combo, dv_profile, dv_num, dv_settings, el_type


def analyze_file(file_path: Path, mediainfo_bin: Optional[str]) -> VideoItem:
    """Analysiert eine MKV/Videodatei mittels mediainfo und bestimmt den Workflow."""
    item = VideoItem(
        path=file_path,
        title=file_path.stem,
        size_bytes=file_path.stat().st_size if file_path.exists() else 0,
    )

    if not mediainfo_bin:
        item.status_text = "mediainfo fehlt"
        item.status_color = "#f85149"
        item.diagnosis.append(
            DiagnosisLine(
                "ANALYSE FEHLGESCHLAGEN",
                "#f85149",
                "→ Tool 'mediainfo' wurde nicht gefunden.",
                "#f85149",
            )
        )
        return item

    try:
        data = _run_mediainfo_json(file_path, mediainfo_bin)
    except Exception as exc:
        item.status_text = "Analysefehler"
        item.status_color = "#f85149"
        item.diagnosis.append(
            DiagnosisLine(
                "MEDIAINFO FEHLER",
                "#f85149",
                f"→ {exc}",
                "#f85149",
            )
        )
        return item

    tracks = data.get("media", {}).get("track", [])
    audio_tracks = []
    sub_tracks = []

    for track in tracks:
        t_type = track.get("@type")
        if t_type == "Video" and item.video_track_id is None:
            raw_id = track.get("ID")
            try:
                # mkvextract nutzt 0-basierte Track-IDs, MediaInfo ist 1-basiert
                item.video_track_id = int(raw_id) - 1 if raw_id is not None else 0
            except (ValueError, TypeError):
                item.video_track_id = 0

            item.video_codec = str(track.get("Format", "Unknown"))
            (
                has_hdr10,
                has_hdr10_plus,
                has_dv,
                hdr_combo,
                dv_prof,
                dv_num,
                dv_settings,
                el_type,
            ) = _parse_hdr_and_dv(track)
            item.has_hdr10 = has_hdr10
            item.has_hdr10_plus = has_hdr10_plus
            item.has_dv = has_dv
            item.hdr_combo = hdr_combo
            item.dv_profile = dv_prof
            item.dv_profile_num = dv_num
            item.dv_settings = dv_settings
            item.dv_el_type = el_type

        elif t_type == "Audio":
            fmt = track.get("Format", "Audio")
            ch = track.get("Channels", "?")
            audio_tracks.append(f"{fmt} {ch}ch")

        elif t_type == "Text":
            fmt = track.get("Format", "Sub")
            sub_tracks.append(fmt)

    item.audio_summary = ", ".join(audio_tracks[:2]) if audio_tracks else "Keine"
    if len(audio_tracks) > 2:
        item.audio_summary += f" (+{len(audio_tracks) - 2})"
    item.audio_badge = (f"{len(audio_tracks)} Spur(en) kopieren", "#3fb950", "#0e2416")

    item.sub_summary = ", ".join(sub_tracks[:2]) if sub_tracks else "Keine"
    if len(sub_tracks) > 2:
        item.sub_summary += f" (+{len(sub_tracks) - 2})"
    item.sub_badge = (f"{len(sub_tracks)} Spur(en) kopieren", "#3fb950", "#0e2416")

    _assign_workflow(item)
    return item


def _assign_workflow(item: VideoItem) -> None:
    """Weist anhand der Analyseergebnisse einen Workflow und Diagnose-Texte zu."""
    # Fall A: DV Profile 7 -> Workflow 2 (RPU als Profil 8 extrahieren)
    if item.has_dv and item.dv_profile_num == 7:
        item.workflow_id = "dv7_extract_rpu"
        el_str = item.dv_el_type or "Unbekannt"
        settings_part = f" [{item.dv_settings}]" if item.dv_settings else ""
        if item.dv_el_type == "FEL":
            item.dv_badge = (f"{item.hdr_combo} (P7 FEL → RPU P8)", "#d29922", "#291d06")
            el_hint = "FEL erkannt: Extra Enhancement Layer vorhanden (bei späterem Inject beachten)."
            el_col = "#d29922"
        elif item.dv_el_type == "MEL":
            item.dv_badge = (f"{item.hdr_combo} (P7 MEL → RPU P8)", "#3fb950", "#0e2416")
            el_hint = "MEL erkannt: saubere Konvertierung zu Profil 8.1 RPU."
            el_col = "#3fb950"
        else:
            item.dv_badge = (f"{item.hdr_combo} (P7 → RPU P8)", "#58a6ff", "#0f1e30")
            el_hint = "EL-Typ (FEL/MEL) wird beim Extrahieren mit dovi_tool geprüft."
            el_col = "#58a6ff"

        item.status_text = "Bereit (RPU)"
        item.status_color = "#3fb950"
        item.diagnosis = [
            DiagnosisLine(
                f"FORMAT: {item.hdr_combo} · DV Profile 7 [{item.dv_profile or 'dvhe.07'}]{settings_part} [EL: {el_str}]",
                "#58a6ff",
                f"→ [WORKFLOW 2] RPU als Profil 8 extrahieren & speichern · {el_hint}",
                el_col,
            ),
            DiagnosisLine(
                f"AUDIO / SUBS: {item.audio_summary} | {item.sub_summary}",
                "#58a6ff",
                "→ Bleiben unberührt (vorerst nur RPU-Export).",
                "#8b949e",
            ),
        ]

    # Fall B: HDR10 + HDR10+ (ohne DV) -> Workflow 1 (HDR10+ -> DV 8.1 ohne Transkodierung)
    elif item.has_hdr10_plus and not item.has_dv:
        item.workflow_id = "hdr10plus_to_dv81"
        item.dv_badge = (f"{item.hdr_combo} → DV 8.1", "#3fb950", "#0e2416")
        item.status_text = "Bereit (Remux)"
        item.status_color = "#3fb950"
        item.diagnosis = [
            DiagnosisLine(
                f"FORMAT: {item.hdr_combo} ({item.video_codec})",
                "#58a6ff",
                "→ [WORKFLOW 1] HDR10+ → DV 8.1 RPU injizieren (ohne Transkodierung).",
                "#3fb950",
            ),
            DiagnosisLine(
                f"AUDIO / SUBS: {item.audio_summary} | {item.sub_summary}",
                "#58a6ff",
                "→ Alle Original-Spuren & Metadaten werden per mkvmerge übernommen.",
                "#3fb950",
            ),
        ]

    # Fall C: HDR10 + HDR10+ + DV (z. B. bereits DV P8 + HDR10+)
    elif item.has_hdr10_plus and item.has_dv:
        item.workflow_id = "none"
        prof_label = item.dv_profile or f"Profile {item.dv_profile_num or '?'}"
        settings_label = f" [{item.dv_settings}]" if item.dv_settings else ""
        item.dv_badge = (f"{item.hdr_combo} (P{item.dv_profile_num or '?'})", "#58a6ff", "#0f1e30")
        item.status_text = "Bereits DV + HDR10+"
        item.status_color = "#8b949e"
        item.diagnosis = [
            DiagnosisLine(
                f"FORMAT: {item.hdr_combo} · {prof_label}{settings_label}",
                "#58a6ff",
                "→ Hat bereits Dolby Vision und HDR10+ (kein Workflow nötig).",
                "#8b949e",
            )
        ]

    # Fall D: HDR10 + DV (anderes Profil als 7, z. B. Profil 8)
    elif item.has_dv:
        item.workflow_id = "none"
        prof_label = item.dv_profile or f"Profile {item.dv_profile_num or '?'}"
        settings_label = f" [{item.dv_settings}]" if item.dv_settings else ""
        item.dv_badge = (f"{item.hdr_combo} (P{item.dv_profile_num or '?'})", "#58a6ff", "#0f1e30")
        item.status_text = "Bereits DV"
        item.status_color = "#8b949e"
        item.diagnosis = [
            DiagnosisLine(
                f"FORMAT: {item.hdr_combo} · {prof_label}{settings_label}",
                "#58a6ff",
                "→ Hat bereits Dolby Vision (kein Konvertierungs-Workflow nötig).",
                "#8b949e",
            )
        ]

    # Fall E: Nur HDR10 (ohne HDR10+ und ohne DV)
    elif item.has_hdr10:
        item.workflow_id = "none"
        item.dv_badge = ("HDR10", "#8b949e", "#161b22")
        item.status_text = "Nur HDR10"
        item.status_color = "#8b949e"
        item.diagnosis = [
            DiagnosisLine(
                f"FORMAT: HDR10 ({item.video_codec})",
                "#58a6ff",
                "→ Reines HDR10 ohne HDR10+ oder DV Profile 7 (kein Workflow nötig).",
                "#8b949e",
            )
        ]

    # Fall F: Weder HDR10 noch HDR10+ noch DV
    else:
        item.workflow_id = "none"
        item.dv_badge = (item.video_codec, "#8b949e", "#161b22")
        item.status_text = "Kein Workflow"
        item.status_color = "#8b949e"
        item.diagnosis = [
            DiagnosisLine(
                f"VIDEO: {item.video_codec}",
                "#58a6ff",
                "→ Weder HDR10/HDR10+ noch Dolby Vision Profile 7 erkannt.",
                "#8b949e",
            )
        ]


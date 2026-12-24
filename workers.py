"""QThread-Worker für asynchrone Analyse und Einzel-Workflow-Ausführung."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QThread, Signal

from analyzer import VideoItem, analyze_file
from config import AppSettings, TempSettings
from workflows import execute_workflow


class AnalyzeWorker(QThread):
    item_analyzed = Signal(object)
    finished_all = Signal()

    def __init__(self, paths: List[Path], mediainfo_bin: Optional[str]) -> None:
        super().__init__()
        self.paths = paths
        self.mediainfo_bin = mediainfo_bin

    def run(self) -> None:
        for p in self.paths:
            item = analyze_file(p, self.mediainfo_bin)
            self.item_analyzed.emit(item)
        self.finished_all.emit()


class WorkflowWorker(QThread):
    log_line = Signal(str)
    item_progress = Signal(int, str, int)   # row, status_text, percent
    item_finished = Signal(int, bool, str)  # row, ok, message
    all_finished = Signal()

    def __init__(
        self,
        jobs: List[tuple[int, VideoItem]],
        mode: str,
        params: Dict[str, object],
        tools: Dict[str, Optional[str]],
        temp_settings: TempSettings,
        app_settings: Optional[AppSettings] = None,
    ) -> None:
        super().__init__()
        self.jobs = jobs
        self.mode = mode
        self.params = params
        self.tools = tools
        self.temp_settings = temp_settings
        self.app_settings = app_settings or AppSettings()

    def run(self) -> None:
        for row, item in self.jobs:
            self.log_line.emit(f"\n=== Starte '{self.mode}' für: {item.path.name} ===")
            try:
                out_path = execute_workflow(
                    item=item,
                    mode=self.mode,
                    params=self.params,
                    tools=self.tools,
                    temp_settings=self.temp_settings,
                    log=self.log_line.emit,
                    progress=lambda txt, pct, r=row: self.item_progress.emit(r, txt, pct),
                    app_settings=self.app_settings,
                )
                self.item_finished.emit(row, True, f"Fertig → {out_path.name}")
            except Exception as exc:
                self.log_line.emit(f"FEHLER: {exc}")
                self.item_finished.emit(row, False, str(exc))
        self.all_finished.emit()
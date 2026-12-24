"""VidFlow – Controller (verbindet UI, Analyse und Pipeline-Worker)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QTableWidgetItem,
    QWidget,
)

from analyzer import VideoItem
from config import (
    REQUIRED_TOOLS,
    STEP_LABELS,
    AppSettings,
    PipelineStep,
    TempSettings,
    default_pipeline_steps,
    find_tools,
    format_bytes,
    load_app_settings,
    save_app_settings,
)
from settings_dialog import SettingsDialog
from ui_main import Ui_VidFlowWindow
from ui_theme import DARK_QSS, make_badge
from workers import AnalyzeWorker, PipelineWorker

SUPPORTED_EXTENSIONS = {".mkv", ".mp4", ".hevc", ".h265", ".m2ts", ".ts", ".mov"}


class VidFlowWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.ui = Ui_VidFlowWindow()
        self.ui.setup_ui(self)

        self.app_settings: AppSettings = load_app_settings()
        self.tools: Dict[str, Optional[str]] = find_tools()
        self.items: List[VideoItem] = []
        self._known_paths: set[Path] = set()
        self.steps: List[PipelineStep] = default_pipeline_steps()
        self._analyze_workers: List[AnalyzeWorker] = []
        self.pipeline_worker: Optional[PipelineWorker] = None

        self._connect_signals()
        self._setup_drag_and_drop()
        self._refresh_step_list()
        self._refresh_tool_status()

    def _connect_signals(self) -> None:
        u = self.ui
        u.btn_add_files.clicked.connect(self._on_add_files)
        u.btn_remove.clicked.connect(self._on_remove_selected)
        u.btn_clear.clicked.connect(self._on_clear_items)
        u.btn_settings.clicked.connect(self._on_open_settings)
        u.table.currentCellChanged.connect(self._on_table_row_changed)
        u.step_list.currentRowChanged.connect(self._on_step_selected)
        u.step_list.itemChanged.connect(self._on_step_check_changed)
        u.btn_up.clicked.connect(lambda: self._move_step(-1))
        u.btn_down.clicked.connect(lambda: self._move_step(1))
        u.cmb_preset.currentIndexChanged.connect(self._on_preset_changed)
        u.chk_use_prev.toggled.connect(self._on_use_prev_toggled)
        u.btn_run.clicked.connect(self._on_start_pipeline)

        QShortcut(
            QKeySequence(Qt.Key.Key_Delete),
            u.table,
            activated=self._on_remove_selected,
        )

    # ---- Einstellungen ----

    def _on_open_settings(self) -> None:
        dlg = SettingsDialog(self.app_settings, self)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            self.app_settings = dlg.get_settings()
            save_app_settings(self.app_settings)
            self.ui.log_view.appendPlainText("Einstellungen gespeichert.")

    # ---- Drag & Drop ----

    def _setup_drag_and_drop(self) -> None:
        self.setAcceptDrops(True)
        vp = self.ui.table.viewport()
        vp.setAcceptDrops(True)
        vp.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.ui.table.viewport():
            et = event.type()
            if et == QEvent.Type.DragEnter:
                self._handle_drag_enter(event)  # type: ignore[arg-type]
                return True
            if et == QEvent.Type.DragMove:
                event.acceptProposedAction()
                return True
            if et == QEvent.Type.DragLeave:
                self._set_drop_highlight(False)
                return True
            if et == QEvent.Type.Drop:
                self._handle_drop(event)  # type: ignore[arg-type]
                return True
        return super().eventFilter(watched, event)

    def _set_drop_highlight(self, active: bool) -> None:
        tbl = self.ui.table
        tbl.setProperty("dragActive", active)
        tbl.style().unpolish(tbl)
        tbl.style().polish(tbl)

    def _extract_dropped_paths(self, event: QDragEnterEvent | QDropEvent) -> List[Path]:
        mime = event.mimeData()
        if not mime or not mime.hasUrls():
            return []

        collected: List[Path] = []
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            p = Path(url.toLocalFile()).resolve()
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
                collected.append(p)
            elif p.is_dir():
                for child in sorted(p.rglob("*")):
                    if child.is_file() and child.suffix.lower() in SUPPORTED_EXTENSIONS:
                        collected.append(child.resolve())
        return collected

    def _handle_drag_enter(self, event: QDragEnterEvent) -> None:
        if self._extract_dropped_paths(event):
            event.acceptProposedAction()
            self._set_drop_highlight(True)
        else:
            event.ignore()

    def _handle_drop(self, event: QDropEvent) -> None:
        self._set_drop_highlight(False)
        paths = self._extract_dropped_paths(event)
        if not paths:
            event.ignore()
            return
        event.acceptProposedAction()
        self._enqueue_paths(paths)

    def _enqueue_paths(self, paths: List[Path]) -> None:
        new_paths: List[Path] = []
        skipped_duplicates = 0

        for p in paths:
            rp = p.resolve()
            if not rp.is_file():
                continue
            if rp in self._known_paths:
                skipped_duplicates += 1
                continue
            self._known_paths.add(rp)
            new_paths.append(rp)

        if skipped_duplicates:
            self.ui.log_view.appendPlainText(
                f"Hinweis: {skipped_duplicates} bereits vorhandene Datei(en) übersprungen."
            )

        if not new_paths:
            return

        worker = AnalyzeWorker(new_paths, self.tools.get("mediainfo"))
        worker.item_analyzed.connect(self._on_item_analyzed)
        worker.finished_all.connect(lambda w=worker: self._cleanup_analyze_worker(w))
        self._analyze_workers.append(worker)
        worker.start()

    def _cleanup_analyze_worker(self, worker: AnalyzeWorker) -> None:
        if worker in self._analyze_workers:
            self._analyze_workers.remove(worker)

    # ---- Diagnose-Update ----

    def _on_table_row_changed(self, current_row: int, *_: int) -> None:
        layout = self.ui.diag_layout
        while layout.count():
            child = layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if current_row < 0 or current_row >= len(self.items):
            lbl = QLabel("Datei auswählen, um MediaInfo-Diagnose und Workflow-Empfehlung zu sehen.")
            lbl.setStyleSheet("color: #8b949e;")
            layout.addWidget(lbl)
            return

        item = self.items[current_row]
        if not item.diagnosis:
            lbl = QLabel(f"{item.path.name} – Keine Diagnose-Details vorhanden.")
            lbl.setStyleSheet("color: #8b949e;")
            layout.addWidget(lbl)
            return

        for line in item.diagnosis:
            row_w = QWidget()
            rl = QHBoxLayout(row_w)
            rl.setContentsMargins(0, 0, 0, 0)
            left = QLabel(line.left_text)
            left.setStyleSheet(f"color: {line.left_color}; font-weight: 600;")
            right = QLabel(line.right_text)
            right.setStyleSheet(f"color: {line.right_color};")
            rl.addWidget(left)
            rl.addSpacing(12)
            rl.addWidget(right, 1)
            layout.addWidget(row_w)

    # ---- Hilfsmethoden & Synchronisation ----

    def _refresh_tool_status(self) -> None:
        total = len(REQUIRED_TOOLS)
        present_lines: List[str] = []
        missing_lines: List[str] = []
        ok_count = 0

        for name in REQUIRED_TOOLS:
            path = self.tools.get(name)
            if path:
                ok_count += 1
                present_lines.append(f"  ✓ {name} ({path})")
            else:
                missing_lines.append(f"  ✗ {name} (nicht gefunden)")

        all_ok = total > 0 and ok_count == total
        lbl = self.ui.lbl_tools
        lbl.setText(f"Tools: {ok_count}/{total}")
        lbl.setProperty("allOk", all_ok)
        lbl.style().unpolish(lbl)
        lbl.style().polish(lbl)

        tooltip_parts = ["CLI-Helper / Tools:"]
        if present_lines:
            tooltip_parts.append("Vorhanden:")
            tooltip_parts.extend(present_lines)
        if missing_lines:
            tooltip_parts.append("Fehlend:")
            tooltip_parts.extend(missing_lines)
        lbl.setToolTip("\n".join(tooltip_parts))

    def _refresh_step_list(self) -> None:
        sl = self.ui.step_list
        sl.blockSignals(True)
        sl.clear()
        for step in self.steps:
            it = QListWidgetItem(STEP_LABELS[step.step_id])
            it.setFlags(
                it.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsEnabled
            )
            it.setCheckState(Qt.CheckState.Checked if step.enabled else Qt.CheckState.Unchecked)
            sl.addItem(it)
        sl.blockSignals(False)
        if self.steps:
            sl.setCurrentRow(0)

    def _save_current_panel_to_step(self, step: PipelineStep) -> None:
        u = self.ui
        step.use_previous_output = u.chk_use_prev.isChecked()
        if step.step_id == "extract_metadata":
            mode_map = {0: "none", 1: "2", 2: "3"}
            step.params.update({
                "extract_dv": u.ext_dv.isChecked(),
                "extract_hdr10plus": u.ext_h10p.isChecked(),
                "dv_convert_mode": mode_map.get(u.ext_dv_mode.currentIndex(), "none"),
                "crop_enabled": u.ext_crop_en.isChecked(),
                "crop_value": u.ext_crop_val.text().strip(),
                "output_dir": u.ext_out_dir.text().strip(),
            })
        elif step.step_id == "nvenc_encode":
            step.params.update({
                "output_suffix": u.nv_suffix.text().strip(),
                "extra_args": u.nv_extra.text().strip(),
                "pass_dv_rpu": u.nv_pass_dv.isChecked(),
                "pass_hdr10plus": u.nv_pass_h10p.isChecked(),
            })
        elif step.step_id == "inject_metadata":
            step.params.update({
                "inject_dv": u.inj_dv.isChecked(),
                "inject_hdr10plus": u.inj_h10p.isChecked(),
                "rpu_path": u.inj_rpu_path.text().strip(),
                "hdr10plus_json_path": u.inj_json_path.text().strip(),
                "target_video_path": u.inj_target_path.text().strip(),
                "remux_to_mkv": u.inj_remux.isChecked(),
            })
        elif step.step_id == "hdr10plus_to_dv_existing":
            step.params.update({
                "target_existing_file": u.h10p_target.text().strip(),
                "create_backup": u.h10p_backup.isChecked(),
            })

    def _on_step_selected(self, row: int) -> None:
        if row < 0 or row >= len(self.steps):
            return
        step = self.steps[row]
        self.ui.chk_use_prev.blockSignals(True)
        self.ui.chk_use_prev.setChecked(step.use_previous_output)
        self.ui.chk_use_prev.blockSignals(False)

        index_map = {
            "extract_metadata": 0,
            "nvenc_encode": 1,
            "inject_metadata": 2,
            "hdr10plus_to_dv_existing": 3,
        }
        self.ui.options_stack.setCurrentIndex(index_map[step.step_id])

    def _on_step_check_changed(self, item: QListWidgetItem) -> None:
        row = self.ui.step_list.row(item)
        if 0 <= row < len(self.steps):
            self.steps[row].enabled = item.checkState() == Qt.CheckState.Checked

    def _on_use_prev_toggled(self, checked: bool) -> None:
        row = self.ui.step_list.currentRow()
        if 0 <= row < len(self.steps):
            self.steps[row].use_previous_output = checked

    def _move_step(self, delta: int) -> None:
        row = self.ui.step_list.currentRow()
        new_row = row + delta
        if row < 0 or new_row < 0 or new_row >= len(self.steps):
            return
        self.steps[row], self.steps[new_row] = self.steps[new_row], self.steps[row]
        self._refresh_step_list()
        self.ui.step_list.setCurrentRow(new_row)

    def _on_preset_changed(self, idx: int) -> None:
        if idx == 0:
            return
        active_map = {
            1: {"extract_metadata"},
            2: {"nvenc_encode"},
            3: {"inject_metadata"},
            4: {"hdr10plus_to_dv_existing"},
            5: {"extract_metadata", "nvenc_encode", "inject_metadata"},
        }
        wanted = active_map.get(idx, set())
        for s in self.steps:
            s.enabled = s.step_id in wanted
        self._refresh_step_list()

    def _on_add_files(self) -> None:
        start_dir = self.app_settings.default_input_dir
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Videodateien auswählen",
            start_dir,
            "Video (*.mkv *.mp4 *.hevc *.h265 *.m2ts *.ts *.mov);;Alle Dateien (*.*)",
        )
        if files:
            self._enqueue_paths([Path(f) for f in files])

    def _on_item_analyzed(self, item: VideoItem) -> None:
        self.items.append(item)
        tbl = self.ui.table
        row = tbl.rowCount()
        tbl.insertRow(row)

        chk = QTableWidgetItem()
        chk.setFlags(chk.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        chk.setCheckState(Qt.CheckState.Checked if item.checked else Qt.CheckState.Unchecked)
        tbl.setItem(row, 0, chk)
        tbl.setItem(row, 1, QTableWidgetItem(item.path.name))
        tbl.setItem(row, 2, QTableWidgetItem(format_bytes(item.size_bytes)))

        badge_txt, badge_fg, badge_bg = item.dv_badge
        tbl.setCellWidget(row, 3, make_badge(badge_txt, badge_fg, badge_bg))

        status_item = QTableWidgetItem(item.status_text)
        status_item.setForeground(QColor(item.status_color))
        tbl.setItem(row, 4, status_item)
        tbl.setRowHeight(row, 34)

        if row == 0:
            tbl.selectRow(0)

    def _on_remove_selected(self) -> None:
        rows = sorted({idx.row() for idx in self.ui.table.selectedIndexes()}, reverse=True)
        for r in rows:
            if 0 <= r < len(self.items):
                removed = self.items.pop(r)
                self._known_paths.discard(removed.path.resolve())
                self.ui.table.removeRow(r)
        self._on_table_row_changed(self.ui.table.currentRow())

    def _on_clear_items(self) -> None:
        self.items.clear()
        self._known_paths.clear()
        self.ui.table.setRowCount(0)
        self._on_table_row_changed(-1)

    def _on_start_pipeline(self) -> None:
        cur_row = self.ui.step_list.currentRow()
        if 0 <= cur_row < len(self.steps):
            self._save_current_panel_to_step(self.steps[cur_row])

        if not any(s.enabled for s in self.steps):
            QMessageBox.warning(
                self,
                "Kein Workflow aktiv",
                "Bitte mindestens einen Baustein in der Pipeline aktivieren.",
            )
            return

        jobs: List[tuple[int, VideoItem]] = []
        for row, item in enumerate(self.items):
            cell = self.ui.table.item(row, 0)
            if cell and cell.checkState() == Qt.CheckState.Checked:
                jobs.append((row, item))

        if not jobs:
            QMessageBox.warning(
                self,
                "Keine Dateien",
                "Bitte mindestens eine Datei hinzufügen und anhaken.",
            )
            return

        temp_settings = TempSettings(
            mode="tmp_dir" if self.ui.cmb_temp_mode.currentIndex() == 1 else "source_subdir",
            keep_temp_on_error=self.ui.chk_keep_temp_err.isChecked(),
        )

        self.ui.btn_run.setEnabled(False)
        self.ui.progress.setValue(0)
        self.pipeline_worker = PipelineWorker(
            jobs,
            self.steps,
            self.tools,
            temp_settings,
            self.app_settings,
        )
        self.pipeline_worker.log_line.connect(self.ui.log_view.appendPlainText)
        self.pipeline_worker.item_progress.connect(self._on_item_progress)
        self.pipeline_worker.item_finished.connect(self._on_item_finished)
        self.pipeline_worker.all_finished.connect(lambda: self.ui.btn_run.setEnabled(True))
        self.pipeline_worker.start()

    def _on_item_progress(self, row: int, text: str, pct: int) -> None:
        self.ui.progress.setValue(pct)
        if 0 <= row < self.ui.table.rowCount():
            self.ui.table.item(row, 4).setText(text)

    def _on_item_finished(self, row: int, ok: bool, msg: str) -> None:
        if 0 <= row < self.ui.table.rowCount():
            it = self.ui.table.item(row, 4)
            it.setText("Fertig" if ok else "Fehler")
            it.setForeground(QColor("#3fb950" if ok else "#f85149"))
            it.setToolTip(msg)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyleSheet(DARK_QSS)
    win = VidFlowWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
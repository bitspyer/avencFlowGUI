"""Subfenster für globale VidFlow-Einstellungen."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from config import AppSettings


class SettingsDialog(QDialog):
    """Dialog für Default-Verzeichnisse und das NVEncC-Option-File."""

    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("VidFlow – Einstellungen")
        self.resize(620, 230)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.edt_input_dir = QLineEdit(settings.default_input_dir)
        self.edt_input_dir.setPlaceholderText("Leer = System-/letztes Verzeichnis")
        form.addRow(
            "Default Input-Verzeichnis:",
            self._dir_row(self.edt_input_dir, "Input-Ordner wählen"),
        )

        self.edt_output_dir = QLineEdit(settings.default_output_dir)
        self.edt_output_dir.setPlaceholderText("Leer = neben Quelldatei")
        form.addRow(
            "Default Output-Verzeichnis:",
            self._dir_row(self.edt_output_dir, "Output-Ordner wählen"),
        )

        self.edt_nvencc_opts = QLineEdit(settings.nvencc_options_file)
        self.edt_nvencc_opts.setPlaceholderText(
            "Pfad zur NVEncC Option-Datei (z. B. nvencc_hevc.txt)"
        )
        form.addRow(
            "NVEncC Option File:",
            self._file_row(self.edt_nvencc_opts, "NVEncC Option File wählen"),
        )

        layout.addLayout(form)

        hint = QLabel(
            "Codec, Preset und QVBR werden im NVEncC-Workflow nicht mehr separat gesetzt, "
            "sondern über das Option File (und ggf. Extra-Args) gesteuert."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #8b949e; font-size: 12px;")
        layout.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _dir_row(self, line_edit: QLineEdit, caption: str) -> QHBoxLayout:
        row = QHBoxLayout()
        btn = QPushButton("Durchsuchen…")
        btn.clicked.connect(lambda: self._pick_dir(line_edit, caption))
        row.addWidget(line_edit, 1)
        row.addWidget(btn)
        return row

    def _file_row(self, line_edit: QLineEdit, caption: str) -> QHBoxLayout:
        row = QHBoxLayout()
        btn = QPushButton("Datei wählen…")
        btn.clicked.connect(lambda: self._pick_file(line_edit, caption))
        row.addWidget(line_edit, 1)
        row.addWidget(btn)
        return row

    def _pick_dir(self, line_edit: QLineEdit, caption: str) -> None:
        start = line_edit.text().strip() or str(Path.home())
        selected = QFileDialog.getExistingDirectory(self, caption, start)
        if selected:
            line_edit.setText(selected)

    def _pick_file(self, line_edit: QLineEdit, caption: str) -> None:
        start = line_edit.text().strip() or str(Path.home())
        selected, _ = QFileDialog.getOpenFileName(
            self,
            caption,
            start,
            "Option Files (*.txt *.cfg *.conf *.ini *.opt);;Alle Dateien (*.*)",
        )
        if selected:
            line_edit.setText(selected)

    def get_settings(self) -> AppSettings:
        return AppSettings(
            default_input_dir=self.edt_input_dir.text().strip(),
            default_output_dir=self.edt_output_dir.text().strip(),
            nvencc_options_file=self.edt_nvencc_opts.text().strip(),
        )
        
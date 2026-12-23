"""Reine UI-Definition (View) für VidFlow – getrennt von Logik und Workern."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)


class Ui_VidFlowWindow:
    """Baut das komplette VidFlow-Layout inklusive Pipeline-Builder und Diagnose-Karte auf."""

    def setup_ui(self, win: QMainWindow) -> None:
        win.setWindowTitle("VidFlow – Modulare HDR10 / HDR10+ / Dolby Vision Pipeline")
        win.resize(1320, 860)

        root = QWidget()
        win.setCentralWidget(root)
        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)

        # Header-Leiste
        header = QFrame()
        header.setObjectName("HeaderBar")
        top_bar = QHBoxLayout(header)
        top_bar.setContentsMargins(14, 10, 14, 10)

        title_lbl = QLabel("VidFlow")
        title_lbl.setObjectName("AppTitle")
        sub_lbl = QLabel("HDR10 · HDR10+ · Dolby Vision Pipeline")
        sub_lbl.setStyleSheet("color: #8b949e; margin-left: 6px;")

        self.btn_add_files = QPushButton("+ Dateien hinzufügen…")
        self.btn_clear = QPushButton("Liste leeren")
        self.btn_remove = QPushButton("Auswahl entfernen")

        self.lbl_tools = QLabel()
        self.lbl_tools.setObjectName("ToolPill")

        top_bar.addWidget(title_lbl)
        top_bar.addWidget(sub_lbl)
        top_bar.addSpacing(20)
        top_bar.addWidget(self.btn_add_files)
        top_bar.addWidget(self.btn_remove)
        top_bar.addWidget(self.btn_clear)
        top_bar.addStretch()
        top_bar.addWidget(self.lbl_tools)
        main_layout.addWidget(header)

        # Haupt-Splitter
        vsplit = QSplitter(Qt.Orientation.Vertical)
        main_layout.addWidget(vsplit, 1)

        # Obere Sektion: Tabelle + Diagnose-Karte
        top_widget = QWidget()
        top_layout = QVBoxLayout(top_widget)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(8)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Aktiv", "Datei", "Größe", "HDR / DV Format", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setAcceptDrops(True)
        self.table.setDragDropMode(QTableWidget.DragDropMode.DropOnly)
        self.table.setDropIndicatorShown(True)
        top_layout.addWidget(self.table, 1)

        self.diag_card = QFrame()
        self.diag_card.setObjectName("DiagnosisCard")
        self.diag_layout = QVBoxLayout(self.diag_card)
        self.diag_layout.setContentsMargins(10, 8, 10, 8)
        self.diag_layout.setSpacing(4)
        self.diag_placeholder = QLabel(
            "Datei auswählen, um MediaInfo-Diagnose und Workflow-Empfehlung zu sehen."
        )
        self.diag_placeholder.setStyleSheet("color: #8b949e;")
        self.diag_layout.addWidget(self.diag_placeholder)
        top_layout.addWidget(self.diag_card)

        vsplit.addWidget(top_widget)

        # Unterer Bereich: links Pipeline-Kette, rechts Optionen & Temp
        bottom_split = QSplitter(Qt.Orientation.Horizontal)
        vsplit.addWidget(bottom_split)

        pipe_box = QGroupBox("Workflow-Pipeline (einzeln oder verbunden)")
        pipe_layout = QVBoxLayout(pipe_box)

        self.step_list = QListWidget()
        pipe_layout.addWidget(self.step_list)

        order_row = QHBoxLayout()
        self.btn_up = QPushButton("↑ Hoch")
        self.btn_down = QPushButton("↓ Runter")
        order_row.addWidget(self.btn_up)
        order_row.addWidget(self.btn_down)
        pipe_layout.addLayout(order_row)

        self.cmb_preset = QComboBox()
        self.cmb_preset.addItems([
            "Preset wählen…",
            "Nur Extrahieren (DV / HDR10+)",
            "Nur NVEncC-Transcode",
            "Nur Injizieren (DV / HDR10+)",
            "HDR10+ → DV in bestehende Datei",
            "Kette: Extract → NVEncC → Inject",
        ])
        pipe_layout.addWidget(self.cmb_preset)

        bottom_split.addWidget(pipe_box)

        # Rechte Seite: Optionen
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(6, 0, 0, 0)

        self.chk_use_prev = QCheckBox(
            "Ausgabe des vorherigen Schritts als Input nutzen (Chain-Modus)"
        )
        right_layout.addWidget(self.chk_use_prev)

        self.options_stack = QStackedWidget()
        self._build_extract_panel()
        self._build_nvenc_panel()
        self._build_inject_panel()
        self._build_h10p_existing_panel()
        right_layout.addWidget(self.options_stack)

        temp_box = QGroupBox("TEMP-Dateien & Speicherplatzprüfung")
        temp_form = QHBoxLayout(temp_box)
        self.cmb_temp_mode = QComboBox()
        self.cmb_temp_mode.addItems(["Unterordner bei Quelldatei", "/tmp/vidflow_work"])
        self.chk_keep_temp_err = QCheckBox("Temp bei Fehler behalten")
        self.chk_keep_temp_err.setChecked(True)
        temp_form.addWidget(QLabel("Speicherort:"))
        temp_form.addWidget(self.cmb_temp_mode)
        temp_form.addWidget(self.chk_keep_temp_err)
        temp_form.addStretch()
        right_layout.addWidget(temp_box)

        run_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.btn_run = QPushButton("▶ Pipeline starten")
        self.btn_run.setObjectName("PrimaryBtn")
        self.btn_run.setMinimumHeight(36)
        run_row.addWidget(self.progress, 1)
        run_row.addWidget(self.btn_run)
        right_layout.addLayout(run_row)

        bottom_split.addWidget(right_panel)
        bottom_split.setSizes([380, 900])

        # Log-Fenster
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(1500)
        self.log_view.setPlaceholderText("Protokoll / CLI-Ausgaben erscheinen hier …")
        vsplit.addWidget(self.log_view)
        vsplit.setSizes([310, 340, 170])

    def _build_extract_panel(self) -> None:
        box = QGroupBox("Optionen: Metadaten extrahieren")
        form = QFormLayout(box)
        self.ext_dv = QCheckBox("Dolby Vision RPU extrahieren")
        self.ext_dv.setChecked(True)
        self.ext_h10p = QCheckBox("HDR10+ JSON extrahieren")
        self.ext_dv_mode = QComboBox()
        self.ext_dv_mode.addItems(["Profil nicht ändern (none)", "P7 → P8.1 (-m 2)", "P7 → P8.4 (-m 3)"])
        self.ext_dv_mode.setCurrentIndex(1)
        self.ext_crop_en = QCheckBox("Crop aktivieren (--crop)")
        self.ext_crop_val = QLineEdit("0")
        self.ext_crop_val.setPlaceholderText("z. B. 0 oder top:bottom:left:right")
        self.ext_out_dir = QLineEdit()
        self.ext_out_dir.setPlaceholderText("Leer = neben Quelldatei")
        form.addRow(self.ext_dv)
        form.addRow(self.ext_h10p)
        form.addRow("DV-Profilwandlung:", self.ext_dv_mode)
        form.addRow(self.ext_crop_en, self.ext_crop_val)
        form.addRow("Zielordner:", self.ext_out_dir)
        self.options_stack.addWidget(box)

    def _build_nvenc_panel(self) -> None:
        box = QGroupBox("Optionen: NVEncC Transcode")
        form = QFormLayout(box)
        self.nv_codec = QComboBox()
        self.nv_codec.addItems(["hevc", "av1"])
        self.nv_preset = QComboBox()
        self.nv_preset.addItems(["hq", "quality", "default", "performance"])
        self.nv_qvbr = QLineEdit("20")
        self.nv_suffix = QLineEdit("_nvenc")
        self.nv_extra = QLineEdit()
        self.nv_extra.setPlaceholderText("Optionale Zusatz-Flags für NVEncC")
        self.nv_pass_dv = QCheckBox("Vorherige DV-RPU aus Pipeline übergeben")
        self.nv_pass_dv.setChecked(True)
        self.nv_pass_h10p = QCheckBox("Vorheriges HDR10+ JSON aus Pipeline übergeben")
        self.nv_pass_h10p.setChecked(True)
        form.addRow("Codec:", self.nv_codec)
        form.addRow("Preset:", self.nv_preset)
        form.addRow("QVBR:", self.nv_qvbr)
        form.addRow("Ausgabe-Suffix:", self.nv_suffix)
        form.addRow("Extra-Args:", self.nv_extra)
        form.addRow(self.nv_pass_dv)
        form.addRow(self.nv_pass_h10p)
        self.options_stack.addWidget(box)

    def _build_inject_panel(self) -> None:
        box = QGroupBox("Optionen: Metadaten injizieren")
        form = QFormLayout(box)
        self.inj_dv = QCheckBox("DV-RPU injizieren")
        self.inj_dv.setChecked(True)
        self.inj_h10p = QCheckBox("HDR10+ JSON injizieren")
        self.inj_rpu_path = QLineEdit()
        self.inj_rpu_path.setPlaceholderText("Leer = RPU aus vorherigem Schritt nutzen")
        self.inj_json_path = QLineEdit()
        self.inj_json_path.setPlaceholderText("Leer = JSON aus vorherigem Schritt nutzen")
        self.inj_target_path = QLineEdit()
        self.inj_target_path.setPlaceholderText("Leer = Quelldatei bzw. vorherige Ausgabe")
        self.inj_remux = QCheckBox("Direkt in MKV mit Original-Spuren muxen")
        self.inj_remux.setChecked(True)
        form.addRow(self.inj_dv)
        form.addRow(self.inj_h10p)
        form.addRow("RPU-Datei (.bin):", self.inj_rpu_path)
        form.addRow("HDR10+ JSON:", self.inj_json_path)
        form.addRow("Ziel-Video (optional):", self.inj_target_path)
        form.addRow(self.inj_remux)
        self.options_stack.addWidget(box)

    def _build_h10p_existing_panel(self) -> None:
        box = QGroupBox("Optionen: HDR10+ → DV in bestehende Datei")
        form = QFormLayout(box)
        self.h10p_target = QLineEdit()
        self.h10p_target.setPlaceholderText("Leer = aktuelle Datei in der Warteschlange")
        self.h10p_backup = QCheckBox("Sicherheitskopie (.bak) vor Überschreiben anlegen")
        self.h10p_backup.setChecked(True)
        form.addRow("Bestehende Zieldatei:", self.h10p_target)
        form.addRow(self.h10p_backup)
        self.options_stack.addWidget(box)


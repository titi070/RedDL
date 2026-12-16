"""Fenêtres : choix du format (mode manuel) et paramètres."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QSpinBox, QVBoxLayout)

from .config import (AUDIO_BITRATES, AUDIO_FORMATS, AUDIO_QUALITIES, BROWSERS, LOSSLESS_AUDIO, VIDEO_FORMATS,
                     VIDEO_QUALITIES, Settings)
from .engine import video_choices
from .util import fmt_duration, fmt_size
from .widgets import ThumbCache, rounded_thumb

HEIGHT_NAMES = {4320: "8K", 2160: "4K", 1440: "2K", 1080: "Full HD", 720: "HD"}


def _folder_row(parent, initial: str):
    row = QHBoxLayout()
    edit = QLineEdit(initial)
    browse = QPushButton("Parcourir…")

    def pick():
        d = QFileDialog.getExistingDirectory(parent, "Dossier de destination", edit.text())
        if d:
            edit.setText(d.replace("/", "\\"))

    browse.clicked.connect(pick)
    row.addWidget(edit, 1)
    row.addWidget(browse)
    return row, edit


class DownloadDialog(QDialog):
    """Affichée quand le mode intelligent est désactivé : choix précis pour un lien."""

    def __init__(self, info: dict, settings: Settings, thumbs: ThumbCache, item_id: str, parent=None):
        super().__init__(parent)
        self.info, self.settings = info, settings
        self.is_playlist = info["type"] == "playlist"
        self.duration = info.get("duration") or 0
        self.setWindowTitle("Télécharger")
        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        root.setSpacing(14)

        # -- en-tête
        head = QHBoxLayout()
        head.setSpacing(14)
        self.thumb = QLabel()
        self.thumb.setFixedSize(160, 90)
        self._item_id = item_id
        pm = thumbs.get(item_id, info.get("thumbnail", ""))
        self._set_thumb(pm)
        thumbs.loaded.connect(self._on_thumb)
        head.addWidget(self.thumb)
        txt = QVBoxLayout()
        title = QLabel(info.get("title") or "")
        title.setWordWrap(True)
        title.setStyleSheet("font-size: 15px; font-weight: 600;")
        if self.is_playlist:
            sub = f"Playlist · {len(info['entries'])} éléments"
        else:
            sub = " · ".join(x for x in (info.get("uploader"), fmt_duration(self.duration)) if x)
        subl = QLabel(sub)
        subl.setObjectName("muted")
        txt.addWidget(title)
        txt.addWidget(subl)
        txt.addStretch()
        head.addLayout(txt, 1)
        root.addLayout(head)

        # -- vidéo / audio
        kind_row = QHBoxLayout()
        self.kind_group = QButtonGroup(self)
        for key, lbl in (("video", "Vidéo"), ("audio", "Audio seulement")):
            b = QPushButton(lbl)
            b.setCheckable(True)
            b.setProperty("kind", key)
            self.kind_group.addButton(b)
            kind_row.addWidget(b)
            if key == settings.mode:
                b.setChecked(True)
        kind_row.addStretch()
        self.format_combo = QComboBox()
        self.format_combo.setMinimumWidth(110)
        kind_row.addWidget(QLabel("Format"))
        kind_row.addWidget(self.format_combo)
        root.addLayout(kind_row)

        self.quality_list = QListWidget()
        self.quality_list.setMinimumHeight(150)
        root.addWidget(self.quality_list)

        # -- éléments de la playlist
        self.entry_list = None
        if self.is_playlist:
            box = QGroupBox("Éléments à télécharger")
            bl = QVBoxLayout(box)
            self.check_all = QCheckBox("Tout sélectionner")
            self.check_all.setChecked(True)
            self.entry_list = QListWidget()
            self.entry_list.setMinimumHeight(160)
            for i, e in enumerate(info["entries"], 1):
                it = QListWidgetItem(f"{i:>3}.  {e['title'] or e['url']}   {fmt_duration(e['duration'])}")
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked)
                self.entry_list.addItem(it)
            self.check_all.toggled.connect(self._toggle_all)
            self.entry_list.itemChanged.connect(self._update_ok)
            bl.addWidget(self.check_all)
            bl.addWidget(self.entry_list)
            root.addWidget(box)

        frow, self.folder_edit = _folder_row(self, settings.output_dir)
        flabel = QLabel("Enregistrer dans")
        flabel.setObjectName("muted")
        root.addWidget(flabel)
        root.addLayout(frow)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton("Télécharger")
        self.ok.setObjectName("accentButton")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(self.ok)
        root.addLayout(btns)

        self.kind_group.buttonToggled.connect(lambda *_: self._refresh())
        self.format_combo.currentIndexChanged.connect(lambda *_: self._refresh_quality())
        self._refresh()

    # ------------------------------------------------------------------
    def _set_thumb(self, pm):
        self.thumb.setPixmap(rounded_thumb(pm, self.kind() if hasattr(self, "kind_group") else "video", 160, 90))

    def _on_thumb(self, item_id, pm):
        if item_id == self._item_id:
            self._set_thumb(pm)

    def kind(self) -> str:
        b = self.kind_group.checkedButton()
        return b.property("kind") if b else "video"

    def _refresh(self):
        kind = self.kind()
        self.format_combo.blockSignals(True)
        self.format_combo.clear()
        fmts = VIDEO_FORMATS if kind == "video" else AUDIO_FORMATS
        for f in fmts:
            self.format_combo.addItem(f.upper(), f)
        cur = self.settings.video_format if kind == "video" else self.settings.audio_format
        self.format_combo.setCurrentIndex(max(0, fmts.index(cur) if cur in fmts else 0))
        self.format_combo.blockSignals(False)
        self._refresh_quality()

    def _refresh_quality(self):
        kind, fmt = self.kind(), self.format_combo.currentData()
        ql = self.quality_list
        ql.clear()
        options: list[tuple[str, str]] = []
        if kind == "video":
            if self.is_playlist or not self.info.get("formats"):
                options = list(VIDEO_QUALITIES)
            else:
                options.append(("best", "Meilleure qualité disponible"))
                for h, size in video_choices(self.info["formats"], self.duration):
                    name = f"{h}p" + (f"  ({HEIGHT_NAMES[h]})" if h in HEIGHT_NAMES else "")
                    options.append((str(h), name + (f"   ≈ {fmt_size(size)}" if size else "")))
            wanted = self.settings.video_quality
        else:
            if fmt in LOSSLESS_AUDIO:
                options = [("best", "Sans perte (taille importante)")]
            else:
                for key, lbl in AUDIO_QUALITIES:
                    br = {"best": 245}.get(key) or int(AUDIO_BITRATES[key])
                    size = br * 125 * self.duration if self.duration else 0
                    options.append((key, lbl + (f"   ≈ {fmt_size(size)}" if size else "")))
            wanted = self.settings.audio_quality
        sel = 0
        for i, (key, lbl) in enumerate(options):
            it = QListWidgetItem(lbl)
            it.setData(Qt.UserRole, key)
            ql.addItem(it)
            if key == wanted:
                sel = i
        if kind == "video" and wanted not in [k for k, _ in options] and wanted.isdigit():
            # hauteur demandée absente : on prend la plus proche en dessous
            heights = [(i, int(k)) for i, (k, _) in enumerate(options) if k.isdigit()]
            below = [i for i, h in heights if h <= int(wanted)]
            sel = below[0] if below else (heights[-1][0] if heights else 0)
        ql.setCurrentRow(sel)

    def _toggle_all(self, on):
        for i in range(self.entry_list.count()):
            self.entry_list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _update_ok(self, *_):
        self.ok.setEnabled(bool(self.selected_entries()))

    def selected_entries(self):
        if not self.entry_list:
            return None
        return [i for i in range(self.entry_list.count())
                if self.entry_list.item(i).checkState() == Qt.Checked]

    def choice(self) -> dict:
        it = self.quality_list.currentItem()
        return {
            "kind": self.kind(),
            "fmt": self.format_combo.currentData(),
            "quality": it.data(Qt.UserRole) if it else "best",
            "output_dir": self.folder_edit.text().strip() or self.settings.output_dir,
            "selected": self.selected_entries(),
        }


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Paramètres")
        self.setMinimumWidth(580)
        root = QVBoxLayout(self)

        g1 = QGroupBox("Téléchargements")
        f1 = QFormLayout(g1)
        self.parallel = QSpinBox()
        self.parallel.setRange(1, 10)
        self.parallel.setValue(settings.max_parallel)
        f1.addRow("Téléchargements simultanés", self.parallel)
        self.subfolder = QCheckBox("Créer un sous-dossier pour chaque playlist")
        self.subfolder.setChecked(settings.playlist_subfolder)
        f1.addRow("", self.subfolder)
        self.template = QLineEdit(settings.filename_template)
        self.template.setToolTip("Modèle yt-dlp. Exemples : %(title)s.%(ext)s  ·  %(uploader)s - %(title)s.%(ext)s")
        f1.addRow("Nom des fichiers", self.template)
        root.addWidget(g1)

        g2 = QGroupBox("Fichiers")
        f2 = QFormLayout(g2)
        self.meta = QCheckBox("Écrire les métadonnées (titre, artiste, chapitres)")
        self.meta.setChecked(settings.embed_metadata)
        self.thumb = QCheckBox("Intégrer la miniature comme pochette")
        self.thumb.setChecked(settings.embed_thumbnail)
        f2.addRow(self.meta)
        f2.addRow(self.thumb)
        root.addWidget(g2)

        g3 = QGroupBox("Compte et accès")
        f3 = QFormLayout(g3)
        self.browser = QComboBox()
        for key, lbl in BROWSERS:
            self.browser.addItem(lbl, key)
        self.browser.setCurrentIndex(max(0, self.browser.findData(settings.cookies_browser)))
        f3.addRow("Cookies du navigateur", self.browser)
        note = QLabel("Utilise votre session de ce navigateur pour les contenus auxquels votre compte a accès "
                      "(vidéos privées partagées avec vous, contenus membres, limite d'âge). "
                      "Firefox est le plus fiable ; pour Chrome/Edge, fermez le navigateur avant de télécharger.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        f3.addRow(note)
        root.addWidget(g3)

        g4 = QGroupBox("Outils")
        f4 = QFormLayout(g4)
        frow, self.ffmpeg = _folder_row(self, settings.ffmpeg_path)
        self.ffmpeg.setPlaceholderText(f"Automatique ({settings.ffmpeg_location() or 'introuvable'})")
        f4.addRow("Dossier de ffmpeg", frow)
        from . import updater
        eng = QHBoxLayout()
        self.engine_label = QLabel(f"yt-dlp {updater.current_version()}")
        self.engine_label.setWordWrap(True)
        self.update_btn = QPushButton("Rechercher une mise à jour")
        self.update_btn.setToolTip("Les sites changent souvent : mettez à jour le moteur si des téléchargements échouent.")
        self.update_btn.clicked.connect(self._update_engine)
        eng.addWidget(self.engine_label, 1)
        eng.addWidget(self.update_btn)
        f4.addRow("Moteur", eng)
        self.auto_update = QCheckBox("Mettre à jour le moteur automatiquement (une fois par jour)")
        self.auto_update.setChecked(settings.auto_update_engine)
        f4.addRow("", self.auto_update)
        root.addWidget(g4)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Enregistrer")
        ok.setObjectName("accentButton")
        ok.clicked.connect(self._save)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        root.addLayout(btns)
        self._proc = None

    def _update_engine(self):
        from .engine import UpdateWorker
        self.update_btn.setEnabled(False)
        self.engine_label.setText("Recherche d'une mise à jour…")
        self._proc = UpdateWorker(self)
        self._proc.result.connect(self._update_done)
        self._proc.start()

    def _update_done(self, _ready, message):
        self.engine_label.setText(message)
        self.update_btn.setEnabled(True)

    def reject(self):
        if self._proc is not None and self._proc.isRunning():
            self._proc.wait(30000)
        super().reject()

    def _save(self):
        s = self.settings
        s.max_parallel = self.parallel.value()
        s.playlist_subfolder = self.subfolder.isChecked()
        s.filename_template = self.template.text().strip() or "%(title)s.%(ext)s"
        s.embed_metadata = self.meta.isChecked()
        s.embed_thumbnail = self.thumb.isChecked()
        s.cookies_browser = self.browser.currentData()
        s.ffmpeg_path = self.ffmpeg.text().strip()
        s.auto_update_engine = self.auto_update.isChecked()
        s.save()
        if self._proc is not None and self._proc.isRunning():
            self._proc.wait(30000)
        self.accept()

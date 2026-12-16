"""Fenêtre principale de RedDL."""
from __future__ import annotations

import dataclasses
import os
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yt_dlp
from PySide6.QtCore import QByteArray, QEvent, QFile, QSize, Qt, QTimer, QUrl, Slot
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QProgressDialog, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from . import APP_NAME, GITHUB_REPO, __version__, style
from .config import (AUDIO_FORMATS, AUDIO_QUALITIES, LOSSLESS_AUDIO, VIDEO_FORMATS, VIDEO_QUALITIES, Item,
                     Settings, load_history, save_history)
from .dialogs import DownloadDialog, SettingsDialog
from .engine import AnalyzeWorker, DownloadWorker
from .style import G
from .util import extract_urls, fmt_speed, safe_folder_name
from .widgets import ACTIVE, DownloadRow, GlyphButton, Selector, ThumbCache, ToggleSwitch, glyph_icon

TABS = [("all", "Tous"), ("video", "Vidéo"), ("audio", "Audio"), ("playlist", "Playlists"),
        ("active", "En cours"), ("failed", "Échecs")]
RAW_MAX_AGE = 45 * 60  # les liens directs de YouTube expirent : on ré-analyse au-delà


def is_video_in_playlist(url: str) -> bool:
    u = urlparse(url)
    if "youtube.com" not in u.netloc and "youtu.be" not in u.netloc:
        return False
    q = parse_qs(u.query)
    has_video = "v" in q or "youtu.be" in u.netloc
    return has_video and "list" in q


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        self.items: dict[str, Item] = {}
        self.rows: dict[str, tuple[QListWidgetItem, DownloadRow]] = {}
        self.queue: list[str] = []
        self.workers: dict[str, DownloadWorker] = {}
        self.analyzers: dict[str, AnalyzeWorker] = {}
        self.raw_cache: dict[str, tuple[dict, float]] = {}
        self.live: dict[str, dict] = {}
        self.tab = "all"

        self.thumbs = ThumbCache(self)
        self.thumbs.loaded.connect(self._on_thumb)
        self._save_timer = QTimer(self, singleShot=True, interval=1000)
        self._save_timer.timeout.connect(self.save_history)
        self._status_timer = QTimer(self, interval=1000)
        self._status_timer.timeout.connect(self._update_status)
        self._status_timer.start()

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(style.app_icon())
        self.setAcceptDrops(True)
        self.resize(1280, 800)
        self._build_menu()
        self._build_ui()
        self._apply_settings_to_toolbar()

        for it in load_history():
            self.items[it.id] = it
        self._rebuild_list()

        if self.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode()))

        QShortcut(QKeySequence(Qt.Key_Delete), self.list, activated=lambda: self.remove_items(self._selected_ids()))
        QShortcut(QKeySequence(Qt.Key_Return), self.list, activated=self._open_selected)

        self._updater = None
        self._app_checker = None
        self._app_dl = None
        self._update_manual = False
        self._force_quit = False
        self._new_release: dict | None = None
        QTimer.singleShot(6000, self._auto_update)
        QTimer.singleShot(3000, self.check_app_update)

        if not self.settings.ffmpeg_location():
            QTimer.singleShot(400, lambda: QMessageBox.warning(
                self, APP_NAME, "ffmpeg est introuvable. La conversion audio et la fusion audio/vidéo ne "
                "fonctionneront pas.\n\nInstallez ffmpeg ou indiquez son dossier dans Paramètres."))

    # ================================================================== construction
    def _act(self, menu, text, slot, shortcut=None, glyph=None):
        a = QAction(text, self)
        if glyph:
            a.setIcon(glyph_icon(glyph))
        if shortcut is not None:
            a.setShortcut(QKeySequence(shortcut))
        a.triggered.connect(lambda _=False: slot())
        menu.addAction(a)
        return a

    def _build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu("Fichier")
        self._act(m, "Coller le lien", self.paste_link, QKeySequence.Paste, G.PASTE)
        self._act(m, "Ouvrir le dossier de téléchargement", lambda: self._open_path(self.settings.output_dir),
                  None, G.FOLDER)
        if os.name == "nt":
            self._act(m, "Créer un raccourci sur le Bureau", self._desktop_shortcut)
        m.addSeparator()
        self._act(m, "Quitter", self.close, "Ctrl+Q")

        m = mb.addMenu("Modifier")
        self._act(m, "Tout sélectionner", lambda: self.list.selectAll())
        self._act(m, "Rechercher", self._open_search, QKeySequence.Find, G.SEARCH)
        m.addSeparator()
        self._act(m, "Réessayer tous les échecs", self.retry_all_failed, None, G.RETRY)
        self._act(m, "Annuler tous les téléchargements", self.cancel_all, None, G.CANCEL)
        m.addSeparator()
        self._act(m, "Retirer les éléments terminés de la liste", self.clear_finished)

        m = mb.addMenu("Outils")
        self._act(m, "Paramètres…", self.open_settings, "Ctrl+,", G.SETTINGS)

        m = mb.addMenu("Aide")
        self._act(m, "Rechercher une mise à jour de RedDL…", lambda: self.check_app_update(manual=True), None,
                  G.DOWNLOAD)
        self._act(m, "Page du projet (GitHub)", lambda: webbrowser.open(f"https://github.com/{GITHUB_REPO}"))
        m.addSeparator()
        self._act(m, "Sites pris en charge", lambda: webbrowser.open(
            "https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md"))
        self._act(m, f"À propos de {APP_NAME}", self._about)

    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(central)

        # ---------------- barre d'outils
        bar = QFrame()
        bar.setObjectName("toolbar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(12, 10, 12, 10)
        bl.setSpacing(10)
        self.paste_btn = QPushButton("  Coller le lien")
        self.paste_btn.setObjectName("accentButton")
        self.paste_btn.setIcon(glyph_icon(G.PASTE, "white", 16))
        self.paste_btn.setMinimumWidth(170)
        self.paste_btn.setCursor(Qt.PointingHandCursor)
        self.paste_btn.setToolTip("Colle le lien copié (Ctrl+V). Vous pouvez aussi glisser-déposer un lien.")
        self.paste_btn.clicked.connect(lambda: self.paste_link())
        bl.addWidget(self.paste_btn)
        bl.addSpacing(8)

        self.smart = ToggleSwitch()
        self.smart.setToolTip("Mode intelligent\n\nActivé : chaque lien est téléchargé immédiatement avec les "
                              "réglages ci-contre.\nDésactivé : une fenêtre s'ouvre pour choisir la qualité "
                              "et le format de chaque lien.")
        self.smart.toggled.connect(self._on_smart)
        bl.addWidget(self.smart)

        self.smart_box = QWidget()
        sl = QHBoxLayout(self.smart_box)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(2)
        self.sel_mode = Selector("Télécharger")
        self.sel_mode.set_options([("video", "Vidéo"), ("audio", "Audio")], self.settings.mode)
        self.sel_mode.changed.connect(self._on_mode)
        self.sel_quality = Selector("Qualité")
        self.sel_quality.changed.connect(self._on_quality)
        self.sel_format = Selector("Format")
        self.sel_format.changed.connect(self._on_format)
        self.sel_folder = Selector("Enregistrer dans")
        self.sel_folder.menu_provider = self._folder_menu
        for w in (self.sel_mode, self.sel_quality, self.sel_format, self.sel_folder):
            sl.addWidget(w)
        bl.addWidget(self.smart_box)
        self.manual_hint = QLabel("Mode manuel : la qualité est demandée pour chaque lien")
        self.manual_hint.setObjectName("muted")
        bl.addWidget(self.manual_hint)
        bl.addStretch()
        gear = GlyphButton(G.SETTINGS, "Paramètres", 17)
        gear.clicked.connect(self.open_settings)
        bl.addWidget(gear)
        root.addWidget(bar)

        # ---------------- colonne centrale
        outer = QHBoxLayout()
        outer.setContentsMargins(16, 16, 16, 10)
        column = QWidget()
        column.setMaximumWidth(1120)
        cl = QVBoxLayout(column)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(8)

        tabs = QHBoxLayout()
        tabs.setSpacing(0)
        self.tab_group = QButtonGroup(self)
        for key, lbl in TABS:
            b = QPushButton(lbl)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setChecked(key == "all")
            b.clicked.connect(lambda _=False, k=key: self._set_tab(k))
            self.tab_group.addButton(b)
            tabs.addWidget(b)
        tabs.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("searchBox")
        self.search.setPlaceholderText("Rechercher…")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(220)
        self.search.hide()
        self.search.textChanged.connect(lambda *_: self._apply_filter())
        self.search.installEventFilter(self)
        tabs.addWidget(self.search)
        self.count_label = QLabel()
        self.count_label.setObjectName("muted")
        tabs.addSpacing(10)
        tabs.addWidget(self.count_label)
        self.search_btn = GlyphButton(G.SEARCH, "Rechercher (Ctrl+F)")
        self.search_btn.setCheckable(True)
        self.search_btn.toggled.connect(self._toggle_search)
        self.sort_btn = GlyphButton(G.SORT, "")
        self.sort_btn.clicked.connect(self._toggle_sort)
        tabs.addWidget(self.search_btn)
        tabs.addWidget(self.sort_btn)
        cl.addWidget(self._build_update_banner())
        cl.addLayout(tabs)

        self.stack = QStackedWidget()
        self.list = QListWidget()
        self.list.setObjectName("downloads")
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setUniformItemSizes(True)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(lambda pos: self._context_menu(self.list.mapToGlobal(pos)))
        self.list.itemDoubleClicked.connect(lambda it: self._row_action(it.data(Qt.UserRole), "play"))
        self.stack.addWidget(self.list)
        self.stack.addWidget(self._empty_view())
        cl.addWidget(self.stack, 1)

        outer.addStretch(0)
        outer.addWidget(column, 100)
        outer.addStretch(0)
        root.addLayout(outer, 1)

        # ---------------- barre d'état
        sb = QFrame()
        sb.setObjectName("statusBar")
        sbl = QHBoxLayout(sb)
        sbl.setContentsMargins(14, 4, 10, 4)
        self.status = QLabel()
        self.status.setObjectName("muted")
        sbl.addWidget(self.status, 1)
        openf = GlyphButton(G.FOLDER, "Ouvrir le dossier de téléchargement", 14)
        openf.clicked.connect(lambda: self._open_path(self.settings.output_dir))
        sbl.addWidget(openf)
        root.addWidget(sb)

    def _empty_view(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addStretch(2)
        icon = QLabel()
        icon.setPixmap(style.app_icon().pixmap(72, 72))
        icon.setAlignment(Qt.AlignCenter)
        self.empty_title = QLabel("Aucun téléchargement pour l'instant")
        self.empty_title.setAlignment(Qt.AlignCenter)
        self.empty_title.setStyleSheet("font-size: 18px; font-weight: 600; margin-top: 10px;")
        self.empty_text = QLabel(
            "Copiez le lien d'une vidéo, d'une musique ou d'une playlist (YouTube, Vimeo, TikTok, Instagram, X, "
            "Facebook, SoundCloud, Dailymotion…),\npuis cliquez sur « Coller le lien » ou appuyez sur Ctrl+V. "
            "Vous pouvez aussi glisser-déposer un lien dans cette fenêtre.")
        self.empty_text.setAlignment(Qt.AlignCenter)
        self.empty_text.setWordWrap(True)
        self.empty_text.setObjectName("muted")
        legal = QLabel("Ne téléchargez que des contenus dont vous détenez les droits ou pour lesquels vous avez "
                       "l'autorisation.")
        legal.setAlignment(Qt.AlignCenter)
        legal.setStyleSheet(f"color: #666; font-size: 11px; margin-top: 18px;")
        for x in (icon, self.empty_title, self.empty_text, legal):
            lay.addWidget(x)
        lay.addStretch(3)
        return w

    # ================================================================== barre d'outils
    def _apply_settings_to_toolbar(self):
        s = self.settings
        self.smart.setChecked(s.smart_mode)
        self._on_smart(s.smart_mode)
        self.sel_mode.set_current(s.mode)
        if s.mode == "video":
            self.sel_quality.set_options(VIDEO_QUALITIES, s.video_quality)
            self.sel_format.set_options([(f, f.upper()) for f in VIDEO_FORMATS], s.video_format)
        else:
            self.sel_quality.set_options(AUDIO_QUALITIES, s.audio_quality)
            self.sel_format.set_options([(f, f.upper()) for f in AUDIO_FORMATS], s.audio_format)
        lossless = s.mode == "audio" and s.audio_format in LOSSLESS_AUDIO
        self.sel_quality.setEnabled(not lossless)
        if lossless:
            self.sel_quality.set_value_text("Sans perte")
        path = s.output_dir
        self.sel_folder.set_value_text(path if len(path) <= 38 else "…" + path[-36:])
        self.sel_folder.setToolTip(path)
        self._update_sort_btn()

    def _on_smart(self, on):
        self.settings.smart_mode = on
        self.smart_box.setVisible(on)
        self.manual_hint.setVisible(not on)
        self.settings.save()

    def _on_mode(self, key):
        self.settings.mode = key
        self.settings.save()
        self._apply_settings_to_toolbar()

    def _on_quality(self, key):
        if self.settings.mode == "video":
            self.settings.video_quality = key
        else:
            self.settings.audio_quality = key
        self.settings.save()

    def _on_format(self, key):
        if self.settings.mode == "video":
            self.settings.video_format = key
        else:
            self.settings.audio_format = key
        self.settings.save()
        self._apply_settings_to_toolbar()

    def _folder_menu(self) -> QMenu:
        menu = QMenu(self)
        for d in [self.settings.output_dir] + [x for x in self.settings.recent_dirs if x != self.settings.output_dir]:
            a = menu.addAction(d, lambda d=d: self._set_folder(d))
            a.setCheckable(True)
            a.setChecked(d == self.settings.output_dir)
        menu.addSeparator()
        menu.addAction(glyph_icon(G.FOLDER), "Choisir un dossier…", self._choose_folder)
        menu.addAction("Ouvrir le dossier actuel", lambda: self._open_path(self.settings.output_dir))
        return menu

    def _choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de destination", self.settings.output_dir)
        if d:
            self._set_folder(d.replace("/", "\\"))

    def _set_folder(self, d):
        self.settings.remember_dir(d)
        self.settings.save()
        self._apply_settings_to_toolbar()

    # ================================================================== ajout de liens
    def paste_link(self, text: str | None = None):
        if text is None:
            text = QApplication.clipboard().text()
        urls = extract_urls(text)
        if not urls:
            self._flash("Aucun lien trouvé dans le presse-papiers : copiez d'abord l'adresse d'une vidéo.")
            return
        for u in urls:
            self.add_url(u)

    def add_url(self, url: str, reuse: Item | None = None):
        noplaylist = False
        if is_video_in_playlist(url):
            box = QMessageBox(self)
            box.setWindowTitle(APP_NAME)
            box.setIcon(QMessageBox.Question)
            box.setText("Ce lien pointe vers une vidéo qui fait partie d'une playlist.")
            box.setInformativeText("Que voulez-vous télécharger ?")
            only = box.addButton("La vidéo seulement", QMessageBox.AcceptRole)
            whole = box.addButton("Toute la playlist", QMessageBox.AcceptRole)
            box.addButton("Annuler", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() not in (only, whole):
                return
            noplaylist = box.clickedButton() is only

        s = self.settings
        if reuse is not None:
            item = reuse
            item.status, item.error, item.progress = "analyzing", "", 0
        else:
            item = Item(url=url, kind=s.mode, fmt=s.fmt, quality=s.quality, output_dir=s.output_dir,
                        status="analyzing")
            self.items[item.id] = item
            self._add_row(item, top=True)
        self._refresh_row(item.id)
        w = AnalyzeWorker(item.id, url, dataclasses.replace(s), noplaylist, parent=self)
        w.ok.connect(self._on_analyzed)
        w.failed.connect(self._on_analyze_failed)
        w.finished.connect(w.deleteLater)
        self.analyzers[item.id] = w
        w.start()
        self._after_change()

    @Slot(str, object)
    def _on_analyzed(self, item_id: str, info: dict):
        self.analyzers.pop(item_id, None)
        item = self.items.get(item_id)
        if item is None or item.status != "analyzing":
            return
        is_pl = info["type"] == "playlist"
        if is_pl and not info["entries"]:
            return self._on_analyze_failed(item_id, "La playlist est vide ou inaccessible.")

        if is_pl:  # miniature de l'en-tête pour la fenêtre de choix
            item.title, item.thumbnail = info["title"], info.get("thumbnail", "")
        if self.settings.smart_mode:
            choice = {"kind": item.kind, "fmt": item.fmt, "quality": item.quality,
                      "output_dir": item.output_dir, "selected": None}
            if is_pl and len(info["entries"]) > 30:
                r = QMessageBox.question(self, APP_NAME, f"La playlist « {info['title']} » contient "
                                         f"{len(info['entries'])} éléments.\nTout télécharger ?")
                if r != QMessageBox.Yes:
                    return self.remove_items([item_id], confirm=False)
        else:
            QApplication.alert(self)
            dlg = DownloadDialog(info, self.settings, self.thumbs, item_id, self)
            if not dlg.exec():
                return self.remove_items([item_id], confirm=False)
            choice = dlg.choice()
            if choice["output_dir"] != self.settings.output_dir:
                self.settings.remember_dir(choice["output_dir"])
                self.settings.save()
                self._apply_settings_to_toolbar()

        if is_pl:
            entries = info["entries"]
            if choice["selected"] is not None:
                entries = [entries[i] for i in choice["selected"]]
            out = choice["output_dir"]
            if self.settings.playlist_subfolder:
                out = os.path.join(out, safe_folder_name(info["title"]))
            self.remove_items([item_id], confirm=False)
            base = time.time()
            n = len(entries)
            for i, e in enumerate(entries):
                it = Item(url=e["url"], kind=choice["kind"], fmt=choice["fmt"], quality=choice["quality"],
                          output_dir=out, title=e["title"], uploader=e["uploader"], duration=e["duration"],
                          thumbnail=e["thumbnail"], playlist=info["title"], created=base + (n - i) * 1e-3)
                self.items[it.id] = it
                if e.get("raw"):
                    self.raw_cache[it.id] = (e["raw"], time.time())
                self.queue.append(it.id)
            self._rebuild_list()
            self._pump()
            return

        item.title, item.uploader = info["title"], info["uploader"]
        item.duration, item.thumbnail = info["duration"], info["thumbnail"]
        item.url = info["url"] or item.url
        item.kind, item.fmt, item.quality = choice["kind"], choice["fmt"], choice["quality"]
        item.output_dir = choice["output_dir"]
        self.raw_cache[item_id] = (info["raw"], info["time"])
        self._load_thumb(item)
        self.enqueue(item_id)

    @Slot(str, str)
    def _on_analyze_failed(self, item_id: str, msg: str):
        self.analyzers.pop(item_id, None)
        item = self.items.get(item_id)
        if item is None:
            return
        item.status, item.error = "error", msg
        self._refresh_row(item_id)
        self._after_change()

    # ================================================================== file d'attente
    def enqueue(self, item_id: str):
        item = self.items[item_id]
        item.status, item.error, item.progress = "queued", "", 0
        if item_id not in self.queue:
            self.queue.append(item_id)
        self._refresh_row(item_id)
        self._pump()

    def _pump(self):
        while self.queue and len(self.workers) < self.settings.max_parallel:
            item_id = self.queue.pop(0)
            item = self.items.get(item_id)
            if item is None or item.status != "queued":
                continue
            raw = None
            cached = self.raw_cache.pop(item_id, None)
            if cached and time.time() - cached[1] < RAW_MAX_AGE:
                raw = cached[0]
            w = DownloadWorker(item, dataclasses.replace(self.settings), raw, parent=self)
            w.meta.connect(self._on_meta)
            w.progress.connect(self._on_progress)
            w.stage.connect(self._on_stage)
            w.done.connect(self._on_done)
            w.failed.connect(self._on_failed)
            w.canceled.connect(self._on_canceled)
            w.ended.connect(self._on_ended)
            w.finished.connect(w.deleteLater)
            self.workers[item_id] = w
            item.status = "downloading"
            self.live[item_id] = {}
            self._refresh_row(item_id)
            w.start()
        self._after_change()

    @Slot(str, dict)
    def _on_meta(self, item_id, m):
        item = self.items.get(item_id)
        if not item:
            return
        for k in ("title", "uploader", "duration", "thumbnail"):
            if m.get(k) and not getattr(item, k):
                setattr(item, k, m[k])
        self._load_thumb(item)
        self._refresh_row(item_id)

    @Slot(str, dict)
    def _on_progress(self, item_id, d):
        item = self.items.get(item_id)
        if not item or item.status not in ("downloading", "processing"):
            return
        item.status, item.progress = "downloading", d["frac"]
        self.live[item_id] = d
        self._refresh_row(item_id)

    @Slot(str, str)
    def _on_stage(self, item_id, text):
        item = self.items.get(item_id)
        if not item or item.status not in ("downloading", "processing"):
            return
        item.status = "processing"
        self.live[item_id] = {"stage": text}
        self._refresh_row(item_id)

    @Slot(str, dict)
    def _on_done(self, item_id, res):
        item = self.items.get(item_id)
        if not item:
            return
        for k, v in res.items():
            if v and hasattr(item, k):
                setattr(item, k, v)
        item.status, item.progress, item.error = "done", 1.0, ""
        self._refresh_row(item_id)
        self._after_change()

    @Slot(str, str)
    def _on_failed(self, item_id, msg):
        item = self.items.get(item_id)
        if item:
            item.status, item.error = "error", msg
            self._refresh_row(item_id)
            self._after_change()

    @Slot(str)
    def _on_canceled(self, item_id):
        item = self.items.get(item_id)
        if item:
            item.status, item.error = "canceled", "Annulé"
            self._refresh_row(item_id)
            self._after_change()

    @Slot(str)
    def _on_ended(self, item_id):
        self.workers.pop(item_id, None)
        self.live.pop(item_id, None)
        self._pump()
        if not self.workers and not self.queue and not self.analyzers:
            QApplication.alert(self)

    # ================================================================== actions
    def cancel(self, item_id):
        item = self.items.get(item_id)
        if not item or item.status not in ACTIVE:
            return
        if item_id in self.workers:
            self.workers[item_id].cancel()
            self.live[item_id] = {"stage": "Annulation…"}
            item.status = "processing"
        else:
            if item_id in self.queue:
                self.queue.remove(item_id)
            item.status, item.error = "canceled", "Annulé"
        self._refresh_row(item_id)
        self._after_change()

    def retry(self, item_id):
        item = self.items.get(item_id)
        if not item or item.status in ACTIVE:
            return
        if not item.title and not item.thumbnail:
            self.add_url(item.url, reuse=item)  # l'analyse avait échoué : on recommence depuis le début
        else:
            self.enqueue(item_id)

    def retry_all_failed(self):
        for i in [i for i, it in self.items.items() if it.status in ("error", "canceled")]:
            self.retry(i)

    def cancel_all(self):
        for i in [i for i, it in self.items.items() if it.status in ACTIVE]:
            self.cancel(i)

    def clear_finished(self):
        self.remove_items([i for i, it in self.items.items() if it.status == "done"], confirm=False)

    def remove_items(self, ids, confirm=True, delete_files=False):
        ids = [i for i in ids if i in self.items]
        if not ids:
            return
        if delete_files:
            files = [self.items[i].filepath for i in ids if self.items[i].filepath
                     and Path(self.items[i].filepath).exists()]
            if files:
                msg = (f"Mettre {len(files)} fichier(s) à la corbeille ?" if len(files) > 1 else
                       f"Mettre « {Path(files[0]).name} » à la corbeille ?")
                if QMessageBox.question(self, APP_NAME, msg) != QMessageBox.Yes:
                    return
                for f in files:
                    QFile.moveToTrash(f)
        elif confirm and any(self.items[i].status in ACTIVE for i in ids):
            if QMessageBox.question(self, APP_NAME, "Annuler et retirer les téléchargements en cours ?") \
                    != QMessageBox.Yes:
                return
        for i in ids:
            if i in self.workers:
                self.workers[i].cancel()
            if i in self.queue:
                self.queue.remove(i)
            self.raw_cache.pop(i, None)
            self.items.pop(i, None)
            self.thumbs.remove(i)
            entry = self.rows.pop(i, None)
            if entry:
                self.list.takeItem(self.list.row(entry[0]))
        self._after_change()

    def _row_action(self, item_id, action):
        item = self.items.get(item_id)
        if not item:
            return
        if action == "play":
            if item.status == "done":
                self._open_path(item.filepath)
        elif action == "folder":
            self._reveal(item.filepath)
        elif action == "cancel":
            self.cancel(item_id)
        elif action == "retry":
            self.retry(item_id)
        elif action == "remove":
            self.remove_items([item_id])
        elif action == "menu":
            row = self.rows[item_id][1]
            if item_id not in self._selected_ids():
                self.list.setCurrentItem(self.rows[item_id][0])
            btn = row.buttons["menu"]
            self._context_menu(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _context_menu(self, global_pos):
        ids = self._selected_ids()
        if not ids:
            return
        items = [self.items[i] for i in ids]
        one = items[0] if len(items) == 1 else None
        menu = QMenu(self)
        if one and one.status == "done":
            menu.addAction(glyph_icon(G.PLAY), "Lire", lambda: self._open_path(one.filepath))
            menu.addAction(glyph_icon(G.FOLDER), "Afficher dans le dossier", lambda: self._reveal(one.filepath))
            menu.addSeparator()
        if any(i.status in ("error", "canceled") for i in items):
            menu.addAction(glyph_icon(G.RETRY), "Réessayer", lambda: [self.retry(i) for i in ids])
        if any(i.status == "done" for i in items):
            menu.addAction(glyph_icon(G.DOWNLOAD), "Télécharger à nouveau",
                           lambda: [self.enqueue(i) for i in ids if self.items[i].status == "done"])
        if any(i.status in ACTIVE for i in items):
            menu.addAction(glyph_icon(G.CANCEL), "Annuler", lambda: [self.cancel(i) for i in ids])
        menu.addSeparator()
        menu.addAction(glyph_icon(G.LINK), "Copier le lien",
                       lambda: QApplication.clipboard().setText("\n".join(i.url for i in items)))
        if one:
            menu.addAction("Ouvrir la page d'origine", lambda: webbrowser.open(one.url))
        menu.addSeparator()
        menu.addAction("Retirer de la liste", lambda: self.remove_items(ids))
        if any(i.status == "done" for i in items):
            menu.addAction(glyph_icon(G.DELETE, style.ERROR), "Supprimer le fichier",
                           lambda: self.remove_items(ids, delete_files=True))
        menu.exec(global_pos)

    def _selected_ids(self):
        return [it.data(Qt.UserRole) for it in self.list.selectedItems()]

    def _open_selected(self):
        ids = self._selected_ids()
        if len(ids) == 1:
            self._row_action(ids[0], "play")

    # ================================================================== liste
    def _add_row(self, item: Item, top: bool):
        lw_item = QListWidgetItem()
        lw_item.setData(Qt.UserRole, item.id)
        lw_item.setSizeHint(QSize(0, 66))
        row = DownloadRow(item)
        row.action.connect(self._row_action)
        if top == self.settings.sort_desc:
            self.list.insertItem(0, lw_item)
        else:
            self.list.addItem(lw_item)
        self.list.setItemWidget(lw_item, row)
        self.rows[item.id] = (lw_item, row)
        self._load_thumb(item)
        row.refresh(item, self.live.get(item.id))

    def _rebuild_list(self):
        self.list.clear()
        self.rows.clear()
        ordered = sorted(self.items.values(), key=lambda i: i.created, reverse=self.settings.sort_desc)
        for it in ordered:
            self._add_row(it, top=not self.settings.sort_desc)
        self._after_change()

    def _refresh_row(self, item_id):
        entry = self.rows.get(item_id)
        item = self.items.get(item_id)
        if entry and item:
            entry[1].refresh(item, self.live.get(item_id))

    def _load_thumb(self, item: Item):
        pm = self.thumbs.get(item.id, item.thumbnail)
        if pm is not None and item.id in self.rows:
            self.rows[item.id][1].set_pixmap(pm)

    @Slot(str, object)
    def _on_thumb(self, item_id, pm):
        if item_id in self.rows:
            self.rows[item_id][1].set_pixmap(pm)

    def _matches(self, it: Item) -> bool:
        t = self.tab
        ok = (t == "all" or (t in ("video", "audio") and it.kind == t)
              or (t == "playlist" and it.playlist) or (t == "active" and it.status in ACTIVE)
              or (t == "failed" and it.status in ("error", "canceled")))
        q = self.search.text().strip().lower() if self.search.isVisible() else ""
        if ok and q:
            ok = q in f"{it.title} {it.uploader} {it.url} {it.playlist}".lower()
        return bool(ok)

    def _apply_filter(self):
        visible = 0
        for item_id, (lw_item, _) in self.rows.items():
            show = self._matches(self.items[item_id])
            lw_item.setHidden(not show)
            visible += show
        self.count_label.setText(f"{visible} élément{'s' if visible > 1 else ''}")
        if not self.items:
            self.stack.setCurrentIndex(1)
        else:
            self.stack.setCurrentIndex(0)

    def _set_tab(self, key):
        self.tab = key
        self._apply_filter()

    def _toggle_search(self, on):
        self.search.setVisible(on)
        if on:
            self.search.setFocus()
        else:
            self.search.clear()
        self._apply_filter()

    def _open_search(self):
        self.search_btn.setChecked(True)
        self.search.setFocus()

    def eventFilter(self, obj, ev):
        if obj is self.search and ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key_Escape:
            self.search_btn.setChecked(False)
            return True
        return super().eventFilter(obj, ev)

    def _toggle_sort(self):
        self.settings.sort_desc = not self.settings.sort_desc
        self.settings.save()
        self._update_sort_btn()
        self._rebuild_list()

    def _update_sort_btn(self):
        self.sort_btn.setToolTip("Tri : les plus récents en premier" if self.settings.sort_desc
                                 else "Tri : les plus anciens en premier")

    def _after_change(self):
        self._apply_filter()
        self._update_status()
        self._save_timer.start()

    def _update_status(self):
        if getattr(self, "_flash_until", 0) > time.time():
            return
        n_dl = sum(1 for i in self.items.values() if i.status in ("downloading", "processing"))
        n_q = sum(1 for i in self.items.values() if i.status == "queued")
        n_an = len(self.analyzers)
        speed = sum(d.get("speed") or 0 for d in self.live.values())
        parts = []
        if n_an:
            parts.append(f"{n_an} lien{'s' if n_an > 1 else ''} en analyse")
        if n_dl:
            parts.append(f"{n_dl} en cours")
        if n_q:
            parts.append(f"{n_q} en attente")
        if speed:
            parts.append(fmt_speed(speed))
        if not parts:
            done = sum(1 for i in self.items.values() if i.status == "done")
            parts.append(f"Prêt · {done} téléchargement{'s' if done > 1 else ''} terminé{'s' if done > 1 else ''}")
        self.status.setText("  ·  ".join(parts))

    def _flash(self, msg, secs=5):
        self._flash_until = time.time() + secs
        self.status.setText(msg)

    def save_history(self):
        ordered = sorted(self.items.values(), key=lambda i: i.created)
        save_history([i for i in ordered if i.status != "analyzing"])

    # ================================================================== divers
    def _open_path(self, path):
        if path and os.path.exists(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        else:
            self._flash("Fichier ou dossier introuvable.")

    def _reveal(self, path):
        if path and os.path.exists(path):
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            else:
                self._open_path(os.path.dirname(path))
        else:
            self._open_path(os.path.dirname(path) if path else "")

    def open_settings(self):
        if SettingsDialog(self.settings, self).exec():
            self._apply_settings_to_toolbar()
            self._pump()

    def _auto_update(self):
        from . import updater
        from .engine import UpdateWorker
        if not self.settings.auto_update_engine or updater.last_check_age() < 20 * 3600:
            return
        self._updater = UpdateWorker(self)
        self._updater.result.connect(self._on_engine_update)
        self._updater.start()

    @Slot(bool, str)
    def _on_engine_update(self, ready, msg):
        if ready:
            self._flash(msg, 15)

    # ------------------------------------------------------------- mise à jour de l'application
    def _build_update_banner(self) -> QFrame:
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        lay = QHBoxLayout(self.banner)
        lay.setContentsMargins(14, 8, 8, 8)
        self.banner_text = QLabel()
        lay.addWidget(self.banner_text, 1)
        notes = QPushButton("Nouveautés")
        notes.clicked.connect(lambda: self._new_release and webbrowser.open(self._new_release["page"]))
        later = QPushButton("Plus tard")
        later.clicked.connect(self.banner.hide)
        go = QPushButton("Mettre à jour")
        go.setObjectName("accentButton")
        go.setCursor(Qt.PointingHandCursor)
        go.clicked.connect(self._install_app_update)
        for b in (notes, later, go):
            lay.addWidget(b)
        self.banner.hide()
        return self.banner

    def check_app_update(self, manual=False):
        from . import app_update
        self._update_manual = manual
        if not app_update.can_self_update():
            if manual:
                QMessageBox.information(self, APP_NAME, "La mise à jour en un clic est disponible dans la version "
                                        "installée de RedDL.\nDepuis les sources, utilisez « git pull ».")
            return
        if self._app_checker is not None and self._app_checker.isRunning():
            return
        shutil.rmtree(Path(tempfile.gettempdir()) / "RedDL-update", ignore_errors=True)
        self._app_checker = app_update.CheckWorker(self)
        self._app_checker.result.connect(self._on_app_update_checked)
        self._app_checker.start()

    @Slot(object, str)
    def _on_app_update_checked(self, info, err):
        if info:
            self._new_release = info
            self.banner_text.setText(f"<b>RedDL {info['version']}</b> est disponible "
                                     f"(vous avez la version {__version__}).")
            self.banner.show()
        elif self._update_manual:
            if err:
                QMessageBox.warning(self, APP_NAME, f"Impossible de vérifier les mises à jour :\n{err}")
            else:
                QMessageBox.information(self, APP_NAME, f"Vous avez la dernière version de RedDL ({__version__}).")

    def _install_app_update(self):
        from . import app_update
        info = self._new_release
        if not info or (self._app_dl is not None and self._app_dl.isRunning()):
            return
        if self.workers and QMessageBox.question(
                self, APP_NAME, "Les téléchargements en cours seront interrompus (vous pourrez les reprendre "
                "avec « Réessayer » après la mise à jour).\nContinuer ?") != QMessageBox.Yes:
            return
        self._upd_dialog = QProgressDialog(f"Téléchargement de RedDL {info['version']}…", "Annuler", 0, 100, self)
        self._upd_dialog.setWindowTitle("Mise à jour de RedDL")
        self._upd_dialog.setWindowModality(Qt.WindowModal)
        self._upd_dialog.setMinimumDuration(0)
        self._upd_dialog.setValue(0)
        self._app_dl = app_update.DownloadWorker(info, self)
        self._app_dl.progress.connect(self._on_app_dl_progress)
        self._app_dl.done.connect(self._on_app_dl_done)
        self._app_dl.failed.connect(self._on_app_dl_failed)
        self._upd_dialog.canceled.connect(self._app_dl.cancel)
        self._app_dl.start()

    @Slot(int, int)
    def _on_app_dl_progress(self, got, total):
        if total:
            self._upd_dialog.setValue(int(got * 100 / total))

    @Slot(str)
    def _on_app_dl_done(self, path):
        from . import app_update
        self._upd_dialog.setLabelText("Installation de la mise à jour… RedDL va redémarrer.")
        self._upd_dialog.setCancelButton(None)
        QApplication.processEvents()
        try:
            app_update.launch_installer(path)
        except OSError as e:
            self._upd_dialog.close()
            QMessageBox.warning(self, APP_NAME, f"Impossible de lancer l'installation :\n{e}")
            return
        self._force_quit = True
        self.close()

    @Slot(str)
    def _on_app_dl_failed(self, err):
        self._upd_dialog.close()
        if err:
            QMessageBox.warning(self, APP_NAME, f"Échec du téléchargement de la mise à jour :\n{err}")

    def _desktop_shortcut(self):
        from .config import APP_DIR, FROZEN
        if FROZEN:
            target, args, icon = sys.executable, "", sys.executable
        else:
            target = str(Path(sys.executable).with_name("pythonw.exe"))
            args, icon = "-m reddl", str(APP_DIR / "assets" / "reddl.ico")
        q = lambda s: str(s).replace("'", "''")  # noqa: E731
        ps = ("$d=[Environment]::GetFolderPath('Desktop');"
              "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'RedDL.lnk'));"
              f"$s.TargetPath='{q(target)}';$s.Arguments='{q(args)}';$s.WorkingDirectory='{q(APP_DIR)}';"
              f"$s.IconLocation='{q(icon)}';$s.Description='Téléchargeur audio et vidéo';$s.Save()")
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           creationflags=0x08000000, capture_output=True)
        self._flash("Raccourci créé sur le Bureau." if r.returncode == 0 else "Impossible de créer le raccourci.")

    def _about(self):
        from . import updater
        src = " (mise à jour automatique)" if updater.ACTIVE_SOURCE == "update" else ""
        QMessageBox.about(self, f"À propos de {APP_NAME}",
                          f"<b>{APP_NAME} {__version__}</b><br>Téléchargeur audio et vidéo.<br><br>"
                          f"Moteur : yt-dlp {yt_dlp.version.__version__}{src} · ffmpeg<br>"
                          f"ffmpeg : {self.settings.ffmpeg_location() or 'introuvable'}<br><br>"
                          "Ne téléchargez que des contenus dont vous détenez les droits ou pour lesquels "
                          "vous avez l'autorisation.")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasText():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        text = md.text() if md.hasText() else "\n".join(u.toString() for u in md.urls())
        self.paste_link(text)

    def closeEvent(self, e):
        active = [i for i in self.workers]
        if active and not self._force_quit:
            r = QMessageBox.question(self, APP_NAME, f"{len(active)} téléchargement(s) en cours.\n"
                                     "Quitter quand même ? Vous pourrez les relancer plus tard avec « Réessayer ».")
            if r != QMessageBox.Yes:
                e.ignore()
                return
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.settings.save()
        self.save_history()
        for w in list(self.workers.values()):
            w.cancel()
        deadline = time.time() + 6
        extra = [self._updater] if self._updater is not None and self._updater.isRunning() else []
        for w in list(self.workers.values()) + list(self.analyzers.values()) + extra:
            remaining = int(max(0, deadline - time.time()) * 1000)
            if not w.wait(remaining):
                # un ffmpeg ou une analyse réseau bloque encore : on quitte sans attendre
                e.accept()
                os._exit(0)
        e.accept()

"""Composants d'interface réutilisables."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QMenu, QProgressBar,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import style
from .config import THUMBS_DIR, Item, label_for, AUDIO_QUALITIES, VIDEO_QUALITIES
from .style import G
from .util import fmt_duration, fmt_eta, fmt_size, fmt_speed

THUMB_W, THUMB_H = 72, 40


def glyph_icon(glyph: str, color: str = "#e0e0e0", px: int = 16) -> QIcon:
    icon = QIcon()
    for scale in (1, 2):
        size = px * scale
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(style.icon_font(int(size * .85)))
        p.setPen(QColor(color))
        p.drawText(pm.rect(), Qt.AlignCenter, glyph)
        p.end()
        pm.setDevicePixelRatio(scale)
        icon.addPixmap(pm)
    return icon


class GlyphButton(QToolButton):
    def __init__(self, glyph: str, tooltip: str = "", px: int = 15, parent=None):
        super().__init__(parent)
        self.setObjectName("glyphButton")
        self.setText(glyph)
        self.setFont(style.icon_font(px))
        self.setToolTip(tooltip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(QSize(px + 16, px + 14))
        self.setAutoRaise(True)


class ElideLabel(QLabel):
    """QLabel qui tronque son texte avec « … » au lieu de s'élargir."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._full = text
        self.setMinimumWidth(40)

    def setText(self, text):
        self._full = text or ""
        self.setToolTip(self._full if len(self._full) > 60 else "")
        self._apply()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._apply()

    def _apply(self):
        el = self.fontMetrics().elidedText(self._full, Qt.ElideRight, max(self.width(), 40))
        super().setText(el)

    def minimumSizeHint(self):
        return QSize(40, super().minimumSizeHint().height())

    def sizeHint(self):
        return QSize(200, super().sizeHint().height())


class ToggleSwitch(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(40, 22)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(style.ACCENT if self.isChecked() else "#555"))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = r.right() - d - 3 if self.isChecked() else r.left() + 3
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))


class Selector(QFrame):
    """« Libellé  Valeur ⌄ » cliquable qui ouvre un menu (comme la barre d'outils de 4K)."""
    changed = Signal(str)

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self.setObjectName("selector")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(6)
        lbl = QLabel(label)
        lbl.setObjectName("selLabel")
        self.value = QLabel()
        self.value.setStyleSheet("color: white;")
        chev = QLabel(G.CHEVRON)
        chev.setFont(style.icon_font(10))
        chev.setObjectName("selLabel")
        lay.addWidget(lbl)
        lay.addWidget(self.value)
        lay.addWidget(chev)
        self._options: list[tuple[str, str]] = []
        self._current = ""
        self.menu_provider = None  # callable -> QMenu, pour un menu personnalisé

    def set_options(self, options, current):
        self._options = list(options)
        self.set_current(current)

    def set_current(self, key):
        self._current = key
        self.value.setText(label_for(self._options, key) if self._options else key)

    def set_value_text(self, text):
        self.value.setText(text)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.menu_provider:
            menu = self.menu_provider()
        else:
            menu = QMenu(self)
            group = QActionGroup(menu)
            for key, lbl in self._options:
                a = QAction(lbl, menu, checkable=True, checked=(key == self._current))
                a.triggered.connect(lambda _=False, k=key: self._choose(k))
                group.addAction(a)
                menu.addAction(a)
        menu.exec(self.mapToGlobal(self.rect().bottomLeft()))

    def _choose(self, key):
        self.set_current(key)
        self.changed.emit(key)


# --------------------------------------------------------------------------- miniatures

def rounded_thumb(src: QPixmap | None, kind: str, w=THUMB_W, h=THUMB_H, dpr=2.0) -> QPixmap:
    pm = QPixmap(int(w * dpr), int(h * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, w, h), 4, 4)
    p.setClipPath(path)
    if src and not src.isNull():
        scaled = src.scaled(int(w * dpr), int(h * dpr), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        sx = (scaled.width() - w * dpr) / 2
        sy = (scaled.height() - h * dpr) / 2
        p.drawPixmap(QRectF(0, 0, w, h), scaled, QRectF(sx, sy, w * dpr, h * dpr))
        badge = QRectF(3, h - 15, 14, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(badge, 2, 2)
        p.setPen(QColor("white"))
        p.setFont(style.icon_font(8))
        p.drawText(badge, Qt.AlignCenter, G.AUDIO if kind == "audio" else G.VIDEO)
    else:
        p.fillRect(QRectF(0, 0, w, h), QColor("#3a3a3a"))
        p.setPen(QColor("#9a9a9a"))
        p.setFont(style.icon_font(16))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, G.AUDIO if kind == "audio" else G.VIDEO)
    p.end()
    return pm


class ThumbCache(QObject):
    loaded = Signal(str, QPixmap)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.nam = QNetworkAccessManager(self)
        self.pending: set[str] = set()
        self.mem: dict[str, QPixmap] = {}

    @staticmethod
    def path(item_id: str) -> Path:
        return THUMBS_DIR / f"{item_id}.img"

    def get(self, item_id: str, url: str) -> QPixmap | None:
        if item_id in self.mem:
            return self.mem[item_id]
        p = self.path(item_id)
        if p.exists():
            pm = QPixmap()
            if pm.load(str(p)):
                self.mem[item_id] = pm
                return pm
        if url and item_id not in self.pending and url.startswith("http"):
            self.pending.add(item_id)
            req = QNetworkRequest(QUrl(url))
            req.setRawHeader(b"User-Agent", b"Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
            req.setAttribute(QNetworkRequest.RedirectPolicyAttribute,
                             QNetworkRequest.NoLessSafeRedirectPolicy)
            reply = self.nam.get(req)
            reply.finished.connect(lambda r=reply, i=item_id: self._done(i, r))
        return None

    def _done(self, item_id: str, reply: QNetworkReply):
        self.pending.discard(item_id)
        data: QByteArray = reply.readAll()
        reply.deleteLater()
        if reply.error() != QNetworkReply.NoError:
            return
        pm = QPixmap()
        if pm.loadFromData(data):
            # stockée réduite pour garder un cache léger
            pm = pm.scaledToWidth(min(pm.width(), 320), Qt.SmoothTransformation)
            THUMBS_DIR.mkdir(parents=True, exist_ok=True)
            pm.save(str(self.path(item_id)), "JPG", 85)
            self.mem[item_id] = pm
            self.loaded.emit(item_id, pm)

    def copy(self, src_id: str, dst_id: str):
        pm = self.mem.get(src_id)
        if pm is None and self.path(src_id).exists():
            pm = QPixmap(str(self.path(src_id)))
        if pm is not None and not pm.isNull():
            self.mem[dst_id] = pm
            pm.save(str(self.path(dst_id)), "JPG", 85)

    def remove(self, item_id: str):
        self.mem.pop(item_id, None)
        try:
            self.path(item_id).unlink(missing_ok=True)
        except OSError:
            pass


# --------------------------------------------------------------------------- ligne

ACTIVE = {"analyzing", "queued", "downloading", "processing"}


class DownloadRow(QWidget):
    action = Signal(str, str)  # (id, action)

    def __init__(self, item: Item, parent=None):
        super().__init__(parent)
        self.item_id = item.id
        self.kind = item.kind
        self._pixmap: QPixmap | None = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 8, 12, 8)
        lay.setSpacing(14)

        self.thumb = QLabel()
        self.thumb.setFixedSize(THUMB_W, THUMB_H)
        lay.addWidget(self.thumb)

        mid = QVBoxLayout()
        mid.setSpacing(3)
        self.title = ElideLabel()
        self.title.setObjectName("rowTitle")
        self.meta = ElideLabel()
        self.meta.setObjectName("rowMeta")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        mid.addStretch()
        mid.addWidget(self.title)
        mid.addWidget(self.bar)
        mid.addWidget(self.meta)
        mid.addStretch()
        lay.addLayout(mid, 1)

        self.buttons: dict[str, GlyphButton] = {}
        for key, glyph, tip in [
            ("play", G.PLAY, "Lire"),
            ("folder", G.FOLDER, "Afficher dans le dossier"),
            ("retry", G.RETRY, "Réessayer"),
            ("cancel", G.CANCEL, "Annuler"),
            ("remove", G.DELETE, "Retirer de la liste"),
            ("menu", G.MORE, "Plus d'actions"),
        ]:
            b = GlyphButton(glyph, tip, 14)
            b.clicked.connect(lambda _=False, k=key: self.action.emit(self.item_id, k))
            self.buttons[key] = b
            lay.addWidget(b)
        self.set_pixmap(None)

    def set_pixmap(self, pm: QPixmap | None):
        if pm is not None:
            self._pixmap = pm
        self.thumb.setPixmap(rounded_thumb(self._pixmap, self.kind))

    def refresh(self, item: Item, live: dict | None = None):
        if item.kind != self.kind:
            self.kind = item.kind
            self.set_pixmap(None)
        self.title.setText(item.display_title)
        st = item.status
        self.bar.setVisible(st in ("downloading", "processing"))
        name = "rowError" if st == "error" else "rowMeta"
        if self.meta.objectName() != name:
            self.meta.setObjectName(name)
            self.meta.style().unpolish(self.meta)
            self.meta.style().polish(self.meta)

        fmt = item.fmt.upper()
        qual = label_for(VIDEO_QUALITIES if item.kind == "video" else AUDIO_QUALITIES, item.quality)
        if st == "analyzing":
            text = "Analyse du lien…"
        elif st == "queued":
            text = f"En attente · {fmt} · {qual}"
        elif st == "downloading":
            live = live or {}
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(item.progress * 1000))
            parts = []
            if live.get("total"):
                parts.append(f"{fmt_size(live.get('downloaded'))} sur {fmt_size(live['total'])}")
            elif live.get("downloaded"):
                parts.append(fmt_size(live["downloaded"]))
            if live.get("speed"):
                parts.append(fmt_speed(live["speed"]))
            if live.get("eta") is not None and live.get("speed"):
                parts.append(fmt_eta(live["eta"]))
            text = " · ".join(parts) if parts else "Démarrage du téléchargement…"
            text = f"{int(item.progress * 100)} %  ·  {text}"
        elif st == "processing":
            self.bar.setRange(0, 0)  # animation indéterminée
            text = (live or {}).get("stage") or "Traitement…"
        elif st == "done":
            extra = item.resolution if item.kind == "video" else item.bitrate
            parts = [fmt_duration(item.duration), fmt_size(item.filesize), fmt, extra, item.uploader]
            text = " · ".join(p for p in parts if p)
            if not Path(item.filepath).exists():
                text = "Fichier déplacé ou supprimé · " + text
        elif st == "error":
            text = f"Échec : {item.error}"
        else:  # canceled
            text = item.error or "Annulé"
        if item.playlist and st not in ("error",):
            text += f" · {item.playlist}"
        self.meta.setText(text)
        self.meta.setToolTip(text if st == "error" else "")

        visible = {
            "play": st == "done",
            "folder": st == "done",
            "retry": st in ("error", "canceled"),
            "cancel": st in ACTIVE,
            "remove": st in ("error", "canceled"),
            "menu": True,
        }
        for k, b in self.buttons.items():
            b.setVisible(visible[k])

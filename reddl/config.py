"""Paramètres, constantes et persistance de l'historique."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import APP_NAME

DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
THUMBS_DIR = DATA_DIR / "thumbs"
SETTINGS_FILE = DATA_DIR / "settings.json"
HISTORY_FILE = DATA_DIR / "history.json"
FROZEN = getattr(sys, "frozen", False)
# Dossier de l'application : à côté de RedDL.exe (version portable) ou racine du projet (développement).
APP_DIR = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parent.parent
# Outils fournis avec la version portable : ffmpeg.exe, ffprobe.exe, node.exe
BIN_DIR = APP_DIR / "bin"
_EXE = ".exe" if os.name == "nt" else ""


def bundled_tool(name: str) -> str | None:
    p = BIN_DIR / f"{name}{_EXE}"
    return str(p) if p.exists() else None

# (clé, libellé)
VIDEO_QUALITIES = [
    ("best", "Meilleure"),
    ("2160", "4K · 2160p"),
    ("1440", "2K · 1440p"),
    ("1080", "Full HD · 1080p"),
    ("720", "HD · 720p"),
    ("480", "480p"),
    ("360", "360p"),
    ("240", "240p"),
]
AUDIO_QUALITIES = [
    ("best", "Maximale"),
    ("high", "Élevée · 256k"),
    ("medium", "Moyenne · 192k"),
    ("low", "Basse · 128k"),
]
AUDIO_BITRATES = {"best": "0", "high": "256", "medium": "192", "low": "128"}

VIDEO_FORMATS = ["mp4", "mkv", "webm"]
AUDIO_FORMATS = ["mp3", "m4a", "opus", "ogg", "flac", "wav"]
LOSSLESS_AUDIO = {"flac", "wav"}

BROWSERS = [
    ("", "Aucun"),
    ("firefox", "Firefox"),
    ("chrome", "Chrome"),
    ("edge", "Edge"),
    ("brave", "Brave"),
    ("opera", "Opera"),
    ("vivaldi", "Vivaldi"),
]


def label_for(pairs, key):
    for k, lbl in pairs:
        if k == key:
            return lbl
    return key


def default_download_dir() -> str:
    d = Path.home() / "Downloads"
    return str(d if d.exists() else Path.home())


def _ensure_dirs():
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)


def _atomic_write(path: Path, data):
    _ensure_dirs()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


@dataclass
class Settings:
    smart_mode: bool = True
    mode: str = "audio"  # "video" | "audio"
    video_quality: str = "1080"
    audio_quality: str = "high"
    video_format: str = "mp4"
    audio_format: str = "mp3"
    output_dir: str = field(default_factory=default_download_dir)
    recent_dirs: list = field(default_factory=list)
    max_parallel: int = 3
    playlist_subfolder: bool = True
    embed_thumbnail: bool = True
    embed_metadata: bool = True
    cookies_browser: str = ""
    filename_template: str = "%(title)s.%(ext)s"
    ffmpeg_path: str = ""
    sort_desc: bool = True
    window_geometry: str = ""
    auto_update_engine: bool = True

    @property
    def quality(self) -> str:
        return self.video_quality if self.mode == "video" else self.audio_quality

    @property
    def fmt(self) -> str:
        return self.video_format if self.mode == "video" else self.audio_format

    def ffmpeg_location(self) -> str | None:
        if self.ffmpeg_path and Path(self.ffmpeg_path).exists():
            return self.ffmpeg_path
        if bundled_tool("ffmpeg"):
            return str(BIN_DIR)
        found = shutil.which("ffmpeg")
        return str(Path(found).parent) if found else None

    def ffprobe_exe(self) -> str | None:
        loc = self.ffmpeg_location()
        if loc:
            p = Path(loc)
            base = p if p.is_dir() else p.parent
            cand = base / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
            if cand.exists():
                return str(cand)
        return shutil.which("ffprobe")

    def remember_dir(self, d: str):
        self.output_dir = d
        rec = [x for x in self.recent_dirs if os.path.normcase(x) != os.path.normcase(d)]
        self.recent_dirs = [d] + rec[:5]

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        try:
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            names = {f.name for f in fields(cls)}
            for k, v in raw.items():
                if k in names:
                    setattr(s, k, v)
        except (OSError, ValueError):
            pass
        return s

    def save(self):
        try:
            _atomic_write(SETTINGS_FILE, asdict(self))
        except OSError:
            pass


# --------------------------------------------------------------------------- historique

FINAL_STATES = {"done", "error", "canceled"}


@dataclass
class Item:
    url: str
    kind: str  # "video" | "audio"
    fmt: str
    quality: str
    output_dir: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    title: str = ""
    uploader: str = ""
    duration: float = 0
    thumbnail: str = ""
    playlist: str = ""
    status: str = "queued"  # queued|downloading|processing|done|error|canceled
    progress: float = 0.0
    filepath: str = ""
    filesize: int = 0
    bitrate: str = ""
    resolution: str = ""
    error: str = ""
    created: float = field(default_factory=time.time)

    @property
    def display_title(self) -> str:
        return self.title or self.url

    @classmethod
    def from_dict(cls, d: dict) -> "Item":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


def load_history() -> list[Item]:
    try:
        raw = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = []
    for d in raw:
        try:
            it = Item.from_dict(d)
        except TypeError:
            continue
        if it.status not in FINAL_STATES:  # téléchargement interrompu à la fermeture
            it.status = "canceled"
            it.error = "Interrompu"
        items.append(it)
    return items


def save_history(items):
    try:
        _atomic_write(HISTORY_FILE, [asdict(i) for i in items])
    except OSError:
        pass

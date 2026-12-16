"""Mise à jour de RedDL lui-même depuis les Releases GitHub.

Publication : une Release `vX.Y.Z` avec le fichier `RedDL-Setup-X.Y.Z.exe` en pièce jointe (voir publish.py).
L'application télécharge ce setup, le lance en mode silencieux et se ferme ; le setup remplace les fichiers
(réglages et historique conservés) puis relance RedDL.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from . import GITHUB_REPO, __version__
from .config import APP_DIR, FROZEN

API_LATEST = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases"
_HEADERS = {"User-Agent": f"RedDL/{__version__}", "Accept": "application/vnd.github+json"}


def _vt(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "0"))


def can_self_update() -> bool:
    """Uniquement pour la version installée (.exe), pas pour l'exécution depuis les sources."""
    return FROZEN and os.name == "nt"


def check() -> dict | None:
    """Retourne la nouvelle version disponible, ou None si RedDL est à jour."""
    req = urllib.request.Request(API_LATEST, headers=_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # aucune Release publiée pour l'instant
            return None
        raise
    version = (data.get("tag_name") or "").lstrip("vV")
    if not version or _vt(version) <= _vt(__version__):
        return None
    asset = next((a for a in data.get("assets", [])
                  if a["name"].lower().endswith(".exe") and "setup" in a["name"].lower()), None)
    if asset is None:
        return None
    digest = asset.get("digest") or ""
    return {
        "version": version,
        "url": asset["browser_download_url"],
        "name": asset["name"],
        "size": asset.get("size") or 0,
        "sha256": digest.split(":", 1)[1] if digest.startswith("sha256:") else "",
        "notes": (data.get("body") or "").strip(),
        "page": data.get("html_url") or RELEASES_PAGE,
    }


def installer_args() -> list[str]:
    """Arguments du setup : même dossier et même mode qu'aujourd'hui, sans nouveau raccourci Bureau."""
    pf = [os.environ.get(k, "") for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
    here = str(APP_DIR).lower()
    all_users = any(p and here.startswith(p.lower().rstrip("\\") + "\\") for p in pf)
    return ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/RESTARTAPP=1",
            "/ALLUSERS" if all_users else "/CURRENTUSER", f"/DIR={APP_DIR}", "/MERGETASKS=!desktopicon"]


def launch_installer(path: str):
    """Lance le setup en silencieux ; il ferme RedDL, s'installe au même endroit et le relance."""
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([path, *installer_args()], creationflags=flags, close_fds=True)


class CheckWorker(QThread):
    result = Signal(object, str)  # (infos ou None, message d'erreur)

    def run(self):
        try:
            self.result.emit(check(), "")
        except Exception as e:  # noqa: BLE001
            self.result.emit(None, str(e))


class DownloadWorker(QThread):
    progress = Signal(int, int)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, info: dict, parent=None):
        super().__init__(parent)
        self.info = info
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        dest = Path(tempfile.gettempdir()) / "RedDL-update" / self.info["name"]
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(self.info["url"], headers={"User-Agent": _HEADERS["User-Agent"]})
            h = hashlib.sha256()
            got = 0
            with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
                total = int(r.headers.get("Content-Length") or self.info["size"] or 0)
                while True:
                    if self._cancel:
                        raise InterruptedError
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    h.update(chunk)
                    got += len(chunk)
                    self.progress.emit(got, total)
            if total and got != total:
                raise RuntimeError("téléchargement incomplet")
            if self.info["sha256"] and h.hexdigest() != self.info["sha256"]:
                raise RuntimeError("le fichier téléchargé est corrompu")
            self.done.emit(str(dest))
        except InterruptedError:
            dest.unlink(missing_ok=True)
            self.failed.emit("")
        except Exception as e:  # noqa: BLE001
            dest.unlink(missing_ok=True)
            self.failed.emit(str(e))

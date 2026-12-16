"""Mise à jour du moteur yt-dlp sans réinstaller RedDL (fonctionne aussi dans la version .exe).

Les sites (YouTube surtout) changent souvent : une version figée de yt-dlp finit par ne plus marcher.
On télécharge donc la dernière version publiée sur PyPI dans %APPDATA%\\RedDL\\engine ; au démarrage
suivant, elle est chargée à la place de celle intégrée à l'application, si elle est plus récente.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from importlib import metadata

from .config import DATA_DIR

ENGINE_DIR = DATA_DIR / "engine"
STAGING_DIR = DATA_DIR / "engine.new"
STAMP_FILE = DATA_DIR / "engine_check.txt"
BROKEN_FILE = DATA_DIR / "engine_broken.txt"
_HEADERS = {"User-Agent": "RedDL-updater"}

BUNDLED = "0"          # version intégrée à l'application
ACTIVE_SOURCE = "app"  # "app" ou "update"


def _vt(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "0"))


def _read(path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _purge_modules():
    for m in list(sys.modules):
        if m == "yt_dlp" or m.startswith(("yt_dlp.", "yt_dlp_ejs")):
            del sys.modules[m]


def activate():
    """À appeler avant tout `import yt_dlp`."""
    global BUNDLED, ACTIVE_SOURCE
    try:
        BUNDLED = metadata.version("yt-dlp")
    except Exception:  # noqa: BLE001
        BUNDLED = "0"
    # une mise à jour téléchargée lors de la session précédente est mise en place maintenant
    if (STAGING_DIR / "version.txt").exists():
        try:
            shutil.rmtree(ENGINE_DIR, ignore_errors=True)
            STAGING_DIR.rename(ENGINE_DIR)
        except OSError:
            pass
    ver = _read(ENGINE_DIR / "version.txt")
    if not ver or _vt(ver) <= _vt(BUNDLED):
        return
    sys.path.insert(0, str(ENGINE_DIR))
    try:
        import yt_dlp  # noqa: F401
        if _vt(yt_dlp.version.__version__) != _vt(ver):
            raise ImportError("la version chargée n'est pas celle attendue")
        ACTIVE_SOURCE = "update"
    except Exception:  # noqa: BLE001 - la mise à jour est inutilisable : on revient à la version intégrée
        sys.path.remove(str(ENGINE_DIR))
        _purge_modules()
        shutil.rmtree(ENGINE_DIR, ignore_errors=True)
        try:
            BROKEN_FILE.write_text(ver, encoding="utf-8")
        except OSError:
            pass


def current_version() -> str:
    import yt_dlp
    return yt_dlp.version.__version__


def last_check_age() -> float:
    try:
        return time.time() - float(_read(STAMP_FILE) or 0)
    except ValueError:
        return float("inf")


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def _wheel(name: str, version: str) -> bytes:
    meta = json.loads(_get(f"https://pypi.org/pypi/{name}/{version}/json"))
    for u in meta.get("urls", []):
        if u.get("packagetype") == "bdist_wheel" and u["filename"].endswith("-py3-none-any.whl"):
            data = _get(u["url"])
            if hashlib.sha256(data).hexdigest() != u["digests"]["sha256"]:
                raise RuntimeError(f"Fichier corrompu ({u['filename']})")
            return data
    raise RuntimeError(f"Aucun paquet compatible pour {name} {version}")


def update() -> tuple[bool, str]:
    """Télécharge la dernière version si besoin. Retourne (nouvelle_version_prête, message)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    info = json.loads(_get("https://pypi.org/pypi/yt-dlp/json"))["info"]
    STAMP_FILE.write_text(str(time.time()), encoding="utf-8")
    latest = info["version"]
    cur = current_version()
    pending = _read(STAGING_DIR / "version.txt")
    if _vt(latest) <= _vt(cur):
        return False, f"Le moteur est à jour (yt-dlp {cur})."
    if pending and _vt(pending) >= _vt(latest):
        return True, f"yt-dlp {pending} est prêt : redémarrez RedDL pour l'utiliser."
    if _read(BROKEN_FILE) == latest:
        return False, f"yt-dlp {latest} n'est pas compatible avec cette version de RedDL."

    ejs = None  # yt-dlp impose une version précise de ses scripts JavaScript (yt-dlp-ejs)
    for req in info.get("requires_dist") or []:
        m = re.match(r"yt-dlp-ejs\s*==\s*([\w.]+)", req)
        if m:
            ejs = m.group(1)
    shutil.rmtree(STAGING_DIR, ignore_errors=True)
    tmp = DATA_DIR / "engine.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for name, ver in [("yt-dlp", latest)] + ([("yt-dlp-ejs", ejs)] if ejs else []):
        zipfile.ZipFile(io.BytesIO(_wheel(name, ver))).extractall(tmp)
    (tmp / "version.txt").write_text(latest, encoding="utf-8")
    tmp.rename(STAGING_DIR)
    return True, f"yt-dlp {latest} téléchargé : il sera utilisé au prochain démarrage de RedDL."

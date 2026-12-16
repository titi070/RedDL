"""Construit la version portable de RedDL (aucune installation requise sur le PC cible).

    .venv\\Scripts\\python.exe build.py

Résultat :
    dist\\RedDL\\RedDL.exe            l'application (dossier à copier tel quel)
    dist\\RedDL\\bin\\                 ffmpeg.exe, ffprobe.exe, node.exe
    dist\\RedDL-portable-win64.zip    le même dossier, compressé
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
WORK = ROOT / "build"
APP = DIST / "RedDL"
ASSETS = ROOT / "assets"

sys.path.insert(0, str(ROOT))
from reddl import __version__  # noqa: E402


def find_tool(name: str, extra: list[str]) -> Path:
    """Trouve le vrai binaire (pas un « shim » Chocolatey/Scoop) d'un outil."""
    for c in extra:
        p = Path(os.path.expandvars(c))
        if p.exists():
            return p
    w = shutil.which(name)
    if not w:
        sys.exit(f"Introuvable : {name}. Installez-le ou indiquez son chemin dans build.py.")
    return Path(w)


FFMPEG_DIRS = [r"%ProgramData%\chocolatey\lib\ffmpeg\tools\ffmpeg\bin",
               r"%USERPROFILE%\scoop\apps\ffmpeg\current\bin"]


def make_icon(path: Path):
    """Icône .ico multi-tailles (PNG) générée à partir du logo dessiné par l'application."""
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QGuiApplication
    from reddl.style import app_icon
    _app = QGuiApplication.instance() or QGuiApplication([])
    icon = app_icon()
    sizes = [16, 24, 32, 48, 64, 128, 256]
    blobs = []
    for s in sizes:
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        icon.pixmap(s, s).toImage().save(buf, "PNG")
        blobs.append(bytes(buf.data()))
    out = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    for s, b in zip(sizes, blobs):
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(b), offset)
        offset += len(b)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(out + b"".join(blobs))
    (path.parent / "logo.png").write_bytes(blobs[-1])  # logo du README


def version_file(path: Path):
    v = tuple(int(x) for x in __version__.split(".")) + (0,) * (4 - len(__version__.split(".")))
    path.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040C04B0', [
      StringStruct('FileDescription', 'RedDL - Téléchargeur audio et vidéo'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('InternalName', 'RedDL'),
      StringStruct('OriginalFilename', 'RedDL.exe'),
      StringStruct('ProductName', 'RedDL'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [0x040C, 1200])])])
""", encoding="utf-8")


LISEZMOI = """RedDL {version} - Téléchargeur audio et vidéo (version portable)
====================================================================

Aucune installation n'est nécessaire : tout est inclus (Python, interface, yt-dlp,
ffmpeg et Node.js). Windows 10 ou 11, 64 bits.

INSTALLATION
  - Avec l'installateur : lancez RedDL-Setup-{version}.exe et suivez l'assistant.
    RedDL apparaît dans le menu Démarrer (et sur le Bureau si vous l'avez coché).
    Désinstallation : Paramètres Windows > Applications > RedDL.
  - Version portable (zip) : extrayez le dossier « RedDL » où vous voulez et lancez RedDL.exe.

  Windows peut afficher « Windows a protégé votre ordinateur » (application non signée) :
  cliquez sur « Informations complémentaires » puis « Exécuter quand même ».

UTILISATION

  Copiez le lien d'une vidéo, cliquez sur « Coller le lien » (ou Ctrl+V) et choisissez
  Vidéo ou Audio, la qualité, le format et le dossier.

IMPORTANT
  - RedDL.exe a besoin des dossiers _internal et bin qui sont à côté de lui.
  - Le moteur de téléchargement (yt-dlp) se met à jour tout seul une fois par jour
    (Outils > Paramètres > Rechercher une mise à jour pour le faire à la main).
  - Vos réglages et l'historique sont dans %APPDATA%\\RedDL.
  - En cas de problème : menu Démarrer > « RedDL - Tester RedDL (diagnostic) »
    (ou « Tester RedDL.bat » dans le dossier) ; le rapport s'ouvre dans le Bloc-notes.

Ne téléchargez que des contenus dont vous détenez les droits ou pour lesquels vous avez
l'autorisation.

LOGICIELS INCLUS
  - yt-dlp (Unlicense)            https://github.com/yt-dlp/yt-dlp
  - FFmpeg (GPL v3, build gyan.dev) https://ffmpeg.org  -  sources : https://www.gyan.dev/ffmpeg/builds/
  - Node.js (MIT, voir bin\\LICENSE-node.txt) https://nodejs.org
  - Qt / PySide6 (LGPL v3)         https://www.qt.io
  - Python (PSF)                   https://www.python.org
"""

TEST_BAT = r"""@echo off
rem Vérifie que RedDL fonctionne sur ce PC (analyse + téléchargement MP3 et MP4 d'une vidéo de 19 s).
set "OUT=%TEMP%\RedDL-test"
echo Test en cours, patientez (environ 30 secondes)...
"%~dp0RedDL.exe" --selftest "%OUT%"
start "" notepad "%OUT%\selftest.txt"
"""


def main():
    ffmpeg = find_tool("ffmpeg", [d + r"\ffmpeg.exe" for d in FFMPEG_DIRS])
    ffprobe = ffmpeg.with_name("ffprobe.exe")
    node = find_tool("node", [r"%ProgramFiles%\nodejs\node.exe"])
    print("ffmpeg :", ffmpeg, "\nffprobe:", ffprobe, "\nnode   :", node)

    ico = ASSETS / "reddl.ico"
    make_icon(ico)
    WORK.mkdir(exist_ok=True)
    vfile = WORK / "version_info.txt"
    version_file(vfile)
    entry = WORK / "RedDL.py"
    entry.write_text("from reddl.__main__ import main\nmain()\n", encoding="utf-8")

    shutil.rmtree(APP, ignore_errors=True)
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir",
        "--name", "RedDL", "--icon", str(ico), "--version-file", str(vfile),
        "--distpath", str(DIST), "--workpath", str(WORK / "pyi"), "--specpath", str(WORK),
        "--paths", str(ROOT),
        "--collect-submodules", "reddl",
        "--collect-submodules", "yt_dlp", "--collect-all", "yt_dlp_ejs",
        "--copy-metadata", "yt-dlp", "--copy-metadata", "yt-dlp-ejs",
        "--hidden-import", "PySide6.QtNetwork",
        # modules Python standard que de futures versions de yt-dlp pourraient utiliser
        *sum([["--hidden-import", m] for m in (
            "sqlite3", "xml.etree.ElementTree", "hmac", "secrets", "uuid", "ctypes.wintypes",
            "http.cookiejar", "netrc", "getpass", "zipimport", "tarfile", "lzma", "bz2", "zlib",
            "asyncio", "concurrent.futures", "unicodedata", "html.parser", "email.utils")], []),
        "--exclude-module", "tkinter", "--exclude-module", "PyInstaller",
        *sum([["--exclude-module", m] for m in (
            "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
            "PySide6.Qt3DCore", "PySide6.QtPdf", "PySide6.QtMultimedia", "PySide6.QtCharts")], []),
        str(entry),
    ]
    subprocess.run(cmd, check=True, cwd=ROOT)

    binp = APP / "bin"
    binp.mkdir(exist_ok=True)
    for src in (ffmpeg, ffprobe, node):
        shutil.copy2(src, binp / src.name.lower())
    lic = node.parent / "LICENSE"
    if lic.exists():
        shutil.copy2(lic, binp / "LICENSE-node.txt")
    (APP / "LISEZMOI.txt").write_text(LISEZMOI.format(version=__version__), encoding="utf-8-sig")
    (APP / "Tester RedDL.bat").write_text(TEST_BAT, encoding="cp850")

    zpath = DIST / "RedDL-portable-win64.zip"
    zpath.unlink(missing_ok=True)
    print("Compression…")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(APP.rglob("*")):
            if f.is_file():
                z.write(f, Path("RedDL") / f.relative_to(APP))
    size = sum(f.stat().st_size for f in APP.rglob("*") if f.is_file())
    print(f"\nOK  {APP}  ({size / 1e6:.0f} Mo)\n    {zpath}  ({zpath.stat().st_size / 1e6:.0f} Mo)")

    iscc = next((p for p in map(lambda c: Path(os.path.expandvars(c)), ISCC_PATHS) if p.exists()), None)
    if not iscc:
        print("\nInno Setup introuvable : installateur non créé (winget install JRSoftware.InnoSetup).")
        return
    print("Création de l'installateur…")
    subprocess.run([str(iscc), "/Q", f"/DAppVersion={__version__}", str(ROOT / "installer" / "RedDL.iss")],
                   check=True)
    setup = DIST / f"RedDL-Setup-{__version__}.exe"
    print(f"    {setup}  ({setup.stat().st_size / 1e6:.0f} Mo)")


ISCC_PATHS = [r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe", r"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe",
              r"%ProgramFiles%\Inno Setup 6\ISCC.exe"]


if __name__ == "__main__":
    main()

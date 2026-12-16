"""Point d'entrée : python -m reddl   (ou RedDL.exe)

RedDL.exe --selftest <dossier> [url]  vérifie sans interface que tout fonctionne (analyse, MP3, MP4)
et écrit le rapport dans <dossier>\\selftest.txt.
"""
import os
import sys
import traceback


def _fix_std_streams(log_path):
    # Sans console (pythonw / .exe fenêtré) sys.stdout et sys.stderr valent None : yt-dlp planterait
    # au premier avertissement. On les redirige vers un fichier journal.
    if sys.stdout is None or sys.stderr is None:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            f = open(log_path, "w", encoding="utf-8", errors="replace", buffering=1)
        except OSError:
            f = open(os.devnull, "w", encoding="utf-8")
        if sys.stdout is None:
            sys.stdout = f
        if sys.stderr is None:
            sys.stderr = f


def selftest(outdir, url="https://www.youtube.com/watch?v=jNQXAC9IVRw"):
    import shutil
    import time
    from .config import BIN_DIR, FROZEN, Item, Settings
    from . import engine, updater
    import yt_dlp

    os.makedirs(outdir, exist_ok=True)
    lines = []

    def log(*a):
        lines.append(" ".join(str(x) for x in a))
        with open(os.path.join(outdir, "selftest.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    s = Settings()
    log("frozen:", FROZEN, "| bin:", BIN_DIR, "exists:", BIN_DIR.exists())
    log("yt-dlp:", yt_dlp.version.__version__, "| source:", updater.ACTIVE_SOURCE, "| intégrée:", updater.BUNDLED)
    log("ffmpeg:", s.ffmpeg_location(), "| ffprobe:", s.ffprobe_exe())
    log("js:", engine._js_runtimes(), "| PATH ffmpeg:", shutil.which("ffmpeg"), "| PATH node:", shutil.which("node"))
    ok = True
    try:
        t = time.time()
        a = engine.analyze(url, s)
        log(f"analyse OK ({time.time() - t:.1f} s):", a["title"], "|", a["uploader"], "|", a["duration"], "s")
    except Exception as e:  # noqa: BLE001
        log("analyse ÉCHEC:", engine.clean_error(e))
        return 1
    for kind, fmt, q in [("audio", "mp3", "high"), ("video", "mp4", "360")]:
        it = Item(url=url, kind=kind, fmt=fmt, quality=q, output_dir=outdir)
        w = engine.DownloadWorker(it, s, a["raw"] if kind == "audio" else None)
        res = {}
        w.done.connect(lambda _i, r: res.update(r))
        w.failed.connect(lambda _i, e: res.update(error=e))
        t = time.time()
        w.run()
        if "error" in res:
            ok = False
            log(f"{fmt} ÉCHEC:", res["error"])
        else:
            log(f"{fmt} OK ({time.time() - t:.1f} s):", os.path.basename(res["filepath"]), res["filesize"],
                "octets", res.get("bitrate") or res.get("resolution"))
    log("RÉSULTAT:", "TOUT FONCTIONNE" if ok else "ÉCHEC")
    return 0 if ok else 1


def main():
    from .config import DATA_DIR
    _fix_std_streams(DATA_DIR / "console.log")

    from . import updater
    updater.activate()  # avant tout import de yt_dlp

    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(*sys.argv[2:4]))

    if os.name == "nt":
        try:  # icône propre dans la barre des tâches
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RedDL.Downloader")
        except Exception:  # noqa: BLE001
            pass

    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication, QMessageBox

    from . import APP_NAME, style

    app = QApplication(sys.argv)

    def excepthook(etype, value, tb):
        text = "".join(traceback.format_exception(etype, value, tb))
        try:
            with open(DATA_DIR / "error.log", "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            pass
        QMessageBox.critical(None, APP_NAME, f"Une erreur inattendue est survenue :\n\n{value}\n\n"
                             f"Détails enregistrés dans :\n{DATA_DIR / 'error.log'}")

    sys.excepthook = excepthook

    from .main_window import MainWindow

    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in [
        (QPalette.Window, style.BG), (QPalette.WindowText, style.TEXT), (QPalette.Base, style.SURFACE),
        (QPalette.AlternateBase, style.HOVER), (QPalette.Text, style.TEXT), (QPalette.Button, "#333333"),
        (QPalette.ButtonText, style.TEXT), (QPalette.Highlight, style.ACCENT),
        (QPalette.HighlightedText, "#ffffff"), (QPalette.ToolTipBase, "#2c2c2c"),
        (QPalette.ToolTipText, style.TEXT), (QPalette.PlaceholderText, style.MUTED),
    ]:
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    qss = style.QSS
    try:  # coche blanche pour les cases cochées
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        check = DATA_DIR / "check.svg"
        check.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 '
                         '6-7" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" '
                         'stroke-linejoin="round"/></svg>', encoding="utf-8")
        qss += f'\nQCheckBox::indicator:checked {{ image: url("{check.as_posix()}"); }}'
    except OSError:
        pass
    app.setStyleSheet(qss)
    app.setWindowIcon(style.app_icon())

    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

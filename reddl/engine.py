"""Moteur : analyse des liens et téléchargements via yt-dlp, exécutés dans des QThread."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import yt_dlp
from yt_dlp.utils import DownloadCancelled
from PySide6.QtCore import QThread, Signal

from .config import AUDIO_BITRATES, LOSSLESS_AUDIO, Item, Settings, bundled_tool

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

THUMB_EMBEDDABLE = {"mp3", "m4a", "opus", "ogg", "flac", "mp4", "mkv"}

PP_LABELS = [
    ("Merger", "Fusion audio + vidéo…"),
    ("ExtractAudio", "Conversion en {fmt}…"),
    ("VideoRemuxer", "Conversion en {fmt}…"),
    ("Metadata", "Écriture des métadonnées…"),
    ("EmbedThumbnail", "Ajout de la pochette…"),
    ("Fixup", "Finalisation…"),
]


class _Logger:
    def __init__(self):
        self.warnings: list[str] = []

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        self.warnings.append(_ANSI.sub("", str(msg)))

    def error(self, msg):
        pass


def clean_error(exc) -> str:
    msg = _ANSI.sub("", str(exc)).strip()
    msg = re.sub(r"^ERROR:\s*", "", msg)
    msg = re.sub(r"^\[[^\]]+\]\s*[\w-]+:\s*", "", msg)
    low = msg.lower()
    if "sign in to confirm" in low and "bot" in low:
        return ("YouTube demande une vérification anti-robot. Choisissez un navigateur où vous êtes "
                "connecté dans Paramètres › Cookies, puis réessayez.")
    if "sign in to confirm your age" in low or "age-restricted" in low:
        return "Vidéo soumise à une limite d'âge : connectez un navigateur dans Paramètres › Cookies."
    if "private video" in low:
        return "Vidéo privée : connectez le navigateur du compte qui y a accès (Paramètres › Cookies)."
    if "members-only" in low or "join this channel" in low:
        return "Contenu réservé aux membres : connectez votre navigateur (Paramètres › Cookies)."
    if "unsupported url" in low:
        return "Ce lien n'est pas pris en charge."
    if "video unavailable" in low or "this video is not available" in low:
        return "Vidéo indisponible."
    if "ffmpeg" in low and ("not found" in low or "not installed" in low):
        return "ffmpeg est introuvable : indiquez son emplacement dans les Paramètres."
    if any(k in low for k in ("getaddrinfo", "timed out", "unable to download webpage", "connection")):
        return "Problème de connexion réseau : " + msg.splitlines()[0][:200]
    first = msg.splitlines()[0] if msg else "Erreur inconnue"
    return first[:300]


def _js_runtimes() -> dict:
    """Moteur JavaScript requis par YouTube : celui fourni dans bin\\ en priorité, sinon celui du PC."""
    found = {}
    for name in ("deno", "node", "bun"):
        exe = bundled_tool(name)
        if exe:
            found[name] = {"path": exe}
        elif shutil.which(name):
            found[name] = {}
    return found or {"deno": {}}


def base_opts(settings: Settings, logger: _Logger) -> dict:
    o = {
        "quiet": True,
        "no_warnings": False,
        "noprogress": True,
        "logger": logger,
        "windowsfilenames": True,
        "socket_timeout": 30,
        "retries": 5,
        "fragment_retries": 5,
        "js_runtimes": _js_runtimes(),
    }
    ff = settings.ffmpeg_location()
    if ff:
        o["ffmpeg_location"] = ff
    if settings.cookies_browser:
        o["cookiesfrombrowser"] = (settings.cookies_browser, None, None, None)
    return o


def pick_thumbnail(info: dict) -> str:
    best, best_score = "", None
    for t in info.get("thumbnails") or []:
        url, w = t.get("url"), t.get("width")
        if not url or not w:
            continue
        score = abs(w - 320)
        if best_score is None or score < best_score:
            best, best_score = url, score
    if best:
        return best
    if info.get("thumbnail"):
        return info["thumbnail"]
    thumbs = [t.get("url") for t in info.get("thumbnails") or [] if t.get("url")]
    return thumbs[-1] if thumbs else ""


def _meta(info: dict) -> dict:
    return {
        "title": info.get("title") or "",
        "uploader": info.get("uploader") or info.get("channel") or info.get("creator") or "",
        "duration": info.get("duration") or 0,
        "thumbnail": pick_thumbnail(info),
        "url": info.get("webpage_url") or info.get("original_url") or info.get("url") or "",
    }


# --------------------------------------------------------------------------- analyse

def analyze(url: str, settings: Settings, noplaylist: bool = False) -> dict:
    logger = _Logger()
    opts = base_opts(settings, logger) | {
        "extract_flat": "in_playlist",
        "noplaylist": noplaylist,
        "skip_download": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        raw = ydl.extract_info(url, download=False, process=False)
        hops = 0
        while raw.get("_type") in ("url", "url_transparent") and hops < 5:
            raw = ydl.extract_info(raw["url"], download=False, process=False, ie_key=raw.get("ie_key"))
            hops += 1

    kind = raw.get("_type", "video")
    if kind in ("playlist", "multi_video"):
        entries = []
        for e in raw.get("entries") or []:
            if not e:
                continue
            m = _meta(e)
            if not m["url"]:
                continue
            m["raw"] = e if e.get("formats") else None
            entries.append(m)
            if len(entries) >= 5000:
                break
        meta = _meta(raw)
        return {
            "type": "playlist",
            "title": meta["title"] or "Playlist",
            "uploader": meta["uploader"],
            "thumbnail": meta["thumbnail"] or (entries[0]["thumbnail"] if entries else ""),
            "entries": entries,
        }
    meta = _meta(raw)
    meta["url"] = meta["url"] or url
    return meta | {"type": "video", "formats": raw.get("formats") or [], "raw": raw, "time": time.time()}


def _fmt_size(f: dict, duration: float) -> float:
    s = f.get("filesize") or f.get("filesize_approx")
    if not s and f.get("tbr") and duration:
        s = f["tbr"] * 125 * duration
    return s or 0


def video_choices(formats: list[dict], duration: float) -> list[tuple[int, float]]:
    """Hauteurs disponibles (décroissantes) avec une taille estimée (vidéo + meilleur audio)."""
    audio = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    best_audio = max((_fmt_size(f, duration) for f in audio), default=0)
    by_h: dict[int, float] = {}
    for f in formats:
        h = f.get("height")
        if not h or f.get("vcodec") in (None, "none"):
            continue
        size = _fmt_size(f, duration)
        if f.get("acodec") in (None, "none"):
            size += best_audio
        by_h[h] = max(by_h.get(h, 0), size)
    return sorted(by_h.items(), reverse=True)


# --------------------------------------------------------------------------- téléchargement

def build_download_opts(item: Item, settings: Settings, logger: _Logger) -> dict:
    o = base_opts(settings, logger)
    o.update({
        "paths": {"home": item.output_dir},
        "outtmpl": {"default": settings.filename_template or "%(title)s.%(ext)s"},
        "noplaylist": True,
        "continuedl": True,
        "concurrent_fragment_downloads": 4,
    })
    pps: list[dict] = []
    if item.kind == "audio":
        o["format"] = "bestaudio/best"
        codec = {"ogg": "vorbis"}.get(item.fmt, item.fmt)
        quality = "0" if item.fmt in LOSSLESS_AUDIO else AUDIO_BITRATES.get(item.quality, "0")
        pps.append({"key": "FFmpegExtractAudio", "preferredcodec": codec, "preferredquality": quality})
    else:
        sort = [] if item.quality == "best" else [f"res:{item.quality}"]
        if item.fmt == "mp4":
            sort += ["vcodec:h264", "ext:mp4:m4a"]
        elif item.fmt == "webm":
            sort += ["vcodec:vp9", "ext:webm:webm"]
        o["format"] = "bv*+ba/b"
        o["format_sort"] = sort
        o["merge_output_format"] = item.fmt
        if item.fmt in ("mp4", "mkv"):
            pps.append({"key": "FFmpegVideoRemuxer", "preferedformat": item.fmt})
    if settings.embed_metadata:
        pps.append({"key": "FFmpegMetadata", "add_metadata": True, "add_chapters": True})
    if settings.embed_thumbnail and item.fmt in THUMB_EMBEDDABLE:
        o["writethumbnail"] = True
        pps.insert(0, {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"})
        pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
    o["postprocessors"] = pps
    return o


def collect_files(info: dict, fmt: str) -> list[str]:
    out: list[str] = []

    def visit(i):
        if not i:
            return
        if i.get("_type") in ("playlist", "multi_video"):
            for e in i.get("entries") or []:
                visit(e)
            return
        cands = [rd.get("filepath") or rd.get("_filename") for rd in i.get("requested_downloads") or []]
        cands = [c for c in cands if c] or [i.get("filepath") or i.get("_filename")]
        for c in cands:
            if not c:
                continue
            p = Path(c)
            if not p.exists() and p.with_suffix("." + fmt).exists():
                p = p.with_suffix("." + fmt)
            if p.exists() and str(p) not in out:
                out.append(str(p))

    visit(info)
    return out


def probe(path: str, ffprobe: str | None) -> dict:
    if not ffprobe:
        return {}
    try:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries",
             "format=duration,bit_rate:stream=codec_type,height,bit_rate:stream_disposition=attached_pic",
             "-of", "json", path],
            capture_output=True, text=True, timeout=30, creationflags=_CREATE_NO_WINDOW,
            encoding="utf-8", errors="replace",
        )
        return json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def describe_file(path: str, kind: str, ffprobe: str | None) -> dict:
    res = {"filepath": path, "filesize": 0, "bitrate": "", "resolution": "", "duration": 0}
    try:
        res["filesize"] = os.path.getsize(path)
    except OSError:
        pass
    j = probe(path, ffprobe)
    fmt = j.get("format") or {}
    streams = [s for s in j.get("streams") or []
               if not (s.get("disposition") or {}).get("attached_pic")]  # ignore la pochette
    try:
        res["duration"] = float(fmt.get("duration") or 0)
    except ValueError:
        pass
    if kind == "video":
        hs = [s.get("height") for s in streams if s.get("codec_type") == "video" and s.get("height")]
        if hs:
            res["resolution"] = f"{max(hs)}p"
    else:
        br = next((s.get("bit_rate") for s in streams if s.get("codec_type") == "audio" and s.get("bit_rate")), None)
        br = br or fmt.get("bit_rate")
        try:
            if br:
                res["bitrate"] = f"{round(int(br) / 1000)}k"
        except ValueError:
            pass
    return res


class UpdateWorker(QThread):
    result = Signal(bool, str)  # (nouvelle version prête, message)

    def run(self):
        from . import updater
        try:
            self.result.emit(*updater.update())
        except Exception as e:  # noqa: BLE001
            self.result.emit(False, f"Impossible de vérifier les mises à jour ({clean_error(e)}).")


class AnalyzeWorker(QThread):
    ok = Signal(str, object)
    failed = Signal(str, str)

    def __init__(self, item_id: str, url: str, settings: Settings, noplaylist: bool, parent=None):
        super().__init__(parent)
        self.item_id, self.url, self.settings, self.noplaylist = item_id, url, settings, noplaylist

    def run(self):
        try:
            self.ok.emit(self.item_id, analyze(self.url, self.settings, self.noplaylist))
        except Exception as e:  # noqa: BLE001 - toute erreur est affichée dans la ligne
            self.failed.emit(self.item_id, clean_error(e))


class DownloadWorker(QThread):
    meta = Signal(str, dict)
    progress = Signal(str, dict)
    stage = Signal(str, str)
    done = Signal(str, dict)
    failed = Signal(str, str)
    canceled = Signal(str)
    ended = Signal(str)

    def __init__(self, item: Item, settings: Settings, raw: dict | None = None, parent=None):
        super().__init__(parent)
        self.item = Item.from_dict(item.__dict__.copy())
        self.settings = settings
        self.raw = raw
        self._cancel = False
        self._meta_sent = bool(item.title and item.thumbnail)
        self._parts: dict[str, tuple[float, float]] = {}
        self._finished_parts: set[str] = set()
        self._last = 0.0
        self._stage = ""

    def cancel(self):
        self._cancel = True

    # ----------------------------------------------------------------- hooks yt-dlp
    def _hook(self, d: dict):
        if self._cancel:
            raise DownloadCancelled()
        info = d.get("info_dict") or {}
        if not self._meta_sent and info:
            self._meta_sent = True
            self.meta.emit(self.item.id, _meta(info))
        status = d.get("status")
        fn = d.get("filename") or d.get("tmpfilename") or "?"
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            self._parts[fn] = (d.get("downloaded_bytes") or 0, total)
        elif status == "finished":
            tot = d.get("total_bytes") or d.get("downloaded_bytes") or self._parts.get(fn, (0, 0))[1]
            self._parts[fn] = (tot, tot)
            self._finished_parts.add(fn)
        else:
            return
        now = time.monotonic()
        if status == "downloading" and now - self._last < 0.2:
            return
        self._last = now

        n_parts = max(len(info.get("requested_formats") or []), 1)
        done_bytes = sum(p[0] for p in self._parts.values())
        expected = 0.0
        req = info.get("requested_formats") or []
        if req and all(f.get("filesize") or f.get("filesize_approx") for f in req):
            expected = sum(f.get("filesize") or f.get("filesize_approx") for f in req)
        if expected:
            frac = done_bytes / expected
            total_bytes = expected
        else:
            cur = self._parts.get(fn, (0, 0))
            cur_frac = (cur[0] / cur[1]) if cur[1] else 0
            finished = len(self._finished_parts - {fn})
            frac = (finished + (1 if fn in self._finished_parts else cur_frac)) / n_parts
            total_bytes = sum(p[1] for p in self._parts.values())
        self.progress.emit(self.item.id, {
            "frac": max(0.0, min(frac, 1.0)),
            "downloaded": done_bytes,
            "total": total_bytes,
            "speed": d.get("speed") or 0,
            "eta": d.get("eta"),
        })

    def _pp_hook(self, d: dict):
        if self._cancel:
            raise DownloadCancelled()
        if d.get("status") != "started":
            return
        name = d.get("postprocessor") or ""
        for key, label in PP_LABELS:
            if key in name:
                text = label.format(fmt=self.item.fmt.upper())
                if text != self._stage:
                    self._stage = text
                    self.stage.emit(self.item.id, text)
                return

    # ----------------------------------------------------------------- exécution
    def run(self):
        logger = _Logger()
        try:
            Path(self.item.output_dir).mkdir(parents=True, exist_ok=True)
            opts = build_download_opts(self.item, self.settings, logger)
            opts["progress_hooks"] = [self._hook]
            opts["postprocessor_hooks"] = [self._pp_hook]
            info = None
            for attempt in range(3):
                try:
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        if self.raw:
                            raw, self.raw = self.raw, None
                            info = ydl.process_ie_result(raw, download=True)
                        else:
                            info = ydl.extract_info(self.item.url, download=True)
                    break
                except yt_dlp.utils.DownloadError as e:
                    # YouTube renvoie parfois une vérification anti-robot passagère : on réessaie.
                    if attempt == 2 or self._cancel or "confirm you" not in str(e).lower() \
                            or "age" in str(e).lower():
                        raise
                    for _ in range(int(4 * (attempt + 1) / 0.25)):
                        if self._cancel:
                            raise DownloadCancelled() from None
                        time.sleep(0.25)
            if self._cancel:
                self.canceled.emit(self.item.id)
                return
            files = collect_files(info or {}, self.item.fmt)
            if not files:
                raise RuntimeError("Le fichier téléchargé est introuvable.")
            res = describe_file(files[0], self.item.kind, self.settings.ffprobe_exe())
            if not self._meta_sent and info:
                res |= {k: v for k, v in _meta(info).items() if v and k != "url"}
            self.done.emit(self.item.id, res)
        except DownloadCancelled:
            self.canceled.emit(self.item.id)
        except Exception as e:  # noqa: BLE001
            if self._cancel:
                self.canceled.emit(self.item.id)
            else:
                self.failed.emit(self.item.id, clean_error(e))
        finally:
            self.ended.emit(self.item.id)

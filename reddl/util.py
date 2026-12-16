"""Petites fonctions de formatage (unités françaises)."""
from __future__ import annotations

import re

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def extract_urls(text: str) -> list[str]:
    seen, out = set(), []
    for u in _URL_RE.findall(text or ""):
        u = u.rstrip(").,;]")
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def _dec(x: float, digits=1) -> str:
    s = f"{x:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{x:.0f}"
    return s.replace(".", ",")


def fmt_size(n: float | None) -> str:
    if not n:
        return ""
    n = float(n)
    for unit in ("o", "Ko", "Mo", "Go"):
        if n < 1000 or unit == "Go":
            return f"{_dec(n, 0 if unit in ('o', 'Ko') else 1)} {unit}"
        n /= 1024
    return ""


def fmt_speed(bps: float | None) -> str:
    return f"{fmt_size(bps)}/s" if bps else ""


def fmt_duration(sec: float | None) -> str:
    if not sec:
        return ""
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fmt_eta(sec: float | None) -> str:
    if sec is None or sec < 0:
        return ""
    sec = int(sec)
    if sec < 60:
        return f"{sec} s restantes"
    m, s = divmod(sec, 60)
    if m < 60:
        return f"{m} min {s:02d} s restantes"
    h, m = divmod(m, 60)
    return f"{h} h {m:02d} min restantes"


def safe_folder_name(name: str) -> str:
    name = _BAD_CHARS.sub("_", name or "").strip().rstrip(".")
    return name[:120] or "Playlist"

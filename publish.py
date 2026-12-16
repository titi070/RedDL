"""Publie la version courante de RedDL sur GitHub.

    .venv\\Scripts\\python.exe build.py      # construit dist\\RedDL-Setup-X.Y.Z.exe
    .venv\\Scripts\\python.exe publish.py    # pousse le code et crée la Release vX.Y.Z

La Release reçoit le setup et le zip portable ; les notes sont tirées de CHANGELOG.md.
Dès qu'elle est publiée, les RedDL installés proposent la mise à jour au démarrage.
L'authentification réutilise les identifiants Git de Windows (Git Credential Manager).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from reddl import GITHUB_REPO, __version__  # noqa: E402

OWNER = GITHUB_REPO.split("/")[0]
TAG = f"v{__version__}"


def git(*args, capture=True) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=capture, text=True, check=True)
    return (r.stdout or "").strip()


def token() -> str:
    r = subprocess.run(["git", "credential", "fill"], input=f"protocol=https\nhost=github.com\nusername={OWNER}\n\n",
                       capture_output=True, text=True, check=True)
    for line in r.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    sys.exit(f"Aucun identifiant GitHub pour {OWNER} : connectez-vous avec\n"
             f"  git credential-manager github login --username {OWNER}")


def api(method: str, url: str, tok: str, data=None, content_type="application/json"):
    body = json.dumps(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, data=body, method=method, headers={
        "Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
        "User-Agent": "RedDL-publish", "Content-Type": content_type})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)


def release_notes() -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(rf"^## \[?{re.escape(__version__)}\]?.*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    notes = m.group(1).strip() if m else ""
    return notes + ("\n\n" if notes else "") + (
        "### Installation\n"
        f"Téléchargez **RedDL-Setup-{__version__}.exe** ci-dessous et lancez-le (Windows 10/11 64 bits, "
        "rien d'autre à installer).\n"
        "Si RedDL est déjà installé, il propose cette mise à jour tout seul au démarrage.")


def main():
    setup = ROOT / "dist" / f"RedDL-Setup-{__version__}.exe"
    portable = ROOT / "dist" / "RedDL-portable-win64.zip"
    if not setup.exists():
        sys.exit(f"{setup.name} introuvable : lancez d'abord build.py")
    if git("status", "--porcelain"):
        sys.exit("Des modifications ne sont pas commitées : faites un commit avant de publier.")

    tok = token()
    base = f"https://api.github.com/repos/{GITHUB_REPO}"
    try:
        api("GET", f"{base}/releases/tags/{TAG}", tok)
        sys.exit(f"La Release {TAG} existe déjà : augmentez __version__ dans reddl/__init__.py.")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise

    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    print(f"Envoi du code ({branch})…")
    git("push", "origin", branch, capture=False)
    rel = api("POST", f"{base}/releases", tok, {
        "tag_name": TAG, "target_commitish": git("rev-parse", "HEAD"), "name": f"RedDL {__version__}",
        "body": release_notes(), "draft": False, "prerelease": False, "make_latest": "true"})
    upload = rel["upload_url"].split("{")[0]
    for f in (setup, portable):
        if f.exists():
            print(f"Envoi de {f.name} ({f.stat().st_size / 1e6:.0f} Mo)…")
            api("POST", f"{upload}?name={f.name}", tok, f.read_bytes(), "application/octet-stream")
    print(f"\nPublié : {rel['html_url']}")


if __name__ == "__main__":
    main()

# RedDL — contexte du projet

Ce fichier donne tout le contexte nécessaire pour reprendre le projet (Claude Code, VS Code, ou un humain).
Langue du projet : **français** (interface, docs, messages de commit, échanges avec l'utilisateur).

## En bref

RedDL est un **téléchargeur audio/vidéo pour Windows** (YouTube + 1 000 sites via yt-dlp), inspiré
fonctionnellement de « 4K Video Downloader+ » mais **écrit de zéro** (aucune décompilation : la licence de
4K l'interdit ; seule l'interface/les fonctions visibles ont servi d'inspiration). Nom, logo et couleur
(rouge `#e53935`) sont propres à RedDL.

- Dépôt public : <https://github.com/titi070/RedDL> (compte GitHub **titi070**)
- Releases : <https://github.com/titi070/RedDL/releases> — v1.0.0 publiée le 2026-12-16
- Usage visé : uniquement des contenus que l'utilisateur a le droit de télécharger (rappel affiché dans
  l'app et la doc — à conserver).

## Fonctionnement (utilisateur)

Barre d'outils : **Coller le lien** (Ctrl+V / glisser-déposer) · interrupteur **Mode intelligent** ·
Télécharger (Vidéo/Audio) · Qualité · Format · Enregistrer dans · engrenage (Paramètres).
- Mode intelligent ON : téléchargement immédiat avec les réglages de la barre.
- OFF : `DownloadDialog` liste les hauteurs réellement disponibles + taille estimée ; cases à cocher pour
  les playlists.
- Onglets Tous/Vidéo/Audio/Playlists/En cours/Échecs, recherche, tri, menu contextuel, historique.
- Vidéo MP4 (H.264 privilégié)/MKV/WEBM 240p→4K ; audio MP3/M4A/OPUS/OGG/FLAC/WAV ; pochette + métadonnées.

## Architecture

```
reddl/
  __init__.py     __version__, APP_NAME, GITHUB_REPO = "titi070/RedDL"
  __main__.py     démarrage : redirige stdout/stderr si None, updater.activate(), thème, excepthook,
                  mode --selftest <dossier> [url]
  config.py       Settings (dataclass → %APPDATA%\RedDL\settings.json), Item + historique (history.json),
                  APP_DIR / BIN_DIR (bin\ à côté de RedDL.exe : ffmpeg, ffprobe, node), FROZEN
  engine.py       yt-dlp : analyze() (extract_flat + process=False, résout les _type url), video_choices(),
                  build_download_opts(), DownloadWorker/AnalyzeWorker/UpdateWorker (QThread), clean_error()
  main_window.py  MainWindow : file d'attente (max_parallel), lignes QListWidget+setItemWidget, filtres,
                  menus, bandeau de mise à jour de l'app, fermeture propre
  widgets.py      DownloadRow, Selector (« Libellé Valeur ⌄ » + QMenu), ToggleSwitch, ThumbCache (QNetwork,
                  cache %APPDATA%\RedDL\thumbs), glyph_icon (police Segoe Fluent Icons / MDL2 Assets)
  dialogs.py      DownloadDialog (mode manuel), SettingsDialog
  updater.py      MAJ du moteur yt-dlp depuis PyPI → %APPDATA%\RedDL\engine (voir plus bas)
  app_update.py   MAJ de l'application depuis les Releases GitHub (voir plus bas)
  style.py        couleurs, QSS, codes des glyphes (classe G), app_icon() dessinée en QPainter
  util.py         formats FR (« 5,1 Mo », « 05:36 »), extract_urls, safe_folder_name
installer/RedDL.iss   Inno Setup (UTF-8 **avec BOM** obligatoire pour les accents)
build.py              icône + PyInstaller (onedir) + bin\ + zip portable + ISCC → dist\
publish.py            push + Release vX.Y.Z (notes depuis CHANGELOG.md) + upload setup & zip
RedDL.bat / installer.bat   lancement / création du .venv en mode développement
```

Choix techniques :
- **PySide6** (Qt, comme 4K) + **yt-dlp** (module Python, pas le CLI) + **ffmpeg/ffprobe**.
- Les workers sont des `QThread` ; leurs signaux portent l'id de l'élément et sont connectés à des
  **méthodes `@Slot` de MainWindow** (jamais à des lambdas : avec PySide6 une lambda peut s'exécuter
  dans le thread du worker et toucher l'UI hors thread GUI).
- `QThread` créés avec `parent=self`, `finished → deleteLater`, retrait du dict via le signal `ended`.
- L'analyse garde l'info brute (`raw`) 45 min et la passe au téléchargement (`process_ie_result`) pour
  éviter une 2e requête YouTube (sinon vérification anti-robot plus fréquente).
- Sélection vidéo : `format="bv*+ba/b"` + `format_sort=["res:H", "vcodec:h264", "ext:mp4:m4a"]` pour MP4.
- Audio : `FFmpegExtractAudio` (débits `AUDIO_BITRATES`), `FFmpegMetadata`, `EmbedThumbnail` (+ conversion
  jpg avant). ffprobe sert à afficher débit/résolution (en ignorant le flux `attached_pic` = pochette).
- YouTube exige un moteur JS : `js_runtimes={"node": {"path": bin\node.exe}}` (sinon deno/node du PATH) +
  paquet `yt-dlp-ejs`.
- Erreur « Sign in to confirm you're not a bot » : 2 nouvelles tentatives automatiques (4 s, 8 s), puis
  message conseillant Paramètres › Cookies du navigateur.

## Mises à jour

**Moteur (`updater.py`)** : une fois/jour (`auto_update_engine`), lit `https://pypi.org/pypi/yt-dlp/json`,
télécharge la wheel yt-dlp + `yt-dlp-ejs` à la version exigée (sha256 vérifié) dans
`%APPDATA%\RedDL\engine.new`. Au démarrage suivant `activate()` la déplace en `engine\` et l'insère en tête
de `sys.path` **avant tout import de yt_dlp** si elle est plus récente que la version intégrée ; si
l'import échoue → retour à la version intégrée + `engine_broken.txt`. Vérifié dans l'exe gelé (une
version « 2099 » simulée est bien chargée).

**Application (`app_update.py`)** : au démarrage (version installée seulement), API
`/repos/titi070/RedDL/releases/latest` ; si tag > `__version__` et asset `*Setup*.exe` → bandeau
« Mettre à jour ». Téléchargement dans `%TEMP%\RedDL-update` (sha256 = champ `digest` de GitHub), puis
setup lancé avec `/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /RESTARTAPP=1
/CURRENTUSER|/ALLUSERS /DIR=<dossier actuel> /MERGETASKS=!desktopicon` et l'app se ferme.
`/DIR` + mode explicites car, si l'installation précédente n'est pas retrouvée dans le registre, Inno
installait sinon dans le dossier par défaut et recréait le raccourci Bureau (bug constaté puis corrigé).
Le `.iss` relance RedDL via `[Run] … Check: RestartRequested` (`{param:RESTARTAPP}`).
**Le dépôt doit rester public** (API sans jeton).

## Développement

Prérequis de la machine de dev (jamais requis chez l'utilisateur final) : Python 3.10+ (testé 3.14),
ffmpeg *essentials* statique (gyan.dev), Node.js, Inno Setup 6, Git.

```bat
installer.bat                                   :: crée .venv (requirements.txt + requirements-dev.txt)
.venv\Scripts\python.exe -m reddl                :: lancer
.venv\Scripts\python.exe -m reddl --selftest %TEMP%\t   :: autotest sans UI (analyse + MP3 + MP4)
.venv\Scripts\python.exe build.py                :: dist\RedDL\, zip portable, RedDL-Setup-X.Y.Z.exe
.venv\Scripts\python.exe publish.py              :: Release GitHub (après commit, version incrémentée)
```

Tâches VS Code équivalentes dans `.vscode/tasks.json` ; F5 lance l'app (`.vscode/launch.json`).
Le `.venv` n'est **pas** portable entre machines : le recréer avec `installer.bat`.

Tester comme sur un PC vierge :
```powershell
$env:PATH="C:\Windows\System32;C:\Windows"; dist\RedDL\RedDL.exe --selftest "$env:TEMP\t"
```

### Publier une version
1. `__version__` dans `reddl/__init__.py` ; 2. section `## [X.Y.Z] - date` dans `CHANGELOG.md` ;
3. `build.py` ; 4. commit ; 5. `publish.py`. Les installations existantes proposent alors la MAJ.

### Git / GitHub
- Auteur des commits : `titi070 <titiconta070@gmail.com>` — configuré **localement** dans ce dépôt
  (`git config user.name/user.email`), ne pas utiliser le compte Thibaut-CONTAMINE / l'adresse epitech
  qui sont la config git globale de l'autre PC.
- Remote : `https://titi070@github.com/titi070/RedDL.git` (le `titi070@` force le bon compte dans Git
  Credential Manager).
- Connexion du compte sur une nouvelle machine :
  `git credential-manager github login --username titi070 --device` (code à saisir sur
  github.com/login/device). Si GCM répond « user interactivity has been disabled », lancer avec
  `GCM_INTERACTIVE=always` et `GIT_TERMINAL_PROMPT=1`.
- `publish.py` récupère le jeton via `git credential fill` (username titi070).
- Commits : messages en français. **titi070 doit être le seul auteur** : ne jamais ajouter de ligne
  `Co-Authored-By` (ni aucune mention de Claude) dans les messages de commit, de tag ou de Release.

## Pièges déjà rencontrés

- **Shims Chocolatey** : `C:\ProgramData\chocolatey\bin\ffmpeg.exe` n'est qu'un lanceur ; `build.py`
  copie le vrai binaire (`…\lib\ffmpeg\tools\ffmpeg\bin\`). Le build *essentials* est statique (aucune DLL).
- **Exe fenêtré / pythonw** : `sys.stdout`/`sys.stderr` valent `None` → redirigés vers
  `%APPDATA%\RedDL\console.log` (sinon yt-dlp plante au premier avertissement).
- **Inno Setup** : `lzma2/ultra64` → « Out of memory » (ISCC 32 bits) ; utiliser `lzma2/max` +
  `LZMAUseSeparateProcess=yes`. Le `.iss` doit rester en UTF-8 avec BOM.
- **GitHub** : fichiers > 100 Mo interdits dans le dépôt → setup/zip uniquement en assets de Release
  (`build/`, `dist/` dans `.gitignore`).
- PowerShell : `git commit -F -` avec here-string ne marche pas → écrire le message dans un fichier.
- Exe non signé → SmartScreen (« Informations complémentaires › Exécuter quand même ») : documenté.
- Avertissement PyInstaller `urllib3.contrib.emscripten` (module `js`) : sans effet.

## Emplacements

- Code : PC serveur `D:\Docker\Projects\RedDL` (= `Z:\Docker\Projects\RedDL` depuis le PC fixe).
  Ancienne copie de travail : `D:\RedDL` sur le PC fixe.
- Données utilisateur : `%APPDATA%\RedDL\` (settings.json, history.json, thumbs\, engine\, logs).
- Installation : `%LOCALAPPDATA%\Programs\RedDL` (par utilisateur) ou `C:\Program Files\RedDL`.
- `Z:\Docker\Projects\RedDL-Web` est un **autre** projet (version web), distinct de celui-ci.

## Idées / suite possible

- Signature de code de l'exe (supprimerait l'avertissement SmartScreen).
- Bouton pause/reprise par élément ; sous-titres ; notification Windows en fin de téléchargement.
- Réduire la taille (node ~90 Mo : deno/quickjs ; ffmpeg partagé).

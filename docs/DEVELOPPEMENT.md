# Développement de RedDL

## Prérequis (machine de développement uniquement)

| Outil | Installation | Sert à |
|---|---|---|
| Python 3.10+ (testé avec 3.14) | <https://www.python.org/downloads/> | Exécuter et compiler RedDL |
| FFmpeg (build *essentials* statique) | `winget install Gyan.FFmpeg` ou `choco install ffmpeg` | Conversion ; copié dans l'installateur |
| Node.js | `winget install OpenJS.NodeJS.LTS` | Requis par YouTube ; copié dans l'installateur |
| Inno Setup 6 | `winget install JRSoftware.InnoSetup` | Créer `RedDL-Setup-x.y.z.exe` |
| Git | `winget install Git.Git` | Publier |

Les utilisateurs finaux n'ont besoin d'**aucun** de ces outils : tout est inclus dans l'installateur.

## Lancer depuis les sources

```bat
git clone https://github.com/titi070/RedDL.git
cd RedDL
installer.bat          :: crée .venv : PySide6, yt-dlp et PyInstaller (requirements-dev.txt)
RedDL.bat              :: lance l'application
```

ou, dans un terminal : `.venv\Scripts\python.exe -m reddl`. Dans VS Code : **F5** (lancement/débogage) et
*Terminal › Exécuter la tâche* (installer, lancer, autotest, construire, publier). Le contexte complet du
projet (choix techniques, pièges connus, comptes) est dans [`CLAUDE.md`](../CLAUDE.md).

Autotest sans interface (analyse + téléchargement MP3 et MP4 d'une vidéo de 19 s) :

```bat
.venv\Scripts\python.exe -m reddl --selftest %TEMP%\reddl-test
type %TEMP%\reddl-test\selftest.txt
```

## Construire l'installateur

```bat
.venv\Scripts\python.exe build.py
```

`build.py` :

1. génère l'icône `assets/reddl.ico` ;
2. compile l'application avec PyInstaller (`dist\RedDL\RedDL.exe` + `_internal\`) ;
3. copie `ffmpeg.exe`, `ffprobe.exe` et `node.exe` dans `dist\RedDL\bin\` (les vrais binaires, pas les
   raccourcis de Chocolatey/Scoop) ;
4. crée `dist\RedDL-portable-win64.zip` ;
5. compile `installer\RedDL.iss` avec Inno Setup → `dist\RedDL-Setup-x.y.z.exe`.

Pour vérifier le résultat comme sur un PC vierge (sans Python, ffmpeg ni Node dans le PATH) :

```powershell
$env:PATH = "C:\Windows\System32;C:\Windows"
dist\RedDL\RedDL.exe --selftest "$env:TEMP\reddl-test"
```

## Publier une nouvelle version

1. Augmentez `__version__` dans [`reddl/__init__.py`](../reddl/__init__.py) (ex. `1.0.0` → `1.1.0`).
2. Décrivez les changements dans [`CHANGELOG.md`](../CHANGELOG.md) sous `## [1.1.0] - AAAA-MM-JJ`.
3. Construisez, commitez, publiez :

```bat
.venv\Scripts\python.exe build.py
git commit -am "Version 1.1.0"
.venv\Scripts\python.exe publish.py
```

`publish.py` pousse le code, crée la Release `v1.1.0` (notes reprises du CHANGELOG) et y joint le setup
et le zip portable. Il utilise les identifiants Git enregistrés dans Windows pour le compte propriétaire
du dépôt ; si besoin : `git credential-manager github login --username titi070`.

Dès que la Release est publiée, les RedDL installés affichent au démarrage
*« RedDL 1.1.0 est disponible »* → **Mettre à jour**.

> Le setup (~110 Mo) va dans les **Releases**, jamais dans le dépôt (limite GitHub de 100 Mo par fichier) :
> `build/` et `dist/` sont exclus par `.gitignore`.

## Fonctionnement des mises à jour

### Application (`reddl/app_update.py`)

- Au démarrage (version installée uniquement), appel à
  `https://api.github.com/repos/titi070/RedDL/releases/latest` ; si `tag_name` > `__version__` et
  qu'un fichier `*Setup*.exe` est joint, le bandeau s'affiche.
- **Mettre à jour** télécharge le setup dans `%TEMP%\RedDL-update`, vérifie son empreinte SHA-256
  (fournie par GitHub), le lance avec `/SILENT /CLOSEAPPLICATIONS /RESTARTAPP=1` puis ferme RedDL.
- Le setup réinstalle au même endroit et dans le même mode (utilisateur ou tous les utilisateurs),
  garde les tâches choisies (raccourci Bureau) et relance RedDL (`[Run]` + `RestartRequested` dans le `.iss`).
- Le dépôt doit rester **public** pour que l'API soit accessible sans jeton.

### Moteur yt-dlp (`reddl/updater.py`)

- Une fois par jour, la dernière version de `yt-dlp` (et de `yt-dlp-ejs`, à la version exigée) est
  téléchargée depuis PyPI dans `%APPDATA%\RedDL\engine.new`, empreintes vérifiées.
- Au démarrage suivant, elle remplace `%APPDATA%\RedDL\engine` et est chargée avant la version intégrée
  (insertion en tête de `sys.path`, avant tout `import yt_dlp`).
- Si elle ne se charge pas, RedDL revient à la version intégrée et ignore cette version.

## Emplacements

| Chemin | Contenu |
|---|---|
| `<installation>\RedDL.exe`, `_internal\` | Application |
| `<installation>\bin\` | ffmpeg, ffprobe, node |
| `%APPDATA%\RedDL\settings.json` | Réglages |
| `%APPDATA%\RedDL\history.json`, `thumbs\` | Historique et miniatures |
| `%APPDATA%\RedDL\engine\` | Moteur yt-dlp mis à jour |
| `%APPDATA%\RedDL\error.log`, `console.log` | Journaux |

Installation par défaut : `%LOCALAPPDATA%\Programs\RedDL` (utilisateur) ou `C:\Program Files\RedDL`
(tous les utilisateurs).

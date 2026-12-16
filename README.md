<div align="center">

<img src="assets/logo.png" width="96" alt="RedDL">

# RedDL

**Téléchargeur audio et vidéo pour Windows.**
Collez un lien, choisissez *Vidéo* ou *Audio*, c'est téléchargé.

[![Télécharger](https://img.shields.io/github/v/release/titi070/RedDL?label=T%C3%A9l%C3%A9charger&color=e53935&style=for-the-badge)](https://github.com/titi070/RedDL/releases/latest)
&nbsp;
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-2b2b2b?style=for-the-badge&logo=windows)

<img src="docs/fenetre-principale.png" alt="Fenêtre principale de RedDL" width="900">

</div>

---

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Installation](#installation)
- [Utilisation](#utilisation)
- [Formats et qualités](#formats-et-qualités)
- [Paramètres](#paramètres)
- [Mises à jour](#mises-à-jour)
- [Désinstallation](#désinstallation)
- [Dépannage](#dépannage)
- [Développement](#développement)
- [Logiciels utilisés](#logiciels-utilisés)

> [!IMPORTANT]
> Ne téléchargez que des contenus dont vous détenez les droits ou pour lesquels vous avez l'autorisation
> (vos propres vidéos, contenus sous licence libre, autorisation de l'auteur…). Respectez les conditions
> d'utilisation des sites.

## Fonctionnalités

- **YouTube et plus de 1 000 sites** : Vimeo, TikTok, Instagram, X (Twitter), Facebook, SoundCloud,
  Dailymotion, Twitch… ([liste complète](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md))
- **Vidéo** jusqu'en 4K ou **audio seul** (MP3, M4A, FLAC…), avec pochette et métadonnées intégrées.
- **Playlists** : toute la playlist ou les éléments cochés, rangés dans un sous-dossier.
- **Mode intelligent** : un clic et c'est parti, avec vos réglages habituels.
  Désactivé, RedDL affiche les qualités réellement disponibles et la taille de chaque fichier.
- Plusieurs téléchargements en même temps, file d'attente, **reprise** après une coupure.
- Historique avec recherche, filtres (Vidéo, Audio, Playlists, En cours, Échecs) et tri.
- **Tout-en-un** : l'installateur contient tout ce qu'il faut, rien d'autre à installer.
- **Toujours à jour** : le moteur de téléchargement se met à jour tout seul, et RedDL propose
  ses nouvelles versions en un clic.

## Installation

1. Téléchargez **`RedDL-Setup-x.y.z.exe`** depuis la
   [dernière version](https://github.com/titi070/RedDL/releases/latest).
2. Lancez-le et suivez l'assistant.
3. RedDL apparaît dans le menu Démarrer (et sur le Bureau si vous avez coché la case).

**Configuration requise** : Windows 10 ou 11 (64 bits), ~420 Mo d'espace disque, une connexion internet.
Aucun logiciel supplémentaire, pas besoin d'être administrateur.

> [!NOTE]
> L'application n'étant pas signée numériquement, Windows peut afficher
> *« Windows a protégé votre ordinateur »*. Cliquez sur **Informations complémentaires**, puis
> **Exécuter quand même**.

**Version portable** (sans installation) : téléchargez `RedDL-portable-win64.zip`, extrayez le dossier
`RedDL` où vous voulez (clé USB par exemple) et lancez `RedDL.exe`.

## Utilisation

1. Copiez l'adresse d'une vidéo, d'une musique ou d'une playlist dans votre navigateur.
2. Dans RedDL, cliquez sur **Coller le lien** (ou `Ctrl+V`, ou glissez-déposez le lien dans la fenêtre).
   Plusieurs liens copiés d'un coup sont tous ajoutés.
3. C'est tout : le téléchargement démarre avec les réglages de la barre du haut.

| Réglage | Rôle |
|---|---|
| **Télécharger** | `Vidéo` ou `Audio` (le son seul) |
| **Qualité** | Résolution maximale de la vidéo, ou débit du fichier audio |
| **Format** | Type de fichier produit |
| **Enregistrer dans** | Dossier de destination (les derniers dossiers utilisés sont proposés) |

### Mode intelligent

L'interrupteur rouge à côté de *Coller le lien* :

- **activé** : chaque lien est téléchargé immédiatement avec les réglages ci-dessus ;
- **désactivé** : une fenêtre s'ouvre pour chaque lien avec les qualités disponibles et leur taille estimée,
  et, pour une playlist, la liste des éléments à cocher.

<img src="docs/choix-qualite.png" alt="Choix de la qualité" width="460">

Quand un lien YouTube pointe vers une vidéo *dans* une playlist, RedDL demande si vous voulez la vidéo
seule ou toute la playlist.

### Gérer les téléchargements

- **Double-clic** sur un élément terminé : le lire.
- Boutons à droite : lire, ouvrir le dossier, annuler, réessayer.
- **Clic droit** (ou `…`) : afficher dans le dossier, copier le lien, ouvrir la page d'origine,
  télécharger à nouveau, retirer de la liste, supprimer le fichier (mis à la corbeille).
- `Suppr` retire les éléments sélectionnés, `Ctrl+F` ouvre la recherche.
- Menu **Modifier** : réessayer tous les échecs, tout annuler, retirer les éléments terminés.

## Formats et qualités

| | Formats | Qualités |
|---|---|---|
| **Vidéo** | **MP4** (H.264 en priorité : se lit partout), MKV, WEBM | Meilleure, 4K, 2K, 1080p, 720p, 480p, 360p, 240p |
| **Audio** | **MP3**, M4A, OPUS, OGG, FLAC, WAV | Maximale, 256k, 192k, 128k (FLAC/WAV : sans perte) |

Si la qualité demandée n'existe pas, RedDL prend la meilleure disponible en dessous.

## Paramètres

Menu **Outils › Paramètres** (ou l'engrenage en haut à droite) :

| Paramètre | Description |
|---|---|
| Téléchargements simultanés | 1 à 10 (3 par défaut) |
| Sous-dossier pour les playlists | Range chaque playlist dans un dossier à son nom |
| Nom des fichiers | Modèle [yt-dlp](https://github.com/yt-dlp/yt-dlp#output-template), ex. `%(uploader)s - %(title)s.%(ext)s` |
| Métadonnées / pochette | Titre, artiste, chapitres et miniature intégrés au fichier |
| Cookies du navigateur | Utilise votre session pour les contenus auxquels **votre compte** a accès (vidéo privée partagée avec vous, contenu réservé aux membres, limite d'âge) |
| Dossier de ffmpeg | Laisser vide : celui fourni avec RedDL est utilisé |
| Moteur | Version de yt-dlp, mise à jour manuelle ou automatique |

Les réglages et l'historique sont enregistrés dans `%APPDATA%\RedDL`.

## Mises à jour

- **Le moteur** (yt-dlp) se met à jour **automatiquement une fois par jour**. C'est important : les sites
  changent souvent leur fonctionnement. La nouvelle version est utilisée au démarrage suivant.
- **L'application** : quand une nouvelle version est publiée, un bandeau apparaît au démarrage.
  Cliquez sur **Mettre à jour** : RedDL la télécharge, s'installe et redémarre tout seul, en gardant
  vos réglages et votre historique. Vous pouvez aussi vérifier via **Aide › Rechercher une mise à jour**.

## Désinstallation

**Paramètres Windows › Applications › Applications installées › RedDL › Désinstaller.**
Pour effacer aussi vos réglages et l'historique, supprimez le dossier `%APPDATA%\RedDL`.

## Dépannage

| Problème | Solution |
|---|---|
| *« YouTube demande une vérification anti-robot »* | Paramètres › Cookies du navigateur : choisissez un navigateur où vous êtes connecté à YouTube (Firefox est le plus fiable ; fermez Chrome/Edge avant de télécharger). |
| Un site qui marchait ne marche plus | Paramètres › **Rechercher une mise à jour** du moteur, puis redémarrez RedDL. |
| *« Ce lien n'est pas pris en charge »* | Vérifiez que c'est bien le lien de la vidéo (pas d'une page de recherche) et que le site est dans la [liste](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md). |
| Vidéo privée / réservée aux membres | Le compte connecté dans le navigateur choisi doit y avoir accès. |
| Autre problème | Menu Démarrer › **RedDL - Tester RedDL (diagnostic)** : un téléchargement de test est lancé et un rapport s'ouvre. Joignez-le, ainsi que `%APPDATA%\RedDL\error.log` s'il existe, à une [issue](https://github.com/titi070/RedDL/issues). |

## Développement

RedDL est écrit en Python avec PySide6 (Qt). Pour lancer depuis les sources, construire l'installateur
ou publier une version : voir **[docs/DEVELOPPEMENT.md](docs/DEVELOPPEMENT.md)**.

```
reddl/
  __main__.py     démarrage, thème, autotest (--selftest)
  main_window.py  fenêtre principale, file d'attente, actions
  engine.py       analyse des liens et téléchargements (yt-dlp, threads)
  dialogs.py      choix de la qualité, paramètres
  widgets.py      ligne de téléchargement, sélecteurs, miniatures
  config.py       réglages, historique, emplacement des outils
  updater.py      mise à jour automatique du moteur yt-dlp
  app_update.py   mise à jour de l'application depuis les Releases GitHub
  style.py        couleurs, feuille de style, icônes
installer/RedDL.iss   script de l'installateur (Inno Setup)
build.py              construit l'exe, le zip portable et l'installateur
publish.py            publie une Release GitHub
```

## Logiciels utilisés

RedDL s'appuie sur des logiciels libres, inclus dans l'installateur :

| Logiciel | Rôle | Licence |
|---|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Analyse des liens et téléchargement | Unlicense |
| [FFmpeg](https://ffmpeg.org) ([build gyan.dev](https://www.gyan.dev/ffmpeg/builds/)) | Conversion audio, fusion audio/vidéo | GPL v3 |
| [Node.js](https://nodejs.org) | Moteur JavaScript requis par YouTube | MIT |
| [Qt](https://www.qt.io) / [PySide6](https://doc.qt.io/qtforpython-6/) | Interface graphique | LGPL v3 |
| [Python](https://www.python.org) | Langage | PSF |
| [PyInstaller](https://pyinstaller.org) · [Inno Setup](https://jrsoftware.org/isinfo.php) | Création de l'exécutable et de l'installateur | GPL (avec exception) · Inno Setup License |

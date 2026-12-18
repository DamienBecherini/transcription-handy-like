<div align="center">

# transcription-handy-like

**Transcription auto-hébergée sur le processeur, derrière une API compatible OpenAI, avec les mots horodatés.**

[![Docker](https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white)](compose.yaml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.162-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![OpenAI-compatible API](https://img.shields.io/badge/API-OpenAI--compatible-412991)](#utiliser-lapi)
[![Parakeet](https://img.shields.io/badge/model-Parakeet%20Ultra-76B900?logo=nvidia&logoColor=white)](THIRD_PARTY_NOTICES.md)
[![CPU only](https://img.shields.io/badge/GPU-not%20needed-2EA043)](#démarrage-rapide-sur-votre-ordinateur)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Français** · [English](README.md)

</div>

---

Serveur de transcription auto-hébergé, compatible avec l'API d'OpenAI (`POST /v1/audio/transcriptions`). Il tourne sur le processeur avec le modèle **Parakeet Ultra** (25 langues européennes) et renvoie les mots horodatés. Avec une carte graphique, il peut utiliser à la place **Cohere Transcribe 2.0**, plus juste sur un son difficile ([choisir](#choisir-le-modèle-et-la-puce)).

C'est le serveur recommandé pour **[dl-sub-dub](https://github.com/DamienBecherini/dl-sub-dub)**, qui produit les sous-titres de vos vidéos. Il fonctionne aussi seul avec tout client compatible OpenAI, comme Open WebUI.

Il reproduit la chaîne de [Handy](https://github.com/cjpais/Handy), l'application de dictée pour ordinateur. Handy n'a pas d'API HTTP et ne peut donc pas jouer ce rôle.

## Démarrage rapide sur votre ordinateur

Il faut [Docker Desktop](https://www.docker.com/products/docker-desktop/) sous Windows ou macOS, ou Docker sous Linux.

```
git clone https://github.com/DamienBecherini/transcription-handy-like.git
cd transcription-handy-like
docker compose up -d
```

Le premier démarrage télécharge environ 1 Go de modèles. Pour vérifier que le serveur est prêt :

```
curl http://127.0.0.1:8000/health
```

La réponse est `{"state":"loading"}` pendant le chargement, puis `{"state":"ready"}`. Le serveur n'accepte que les connexions de votre ordinateur et ne demande pas de clé.

**Ensuite :** [installez dl-sub-dub](https://github.com/DamienBecherini/dl-sub-dub/blob/main/README.fr.md#démarrage-rapide). Il cherche ce serveur sur `http://127.0.0.1:8000` par défaut.

## Installation sur un serveur ou un VPS

```
git clone https://github.com/DamienBecherini/transcription-handy-like.git
cd transcription-handy-like
./install.sh
```

Le script demande le port, qui peut joindre le serveur, la clé API, le modèle, la limite de mémoire et l'emplacement des modèles. Sous Linux, il propose d'installer Docker si besoin, écrit vos réponses dans `.env`, démarre le service et attend qu'il soit prêt.

Pour installer sans questions, copiez `.env.example`, remplissez-le, puis lancez `./install.sh --config mes-reglages.env`. Réglages propres à Docker : `TRANSCRIPTION_HOST`, `TRANSCRIPTION_PORT`, `TRANSCRIPTION_MEMORY`, `TRANSCRIPTION_MODELS`.

Prévoyez 3 Go de mémoire et 4 Go de disque. Un enregistrement de 31 minutes a été testé avec une limite de 2 Go, presque atteinte.

**Si d'autres machines peuvent le joindre :** le script refuse de démarrer sans clé API et en génère une, gardée dans `.env`. L'audio circule en clair en HTTP : placez HTTPS devant le serveur (Caddy, nginx, Traefik) et limitez l'accès au port par votre pare-feu.

Pour mettre à jour : `git pull`, puis de nouveau `./install.sh`. Pour arrêter : `docker compose down`.

## Utiliser l'API

```
curl http://127.0.0.1:8000/v1/audio/transcriptions -F file=@audio.mp3
curl http://127.0.0.1:8000/v1/audio/transcriptions -F file=@audio.mp3 -F response_format=verbose_json
```

Avec une clé API, ajoutez `-H "Authorization: Bearer <clé>"`.

**Annuler.** L'API d'OpenAI n'a pas de requête d'annulation : un client qui ne veut plus de la réponse ferme sa connexion. Le serveur s'en aperçoit et s'arrête entre deux morceaux (environ 30 s de parole) ; la requête suivante n'attend donc pas derrière un travail que personne ne lira. La requête se termine par le statut 499.

## Choisir le modèle et la puce

Un serveur charge un seul modèle, et ne télécharge que celui-là.

| `TRANSCRIPTION_MODEL` | Langues | Téléchargement | À choisir pour |
| --- | --- | --- | --- |
| `parakeet-ultra` (par défaut) | 25 langues européennes, trouvées par le modèle | 0,7 Go | une machine sans carte graphique, un son clair |
| `cohere-transcribe-2` | 14 : en, fr, de, it, es, pt, el, nl, pl, zh, ja, ko, vi, ar ; la langue de la requête (`language`) est donnée au modèle, une autre est refusée (statut 400) | 1,4 Go | un son difficile (plusieurs personnes, loin du micro), avec une carte ou une puce graphique |

Mots faux mesurés le 17/12/2026 sur une vidéo allemande d'une soirée en famille (552 mots, phrase par phrase ; la distance est simulée) :

| | Son d'origine | À 1 m | À 2 m | 12 s de son |
| --- | --- | --- | --- | --- |
| Parakeet Ultra Q8_0 | 25 % | 28 % | 31 % | 0,6 s sur le processeur, 0,2 s sur une Intel Arc 140T |
| Cohere Transcribe 2.0 | 21 % | 20 % | 23 % | 1,6 s sur le processeur, 0,5 s sur une Intel Arc 140T (Q8_0) |

`TRANSCRIPTION_DEVICE` vaut `cpu` (par défaut), `gpu`, ou une partie du nom d'une puce s'il y en a plusieurs (`arc`, `nvidia`). Le moteur passe par Vulkan pour les cartes NVIDIA, AMD et Intel. La détection de voix reste sur le processeur.

Avec Docker sous Linux, ajoutez ces lignes à `.env`, puis relancez `./install.sh` :

```
# Carte ou puce AMD ou Intel (RENDER_GID : la réponse de  stat -c %g /dev/dri/renderD128)
COMPOSE_FILE=compose.yaml:compose.gpu.yaml
RENDER_GID=992

# ou carte NVIDIA, avec le NVIDIA Container Toolkit installé
COMPOSE_FILE=compose.yaml:compose.nvidia.yaml
```

Les cartes graphiques ont été essayées sous Windows sans Docker. Les deux fichiers Docker pour carte graphique se construisent et démarrent, mais n'ont pas encore été essayés sur une vraie carte : vérifiez que le journal indique `loaded on <votre carte>`.

Ajouter un modèle que transcribe.cpp sait lire : une entrée dans `transcription/models.py`. Un autre moteur : un second adaptateur dans `transcription/recognizer.py`.

## Sans Docker

Python 3.12 et `ffmpeg` dans le `PATH` :

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt       # Windows : .venv/Scripts/pip
.venv/bin/python -m transcription --port 8000
```

Le modèle et la puce peuvent aussi se donner là : `--model cohere-transcribe-2 --device gpu`.

Sous Windows, le contrôle intelligent des applications peut bloquer les bibliothèques natives non signées (`WinError 4551`). Utilisez alors Docker.

Variables : `TRANSCRIPTION_API_KEY`, `TRANSCRIPTION_ALLOWED_ORIGINS`, `TRANSCRIPTION_CUSTOM_WORDS`, `TRANSCRIPTION_LANGUAGE`, `TRANSCRIPTION_MODEL`, `TRANSCRIPTION_DEVICE`, `TRANSCRIPTION_QUANTIZATION`, `TRANSCRIPTION_THREADS` (voir `transcription/server.py`). `TRANSCRIPTION_LANGUAGE=fr` enlève les « euh » et aide à reconnaître un mot dit seul (`transcription/primer.py`). Par défaut, les requêtes venues d'une page web (en-tête `Origin`) sont refusées sur `/v1/*`. Le texte transcrit n'est jamais journalisé.

## Chaîne (comme Handy)

1. Décodage par ffmpeg (WebM/Opus du navigateur, WAV, MP3, M4A…) en PCM 16 kHz mono (`audio.py`).
2. Détection de voix Silero VAD v6.2 : seuil 0,3, pré-roll 450 ms, démarrage 2 trames, maintien 450 ms ; seule la parole est gardée, silences du milieu compris ; aucune parole → texte vide ; moins de 1 s → complété jusqu'à 1,25 s (`vad.py`).
3. Au-delà de 40 s : découpage au milieu des pauses, morceaux de 5 à 40 s, 30 s visés (`chunking.py`).
4. Reconnaissance par transcribe.cpp (`recognizer.py`). Parakeet Ultra Q8_0 trouve la langue lui-même : le paramètre `language` n'a pas d'effet sur Ultra (documentation de transcribe.cpp) ; il sert seulement au point 5. Cohere le reçoit.
5. Nettoyage du texte (`text.py`) : mots personnalisés (Levenshtein + Soundex, seuil 0,18), mots de remplissage (universels, plus « euh » si la langue est le français), mot répété 3 fois ou plus, espaces.

Modèles épinglés (dépôt, révision, sha256) dans `models.py`, comme dans le catalogue de Handy pour Parakeet et Silero, téléchargés au premier démarrage puis vérifiés.

## Mode sous-titres : mots horodatés (`response_format=verbose_json`)

Pour les sous-titres (projet `dl-sub-dub`), la chaîne de dictée ne convient pas : elle retire les
silences et recolle la parole, les temps sont perdus. En `verbose_json`, le serveur garde la ligne de temps de
l'enregistrement (`timestamps.py`) : segments de parole de Silero (seuil 0,5, pauses de 100 ms) regroupés en
morceaux de 40 s au plus, élargis de 0,2 s dans le silence voisin ; chaque morceau transcrit avec
`timestamps="word"` (Parakeet Ultra donne des horodatages par jeton), décalage du morceau ajouté. Réponse au
format d'OpenAI : `language`, `duration`, `text`, `segments` (un par morceau), `words` (`word`, `start`, `end`).
Mots de remplissage retirés ; pas de mots personnalisés dans ce mode (ils réécrivent des groupes de mots).
Le fichier reçu passe par le disque avant ffmpeg (un MP4 dont l'index est à la fin ne se lit pas par un tube).
Les modèles ne renvoient pas la langue (`language` vide) : le client la devine. Mesuré sur le PC : 22 s d'audio
en 1,3 s, mots datés à 40 ms près.

## Mots personnalisés

Fichier `TRANSCRIPTION_CUSTOM_WORDS`, un mot par ligne, relu à chaud. La méthode de Handy remplace aussi des mots français courants (« projet » → Parakeet, « git » → Gitea) : n'ajouter un mot qu'après une erreur constatée, puis vérifier la liste sur un corpus en français :

```
.venv/bin/python -m transcription.check_words <mots.txt> <dossier de notes en français>
```

## Mesures (03/11/2026, PC Core Ultra 9 285H, processeur seul)

Dictées réelles de Handy, envoyées en WebM/Opus comme par un navigateur : texte identique à Handy.

| Audio | Total serveur | dont transcription (C++) | dont décodage + VAD (Python, ffmpeg) |
|---|---|---|---|
| 2,4 s | 0,17 s | 0,14 s | 0,03 s |
| 21,6 s | 1,19 s | 1,11 s | 0,08 s |
| 14,2 s avec 7,7 s de silences | 0,41 s | 0,35 s | 0,06 s |
| 54,7 s (2 morceaux) | 2,77 s | 2,61 s | 0,16 s |

L'essentiel du temps est dans transcribe.cpp : une réécriture en Rust ne gagnerait que la part Python/ffmpeg (quelques %).

Sur un i5-4570 (4 cœurs) avec Q8_0 : 2,4 s → 0,32 s ; 21,6 s → 2,9 s ; 54,7 s → 6,9 s.

### Quantifications (03/11/2026, i5-4570, `python -m transcription.bench`, médiane de 3)

| Version | Taille | 2,4 s | 21,6 s | 54,7 s | Texte (7 enregistrements) |
|---|---|---|---|---|---|
| **Q8_0** (retenue, celle de Handy) | 740 Mo | 0,32 s | 2,89 s | 6,92 s | référence |
| Q6_K | 611 Mo | 0,32 s | 2,59 s | 6,08 s | 1 écart |
| Q5_K_M | 550 Mo | 0,31 s | 2,53 s | 6,23 s | 2 écarts, dont un mot ajouté (« beaucoup plus longue ») |
| Q4_K_M | 486 Mo | 0,30 s | 2,59 s | 6,20 s | 2 écarts |

Gain de 10 à 12 % sur les dictées longues seulement, au prix d'erreurs : Q8_0 reste la valeur par défaut.

## Écarts connus avec Handy

- Handy calcule la détection de voix pendant l'enregistrement ; ici sur l'enregistrement entier, avec le même automate.
- Pas de détection de langue par VoxLingua107 ni whatlang : sans effet sur la transcription par Parakeet Ultra chez Handy aussi.

## Tests

```
.venv/bin/pip install pytest
.venv/bin/python -m pytest -q tests
```

## Licence

MIT, voir [LICENSE](LICENSE). Code d'origine et modèles : [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

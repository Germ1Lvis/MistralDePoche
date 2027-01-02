"""MistralDePoche : assistant Mistral portable (chat, fichiers, images).

- capture de la sélection (Ctrl+C simulé sur Windows, presse-papier restauré),
  avec repli sur le contenu actuel du presse-papier
- fenêtre de chat Tkinter toujours au-dessus, dimensionnée au contenu requis
  (boutons Envoyer / Copier la réponse / Appliquer visibles à la taille de base)
- streaming vers l'API Mistral (MISTRAL_API_KEY) ou Ollama local en repli ;
  toute erreur (réseau comprise) est affichée dans la discussion
- bouton « Copier la réponse »
- installation assistée d'Ollama proposée (chaque étape validée explicitement)
- clé API : saisie en session, avec option d'enregistrement setx (Windows)
- raccourci global Ctrl+Alt+M (état affiché au démarrage : actif ou erreur)
- bouton « Joindre un fichier » : txt, md, pdf (pypdf), docx, py, json, csv,
  log, texte injecté dans la discussion ; clic droit sur un fichier dans
  l'Explorateur = pareil
- images : fichier joint ou presse-papier (« Coller une image »), analyse
  LOCALE via le modèle vision Ollama (jamais envoyées en ligne)
- gestion de la conversation : « 🧹 Nouvelle conversation » (efface tout) et
  « ↩️ Retirer le dernier échange » (le modèle oublie la dernière question)

Hors périmètre V1 (à ajuster plus tard) : choix d'agent, prompts contextuels
par application, injection dans la sélection, OCR des pdf scannés,
plusieurs conversations conservées.

Usage : MistralDePoche.exe [--text "..."] [--no-capture] [--install-menu]
        MistralDePoche.exe chemin/vers/fichier.txt
"""

import argparse
import os
import random
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import unicodedata
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

import requests

from context_menu import COMMAND_KEY, MENU_KEY, MENU_LABEL
from mistraldepoche import ollama_setup
from mistraldepoche import single_instance
from mistraldepoche.backends import chat, chat_mistral_vision, chat_ollama
from mistraldepoche import capture as capture_mod
from mistraldepoche.capture import IS_WINDOWS, clipboard_text, context_prompt, get_selected_text
from mistraldepoche.config import (
    config_path, load_config, mistral_api_key, resolve_backend, save_config, set_hidden,
)
from mistraldepoche.ollama_models import fetch_installed_models
from mistraldepoche import system_info

# Version affichée dans le titre de la fenêtre (V1.4 = E08 : maîtrise de
# ce qui part en ligne, lot S1-S6 complet).
APP_VERSION = "1.4"

# ADR-20 : fréquence de surveillance du relais des 2e lancements
# (mono-instance). 500 ms : un clic droit transmis est visible à l'oeil
# nu comme instantané, pour un simple test d'existence de fichier.
RELAY_POLL_MS = 500

SYSTEM_PROMPT = (
    "Tu es Mistral, un assistant utile, direct et bienveillant. "
    "Réponds en français par défaut, sauf si l'utilisateur écrit dans une autre "
    "langue ou demande explicitement une réponse dans une autre langue "
    "(par exemple pour une traduction : réponds dans la langue cible demandée)."
)

SYSTEM_PROMPT_VISION = (
    "You analyze images for the user, locally on their machine. "
    "Always answer in English. Be factual and concise: describe what "
    "you see and say what you cannot read or identify."
)

MODEL_CLOUD = "mistral-small-latest"

# V1.2 Transparence (ADR-8) : libellés et rappel CLOUD, affiché à chaque
# requête qui part en ligne (décision Germain 31/12).
BACKEND_LABELS = {
    "ollama": "🖥️ LOCAL (Ollama)",
    "mistral": "☁️ CLOUD (API Mistral)",
}

# S7 : les images jointes peuvent partir en ligne APRES validation
# explicite (popup à chaque envoi) ; le rappel ne doit plus dire
# qu'elles restent en LOCAL (retour terrain 31/12).
CLOUD_ONLINE_NOTICE = (
    "⚠️ Mode CLOUD : vos requêtes partent en ligne (API Mistral). "
    "Une image jointe ne part qu'après votre validation explicite."
)

# V1.2 S6 (retour terrain 31/12) : catalogue de téléchargement proposé dans
# le panneau Modèles (le champ libre était un piège à fautes de frappe).
# Les modèles cités sont ceux documentés dans les recommandations
# (system_info.RECOMMENDATIONS) plus quelques petits modèles connus ;
# la liste reste éditable (tout modèle Ollama reste saisissable).
DOWNLOAD_SUGGESTIONS = [
    "gemma3:1b", "moondream", "gemma3:4b", "mistral:7b",
    "llama3.2:3b", "qwen2.5:3b", "llava:7b",
]

# Préréglage des rôles par profil machine (S6) : appliqué TEMPORAIREMENT
# (rien n'est écrit dans config.json tant que le bouton « Enregistrer les
# rôles » du panneau n'est pas cliqué).
PROFILE_PRESETS = {
    "4": {
        "ollama_model_default": "gemma3:1b",
        "ollama_vision_model_default": "moondream",
        "ollama_translation_model_default": "gemma3:1b",
    },
    "8": {
        "ollama_model_default": "gemma3:1b",
        "ollama_vision_model_default": "moondream",
        "ollama_translation_model_default": "gemma3:1b",
    },
    "16": {
        "ollama_model_default": "mistral:7b",
        "ollama_vision_model_default": "gemma3:4b",
        "ollama_translation_model_default": "gemma3:4b",
    },
}


def backend_badge(backend: str, model: str) -> str:
    """Ligne meta affichée avant chaque réponse (ADR-8) : l'état
    LOCAL/CLOUD est visible à CHAQUE message, pas seulement en tête."""
    if backend == "mistral":
        return f"→ ☁️ CLOUD · {model} (API Mistral)"
    return f"→ 🖥️ LOCAL · {model} (Ollama)"


BG = "#f4f0fa"
ACCENT = "#fb5607"
BG_DARK = "#e6e0ef"

MIN_WIDTH = 620
MIN_HEIGHT = 480


def poc_model(config: dict, backend: str) -> str:
    """Modèle utilisé selon le backend effectif."""
    if backend == "ollama":
        return config.get("ollama_model_default", ollama_setup.MODEL_DEFAULT)
    return MODEL_CLOUD


def poc_vision_model(config: dict) -> str:
    """Modèle vision local (analyse d'images), via Ollama uniquement."""
    return config.get("ollama_vision_model_default", "moondream")


def poc_translation_model(config: dict) -> str:
    """Modèle du relais de traduction des réponses vision (S4, ADR-9) :
    clé dédiée ollama_translation_model_default, repli sur le modèle de
    chat. L'architecture anglais + relais reste identique quel que soit
    le modèle vision (E11a)."""
    return config.get("ollama_translation_model_default") or poc_model(config, "ollama")


def build_vision_messages(user_text: str, images: list = None) -> list:
    """Messages pour une demande d'analyse d'image (modèle vision local).

    Retour terrain 30/12 : moondream forcé en français répondait vide ou
    « !!! ». L'anglais est SA langue naturelle (légendes d'entraînement) :
    on le laisse répondre en anglais, puis le petit modèle de chat local
    traduit (voir translate_vision_reply). Toujours PAS d'historique
    (contexte 2K), question courte, image attachée au message user.
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT_VISION}]
    question = (user_text or "").strip() or "Describe this image in detail."
    user_message = {"role": "user", "content": question}
    if images:
        user_message["images"] = list(images)
    messages.append(user_message)
    return messages


def translate_vision_reply(config: dict, text: str) -> tuple:
    """Traduit en français la réponse (anglaise) du modèle vision.

    Relais local (retour terrain 30/12) : le modèle vision décrit en
    anglais, le modèle de TRADUCTION local traduit (S4, ADR-9 : rôle
    dédié, repli sur le modèle de chat ; l'architecture anglais + relais
    est conservée quel que soit le modèle vision, E11a). La description
    d'une image est une donnée locale : elle ne part JAMAIS vers le cloud,
    le relais appelle donc directement le backend Ollama. Retourne
    (traduction, erreur), l'erreur vaut '' quand tout va bien.
    """
    system = (
        "Tu es traducteur. Tu traduis fidèlement vers le français, "
        "sans commenter, sans reformuler."
    )
    question = (
        "Traduis en français ce texte, c'est la description d'une "
        "image faite par un modèle de vision. Réponds UNIQUEMENT avec "
        "la traduction.\n\n" + text
    )
    try:
        translated = chat_ollama(
            config=config,
            model=poc_translation_model(config),
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": question},
            ],
        )
    except Exception as exc:
        return "", f"traduction impossible : {exc}"
    translated = translated.strip()
    if not translated:
        return "", "traduction vide du modèle local"
    return translated, ""


def empty_reply_notice(has_images: bool) -> str:
    """Message affiché quand le modèle répond une chaîne vide.

    Retour terrain lot 1 : moondream, quand il ne sait pas quoi dire d'une
    image, renvoie parfois une réponse vide et l'interface n'affichait que
    « Réponse terminée ». On rend l'échec visible et actionnable.
    """
    if has_images:
        return (
            "⚠️ Réponse vide : le modèle vision local n'a rien dit sur cette "
            "image. Reformulez la question (ex. « Décris cette image en "
            "détail ») ou joignez une image plus simple.\n\n"
        )
    return (
        "⚠️ Réponse vide : le modèle n'a rien répondu. Reformulez la question "
        "ou relancez.\n\n"
    )


def effective_system_prompt(config: dict) -> str:
    """Prompt système actif (S5, ADR-10) : édition utilisateur via les
    réglages, repli sur le défaut si vide."""
    return (config.get("system_prompt_custom") or "").strip() or SYSTEM_PROMPT


def online_elements_summary(image_names: list, context_len: int) -> list:
    """S1 (V1.3, décision Germain 31/12) : lignes décrivant chaque élément
    qui va partir EN LIGNE avec le message (images jointes, texte joint =
    sélection ou fichier). Le bloc de validation inline de _send liste
    ces éléments : tout nouveau type de donnée (docx, pptx...) suivra le
    même chemin. Une liste vide = message texte seul, pas de bloc."""
    lines = []
    if image_names:
        lines.append("🖼️ image(s) jointe(s) : " + ", ".join(image_names))
    if context_len:
        lines.append(f"📄 texte joint (sélection ou fichier, {context_len} caractères)")
    return lines


QUOTA_WINDOWS = [
    ("second", "/s"), ("minute", "/min"), ("hour", "/h"), ("day", "/jour"),
    ("week", "/semaine"), ("month", "/mois"),
]
QUOTA_METRICS = {"tokens": "token(s)", "requests": "requête(s)"}


def quota_display(quota: dict) -> str:
    """S3 (V1.3, retour terrain 31/12) : ligne lisible du quota API restant.
    extract_quota retourne {'<suffixe>': int} où le suffixe est celui de
    l'en-tête x-ratelimit-remaining-<suffixe> (retour terrain :
    'tokens-minute'). Le dernier segment du suffixe est la fenêtre
    (second, minute...), le reste la métrique (tokens, requests...).
    Retourne '' si le dict est vide ou aucun suffixe exploitable."""
    parts = []
    for suffix, value in quota.items():
        segments = suffix.rsplit("-", 1)
        if len(segments) == 2:
            metric, window = segments
        else:
            metric, window = suffix, ""
        metric_label = QUOTA_METRICS.get(metric, metric)
        window_label = dict(QUOTA_WINDOWS).get(window, (" / " + window) if window else "")
        formatted = f"{value:,}".replace(",", " ")
        parts.append(f"{formatted} {metric_label}{window_label}")
    return "📊 Quota API restant : " + ", ".join(parts) if parts else ""


def update_models_confirm(names: list) -> str:
    """S2 (V1.3, décision Germain 31/12) : message de confirmation de la
    mise à jour des modèles installés. « ollama pull » sur un modèle
    déjà installé vérifie et re-télécharge sa dernière version : c'est
    la commande de mise à jour. Liste vide = rien à demander."""
    if not names:
        return ""
    listing = "\n".join("  - " + n for n in names)
    return (
        f"Mettre à jour les {len(names)} modèle(s) installé(s) ?\n\n"
        f"{listing}\n\n"
        "La mise à jour (ollama pull) télécharge la dernière version de "
        "chaque modèle depuis ollama.com ; elle peut prendre du temps."
    )


def history_entry(role: str, content: str, backend: str, cloud_content: str = "") -> dict:
    """S1 (V1.4, ADR-21) : un échange mémorisé porte le backend qui l'a
    traité. Cette métadonnée est LOCALE : build_messages ne fait passer
    que role et content vers l'API.

    S4 (V1.4, ADR-25) : cloud_content = version PSEUDONYMISÉE de
    l'échange pour le cloud, stockée localement. content garde le
    texte réel (affichage, mémoire locale, copie) ; seule la vue API
    du cloud (history_for_api) lit cloud_content. Vide = échange non
    pseudonymisé, la clé n'est même pas posée.
    """
    entry = {"role": role, "content": content, "backend": backend}
    if cloud_content and cloud_content != content:
        entry["cloud_content"] = cloud_content
    return entry


def build_messages(
    selected_text: str, history: list, user_text: str, images: list = None,
    system_prompt: str = None, pseudo_notes: list = None,
) -> list:
    """Construit la liste de messages envoyée au backend.

    Important (retour terrain 31/12, prouvé par test API direct) : le
    contexte (sélection ou fichier joint) voyage dans le DERNIER message
    user, PAS dans le message system. Deux pièges successifs : ( 1 )
    l'API Mistral n'honore pas un deuxième message "system" séparé, le
    contexte était perdu (retour terrain n°7) ; ( 2 ) fusionné dans le
    PREMIER message system, mistral-small-latest l'ignore dès que
    l'historique n'est pas vide : le pdf joint était « invisible »
    après quelques échanges (refus « je ne peux pas analyser un
    fichier sans son contenu » avec 6271 car. dans le system et
    16 messages d'historique ; même payload à historique vide : OK).
    Dans le dernier message user, le contexte est lu dans tous les cas,
    même après un refus antérieur dans l'historique. L'historique ne
    stocke que la question nue : le contexte est refusionné à CHAQUE
    envoi tant qu'un joint est actif (selected_text), donc les
    questions de suivi le reçoivent aussi.

    system_prompt : prompt actif (S5, ADR-10), défaut SYSTEM_PROMPT.

    Les images (base64) ne sont attachées qu'au DERNIER message user : le
    format est celui de l'API Ollama (champ "images" par message). Elles ne
    partent jamais vers le cloud (voir backends.strip_images).
    """
    system = system_prompt or SYSTEM_PROMPT
    messages = [{"role": "system", "content": system}]
    # S1 (V1.4, ADR-21) : l'historique peut porter des métadonnées
    # locales (backend) ; seuls role et content partent vers l'API.
    messages.extend(
        {"role": m["role"], "content": m["content"]} for m in history
    )
    user_content = user_text
    # S4 (V1.4, ADR-25) : la déclaration des pseudonymes voyage dans le
    # DERNIER message user, comme le contexte joint (un message system
    # supplémentaire n'est pas honoré par l'API, et le premier est ignoré
    # dès que l'historique grandit : même constat que le contexte).
    # Elle part à CHAQUE envoi cloud tant que la table est active : les
    # pseudonymes des échanges précédents doivent rester déclarés.
    if pseudo_notes:
        user_content += "\n\n" + "\n".join(pseudo_notes)
    if selected_text:
        user_content += (
            "\n\nTexte joint par l'utilisateur (contenu du fichier ou sélection) :\n"
            f'"""\n{selected_text}\n"""'
        )
    user_message = {"role": "user", "content": user_content}
    if images:
        user_message["images"] = list(images)
    messages.append(user_message)
    return messages


# S2 (V1.4, ADR-22) : filtre d'historique réglable. "cloud_only" =
# double mémoire (défaut recommandé) ; "full" = tout part.
CLOUD_HISTORY_CLOUD_ONLY = "cloud_only"
CLOUD_HISTORY_FULL = "full"


def cloud_history_mode(config: dict) -> str:
    """S2 (V1.4, ADR-22) : mode d'historique pour les envois cloud.

    "cloud_only" = double mémoire : le cloud ne voit que les échanges
    faits en cloud. "full" : tout l'historique part. Valeur inconnue
    ou absente -> cloud_only : une faute de frappe dans config.json
    ne doit JAMAIS provoquer un export silencieux de tout
    l'historique.
    """
    mode = config.get("cloud_history_mode", CLOUD_HISTORY_CLOUD_ONLY)
    if mode not in (CLOUD_HISTORY_CLOUD_ONLY, CLOUD_HISTORY_FULL):
        return CLOUD_HISTORY_CLOUD_ONLY
    return mode


def history_for_backend(history: list, backend: str, mode: str) -> list:
    """S2 (V1.4, ADR-22) : extrait de l'historique à envoyer à un backend.

    Filtre volontairement ASYMÉTRIQUE : le backend local ne quitte
    jamais la machine ; lui retirer des échanges ne protège rien et
    dégrade ses réponses. Il garde donc tout. Le cloud, lui, ne
    reçoit que ses propres échanges en mode double mémoire. Les
    entrées sans backend (aucune n'est créée depuis S1) sont exclues
    du cloud par prudence. Retourne une copie : self.history n'est
    jamais modifié ici.
    """
    if backend != "mistral" or mode == CLOUD_HISTORY_FULL:
        return list(history)
    return [m for m in history if m.get("backend") == "mistral"]


# S4 (V1.4, ADR-25) : pseudonymisation déclarative v1 (tranche E09).
# Préfixes des pseudonymes par type d'entité : le pseudo = préfixe + "_"
# + 4 hexa majuscules (ex PERS_3F7A). Type + hexa plutôt qu'un hexa nu :
# plus robuste pour la tokenisation du modèle, et la déclaration envoyée
# dans le contexte préserve le TYPE de l'entité (personne, projet...)
# sans jamais sa valeur.
PSEUDO_TYPE_PREFIXES = [
    ("PERSONNE", "PERS"),
    ("PROJET", "PROJ"),
    ("SOCIETE", "SOC"),
    ("AUTRE", "VAR"),
]
PSEUDO_TYPE_LABELS = {
    "PERSONNE": "un nom de personne",
    "PROJET": "un nom de projet",
    "SOCIETE": "un nom de société",
    "AUTRE": "un terme masqué",
}
PSEUDO_HEX_CHARS = "0123456789ABCDEF"


def pseudonymization_enabled(config: dict) -> bool:
    """S4 (ADR-25) : la pseudonymisation des envois cloud est-elle activée ?

    OFF par défaut (elle ne sert que pour les questions sensibles) ;
    toute valeur autre que le booléen True dans config.json -> False :
    jamais d'envoi pseudonymisé (ni de bloc de validation) sur une
    faute de frappe ou une valeur exotique.
    """
    return config.get("pseudonymization_enabled", False) is True


def declared_terms(config: dict) -> list:
    """S4 (ADR-25) : termes protégés déclarés dans les réglages, normalisés.

    config["pseudonymization_terms"] = liste de {"term": ..., "type": ...}.
    Normalisation : termes vides ignorés, type inconnu -> "AUTRE", doublons
    insensibles à la casse fusionnés (le dernier type déclaré gagne).
    Retourne des dicts {"term", "type"} dans l'ordre de déclaration.
    """
    raw = config.get("pseudonymization_terms") or []
    if not isinstance(raw, list):
        return []
    known = {t for t, _p in PSEUDO_TYPE_PREFIXES}
    seen = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        term = str(item.get("term", "")).strip()
        if not term:
            continue
        kind = str(item.get("type", "AUTRE")).strip().upper()
        if kind not in known:
            kind = "AUTRE"
        key = term.lower()
        if key in seen:
            seen[key]["type"] = kind  # doublon : le dernier type déclaré gagne
        else:
            seen[key] = {"term": term, "type": kind}  # 1re casse déclarée conservée
    return list(seen.values())


def pseudo_prefix(kind: str) -> str:
    """S4 : préfixe de pseudonyme pour un type d'entité (AUTRE si inconnu)."""
    for known, prefix in PSEUDO_TYPE_PREFIXES:
        if kind == known:
            return prefix
    return "VAR"


def generate_pseudo(kind: str, taken: set) -> str:
    """S4 : génère un pseudonyme unique (préfixe + 4 hexa majuscules).

    taken = ensemble des pseudos déjà attribués dans la conversation :
    la boucle évite une collision (16^4 = 65 536 combinaisons par
    préfixe, le tirage finira par tomber sur un code libre).
    """
    prefix = pseudo_prefix(kind)
    while True:
        code = "".join(random.choice(PSEUDO_HEX_CHARS) for _ in range(4))
        candidate = f"{prefix}_{code}"
        if candidate not in taken and candidate.upper() not in {
            p.upper() for p in taken
        }:
            return candidate


def _term_pattern(term: str):
    """S4 : regex de repérage d'un terme, insensible à la casse, bornée par
    des frontières de mot Unicode (pas de remplacement au milieu d'un mot
    plus long ; les accents sont gérés par le mode str par défaut)."""
    return re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)


def _strip_diacritics(text: str) -> str:
    """S4.1 : retire les diacritiques (é -> e) par décomposition NFKD.

    Gratuit et déterministe : aucune table d'accents à maintenir, toutes
    les lettres accentuées du script latin passent par le même
    mécanisme Unicode."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def match_fold(text: str) -> str:
    """S4.1 (ADR-26) : forme de comparaison d'un texte : minuscules,
    sans diacritiques, tout séparateur ramené à un espace unique.

    Retour terrain S4 : la casse était déjà neutralisée, mais un accent
    oublié faisait passer un terme en clair alors que le modèle le
    reconnaissait très bien. Toutes les distances de S4.1 se mesurent
    sur cette forme : casse, accents et espacements multiples ne
    doivent JAMAIS faire passer un terme protégé."""
    lowered = _strip_diacritics(text).lower()
    return " ".join(re.sub(r"[^\w]+", " ", lowered).split())


def damerau_levenshtein(a: str, b: str, cutoff: int = None) -> int:
    """S4.1 (ADR-26) : distance de Damerau-Levenshtein, variante OSA
    (transpositions comptées pour 1 : « algorihtme » vs « algorithme »
    = 1, pas 2 : c'est la faute de frappe la plus fréquente, le plan
    écarté les n-grammes et la phonétique, calibrés anglais).

    cutoff = arrêt anticipé : dès que la meilleure valeur d'une ligne
    dépasse le seuil, on renvoie cutoff+1 (sentinelle « au-delà »)
    sans finir le calcul, et un écart de longueur manifeste est
    tranché avant toute boucle : un contexte joint de plusieurs
    dizaines de Ko ne doit jamais ramer sur une comparaison."""
    if a == b:
        return 0
    len_a, len_b = len(a), len(b)
    if cutoff is not None and abs(len_a - len_b) > cutoff:
        return cutoff + 1
    if len_a == 0:
        return len_b
    if len_b == 0:
        return len_a
    prev2 = None
    prev = list(range(len_b + 1))
    for i in range(1, len_a + 1):
        current = [i] + [0] * len_b
        for j in range(1, len_b + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            value = min(prev[j] + 1, current[j - 1] + 1, prev[j - 1] + cost)
            if (
                i > 1 and j > 1
                and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]
            ):
                value = min(value, prev2[j - 2] + 1)
            current[j] = value
        if cutoff is not None and min(current) > cutoff:
            return cutoff + 1
        prev2 = prev
        prev = current
    return prev[len_b]


def fuzzy_threshold(term_len: int) -> int:
    """S4.1 (ADR-26) : tolérance de fautes selon la longueur du terme.

    0 en dessous de 5 caractères (un fuzzy sur un mot court fabrique
    des faux positifs : « chat » attraperait « char »), 1 de 5 à 8, 2 à
    partir de 9 : un oubli de lettre ou une coquille est rattrapé,
    jamais une réécriture. À 0, les fenêtres restent calculées : la
    neutralisation casse/accents (match_fold) s'applique toujours,
    seule la tolérance de faute est interdite."""
    if term_len < 5:
        return 0
    if term_len < 9:
        return 1
    return 2


def find_term_occurrences(text: str, term: str) -> list:
    """S4.1 (ADR-26) : toutes les occurrences d'un terme dans un texte.

    D'abord les occurrences EXACTES (regex S4, frontières de mot,
    casse indifférente, distance 0), puis les occurrences FLUES : les
    fenêtres de k-1, k et k+1 mots (k = mots du terme) sont comparées
    au terme via match_fold (casse, accents et espacements
    neutralisés) à distance de Damerau-Levenshtein bornée par
    fuzzy_threshold ; les fenêtres rattrapent un espace inséré ou
    supprimé dans le terme, le cutoff borne le coût. Toute fenêtre
    chevauchant une occurrence déjà retenue est écartée (pas de
    double remplacement). Chaque occurrence = {"start", "end",
    "seen", "distance"} : seen = texte original aperçu, distance =
    0 pour une reconnaissance exacte, sinon le nombre d'éditions."""
    occurrences = [
        {"start": m.start(), "end": m.end(), "seen": m.group(0), "distance": 0}
        for m in _term_pattern(term).finditer(text)
    ]
    if not text:
        return occurrences
    folded_term = match_fold(term)
    threshold = fuzzy_threshold(len(folded_term))
    word_count = len(folded_term.split())
    tokens = [
        (m.start(), m.end(), match_fold(m.group(0)))
        for m in re.finditer(r"\w+", text)
    ]
    low = len(folded_term) - threshold
    high = len(folded_term) + threshold
    for size in (word_count - 1, word_count, word_count + 1):
        if size < 1:
            continue
        for start_idx in range(0, max(0, len(tokens) - size + 1)):
            window = tokens[start_idx:start_idx + size]
            joined = " ".join(token[2] for token in window)
            if not (low <= len(joined) <= high):
                continue
            win_start, win_end = window[0][0], window[-1][1]
            if any(
                win_start < occ["end"] and occ["start"] < win_end
                for occ in occurrences
            ):
                continue
            distance = damerau_levenshtein(joined, folded_term, cutoff=threshold)
            if distance > threshold:
                continue
            occurrences.append({
                "start": win_start,
                "end": win_end,
                "seen": text[win_start:win_end],
                "distance": distance,
            })
    occurrences.sort(key=lambda occ: occ["start"])
    return occurrences


def apply_pseudonyms(text: str, table: dict) -> str:
    """S4 : remplace chaque terme de la table par son pseudonyme.

    table = {terme: {"pseudo": ..., "type": ...}} (par conversation).
    Insensible à la casse, toutes les occurrences, le reste est
    laissé tel quel. Le texte sans aucun terme détecté revient
    inchangé (aucune trace, aucun reshape).

    S4.1 (ADR-26) : le repérage passe par find_term_occurrences : les
    variantes proches du terme (accent oublié, coquille, espace
    inséré) sont remplacées comme le terme exact, une fois le terme
    validé. Rien ne change pour les occurrences exactes."""
    for term in sorted(table, key=len, reverse=True):
        for occ in reversed(find_term_occurrences(text, term)):
            text = text[:occ["start"]] + table[term]["pseudo"] + text[occ["end"]:]
    return text


def pending_pseudonyms(config: dict, table: dict, user_text: str, context_text: str, shared_texts: list = None) -> list:
    """S4 (V1.4, ADR-25) : candidats de pseudonymisation pour ce message.

    Un candidat = terme déclaré dans les réglages, switch activé,
    détecté dans la question OU le texte joint (sélection/fichier)
    et pas encore dans la table de la conversation. Le pseudo est
    PROPOSÉ ici (le bloc de validation l'affiche) mais n'entre
    dans la table qu'au clic de validation : un candidat décoché
    ou un envoi local ne réserve rien. Retourne une liste de
    dicts {"term", "type", "pseudo", "count", "samples"} : count =
    occurrences cumulées dans la question, le texte joint et
    l'historique partagé, samples = formes aperçues (max 3), qui
    alimentent l'affichage des variantes dans le bloc.

    S4.1 (ADR-26) : la détection est FLUE. Retour terrain S4 : un
    accent oublié ou une coquille faisait passer le terme en clair
    alors que le modèle le reconnaissait très bien. Maintenant une
    occurrence EXACTE ou PROCHE déclenche le bloc (find_term_occurrences),
    et chaque variante détectée est montrée avant l'envoi.

    S4.2 (ADR-28, retour terrain S5) : shared_texts = contenus RÉELS
    des échanges locaux qui partiront au cloud en mode « tout
    partager » (l'appelant ne passe que ce qui part réellement).
    Un terme protégé cité uniquement là (ex « ECM » discuté en local,
    question cloud qui dit « cette entreprise ») déclenchait le
    bloc pour RIEN et partait en clair dans l'historique : il est
    maintenant proposé dans le bloc ; validé, il entre en table et
    l'historique partagé part codé (history_for_api, à la volée)."""
    if not pseudonymization_enabled(config):
        return []
    direct_texts = [t for t in (user_text, context_text) if t]
    shared = [t for t in (shared_texts or []) if t]
    texts = direct_texts + shared
    if not texts:
        return []
    candidates = []
    taken = {entry["pseudo"] for entry in table.values()}
    for declared in declared_terms(config):
        term = declared["term"]
        if term in table:
            continue  # déjà attribué : même pseudo pour toute la conversation
        occurrences = []
        shared_count = 0
        for index, text in enumerate(texts):
            found = find_term_occurrences(text, term)
            if index >= len(direct_texts):
                shared_count += len(found)
            occurrences.extend(found)
        if not occurrences:
            continue
        samples = []
        for occ in occurrences:
            if occ["seen"] not in samples:
                samples.append(occ["seen"])
            if len(samples) >= 3:
                break
        candidates.append({
            "term": term,
            "type": declared["type"],
            "pseudo": generate_pseudo(declared["type"], taken),
            "count": len(occurrences),
            "samples": samples,
            "shared_count": shared_count,
        })
        taken.add(candidates[-1]["pseudo"])
    return candidates


def pseudo_declaration_lines(table: dict) -> list:
    """S4 : déclaration des pseudonymes pour le contexte envoyé au cloud.

    Ne révèle JAMAIS la valeur réelle : chaque ligne dit que le code
    désigne un TYPE d'entité (nom de personne, nom de projet), rien de
    plus. Envoyée dans le DERNIER message user (même constat que le
    contexte joint : un message system séparé ou fusionné n'est pas
    honoré par le modèle dès que l'historique grandit).
    """
    lines = []
    for term, entry in table.items():
        label = PSEUDO_TYPE_LABELS.get(entry["type"], PSEUDO_TYPE_LABELS["AUTRE"])
        lines.append(f"{entry['pseudo']} est un pseudonyme désignant {label}.")
    if not lines:
        return []
    return [
        "Notes de pseudonymisation de l'utilisateur : les codes suivants "
        "sont des pseudonymes ; utilise-les tels quels dans ta réponse :",
        *lines,
    ]


def translate_pseudonyms(reply: str, table: dict) -> tuple:
    """S4 : traduction inverse au retour du cloud.

    Retraduit chaque pseudonyme en terme réel : le remplacement tolère
    les petites variations du modèle (casse, séparateur oublié :
    PERS_3F7A, pers 3f7a, PERS-3F7A, PERS3F7A). Retourne (texte_traduit,
    echecs) où echecs = liste des traces de codes détectées dans le
    texte traduit mais non remplacées : la DÉTECTION est plus large
    que la traduction (jusqu'à 2 caractères quelconques non
    alphanumériques entre le préfixe et l'hexa, ex « PERS.3F7A »),
    sinon un remplacement raté serait aussi indétectable. L'app
    affiche chaque échec en VISIBLE, jamais de raté silencieux.
    """
    def _patterns(pseudo):
        cut = pseudo.rindex("_")
        head, tail = pseudo[:cut], pseudo[cut + 1:]
        strict = re.compile(
            re.escape(head) + r"[\s_-]?" + re.escape(tail), re.IGNORECASE
        )
        large = re.compile(
            re.escape(head) + r"[^A-Za-z0-9]{0,2}" + re.escape(tail),
            re.IGNORECASE,
        )
        return strict, large

    translated = reply
    entries = sorted(
        table.items(),
        key=lambda pair: len(pair[1]["pseudo"]), reverse=True,
    )
    for term, entry in entries:
        strict, _large = _patterns(entry["pseudo"])
        translated = strict.sub(term, translated)
    failures = []
    for term, entry in entries:
        _strict, large = _patterns(entry["pseudo"])
        match = large.search(translated)
        if match:
            failures.append({
                "pseudo": entry["pseudo"], "term": term,
                "seen": match.group(0),
            })
    return translated, failures


def history_for_api(history: list, backend: str, pseudo_table: dict = None) -> list:
    """S4 (ADR-25) : vue de l'historique à envoyer à l'API.

    Pour le cloud, chaque entrée pseudonymisée porte sa version
    pseudonymisée dans la clé locale "cloud_content" : c'est elle qui
    repart (le terme réel ne re-quitte JAMAIS la machine, même si le
    switch est coupé ou la table purgée en cours de conversation).
    Les autres backends reçoivent le contenu d'affichage. Retourne
    une copie de dicts ne contenant que role et content.

    S4.2 (ADR-28, retour terrain S5) : en mode « tout partager », les
    échanges LOCAUX partent aussi au cloud. Leurs contenus réels
    peuvent mentionner un terme protégé validé dans la conversation
    (ex « ECM » cité en local, puis question cloud sans le mot) :
    l'entrée partagée est pseudonymisée À LA VOLÉE avec la table
    courante (jamais stockée : la mémoire locale garde le texte réel).
    Sans table, ou pour le local, rien ne change.
    """
    out = []
    for m in history:
        content = m["content"]
        if backend == "mistral":
            if m.get("cloud_content"):
                content = m["cloud_content"]
            elif pseudo_table:
                content = apply_pseudonyms(content, pseudo_table)
        out.append({"role": m["role"], "content": content})
    return out


def transparency_line(
    backend: str, mode: str, history: list, context_len: int,
    isolated: bool = False,
) -> str:
    """S5 (V1.4, ADR-27) : ligne de transparence PERMANENTE.

    Affiche en continu ce qui partira au prochain envoi : la longueur du
    contexte joint et le nombre de messages d'historique ENVOYÉS
    (history_for_backend, donc ce qui part réellement : en double
    mémoire, le cloud ne voit que ses propres échanges). Quand le filtre
    réduit l'envoi, le format « envoyés/total » rappelle que la mémoire
    locale (🧹, ↩️) est plus riche que ce qui part. Le clic ouvre
    l'aperçu complet (_show_transparency_preview).

    S6 (ADR-29) : question isolée armée -> ni contexte ni historique ne
    partiront, quel que soit le backend ou le mode : la ligne le dit
    explicitement au lieu d'afficher des compteurs qui ne partira pas.
    """
    label = "☁️ CLOUD" if backend == "mistral" else "🖥️ LOCAL"
    if isolated:
        return (
            f"📤 Prochain envoi {label} : question isolée (aucun contexte, "
            "aucun historique) (clic : aperçu de ce qui part)"
        )
    sent = len(history_for_backend(history, backend, mode))
    total = len(history)
    context_part = f"contexte {context_len} car." if context_len else "aucun contexte"
    if sent == total:
        history_part = f"historique {sent} message(s)"
    else:
        history_part = f"historique {sent}/{total} message(s)"
    return (
        f"📤 Prochain envoi {label} : {context_part}, {history_part} "
        "(clic : aperçu de ce qui part)"
    )


def transparency_preview_lines(
    backend: str, mode: str, history: list, context_text: str,
    system_prompt: str, pseudo_notes: list = None, image_names: list = None,
    pseudo_table: dict = None, isolated: bool = False,
) -> list:
    """S5 (V1.4, ADR-27) : aperçu COMPLET de ce qui part au prochain envoi.

    Liste chaque élément avec son contenu réel : prompt système actif,
    historique envoyé (history_for_api : pour le cloud, les versions
    pseudonymisées, cloud_content, car ce sont elles qui partent),
    contexte joint (l'appelant passe le texte TEL qu'il partirait :
    pseudonymisé si la table est active), déclaration des pseudonymes,
    images jointes. La question s'ajoute au moment de l'envoi : elle
    n'existe pas encore. Fidélité E08 : on montre ce qui part, pas la
    version locale.

    S6 (ADR-29) : question isolée armée -> l'aperçu reste fidèle à
    l'envoi réel : historique vide, contexte absent, ligne dédiée pour
    dire que rien d'autre que la question ne partira.
    """
    label = "☁️ CLOUD" if backend == "mistral" else "🖥️ LOCAL"
    lines = [f"📤 Aperçu de ce qui part au prochain envoi ({label}) :", ""]
    lines.append(f"— Prompt système actif ({len(system_prompt)} car.) :")
    lines.append(f"    {system_prompt}")
    lines.append("")
    if isolated:
        lines.append(
            "— Mode question isolée : ni contexte ni historique ne "
            "partiront, quelle que soit la mémoire locale."
        )
        send_history = []
        # Fidélité E08 : même si l'appelant passe encore le contexte
        # local, il ne part pas : l'aperçu ne doit pas le montrer.
        context_text = ""
    else:
        send_history = history_for_api(
            history_for_backend(history, backend, mode), backend, pseudo_table
        )
    if send_history:
        shown = (
            f"— Historique envoyé ({len(send_history)} message(s)"
            f" sur {len(history)} en mémoire) :"
        )
        lines.append(shown)
        for message in send_history:
            lines.append(f"    [{message['role']}] {message['content']}")
    else:
        lines.append("— Historique envoyé : vide")
    lines.append("")
    if context_text:
        lines.append(f"— Contexte joint ({len(context_text)} car.) :")
        lines.append('    """')
        lines.append(f"    {context_text}")
        lines.append('    """')
    else:
        lines.append("— Contexte joint : aucun")
    lines.append("")
    if pseudo_notes:
        lines.append(f"— Déclaration des pseudonymes ({len(pseudo_notes)} ligne(s)) :")
        lines.extend(f"    {note}" for note in pseudo_notes)
        lines.append("")
    names = list(image_names or [])
    if names:
        lines.append("— Images jointes : " + ", ".join(names))
    else:
        lines.append("— Images jointes : aucune")
    lines.append("")
    lines.append("(votre question s'ajoute à ces éléments au moment de l'envoi)")
    return lines


def backend_hint(backend: str, config: dict, reachable: bool = True) -> str:
    """Aide affichée quand aucune source Mistral n'est utilisable."""
    if backend == "mistral":
        if not mistral_api_key(config):
            return "Aucune clé API : définissez la variable d'environnement MISTRAL_API_KEY."
        return ""
    if not reachable:
        return (
            "Ollama indisponible : installez-le (bouton « Installer Ollama... » ou ollama.com) "
            "ou définissez MISTRAL_API_KEY."
        )
    return ""


def is_model_missing_error(error_text: str, backend: str) -> bool:
    """Vrai si l'erreur indique un modèle Ollama absent (404 « model not found »).

    Sert à proposer le téléchargement du modèle quand Ollama tourne mais
    que le modèle par défaut n'a jamais été téléchargé.
    """
    return backend == "ollama" and "not found" in error_text


def apply_api_key(config: dict, key: str) -> str:
    """Enregistre la clé dans l'environnement du processus (jamais dans un fichier).

    Retourne le backend effectif après application.
    """
    env_name = config.get("mistral_api_key_env", "MISTRAL_API_KEY")
    if key:
        os.environ[env_name] = key
    return resolve_backend(config)


def compute_window_size(req_width: int, req_height: int, screen_w: int, screen_h: int):
    """Taille et position de la fenêtre : assez grande pour tout le contenu requis.

    Corrige la fenêtre fixe 560x560 qui coupait les boutons du bas (Envoyer,
    Copier la réponse, Appliquer) selon le contenu et le DPI Windows.
    """
    width = min(max(req_width + 20, MIN_WIDTH), max(MIN_WIDTH, screen_w - 80))
    height = min(max(req_height + 20, MIN_HEIGHT), max(MIN_HEIGHT, screen_h - 120))
    x = max(0, (screen_w - width) // 2)
    y = max(0, (screen_h - height) // 3)
    return width, height, x, y


def build_setx_command(env_name: str, key: str) -> list:
    """Commande setx : enregistre la clé dans l'environnement utilisateur Windows."""
    return ["setx", env_name, key]


def save_api_key_persistent(env_name: str, key: str) -> bool:
    """Enregistre la clé via setx (registre utilisateur) ; False hors Windows ou en échec."""
    if not IS_WINDOWS:
        return False
    try:
        # Retour terrain 31/12 : setx sort son message en code page OEM
        # (cp850 : « SUCCÈS » contient le byte 0x90), que le décodage texte
        # par défaut (cp1252) refuse → UnicodeDecodeError dans le thread de
        # lecture du subprocess → app figée. errors="replace" suffit : seul
        # le code retour compte.
        proc = subprocess.run(
            build_setx_command(env_name, key),
            capture_output=True, text=True, errors="replace",
        )
    except OSError:
        return False
    return proc.returncode == 0


VK_CONTROL = 0x11
VK_MENU = 0x12
VK_M = 0x4D
WM_KEYDOWN = 0x0100
# Avec Alt maintenu, Windows livre WM_SYSKEYDOWN au hook bas niveau,
# pas WM_KEYDOWN : Ctrl+Alt+M n'etait jamais vu (retour terrain lot 1).
WM_SYSKEYDOWN = 0x0104
WH_KEYBOARD_LL = 13
# RegisterHotKey : API officielle des raccourcis globaux (méthode
# principale ; le hook clavier reste en repli). Retour terrain lot 1 :
# SetWindowsHookExW refusé par Windows (antivirus et hooks d'exe non
# signé), RegisterHotKey passe car c'est l'API standard des raccourcis.
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
HOTKEY_ID = 1


def read_file_text(path: str, max_chars: int = 60000) -> tuple:
    """Lit le texte d'un fichier joint (txt, md, pdf, docx...). Retourne (texte, erreur).

    L'erreur vaut '' quand tout va bien. docx est lu sans dépendance via
    zipfile (word/document.xml), pdf via pypdf. Les fichiers plus longs que
    max_chars sont tronqués : le modèle ne reçoit que le début.
    """
    p = Path(path)
    if not p.is_file():
        return "", f"fichier introuvable : {path}"
    suffix = p.suffix.lower()
    try:
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                return "", "pdf non lisible : module pypdf absent du build"
            reader = PdfReader(str(p))
            parts = []
            for page in reader.pages:
                parts.append(page.extract_text() or "")
            text = "\n".join(parts)
            if not text.strip() and reader.pages:
                return "", (
                    "le pdf ne contient pas de texte lisible "
                    "(pdf scanné ? l'OCR n'est pas pris en charge)"
                )
        elif suffix == ".docx":
            import re
            import zipfile

            with zipfile.ZipFile(p) as archive:
                xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
            xml = re.sub(r"</w:p>", "\n", xml)
            text = re.sub(r"<[^>]+>", "", xml)
            text = (
                text.replace("&amp;", "&")
                .replace("&lt;", "<")
                .replace("&gt;", ">")
                .replace("&quot;", '"')
                .replace("&apos;", "'")
            )
        elif suffix in {".txt", ".md", ".py", ".json", ".csv", ".log", ""}:
            raw = p.read_bytes()
            text = ""
            for encoding in ("utf-8-sig", "utf-8", "latin-1"):
                try:
                    text = raw.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
        else:
            return "", f"type non lu pour l'instant : {suffix} (txt, md, pdf, docx, images)"
    except Exception as exc:
        return "", f"lecture impossible : {exc}"
    text = text.strip()
    if not text:
        return "", "le fichier ne contient pas de texte lisible"
    if len(text) > max_chars:
        text = text[:max_chars] + "\n... (fichier tronqué)"
    return text, ""


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff", ".jfif"}


def read_image_b64(path: str, max_side: int = 1024) -> tuple:
    """Lit une image et retourne (base64_png, erreur), prête pour Ollama.

    L'image est réduite à max_side pixels de côté (économie de RAM et de
    réseau local : moondream n'a pas besoin d'une photo pleine résolution).
    """
    p = Path(path)
    if not p.is_file():
        return "", f"fichier introuvable : {path}"
    if p.suffix.lower() not in IMAGE_SUFFIXES:
        return "", f"type d'image non lu pour l'instant : {p.suffix.lower()}"
    try:
        import base64
        import io

        from PIL import Image
    except ImportError:
        return "", "images non lisibles : module Pillow absent du build"
    try:
        with Image.open(p) as img:
            img = img.convert("RGB")
            img.thumbnail((max_side, max_side))
            buffer = io.BytesIO()
            img.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii"), ""
    except Exception as exc:
        return "", f"lecture impossible : {exc}"


def clipboard_image_b64(max_side: int = 1024) -> tuple:
    """Image du presse-papiers Windows -> (base64_png, erreur).

    Accepte une image copiée (capture, copie d'une image) ou un fichier
    image copié dans l'Explorateur (premier fichier image trouvé).
    """
    if not IS_WINDOWS:
        return "", "presse-papiers image : Windows uniquement pour l'instant"
    try:
        from PIL import ImageGrab
    except ImportError:
        return "", "images non lisibles : module Pillow absent du build"
    grabbed = ImageGrab.grabclipboard()
    if grabbed is None:
        return "", "aucune image dans le presse-papiers"
    import io

    if isinstance(grabbed, list):
        # Fichiers copiés dans l'Explorateur : premier fichier image.
        for candidate in grabbed:
            if Path(candidate).suffix.lower() in IMAGE_SUFFIXES:
                return read_image_b64(candidate, max_side=max_side)
        return "", "aucun fichier image (png, jpg...) dans le presse-papiers"
    try:
        import base64

        from PIL import Image

        img = grabbed.convert("RGB")
        img.thumbnail((max_side, max_side))
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii"), ""
    except Exception as exc:
        return "", f"lecture impossible : {exc}"


def start_global_hotkey(app):
    """Raccourci global Ctrl+Alt+M (Windows, via ctypes).

    Méthode principale : RegisterHotKey, l'API officielle des raccourcis
    globaux. Repli : hook clavier bas niveau (WH_KEYBOARD_LL). Les deux
    vivent dans un thread dédié avec sa propre boucle de messages
    Windows. Le callback / WM_HOTKEY appelle app.on_hotkey via
    app.after(). Retourne l'état à garder en vie (avec les clés
    "installed", "method", "error"), ou None hors Windows.
    """
    if not IS_WINDOWS:
        return None
    import ctypes
    from ctypes import wintypes

    # ULONG_PTR n'existe pas dans ctypes.wintypes (Python 3.12) :
    # c_size_t fait la taille d'un pointeur (32/64 bits), c'est l'équivalent
    # officiel recommandé par la doc ctypes (retour terrain n°7).
    ULONG_PTR = ctypes.c_size_t

    class KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("vkCode", wintypes.DWORD),
            ("scanCode", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    state = {"hook": None, "proc": None, "installed": False, "method": "", "error": ""}

    def callback(code, wParam, lParam):
        try:
            # Alt maintenu => WM_SYSKEYDOWN : tester les deux, sinon
            # Ctrl+Alt+M passe inapercu du hook (retour terrain lot 1).
            if code == 0 and wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                ctrl = user32.GetAsyncKeyState(VK_CONTROL) & 0x8000
                alt = user32.GetAsyncKeyState(VK_MENU) & 0x8000
                if kb.vkCode == VK_M and ctrl and alt:
                    app.after(0, app.on_hotkey)
        except Exception:
            pass
        return user32.CallNextHookEx(state["hook"], code, wParam, lParam)

    # LRESULT fait 64 bits : c_long (32 bits) tronquerait la valeur de
    # retour sur un process 64 bits.
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    state["proc"] = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
    )(callback)

    def runner():
        # Méthode 1 : RegisterHotKey. WM_HOTKEY arrive dans la boucle de
        # messages du thread. C'est l'API standard des raccourcis globaux :
        # pas de surveillance de toutes les touches, donc pas de raison
        # pour un antivirus de la bloquer.
        registered = False
        hotkey_err = 0
        try:
            registered = bool(
                user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT, VK_M)
            )
            if registered:
                state["installed"] = True
                state["method"] = "RegisterHotKey"
            else:
                hotkey_err = ctypes.get_last_error()
        except Exception as exc:
            state["error"] = f"RegisterHotKey : {exc}"
            return
        if not registered:
            # Méthode 2 (repli) : hook clavier bas niveau. Souvent refusé
            # par Windows/antivirus pour un exe non signé (retour terrain).
            # Prototypes 64 bits (revue QA lot 1) : HMODULE est une vraie
            # adresse 64 bits, le restype par défaut (int 32 bits) le
            # tronquerait, même classe de bug que le presse-papiers
            # (retour terrain 29/12). HHOOK est un handle USER garanti
            # 32 bits par Windows, mais on pose le restype par uniformité.
            try:
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.GetModuleHandleW.restype = ctypes.c_void_p
                kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
                user32.SetWindowsHookExW.restype = ctypes.c_void_p
                # Retour terrain 31/12 (log debug, session 13:10) : sans
                # argtypes, le hmod 64 bits (argument 3) passait par la
                # conversion int 32 bits par défaut -> OverflowError
                # « int too long to convert » des que GetModuleHandleW
                # renvoie une adresse haute : le repli hook etait mort,
                # la 2e instance n'avait AUCUN raccourci (actif=False).
                # Prototypes explicites (convention du projet).
                user32.SetWindowsHookExW.argtypes = [
                    ctypes.c_int,      # idHook
                    ctypes.c_void_p,   # lpfn (procedure de hook)
                    ctypes.c_void_p,   # hmod (HMODULE : vraie adresse 64 bits)
                    ctypes.c_uint32,   # dwThreadId
                ]
                hmod = kernel32.GetModuleHandleW(None)
                state["hook"] = user32.SetWindowsHookExW(
                    WH_KEYBOARD_LL, state["proc"], hmod, 0
                )
            except Exception as exc:
                state["error"] = f"RegisterHotKey (erreur {hotkey_err}) puis hook : {exc}"
                return
            if not state["hook"]:
                hook_err = ctypes.get_last_error()
                state["error"] = (
                    f"RegisterHotKey a échoué (erreur Windows {hotkey_err}) et "
                    f"SetWindowsHookExW a échoué (erreur Windows {hook_err} ; "
                    "les antivirus bloquent souvent les hooks clavier des "
                    "exes non signés, vérifie la protection en temps réel)"
                )
                return
            state["installed"] = True
            state["method"] = "hook clavier"
        msg = wintypes.MSG()
        # Boucle de messages : tant qu'elle vit, le raccourci vit.
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if registered and msg.message == WM_HOTKEY:
                app.after(0, app.on_hotkey)
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    thread = threading.Thread(target=runner, daemon=True, name="hotkey-hook")
    thread.start()
    return state


_hidden_files = set()


def _ensure_hidden(path) -> None:
    """S4 (V1.3, décision Germain 31/12) : pose l'attribut caché Windows
    sur nos fichiers (config.json, debug.log, error.log) pour ne pas
    encombrer le dossier de l'exe dans l'Explorateur. Mémoïsé : un seul
    essai par fichier et par session, même en cas d'échec (cosmétique,
    jamais une cause d'erreur)."""
    if path in _hidden_files:
        return
    _hidden_files.add(path)
    set_hidden(path)


def _debug_log_path() -> Path:
    """Log de débogage (retour terrain 29/12) : suit chaque étape de la
    capture (raccourci, presse-papiers, Ctrl+C simulé) pour diagnostiquer
    les pannes « aucune sélection détectée ». À côté de l'exe, repli
    %TEMP%. Fichier texte pur, supprimable à tout moment."""
    if getattr(sys, "frozen", False):
        try:
            return Path(sys.executable).with_name("MistralDePoche.debug.log")
        except OSError:
            pass
    import tempfile

    return Path(tempfile.gettempdir()) / "MistralDePoche.debug.log"


def _debug_trace(message: str) -> None:
    try:
        path = _debug_log_path()
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
        _ensure_hidden(path)
    except OSError:
        pass


# Brancher la trace de capture.py sur notre log (voir capture.TRACE).
capture_mod.TRACE = _debug_trace


def _error_log_path() -> Path:
    if getattr(sys, "frozen", False):
        try:
            path = Path(sys.executable).with_name("MistralDePoche.error.log")
            with open(path, "a", encoding="utf-8"):
                pass
            return path
        except OSError:
            pass
    import tempfile

    return Path(tempfile.gettempdir()) / "MistralDePoche.error.log"


def log_exception(exc_type, exc, tb) -> None:
    """Écrit la traceback dans le fichier log et tente une boîte de dialogue.

    Appelé par sys.excepthook, threading.excepthook ET report_callback_exception
    (les exceptions des callbacks Tk ne passent pas par sys.excepthook).
    """
    if exc_type is KeyboardInterrupt:
        # Ctrl+C dans la console = arrêt demandé par l'utilisateur, pas un
        # crash (retour terrain 30/12) : ni error.log ni boîte de dialogue.
        return
    import traceback

    path = None
    try:
        path = _error_log_path()
        with open(path, "a", encoding="utf-8") as f:
            f.write("".join(traceback.format_exception(exc_type, exc, tb)))
            f.write("\n")
        _ensure_hidden(path)
    except OSError:
        pass
    if getattr(sys, "frozen", False):
        try:
            messagebox.showerror(
                "MistralDePoche",
                f"Erreur : {exc}\n\nTraceback enregistrée dans :\n{path or '(indisponible)'}",
            )
        except Exception:
            pass


def _install_error_logging() -> None:
    """En exe fenêtré les tracebacks sont perdues : log fichier + boîte de dialogue."""
    sys.excepthook = log_exception

    def thread_hook(args):
        log_exception(args.exc_type, args.exc_value, args.exc_traceback)

    threading.excepthook = thread_hook


def expected_menu_command() -> str:
    """Commande attendue dans le registre pour le menu contextuel.

    En exe gelé : l'exe reçoit le chemin du fichier cliqué-droit via %1
    (l'Explorateur remplace %1 par le fichier). Le menu contextuel Windows
    n'apparaît que sur les FICHIERS de l'Explorateur, pas sur le texte
    sélectionné dans les applications (limite Windows : le texte sélectionné
    passe par le raccourci Ctrl+Alt+M).
    """
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" "%1"'
    return f'"{sys.executable}" "{Path(__file__).resolve()}" "%1"'


def installed_menu_command() -> str:
    """Commande enregistrée dans HKCU pour le menu contextuel ('' si absent)."""
    if not IS_WINDOWS:
        return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, COMMAND_KEY) as key:
            return winreg.QueryValueEx(key, "")[0]
    except OSError:
        return ""


def install_context_menu() -> int:
    """Installe l'entrée « Discuter avec Mistral » (HKCU, sans admin) vers cet exécutable."""
    if not IS_WINDOWS:
        print("Installation du menu contextuel : réservé à Windows.")
        return 1
    import winreg

    command = expected_menu_command()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, MENU_KEY) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, MENU_LABEL)
        winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, r"shell32.dll,-15")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, COMMAND_KEY) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command)
    print(f"Entrée « {MENU_LABEL} » installée : {command}")
    return 0


class ChatPoc(tk.Tk):
    """Fenêtre de chat minimale : contexte, discussion, copier la réponse."""

    def __init__(self, selected_text: str = "", use_hotkey: bool = True):
        super().__init__()
        self.withdraw()
        self.selected_text = selected_text
        self.config = load_config()
        self.backend = resolve_backend(self.config)
        self.history: list = []
        self.attached_images: list = []  # [{"name": ..., "b64": ...}, ...]
        # S5 (V1.3, décision Germain 31/12) : un seul échange à la fois.
        # _busy = une génération est en cours ; _generation = jeton de
        # génération : toute interruption l'incrémente, et le worker dont
        # le jeton ne correspond plus jette sa réponse (interruption ↩️,
        # nouvelle conversation). Retour terrain 31/12 : deux envois
        # concurrents laissaient la 1re réponse figée sur « Je réfléchis... ».
        self._busy = False
        self._generation = 0
        # S4 (V1.4, ADR-25) : table de pseudonymes de la conversation
        # COURANTE, {terme: {"pseudo": ..., "type": ...}}. Elle vit en
        # mémoire locale uniquement, meurt avec la conversation
        # (🧹) : nouvelle conversation = nouveaux codes, l'ancienne
        # table ne quitte jamais la machine. Les candidats en attente
        # de validation inline (bloc S4) sont dans _inline_pseudo.
        self._pseudo_table: dict = {}
        self._inline_pseudo = None
        # S6 (V1.4, ADR-29) : question isolée armée (bouton 📍) : le
        # prochain envoi partira SANS contexte ni historique, pour le
        # cloud comme pour le local (intention sur la RÉPONSE : une
        # question nue, non influencée par la conversation). État de
        # session uniquement, jamais persisté dans config.json.
        self.isolated_mode = False
        # ADR-20 : relais des 2e lancements (mono-instance) ; l'erreur du
        # poll n'est affichée qu'une fois par changement.
        self._relay_last_error = ""
        self._build_ui()
        self._center_and_show()
        threading.Thread(target=self._status_check, daemon=True).start()
        self._hotkey = None
        if use_hotkey:
            self.after(500, self._start_hotkey)
        # ADR-20 : cette instance tient le verrou mono-instance, elle
        # surveille les demandes des lancements suivants.
        self.after(RELAY_POLL_MS, self._poll_relay)

    def _start_hotkey(self):
        try:
            self._hotkey = start_global_hotkey(self)
        except Exception as exc:
            self._hotkey = None
            self._append(f"⚠ Raccourci Ctrl+Alt+M : échec au démarrage ({exc})\n", "error")

        def report():
            installed = bool(self._hotkey and self._hotkey.get("installed"))
            method = (self._hotkey or {}).get("method", "")
            error = (self._hotkey or {}).get("error", "")
            _debug_trace(
                f"raccourci au démarrage : actif={installed}, "
                f"méthode={method or '?'}, erreur={error or 'aucune'}"
            )
            if installed:
                self._append(
                    "Raccourci global Ctrl+Alt+M actif ✔ "
                    f"(via {method or 'Windows'} ; "
                    "sélectionne du texte n'importe où, puis Ctrl+Alt+M)\n",
                    "meta",
                )
            else:
                detail = f" : {error}" if error else ""
                self._append(
                    f"⚠ Raccourci Ctrl+Alt+M NON actif{detail}\n", "error",
                )

        self.after(1500, report)

    def report_callback_exception(self, exc, val, tb):
        log_exception(exc, val, tb)

    def _build_ui(self):
        self.title(f"MistralDePoche V{APP_VERSION}")
        self.configure(bg=BG)
        self.attributes("-topmost", True)

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=12, pady=(10, 6))
        self.backend_label = tk.Label(top, bg=BG, fg="#666")
        self.backend_label.pack(side="right")
        self._set_backend_label()
        # ADR-8 : boutons de bascule explicite 🖥️ LOCAL / ☁️ CLOUD.
        # Le clic EST la validation E04 ; le choix est persisté en config.
        self.local_btn = tk.Button(
            top, text="🖥️ LOCAL",
            command=lambda: self._switch_backend("ollama"),
            relief="groove", cursor="hand2",
        )
        self.local_btn.pack(side="left")
        self.cloud_btn = tk.Button(
            top, text="☁️ CLOUD",
            command=lambda: self._switch_backend("mistral"),
            relief="groove", cursor="hand2",
        )
        self.cloud_btn.pack(side="left", padx=(6, 0))
        self._refresh_backend_buttons()
        tk.Button(
            top, text="📂 Joindre un fichier",
            command=self._attach_file, relief="groove", cursor="hand2",
        ).pack(side="left")
        # ADR-9 (S3) : panneau Modèles, section lecture (liste /api/tags,
        # RAM totale, recommandations 4/8/16 Go). Les actions (pull, rm,
        # radios) arrivent avec S4.
        tk.Button(
            top, text="⚙️ Paramètres",
            command=self._open_models_panel, relief="groove", cursor="hand2",
        ).pack(side="left", padx=(6, 0))
        # Bouton d'installation assistée d'Ollama : affiché seulement si le
        # diagnostic de démarrage ne détecte ni serveur ni installation.
        self.install_ollama_btn = tk.Button(
            top, text="Installer Ollama...",
            command=self._offer_ollama_install, relief="groove", cursor="hand2",
        )
        # Bouton de téléchargement du modèle : affiché si Ollama est détecté
        # mais que le modèle par défaut n'est pas encore téléchargé.
        self.pull_model_btn = tk.Button(
            top, text="Télécharger le modèle...",
            command=self._ask_pull_model, relief="groove", cursor="hand2",
        )

        if not mistral_api_key(self.config):
            self.key_frame = tk.Frame(self, bg=BG)
            self.key_frame.pack(fill="x", padx=12, pady=(0, 4))
            key_row = tk.Frame(self.key_frame, bg=BG)
            key_row.pack(fill="x")
            tk.Label(
                key_row, bg=BG, fg="#666",
                text="Clé API Mistral (session uniquement, non enregistrée) :",
            ).pack(side="left")
            self.key_entry = tk.Entry(key_row, show="*", width=24)
            self.key_entry.pack(side="left", padx=(6, 6))
            tk.Button(
                key_row, text="Appliquer", command=self._apply_key,
                relief="groove", cursor="hand2",
            ).pack(side="left")
            self.save_key_var = tk.BooleanVar(value=False)
            tk.Checkbutton(
                self.key_frame,
                text="Enregistrer pour les prochains lancements (setx, registre utilisateur)",
                variable=self.save_key_var, bg=BG, anchor="w",
            ).pack(fill="x", anchor="w")

        self.ctx_frame = tk.LabelFrame(self, text="Texte sélectionné", bg=BG, fg="#555")
        self.ctx_text = scrolledtext.ScrolledText(self.ctx_frame, height=5, wrap="word", relief="flat")
        self.ctx_text.pack(fill="x", padx=6, pady=4)
        if self.selected_text:
            self.ctx_frame.pack(fill="x", padx=12, pady=4)
            self._set_context(self.selected_text)

        chat_frame = tk.Frame(self, bg=BG)
        chat_frame.pack(fill="both", expand=True, padx=12, pady=4)
        self.conversation = scrolledtext.ScrolledText(
            chat_frame, wrap="word", state="disabled", relief="flat", bg="white"
        )
        self.conversation.pack(fill="both", expand=True)
        self.conversation.tag_configure("user", foreground="#7b2d8b", justify="right")
        self.conversation.tag_configure("assistant", foreground="#222")
        self.conversation.tag_configure("error", foreground="#c0392b")
        self.conversation.tag_configure("meta", foreground="#999")

        # Gestion de la conversation : effacer tout, ou retirer le dernier échange.
        tools = tk.Frame(self, bg=BG)
        tools.pack(fill="x", padx=12, pady=(0, 2))
        tk.Button(
            tools, text="🧹 Nouvelle conversation",
            command=self._new_conversation, relief="groove", cursor="hand2",
        ).pack(side="left")
        tk.Button(
            tools, text="↩️ Retirer le dernier échange",
            command=self._forget_last, relief="groove", cursor="hand2",
        ).pack(side="left", padx=(6, 0))
        # S6 (V1.4, ADR-29) : question isolée. Toggle STICKY (reste armé
        # jusqu'au 2e clic) : une question ponctuelle comme une série ;
        # l'état reste visible sur le bouton et sur la ligne S5.
        self.isolated_btn = tk.Button(
            tools, text="📍 Question isolée",
            command=self._toggle_isolated, relief="groove", cursor="hand2",
        )
        self.isolated_btn.pack(side="left", padx=(6, 0))
        self._refresh_isolated_button()
        if IS_WINDOWS:
            tk.Button(
                tools, text="📷 Coller une image",
                command=self._paste_image, relief="groove", cursor="hand2",
            ).pack(side="left", padx=(6, 0))
        self.images_label = tk.Label(tools, bg=BG, fg="#7b2d8b")
        self.images_label.pack(side="right")

        # S5 (V1.4, ADR-27) : ligne de transparence PERMANENTE. Elle dit
        # en continu ce qui part au prochain envoi (contexte, historique
        # filtré) ; le clic affiche l'aperçu complet dans le fil.
        self.transparency_label = tk.Label(
            self, bg=BG, fg="#666", anchor="w", cursor="hand2",
        )
        self.transparency_label.pack(fill="x", padx=12, pady=(0, 2))
        self.transparency_label.bind(
            "<Button-1>", lambda _event: self._show_transparency_preview()
        )
        self._refresh_transparency()

        bottom = tk.Frame(self, bg=BG)
        bottom.pack(fill="x", padx=12, pady=(2, 10))
        self.entry = tk.Text(bottom, height=3, wrap="word", relief="solid", borderwidth=1)
        self.entry.pack(side="left", fill="both", expand=True)
        self.entry.bind("<Return>", self._on_enter)
        send_btn = tk.Button(
            bottom, text="Envoyer", command=self._send, bg=ACCENT, fg="white",
            relief="flat", padx=14, cursor="hand2",
        )
        send_btn.pack(side="left", padx=(8, 0), fill="y")
        copy_btn = tk.Button(
            bottom, text="Copier la réponse", command=self._copy_last_reply,
            relief="groove", cursor="hand2",
        )
        copy_btn.pack(side="left", padx=(8, 0), fill="y")
        if self.selected_text:
            self.entry.insert("1.0", context_prompt("other"))
            self.entry.focus_set()

    def _center_and_show(self):
        self.update_idletasks()
        width, height, x, y = compute_window_size(
            self.winfo_reqwidth(), self.winfo_reqheight(),
            self.winfo_screenwidth(), self.winfo_screenheight(),
        )
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(MIN_WIDTH, MIN_HEIGHT)
        self.deiconify()

    def _status_check(self):
        try:
            self._status_check_inner()
        except Exception as exc:
            # exc est supprime par Python a la fin du bloc except : on evalue
            # le message tout de suite, la lambda ne doit pas capturer exc.
            message = f"(diagnostic de démarrage en échec : {exc})\n"
            self.after(0, lambda: self._append(message, "meta"))

    def _status_check_inner(self):
        lines = []
        reachable = True
        if self.backend == "mistral":
            key = mistral_api_key(self.config)
            state = "clé trouvée" if key else "clé ABSENTE (variable MISTRAL_API_KEY)"
            lines.append(f"Backend : API Mistral — {state}.")
        else:
            base = self.config.get("ollama_base_url", "http://localhost:11434").rstrip("/")
            model_names = []
            try:
                response = requests.get(f"{base}/api/tags", timeout=2)
                reachable = response.status_code == 200
                if reachable:
                    model_names = [
                        m.get("name", "") for m in (response.json().get("models") or [])
                    ]
            except (requests.RequestException, ValueError):
                reachable = False
            lines.append(
                f"Backend : Ollama local — {'détecté' if reachable else 'NON détecté'} ({base})."
            )
            if not reachable and not ollama_setup.is_installed():
                lines.append("Ollama n'est pas installé sur ce PC (bouton « Installer Ollama... »).")
                self.after(0, lambda: self.install_ollama_btn.pack(side="left", padx=(6, 0)))
            if reachable:
                model = self.config.get("ollama_model_default", ollama_setup.MODEL_DEFAULT)
                family = model.split(":")[0] + ":"
                if not any(name == model or name.startswith(family) for name in model_names):
                    lines.append(
                        f"Modèle {model} pas encore téléchargé : Ollama ne peut pas "
                        f"répondre (bouton « Télécharger le modèle... »)."
                    )
                    self.after(0, lambda: self.pull_model_btn.pack(side="left", padx=(6, 0)))
        hint = backend_hint(self.backend, self.config, reachable)
        if hint:
            lines.append(hint)
        if IS_WINDOWS and installed_menu_command() != expected_menu_command():
            lines.append(
                "Menu contextuel : non installé (ou mauvais chemin) — bouton "
                "« Installer dans le menu contextuel ». NB : il n'apparaît que sur "
                "les fichiers de l'Explorateur ; le texte sélectionné passe par Ctrl+Alt+M."
            )
        for line in lines:
            self.after(0, lambda text=line: self._append(text + "\n", "meta"))

    def _refresh_status(self):
        """Relance le diagnostic de démarrage (après installation d'Ollama p. ex.)."""
        self.backend = resolve_backend(self.config)
        self._set_backend_label()
        self._refresh_backend_buttons()
        self.install_ollama_btn.pack_forget()
        self.pull_model_btn.pack_forget()
        threading.Thread(target=self._status_check, daemon=True).start()

    def _ask_yesno(self, text: str) -> bool:
        """Question modale toujours visible : la fenêtre est topmost et
        les boîtes de dialogue Tk s'afficheraient derrière ; on retire topmost
        le temps de la question, puis on le rétablit."""
        self.attributes("-topmost", False)
        try:
            return messagebox.askyesno("MistralDePoche", text)
        finally:
            self.attributes("-topmost", True)

    def _offer_ollama_install(self):
        """Installation assistée d'Ollama : chaque étape demande une validation explicite."""
        confirm = self._ask_yesno(
            "Installer Ollama maintenant ?\n\n"
            "Étapes proposées :\n"
            "1. Téléchargement de l'installateur officiel depuis ollama.com\n"
            "2. Installation silencieuse sur ce PC\n"
            f"3. Proposition de télécharger le modèle {ollama_setup.MODEL_DEFAULT} "
            f"({ollama_setup.model_size_hint(ollama_setup.MODEL_DEFAULT)})\n\n"
            "Ollama fait tourner les discussions en local ; cet installateur\n"
            "est le seul téléchargement effectué.",
        )
        if not confirm:
            return
        threading.Thread(target=self._install_ollama_worker, daemon=True).start()

    def _install_ollama_worker(self):
        def log(text):
            self.after(0, lambda t=text: self._append(t + "\n", "meta"))

        try:
            import tempfile

            log("Téléchargement de l'installateur Ollama...")
            dest = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
            with requests.get(ollama_setup.INSTALLER_URL, stream=True, timeout=30) as response:
                response.raise_for_status()
                total = int(response.headers.get("Content-Length") or 0)
                done = 0
                last_tenth = -1
                with open(dest, "wb") as f:
                    for chunk in response.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
                        done += len(chunk)
                        if total:
                            tenth = done * 10 // total
                            if tenth != last_tenth:
                                log(f"  Téléchargement : {min(100, tenth * 10)} %")
                                last_tenth = tenth
            log("Installation d'Ollama (sa fenêtre peut s'afficher par-dessus, suivez sa progression)...")
            # La fenêtre est topmost : elle masquerait l'installateur.
            # On retire topmost le temps de l'installation, puis on le rétablit.
            self.after(0, lambda: self.attributes("-topmost", False))
            try:
                install_ok = ollama_setup.run_installer(str(dest))
            finally:
                self.after(0, lambda: self.attributes("-topmost", True))
            if not install_ok:
                log("Échec de l'installation d'Ollama (l'installateur a signalé une erreur).")
                return
            exe = ollama_setup.ollama_executable()
            if not exe:
                log("Ollama installé mais ollama.exe introuvable ; relancez l'application.")
                return
            log(f"Ollama installé : {exe}")
            base = self.config.get("ollama_base_url", "http://localhost:11434").rstrip("/")
            try:
                reachable = requests.get(f"{base}/api/tags", timeout=3).status_code == 200
            except requests.RequestException:
                reachable = False
            if not reachable:
                subprocess.Popen(
                    [exe, "serve"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                time.sleep(3)
            self.after(0, self._ask_pull_model)
        except Exception as exc:
            log(f"Installation interrompue : {exc}")

    def _ask_pull_model(self, model: str = None):
        """Propose le téléchargement d'un modèle Ollama (validation explicite).

        Sans argument : le modèle de chat par défaut. Avec argument : le
        modèle concerné (ex : le modèle vision après une image).
        """
        if model is None:
            model = self.config.get("ollama_model_default", ollama_setup.MODEL_DEFAULT)
        if not self._ask_yesno(
            f"Télécharger maintenant le modèle {model} "
            f"({ollama_setup.model_size_hint(model)}) ?\n\n"
            f"Sans modèle, Ollama ne peut pas répondre. Il peut aussi être\n"
            f"téléchargé plus tard avec : ollama pull {model}",
        ):
            self._append(
                f"(Modèle non téléchargé : lancez « ollama pull {model} » quand vous voudrez)\n",
                "meta",
            )
            self._refresh_status()
            return
        threading.Thread(target=self._pull_model_worker, args=(model,), daemon=True).start()

    def _pull_model_worker(self, model: str = None):
        def log(text):
            self.after(0, lambda t=text: self._append(t + "\n", "meta"))

        if model is None:
            model = self.config.get("ollama_model_default", ollama_setup.MODEL_DEFAULT)
        log(f"Téléchargement du modèle {model} (peut être long)...")
        if ollama_setup.pull_model(model):
            log(f"Modèle {model} prêt ✔ Ollama est opérationnel en local.")
        else:
            log(f"Échec du téléchargement du modèle {model} (ollama pull).")
        self.after(0, self._refresh_status)

    def _set_backend_label(self):
        text = BACKEND_LABELS.get(self.backend, self.backend)
        self.backend_label.config(text=text)

    def _refresh_backend_buttons(self):
        """Boutons 🖥️ LOCAL / ☁️ CLOUD (ADR-8) : le backend actif est
        grisé ; CLOUD reste grisé tant qu'aucune clé API n'existe."""
        self.local_btn.config(
            state="disabled" if self.backend == "ollama" else "normal"
        )
        if self.backend == "mistral":
            self.cloud_btn.config(state="disabled")
        else:
            self.cloud_btn.config(
                state="normal" if mistral_api_key(self.config) else "disabled"
            )

    def _switch_backend(self, target: str):
        """Bascule explicite LOCAL/CLOUD (ADR-8, E04) : le clic est la
        validation, le choix est persisté dans config.json (S1 l'écrit à
        côté de l'exe). Le rappel « vos requêtes partent en ligne »
        s'affiche dans _send, à chaque requête envoyée en CLOUD."""
        if target not in ("ollama", "mistral"):
            return
        if target == self.backend:
            return
        if target == "mistral" and not mistral_api_key(self.config):
            return
        self.backend = target
        self.config["backend"] = target
        note = ""
        try:
            save_config({"backend": target})
        except OSError as exc:
            note = f" (échec de la sauvegarde en config : {exc})"
        self._set_backend_label()
        self._refresh_backend_buttons()
        self._append(f"Backend : {BACKEND_LABELS[target]}{note}\n", "meta")
        # S5 (ADR-27) : le backend change ce qui part (filtre cloud).
        self._refresh_transparency()

    def _open_models_panel(self):
        """Panneau Modèles (ADR-9) : lecture S3 (modèles installés via GET
        /api/tags, profil machine par RAM TOTALE, recommandations 4/8/16 Go
        surchargeables) + actions S4 (téléchargement et suppression avec
        validation explicite, radios chat/vision/traduction) + UX S6
        (retour terrain 31/12 : liste installée non éditable, téléchargement
        par liste proposée, préréglage conseillé TEMPORAIRE enregistré par
        le bouton « Enregistrer les rôles », menu contextuel ici) + mise
        à jour S2 V1.3 (re-pull des modèles installés avec validation). 
        L'architecture anglais + relais de traduction reste identique quel
        que soit le modèle vision (E11a)."""
        window = tk.Toplevel(self)
        window.title("Paramètres")
        window.configure(bg=BG)
        window.transient(self)
        # S3.5 (ADR-24, demande Germain 02/01) : le panneau paramètres
        # était devenu trop grand : les derniers cadres restaient coupés
        # en bas de l'écran. Le contenu vit désormais dans un CANVAS
        # défilant : la fenêtre est dimensionnée après construction
        # (voir la fin de cette méthode) et capée à la hauteur de
        # l'écran ; tout reste accessible à la molette et à l'ascenseur.
        canvas = tk.Canvas(window, bg=BG, highlightthickness=0)
        scrollbar = tk.Scrollbar(window, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        panel = tk.Frame(canvas, bg=BG)
        canvas_item = canvas.create_window((0, 0), window=panel, anchor="nw")

        def _panel_scrollregion(_event=None):
            canvas.itemconfigure(canvas_item, width=canvas.winfo_width())
            canvas.configure(scrollregion=canvas.bbox("all"))

        panel.bind("<Configure>", _panel_scrollregion)

        machine = tk.LabelFrame(panel, text="Machine", bg=BG, fg="#555")
        machine.pack(fill="x", padx=10, pady=8)
        ram = system_info.total_ram_gb()
        if ram is not None:
            ram_line = f"RAM totale : {ram:.1f} Go"
        else:
            ram_line = "RAM totale : inconnue (lecture impossible sur ce système)"
        tk.Label(machine, text=ram_line, bg=BG, fg="#222", anchor="w").pack(
            fill="x", padx=6
        )

        state = {"profile": system_info.ram_profile(ram)}
        # S6 (retour terrain 31/12) : les rôles choisis dans le panneau
        # sont TEMPORAIRES ; ils ne sont écrits dans config.json qu'au
        # clic sur « Enregistrer les rôles » en bas du panneau.
        pending_roles = {
            key: self.config.get(key) or ""
            for key in (
                "ollama_model_default",
                "ollama_vision_model_default",
                "ollama_translation_model_default",
            )
        }
        profile_label = tk.Label(machine, bg=BG, fg="#222", anchor="w")
        reco_text = tk.Text(machine, height=6, wrap="word", relief="flat", bg=BG)

        def show_profile():
            profile = state["profile"]
            origin = (
                " (détecté)" if profile == system_info.ram_profile(ram) else " (forcé)"
            )
            profile_label.config(text=f"Profil : {profile} Go{origin}")
            reco_text.delete("1.0", "end")
            reco_text.insert("1.0", system_info.recommendations_text(profile))

        row = tk.Frame(machine, bg=BG)
        row.pack(fill="x", padx=6)
        tk.Label(row, text="Recommandations pour :", bg=BG, fg="#555").pack(side="left")
        for profile in ("4", "8", "16"):
            tk.Button(
                row, text=f"{profile} Go",
                command=lambda p=profile: (state.update(profile=p), show_profile()),
                relief="groove", cursor="hand2",
            ).pack(side="left", padx=2)

        def apply_preset():
            """S6 : applique le préréglage conseillé du profil courant aux
            radios des rôles (TEMPORAIRE : rien n'est enregistré). Les
            marqueurs ← de la liste rafraîchissent au prochain fetch."""
            preset = PROFILE_PRESETS.get(state["profile"], {})
            if not preset:
                status_label.config(text="Profil inconnu : pas de préréglage.")
                return
            for key, model in preset.items():
                pending_roles[key] = model
                role_vars[key].set(model)
            status_label.config(
                text=f"Préréglage {state['profile']} Go appliqué (non enregistré)"
            )

        tk.Button(
            row, text="🧩 Préréglage conseillé", command=apply_preset,
            relief="groove", cursor="hand2",
        ).pack(side="left", padx=(10, 0))
        profile_label.pack(fill="x", padx=6)
        reco_text.pack(fill="x", padx=6, pady=(0, 6))
        show_profile()

        models_frame = tk.LabelFrame(
            panel, text="Modèles installés (Ollama)", bg=BG, fg="#555"
        )
        models_frame.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        # S6 (retour terrain 31/12) : la liste des modèles installés est
        # une LECTURE, pas une zone de saisie : texte non éditable sur
        # fond gris (le rafraîchissement reste le seul moyen de la changer).
        models_text = tk.Text(
            models_frame, height=8, wrap="word", relief="flat",
            bg="#e8e8e8", fg="#222",
        )
        models_text.pack(fill="both", expand=True, padx=6, pady=6)
        models_text.configure(state="disabled")
        status_label = tk.Label(models_frame, text="", bg=BG, fg="#666", anchor="w")

        def show_models(models, error, status=None):
            models_text.configure(state="normal")
            models_text.delete("1.0", "end")
            if error:
                status_label.config(text=error)
                models_text.insert("1.0", "Ollama ne répond pas.")
                models_text.configure(state="disabled")
                return
            # S2 (retour terrain V1.3) : après une mise à jour, le bilan
            # final (« Mise à jour terminée » / « Échec... ») était écrasé
            # immédiatement par le comptage de modèles (refresh_models
            # appelé en dernier dans finish()). Le panneau reçoit un
            # statut final à afficher à la place du comptage.
            status_label.config(
                text=status if status is not None
                else f"{len(models)} modèle(s) installé(s)"
            )
            chat_model = pending_roles.get("ollama_model_default") or ollama_setup.MODEL_DEFAULT
            vision_model = pending_roles.get("ollama_vision_model_default") or (
                self.config.get("ollama_vision_model_default", "moondream")
            )
            translation_model = pending_roles.get("ollama_translation_model_default") or (
                self.config.get("ollama_translation_model_default")
                or self.config.get("ollama_model_default", ollama_setup.MODEL_DEFAULT)
            )
            lines = []
            for m in models:
                marker = ""
                if m["name"] == chat_model:
                    marker = "  ← chat"
                elif m["name"] == vision_model:
                    marker = "  ← vision"
                elif m["name"] == translation_model:
                    marker = "  ← traduction"
                lines.append(f"- {m['name']} ({m['size_gb']} Go sur disque){marker}")
            models_text.insert("1.0", "\n".join(lines) if lines else "Aucun modèle installé.")
            models_text.configure(state="disabled")
            rebuild_roles(models)

        def refresh_models(final_status=None):
            status_label.config(text="Interrogation d'Ollama...")

            def worker():
                models, error = fetch_installed_models(self.config)

                def apply_result():
                    # QA S3 : le panneau peut avoir été fermé pendant le
                    # fetch (timeout 2 s, Ollama absent). Toucher des
                    # widgets détruits lèverait TclError → error.log
                    # parasite via report_callback_exception.
                    if not panel.winfo_exists():
                        return
                    show_models(models, error, status=final_status)

                try:
                    self.after(0, apply_result)
                except RuntimeError:
                    pass  # l'app se ferme pendant le fetch : rien à afficher

            threading.Thread(target=worker, daemon=True).start()

        tk.Button(
            models_frame, text="🔄 Rafraîchir",
            command=refresh_models, relief="groove", cursor="hand2",
        ).pack(padx=6, pady=(0, 6))
        status_label.pack(fill="x", padx=6, pady=(0, 4))

        # --- Actions S4 (ADR-9) : pull / rm avec validation explicite ---
        action_row = tk.Frame(models_frame, bg=BG)
        action_row.pack(fill="x", padx=6, pady=(0, 6))
        tk.Label(action_row, text="Modèle :", bg=BG, fg="#555").pack(side="left")
        # S6 (retour terrain 31/12) : plus de saisie manuelle à l'aveugle :
        # liste déroulante des modèles proposés (éditable, tout modèle
        # Ollama reste saisissable à la main).
        model_entry = ttk.Combobox(action_row, width=18, values=DOWNLOAD_SUGGESTIONS)
        model_entry.pack(side="left", padx=(4, 6))
        model_entry.set(
            self.config.get("ollama_model_default", ollama_setup.MODEL_DEFAULT)
        )
        state["models"] = []
        # S2 : un double-clic ne doit pas lancer deux mises à jour
        # parallèles (statuts entrelacés, pulls dupliqués).
        state["updating"] = False

        def run_model_action(action, model):
            """Lance pull ou rm dans un thread ; le résultat revient au
            panneau s'il existe encore (garde QA S3)."""

            def worker():
                ok = action(model)

                def apply_result():
                    if not panel.winfo_exists():
                        return
                    if ok:
                        status_label.config(text=f"{model} : opération terminée ✔")
                    else:
                        status_label.config(text=f"Échec de l'opération sur {model}.")
                    refresh_models()

                try:
                    self.after(0, apply_result)
                except RuntimeError:
                    pass  # l'app se ferme pendant l'opération : rien à afficher

            threading.Thread(target=worker, daemon=True).start()

        def pull_selected():
            model = model_entry.get().strip()
            if not model:
                status_label.config(text="Saisissez un nom de modèle (ex : gemma3:1b).")
                return
            if not self._ask_yesno(
                f"Télécharger le modèle {model} ?\n"
                f"Taille : {ollama_setup.model_size_hint(model)}.\n\n"
                "Le téléchargement vient d'Ollama (ollama.com) ; le modèle "
                "vit ensuite en local sur ce PC."
            ):
                return
            status_label.config(text=f"Téléchargement de {model} en cours...")
            run_model_action(ollama_setup.pull_model, model)

        def remove_selected():
            model = model_entry.get().strip()
            installed = [m["name"] for m in state["models"]]
            if not model or model not in installed:
                status_label.config(
                    text=f"{model or '?'} n'est pas dans la liste des modèles installés."
                )
                return
            roles = [
                label for key, label in ROLE_LABELS
                if self.config.get(key) == model
            ]
            warn = ""
            if roles:
                warn = f"\n\nAttention : il est actif comme {', '.join(roles)}."
            if not self._ask_yesno(
                f"Supprimer le modèle {model} du disque ?\n"
                f"L'espace disque est libéré ; il pourra être retéléchargé.{warn}"
            ):
                return
            status_label.config(text=f"Suppression de {model} en cours...")
            run_model_action(ollama_setup.rm_model, model)

        tk.Button(
            action_row, text="⬇️ Télécharger", command=pull_selected,
            relief="groove", cursor="hand2",
        ).pack(side="left", padx=(0, 6))
        tk.Button(
            action_row, text="🗑️ Supprimer", command=remove_selected,
            relief="groove", cursor="hand2",
        ).pack(side="left")

        # --- S2 (V1.3) : mise à jour des modèles installés (ollama pull) ---
        def update_all_models():
            """S2 : re-pull de chaque modèle installé (ollama pull = mise
            à jour), après validation explicite, un par un dans un thread."""
            if state["updating"]:
                status_label.config(text="Mise à jour déjà en cours...")
                return
            names = [m["name"] for m in state["models"]]
            message = update_models_confirm(names)
            if not message:
                status_label.config(text="Aucun modèle installé à mettre à jour.")
                return
            if not self._ask_yesno(message):
                return
            state["updating"] = True

            def set_status(text):
                def apply():
                    if not panel.winfo_exists():
                        return  # le panneau a été fermé pendant la mise à jour
                    status_label.config(text=text)

                try:
                    self.after(0, apply)
                except RuntimeError:
                    pass  # l'app se ferme pendant la mise à jour : rien à afficher

            def worker():
                failed = []
                for index, name in enumerate(names, start=1):
                    set_status(f"Mise à jour de {name} ({index}/{len(names)})...")
                    if not ollama_setup.pull_model(name):
                        failed.append(name)

                def finish():
                    if not panel.winfo_exists():
                        return
                    state["updating"] = False
                    if failed:
                        final_status = "Échec de la mise à jour : " + ", ".join(failed)
                    else:
                        final_status = (
                            f"Mise à jour terminée : {len(names)} modèle(s) à jour ✔"
                        )
                    # S2 (retour terrain V1.3) : le bilan voyage avec le
                    # refresh pour ne pas être écrasé par le comptage.
                    refresh_models(final_status=final_status)

                try:
                    self.after(0, finish)
                except RuntimeError:
                    pass  # l'app se ferme pendant la mise à jour : rien à afficher

            threading.Thread(target=worker, daemon=True).start()

        update_row = tk.Frame(models_frame, bg=BG)
        update_row.pack(fill="x", padx=6, pady=(0, 6))
        tk.Button(
            update_row, text="🔄 Mettre à jour les modèles",
            command=update_all_models, relief="groove", cursor="hand2",
        ).pack(side="left")

        # --- Radios S4 (ADR-9) : rôles chat / vision / traduction ---
        roles_frame = tk.LabelFrame(panel, text="Rôles des modèles", bg=BG, fg="#555")
        roles_frame.pack(fill="x", padx=10, pady=(0, 8))
        ROLE_LABELS = [
            ("ollama_model_default", "Chat"),
            ("ollama_vision_model_default", "Vision"),
            ("ollama_translation_model_default", "Traduction (relais vision)"),
        ]
        role_vars = {key: tk.StringVar() for key, _ in ROLE_LABELS}

        def stage_role(key):
            """S6 : un clic radio STAGE le choix dans pending_roles sans
            écrire dans config.json ; « Enregistrer les rôles » décide."""
            model = role_vars[key].get()
            if not model:
                return
            pending_roles[key] = model
            label = dict(ROLE_LABELS)[key]
            status_label.config(text=f"Rôle {label} → {model} (non enregistré)")

        def save_roles():
            """S6 (retour terrain 31/12) : seul ce bouton écrit les rôles
            dans config.json ; fermer le panneau = choix abandonnés."""
            note = ""
            try:
                save_config(dict(pending_roles))
            except OSError as exc:
                note = f" (échec de la sauvegarde en config : {exc})"
            self.config.update(pending_roles)
            show_models(state["models"], "")
            status_label.config(text=f"Rôles enregistrés ✔{note}")

        def rebuild_roles(models):
            for child in roles_frame.winfo_children():
                child.destroy()
            names = [m["name"] for m in models]
            state["models"] = models
            if not names:
                tk.Label(
                    roles_frame,
                    text="Aucun modèle installé : téléchargez-en un ci-dessus.",
                    bg=BG, fg="#666", anchor="w",
                ).pack(fill="x", padx=6, pady=4)
                return
            for key, label in ROLE_LABELS:
                row = tk.Frame(roles_frame, bg=BG)
                row.pack(fill="x", padx=6, pady=1)
                tk.Label(
                    row, text=f"{label} :", bg=BG, fg="#555",
                    width=26, anchor="w",
                ).pack(side="left")
                current = pending_roles.get(key) or ""
                role_vars[key].set(current if current in names else "")
                for name in names:
                    tk.Radiobutton(
                        row, text=name, variable=role_vars[key], value=name,
                        command=lambda k=key: stage_role(k),
                        bg=BG, anchor="w",
                    ).pack(side="left", padx=(0, 8))
                if current and current not in names:
                    tk.Label(
                        row, text=f"(choisi : {current}, absent)",
                        bg=BG, fg="#a33", anchor="w",
                    ).pack(side="left")

        # S6 : le bouton vit hors de roles_frame (rebuild_roles détruit les
        # enfants du cadre à chaque rafraîchissement).
        save_row = tk.Frame(panel, bg=BG)
        save_row.pack(fill="x", padx=10, pady=(0, 8))
        tk.Button(
            save_row, text="💾 Enregistrer les rôles", command=save_roles,
            relief="groove", cursor="hand2",
        ).pack(side="left")

        # --- Réglages S5 (ADR-10) : prompt système, température, keep_alive ---
        settings_frame = tk.LabelFrame(panel, text="Réglages de réponse", bg=BG, fg="#555")
        settings_frame.pack(fill="x", padx=10, pady=(0, 8))

        def save_setting(message, **values):
            self.config.update(values)
            note = ""
            try:
                save_config(values)
            except OSError as exc:
                note = f" (échec de la sauvegarde en config : {exc})"
            status_label.config(text=f"{message}{note}")

        tk.Label(
            settings_frame,
            text="Prompt système (instruction permanente du modèle) :",
            bg=BG, fg="#555", anchor="w",
        ).pack(fill="x", padx=6)
        prompt_text = tk.Text(settings_frame, height=4, wrap="word", relief="flat", bg="white")
        prompt_text.pack(fill="x", padx=6, pady=(0, 4))
        prompt_text.insert("1.0", effective_system_prompt(self.config))
        prompt_row = tk.Frame(settings_frame, bg=BG)
        prompt_row.pack(fill="x", padx=6, pady=(0, 6))

        def save_prompt():
            custom = prompt_text.get("1.0", "end").strip()
            save_setting(
                "Prompt système enregistré ✔" if custom else "Prompt par défaut rétabli ✔",
                system_prompt_custom=custom,
            )

        def reset_prompt():
            prompt_text.delete("1.0", "end")
            prompt_text.insert("1.0", SYSTEM_PROMPT)
            save_setting("Prompt par défaut rétabli ✔", system_prompt_custom="")

        tk.Button(
            prompt_row, text="💾 Enregistrer le prompt", command=save_prompt,
            relief="groove", cursor="hand2",
        ).pack(side="left")
        tk.Button(
            prompt_row, text="↩️ Prompt par défaut", command=reset_prompt,
            relief="groove", cursor="hand2",
        ).pack(side="left", padx=(6, 0))

        temp_row = tk.Frame(settings_frame, bg=BG)
        temp_row.pack(fill="x", padx=6)
        tk.Label(
            temp_row, text="Température (0 = précis, 1 = créatif) :",
            bg=BG, fg="#555",
        ).pack(side="left")
        temp_scale = tk.Scale(
            settings_frame, from_=0.0, to=1.0, resolution=0.1,
            orient="horizontal", bg=BG, length=200,
        )
        current_temperature = self.config.get("temperature")
        temp_scale.set(current_temperature if current_temperature is not None else 0.7)
        temp_scale.pack(fill="x", padx=6)

        def save_temperature(_event=None):
            value = round(temp_scale.get(), 1)
            save_setting(f"Température : {value}", temperature=value)

        temp_scale.bind("<ButtonRelease-1>", save_temperature)

        keep_row = tk.Frame(settings_frame, bg=BG)
        keep_row.pack(fill="x", padx=6, pady=(0, 6))
        tk.Label(
            keep_row,
            text="Garder le modèle en RAM (Ollama) :", bg=BG, fg="#555",
        ).pack(side="left")
        KEEP_ALIVE_LABELS = [("5m", "5 min"), ("30m", "30 min"), ("always", "toujours")]
        keep_var = tk.StringVar(value=self.config.get("keep_alive") or "5m")

        def persist_keep_alive():
            save_setting(
                f"Keep alive : {dict(KEEP_ALIVE_LABELS)[keep_var.get()]}",
                keep_alive=keep_var.get(),
            )

        for value, label in KEEP_ALIVE_LABELS:
            tk.Radiobutton(
                keep_row, text=label, variable=keep_var, value=value,
                command=persist_keep_alive, bg=BG, anchor="w",
            ).pack(side="left", padx=(0, 8))

        # --- S2 (ADR-22, V1.4) : filtre d'historique réglable ---
        history_frame = tk.LabelFrame(
            panel, text="Historique envoyé au cloud", bg=BG, fg="#555"
        )
        history_frame.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(
            history_frame, bg=BG, fg="#666", anchor="w", wraplength=560,
            justify="left",
            text=(
                "Double mémoire (recommandé) : le cloud ne reçoit que les "
                "échanges déjà faits en cloud ; vos échanges locaux ne "
                "quittent jamais la machine. Tout partager : l'historique "
                "complet part au cloud (purge possible par 🧹)."
            ),
        ).pack(fill="x", padx=6, pady=(2, 0))
        history_row = tk.Frame(history_frame, bg=BG)
        history_row.pack(fill="x", padx=6, pady=(0, 6))
        HISTORY_FILTER_LABELS = [
            (CLOUD_HISTORY_CLOUD_ONLY, "Double mémoire (recommandé)"),
            (CLOUD_HISTORY_FULL, "Tout partager"),
        ]
        history_var = tk.StringVar(value=cloud_history_mode(self.config))

        def persist_history_mode():
            if history_var.get() == CLOUD_HISTORY_FULL:
                message = "Historique cloud : tout partage ✔"
            else:
                message = "Historique cloud : double mémoire ✔"
            save_setting(message, cloud_history_mode=history_var.get())
            # S5 (ADR-27) : le filtre change le nombre de messages qui
            # partent : la ligne permanente suit, sans fermer le panneau.
            self._refresh_transparency()

        for value, label in HISTORY_FILTER_LABELS:
            tk.Radiobutton(
                history_row, text=label, variable=history_var, value=value,
                command=persist_history_mode, bg=BG, anchor="w",
            ).pack(side="left", padx=(0, 8))

        # --- S4 (ADR-25, V1.4) : pseudonymisation déclarative v1 ---
        pseudo_frame = tk.LabelFrame(
            panel, text="Pseudonymisation cloud (E09-v1)", bg=BG, fg="#555"
        )
        pseudo_frame.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(
            pseudo_frame, bg=BG, fg="#666", anchor="w", wraplength=560,
            justify="left",
            text=(
                "Avant un envoi cloud, les termes protégés ci-dessous sont "
                "remplacés par des codes (ex PERS_3F7A) déclarés au modèle "
                "comme noms masqués ; sa réponse est retraduite en local, "
                "les échecs de traduction sont affichés. Chaque remplacement "
                "se valide terme par terme avant l'envoi. Les variantes "
                "proches (accent oublié, faute de frappe) sont détectées et "
                "montrées avant l'envoi. La table des codes est propre à "
                "chaque conversation (🧹)."
            ),
        ).pack(fill="x", padx=6, pady=(2, 0))
        pseudo_switch_row = tk.Frame(pseudo_frame, bg=BG)
        pseudo_switch_row.pack(fill="x", padx=6, pady=(0, 4))
        pseudo_var = tk.BooleanVar(value=pseudonymization_enabled(self.config))

        def persist_pseudo_switch():
            state = "activée" if pseudo_var.get() else "désactivée"
            save_setting(
                f"Pseudonymisation {state} ✔",
                pseudonymization_enabled=pseudo_var.get(),
            )

        tk.Checkbutton(
            pseudo_switch_row,
            text="Activer la pseudonymisation des envois cloud",
            variable=pseudo_var, command=persist_pseudo_switch, bg=BG,
            anchor="w",
        ).pack(side="left")

        def pseudo_terms_now():
            return declared_terms(self.config)

        def rebuild_pseudo_terms():
            for child in terms_rows.winfo_children():
                child.destroy()
            items = pseudo_terms_now()
            if not items:
                tk.Label(
                    terms_rows, text="(aucun terme protégé pour l'instant)",
                    bg=BG, fg="#999", anchor="w",
                ).pack(fill="x", padx=(16, 0))
            for item in items:
                row = tk.Frame(terms_rows, bg=BG)
                row.pack(fill="x", padx=(16, 0), pady=1)
                tk.Label(
                    row, text=f"« {item['term']} » ({item['type'].lower()})",
                    bg=BG, fg="#666", anchor="w",
                ).pack(side="left")
                tk.Button(
                    row, text="✖", relief="groove", cursor="hand2",
                    command=lambda term=item["term"]: remove_pseudo_term(term),
                ).pack(side="left", padx=(6, 0))

        def remove_pseudo_term(term):
            remaining = [
                e for e in pseudo_terms_now()
                if e["term"].lower() != term.lower()
            ]
            save_setting(
                "Terme retiré ✔",
                pseudonymization_terms=[
                    {"term": e["term"], "type": e["type"]} for e in remaining
                ],
            )
            rebuild_pseudo_terms()

        terms_rows = tk.Frame(pseudo_frame, bg=BG)
        terms_rows.pack(fill="x", padx=6, pady=(0, 4))

        pseudo_add_row = tk.Frame(pseudo_frame, bg=BG)
        pseudo_add_row.pack(fill="x", padx=6, pady=(0, 6))
        pseudo_term_entry = tk.Entry(pseudo_add_row)
        pseudo_term_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        pseudo_type_var = tk.StringVar(value="PERSONNE")
        tk.OptionMenu(
            pseudo_add_row, pseudo_type_var,
            *[t for t, _p in PSEUDO_TYPE_PREFIXES],
        ).pack(side="left", padx=(0, 6))

        def add_pseudo_term():
            term = pseudo_term_entry.get().strip()
            if not term:
                status_label.config(text="Saisis d'abord un terme à protéger.")
                return
            existing = pseudo_terms_now()
            if any(e["term"].lower() == term.lower() for e in existing):
                status_label.config(text="Ce terme est déjà dans la liste.")
                return
            merged = [
                {"term": e["term"], "type": e["type"]} for e in existing
            ] + [{"term": term, "type": pseudo_type_var.get()}]
            save_setting(
                f"Terme « {term} » protégé ✔",
                pseudonymization_terms=merged,
            )
            pseudo_term_entry.delete(0, "end")
            rebuild_pseudo_terms()

        tk.Button(
            pseudo_add_row, text="➕ Protéger ce terme", relief="groove",
            cursor="hand2", command=add_pseudo_term,
        ).pack(side="left")
        rebuild_pseudo_terms()

        # --- Menu contextuel S6 : le bouton quitte la barre principale
        # (retour terrain 31/12), il vit dans les paramètres. ---
        if IS_WINDOWS:
            menu_frame = tk.LabelFrame(
                panel, text="Menu contextuel Windows", bg=BG, fg="#555"
            )
            menu_frame.pack(fill="x", padx=10, pady=(0, 8))
            tk.Label(
                menu_frame, bg=BG, fg="#666", anchor="w", wraplength=560,
                justify="left",
                text=(
                    "« Installer » ajoute l'entrée « Discuter avec "
                    f"{MENU_LABEL} » au clic droit sur un FICHIER dans "
                    "l'Explorateur (le texte est chargé). Pour le texte "
                    "sélectionné dans une application : Ctrl+Alt+M."
                ),
            ).pack(fill="x", padx=6, pady=(2, 0))
            tk.Button(
                menu_frame, text="Installer dans le menu contextuel",
                command=self._install_menu, relief="groove", cursor="hand2",
            ).pack(padx=6, pady=(0, 6))

        refresh_models()

        # S3.5 (ADR-24) : dimensionner la fenêtre APRÈS la construction
        # du contenu (update_idletasks calcule la taille demandée par
        # chaque cadre), caper la hauteur à celle de l'écran (moins les
        # barres de tâches), puis lier la molette au défilement.
        panel.update_idletasks()
        hauteur_demandee = panel.winfo_reqheight()
        hauteur = min(hauteur_demandee + 12, window.winfo_screenheight() - 140)
        largeur = min(
            max(panel.winfo_reqwidth() + 24, 560),
            window.winfo_screenwidth() - 60,
        )
        window.geometry(f"{largeur}x{hauteur}")

        def _on_mousewheel(event):
            if event.num == 4:
                canvas.yview_scroll(-1, "units")
            elif event.num == 5:
                canvas.yview_scroll(1, "units")
            elif event.delta:
                canvas.yview_scroll(-1 * (event.delta // 120), "units")

        def _bind_wheel(widget):
            widget.bind("<MouseWheel>", _on_mousewheel)
            widget.bind("<Button-4>", _on_mousewheel)
            widget.bind("<Button-5>", _on_mousewheel)
            for child in widget.winfo_children():
                _bind_wheel(child)

        _bind_wheel(window)

    def _toggle_isolated(self):
        """S6 (V1.4, ADR-29) : arme ou désarme la question isolée.

        Armée : CHAQUE envoi (cloud ou local) part sans contexte joint
        et sans historique ; l'échange reste mémorisé normalement
        ensuite. Sticky par prudence E08 : le mode reste armé jusqu'au
        2e clic, un désarmement automatique après un envoi risquerait
        de partager l'historique sans que Germain l'ait décidé."""
        self.isolated_mode = not getattr(self, "isolated_mode", False)
        self._refresh_isolated_button()
        if self.isolated_mode:
            self._append(
                "📍 Question isolée activée : le prochain envoi partira "
                "sans contexte ni historique.\n\n",
                "meta",
            )
        else:
            self._append(
                "📍 Question isolée désactivée : les prochains envois "
                "repartent avec le contexte et l'historique.\n\n",
                "meta",
            )
        # S5 (ADR-27) : ce qui part au prochain envoi vient de changer.
        self._refresh_transparency()

    def _refresh_isolated_button(self):
        """S6 : l'état du toggle doit se voir sans ambiguïté (label et
        couleur), tolérant avant la construction du bouton."""
        button = getattr(self, "isolated_btn", None)
        if button is None:
            return
        if getattr(self, "isolated_mode", False):
            button.config(text="📍 Question isolée : ACTIVE", bg=ACCENT, fg="white")
        else:
            button.config(text="📍 Question isolée", bg=BG, fg="black")

    def _refresh_transparency(self):
        """S5 (V1.4, ADR-27) : met à jour la ligne permanente. Tolérant
        avant la construction du label (les appels peuvent venir de
        _set_context pendant le démarrage)."""
        label = getattr(self, "transparency_label", None)
        if label is None:
            return
        label.config(text=transparency_line(
            self.backend, cloud_history_mode(self.config), self.history,
            len(self.selected_text or ""),
            isolated=getattr(self, "isolated_mode", False),
        ))

    def _show_transparency_preview(self):
        """S5 (V1.4, ADR-27) : clic sur la ligne permanente : aperçu
        COMPLET de ce qui part au prochain envoi, dans le fil (meta).
        Fidélité E08 : le contexte est montré TEL qu'il partirait
        (pseudonymisé si la table est active et qu'on part en cloud),
        et l'historique affiche les versions cloud."""
        mode = cloud_history_mode(self.config)
        isolated = getattr(self, "isolated_mode", False)
        context_text = "" if isolated else (self.selected_text or "")
        pseudo_notes = None
        pseudo_table = None
        if self.backend == "mistral" and self._pseudo_table:
            if context_text:
                context_text = apply_pseudonyms(context_text, self._pseudo_table)
            pseudo_notes = pseudo_declaration_lines(self._pseudo_table)
            # S4.2 (ADR-28) : l'aperçu montre l'historique partagé tel
            # qu'il part, pseudonymisé à la volée.
            pseudo_table = self._pseudo_table
        lines = transparency_preview_lines(
            self.backend, mode, self.history, context_text,
            effective_system_prompt(self.config), pseudo_notes,
            [img["name"] for img in self.attached_images], pseudo_table,
            isolated=isolated,
        )
        self._append("\n".join(lines) + "\n\n", "meta")

    def _set_context(self, text: str):
        self.ctx_text.configure(state="normal")
        self.ctx_text.delete("1.0", "end")
        self.ctx_text.insert("1.0", text)
        self.ctx_text.configure(state="disabled", bg=BG_DARK)
        # S5 (ADR-27) : le contexte joint change ce qui part au prochain
        # envoi : la ligne de transparence suit immédiatement.
        self._refresh_transparency()

    def _apply_key(self):
        key = self.key_entry.get().strip()
        if not key:
            return
        note = ""
        if getattr(self, "save_key_var", None) and self.save_key_var.get():
            env_name = self.config.get("mistral_api_key_env", "MISTRAL_API_KEY")
            if save_api_key_persistent(env_name, key):
                note = f" (enregistrée pour les prochains lancements via setx {env_name})"
            else:
                note = " (échec setx : clé conservée pour cette session uniquement)"
        self.backend = apply_api_key(self.config, key)
        self._set_backend_label()
        self._refresh_backend_buttons()
        self.key_frame.pack_forget()
        hint = ""
        if self.backend == "ollama":
            hint = " (bouton ☁️ CLOUD débloqué : clic pour discuter en ligne)"
        self._append(f"Clé appliquée pour cette session → backend : {self.backend}{note}{hint}\n", "meta")
        # S5 (ADR-27) : le backend effectif vient de changer.
        self._refresh_transparency()

    def on_hotkey(self):
        _debug_trace("Ctrl+Alt+M : raccourci reçu")
        captured = get_selected_text()
        fallback = clipboard_text() if not captured else ""
        _debug_trace(
            f"Ctrl+Alt+M : sélection capturée = {len(captured)} car., "
            f"repli presse-papiers = {len(fallback)} car."
        )
        text = captured or fallback
        if not text:
            # Retour terrain 31/12 (ADR-19) : une image dans le
            # presse-papiers (copiée, capture d'écran, fichier image
            # copié dans l'Explorateur) ne donnait que « aucune
            # sélection détectée » et n'atteignait JAMAIS le modèle
            # vision : le raccourci ne gérait que le texte. Repli :
            # l'image est jointe comme avec « Coller une image », la
            # question partira au modèle vision avec le prochain
            # message (LOCAL par défaut ; EN LIGNE uniquement après
            # validation explicite du bloc inline).
            image_b64, image_error = clipboard_image_b64()
            if image_b64:
                _debug_trace(
                    "Ctrl+Alt+M : aucun texte, image du presse-papiers "
                    f"jointe ({len(image_b64)} car. base64)"
                )
                self._attach_image("presse-papiers", image_b64)
                if not self.entry.get("1.0", "end").strip():
                    self.entry.insert(
                        "1.0", "Voici une image. Peux-tu la décrire ?"
                    )
                self.deiconify()
                self.lift()
                self.attributes("-topmost", True)
                self.focus_force()
                return
            _debug_trace(f"Ctrl+Alt+M : ni texte ni image ({image_error})")
            self._append(
                "(Ctrl+Alt+M : aucune sélection détectée. Sélectionne du TEXTE "
                "dans une application (navigateur, Word, éditeur...), puis "
                "Ctrl+Alt+M : l'app copie la sélection elle-même, pas besoin de "
                "faire Ctrl+C avant. Une IMAGE copiée (ou un fichier image "
                "copié dans l'Explorateur) est jointe directement par le "
                "raccourci. Détails de chaque essai "
                f"dans le log de débogage : {_debug_log_path()})\n",
                "meta",
            )
            return
        self.selected_text = text
        self.ctx_frame.pack(fill="x", padx=12, pady=4)
        self._set_context(text)
        if not self.entry.get("1.0", "end").strip():
            self.entry.insert("1.0", context_prompt("other"))
        self._append(f"Sélection capturée ({len(text)} car.) via Ctrl+Alt+M\n", "meta")
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.focus_force()

    def _install_menu(self):
        rc = install_context_menu()
        if rc == 0:
            messagebox.showinfo(
                "MistralDePoche",
                f"Entrée « {MENU_LABEL} » installée : clic droit sur un FICHIER\n"
                f"dans l'Explorateur → « {MENU_LABEL} » (son texte sera chargé).\n\n"
                f"(Le menu contextuel Windows n'apparaît pas sur le texte\n"
                f"sélectionné dans les applications : utilisez Ctrl+Alt+M.)",
            )
            self._append(
                "Menu contextuel installé ✔ (clic droit sur un fichier dans "
                "l'Explorateur ; pour le texte sélectionné : Ctrl+Alt+M)\n",
                "meta",
            )
        else:
            messagebox.showerror("MistralDePoche", "Échec de l'installation du menu contextuel.")

    def _attach_image(self, name: str, b64: str):
        """Mémorise une image jointe (envoyée avec le PROCHAIN message)."""
        self.attached_images.append({"name": name, "b64": b64})
        self._refresh_images_label()
        # Retour terrain 31/12 : en mode CLOUD, ne plus dire que l'image
        # restera en LOCAL ( faux depuis S7 : elle peut partir en ligne
        # après la validation explicite au moment de l'envoi ).
        if self.backend != "ollama":
            privacy = (
                "elle sera analysée en LOCAL avec le prochain message, ou "
                "EN LIGNE si vous validez au moment de l'envoi. "
            )
        else:
            privacy = (
                "elle sera analysée en LOCAL avec le prochain message "
                "(jamais envoyée en ligne). "
            )
        self._append(
            f"🖼️ Image jointe : {name} — {privacy}"
            "L'analyse est indépendante de l'historique de la discussion "
            "(modèle vision très petit).\n\n",
            "meta",
        )

    def _refresh_images_label(self):
        count = len(self.attached_images)
        if count:
            self.images_label.configure(text=f"🖼️ {count} image(s) prête(s)")
        else:
            self.images_label.configure(text="")

    def _paste_image(self):
        """Colle l'image du presse-papiers (capture ou fichier copié)."""
        b64, error = clipboard_image_b64()
        if error:
            self._append(f"\n⚠️ Image non collée : {error}\n\n", "error")
            return
        self._attach_image("presse-papiers", b64)
        self._front_window()

    def _front_window(self):
        """Remet la fenêtre au premier plan (coller image, relais mono-instance)."""
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.focus_force()

    def _poll_relay(self):
        """ADR-20 : consomme les demandes des 2e lancements (mono-instance).

        Toutes les RELAY_POLL_MS ms : un 2e lancement (clic droit
        Explorateur, double démarrage) a écrit sa demande dans le
        fichier relais et quitté ; ici on passe au premier plan puis on
        joint le fichier demandé. Le poll est reprogrammé EN PREMIER :
        une erreur pendant le traitement ne doit jamais tuer la boucle.
        """
        self.after(RELAY_POLL_MS, self._poll_relay)
        payload, error = single_instance.consume_relay()
        if error:
            if error != self._relay_last_error:
                self._relay_last_error = error
                self._append(f"\n⚠️ Relais mono-instance : {error}\n\n", "error")
            return
        self._relay_last_error = ""
        if payload is None:
            return
        self._front_window()
        file_arg = payload.get("file")
        if isinstance(file_arg, str) and file_arg:
            self._attach_file_path(file_arg)

    def _attach_file(self):
        """Joindre un fichier (txt, md, pdf, docx) ou une image en contexte."""
        path = filedialog.askopenfilename(
            title="Joindre un fichier",
            filetypes=[
                ("Texte et pdf", "*.txt *.md *.pdf *.docx *.py *.json *.csv *.log"),
                ("Images", "*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff *.jfif"),
                ("Tous les fichiers", "*.*"),
            ],
        )
        if not path:
            return
        self._attach_file_path(path)
        self._front_window()

    def _attach_file_path(self, path: str):
        """Joint le fichier demandé : bouton « Joindre » et relais
        mono-instance (ADR-20) partagent ce chemin.

        Un clic droit Explorateur sur une app déjà ouverte prend ce
        chemin : le fichier REMPLACE le contexte courant (décision
        Germain 31/12 : pour un 2e contexte, « nouvelle conversation »
        efface le précédent ; l'historique et les images jointes
        restent).
        """
        if Path(path).suffix.lower() in IMAGE_SUFFIXES:
            b64, error = read_image_b64(path)
            if error:
                self._append(f"\n⚠️ Fichier non lu : {error}\n\n", "error")
                return
            self._attach_image(Path(path).name, b64)
            return
        text, error = read_file_text(path)
        if error:
            self._append(f"\n⚠️ Fichier non lu : {error}\n\n", "error")
            return
        self.selected_text = text
        self.ctx_frame.pack(fill="x", padx=12, pady=4)
        self._set_context(text)
        if not self.entry.get("1.0", "end").strip():
            self.entry.insert(
                "1.0", "Voici le contenu de ce fichier. Peux-tu m'en discuter ?"
            )
        name = Path(path).name
        self._append(
            f"📄 Fichier joint : {name} ({len(text)} car.) — posez vos questions.\n\n",
            "meta",
        )

    def _append(self, text: str, tag: str):
        self.conversation.configure(state="normal")
        self.conversation.insert("end", text, tag)
        self.conversation.configure(state="disabled")
        self.conversation.see("end")

    def _on_enter(self, _event):
        self._send()
        return "break"

    def _append_thinking(self):
        """Affiche « Je réfléchis... » à la fin de la discussion.

        La position est mémorisée par une marque Tk pour pouvoir effacer
        la ligne au premier mot de la réponse.
        """
        self.conversation.configure(state="normal")
        self.conversation.mark_set("thinking", "end-1c")
        self.conversation.mark_gravity("thinking", "left")
        self.conversation.insert("end", "🧠 Je réfléchis...\n\n", "meta")
        self.conversation.configure(state="disabled")
        self.conversation.see("end")

    def _clear_thinking(self):
        """Retire l'indicateur « Je réfléchis... » (première réponse reçue)."""
        self.conversation.configure(state="normal")
        try:
            self.conversation.delete("thinking", "end-1c")
        except Exception:
            pass
        self.conversation.configure(state="disabled")

    def _send(self):
        user_text = self.entry.get("1.0", "end").strip()
        if not user_text:
            return
        # S5 (V1.3, décision Germain 31/12) : refuser un nouvel envoi pendant
        # qu'une réponse se génère. Le message RESTE dans la zone d'invite
        # (pas d'entry.delete) et partira au prochain envoi. Retour
        # terrain : le 2e message partait en parallèle, s'intégrait à la
        # réponse en cours et laissait des échanges croisés dans le fil.
        if getattr(self, "_busy", False):
            self._append(
                "(non, pas tout de suite : je réfléchis, j'arrive. Ton "
                "message reste dans la zone d'invite et partira au "
                "prochain envoi. Pour m'arrêter : ↩️ Retirer le dernier "
                "échange.)\n\n",
                "meta",
            )
            return
        self.entry.delete("1.0", "end")
        self._append(f"🧑 {user_text}\n\n", "user")
        # S1 (V1.3, décision Germain 31/12) : tout élément qui doit partir
        # en ligne (image, sélection, fichier joint) est validé par un bloc
        # INLINE dans la conversation, comme sur Le Chat : le message
        # attend le clic, plus de popup modale. Un message texte seul part
        # directement, avec le rappel habituel.
        image_names = [img["name"] for img in self.attached_images]
        # S6 (V1.4, ADR-29) : question isolée armée -> ni le contexte
        # joint ni l'historique ne partiront : le bloc de validation ne
        # doit donc PAS s'ouvrir pour un contexte qui reste sur la
        # machine, et le scan S4 ne doit pas le proposer non plus.
        isolated = getattr(self, "isolated_mode", False)
        scan_text = "" if isolated else (self.selected_text or "")
        elements = online_elements_summary(image_names, len(scan_text))
        # S4 (V1.4, ADR-25) : en cloud avec la pseudonymisation activée,
        # les termes protégés détectés dans la question (ou le texte
        # joint) passent par le bloc de validation inline : un toggle
        # par terme AVANT l'envoi, jamais de remplacement silencieux.
        # S4.2 (ADR-28, retour terrain S5) : en mode « tout partager »,
        # l'historique LOCAL part aussi au cloud : ses contenus réels
        # sont scannés eux aussi, sinon un terme cité uniquement en
        # local (« ECM ») passait le bloc et fuiait dans l'historique.
        # S6 : en question isolée, l'historique ne part pas : rien à
        # scanner de ce côté, la question reste le seul texte candidat.
        shared_texts = []
        if (
            not isolated
            and self.backend == "mistral"
            and cloud_history_mode(self.config) == CLOUD_HISTORY_FULL
        ):
            shared_texts = [
                m["content"]
                for m in history_for_backend(self.history, "mistral", CLOUD_HISTORY_FULL)
                if not m.get("cloud_content")
            ]
        pseudo_candidates = pending_pseudonyms(
            self.config, self._pseudo_table, user_text, scan_text,
            shared_texts,
        )
        if self.backend == "mistral" and (elements or pseudo_candidates):
            self._show_inline_validation(user_text, elements, pseudo_candidates)
            return
        self._cancel_inline_validation()
        self._dispatch_send(user_text, self.backend)

    def _show_inline_validation(self, user_text: str, elements: list, pseudo_candidates=None):
        """S1 : bloc de validation INLINE dans le fil de la conversation.
        Le message est en attente jusqu'au clic sur un des deux boutons ;
        la fenêtre garde la main (aucune popup au-dessus).

        S4 (V1.4, ADR-25) : le même bloc porte aussi les remplacements
        de pseudonymisation proposés : un Checkbutton par terme détecté
        (coché par défaut), chaque ligne montre le terme, le pseudo
        proposé, son type et ses occurrences. Germain décoche ce
        qu'il refuse ; aucune promesse d'absence d'impact (la
        dégradation éventuelle d'une réponse pseudonymisée se juge au
        cas par cas, ici)."""
        self._cancel_inline_validation()
        if elements:
            desc = "\n".join("  " + e for e in elements)
            self._append(
                "⚠️ Ce message et son contenu joint vont partir EN LIGNE "
                "(API Mistral) si vous validez :\n" + desc + "\n",
                "meta",
            )
        checks = []
        if pseudo_candidates:
            self._append(
                "🕶️ Pseudonymisation : remplacements proposés avant envoi "
                "(décoche un terme pour l'envoyer tel quel) :\n",
                "meta",
            )
        bar = tk.Frame(self.conversation, bg=BG)
        for cand in pseudo_candidates or []:
            var = tk.BooleanVar(value=True)
            # S4.1 : montrer les variantes floues attrapées (accent
            # oublié, coquille) : Germain voit QUELLE forme du texte a
            # déclenché le remplacement, pas seulement le terme déclaré.
            detail = f"{cand['type'].lower()}, {cand['count']} occurrence(s)"
            # S4.2 : un terme détecté dans l'historique partagé doit le
            # dire : la question peut très bien ne pas le contenir
            # (retour terrain S5 : « cette entreprise »).
            if cand.get("shared_count"):
                detail += (
                    f" dont {cand['shared_count']} dans l'historique "
                    "qui sera partagé au cloud"
                )
            text = (
                f"« {cand['term']} » → {cand['pseudo']} ({detail})"
            )
            variants = [
                sample for sample in cand.get("samples", [])
                if match_fold(sample) != match_fold(cand["term"])
            ]
            if variants:
                text += " ; variantes détectées : " + ", ".join(
                    f"« {variant} »" for variant in variants
                )
            tk.Checkbutton(
                bar, anchor="w", bg=BG, variable=var, text=text,
            ).pack(fill="x", padx=(10, 4))
            checks.append({"candidate": cand, "var": var})
        buttons = tk.Frame(bar, bg=BG)
        buttons.pack(fill="x", pady=(4, 0))
        tk.Button(
            buttons, text="☁️ Envoyer en ligne", relief="groove", cursor="hand2",
            command=lambda: self._resolve_inline_validation(user_text, "mistral"),
        ).pack(side="left", padx=(0, 6))
        tk.Button(
            buttons, text="🖥️ Rester local", relief="groove", cursor="hand2",
            command=lambda: self._resolve_inline_validation(user_text, "ollama"),
        ).pack(side="left")
        self.conversation.configure(state="normal")
        self.conversation.window_create("end", window=bar)
        self.conversation.insert("end", "\n\n", "meta")
        self.conversation.configure(state="disabled")
        self.conversation.see("end")
        self._inline_bar = bar
        self._inline_pseudo = checks or None

    def _resolve_inline_validation(self, user_text: str, backend: str):
        """S1 : clic sur un bouton du bloc inline : on retire le bloc, on
        note le choix dans le fil, puis l'envoi réel part (_dispatch_send).

        S4 (V1.4, ADR-25) : en cloud, les candidats COCHÉS entrent dans
        la table de la conversation (le pseudo proposé devient définitif
        pour toute la conversation) ; les décochés partent en clair ce
        tour et re-proposeront un bloc au prochain envoi qui les
        contient. En local, rien ne sort : la table n'est pas touchée."""
        # S5 : même règle que _send pendant une génération : le clic est
        # refusé MAIS le bloc reste affiché, cliquable une fois la
        # réponse terminée.
        if getattr(self, "_busy", False):
            self._append(
                "(non, pas tout de suite : je réfléchis, j'arrive. "
                "Le bloc reste affiché, revalide-le au prochain tour.)\n\n",
                "meta",
            )
            return
        # S4 : lire les toggles AVANT la destruction du bloc.
        selected = [
            item["candidate"] for item in (self._inline_pseudo or [])
            if item["var"].get()
        ]
        self._cancel_inline_validation()
        choice = "→ envoyé en ligne ☁️" if backend == "mistral" else "→ analyse locale 🖥️"
        self._append(f"{choice}\n\n", "meta")
        applied = []
        for cand in selected if backend == "mistral" else []:
            self._pseudo_table[cand["term"]] = {
                "pseudo": cand["pseudo"], "type": cand["type"],
            }
            applied.append(f"« {cand['term']} » → {cand['pseudo']}")
        if applied:
            self._append(
                "🕶️ Pseudonymisation : " + ", ".join(applied) + "\n\n",
                "meta",
            )
        self._dispatch_send(user_text, backend)

    def _cancel_inline_validation(self):
        """S1 : retire un bloc inline en attente (annulé par un nouvel
        envoi ou par la résolution d'un clic)."""
        bar = getattr(self, "_inline_bar", None)
        if bar is None:
            return
        self._inline_bar = None
        self._inline_pseudo = None
        try:
            bar.destroy()
        except Exception:
            pass  # la fenêtre s'est déjà fermée
        self._append("(validation précédente annulée)\n\n", "meta")

    def _dispatch_send(self, user_text: str, backend: str):
        """S1 (V1.3) : envoi effectif du message, après validation inline
        si des éléments devaient partir en ligne. _send ne fait plus que
        la saisie et le point de validation."""
        # S5 (V1.3) : une seule génération à la fois. _send et le clic
        # inline refusent déjà les nouveaux envois quand _busy est posé ;
        # le jeton _generation permet en plus d'ANNULER la génération en
        # cours (↩️, nouvelle conversation) : le worker dont le jeton ne
        # correspond plus jette sa réponse au lieu de l'afficher.
        self._busy = True
        self._generation += 1
        generation = self._generation
        # S2 (V1.4, ADR-22) : filtre d'historique réglable. Le local
        # garde tout (il ne quitte jamais la machine) ; en double
        # mémoire, le cloud ne reçoit que ses propres échanges.
        # S4 (V1.4, ADR-25) : history_for_api bascule ensuite chaque
        # entrée pseudonymisée sur sa version cloud (cloud_content) :
        # le terme réel ne re-quitte jamais la machine.
        mode = cloud_history_mode(self.config)
        # S6 (V1.4, ADR-29) : question isolée armée -> l'envoi réel ne
        # contient NI le contexte joint NI l'historique, quel que soit
        # le backend : Germain demande une réponse nue, non influencée
        # par la conversation (l'échange reste ensuite en mémoire).
        isolated = getattr(self, "isolated_mode", False)
        # S4.2 (ADR-28) : la table passe à history_for_api : en mode
        # « tout partager », chaque entrée LOCALE partagée est
        # pseudonymisée à la volée (jamais stockée dans la mémoire).
        if isolated:
            send_history = []
        else:
            send_history = history_for_api(
                history_for_backend(self.history, backend, mode), backend,
                self._pseudo_table or None,
            )
        if isolated:
            trace_history = "question isolée (aucun historique envoyé)"
        else:
            trace_history = f"historique={len(self.history)} message(s)"
            if len(send_history) != len(self.history):
                trace_history += f" dont {len(send_history)} envoyé(s) au cloud"
        _debug_trace(
            f"envoi {backend} : "
            f"contexte={0 if isolated else len(self.selected_text or '')} car., "
            f"{trace_history}, "
            f"images={len([i for i in self.attached_images])}"
        )
        images = [img["b64"] for img in self.attached_images]
        if images:
            if backend == "mistral":
                # S7 via S1 : l'image a été validée par le bloc inline.
                model = MODEL_CLOUD
                self._append(
                    "☁️ Image jointe → analyse CLOUD : l'image part en "
                    f"ligne ({model}).\n\n",
                    "meta",
                )
            else:
                model = poc_vision_model(self.config)
                if self.backend != "ollama":
                    self._append(
                        f"🖥️ Image jointe → analyse LOCALE avec {model} "
                        "(vos images ne quittent jamais votre ordinateur).\n\n",
                        "meta",
                    )
            self.attached_images = []
            self._refresh_images_label()
        else:
            model = poc_model(self.config, backend)
        if backend == "mistral":
            # ADR-8 (décision Germain 31/12) : le rappel en ligne s'affiche
            # à CHAQUE requête qui part en ligne, y compris quand l'app
            # démarre directement en CLOUD (config persistée) et après un
            # aller-retour LOCAL/CLOUD, et aussi pour les envois validés
            # par le bloc inline (image, éléments joints).
            self._append(f"{CLOUD_ONLINE_NOTICE}\n\n", "meta")
        # S4 (V1.4, ADR-25) : pseudonymisation de cet envoi cloud. La
        # table de la conversation a été remplie par le bloc de
        # validation inline (ou par un envoi précédent). Ce qui part au
        # cloud : question et texte joint pseudonymisés, déclaration des
        # codes dans le dernier message user ; ce qui reste local : le
        # texte réel (affichage, mémoire locale, copie) et la version
        # pseudonymisée en cloud_content pour la cohérence du modèle.
        pseudo_active = backend == "mistral" and bool(self._pseudo_table)
        pseudo_user_text = user_text
        # S6 (ADR-29) : question isolée -> le contexte ne part pas, on
        # n'envoie donc jamais sa version pseudonymisée non plus.
        pseudo_context = "" if isolated else self.selected_text
        pseudo_notes = []
        if pseudo_active:
            pseudo_user_text = apply_pseudonyms(user_text, self._pseudo_table)
            if pseudo_context:
                pseudo_context = apply_pseudonyms(
                    pseudo_context, self._pseudo_table
                )
            pseudo_notes = pseudo_declaration_lines(self._pseudo_table)
            self._append(
                f"🕶️ Envoi pseudonymisé au cloud ({len(self._pseudo_table)} "
                "terme(s) en table pour cette conversation).\n\n",
                "meta",
            )
        if images and backend == "mistral":
            # Vision cloud (S7) : payload multimodal dédié, pas de relais
            # de traduction (le modèle répond directement en français).
            # S4 : le texte qui accompagne l'image est pseudonymisé
            # comme le reste de l'envoi cloud.
            messages = None
        elif images:
            # Modèle vision minuscule (2K de contexte) : pas d'historique,
            # consigne française explicite (retour terrain : moondream
            # répondait en anglais).
            messages = build_vision_messages(user_text, images)
        else:
            messages = build_messages(
                pseudo_context, send_history, pseudo_user_text,
                system_prompt=effective_system_prompt(self.config),
                pseudo_notes=pseudo_notes,
            )
        if pseudo_active:
            self.history.append(history_entry(
                "user", user_text, backend, cloud_content=pseudo_user_text
            ))
        else:
            self.history.append(history_entry("user", user_text, backend))
        # S5 (ADR-27) : l'historique vient de changer (la question entre
        # en mémoire) : la ligne permanente suit.
        self._refresh_transparency()
        self._append(f"{backend_badge(backend, model)}\n\n", "meta")
        self._append("✨ ", "assistant")
        self._append_thinking()
        started = time.time()

        first_token = {"seen": False}
        # S3 (V1.3) : quota API restant, rempli par les backends cloud
        # depuis les en-têtes x-ratelimit-remaining-* de la réponse.
        quota = {}

        def post(fn):
            """S5 (V1.3) : file une action vers le fil principal SEULEMENT
            si la génération est toujours la courante. Une interruption
            (↩️ pendant la réflexion, 🧹 nouvelle conversation) incrémente
            _generation : les actions déjà en file deviennent muettes et
            la réponse du worker sera jetée."""
            def run():
                if generation == self._generation:
                    fn()
            try:
                self.after(0, run)
            except RuntimeError:
                pass  # l'app se ferme pendant la génération : rien à afficher

        def release_busy():
            if generation == self._generation:
                self._busy = False
                # S5 (ADR-27) : fin de génération = historique ou
                # affichage susceptibles d'avoir changé : la ligne
                # permanente se rafraîchit (toujours au fil principal).
                self._refresh_transparency()

        def on_chunk(piece: str):
            if not first_token["seen"]:
                first_token["seen"] = True
                post(self._clear_thinking)
            post(lambda: self._append(piece, "assistant"))

        def worker():
            try:
                if backend == "mistral" and images:
                    # S7 (décision Germain 31/12) : vision cloud validée
                    # explicitement. Payload multimodal dédié, pas de
                    # streaming, pas de relais de traduction.
                    # S4 (ADR-25) : le texte d'accompagnement part
                    # pseudonymisé lui aussi.
                    reply = chat_mistral_vision(
                        self.config, model, pseudo_user_text, images,
                        temperature=self.config.get("temperature"),
                        quota_out=quota,
                    )
                else:
                    reply = chat(
                        backend=backend,
                        config=self.config,
                        model=model,
                        messages=messages,
                        # S5 (ADR-10) : température choisie dans les réglages,
                        # appliquée aux deux backends. None = défaut de l'API.
                        temperature=self.config.get("temperature"),
                        # Vision : pas de streaming. S4 (ADR-25) : pas de
                        # streaming non plus quand la pseudonymisation est
                        # active : la réponse ne doit s'afficher qu'APRÈS
                        # la traduction inverse, jamais un pseudonyme à
                        # l'écran. La réponse arrive d'un bloc, comme
                        # pour la vision.
                        on_chunk=None if (images or pseudo_active) else on_chunk,
                        quota_out=quota,
                    )
            except Exception as exc:
                # exc est supprime par Python a la fin du bloc except : le
                # message doit etre evalue ici, pas dans la lambda diferee.
                if generation != self._generation:
                    return  # S5 : génération interrompue : erreur jetée
                message = f"\n⚠️ Erreur : {exc}\n\n"
                post(self._clear_thinking)
                post(lambda: self._append(message, "error"))
                if is_model_missing_error(message, backend):
                    # Ollama est là mais le modèle manque : proposer le
                    # téléchargement (avec validation explicite). Le modèle
                    # concerné est celui qui vient d'échouer (chat ou vision).
                    post(lambda: self._ask_pull_model(model))
                post(release_busy)
                return
            if generation != self._generation:
                # S5 : génération interrompue pendant la requête : la
                # réponse arrive trop tard, on la jette silencieusement.
                return
            reply_text = reply.strip()
            # S4 (V1.4, ADR-25) : reply_cloud = version brute renvoyée par
            # le cloud (pseudonymes inclus). Elle repart au cloud dans
            # l'historique (cloud_content) : la cohérence du modèle
            # l'exige, et le terme réel ne re-quitte jamais la machine.
            reply_cloud = reply_text
            if reply_text and images and backend == "ollama":
                # Relais de traduction local (retour terrain 30/12) :
                # moondream répond en anglais, le petit modèle de chat
                # local traduit. En cas d'échec de la traduction on
                # affiche l'anglais plutôt que rien. Vision CLOUD : pas
                # de relais, la réponse arrive déjà en français (S7).
                french, trad_error = translate_vision_reply(self.config, reply_text)
                if french:
                    reply_text = french
                else:
                    note = (
                        f"(traduction locale impossible : {trad_error} ; "
                        "réponse originale en anglais)\n"
                    )
                    post(lambda: self._append(note, "meta"))
                    if is_model_missing_error(trad_error, "ollama"):
                        trad_model = poc_model(self.config, "ollama")
                        post(lambda: self._ask_pull_model(trad_model))
            if generation != self._generation:
                return  # S5 : interruption pendant la traduction locale
            # S4 (V1.4, ADR-25) : traduction inverse de la réponse cloud.
            # L'affichage et la mémoire locale reçoivent les termes
            # réels ; les échecs de remapping (le modèle a paraphrasé un
            # code) restent VISIBLES : jamais de remplacement raté
            # silencieux.
            pseudo_failures = []
            if reply_text and backend == "mistral" and self._pseudo_table:
                reply_text, pseudo_failures = translate_pseudonyms(
                    reply_text, self._pseudo_table
                )
            if reply_text:
                if backend == "mistral":
                    self.history.append(history_entry(
                        "assistant", reply_text, backend, cloud_content=reply_cloud
                    ))
                else:
                    self.history.append(history_entry("assistant", reply_text, backend))
                if images or (backend == "mistral" and self._pseudo_table):
                    # Rien n'a été streamé : afficher la réponse finale
                    # (traduite pour la vision locale, retraduite pour le
                    # cloud pseudonymisé : aucun pseudonyme ne s'affiche).
                    post(self._clear_thinking)
                    post(lambda: self._append(reply_text, "assistant"))
                for failure in pseudo_failures:
                    note = (
                        "⚠️ Pseudonyme non retraduit dans la réponse : "
                        f"« {failure['seen']} » (terme masqué : "
                        f"« {failure['term']} »). Vérifie la ligne concernée.\n\n"
                    )
                    post(lambda n=note: self._append(n, "meta"))
            else:
                # Réponse vide (retour terrain lot 1) : dire ce qui se passe
                # au lieu d'un « Réponse terminée » seul, et ne pas polluer
                # l'historique avec une réponse vide.
                # QA S7 : le message « modèle vision local » ne convient
                # qu'à la vision locale ; en vision cloud on affiche le
                # message générique.
                notice = empty_reply_notice(bool(images) and backend == "ollama")
                post(self._clear_thinking)
                post(lambda: self._append(notice, "error"))
            elapsed = time.time() - started
            done = f"\n\n✅ Réponse terminée ({elapsed:.1f} s)\n\n"
            if reply_text:
                post(lambda: self._append("\n\n", "assistant"))
            post(lambda: self._append(done, "meta"))
            if backend == "mistral" and quota:
                # S3 (V1.3, décision Germain 31/12) : afficher le quota
                # restant après chaque réponse cloud. L'API n'a pas
                # d'endpoint dédié : la limite voyage dans les en-têtes
                # x-ratelimit-remaining-* de chaque réponse. En-tête
                # absent (proxy, API privée) = pas de ligne.
                # Retour terrain 31/12 : suffixes variables selon le plan
                # (tokens-minute observé) → formatage par quota_display.
                quota_line = quota_display(quota)
                if quota_line:
                    post(lambda: self._append(quota_line + "\n\n", "meta"))
            post(release_busy)

        threading.Thread(target=worker, daemon=True).start()

    def _copy_last_reply(self):
        last_assistant = next(
            (m["content"] for m in reversed(self.history) if m["role"] == "assistant"),
            "",
        )
        if not last_assistant:
            self._append("(aucune réponse à copier pour l'instant)\n\n", "meta")
            return
        self.clipboard_clear()
        self.clipboard_append(last_assistant)

    def _new_conversation(self):
        """Efface tout : historique, contexte, sélection et affichage."""
        # S5 : une génération en cours est aussi interrompue (même mécanisme
        # que ↩️) : sa réponse ne polluera ni l'affichage ni le nouvel
        # historique.
        if getattr(self, "_busy", False):
            self._generation += 1
            self._busy = False
            self._clear_thinking()
            self._append("(génération en cours arrêtée)\n\n", "meta")
        self.history.clear()
        self.selected_text = ""
        self.attached_images = []
        self._refresh_images_label()
        self.ctx_frame.pack_forget()
        # QA S1 : un bloc de validation inline en attente est annulé avec
        # le reste (sinon le prochain envoi affichait une note d'annulation
        # fantôme après le nettoyage).
        self._cancel_inline_validation()
        self.conversation.configure(state="normal")
        self.conversation.delete("1.0", "end")
        self.conversation.configure(state="disabled")
        self._append("🧹 Nouvelle conversation (contexte et historique effacés)\n\n", "meta")
        # S4 (V1.4, ADR-25) : la table de pseudonymes meurt avec la
        # conversation (arbitrage Germain : nouvelle conversation =
        # nouvelle table). Les codes déjà envoyés au cloud restent
        # dans l'historique... qui vient d'être effacé : les prochains
        # envois sensibles recevront de nouveaux codes.
        if self._pseudo_table:
            self._pseudo_table.clear()
            self._append(
                "(table de pseudonymes effacée : de nouveaux codes seront "
                "proposés à la prochaine validation)\n\n",
                "meta",
            )
        # S5 (ADR-27) : tout ce qui part vient d'être remis à zéro.
        self._refresh_transparency()
        self.entry.focus_set()

    def _forget_last(self):
        """Retire le dernier échange de la mémoire du modèle.

        Enlève la dernière question ET les réponses qui suivent. Le texte
        reste affiché à l'écran, mais le modèle ne le recevra plus.

        S5 (V1.3, décision Germain 31/12) : pendant une génération, ce
        bouton est le coupe-circuit (« Pour arrêter une réflexion en
        cours, le bouton devrait être retirer le dernier échange ») :
        l'incrément du jeton fait jeter sa réponse au worker (y compris
        les morceaux déjà streamés, qui restent affichés mais n'entrent
        jamais dans la mémoire du modèle), et l'échange en cours est
        retiré de l'historique.
        """
        if getattr(self, "_busy", False):
            self._generation += 1
            self._busy = False
            self._clear_thinking()
            removed = 0
            while self.history and self.history[-1]["role"] == "assistant":
                self.history.pop()
                removed += 1
            if self.history and self.history[-1]["role"] == "user":
                self.history.pop()
                removed += 1
            if removed == 0:
                self._append(
                    "(rien à retirer : la réponse est arrêtée, aucune "
                    "question n'est en mémoire)\n\n",
                    "meta",
                )
                return
            self._append(
                f"⏹️ Réflexion arrêtée, dernier échange retiré de la mémoire "
                f"du modèle ({removed} message(s)). Le texte déjà affiché "
                "reste ci-dessus mais ne sera jamais envoyé au modèle.\n\n",
                "meta",
            )
            # S5 (ADR-27) : l'historique envoyé a diminué.
            self._refresh_transparency()
            return
        removed = 0
        while self.history and self.history[-1]["role"] == "assistant":
            self.history.pop()
            removed += 1
        if self.history and self.history[-1]["role"] == "user":
            self.history.pop()
            removed += 1
        if removed == 0:
            self._append("(rien à retirer : aucune question envoyée pour l'instant)\n\n", "meta")
            return
        self._append(
            f"↩️ Dernier échange retiré de la mémoire du modèle ({removed} message(s)). "
            "Le texte reste affiché ci-dessus, mais le modèle ne le verra plus.\n\n",
            "meta",
        )
        # S5 (ADR-27) : l'historique envoyé a diminué.
        self._refresh_transparency()


def main() -> int:
    _install_error_logging()
    # S4 (V1.3) : les fichiers créés avant cette version deviennent cachés
    # au démarrage (config.json, debug.log) ; error.log le sera à sa
    # première écriture. Pas de création de fichier ici : on ne cache que
    # ce qui existe déjà.
    for startup_path in (config_path(), _debug_log_path()):
        if startup_path.is_file():
            _ensure_hidden(startup_path)
    parser = argparse.ArgumentParser(
        description="MistralDePoche : discute avec Mistral du texte sélectionné."
    )
    parser.add_argument(
        "--text", default=None,
        help="Texte passé directement (sinon capture de la sélection).",
    )
    parser.add_argument(
        "--no-capture", action="store_true",
        help="Ne pas capturer la sélection (fenêtre de chat simple).",
    )
    parser.add_argument(
        "--install-menu", action="store_true",
        help="Installe l'entrée de menu contextuel Windows (HKCU) pointant vers cet exécutable, puis quitte.",
    )
    parser.add_argument(
        "--no-hotkey", action="store_true",
        help="Désactive le raccourci global Ctrl+Alt+M.",
    )
    parser.add_argument(
        "file", nargs="?", default=None,
        help="Fichier texte à discuter (utilisé par le menu contextuel Windows).",
    )
    args = parser.parse_args()

    if args.install_menu:
        rc = install_context_menu()
        if IS_WINDOWS:
            if rc == 0:
                messagebox.showinfo(
                    "MistralDePoche",
                    f"Entrée « {MENU_LABEL} » installée : clic droit sur un FICHIER\n"
                    f"dans l'Explorateur → « {MENU_LABEL} ».\n\n"
                    f"(Le menu contextuel Windows n'apparaît pas sur le texte\n"
                    f"sélectionné dans les applications : utilisez Ctrl+Alt+M.)",
                )
            else:
                messagebox.showerror("MistralDePoche", "Échec de l'installation du menu contextuel.")
        return rc
    # ADR-20 (décision Germain 31/12, révoque le défaut E03) :
    # mono-instance. Deux fenêtres simultanées séparaient contexte et
    # historique (pdf « perdu une fois sur 2 »), se disputaient le
    # raccourci (erreur 1409), écrivaient à deux dans debug.log et
    # config.json et doublaient la charge Ollama.
    lock, lock_error = single_instance.acquire_instance_lock()
    if lock is None and lock_error == "already-running":
        forwarded, forward_error = single_instance.forward_launch(args.file)
        if forwarded:
            print("Une fenêtre MistralDePoche est déjà ouverte : "
                  "elle passe au premier plan.")
            _debug_trace(
                f"2e lancement : transmis à la fenêtre existante "
                f"(fichier={args.file or 'aucun'})"
            )
        else:
            print(f"Une fenêtre est déjà ouverte mais le relais a échoué : "
                  f"{forward_error}")
            _debug_trace(f"2e lancement : relais en échec : {forward_error}")
        return 0
    if lock is None:
        # Verrou impossible à poser : on démarre quand même (comportement
        # d'avant la mono-instance, dégradé et tracé) plutôt que de
        # refuser l'app.
        _debug_trace(f"verrou mono-instance non posé : {lock_error}")
    else:
        # Une demande reçue pendant qu'aucune fenêtre ne vivait : un
        # reste de relais ne doit pas être rejoué à l'ouverture.
        single_instance.clear_relay()
    file_text = ""
    file_image_b64 = ""
    file_error = ""
    if args.file:
        if Path(args.file).suffix.lower() in IMAGE_SUFFIXES:
            file_image_b64, file_error = read_image_b64(args.file)
        else:
            file_text, file_error = read_file_text(args.file)
        if file_error:
            # Retour terrain 31/12 : ce message n'était visible que dans
            # l'exe console ; dans l'exe fenêtré le print disparaissait et
            # l'app repliait SILENCIEUSEMENT sur le presse-papiers :
            # l'utilisateur croyait discuter son fichier alors que le
            # modèle ne le voyait pas.
            print(f"Fichier non lu : {file_error}")
            _debug_trace(f"fichier demandé non lu : {args.file} : {file_error}")
    if args.text is not None:
        selected = args.text
    elif file_image_b64:
        # Une image n'est pas du texte : pas de capture du presse-papiers.
        selected = ""
    elif args.file:
        # Un fichier EXPLICITE ne fait jamais de repli presse-papiers :
        # le texte tel quel ("" si erreur de lecture) ; l'erreur est
        # affichée dans la conversation juste après l'ouverture.
        selected = file_text
    elif args.no_capture:
        selected = ""
    else:
        selected = get_selected_text() or clipboard_text()

    app = ChatPoc(selected_text=selected, use_hotkey=not args.no_hotkey)
    # ADR-20 : le handle du mutex doit vivre aussi longtemps que la
    # fenêtre ; Windows libère le mutex à la mort du process.
    app._instance_lock = lock
    if file_image_b64:
        app._attach_image(Path(args.file).name, file_image_b64)
    if args.file and file_error:
        app._append(f"\n⚠️ Fichier non lu : {file_error}\n\n", "error")
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

# MistralDePoche

Client Mistral portable en Python pour Windows : discute avec Mistral (ou tes agents personnalisés) **depuis n'importe quelle application**, via le raccourci global Ctrl+Alt+M ou en joignant un fichier.

## ✨ Fonctionnalités

- **Raccourci global Ctrl+Alt+M** : sélectionne du texte (navigateur, Word, PowerPoint, CATIA, n'importe quoi) → Ctrl+Alt+M → la fenêtre s'ouvre avec le texte en contexte. C'est **le** mécanisme pour le texte sélectionné ; son état (actif ou erreur) est affiché au démarrage. Sans texte détecté, une image dans le presse-papiers (copiée, capture d'écran, fichier image copié dans l'Explorateur) est jointe directement : la question part au modèle vision.
- **Menu contextuel de l'Explorateur** : clic droit sur un **fichier** (.txt, .md, .docx...) → « Discuter avec Mistral » → le contenu du fichier est chargé en contexte. Limite Windows : cette entrée n'apparaît que sur les fichiers de l'Explorateur, jamais sur du texte sélectionné dans une application. **Mono-fenêtre (V1.3.1)** : si une fenêtre MistralDePoche est déjà ouverte, elle passe au premier plan et le fichier y remplace le contexte courant (pas de 2e fenêtre : deux instances séparaient contexte et historique, et se disputaient le raccourci Ctrl+Alt+M) ; pour repartir d'un contexte propre, bouton **🧹 nouvelle conversation**.
- **Bouton « 📂 Joindre un fichier »** : txt, md, pdf, docx, texte injecté dans la discussion ; images (png, jpg...) jointes à la question.
- **Bouton « 📷 Coller une image »** : image du presse-papiers (capture d'écran, image copiée, fichier copié dans l'Explorateur), analysée en LOCAL par le modèle vision moondream (~1,7 Go). Les images ne partent jamais en ligne **sans validation explicite** : en mode CLOUD, un bloc de validation apparaît dans la conversation à chaque envoi (« Envoyer en ligne » / « Rester local »).
- **Gestion de la conversation** : « 🧹 Nouvelle conversation » efface tout (historique, contexte, affichage) ; « ↩️ Retirer le dernier échange » fait oublier au modèle la dernière question et sa réponse. Pendant qu'une réponse se génère, un nouvel envoi est refusé (« pas tout de suite : je réfléchis, j'arrive ») et le message reste dans la zone d'invite ; le bouton « ↩️ Retirer le dernier échange » devient alors le coupe-circuit : il arrête la génération (la réponse en vol est jetée) et retire l'échange de la mémoire du modèle.
- **Fenêtre de chat flottante** : une petite fenêtre toujours au-dessus qui s'ouvre avec le texte sélectionné en contexte
- **Choix de l'agent** : menu déroulant pour choisir entre Mistral base ou tes agents personnalisés (prompts système définis dans `agents/`)
- **Cloud ou local** (V1.2) :
  - **LOCAL par défaut** (Ollama, 100 % offline) ; badge 🖥️ LOCAL / ☁️ CLOUD affiché avant chaque réponse
  - Bascule par boutons explicites, le choix est persisté ; CLOUD grisé sans clé API, AUTO disponible via `config.json`
- **Panneau « ⚙️ Paramètres »** (V1.2) : liste **en lecture seule** des modèles Ollama installés (rafraîchissable), RAM totale de la machine et recommandations par profil 4 / 8 / 16 Go (surchargeables) ; téléchargement via **liste de modèles proposés** et suppression avec confirmation explicite ; bouton **« 🔄 Mettre à jour les modèles »** (V1.3) qui re-télécharge la dernière version de chaque modèle installé (`ollama pull`, avec confirmation explicite, un par un) ; bouton **« 🧩 Préréglage conseillé »** qui pré-sélectionne les rôles du profil (choix **temporaire**, appliqué seulement au clic sur **« 💾 Enregistrer les rôles »**) ; radios **chat / vision / traduction** (le relais vision traduit via le modèle de traduction, l'architecture anglais + relais est conservée quel que soit le modèle vision) ; **réglages de réponse** : prompt système éditable, température (curseur 0-1, appliquée aux deux backends), keep_alive Ollama (5 min / 30 min / toujours : le modèle reste en RAM, réponse plus rapide au 2e message) ; **installation du menu contextuel Windows** (clic droit sur un fichier dans l'Explorateur)
- **Streaming** : les réponses s'affichent au fil de l'eau
- **Réponse injectable** : bouton pour copier la réponse, ou la coller directement à la place de la sélection (depuis la fenêtre)

## 🚀 Installation

```bash
# 1. Cloner
git clone https://github.com/Germ1Lvis/MistralDePoche.git
cd MistralDePoche

# 2. Dépendances
pip install -r requirements.txt

# 3. Clé API Mistral (pour le mode cloud)
#    La clé est lue depuis la variable d'environnement MISTRAL_API_KEY
set MISTRAL_API_KEY=...    (Windows CMD)
$env:MISTRAL_API_KEY="..."  (PowerShell)

# 4. Ajouter l'entrée au menu contextuel (à faire une seule fois)
MistralDePoche.exe --install-menu
```

> ⚠️ `--install-menu` modifie le registre Windows (`HKCU\Software\Classes\*\shell\...`, sans droits admin nécessaires pour HKCU). Pour retirer l'entrée : `reg delete HKCU\Software\Classes\*\shell\MistralDePoche /f`.

## 🖱️ Utilisation

1. Sélectionne du texte dans n'importe quelle application
2. Clic droit → **Discuter avec Mistral**
3. La fenêtre s'ouvre avec :
   - Le texte sélectionné affiché dans la zone de contexte
   - Un sélecteur d'agent (ex. *Mistral Base*, *Rédaction Pro*, *Calcul Structure*…)
   - La zone de discussion, pré-remplie avec un prompt contextuel selon l'application source (Word → « reformulation pro », navigateur → « expliquer ce texte », etc.)
4. Discute. La réponse peut être copiée en un clic.

Raccourci clavier global alternatif : **Ctrl+Alt+M** (nécessite `keyboard` ; optionnel).

## 🤖 Agents personnalisés

Chaque agent est un fichier JSON dans `agents/`. Réutilise les prompts système de tes agents Le Chat (copie-colle le prompt dans `system_prompt`).

```json
{
  "name": "Rédaction Pro",
  "description": "Expert en rédaction professionnelle",
  "system_prompt": "Tu es un expert en rédaction professionnelle...",
  "model_cloud": "mistral-small-latest",
  "model_local": "gemma3:1b",
  "temperature": 0.3
}
```

Le dossier `agents/` livré contient des exemples : `mistral_base.json`, `redaction_pro.json`, `calcul_structure.json`, `vulgarisation.json` (pour PogScience). Pour en ajouter un : crée un nouveau fichier JSON, il apparaîtra automatiquement dans le menu.

## ☁️ Cloud vs local

| | API Mistral (cloud) | Ollama (local) |
|---|---|---|
| Accès aux agents | Réutilise tes prompts système (pas de duplication de compte, juste le prompt) | Duplication locale nécessaire |
| Performance | Meilleure | Dépend du modèle ( défaut gemma3:1b : ~1,5 Go RAM ; Mistral 7B : ~8 Go RAM ; Mixtral 8x7B : ~24 Go RAM) |
| Coût | Crédits gratuits puis payant | Gratuit |
| Confidentialité | Données envoyées à Mistral | 100 % local |
| Hors-ligne | Non | Oui |

Configuration (`config.json`, créé au premier lancement) :

**Où vit `config.json` ?** (V1.2)

- En exe : à côté de `MistralDePoche.exe` (esprit portable, clé USB friendly).
- Si le dossier de l'exe n'est pas inscriptible (ex : `Program Files`) et qu'aucune config n'y existe déjà : repli vers `%APPDATA%\MistralDePoche\config.json`, puis le dossier utilisateur.
- Une `config.json` déjà présente à côté de l'exe est toujours lue, même si le dossier est en lecture seule.
- **Fichiers cachés (V1.3)** : `config.json`, `MistralDePoche.debug.log` et `MistralDePoche.error.log` portent l'attribut caché Windows (FILE_ATTRIBUTE_HIDDEN) : ils ne s'affichent pas dans l'Explorateur par défaut (les afficher via Affichage > Éléments masqués). Les fichiers créés par une version antérieure deviennent cachés au démarrage suivant. L'attribut caché est retiré le temps de chaque écriture de `config.json` (sous Windows, réécrire un fichier caché en troncature échoue avec Permission denied), puis reposé.
- Absente ? Les défauts ci-dessous s'appliquent, rien à faire.
- En script (repo cloné) : à la racine du projet.

```json
{
  "backend": "ollama",
  "mistral_api_key_env": "MISTRAL_API_KEY",
  "mistral_base_url": "https://api.mistral.ai/v1",
  "ollama_base_url": "http://localhost:11434",
  "ollama_model_default": "gemma3:1b",
  "ollama_vision_model_default": "moondream",
  "ollama_translation_model_default": "gemma3:1b",
  "system_prompt_custom": "",
  "temperature": null,
  "keep_alive": "5m",
  "default_agent": "mistral_base"
}
```

**LOCAL ou CLOUD ?** (V1.2)

- **LOCAL est le backend par défaut** : l'app discute via Ollama, rien ne part en ligne.
- Deux boutons en haut de fenêtre : **🖥️ LOCAL** / **☁️ CLOUD** (grisé tant qu'aucune clé API n'est définie). Le clic bascule et **persiste le choix** dans `config.json`.
- Chaque réponse est précédée d'une ligne meta : `→ 🖥️ LOCAL · gemma3:1b (Ollama)` ou `→ ☁️ CLOUD · mistral-small-latest (API Mistral)`.
- Chaque requête envoyée en CLOUD affiche le rappel « vos requêtes partent en ligne » (y compris si l'app démarre directement en CLOUD). Après chaque réponse cloud, la ligne **« 📊 Quota API restant »** affiche les requêtes et/ou tokens restants avec leur fenêtre, lus dans les en-têtes `x-ratelimit-remaining-*` de la réponse (l'API Mistral n'a pas d'endpoint dédié pour le quota ; le suffixe de l'en-tête, métrique et fenêtre, varie selon le plan, ex `x-ratelimit-remaining-tokens-minute` → « 499 979 token(s)/min »). **Validation inline** : tout élément joint qui va partir en ligne (image, sélection, fichier) fait apparaître un bloc dans la conversation, au moment de l'envoi : « ☁️ Envoyer en ligne » ou « 🖥️ Rester local ». Un message texte seul part directement, avec le rappel.
- `"backend": "auto"` reste possible (cloud dès qu'une clé est présente) en l'écrivant dans `config.json`.
- `"backend": "mistral"` / `"backend": "ollama"` → force le mode.

Pour le local : [installe Ollama](https://ollama.com) puis `ollama pull gemma3:1b`. Le défaut `gemma3:1b` ( environ 0,8 Go, environ 1,5 Go en RAM ) est choisi pour tenir sur un PC modeste ( 8 Go de RAM, navigateur ouvert ) tout en restant bon en français. Avec 16 Go de RAM ou plus, `mistral:7b` ( environ 4,5 Go ) offre une meilleure qualité : changer `ollama_model_default` dans `config.json` puis `ollama pull mistral:7b`.

## 📁 Structure

```
MistralDePoche/
├── mistraldepoche/
│   ├── __init__.py
│   ├── config.py        # Chargement/sauvegarde de la config
│   ├── agents.py        # Chargement des agents depuis agents/*.json
│   ├── backends.py      # Backends Mistral API + Ollama (streaming, thread-safe)
│   ├── ollama_setup.py  # Installation assistée d'Ollama (validation explicite)
│   └── capture.py       # Capture du texte sélectionné (Windows) + détection app active
├── agents/              # Définitions d'agents (JSON)
├── tests/
│   ├── test_config.py
│   ├── test_agents.py
│   ├── test_backends.py
│   ├── test_poc.py
│   ├── test_capture.py
│   └── test_ollama_setup.py
├── context_menu.py      # Constantes du menu contextuel Windows (clés registre)
├── poc.py               # Application complète (fenêtre, backends, vision, raccourci)
├── requirements.txt
└── README.md
```

## 🧪 Tests

```bash
pip install pytest
pytest
```

> Les tests se lancent aussi sous Linux (les parties Windows sont skippées/mockées).

## 📦 Application exécutable (exe Windows)

L'application autonome — capture de la sélection, fenêtre de chat toujours au-dessus, streaming API Mistral / Ollama local, fichiers joints (txt, md, pdf, docx...), images analysées en local, bouton « Copier la réponse » — est buildable en un seul `.exe` (`poc.py` + `poc.spec`) :

- **Via GitHub Actions** : onglet *Actions* → workflow **Build MistralDePoche exe** → *Run workflow* (branche de ton choix), puis télécharger l'artefact `MistralDePoche` qui contient `MistralDePoche.exe`.
- **En local sur Windows** :

```bash
pip install -r requirements.txt -r requirements-dev.txt
pyinstaller poc.spec --distpath dist --workpath build --clean
# -> dist\MistralDePoche.exe
```

Lancement : `MistralDePoche.exe` (capture la sélection courante, ou à défaut le contenu actuel du presse-papier), `MistralDePoche.exe --text "..."` / `--no-capture`, ou `MistralDePoche.exe chemin/vers/fichier.txt` (charge le texte du fichier en contexte).

Au démarrage, une ligne d'état indique le backend effectif (API Mistral avec/sans clé, ou Ollama local détecté/indisponible), si l'entrée de menu contextuel est installée, et si le raccourci global **Ctrl+Alt+M** est actif (sinon l'erreur est affichée) ; si aucune source n'est utilisable, une ligne d'aide indique quoi faire (définir MISTRAL_API_KEY ou installer Ollama), et les erreurs réseau sont affichées dans la discussion. Pour installer l'entrée « Discuter avec Mistral » du clic droit pointant vers l'exe : bouton **« Installer dans le menu contextuel »** dans la fenêtre, ou `MistralDePoche.exe --install-menu` (HKCU, sans droits admin ; boîte de confirmation affichée). L'exe reçoit le fichier cliqué-droit via `%1` : le contenu du fichier (.txt, .md, .docx) est lu et chargé en contexte ; si l'app est déjà ouverte, la fenêtre existante passe au premier plan et le fichier y est joint (garde mono-instance, ADR-20 : mutex nommé Windows + fichier relais à côté de config.json). Attention : une entrée `HKCU\...\*\shell` n'apparaît que sur les **fichiers** dans l'Explorateur (redémarrer l'Explorateur après l'installation), pas sur les sélections de texte à l'intérieur des applications — pour le texte sélectionné, c'est **Ctrl+Alt+M**.

Si Ollama n'est ni détecté ni installé, un bouton **« Installer Ollama... »** apparaît dans la fenêtre : l'installation assistée télécharge l'installateur officiel (ollama.com), l'installe silencieusement, démarre le serveur si besoin, puis propose le téléchargement du modèle ( défaut gemma3:1b, environ 0,8 Go ). Chaque étape demande une **validation explicite** : rien ne se télécharge ni ne s'installe sans clic. Pendant l'installation, la fenêtre de l'installateur s'affiche par-dessus (la fenêtre cède temporairement son premier plan). Si Ollama est détecté mais que le modèle n'est pas encore téléchargé, un bouton **« Télécharger le modèle... »** apparaît, et le premier envoi échoué (modèle introuvable) propose aussi le téléchargement.

Depuis n'importe quelle application, le raccourci global **Ctrl+Alt+M** capture la sélection courante et met la fenêtre au premier plan avec le texte en contexte (`--no-hotkey` pour le désactiver) ; si aucune sélection ni aucun texte n'est trouvé mais que le presse-papiers contient une image (ou un fichier image copié dans l'Explorateur), le raccourci la joint directement (même chemin que « Coller une image »). Les requêtes locales (Ollama) attendent jusqu'à 30 minutes le premier token (un contexte long sur une machine modeste peut prétraiter plusieurs minutes avant de répondre) ; le bouton **↩️** arrête une génération qui traîne, et le réglage « Garder le modèle en RAM » (5 min / 30 min / toujours) est indépendant : il contrôle le maintien du modèle chargé par Ollama, pas ce délai. Le bouton **« 📂 Joindre un fichier »** charge le texte d'un fichier (txt, md, pdf via pypdf, py, json, csv, log, docx ; les fichiers plus longs que 60 000 caractères sont tronqués) ; le contenu joint voyage dans le DERNIER message user de la requête, refusionné à chaque envoi tant que le joint est actif (l'API Mistral ne tient pas compte d'un second message système séparé, et mistral-small-latest ignore le contexte placé dans le message système dès qu'il y a de l'historique : retour terrain, le pdf joint était « invisible » après quelques échanges). Une image jointe (bouton 📂 ou **« 📷 Coller une image »**) est réduite à 1024 pixels puis envoyée en base64 au modèle vision local **moondream** via Ollama : par défaut l'image est analysée en LOCAL et ne quitte jamais l'ordinateur (garde-fou dans le code : le champ images est retiré de toute requête cloud de chat). En mode CLOUD, un bloc de validation INLINE apparaît dans la conversation au moment de l'envoi : « ☁️ Envoyer en ligne » = l'image part en ligne pour être analysée par l'API Mistral (mistral-small-latest, réponse directement en français) ; « 🖥️ Rester local » = analyse locale. L'analyse d'image est une requête indépendante de l'historique (modèle très petit). moondream répond en anglais (sa langue naturelle : le forcer en français donnait des réponses vides), puis un **relais de traduction local** fait traduire la réponse par le petit modèle de chat local (gemma3:1b) : tout se passe sur la machine, la description ne part jamais en ligne. Si la traduction échoue, la réponse anglaise est affichée avec une note explicative. Si moondream n'est pas encore téléchargé, l'appli propose de le télécharger (environ 1,7 Go disque, environ 2,5 Go en RAM ; fermez Chrome si la RAM est juste). Un pdf scanné (sans texte) est refusé avec un message explicite (l'OCR n'est pas pris en charge). Les boutons **« 🧹 Nouvelle conversation »** (efface historique, contexte et affichage) et **« ↩️ Retirer le dernier échange »** (le modèle oublie la dernière question et sa réponse, le texte reste à l'écran) gèrent le contexte de discussion. On peut aussi lancer `MistralDePoche.exe chemin/vers/fichier.txt` directement. Si aucune clé API n'est définie, un champ permet de la saisir pour la session uniquement (jamais enregistrée dans un fichier) ; cocher **« Enregistrer pour les prochains lancements »** l'écrit via `setx` dans l'environnement utilisateur Windows (registre HKCU) pour la retrouver aux lancements suivants. La fenêtre est dimensionnée à son contenu requis : les boutons Envoyer, Copier la réponse et Appliquer restent visibles à la taille de base, quel que soit le DPI de Windows. En cas de crash de l'exe fenêtré, la traceback est écrite dans `MistralDePoche.error.log` (à côté de l'exe, repli `%TEMP%`) et affichée dans une boîte de dialogue — y compris pour les exceptions des callbacks Tk. L'artefact contient aussi `MistralDePoche-console.exe` (build console) : lancé depuis un terminal (`cmd`), il affiche la traceback directement. Enfin, chaque étape de la capture de sélection (raccourci Ctrl+Alt+M, état du presse-papiers, Ctrl+C simulé) est écrite dans `MistralDePoche.debug.log` (à côté de l'exe, repli `%TEMP%`) : ce log de débogage est un fichier texte pur, supprimable à tout moment, et le message « aucune sélection détectée » en indique le chemin ; il sert à diagnostiquer les pannes de capture en conditions réelles.

## ⚠️ Sécurité

- La clé API n'est **jamais stockée dans un fichier** : lue depuis `MISTRAL_API_KEY` (variable d'environnement), ou saisie en session (l'option setx, explicite et signalée, reste le seul écrit possible)
- Le mode local Ollama n'écoute que sur `localhost`

## 🗺️ Idées suivantes

- [ ] Extension navigateur pour capturer la sélection sans passer par le presse-papier
- [ ] Injection directe de la réponse dans Word (via `pywin32`)
- [ ] Icône dans la barre des tâches avec historique des discussions
- [ ] Local par défaut : appels cloud uniquement sur proposition avec validation explicite (cadrage en cours)

# Roadmap MistralDePoche

Document vivant, tenu à jour à chaque jalon. Source : cadrage de décembre 2026
(journal BMAD) + décisions de Germain du 28/12/2026.

## Principes (cadrage, non négociables)

1. **Local-first** : tout tourne en local par défaut ; tout appel externe (IA
   cloud ou web) se fait uniquement sur proposition, avec validation
   explicite de l'utilisateur.
2. **L'application lit, jamais le modèle** : l'accès aux fichiers passe
   toujours par l'appli (joindre, clic droit, raccourci), le LLM ne touche
   jamais le disque.
3. **Petites livraisons testables** : un lot Dev, un exe, un test terrain,
   un correctif. Jamais plusieurs gros chantiers en même temps.
4. **Confidentialité** : clé jamais écrite en clair sur disque (hors setx
   décidé), pas de télémétrie, Ollama strictement localhost.

## V1.00 (figée le 28/12/2026) : le POC validé

Objectif : prouver le concept d'un assistant toujours disponible depuis
n'importe quelle application, en un seul exe portable.

Contenu validé :
- exe unique (PyInstaller + CI GitHub Actions), fenêtre de chat flottante
- raccourci global Ctrl+Alt+M (hook thread dédié, état affiché au démarrage)
- menu contextuel de l'Explorateur sur fichiers (%1), texte chargé en contexte
- bouton « Joindre un fichier » : txt, md, py, json, csv, log, docx (60 000 car. max)
- gestion de la conversation : nouvelle conversation, retirer le dernier échange
- backend API Mistral (cloud) + Ollama local, modèle par défaut gemma3:1b
- installation assistée d'Ollama + téléchargement du modèle validés à chaque étape
- indicateur d'activité, erreurs affichées dans la discussion, log de crash

Défauts acceptés, corrigés plus tard :
- local-first non tenu (backend « auto » part chez Mistral si une clé existe)
  -> story V1.1
- pas de pdf -> story V1.1
- pas d'images -> story V1.1
- pas de choix d'agent dans l'exe -> story V1.1

## V1.1 « Confiance et confort » (priorité validée par Germain : pdf + images)

### Story 1 : PDF (Must)
- Joindre un .pdf, texte extrait via pypdf ajouté au build PyInstaller.
- Critère d'acceptation : un pdf joint, une question posée, le modèle répond
  sur le contenu réel du pdf.

### Story 2 : Analyse simple d'images (Must)
- Joindre une image (png, jpg) ou coller depuis le presse-papiers image.
- Vision locale d'abord : modèle vision léger via Ollama (piste : moondream),
  avec avertissement RAM (8 Go avec Chrome = ~2 Go libres).
- Si le modèle vision local est absent ou la RAM insuffisante : proposer la
  vision cloud (Mistral) avec validation explicite, conformément au cadrage.
- Critère d'acceptation : une image jointe, une question posée, une réponse
  qui décrit réellement l'image ; aucun envoi cloud sans clic de validation.

### Story 3 : Local-first honnête (Must)
- Local par défaut, bascule cloud uniquement sur proposition avec validation,
  badge LOCAL/CLOUD sous chaque message. Corrige le défaut hérité du POC.

### Story 4 : Réessayer (Should)
- Bouton de relance après une erreur, la question n'est pas perdue.

### Story 5 : Choix de l'agent dans l'exe (Should)
- Menu déroulant agents (comme la v1 Python), agents/ embarqués dans l'exe.

## V1.2 « Conversations riches »

- Plusieurs conversations conservées : onglets, historique persistant dans
  %APPDATA% (Must)
- Injection dans la sélection : « Appliquer » remplace le texte sélectionné
  par la réponse (Should)
- Presse-papiers image généralisé, si non couvert en V1.1 (Could)

## V1.3 « Intégration au poste »

- Icône tray avec historique, lancement au démarrage de Windows (Must)
- Prompts contextuels par application : détection de la fenêtre active,
  ex : CATIA charge l'agent Calcul Structure (Should)
- Injection Word via pywin32 (Could)
- Extension navigateur (Could, lot isolé)

## V2.0 « L'assistant de poste »

La version « qui fait tout » cadrée : toujours là dans chaque application,
contextuel, local-first. Installateur propre, mise à jour contrôlée. Le détail
sera cadré en arrivant, pas avant.

## Hors périmètre (Won't, confirmés)

- Aucun appel externe sans validation explicite (télémétrie, mise à jour comprises)
- Vision cloud sans accord explicite de l'utilisateur
- Clé API écrite en clair sur disque (hors setx décidé)
- Refonte de l'architecture tant que l'exe répond au besoin

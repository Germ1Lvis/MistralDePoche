# Architecture MistralDePoche

Journal des décisions techniques (ADR courts). Chaque décision du code doit
pouvoir se rattacher à une entrée de ce document.

## V1.1 - Lot 1 : lecture PDF et analyse d'images (28/12/2026)

### ADR-1 : PDF via pypdf, import paresseux
- Décision : `read_file_text` lit les `.pdf` avec pypdf, importé à l'intérieur
  de la fonction.
- Justification : pur Python (aucune dépendance binaire, léger), détection
  automatique par PyInstaller, message d'erreur propre si le module manque.
- Alternative écartée : pdfplumber (lourd), pypdfium2 (binaire), OCR (hors
  périmètre : un pdf scanné est refusé avec un message explicite).

### ADR-2 : images analysées en LOCAL uniquement, via moondream (Ollama)
- Décision : quand des images sont jointes, la requête est FORCÉE sur Ollama
  avec le modèle vision `moondream` (config `ollama_vision_model_default`).
  Aucun envoi d'image au cloud, même si une clé Mistral est active ; l'appli
  affiche « analyse LOCALE » quand elle dévie ainsi du backend courant.
- Justification : cadrage local-first (données qui ne quittent jamais le
  poste sans validation) ; moondream:1.8b est le seul modèle vision qui
  tient sur un PC 8 Go (1,7 Go disque, ~2,5 Go RAM, vérifié dans la
  bibliothèque Ollama). L'API Ollama `/api/chat` accepte `images` (base64)
  par message (vérifié dans la doc officielle).
- Alternative écartée : vision cloud Pixtral par défaut (violerait le
  cadrage), gemma3:4b / llava (trop lourds pour 8 Go avec Chrome ouvert).
- Limite assumée : moondream est petit, l'analyse reste simple (description,
  questions directes).
- Précision 30/12 (retour terrain) : forcer moondream en français (consigne
  tête+queue) donnait des réponses vides ou dégénérées (« !!! »). Le prompt
  vision est désormais en ANGLAIS (langue naturelle du modèle), et un relais
  de traduction LOCAL (`translate_vision_reply`) fait traduire la réponse par
  le modèle de chat local (gemma3:1b), via `chat_ollama` directement : la
  description d'une image est une donnée locale, elle ne part jamais vers le
  cloud. En cas d'échec de traduction, la réponse anglaise est affichée avec
  une note ; le modèle de traduction manquant déclenche la même proposition
  de téléchargement validée que les autres modèles.

### ADR-3 : garde-fou anti-fuite cloud (`backends.strip_images`)
- Décision : `chat_mistral` retire le champ `images` de tous les messages
  avant l'envoi (`strip_images`), en défense en profondeur.
- Justification : même un futur branchement incorrect ne pourra pas envoyer
  d'image au cloud ; le garde-fou vit côté backend, pas côté appelant.

### ADR-4 : presse-papiers image via Pillow
- Décision : `clipboard_image_b64` utilise `PIL.ImageGrab.grabclipboard()`
  (Windows) ; accepte une image copiée ou un fichier image copié dans
  l'Explorateur (premier trouvé). Les images sont réduites à 1024 pixels
  de côté avant l'envoi (RAM et rapidité).
- Justification : Pillow est la voie propre pour lire le presse-papiers
  image ; la réduction économise la RAM du PC cible (8 Go).
- Alternative écartée : lecture win32 directe du presse-papiers (fragile).

### ADR-5 : attachement des images au dernier message user
- Décision : `build_messages(..., images=None)` attache les base64 au
  DERNIER message user (format Ollama). Le modèle vision manquant déclenche
  la même proposition de téléchargement validée que le modèle de chat
  (`_ask_pull_model(model)` généralisé au modèle qui vient d'échouer).
- Justification : un seul point de construction des requêtes ; le pull
  cible le bon modèle (chat ou vision).

### ADR-6 : build
- Décision : `requirements.txt` ajoute pypdf et Pillow ; le workflow CI
  installe et exécute les tests avec les vraies dépendances avant build.
- Justification : les tests pdf passent avec le vrai pypdf en CI (le
  harnais local utilise un stub, voir tests/stubs).

## Conventions imposées

- Apostrophes droites, guillemets droits, pas de caractères Unicode non
  standard dans le code.
- Les dépendances tierces sont importées paresseusement dans les fonctions
  qui les utilisent, avec message d'erreur propre si absentes.
- Toute donnée locale (fichiers, images, presse-papiers) est lue par
  l'appli, jamais par le modèle ; tout envoi externe passe par
  `strip_images` ou une validation explicite.
- Chaque bug de terrain a son test de non-régression (signature, source-scan
  ou comportement).

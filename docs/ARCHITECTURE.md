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

## V1.2 - Lot 1 : Transparence (30/12/2026, validé par Germain)

Objectif du lot : savoir à tout instant à qui l'on parle (LOCAL ou CLOUD),
et le maîtriser. Décision produit structurante : **LOCAL est le backend
par défaut** (cadrage E04 enfin appliqué ; le CLOUD se choisit par un clic
explicite, persisté dans config.json).

### ADR-7 : config.json à côté de l'exe
- Décision : en mode exe (sys.frozen), `config.py` lit ET écrit
  `config.json` dans le dossier de l'exécutable (`Path(sys.executable).parent`) ;
  en mode script, inchangé (dossier du code). Repli si le dossier n'est pas
  inscriptible : `%APPDATA%\MistralDePoche\config.json`.
- Justification : découverte du 30/12, la config pointait vers un dossier
  temporaire PyInstaller et le modèle vision était figé sur moondream dans
  l'exe. Fondation de la version portable E13a (tout vit à côté de l'exe).
- Alternative écartée : registre Windows (contrevient à E13), %APPDATA%
  seul (contrevient à l'esprit portable).

### ADR-8 : badge LOCAL/CLOUD par message + bascule explicite
- Décision : chaque requête affiche une ligne meta AVANT la réponse :
  « → 🖥️ LOCAL · <modèle> (Ollama) » ou « → ☁️ CLOUD · <modèle> (API
  Mistral) ». Deux boutons en haut de fenêtre : 🖥️ LOCAL / ☁️ CLOUD (grisé
  sans clé API). Le clic EST la validation exigée par le cadrage E04 ; le
  choix est persisté dans config.json (`backend`). Le mode AUTO reste
  disponible dans les réglages. Le rappel « vos requêtes partent en ligne »
  s'affiche à CHAQUE requête envoyée en CLOUD, y compris au démarrage
  direct en CLOUD (décision Germain 31/12).
- Justification : l'état visible à CHAQUE message est la vraie
  transparence ; les deux backends restent testables indépendamment.
- Alternative écartée : badge décoratif détachable de la ScrolledText
  (usine à gaz), bascule automatique (l'inverse de la transparence).

### ADR-9 : panneau Modèles (fenêtre Tk Toplevel)
- Décision : bouton ⚙️ ouvrant une fenêtre avec deux sections :
  **Modèles** : liste des modèles installés via GET `/api/tags` (API
  officielle Ollama, timeout court), rafraîchissable, en LECTURE SEULE
  (S6) ; téléchargement via `ollama pull` (flux ollama_setup existant,
  validation explicite) depuis une liste de modèles proposés, éditable
  (S6) ; suppression via `ollama rm` (validation explicite) ; radios :
  modèle de chat / modèle vision / modèle de traduction (le relais
  vision), choix TEMPORAIRE (S6 : `pending_roles`), persisté uniquement
  par le bouton « Enregistrer les rôles » ; bouton « Préréglage
  conseillé » (S6) qui pré-sélectionne les rôles du profil machine.
  Profil machine détecté via la RAM totale (`GlobalMemoryStatusEx`,
  prototypes 64 bits posés, structure MEMORYSTATUSEX explicite) :
  recommandations 4 / 8 / 16 Go affichées, profil surchargeable.
  **Réglages** : voir ADR-10. **Menu contextuel Windows** (S6) : le
  bouton d'installation vit dans le panneau, plus dans la barre
  principale (retour terrain 31/12).
- Justification : /api/tags = zéro dépendance, tout reste local ; le
  profil machine rend les conseils honnêtes ( RAM totale, pas la RAM
  libre ) ; l'architecture anglais + relais de traduction est conservée
  quel que soit le modèle vision choisi (E11a précisé le 30/12) ;
  l'utilisateur garde la maîtrise : rien n'est écrit dans config.json
  sans un clic explicite (retour terrain 31/12).
- Alternative écartée : parse de la sortie CLI (fragile), bibliothèque
  ollama-python (dépendance inutile), persistance immédiate des radios
  (rejetée en S6 : l'écriture config doit être explicite).

### ADR-10 : réglages de réponse (E11d)
- Décision : prompt système éditable (prérempli du défaut), température
  (curseur 0-1, appliquée aux deux backends), keep_alive Ollama (menu :
  5 min par défaut / 30 min / toujours : le modèle reste chargé en RAM
  entre deux questions, réponse plus rapide au 2e message). Persistés
  dans config.json (`system_prompt_custom`, `temperature`, `keep_alive`)
  et appliqués dans `build_messages` / `chat_ollama` (options) /
  `chat_mistral`.
- Justification : shortlist E11d validée par Germain ; keep_alive élimine
  le rechargement modèle à chaque question.
- Alternative écartée : température par agent seulement (moins visible).

### ADR-11 : vision cloud validée image par image (S7)
- Décision : l'analyse d'image reste LOCALE par défaut (Ollama, moondream,
  relais de traduction, E11a inchangé). En mode CLOUD, l'app demande à
  CHAQUE envoi la validation explicite « votre image va partir en ligne »
  : valider = analyse par l'API Mistral (`chat_mistral_vision`, format
  multimodal Chat Completions, image PNG base64 en data URI, pas de
  streaming, réponse directement en français, pas de relais) ; refuser =
  analyse locale, comme avant. Aucune image ne part en ligne sans ce clic
  (décision Germain 31/12 : l'utilisateur maîtrise quand ses données
  sortent, il valide au moment de l'invite).
- Justification : cohérent avec le rappel « vos requêtes partent en
  ligne » de S2 ; le garde-fou strip_images reste en place pour le chat
  texte (une image ne peut partir QUE via la validation explicite).
- Alternative écartée : upload systématique en mode CLOUD (rejeté :
  validation par image exigée), configuration « vision cloud » persistée
  (écartée : la validation doit rester au moment de l'envoi).

### ADR-12 : validation inline des envois en ligne (V1.3 S1)
- Décision : tout élément qui doit partir en ligne (image jointe, texte
  joint = sélection ou fichier, et demain tout nouveau type de pièce
  jointe) est validé par un bloc INLINE dans la conversation, au moment
  de l'envoi : le message attend le clic sur « ☁️ Envoyer en ligne » ou
  « 🖥️ Rester local », la fenêtre garde la main (aucune popup modale).
  Un message texte seul part directement avec le rappel habituel. En
  LOCAL, aucun bloc ne s'affiche. La mécanique est générique :
  `online_elements_summary(image_names, context_len)` liste les
  éléments, `_send` n'est plus que saisie + point de validation,
  `_dispatch_send(user_text, backend)` effectue l'envoi (chemins S7
  conservés). Un nouvel envoi pendant qu'un bloc attend l'annule
  (widgets détruits, note dans le fil).
- Justification : retour terrain Germain 31/12 (« idéalement il faudrait
  ce blocage pour chaque nouvel élément proposé pour partir en ligne,
  image ou fichier, intégré à la conversation comme sur Le Chat ») ;
  chaque nouveau format (docx, pptx...) suit le même chemin sans rien
  réécrire.
- Alternative écartée : popup modale (S7, remplacée : cache le fil et
  l'historique de la décision), case à cocher « toujours autoriser »
  (écartée : la validation doit rester par envoi).

### ADR-13 : bouton « Mettre à jour les modèles » (V1.3 S2)
- Décision : le panneau Paramètres propose un bouton « 🔄 Mettre à
  jour les modèles » qui re-passe chaque modèle installé dans
  `ollama pull` (la commande de pull sur un modèle déjà installé
  vérifie et re-télécharge sa dernière version : c'est la commande de
  mise à jour). Validation explicite avant de commencer (message
  listant les modèles), puis un thread traite les modèles un par un
  avec un statut par modèle (« Mise à jour de X (i/N)... »), un
  bilan final (succès ou échecs nominatifs) et un rafraîchissement de
  la liste. Les callbacks du thread vérifient que le panneau existe
  encore (garde QA S3) : fermer le panneau pendant une mise à jour ne
  fait aucune erreur.
- Justification : demande Germain (backlog V1.3 validé) : les modèles
  locaux évoluent, l'utilisateur doit pouvoir les rafraîchir sans
  commande manuelle ; `ollama pull` est déjà la commande officielle.
- Alternative écartée : mise à jour automatique au démarrage (écartée :
  téléchargements lourds sans contrôle de l'utilisateur, contraire à
  la philosophie « chaque étape demande une validation explicite »).

### ADR-14 : affichage du quota API restant (V1.3 S3)
- Décision : après chaque réponse CLOUD (chat et vision), la
  conversation affiche « 📊 Quota API restant : X token(s)/min, ... ».
  La limite restante est lue dans les en-têtes
  `x-ratelimit-remaining-<suffixe>` de CHAQUE réponse : l'API Mistral
  n'expose pas d'endpoint dédié au quota (vérifié dans sa
  documentation). Le suffixe donne la métrique ET sa fenêtre, qui
  varient selon le plan (retour terrain 31/12 : réel observé =
  `x-ratelimit-remaining-tokens-minute` ; la doc mentionne aussi
  per second / per month). La lecture est donc GÉNÉRIQUE :
  `extract_quota(headers)` (backends) scanne tous les en-têtes
  `x-ratelimit-remaining-*` (insensible à la casse) et remplit un
  dict `{'<suffixe>': int}` passé par le worker (`quota_out`) ;
  `quota_display(quota)` (poc) sépare métrique et fenêtre pour un
  affichage lisible (« 499 979 token(s)/min »), suffixe inconnu
  affiché brut. Le fil affiche la ligne seulement en mode CLOUD ;
  en-têtes absents (proxy, API privée) = pas de ligne, pas d'erreur.
- Justification : demande Germain (backlog V1.3 validé) : voir le
  quota sans ouvrir la console Mistral ; lecture gratuite puisque
  les en-têtes arrivent déjà avec chaque réponse.
- Alternative écartée : requête dédiée de sonde (écartée : consomme
  du quota pour afficher le quota).

### ADR-15 : fichiers de l'appli cachés sous Windows (V1.3 S4)
- Décision : `config.json`, `MistralDePoche.debug.log` et
  `MistralDePoche.error.log` portent l'attribut caché Windows
  (`FILE_ATTRIBUTE_HIDDEN` via `SetFileAttributesW`, prototypes
  ctypes posés explicitement). Application : à chaque écriture
  (mémoïsée : un essai par fichier et par session) et au démarrage
  pour les fichiers créés par une version antérieure (sans en créer
  de nouveaux). `set_hidden` fait un OR avec les attributs existants
  (SetFileAttributesW remplace tout le jeu d'attributs) et est
  silencieux hors Windows ou en cas d'échec : cacher est un confort,
  jamais une cause d'erreur.
- Correction retour terrain 31/12 : sous Windows, ouvrir en mode
  troncature (`"w"`, CREATE_ALWAYS) un fichier CACHÉ échoue avec
  Errno 13 Permission denied. S4 cachait config.json dès la 1re
  sauvegarde, rendant toutes les suivantes impossibles. `save_config`
  appelle donc `set_writable(path)` avant l'écriture, qui retire
  uniquement l'attribut caché (AND NOT ; un fichier readonly posé
  volontairement continue d'échouer), puis `set_hidden(path)` le
  repose après. Les logs écrivent en ajout (`"a"`, OPEN_ALWAYS),
  insensibles au bug.
- Justification : demande Germain (backlog V1.3 validé) : le dossier
  de l'exe reste propre dans l'Explorateur ; les fichiers restent
  accessibles (Affichage > Éléments masqués).
- Alternative écartée : déplacer les logs en %APPDATA% (écartée : le
  principe du lot 1 est que tout vit à côté de l'exe, transportable).

### ADR-16 : un seul échange à la fois (V1.3 S5)
- Décision (retour terrain 31/12, choix Germain) : pendant qu'une réponse
  se génère, un nouvel envoi est REFUSÉ par un court message
  « (non, pas tout de suite : je réfléchis, j'arrive...) » et le message
  RESTE dans la zone d'invite (il partira au prochain envoi). Le bouton
  « ↩️ Retirer le dernier échange » devient le coupe-circuit : pendant
  une génération il incrémente le jeton de génération, retire
  l'indicateur « Je réfléchis... », sort l'échange en cours de la
  mémoire du modèle, et la réponse du worker (encore en vol) est jetée.
  « 🧹 Nouvelle conversation » interrompt pareillement. Hors génération,
  « ↩ » garde son comportement historique (retirer le dernier échange).
- Implémentation : `self._busy` (app occupée) + `self._generation`
  (jeton). `_dispatch_send` pose busy et incrémente le jeton ; le worker
  capture son jeton et jette sa réponse (`return` silencieux) s'il ne
  correspond plus ; toute action différée passe par `post(fn)` qui
  vérifie le jeton À L'EXÉCUTION (un morceau déjà streamé puis annulé
  n'apparaît pas). La requête HTTP en vol n'est pas tuée (thread Python
  non interruptible proprement) : elle se termine seule en arrière-plan
  et son résultat est ignoré. Chaque envoi trace taille du contexte et
  de l'historique dans le log de débogage (diagnostic des joints perdus).
- Justification : retour terrain 31/12 : le 2e message envoyé pendant la
  réflexion partait en parallèle (2 workers, marque « thinking » unique
  partagée) : la 2e réponse arrivait en premier, la 1re restait figée,
  et les réponses se mélangeaient dans le fil et l'historique.
- Alternatives écartées : annuler la requête HTTP en vol (écartée :
  threads Python non interruptibles proprement, résultat ignoré
  suffisant) ; garder le parallélisme en corrigeant l'affichage
  (écartée par Germain : 1re option choisie, plus simple et prévisible).
- Correction associée (retour terrain 31/12) : un fichier explicite en
  argument (clic droit Explorateur) qui échoue à la lecture ne replie
  PLUS silencieusement sur le presse-papiers ; l'erreur s'affiche dans
  la conversation (le `print` était invisible dans l'exe fenêtré :
  l'utilisateur croyait discuter son fichier alors que le modèle
  recevait le presse-papiers, cause possible du « pdf non vu » en cloud).

### ADR-17 : le contexte joint voyage dans le dernier message user
- Décision (retour terrain 31/12, reproduit et prouvé par test API
  direct) : le contexte (sélection ou fichier joint) est placé dans le
  DERNIER message user de la requête, refusionné à CHAQUE envoi tant
  que le joint est actif (selected_text). L'historique ne stocke que
  la question nue.
- Historique du problème : ( 1 ) retour terrain n°7 : un 2e message
  system séparé est ignoré par l'API → le contexte était perdu ; fix :
  fusion dans le PREMIER message system. ( 2 ) retour terrain 31/12 :
  mistral-small-latest IGNORE le contexte long du message system dès
  que l'historique n'est pas vide. Preuves curl live avec le payload
  exact de l'app : 6271 car. de pdf dans le system + historique de
  smalltalk → le modèle répond « partagez le contenu » ; même contexte
  dans le system à historique vide → il discute le contenu ; contexte
  déplacé dans le dernier message user → il discute le contenu dans
  TOUS les cas, y compris après un échange de refus antérieur dans
  l'historique. C'est exactement le symptôme terrain : pdf « invisible »
  au 1er démarrage (16 messages d'historique), OK au 2e (historique
  vide), trace debug « contexte=6271 car. » prouvant que le contenu
  avait bien été envoyé.
- Conséquence : coût inchangé (le contexte partait déjà à chaque
  requête via le system) ; les questions de suite reçoivent aussi le
  contexte (selected_text persiste jusqu'à 🧹 ou nouveau joint).
- Alternative écartée : garder la fusion system ET dupliquer dans le
  dernier message user (écartée : double coût de tokens pour un même
  résultat).

### ADR-18 : délai d'attente Ollama à 30 minutes
- Décision (retour terrain 31/12) : le délai de lecture HTTP des
  requêtes Ollama passe de 300 s (5 min, codé en dur) à 1800 s
  (30 min, constante `OLLAMA_TIMEOUT` dans backends.py).
- Contexte : une question locale avec un contexte pdf (préfill de
  ~1750 tokens sans AUCUN token émis pendant tout le prétraitement sur
  une machine modeste) mourait avec « Read timed out (read
  timeout=300.0) » alors que le modèle allait répondre ; les questions
  courtes passaient. L'utilisateur garde le coupe-circuit ↩️ (S5) pour
  arrêter une génération qui traîne : attendre n'est jamais un blocage.
- Clarification (confusion terrain) : ce délai n'est PAS le réglage
  « Garder le modèle en RAM » (keep_alive : combien de temps Ollama
  garde le modèle chargé, 5 min / 30 min / toujours), qui est appliqué
  correctement dans le payload ; les « 300 s » de l'erreur venaient du
  délai HTTP, pas de keep_alive.
- Alternative écartée : un réglage utilisateur dédié au délai (écartée :
  un paramètre de plus à expliquer pour un cas marginal ; 30 min couvre
  les machines lentes, ↩️ arrête les vrais blocages).

### ADR-19 : Ctrl+Alt+M attache l'image du presse-papiers
- Décision (retour terrain 31/12) : quand Ctrl+Alt+M ne trouve NI
  sélection NI texte dans le presse-papiers, l'app tente l'image du
  presse-papiers (image copiée, capture d'écran, fichier image copié
  dans l'Explorateur) et la JOINT comme le bouton « Coller une image » :
  la question part au modèle vision local (moondream), ou en cloud
  après validation explicite du bloc inline.
- Contexte : le raccourci ne gérait que le texte ; avec une image dans
  le presse-papiers il affichait « aucune sélection détectée » et
  l'image n'atteignait JAMAIS le modèle vision (retour terrain : « le
  modèle d'analyse d'image n'est pas trigger, juste celui pour le
  texte, donc il n'y arrive pas »). La capture de texte ne détruit pas
  une image du presse-papiers (la restauration ne vide que si du texte
  avait été lu), l'image est donc encore là au moment du repli.
- Priorité inchangée : le texte capturé gagne toujours, l'image n'est
  qu'un repli. Une image jointe part avec UN SEUL envoi ; la
  description de l'analyse reste dans l'historique pour les questions
  de suite. La vision cloud (mistral-small-latest, testée en direct :
  l'image est bien traitée, prompt_tokens inclut l'image) reste
  réservée à la validation explicite du bloc inline.

### ADR-20 : garde mono-instance (V1.3.1)
- Décision (Germain, 31/12) : le défaut historique « une nouvelle
  instance à chaque clic droit » (E03, alors accepté) est RÉVOQUÉ : une
  seule fenêtre vit à la fois ; pour un 2e contexte, « 🧹 nouvelle
  conversation » efface le précédent.
- Contexte : deux fenêtres simultanées (vues dans les logs du 31/12 :
  démarrages 15:07 méthode=hook / 15:11 méthode=RegisterHotKey)
  créaient quatre familles de problèmes observés : le raccourci global
  n'appartient qu'à une instance (erreur 1409, repli hook), le
  contexte et l'historique sont séparés par fenêtre (bug pdf « une
  fois sur 2 » : fichier joint dans une fenêtre, question tapée dans
  l'autre), écritures concurrentes dans debug.log et config.json
  (dernier écrivain gagne), double charge Ollama (files d'attente,
  timeouts aggravés).
- Mécanisme (`mistraldepoche/single_instance.py`) : au démarrage, l'app
  pose un mutex nommé Windows (`CreateMutexW`, nom
  `MistralDePoche_SingleInstance`, prototypes explicites 64 bits,
  lecture de `GetLastError` via `use_last_error`). 2e lancement : le
  mutex existe déjà -> l'instance écrit sa demande dans un petit
  fichier relais JSON à côté de config.json (`instance-relay.json` :
  chemin du fichier du clic droit, ou null) et quitte ; la fenêtre
  existante, qui surveille ce fichier toutes les 500 ms
  (`ChatPoc._poll_relay`), passe au premier plan et joint le fichier
  par le MÊME chemin que le bouton « Joindre » : le fichier remplace
  le contexte courant, l'historique et les images jointes restent.
  `--install-menu` (installation du menu contextuel) n'est pas bloqué.
- Dégradations assumées : mutex impossible à poser -> l'app démarre
  quand même (comportement d'avant V1.3.1, tracé) ; relais en échec ->
  le 2e lancement quitte quand même avec un message (pas de 2e fenêtre
  quand même) ; le mutex est libéré par Windows à la mort du process :
  pas de verrou fantôme après un crash. Une demande relayée dont la
  suppression échoue n'est PAS traitée (elle serait rejouée en boucle
  au poll suivant) ; toute erreur de relais n'est affichée qu'une fois
  par changement.
- Alternatives écartées : WM_COPYDATA vers la fenêtre existante
  (nécessite une procédure de fenêtre Tk, fragile) ; socket locale
  (dépendance réseau pour transmettre un chemin, overkill) ; refuser
  le 2e lancement sans relais (on perdrait le clic droit : le fichier
  doit arriver quelque part).

### ADR-21 : chaque échange mémorise son backend (V1.4 S1)
- Décision (cadrage E08 validé 01/01) : chaque entrée de l'historique
  enregistre le backend qui l'a traitée (`{"role", "content", "backend"}`),
  via le helper `history_entry`. C'est la fondation du filtre
  d'historique (S2) : pour ne faire partir que les échanges cloud, il
  faut d'abord savoir lesquels sont cloud. Le badge LOCAL/CLOUD sous
  chaque échange existait déjà à l'affichage ; c'est la MÉMOIRE qui
  manquait.
- Piège repéré à l'implémentation : `build_messages` passait
  l'historique TEL QUEL dans le payload (`messages.extend(history)`) :
  la nouvelle clé `backend` serait partie vers l'API (rejet possible
  du payload par l'API, fuite d'information au passage). Correction :
  `build_messages` ne fait plus passer que `role` et `content` de
  chaque entrée ; toute métadonnée locale de l'historique reste
  locale, par construction.
- Conséquences : ↩️ et 🧹 manipulent des entrées sans se soucier de la
  clé (seul `role` les intéresse) ; `_copy_last_reply` lit `content` ;
  les tests existants de `build_messages` restent valides (l'historique
  de test n'a pas de métadonnées, la sortie est identique).
- Alternatives écartées : historique parallèle de badges (deux
  structures à maintenir en phase, risque de divergence) ; préfixe du
  contenu par une balise (pollue le texte envoyé et le contexte de
  tokens) ; envoyer la clé `backend` telle quelle (fuite + risque de
  rejet API).
### ADR-22 : filtre d'historique réglable (V1.4 S2)
- Décision (cadrage E08 validé 01/01, arbitrage Germain) : deux modes
  d'historique pour les envois cloud, réglés dans les paramètres
  (« Historique envoyé au cloud ») et persistés dans config.json
  (`cloud_history_mode`). `cloud_only` (défaut) = double mémoire : le
  cloud ne reçoit que les échanges FAITS en cloud, rendus filtrables
  par la clé `backend` posée en S1. `full` = tout part
  (comportement historique), la purge 🧹 reste disponible, la
  visibilité complète arrive avec S5.
- Filtre volontairement ASYMÉTRIQUE : le backend local ne quitte
  jamais la machine ; lui retirer des échanges ne protège rien et
  dégrade ses réponses. Il garde donc tout l'historique ; seul
  l'export cloud est filtré (`history_for_backend`).
- Fail-safe par construction : valeur inconnue ou absente dans
  config.json -> `cloud_only` (`cloud_history_mode`) ; entrées
  d'historique sans backend (aucune n'est créée depuis S1) exclues
  du cloud. Une faute de frappe ne doit jamais provoquer un export
  silencieux de tout l'historique.
- Conséquences : en double mémoire, le cloud « repart de zéro »
  après des échanges locaux, mais l'app affiche toujours tout et
  ↩️ / 🧹 manipulent la liste complète sans changement. Les chemins
  vision n'envoient JAMAIS d'historique (modèle local 2K de contexte,
  payload multimodal dédié côté cloud) : le filtre ne concerne que
  le chemin chat (`build_messages`). Quand le pool
  multi-conversations arrivera (V1.5), le réglage ira dans la
  conversation (E08 : « périmètre paramétrable par conversation ») ;
  un réglage global convient tant qu'il n'y a qu'une conversation.
- Alternatives écartées : filtrer aussi le local (aucun gain de
  confidentialité, qualité en baisse) ; deux historiques séparés par
  backend (deux structures à maintenir en phase, même défaut que
  l'alternative écartée en ADR-21) ; valeur inconnue -> `full`
  (fail-safe inversé : export silencieux).

### ADR-23 : audit S3 - la validation inline du contexte texte existe déjà (V1.4)
- Constat d'audit (02/01, avant d'implémenter S3) : le cœur de la story
  est déjà livré par l'ADR-12 depuis V1.3. `online_elements_summary`
  liste le TEXTE JOINT (sélection, .txt, .md, pdf : tout arrive dans
  `selected_text`) au même titre que les images, et `_send` passe
  OBLIGATOIREMENT par le bloc inline dès qu'un élément part en cloud.
  Prouvé par tests comportementaux sur les 4 cas : cloud + contexte
  (bloc affiché, aucun envoi direct), 2e envoi avec joint actif (le
  bloc REVIENT : le contexte est refusionné dans chaque message, donc
  l'obligation vaut à CHAQUE envoi), local + contexte (pas de bloc,
  rien ne part en ligne), cloud sans contexte (envoi direct du texte
  seul, rappel habituel).
- Chemins audités, tous couverts : sélection Ctrl+Alt+M, clic droit
  Explorateur et relais mono-instance (ADR-20 -> `_attach_file_path`),
  bouton « Joindre » (.txt, .md, pdf -> `read_file_text` ->
  `selected_text`), lancement avec sélection
  (`ChatPoc(selected_text=...)`) ; il n'existe aucun appel de
  `_dispatch_send` en dehors de `_send` et de la résolution du bloc.
- Décision : S3 n'ajoute donc PAS de nouveau comportement, et
  l'affirmation du journal du 02/01 (« le contexte texte part encore en
  cloud sans validation ») était FAUSSE (corrigée). Ce qui manquait
  était la PREUVE : les tests V1.3 ne vérifiaient que la présence du
  mécanisme (source-scan) et la fonction pure ; un refactor silencieux
  de `_send` aurait pu retirer l'obligation texte sans casser aucun
  test. S3 est fermée par des tests comportementaux de non-régression
  (obligation texte, bloc à chaque envoi, local sans bloc, texte seul
  direct) + le scan exact de l'argument de contexte dans `_send`.
- Alternatives écartées : réimplémenter une seconde validation (doublon
  du mécanisme ADR-12) ; un réglage pour désactiver la validation
  texte (l'arbitrage de Germain dit OBLIGATOIRE).

### ADR-24 : panneau Paramètres défilant (V1.4 S3.5)
- Décision (imposée par Germain 02/01 après le test terrain S3 : la
  mise en page du panneau « prend trop de place en hauteur, ce qui
  cache les derniers » cadres) : le contenu du panneau Paramètres vit
  dans un CANVAS défilant au lieu d'un Toplevel qui s'allonge sans
  limite. `_open_models_panel` crée `window` (le Toplevel) + canvas +
  ascenseur ; `panel` devient la frame de contenu embarquée dans le
  canvas. À la fin de la construction, `update_idletasks` mesure la
  taille demandée, la fenêtre est dimensionnée à la demande puis
  CAPÉE à la hauteur d'écran moins 140 px ; la largeur reste celle du
  contenu (minimum 560). La molette est liée récursivement à tous les
  widgets (Windows `<MouseWheel>`, Linux `<Button-4>`/`<Button-5>`,
  sans assertion OS en dur).
- La structure interne est INCHANGÉE : les usages de `panel` (parents
  des cadres Machine, Modèles, Rôles, Réglages, Historique cloud,
  Menu contextuel, et les `winfo_exists` des callbacks asynchrones)
  restent valides sur la frame de contenu ; si le Toplevel est
  détruit, la frame l'est aussi, les callbacks s'arrêtent comme avant.
- Alternatives écartées : onglets (découpe du panneau et navigation
  supplémentaire, un simple défilement suffit) ; volets dépliables
  (complexité de gestion d'état, une section repliée reste cachée) ;
  les deux à la fois (à réévaluer si le panneau grossit encore).


### ADR-25 : pseudonymisation déclarative v1 (V1.4 S4, tranche E09)

- Contexte : Germain veut dépasser le filtre S2 (ce qui ne part pas) pour
  les questions sensibles qui DOIVENT partir : les termes sensibles sont
  remplacés avant l'envoi cloud, la réponse est retraduite au retour.
  L'auto-détection (NER) est écartée (elle attrape personnes/lieux mais
  pas noms de projets ni jargon : le déclaratif est fiable, l'auto est
  le maillon faible, analyse du 01/01) : E09 complet reste en V3.0.
- Décision : la pseudonymisation est DÉCLARATIVE et validée par terme.
  Le cadre « Pseudonymisation cloud (E09-v1) » des Paramètres expose :
  un switch persisté (`pseudonymization_enabled`, OFF par défaut, seul
  le booléen `True` l'active : fail-safe) et la liste des termes
  protégés avec leur type (PERSONNE, PROJET, SOCIETE, AUTRE), persistée
  dans `pseudonymization_terms` ([{term, type}], normalisé par
  `declared_terms` : vides ignorés, type inconnu -> AUTRE, doublons
  insensibles à la casse fusionnés, dernier type déclaré gagne).
- Le pseudo est généré par l'app : préfixe du type + '_' + 4 hexa
  majuscules (PERS_3F7A, PROJ_9C21), plus robuste pour la tokenisation
  qu'un hexa nu ; jamais de collision dans la conversation.
- La table {terme: {pseudo, type}} est LOCALE et PROPRE À LA
  CONVERSATION (arbitrage Germain : nouvelle conversation = nouvelle
  table, morte au 🧹, jamais persistée). Un terme validé garde son
  pseudo pour toute la conversation (pseudonymes cohérents).
- Flux d'envoi cloud : `_send` calcule les candidats
  (`pending_pseudonyms` : terme déclaré + switch ON + détecté dans la
  question OU le texte joint + pas encore en table) et les passe au
  bloc de validation inline existant : un Checkbutton par remplacement
  proposé (coché par défaut, Germain décoche ce qu'il refuse), aucune
  promesse d'absence d'impact. Seuls les candidats COCHÉS d'un envoi
  CLOUD entrent dans la table ; « Rester local » ne réserve rien.
- Une fois des termes validés pour une conversation, ils restent
  pseudonymisés sur TOUS les envois cloud suivants de cette
  conversation, même si le switch est coupé en route : l'historique
  cloud contient les codes, renvoyer le terme réel le ferait fuir
  (cohérence historique). Coupure réelle : 🧹 nouvelle conversation.
- Ce qui part au cloud : question et texte joint pseudonymisés
  (`apply_pseudonyms`, insensible casse, frontières de mot) + la
  DÉCLARATION des codes dans le DERNIER message user
  (`pseudo_declaration_lines` : chaque code y est déclaré par son
  TYPE d'entité, jamais sa valeur ; même constat que le contexte
  joint : le message system n'est pas honoré). La déclaration part à
  CHAQUE envoi tant que la table est active.
- Historique : `history_entry` porte une clé locale `cloud_content`
  (version pseudonymisée de l'échange), posée seulement si elle
  diffère du contenu réel. `history_for_api` bascule le cloud sur
  `cloud_content` : le terme réel ne re-quitte JAMAIS la machine, même
  en mode « tout partager » ou après coupure du switch ; l'affichage,
  la mémoire locale et la copie gardent le texte réel.
- Retour : la réponse cloud est retraduite (`translate_pseudonyms` :
  tolère casse et séparateur oublié), PAS de streaming tant que la
  table est active (aucun pseudonyme ne s'affiche). La version brute
  reste la vue cloud de l'historique. Les échecs de remapping sont
  VISIBLES : la détection est plus large que la traduction
  (séparateurs exotiques, ex « PROJ.9C21 ») et chaque trace non
  retraduite est affichée avec le morceau vu et le terme masqué ;
  jamais de remplacement raté silencieux.
- Limites assumées : une paraphrase indétectable du code (« la
  personne dont tu parles ») ne peut pas être flagée ; la
  pseudonymisation ne protège pas le CONTENU (un paragraphe envoyé
  reste lisible) et un contexte unique reste ré-identifiable :
  c'est une réduction de risque, pas une confidentialité ; la vraie
  protection reste LOCAL. Hors périmètre v1 : NER, images (le texte
  d'accompagnement vision est pseudonymisé, le contenu de l'image
  non).


### ADR-26 : détection floue des termes protégés (V1.4 S4.1)

- Contexte (retour terrain S4, 02/01) : la détection v1 était
  insensible à la casse mais STRICTE sur les accents et les
  caractères : un accent oublié ou une coquille (« ProjetBoîte »,
  « ProjectBoite ») faisait passer le terme EN CLAIR alors que le
  modèle de l'API le reconnaissait sans peine : c'est exactement le
  trou que la pseudonymisation devait boucher. Germain demande du
  fuzzy matching (regex, Levenshtein, n-grammes, phonétique) et
  laisse le choix de la technique.
- Décision : Damerau-Levenshtein (variante OSA, transpositions
  comptées pour 1 : la coquille la plus fréquente) sur une forme
  pliée `match_fold` (NFKD : é -> e, minuscules, séparateurs
  compactés). L'accent oublié devient GRATUIT (distance 0) :
  déterministe, aucune table à maintenir. N-grammes écartés
  (technique d'INDEXATION, surkill pour comparer un terme à des
  fenêtres) ; phonétique écartée (Soundex/Metaphone calibrés
  anglais, dangereux en français : « Therese »/« Teresa »).
- Tolérance adaptative `fuzzy_threshold` sur la longueur du terme
  plié : 0 sous 5 caractères (un fuzzy sur un mot court fabrique
  des faux positifs : « chat » attraperait « char »), 1 de 5 à 8,
  2 à partir de 9. À 0, les fenêtres restent calculées : casse et
  accents restent neutralisés, seule la faute de frappe est
  interdite.
- `find_term_occurrences` : occurrences exactes (regex ADR-25,
  frontières de mot) PUIS fenêtres de k-1, k et k+1 mots (k = mots
  du terme, rattrape un espace inséré ou supprimé), pré-filtre de
  longueur et cutoff early-exit dans l'OSA (un contexte joint de
  plusieurs dizaines de Ko ne rame jamais). Toute fenêtre chevauchant
  une occurrence déjà retenue est écartée (pas de double
  remplacement).
- Philosophie E08 préservée : le flou ne remplace JAMAIS en silence.
  Un terme non encore validé : une occurrence EXACTE ou PROCHE
  déclenche le bloc inline, et chaque variante attrapée est
  AFFICHÉE (« variantes détectées : « ProjectBoite » ») à côté du
  terme déclaré. Un terme validé (en table) : le filet devient
  automatique, ses variantes partent codées comme lui.
- Limites assumées : une paraphrase du terme (« le projet de la
  boîte ») reste indétectable ; un mot très proche d'un terme long
  peut être attrapé à distance 2 (c'est le but, et il est montré
  avant envoi) ; les termes de moins de 5 caractères ne
  rattrapent QUE casse et accents.


### ADR-27 : transparence permanente, ligne + aperçu (V1.4 S5)

- Contexte : Germain veut voir en permanence ce qui part (E08) :
  la fenêtre affichait le contexte joint et l'historique comptait
  dans les traces, mais RIEN ne disait, avant d'envoyer, combien
  de messages et combien de caractères partiraient réellement,
  surtout après le filtre S2 (double mémoire). Arbitrage Germain
  du cadrage du 01/01 : ligne permanente ET aperçu complet sur
  clic, les deux.
- Décision : une ligne permanente `transparency_label` sous la
  conversation (« 📤 Prochain envoi ☁️ CLOUD : contexte 0 car.,
  historique 2/5 message(s) (clic : aperçu de ce qui part) »).
  Le nombre d'historique affiché est TOUJOURS ce qui part
  (`history_for_backend`) : en double mémoire, le format
  « envoyés/total » rappelle que la mémoire locale (🧹, ↩️) est
  plus riche que l'envoi ; sans filtre actif, pas de fraction.
- Le clic ouvre l'aperçu COMPLET dans le fil (`transparency_preview_lines`,
  tag meta) : prompt système actif (contenu), historique envoyé
  message par message avec les contenus réels, contexte joint,
  déclaration des pseudonymes, images jointes, et la note que la
  question s'ajoute au moment de l'envoi.
- Fidélité E08 : l'aperçu montre ce qui PART, pas la version
  locale. Pour le cloud avec table active : le contexte affiché
  est déjà pseudonymisé et l'historique montre les versions
  cloud (`history_for_api` sur cloud_content). En local : rien
  ne quitte la machine, le contexte et l'historique partent
  tels quels, l'aperçu le reflète.
- Branchements du refresh (`_refresh_transparency`) : construction
  de l'UI, contexte joint modifié, question entrée en mémoire,
  fin de génération (`release_busy` : toujours au fil principal),
  bascule de backend, application d'une clé, 🧹 nouvelle
  conversation, ↩️ retrait du dernier échange, changement du
  mode d'historique dans les Paramètres. Tolérant avant la
  construction du label (appels pendant le démarrage).
- Limites assumées : l'aperçu est un cliché au moment du clic
  (la question n'existe pas encore) ; la ligne se rafraîchit sur
  événement, pas en continu pendant la frappe (le contexte joint
  n'est pas éditable : le compteur de caractères reste juste).


### ADR-28 : pseudonymisation de l'historique partagé (V1.4 S4.2)

- Contexte (retour terrain S5 de Germain) : en mode « tout
  partager » (ADR-22), un échange LOCAL qui cite un terme protégé
  (ex « ECM ») partait au cloud EN CLAIR : la détection S4 ne
  scannait que la question et le contexte joint actif, jamais
  l'historique partagé. Une question cloud formulée sans le mot
  (« combien d'employés dans cette entreprise ? ») ne déclenchait
  donc ni bloc ni remplacement, et le terme fuiait par l'historique.
- Décision, deux volets :
  1. DÉTECTION : `pending_pseudonyms` reçoit `shared_texts` =
     contenus RÉELS des entrées qui partiront au cloud sans
     version cloud (en pratique : échanges locaux en mode full ;
     les entrées déjà pseudonymisées ont cloud_content et ne sont
     pas rescannées). Un terme déclaré cité uniquement là est
     PROPOSÉ dans le bloc inline, comme tout le reste : jamais de
     remplacement silencieux. Le candidat porte `shared_count` :
     le bloc affiche « dont N dans l'historique qui sera partagé
     au cloud » (la question peut ne pas contenir le terme).
  2. VOL : `history_for_api(history, backend, pseudo_table)` :
     pour le cloud, une entrée partagée sans cloud_content est
     pseudonymisée À LA VOLÉE avec la table courante ; rien n'est
     stocké (la mémoire locale garde le texte réel, la vue API est
     recalculée à chaque envoi : une table enrichie recouvre
     rétroactivement les entrées partagées). cloud_content reste
     prioritaire (pas de double traitement). Le local ne
     pseudonymise jamais.
- L'aperçu S5 (ADR-27) reçoit la table : il montre l'historique
  partagé TEL qu'il part, codé à la volée (fidélité E08 : l'aperçu
  et l'envoi réel ne divergent jamais).
- Switch coupé : aucune nouvelle proposition (comme S4), MAIS les
  termes DÉJÀ en table continuent de partir codés dans l'historique
  partagé (cohérence historique, même règle que ADR-25).
- Refus explicite (décoché) : le terme part en clair dans
  l'historique partagé ce tour et sera re-proposé au prochain
  envoi, comme pour la question.


### ADR-29 : question isolée (V1.4 S6)

- Besoin (E08, cadrage 01/01) : « envoi sans contexte ni
  historique en un clic » : poser une question nue, sans que le
  contexte joint ni la conversation n'influencent la réponse ni
  ne partent.
- Décision : bouton « 📍 Question isolée » dans la barre outils,
  toggle STICKY. Armé, CHAQUE envoi (cloud comme local) part
  avec un historique VIDE et sans contexte joint ; le 2e clic
  rétablit le comportement normal. Sticky par prudence E08 : un
  désarmement automatique après un envoi risquerait de repartager
  l'historique sans décision explicite ; l'état se voit sur le
  bouton (label + couleur), dans le fil (annonce à chaque
  bascule) et sur la ligne S5.
- Pourquoi les DEUX backends : contrairement au filtre ADR-22
  (asymétrique par design : retirer de la mémoire locale ne
  protège rien), S6 exprime une intention sur la RÉPONSE (une
  question nue, non influencée par la conversation), qui vaut
  aussi pour le local.
- Cohérences :
  1. Validation inline S3/S1 : le contexte ne partant pas, il ne
     déclenche plus le bloc en mode isolé ; une image jointe
     déclenche toujours le sien (elle part).
  2. Scan S4 : seul le texte qui part est scanné, donc la
     question seule ; les termes DÉJÀ en table continuent de
     coder la question (même règle que ADR-25).
  3. Transparence S5 : la ligne affiche « question isolée
     (aucun contexte, aucun historique) » ; l'aperçu montre
     l'envoi réel : historique vide, contexte absent, ligne
     dédiée (fidélité E08 : jamais de compteur d'éléments qui ne
     partiraient pas).
  4. Mémoire : l'échange isolé reste ensuite en mémoire et suit
     les règles habituelles du filtre (ADR-22) : l'isolation
     porte sur l'envoi, pas sur la mémoire.
  5. Trace debug : « question isolée (aucun historique envoyé) »
     pour le diagnostic terrain.
- État de session uniquement : jamais persisté dans config.json
  (impact config : AUCUN).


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

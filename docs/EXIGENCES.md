# Exigences MistralDePoche (demandes de Germain, 28/12/2026)

Document vivant : chaque exigence a un identifiant (E01...), une priorité
vue par Germain, une difficulté d'implémentation, et une version cible.
La roadmap (docs/ROADMAP.md) organise ces exigences en jalons.

| ID | Besoin | Priorité | Difficulté | Version cible |
|----|--------|----------|------------|---------------|
| E01 | Lire des PDF (joindre, clic droit, bibliothèque) | Haute | Moyenne (pypdf au build) | V1.1 |
| E02 | Analyse simple d'images (jpg, png, presse-papiers) | Haute | Moyenne (vision locale légère ou cloud validé) | V1.1 |
| E03 | Menu contextuel qui marche vraiment | Haute | À diagnostiquer (retour terrain) | V1.1 |
| E04 | Savoir à tout instant si je parle au LOCAL ou au CLOUD, et maîtriser la bascule ; les deux backends indépendants | Haute | Moyenne | V1.2 |
| E05 | Refonte graphique : contexte rapproché de la conversation, volets cachables (clé), petits arrangements d'ergonomie | Moyenne | Moyenne (itérative) | V1.5 |
| E06 | La clé saisie en session survit à la session suivante | Moyenne | Moyenne (stockage chiffré) | V1.5 |
| E07 | Accès à des dossiers : fichiers donnés en contexte d'une conversation, ou bibliothèque permanente disponible à chaque démarrage | Haute | Forte (cap : sélection des passages pertinents) | V1.3 puis V2.x |
| E08 | Maîtriser ce qui part en ligne : n'envoyer que la requête, jamais tout le contexte local ; les données pro restent locales | Haute (données pro) | Forte | V1.4 |
| E09 | Passe d'anonymisation locale bidirectionnelle : pseudonymisation avant envoi cloud, retraduction au retour | Moyenne-haute | Très forte (gros cap) | V3.0 |
| E10 | Dictée vocale des consignes | Très basse | Forte | V3.0 ou plus tard |
| E11 | Paramètres de l'application : choix/mise à jour des modèles selon le PC, thème clair/sombre, limites machine | Moyenne | Mixte (voir détail) | V1.2 puis V1.5 |
| E12 | Accueillir des copies de skills Mistral (SKILL.md) et les mettre à jour quand ils évoluent | Moyenne-haute | Faible-moyenne (texte, standard ouvert) | V1.3 |
| E13 | Version vraiment portable (clé USB) : l'exe et éventuellement Ollama + modèles vivent sur la clé, aucune écriture registre | Basse | Moyenne (Ollama zip officiel + OLLAMA_MODELS) | V2.0 |

## Précisions par exigence

### E03 : menu contextuel
Retour terrain du 28/12 : « pour l'instant il ne marche pas ». À diagnostiquer
avec Germain sur l'exe V1.00 : ligne d'état au démarrage, entrée visible au
clic droit sur un fichier .txt dans l'Explorateur (après redémarrage de
l'Explorateur), comportement de la commande enregistrée. La capture du texte
sélectionné dans les applications passe par Ctrl+Alt+M (limite Windows).
Décision du 31/12 (Germain, révoque le défaut accepté « nouvelle instance
par clic droit ») : **mono-fenêtre**. Un 2e lancement (clic droit, double
démarrage) ne crée plus de nouvelle instance : la fenêtre existante passe au
premier plan et reçoit le fichier demandé (ADR-20). Pour repartir d'un
contexte propre, « 🧹 nouvelle conversation » efface le précédent.

### E04 : LOCAL/CLOUD
C'est l'exigence de cadrage de décembre rendue visible : local par défaut,
badge sous chaque message, bascule cloud uniquement sur proposition avec
validation, les deux chemins testés indépendamment. Inclut le retest de
l'accès en ligne (non encore testé sur l'exe récent).
Décision du 30/12 (validation de Germain) : à partir de V1.2, **LOCAL est
le backend par défaut au lancement** (le défaut AUTO actuel, cloud dès
qu'une clé est présente, reste disponible dans les réglages) ; le CLOUD
s'active par un clic explicite sur le bouton dédié, persisté en config.

### E05 : ergonomie
Idées notées : le cadre de contexte affiché tout en haut, loin de la
conversation, doit se rapprocher de la saisie (comme le « + » de Mistral
chat) ; le champ clé API doit devenir un volet cachable ; passes
d'arrangement à définir ensemble sur captures.

### E06 : persistance de la clé
La clé saisie doit se retrouver au lancement suivant. Conformément au cadrage
(clé jamais en clair sur disque), stockage chiffré via la protection Windows
de l'utilisateur (DPAPI), jamais un fichier texte brut. Le setx existant
reste une option explicite.

### E07 : dossiers et bibliothèque
Deux usages : (1) donner un dossier en contexte d'une conversation, (2) une
« bibliothèque » déclarée une fois, disponible à chaque démarrage, souvent
des PDF, traitée localement. Cap technique assumé : un modèle local léger ne
peut pas ingérer une bibliothèque entière. Jalons : d'abord liste des fichiers
+ lecture à la demande + recherche par nom et mot-clé (V1.3), puis sélection
de passages pertinents / RAG local si le besoin se confirme (V2.x).

### E08 : maîtrise des exports cloud
Quand une conversation à contexte local doit interroger le cloud : ne pas
exporter tout le contexte ; n'envoyer que la requête nécessaire ; rendre le
périmètre d'envoi visible et paramétrable par conversation. Prérequis
technique : séparer clairement contexte local (bibliothèque, fichiers) et
conversation.
Cadrage V1.4 validé par Germain (01/01) : 6 stories, une par lot.
- S1 : chaque échange mémorise et affiche son backend (badge LOCAL/CLOUD,
  fondation du filtre). Critère : l'historique enregistre le backend de
  chaque question et réponse, sans que cette trace parte vers l'API.
- S2 : filtre d'historique RÉGLABLE (arbitrage Germain) : double mémoire
  (le cloud ne voit que les échanges faits en cloud, défaut recommandé)
  ou tout-part-mais-visible avec purge.
- S3 : validation inline OBLIGATOIRE du contexte texte (sélection, .txt,
  .md) avant envoi cloud, comme pdf/image (arbitrage Germain).
  Audit 02/01 (ADR-23) : déjà couverte par l'ADR-12 depuis V1.3, bloc à
  CHAQUE envoi cloud tant que le joint est actif ; S3 fermée par des
  tests comportementaux de non-régression (aucun nouveau comportement).
- S4 : pseudonymisation déclarative v1 (tranche E09 avancée en V1.4) :
  switch OFF par défaut, table par conversation, pseudos générés par
  l'app (type + hexa court), déclaration de variables dans le contexte
  envoyé, validation par terme avant envoi, traduction inverse au
  retour avec échecs visibles (arbitrages Germain).
  Implémentée (ADR-25) : clés config `pseudonymization_enabled`
  (défaut false) et `pseudonymization_terms` (défaut vide), table
  locale morte avec la conversation, codes type+hexa (PERS_3F7A),
  bloc de validation inline par terme, déclaration des codes par
  type dans le dernier message user, retraduction sans streaming,
  échecs de remapping affichés.
  S4.1 (retour terrain, ADR-26) : détection FLUE des occurrences :
  accent oublié, casse, coquille ou espace inséré ne font plus
  passer un terme en clair (Damerau-Levenshtein sur forme pliée,
  tolérance adaptative, variantes montrées dans le bloc avant
  envoi ; filet automatique pour les termes déjà validés).
  S4.2 (retour terrain S5, ADR-28) : en mode « tout partager »,
  l'historique LOCAL partagé au cloud est scanné (candidat proposé
  avec l'origine indiquée) puis pseudonymisé à la volée une fois le
  terme validé ; l'aperçu de transparence le montre tel qu'il part.
- S5 : transparence : ligne permanente (contexte=N car., historique=N
  messages) + aperçu complet de ce qui part sur clic (arbitrage
  Germain : les deux).
  Implémentée (ADR-27) : ligne permanente sous la conversation
  (historique affiché = ce qui part, « envoyés/total » quand le
  filtre réduit), aperçu complet dans le fil au clic (prompt
  système, historique envoyé avec contenus réels, contexte joint,
  déclaration des pseudonymes, images), refresh branché sur chaque
  événement qui change l'envoi.
- S6 : question isolée : envoi sans contexte ni historique en un clic.
  Implémentée (ADR-29) : bouton « 📍 Question isolée » (toggle sticky,
  état visible sur le bouton et annoncé dans le fil) : armé, chaque
  envoi, cloud comme local, part SANS contexte joint ni historique ;
  la ligne et l'aperçu S5 restent fidèles (« question isolée »,
  historique vide, contexte absent) ; le scan S4 continue sur la
  question elle-même ; l'échange reste ensuite en mémoire ; état de
  session, jamais persisté dans config.json.
Hors périmètre V1.4 : auto-détection des entités (NER), pseudonymes
générés automatiquement, prédiction d'impact : reste E09/V3.0.

### E09 : anonymisation bidirectionnelle
Un « traducteur » local qui remplace les noms et données sensibles par des
pseudonymes cohérents avant tout envoi cloud, puis retraduit la réponse dans
le contexte réel. Gros cap : fiabilité de la pseudonymisation (risque de
re-identification, mapping à maintenir sur des échanges longs), à cadrer en
arrivant à V3 avec tests dédiés et validation explicite avant chaque envoi.

### E10 : dictée vocale
Transcription vocale locale des consignes. Pas une priorité ; à replacer quand
le reste tient.

### E11 : paramètres de l'application
Demande du 28/12 (exigence oubliée puis ajoutée) : un panneau de réglages.
Découpée honnêtement selon la faisabilité réelle :

- **E11a - Choix et mise à jour des modèles (faisable à 100 %)** : lister
  les modèles installés (API Ollama), télécharger, supprimer, choisir le
  modèle par défaut ; un « profil machine » (4 / 8 / 16 Go) conseille des
  modèles plus ou moins gros. Sert aussi le cas réel de Germain : un PC qui
  passe de 8 à 16 Go peut se permettre mistral:7b ou gemma3:4b certains jours.
  Placé en V1.2 (Transparence : savoir à qui l'on parle, et le choisir).
  Précision 30/12 (retour terrain du relais vision) : le choix inclut le
  modèle VISION (moondream par défaut ; gemma3:4b multimodal en option
  activable explicitement pour les profils 16 Go et plus, l'utilisateur
  assume la RAM). L'architecture anglais + relais de traduction local est
  CONSERVÉE quel que soit le modèle vision : les invitations et réponses du
  modèle vision restent en anglais, la traduction en français se fait par
  le modèle de chat local (pipeline validé terrain le 30/12) ; sur un
  profil 16 Go, la traduction peut passer par un modèle de chat plus gros.
  Prérequis technique noté : l'exe doit lire config.json à côté de lui
  (aujourd'hui le modèle vision y est figé sur moondream).
- **E11b - Thème clair / sombre (faisable à 100 %)** : palette de couleurs
  dans la configuration, bascule sans redémarrage si possible.
  Placé en V1.5 (Confort).
- **E11c - Limites machine, CPU % et RAM (approximation seulement)** :
  Ollama ne permet PAS de plafonner son CPU en pourcentage ni sa RAM.
  Ce qui est réellement contrôlable : (1) priorité de processus de
  l'inférence (basse priorité Windows : l'analyse cède le CPU aux autres
  applications, réponse plus lente mais machine fluide), (2) le choix du
  modèle et la taille de la fenêtre de contexte, qui fixent la RAM consommée.
  Le panneau proposera donc « priorité basse » et « profil machine », pas
  de faux réglages en % qui ne feraient rien.
  Placé en V1.5 (Confort), avec la note d'honnêteté affichée dans l'appli.
- **E11d - Réglages de réponse (shortlist validée par Germain)** :
  prompt système éditable (instructions permanentes données au modèle),
  température (réponses rigoureuses ou créatives), keep_alive Ollama
  (combien de temps le modèle reste chargé en RAM après une réponse ; à 0
  la RAM est rendue immédiatement, au prix d'un rechargement à la question
  suivante). Placé en V1.2 avec le panneau modèles.
- **S3.5 - Panneau Paramètres défilant (V1.4, ADR-24)** : imposé par
  Germain le 02/01 (retour terrain S3 : le panneau « prend trop de
  place en hauteur, ce qui cache les derniers » cadres). Le contenu
  vit dans un canvas défilant, la fenêtre est capée à la hauteur de
  l'écran, molette et ascenseur atteignent tout. Onglets et volets
  dépliables écartés pour l'instant (voir ADR-24).
- **E11e - Réglages d'interface (shortlist validée par Germain)** :
  taille de police, mémorisation de la position et de la taille de la
  fenêtre entre les lancements, son discret de fin de réponse.
  Placé en V1.5 (Confort).

### E12 : skills embarqués (copies locales de skills Mistral)

Demande du 28/12 : « pouvoir accueillir des copies des skills Mistral et
pouvoir les mettre à jour s'ils évoluent en ligne ».

Cadre technique vérifié : les skills Vibe/Work suivent le standard ouvert
Agent Skills (agentskills.io) : un dossier contenant un `SKILL.md`
(instructions + nom + description) et des fichiers supports optionnels.
C'est du texte : MistralDePoche peut donc héberger des copies sans
dépendance et sans envoyer quoi que ce soit en ligne.

Honnêteté sur « s'ils évoluent en ligne » : il n'existe pas aujourd'hui de
registre public Mistral où télécharger les skills. Ils vivent dans Vibe
(Context > Skills) et Studio, personnels ou partagés au workspace. La mise
à jour ne peut donc pas être automatique « depuis Mistral » ; elle se fait
depuis la source que l'utilisateur fournit. Découpage :

- **E12a - Accueillir des skills (faisable à 100 %)** : bouton
  « Importer un skill » (dossier ou SKILL.md), copie dans `skills/` à côté
  de l'exe, liste des skills importés (nom + description lus du SKILL.md),
  activation d'un skill = son contenu est fusionné dans le message système
  unique (le mécanisme des agents JSON existant est réutilisé : un skill
  actif est un prompt système enrichi). Cap honnête : un skill trop long
  pour la fenêtre de contexte du modèle local est tronqué, avec un message
  qui le dit.
- **E12b - Mettre à jour (faisable à 100 %)** : bouton « Mettre à jour »
  par skill : re-copie depuis la source désignée (dossier ou SKILL.md
  frais), remplace la copie locale ; date d'import affichée pour repérer
  les copies périmées. Un skill édité dans Vibe se met à jour en re-copiant,
  comme pour un fichier joint.
- **E12c - Mise à jour automatique en ligne (à l'étude, non promis)** :
  dépendrait d'un canal public Mistral (inexistant aujourd'hui) ou d'une
  source configurée par l'utilisateur (dépôt git, URL de référence). À
  reproposer si Mistral expose un jour les skills en ligne.

Synergie : E12a généralise le « choix de l'agent dans l'exe » du pool
(les agents JSON actuels = un cas particulier de skill).
Placé en V1.3 (Bibliothèque locale : documents + skills) ; E12a seul peut
avancer en V1.2 si Germain le veut (c'est petit).

### E13 : version vraiment portable (clé USB)

Demande du 29/12, priorité basse : « avoir une version vraiment portable
(un peu dégradée si on ne peut pas intégrer de clé registre), je crois que
ça nécessitera d'embarquer les modèles IA... c'est réaliste de demander ça ? »

Réponse : OUI, réaliste, et sans embarquer les modèles DANS l'exécutable.
Faits vérifiés (docs Ollama + retours d'expérience) : Ollama distribue une
version zip officielle sans installation (`ollama-windows-amd64.zip`,
ollama.exe + dossier lib, « allows for embedding Ollama in existing
applications »), la variable d'environnement `OLLAMA_MODELS` définit où
vivent les modèles, et l'exécutable PyInstaller de MistralDePoche tourne
tel quel depuis une clé USB. Découpage :

- **E13a - Profil portable de l'app (faisable à 100 %, petit)** : quand
  un fichier marqueur accompagne l'exe (ou détection clé USB), l'app ne
  propose ni n'écrit jamais dans le registre : pas d'entrée de menu
  contextuel (HKCU), pas de `setx` pour la clé API (session uniquement) ;
  log et fichiers annexes restent à côté de l'exe (déjà le cas).
  Dégradation assumée : pas de menu clic droit, clé API à ressaisir à
  chaque session ; le raccourci Ctrl+Alt+M et le cloud fonctionnent.
- **E13b - Ollama embarqué sur la clé (faisable à 100 %)** : détection
  d'`ollama.exe` et d'un dossier `models/` à côté de l'exe (version zip
  officielle) ; l'app lance le serveur local avec `OLLAMA_MODELS` pointé
  sur la clé, sans installation ni droits admin ; gestion du cas « un
  Ollama est déjà installé sur la machine hôte » (utiliser le sien ou le
  nôtre, éviter le double serveur).
- **E13c - Préparation de la clé (faisable)** : assistant ou script :
  copier l'exe, extraire le zip Ollama, télécharger les modèles
  directement sur la clé (gemma3:1b ~0,8 Go, moondream ~1,7 Go,
  ~2,5 Go au total ; une clé de 16 Go suffit largement).

Honnêteté sur les limites :
- **Vitesse** : charger un modèle depuis une clé USB 2 lente prend des
  dizaines de secondes ; sur une clé USB 3 ou un SSD portable, c'est
  presque comme un disque. Une fois chargé, le modèle tourne en RAM :
  la vitesse de réponse ne dépend plus de la clé.
- **La RAM de la machine hôte reste le vrai plafond** : la clé rend le
  transport des modèles portable, pas la puissance de la machine qui
  les accueille (une machine à 4 Go restera limitée).
- **Machines étrangères** : exe non signé lancé depuis une clé →
  avertissement SmartScreen/antivirus probable à la première ouverture ;
  sur les PC verrouillés, le repli = mode cloud avec clé saisie en
  session.
- **Licences** : usage personnel sur sa propre clé = sans problème ;
  diffuser publiquement un pack exe + modèles exigerait de vérifier la
  licence de chaque modèle embarqué.
Placé en V2.0 (Assistant de poste), priorité basse ; E13a seul est petit
et peut avancer en V1.5 si le besoin surgit.

## Pool d'exigences déjà connues (à replacer dans les jalons)

- Relance automatique en cas d'erreur (bouton Réessayer)
- Choix de l'agent dans l'exe
- Plusieurs conversations conservées (onglets, persistance)
- Injection dans la sélection (bouton Appliquer)
- Presse-papiers image (couvert avec E02)
- Icône tray, lancement au démarrage, prompts par application,
  injection Word, extension navigateur

# Roadmap MistralDePoche

Document vivant, tenu à jour à chaque jalon. Les exigences détaillées (avec
priorités et difficultés) sont dans docs/EXIGENCES.md. Décisions de Germain
du 28/12/2026 : bibliothèque avant ergonomie. Décision du 02/01/2027 :
accès web maîtrisé avant confort (V1.5, puis V1.5.1, puis V1.5.2 si
besoin).

## Principes (cadrage, non négociables)

1. **Local-first** : tout tourne en local par défaut ; tout appel externe
   (IA cloud ou web) se fait uniquement sur proposition, avec validation
   explicite de l'utilisateur.
2. **L'application lit, jamais le modèle** : l'accès aux fichiers passe
   toujours par l'appli ; le LLM ne touche jamais le disque.
3. **Ce qui est local reste local** : les données pro et la bibliothèque ne
   partent en ligne ni par défaut, ni par accident ; ce qui part est visible
   et maîtrisé (E08, E09).
4. **Petites livraisons testables** : un lot Dev, un exe, un test terrain,
   un correctif.
5. **Confidentialité** : clé jamais écrite en clair sur disque, pas de
   télémétrie, Ollama strictement localhost.

## V1.00 (figée le 28/12/2026) : le POC validé

Exe unique, Ctrl+Alt+M, menu contextuel fichiers de l'Explorateur, joindre
txt/md/docx, nouvelle conversation / retirer le dernier échange, cloud Mistral
+ Ollama local (gemma3:1b), installation assistée Ollama, clé session/setx,
logs d'erreur. Défauts acceptés logués dans EXIGENCES.md.

## V1.1 « Lecture riche » : pdf, images, menu contextuel

Cap : aucune. Difficulté moyenne. Contenu :
- E01 PDF : joindre un .pdf, texte extrait via pypdf ajouté au build.
  Acceptation : question sur un pdf joint -> réponse sur le contenu réel.
- E02 Images : joindre une image (png/jpg) ou coller le presse-papiers
  image ; vision locale d'abord (modèle léger Ollama, piste moondream, avec
  avertissement RAM), sinon proposition cloud avec validation explicite.
  Acceptation : une réponse qui décrit réellement l'image ; aucun envoi
  cloud sans clic.
- E03 Menu contextuel : diagnostic terrain avec Germain (ligne d'état,
  clic droit sur un fichier .txt, redémarrage de l'Explorateur), puis fix.
- Au passage : retest du lot n°7 (raccourci, fichier joint discuté, boutons).

## V1.2 « Transparence LOCAL/CLOUD » : je sais toujours à qui je parle

Cap : aucun. Difficulté moyenne. Contenu :
- E04 : local par défaut (retour du défaut « auto »), badge LOCAL/CLOUD
  sous chaque message + état permanent visible, bascule cloud uniquement sur
  proposition avec validation, retest de l'accès en ligne, les deux backends
  testés indépendamment.
- E11a : panneau modèles : liste des modèles installés, téléchargement,
  suppression, choix du modèle par défaut ; profil machine (4 / 8 / 16 Go)
  qui conseille des modèles plus ou moins gros (mistral:7b, gemma3:4b
  deviennent proposés sur un profil 16 Go).
- E11d : réglages de réponse : prompt système éditable (instructions
  permanentes du modèle), température (rigoureux ou créatif), keep_alive
  Ollama (0 = RAM rendue dès la réponse terminée).

## V1.3 « Bibliothèque locale » : mes dossiers et mes skills, en local (priorité Germain)

Cap 1 : sélection de contenu. Un modèle local léger ne peut pas ingérer un
dossier entier ; l'appli doit choisir quoi montrer. Contenu :
- E07 : donner un dossier en contexte d'une conversation (liste + lecture
  à la demande) ; bibliothèque déclarée une fois, disponible à chaque
  démarrage, souvent des PDF ; recherche par nom de fichier et mot-clé ;
  tout traité localement, jamais exporté (prépare E08).
- E12a/E12b : accueillir des copies de skills Mistral (standard ouvert
  Agent Skills : dossier + SKILL.md), les activer (fusion dans le prompt
  système, comme les agents JSON) et les mettre à jour en re-copiant la
  source ; E12c (mise à jour automatique en ligne) seulement si Mistral
  expose un jour un canal public, sinon re-copie manuelle.
- Suite E07 en V2.x seulement si nécessaire : sélection de passages
  pertinents / RAG local léger.

## V1.4 « Export maîtrisé » : le cloud ne voit que ce que je décide

Cap : séparation nette contexte local / conversation. Contenu :
- E08 : quand une conversation à contexte local interroge le cloud, n'envoyer
  que la requête nécessaire ; périmètre d'envoi visible et paramétrable ;
  aucun contexte bibliothèque/dossier ne part sans décision explicite.
- Cadrage validé (01/01) : S1 badge + mémoire du backend par échange,
  S2 filtre d'historique réglable (défaut : double mémoire), S3
  validation inline du texte joint, S4 pseudonymisation déclarative v1
  (E09-v1 avancée : table par conversation, switch non systématique),
  S5 transparence ligne + aperçu, S6 question isolée. Une story par lot,
  test terrain entre chaque.
- S3.5 (imposé par Germain 02/01, retour terrain S3) : le panneau
  Paramètres devient défilant (ADR-24), les derniers cadres n'étaient
  plus atteignables à l'écran.
- S4 (implémentée, ADR-25) : pseudonymisation déclarative v1 livrée
  (02/01) : switch OFF par défaut, termes protégés déclarés avec leur
  type, validation par terme avant envoi cloud, codes type+hexa,
  traduction inverse au retour avec échecs visibles.
- S4.1 (retour terrain S4, ADR-26) : détection floue : un accent
  oublié ou une coquille faisait passer le terme en clair alors que
  le modèle le reconnaissait ; Damerau-Levenshtein sur forme pliée,
  tolérance par longueur, variantes affichées dans le bloc. Mergée
  (02/01, feu vert terrain 8/8).
- S5 (implémentée, ADR-27) : transparence livrée : ligne permanente
  sous la conversation (ce qui part réellement, « envoyés/total »
  en double mémoire) + aperçu complet de ce qui part sur clic.
  Mergée (02/01, feu vert terrain 8/8).
- S4.2 (retour terrain S5, ADR-28) : correctif de fuite : en « tout
  partager », un terme protégé cité uniquement dans un échange
  local partait en clair ; l'historique partagé est maintenant
  scanné (bloc de validation, origine affichée) puis pseudonymisé
  à la volée, et l'aperçu S5 le montre tel qu'il part.
- S6 (implémentée, ADR-29) : question isolée : bouton « 📍 »
  (toggle sticky, état visible) : armé, chaque envoi part sans
  contexte ni historique, cloud comme local ; ligne et aperçu S5
  fidèles (« question isolée »), scan S4 maintenu sur la question,
  état de session jamais persisté.
- LIVRÉE le 02/01/2027 : release v1.4 (APP_VERSION 1.4, titre
  « MistralDePoche V1.4 », S1 à S6 toutes mergées, 301/301 tests).
- Pool : plusieurs conversations conservées (onglets, persistance).

## V1.5 « Accès web maîtrisé » : le modèle peut chercher, je décide quand

D'où vient ce jalon : exigence ouverte de Germain (02/01/2027) : l'API
chat ne navigue PAS sur le web ; pour dépasser la coupure d'entraînement
du modèle (données récentes, faits précis), il faut un accès web
PONCTUEL et maîtrisé. Arbitrage Germain 02/01 : ce jalon passe AVANT
le confort (l'ancien jalon V1.5 « Confort » devient V1.5.1).

Cap : fiabilité de l'information sans perte de maîtrise. À cadrer avec
Germain avant implémentation (rôle PM), points ouverts :
- Source de recherche : API de recherche web (Brave, Tavily...) ou
  SearXNG auto-hébergé, ou sites/docs précis ; noté par Germain
  lui-même : l'envoi de mots-clés de requête à un fournisseur tiers
  est un point de vulnérabilité à rendre visible.
- Déclenchement : validation explicite PAR REQUÊTE, philosophie E08
  (jamais de requête web silencieuse), ligne de transparence dédiée.
- Intégration : le résultat rejoint le contexte de la question avec sa
  source affichée ; pas d'ingestion silencieuse de page entière.
- Local d'abord si possible (SearXNG local, cache des résultats).
- Jalon détaillé (stories, exigence E14 dans EXIGENCES.md) après
  cadrage avec Germain.

## V1.5.1 « Confort » : ergonomie et persistance

Cap : aucun. Difficulté moyenne, itérative sur captures. Contenu :
- E05 : refonte graphique : contexte rapproché de la saisie (esprit « + » de
  Mistral chat), volet clé cachable, passes d'arrangement définies ensemble.
- E11b : thème clair / sombre.
- E11c : limites machine, en version honnête : priorité de processus basse
  pour l'inférence (l'analyse cède le CPU, réponse plus lente mais poste
  fluide) + profil machine ; pas de faux réglages en % de CPU ou de RAM
  (Ollama ne les permet pas, l'appli ne les fera pas croire).
- E11e : taille de police, position et taille de la fenêtre mémorisées,
  son discret de fin de réponse.
- Pool : bouton Réessayer, choix de l'agent dans l'exe.

## V1.5.2 « Clé chiffrée » : clé persistante entre sessions, jamais en clair

Cap : confidentialité au repos. Arbitrage Germain 02/01 : sorti du lot
confort pour avancer seul si besoin.
- E06 : clé API persistée entre sessions, stockage chiffré via DPAPI
  Windows (CryptProtectData, lié au compte utilisateur : aucun secret
  maître à retenir, illisible pour un autre compte ou un voleur de
  fichier ; limite assumée : pas une protection contre un malware qui
  tourne déjà EN TANT QUE l'utilisateur). Aujourd'hui : setx/registre
  ou config.json en clair.

## V2.0 « L'assistant de poste » : toujours là, bien intégré

D'où vient ce jalon : il ne vient PAS des exigences E01-E10 (servies par
V1.1 à V1.5.x), mais du cadrage d'ORIGINE du projet (avant le POC : prompts
contextuels par application, injection dans la sélection) et des idées
notées dans le README (tray, Word, extension navigateur). C'est la version
« qui fait tout » demandée au départ : l'assistant devient un organisme
permanent du poste de travail.

Concrètement, pour toi, chaque item :
- **Icône tray + lancement au démarrage** : aujourd'hui tu dois relancer
  l'exe à chaque besoin ; demain l'assistant vit dans la barre des tâches,
  Ctrl+Alt+M fonctionne dès l'ouverture de session, l'historique des
  conversations est accessible d'un clic.
- **Injection dans la sélection** : tu sélectionnes une phrase (dans Word,
  un mail, n'importe quoi), tu demandes « corrige », et l'appli REMPLACE la
  phrase par la réponse. Aujourd'hui tu dois copier la réponse à la main.
- **Prompts contextuels par application** : l'appli détecte la fenêtre
  active (CATIA, Word, navigateur) et charge l'agent adapté automatiquement
  (ex : CATIA -> agent Calcul Structure). Aujourd'hui l'agent est le même
  partout.
- **Injection Word** : la même injection, spécialisée pour Word via pywin32
  (position du curseur, mise en forme conservée).
- **Extension navigateur** : bouton MistralDePoche dans le navigateur pour
  discuter de la page courante. Lot isolé, à cadrer seul.
- **E13 - Version portable clé USB (priorité basse)** : l'exe, la version
  zip d'Ollama et les modèles vivent sur la clé (OLLAMA_MODELS pointé sur
  la clé), aucun écriture registre (pas de menu contextuel, clé API en
  session). Transportable partout ; la RAM de la machine hôte reste le
  plafond ; voir E13a/b/c dans EXIGENCES.md pour le découpage et les
  limites honnêtes (vitesse USB, SmartScreen, licences).
- **Suite E07 si besoin confirmé** : si la bibliothèque de V1.3 montre ses
  limites, sélection de passages pertinents (RAG local léger) au lieu de
  fichiers entiers.

## V3.0 « Confidentialité renforcée » : l'anonymiseur local

Gros cap, à cadrer entièrement en arrivant (tests dédiés, validation avant
chaque envoi, risque de re-identification assumé). Contenu :
- E09 : passe de pseudonymisation locale bidirectionnelle (faux noms et faux
  contexte cohérents avant le cloud, retraduction au retour).
- E10 : dictée vocale des consignes, si le reste tient.

## Hors périmètre (Won't, confirmés)

- Aucun appel externe sans validation explicite (télémétrie et mise à jour comprises)
- Vision cloud sans accord explicite
- Clé API écrite en clair sur disque (hors setx explicite, remplacé par E06)
- Refonte de l'architecture tant que l'exe répond au besoin

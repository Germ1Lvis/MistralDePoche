# Roadmap MistralDePoche

Document vivant, tenu à jour à chaque jalon. Les exigences détaillées (avec
priorités et difficultés) sont dans docs/EXIGENCES.md. Décisions de Germain
du 28/12/2026 : bibliothèque avant ergonomie.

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

## V1.3 « Bibliothèque locale » : mes dossiers, en local (priorité Germain)

Cap 1 : sélection de contenu. Un modèle local léger ne peut pas ingérer un
dossier entier ; l'appli doit choisir quoi montrer. Contenu :
- E07 : donner un dossier en contexte d'une conversation (liste + lecture
  à la demande) ; bibliothèque déclarée une fois, disponible à chaque
  démarrage, souvent des PDF ; recherche par nom de fichier et mot-clé ;
  tout traité localement, jamais exporté (prépare E08).
- Suite E07 en V2.x seulement si nécessaire : sélection de passages
  pertinents / RAG local léger.

## V1.4 « Export maîtrisé » : le cloud ne voit que ce que je décide

Cap : séparation nette contexte local / conversation. Contenu :
- E08 : quand une conversation à contexte local interroge le cloud, n'envoyer
  que la requête nécessaire ; périmètre d'envoi visible et paramétrable ;
  aucun contexte bibliothèque/dossier ne part sans décision explicite.
- Pool : plusieurs conversations conservées (onglets, persistance).

## V1.5 « Confort » : ergonomie et persistance

Cap : aucun. Difficulté moyenne, itérative sur captures. Contenu :
- E05 : refonte graphique : contexte rapproché de la saisie (esprit « + » de
  Mistral chat), volet clé cachable, passes d'arrangement définies ensemble.
- E06 : clé persistante entre sessions, stockage chiffré (DPAPI Windows),
  jamais en clair.
- Pool : bouton Réessayer, choix de l'agent dans l'exe.

## V2.0 « L'assistant de poste » : toujours là, bien intégré

Contenu :
- Icône tray avec historique, lancement au démarrage de Windows
- Injection dans la sélection : « Appliquer » remplace le texte sélectionné
- Prompts contextuels par application (fenêtre active -> agent)
- Injection Word (pywin32), extension navigateur (lots isolés)
- Suite E07 si besoin confirmé : sélection de passages pertinents dans la
  bibliothèque (RAG local léger).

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

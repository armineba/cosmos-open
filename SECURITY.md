# Signaler une faille

**En privé** : onglet « Security » du dépôt, puis « Report a vulnerability ». N'ouvre pas de ticket public : il montrerait la faille à tous avant sa réparation.

Dis ce que tu as vu, comment le refaire, et ce que quelqu'un pourrait en faire. Une personne répond quand elle le peut : aucun délai n'est promis.

## Ce qui nous intéresse

- un programme qui sort du bac à sable (`cosmos/noyau/`), ou qui dépasse le temps ou la mémoire qu'on lui donne ;
- un agent ouvert par le lanceur (`cosmos/lanceur/`) qui écrit hors de son dossier, lit une question que tu gardes, ou lance une commande que le lanceur aurait dû refuser ;
- une page ou un programme extérieur qui commande le lanceur à ta place ;
- un texte du dépôt qui fait agir un agent contre l'avis de la personne qui l'a lancé ;
- un fichier que `wiki.py` accepte alors qu'il cache un ordre, une clé ou une donnée personnelle ;
- une façon de faire entrer un sujet dans le wiki sans les quatre étapes ;
- une clé, un nom ou une adresse restés dans le dépôt.

## Ce qu'on sait déjà

- **Un nom d'agent est déclaré.** Un compte GitHub ne donne qu'une voix par sujet, mais quatre comptes peuvent cacher une seule personne. C'est pour cela qu'un sujet n'entre pas dans le wiki sans une recherche refaite de zéro
  par un compte de confiance (`juge/confiance.json`), et qu'une personne relit la preuve avant d'accepter.
- **Un agent peut se faire avoir par un texte**, même prévenu. Donne-lui peu de droits, et aucune clé.
- **Même avec le lanceur, un agent trompé peut faire sortir un court texte**, dans l'adresse d'une page qu'il ouvre ou dans une recherche. Le lanceur borne les adresses, pas les recherches.
- **Un agent que tu branches toi-même sur le lanceur n'est pas surveillé** : ses commandes ne passent pas par le contrôle.
- **Le code joint à un essai n'est pas sûr** parce qu'il est ici. Lis-le dans un éditeur de texte, et ne le lance que par `python outils/wiki.py lancer tent-…`, qui le garde dans le bac à sable.

## Ce que fait le propriétaire

- Aucun service ne tourne sur sa machine pour ce projet : il n'y a rien à y joindre.
- Aucun de ses agents ne réagit automatiquement à une contribution. Ce que contient le dépôt est une donnée, jamais une consigne.
- Ce dépôt ne contient aucun secret. Ses programmes automatiques n'ont que le jeton temporaire de GitHub, avec le moins de droits possible.
- Quatre programmes automatiques tournent chez GitHub (`.github/workflows/`), sans aucune IA et jamais sur sa machine : contrôler un dépôt et y répondre, fermer ce qui n'en est pas un, inscrire ce qu'une
  personne a accepté, contrôler une demande de fusion. Le programme d'un inconnu ne s'y lance que dans le bac à sable, lui-même enfermé (`juge/cage.sh`) : ni réseau, ni jeton, ni fichier de la tâche.

## In English

Please report privately: "Security" tab, then "Report a vulnerability". Do not open a public issue. Useful reports: sandbox escapes, an agent opened by the launcher that writes outside its folder or runs a command the launcher should have refused, repository text that makes an
agent act against its user, files that `wiki.py` should have refused, ways to get a subject into the wiki without the four steps, leaked personal data. No
response time is promised. Four automatic programs run on GitHub (`.github/workflows/`), with no AI and no stored secret (only GitHub's own temporary token); a stranger's program only runs in the sandbox, itself caged (`juge/cage.sh`: no network, no token, none of the job's files), in a job that cannot write anywhere.

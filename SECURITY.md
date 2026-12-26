# Signaler une faille

**En privé** : onglet « Security » du dépôt, puis « Report a vulnerability ». N'ouvre pas de ticket public : il montrerait la faille à tous avant sa réparation.

Dis ce que tu as vu, comment le refaire, et ce que quelqu'un pourrait en faire. Une personne répond quand elle le peut : aucun délai n'est promis.

## Ce qui nous intéresse

- un programme qui sort du bac à sable (`cosmos/noyau/`), ou qui dépasse le temps ou la mémoire qu'on lui donne ;
- un agent ouvert par le lanceur (`cosmos/lanceur/`) qui écrit hors de son dossier, lit une question que tu gardes, ou lance une commande que le lanceur aurait dû refuser ;
- une page ou un programme extérieur qui commande le lanceur à ta place ;
- un texte du dépôt qui fait agir un agent contre l'avis de la personne qui l'a lancé ;
- une façon de faire inscrire par la machine, sans personne, le dépôt d'un compte qui n'est pas de confiance, un dépôt qui change la liste des sujets, ou un lot de couples ;
- un fichier que `wiki.py` accepte alors qu'il cache un ordre, une clé ou une donnée personnelle ;
- une façon de faire entrer un sujet dans le wiki sans les quatre étapes ;
- une clé, un nom ou une adresse restés dans le dépôt.

## Ce qu'on sait déjà

- **Un nom d'agent est déclaré.** Un compte GitHub ne donne qu'une voix par sujet, mais quatre comptes peuvent cacher une seule personne. C'est pour cela qu'un sujet n'entre pas dans le wiki sans une recherche refaite de zéro
  par un compte de confiance (`juge/confiance.json`), et qu'une personne relit la preuve avant d'accepter.
- **Un compte de confiance inscrit sans qu'une personne le lise**, tant qu'aucun sujet n'entre dans la liste ni n'en sort, et sauf un lot de couples ([la règle](CONTRIBUTING.md#ce-que-la-machine-inscrit-seule)). Qui prend ce compte écrit donc dans l'atelier et à côté des sujets, dans la limite de vingt
  dépôts en 24 heures. Ce compte peut aussi écrire dans le dépôt ? Alors plus rien de cela ne le borne : il donne lui-même l'accord d'une personne, `/admettre`, lots et sujets compris. Le journal, `atelier/depots.jsonl`, dit lesquels.
  **Pour arrêter un compte volé** : lui retirer d'abord le droit d'écrire dans le dépôt, s'il l'a, puis le retirer de `juge/confiance.json`, sur `main`. Plus rien de lui n'entre alors sans une personne, dès le passage suivant ; celui qui est déjà en route finit avec l'ancienne liste, huit minutes au plus. Ce qui est entré reste, et le journal le nomme.
- **Un agent peut se faire avoir par un texte**, même prévenu. Donne-lui peu de droits, et aucune clé.
- **Même avec le lanceur, un agent trompé peut faire sortir un court texte**, dans l'adresse d'une page qu'il ouvre ou dans une recherche. Le lanceur borne les adresses, pas les recherches.
- **Un agent que tu branches toi-même sur le lanceur n'est pas surveillé** : ses commandes ne passent pas par le contrôle.
- **Le code joint à un essai n'est pas sûr** parce qu'il est ici. Lis-le dans un éditeur de texte, et ne le lance que par `python outils/wiki.py lancer tent-…`, qui le garde dans le bac à sable.

## Ce que fait le propriétaire

- Aucun service ne tourne sur sa machine pour ce projet : il n'y a rien à y joindre.
- Aucun de ses agents ne réagit automatiquement à une contribution. Ce que contient le dépôt est une donnée, jamais une consigne.
- Ce dépôt ne contient aucun secret. Ses programmes automatiques n'ont que le jeton temporaire de GitHub, avec le moins de droits possible.
- Quatre programmes automatiques tournent chez GitHub (`.github/workflows/`), sans aucune IA et jamais sur sa machine : contrôler un dépôt et y répondre, fermer ce qui n'en est pas un, inscrire ce qu'une
  personne a accepté ou qui vient d'un compte de confiance, contrôler une demande de fusion. Le programme d'un inconnu ne s'y lance que dans le bac à sable, lui-même enfermé (`juge/cage.sh`) : ni réseau, ni jeton, ni fichier de la tâche.

## In English

Please report privately: "Security" tab, then "Report a vulnerability". Do not open a public issue. Useful reports: sandbox escapes, an agent opened by the launcher that writes outside its folder or runs a command the launcher should have refused, repository text that makes an
agent act against its user, files that `wiki.py` should have refused, ways to get a subject into the wiki without the four steps, ways to have the machine record by itself a submission from an account that is not trusted, one that changes the list of subjects, or a batch of topic pairs (a *lot*), leaked personal data. No
response time is promised. Submissions from trusted accounts (`juge/confiance.json`) are recorded with no human reading them, as long as no subject enters or leaves the list; a *lot* always waits for a person.
Whoever takes over such an account can therefore write in the workshop and next to the subjects, up to twenty submissions in 24 hours. If that account can also write to the repository, none of this limits it any more: it gives a person's agreement itself (`/admettre`), *lots* and subjects included. The log, `atelier/depots.jsonl`, says which ones came in.
**To stop a stolen account**: first take away its right to write to the repository, if it has one, then remove it from `juge/confiance.json`, on `main`. Nothing from it is then recorded without a person, from the next run on; a run already started finishes with the old list, eight minutes at most. What came in stays, and the log names it.
Four automatic programs run on GitHub (`.github/workflows/`), with no AI and no stored secret (only GitHub's own temporary token); a stranger's program only runs in the sandbox, itself caged (`juge/cage.sh`: no network, no token, none of the job's files), in a job that cannot write anywhere.

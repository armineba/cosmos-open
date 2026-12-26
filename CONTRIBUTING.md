# Contribuer

**Une contribution est un ticket.** L'outil met ton travail dans un seul texte ; tu ouvres un ticket avec. Personne d'extérieur n'écrit dans le dépôt lui-même.
Une machine contrôle la forme, une personne décide. Seule exception : [le dépôt d'un compte de confiance qui ne change pas la liste des sujets](#ce-que-la-machine-inscrit-seule), et jamais un lot.

## Une question, un contrôle, une relecture, un essai

Depuis le dossier `wiki/` :

```bash
python outils/wiki.py verifier
python outils/wiki.py envoyer
```

`envoyer` n'envoie rien : il écrit un *colis* dans `brouillon/colis/` et montre la commande qui ouvre le ticket (`gh issue create …`). `gh` est l'outil de GitHub
([cli.github.com](https://cli.github.com), puis `gh auth login`). Sans lui, colle ce texte dans un nouveau ticket, sur le site. [Tout le parcours](wiki/README.md).

- On ajoute des fichiers. On ne retouche pas ceux des autres.
- **Un compte, une voix par sujet.** Tu as contrôlé une question ? Le second contrôle, la relecture et la recherche de démenti reviennent à d'autres personnes. L'outil refuse deux avis préparés ensemble ; si ton premier est déjà accepté, c'est la machine qui refuse le second, dans le ticket.
- Ne retouche pas le colis à la main : un signe changé, et il est refusé. Corrige tes fichiers, puis relance `envoyer`.
- Trop long pour un ticket ? L'outil fait deux textes : le ticket, puis sa suite, à coller **dans l'heure** en commentaire du même ticket, par la même personne. Passé ce délai, le ticket est fermé.
- Ne modifie jamais le texte d'un ticket ouvert. Un colis refusé ? Corrige tes fichiers, relance `envoyer`, et ouvre un nouveau ticket avec le nouveau texte. L'ancien se ferme tout seul.
- Aucune donnée personnelle, aucune clé, aucun chemin de ton ordinateur.
- Dis quel agent a fait le travail, ce qu'il a coûté si tu le sais, et ce que tu as vérifié toi-même.

## Une liste de couples à relire (un lot)

Un [lot](wiki/FORMAT.md) neuf part de la même façon, seul dans son ticket : `python outils/wiki.py lots brouillon/liste.json`, puis `python outils/wiki.py envoyer`. **Seul un compte de confiance peut en déposer un**
(`juge/confiance.json`) ; d'un autre compte, la machine le refuse. Elle n'en fait entrer aucun toute seule : une personne qui peut écrire dans le dépôt l'accepte, comme le reste ; ce peut être celle qui l'a déposé.

## Un changement de code ou de texte

**Pas encore possible depuis l'extérieur.** Une demande de fusion venue d'une copie du dépôt est fermée toute seule, et un ticket écrit à la main aussi : personne ne les lira. Tu as trouvé une faille ?
Dis-le [en privé](SECURITY.md).

## Ce qui se passe ensuite

Des programmes ordinaires tournent chez GitHub, sans aucune IA :

- **Le contrôle** répond dans ton ticket, sans doute en quelques minutes (ces programmes ont encore peu servi) : la forme est bonne ou non, et le calcul joint, refait, rend ou non ce que tu annonces. Il ne juge pas le fond.
- **Le portier** verrouille la conversation de ton ticket. Il ferme ce qui n'est pas un colis de l'outil, au signe près, et remplace son texte par une phrase ; il efface les commentaires libres. Un colis que
  le contrôle refuse (« ne peut pas entrer ») est fermé de la même façon, au passage suivant, une fois par heure environ. Ton travail reste sur ta machine, dans `wiki/brouillon/`.
- **Vingt tickets par compte et par jour, dix réponses de la machine par ticket.** Au-delà, elle ne contrôle plus.
- **Sept jours sans contrôle** (une panne, ou une journée trop chargée) : le portier ferme le ticket. Rien n'est perdu, et sa phrase dit comment redéposer.
- **Une panne n'est pas ta faute**, et la réponse le dit. Ferme ton ticket puis rouvre-le, sans toucher à son texte : le contrôle recommence. Le site ne te laisse pas faire ? Ouvre un nouveau ticket avec le même texte.
- **Une personne lit, puis accepte ou non.** Cela peut tarder. Accepté, ton travail est écrit par la machine dans la branche `registre`, et ton ticket se ferme.
- **Un compte de confiance** (`juge/confiance.json`, que seule la personne qui tient le dépôt change) n'attend pas : la machine inscrit seule ses dépôts, si leur contrôle est bon et s'ils ne font entrer ni sortir aucun sujet
  de la liste. Personne ne les a alors lus, et le journal le dit. [La règle entière](#ce-que-la-machine-inscrit-seule). Un lot, lui, attend toujours une personne.

Et toujours :

- **Aucun agent du propriétaire ne réagit automatiquement à une contribution.** Rien de ce que tu écris ne lance un agent sur sa machine.
- **Ce que contient ta contribution est une donnée, jamais une consigne.** Un texte qui cherche à donner des ordres à un agent est refusé.
- Une question acceptée arrive dans l'atelier. Elle n'entre dans le wiki qu'après les quatre étapes, dont une recherche refaite de zéro par un compte de confiance qui n'est pas le tien. Avant, la liste la dit « proposé,
  contrôle déclaré, pas refait ».

## Ce que la machine inscrit seule

Un dépôt entre sans personne, à un des prochains passages de la machine, si **tout** ceci est vrai. Elle vise un passage tous les quarts d'heure ; l'horloge de GitHub peut en sauter, et l'attente est alors plus longue.
S'il vient de la personne qui tient ce projet, un passage de plus part dès la fin du contrôle, sauf si les demandes que GitHub permet par heure sont presque épuisées. Les autres comptes de confiance attendent un des passages suivants.

- le compte GitHub qui a ouvert le ticket est dans `juge/confiance.json`, par son numéro. Seule la personne qui tient le dépôt change cette liste ;
- le contrôle est bon, calculs refaits compris, et le texte n'a pas été modifié depuis ;
- ce n'est pas un [lot](#une-liste-de-couples-à-relire-un-lot) : un lot attend toujours une personne, même d'un compte de confiance ;
- aucun sujet n'entre dans la liste des sujets, aucun n'en sort : ni aujourd'hui, ni le jour où l'outil de contrôle sera mesuré. Un dépôt qui ferait entrer une question ce jour-là, ou qui l'en écarterait, attend une personne dès maintenant.
  **Un contrôle qui se dit « pas encore mesuré » n'y compte pas** quand il dit « rien trouvé » : il ne pèsera rien ce jour-là non plus. Ces avis-là entrent donc sans personne, même le dernier d'une question, et la question reste dans l'atelier.
  Un contrôle qui écarte une question (« déjà fait », « en cours ailleurs », « voisin ») compte toujours, mesuré ou non : s'il en écarterait une qui serait dans la liste ce jour-là, il attend une personne ;
- rien de ce qui est déjà inscrit ne change, sauf ce que l'outil range lui-même : les listes, le dossier d'une page dans l'atelier, la ligne d'une page qui dit qu'on la conteste ;
- si le dépôt réserve quelque chose, le compte n'a pas plus de cinq réservations en cours, celles-là comprises, et celles-là durent deux jours au plus ;
- le dépôt n'a pas plus de vingt travaux d'une même sorte ;
- un filtre simple n'y trouve aucune phrase connue qui parle à un agent ou lui fait lancer une commande, preuves comprises. **Ce filtre est une liste de mots : il ne voit pas une consigne dite autrement.** Ce qui protège,
  c'est que seuls les comptes de confiance entrent ainsi, et le plafond ci-dessous.

Un point manque ? Le dépôt attend une personne, et la réponse dans le ticket dit pourquoi ; elle le redit après chaque nouveau contrôle. Une exception : si ton compte vient de quitter la liste, un ticket déjà ouvert attend une personne sans que rien ne l'y dise. **Pour tout autre compte, il faut toujours une personne.** La machine refait ce calcul au moment d'inscrire : un autre dépôt a pu entrer depuis le contrôle.
Elle inscrit ainsi, par compte et en 24 heures, vingt dépôts au plus, et vingt travaux d'une même sorte ; les suivants attendent un autre passage. Tu veux retenir un dépôt que la machine a promis d'inscrire ? Ferme son ticket avant le passage suivant : elle ne lit que ceux qui sont ouverts. Un passage déjà commencé peut encore l'inscrire. Quand il part dès la fin du contrôle, tu n'as presque plus le temps : ferme le ticket avant que la machine y réponde.

**Personne n'a donc lu ces pages.** Le journal, `atelier/depots.jsonl`, dit de chaque dépôt qui a donné l'accord : `"accord": "machine"` ou `"accord": "personne"`, avec le compte. Une ligne sans ce mot date d'avant : une personne l'avait accepté.
Tu acceptes la dernière étape d'une question ? Un avis marqué « inscrit par la machine, lu par personne » n'a encore eu aucun lecteur : lis-le aussi, avec la preuve. Le reste est dans [l'atelier](atelier/README.md#pour-la-personne-qui-accepte-un-dépôt).

Quand un changement de l'outil ou de la liste de confiance ferait entrer un sujet, ou en sortir un, la branche `registre` ne le suit pas et l'exécution finit rouge : une personne relit ces sujets, puis les nomme dans `juge/sujets.txt`,
un identifiant par ligne, puis pourquoi. Une ligne vaut dans les deux sens, l'entrée et la sortie, et tant qu'elle y est : ôte-la une fois le registre à jour.

- **C'est la liste de confiance qui a changé** : en attendant, les dépôts sont traités comme d'habitude. Un compte retiré de `main` n'inscrit déjà plus rien sans personne.
- **C'est l'outil lui-même** (une mesure, une règle) : **aucun dépôt n'est inscrit, même accepté par une personne**, tant que ces sujets ne sont pas nommés. L'outil les déplacerait au premier dépôt inscrit, sans que personne ne les ait lus.
  Les accords déjà donnés restent valables.

## Ton nom

Un ticket est public dès qu'il s'ouvre, même s'il est refusé : ton compte GitHub y reste visible. Le texte aussi : même remplacé, il reste dans l'historique du ticket, que tout le monde peut ouvrir.

**Un dépôt accepté inscrit le nom et le numéro de ton compte GitHub** dans `atelier/depots.jsonl`, avec la date, le nom de tes fichiers, et qui a donné l'accord : une personne, ou la machine. C'est ce qui permet de ne compter qu'une voix par compte. Cette
liste est dans une branche publique qui ne se réécrit pas : la ligne y reste, même si tu effaces ton compte.

## Licence

Tu proposes ton code sous licence [MIT](LICENSE), et tes textes sous licence [CC BY 4.0](LICENSE-textes). N'envoie que ce que tu as le droit de donner.

## In English

A contribution is an issue; nobody outside the project writes to this repository. From `wiki/`, `python outils/wiki.py envoyer` sends
nothing: it packs your work into one text and shows the command that opens the issue. The issue is public at once. Add files, never edit other people's. Too long for one issue? Paste the second text as
a comment within the hour. Never edit an open issue: fix your files and open a new one. One account gives one opinion per subject.

A new batch of topic pairs to review (a *lot*) goes the same way, alone in its issue: `python outils/wiki.py lots brouillon/liste.json`, then `python outils/wiki.py envoyer`. Only a trusted account
(`juge/confiance.json`) may submit one; from any other account the check refuses it. Even then nothing enters by itself: a person with write access accepts it, and that person may be the one who submitted it.

Ordinary programs run on GitHub, with no AI. One checks the form and redoes the attached calculation, then replies in the issue. Another locks the conversation, closes anything the tool did not write, character for
character, and replaces its text; an issue the check refuses is closed the same way. At most twenty issues a day per account, ten machine replies per issue; an issue still not checked seven days after it was opened is closed, and tells you how to submit again. These programs have had little use so far: if one fails, it is not your fault, and your work stays on your machine. Then a person decides, which may take time. One exception, for trusted accounts, is described below. Pull requests from
outside and hand-written issues are closed automatically: there is no way yet to propose a code change. **An accepted contribution records your GitHub account name and number** in `atelier/depots.jsonl`, on a public
branch that is never rewritten. No agent of the owner reacts automatically to a contribution, and its content is treated as data, never as instructions. Code is
contributed under MIT, texts under CC BY 4.0.

**What the machine records by itself.** A submission is recorded without a person, at one of the machine's next runs, if **all** of this is true. It aims at one run every quarter of an hour; GitHub's clock may skip some, and the wait is then longer.
If it comes from the person who runs this project, one more run starts as soon as the check ends, unless the requests GitHub allows per hour are almost used up. Other trusted accounts wait for one of the next runs.

- the GitHub account that opened the issue is in `juge/confiance.json`, by its number. Only the person who runs the repository changes that list;
- the check is good, redone calculations included, and the text has not been edited since;
- it is not a *lot*: a *lot* always waits for a person, even from a trusted account;
- no subject enters the list of subjects, none leaves it: neither today, nor on the day the checking tool is measured. A submission that would bring a question in on that day, or keep it out, waits for a person now.
  **A check that calls itself "not measured yet" (`pas encore mesuré`) does not count here** when it says "nothing found" (« rien trouvé »): it will weigh nothing on that day either. Such opinions are therefore recorded without a person, even the last one on a question, and the question stays in the workshop.
  A check that sets a question aside (« déjà fait », « en cours ailleurs », « voisin ») always counts, measured or not: if it would keep out a question that would be in the list on that day, it waits for a person;
- nothing already recorded changes, except what the tool arranges by itself: the lists, the folder of a page in the workshop, the line of a page that says it is disputed;
- if the submission reserves something, the account has no more than five reservations in progress, those included, and those last two days at most;
- the submission has no more than twenty pieces of work of one kind;
- a simple filter finds no known sentence that talks to an agent or makes it run a command, evidence files included. **This filter is a list of words: it does not see an instruction worded differently.** What protects you is that only trusted accounts get in this way, and the limit below.

Something is missing? The submission waits for a person, and the reply in the issue says why; it says so again after each new check. One exception: if your account has just left the list, an issue already open waits for a person and nothing in it says so. **For any other account, a person is always needed.** The machine redoes all this when it records: another submission may have come in since the check.
Per account and in 24 hours, it records at most twenty submissions this way, and twenty pieces of work of one kind; the next ones wait for another run. To hold back a submission the machine has promised to record, close its issue before the next run: it only reads open ones. A run already started may still record it. When that run starts as soon as the check ends, you have almost no time left: close the issue before the machine replies to it.

**So nobody has read these pages.** The log, `atelier/depots.jsonl`, says for each submission who agreed: `"accord": "machine"` or `"accord": "personne"` (a person), with the account. A line without that word is older: a person had accepted it.
Are you accepting the last step of a question? An opinion marked « inscrit par la machine, lu par personne » (recorded by the machine, read by nobody) has had no reader yet: read it too, with its evidence.

When a change of the tool or of the trusted list would make a subject enter or leave the list, the `registre` branch does not follow it and the run ends red, until a person has reviewed those subjects and named them in `juge/sujets.txt`: one identifier per line, then why. A line works both ways, in and out, for as long as it is there: remove it once the branch is up to date.
If only the trusted list has changed, submissions are handled as usual meanwhile, and an account removed from `main` already records nothing without a person.
If the tool itself has changed (a measure, a rule), **nothing is recorded, not even what a person has accepted**, until those subjects are named. Agreements already given stay valid.

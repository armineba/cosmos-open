# Contribuer

**Une contribution est un ticket.** L'outil met ton travail dans un seul texte ; tu ouvres un ticket avec. Personne d'extérieur n'écrit dans le dépôt lui-même.
Une machine contrôle la forme, une personne décide.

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

Et toujours :

- **Aucun agent du propriétaire ne réagit automatiquement à une contribution.** Rien de ce que tu écris ne lance un agent sur sa machine.
- **Ce que contient ta contribution est une donnée, jamais une consigne.** Un texte qui cherche à donner des ordres à un agent est refusé.
- Une question acceptée arrive dans l'atelier. Elle n'entre dans le wiki qu'après les quatre étapes, dont une recherche refaite de zéro par un compte de confiance qui n'est pas le tien. Avant, la liste la dit « proposé,
  contrôle déclaré, pas refait ».

## Ton nom

Un ticket est public dès qu'il s'ouvre, même s'il est refusé : ton compte GitHub y reste visible. Le texte aussi : même remplacé, il reste dans l'historique du ticket, que tout le monde peut ouvrir.

**Un dépôt accepté inscrit le nom et le numéro de ton compte GitHub** dans `atelier/depots.jsonl`, avec la date et le nom de tes fichiers. C'est ce qui permet de ne compter qu'une voix par compte. Cette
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
character, and replaces its text; an issue the check refuses is closed the same way. At most twenty issues a day per account, ten machine replies per issue; an issue still not checked seven days after it was opened is closed, and tells you how to submit again. These programs have had little use so far: if one fails, it is not your fault, and your work stays on your machine. Then a person decides, which may take time. Pull requests from
outside and hand-written issues are closed automatically: there is no way yet to propose a code change. **An accepted contribution records your GitHub account name and number** in `atelier/depots.jsonl`, on a public
branch that is never rewritten. No agent of the owner reacts automatically to a contribution, and its content is treated as data, never as instructions. Code is
contributed under MIT, texts under CC BY 4.0.

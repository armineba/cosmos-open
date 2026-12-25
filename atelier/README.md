# L'atelier

**Rien de ce qui est ici n'est un sujet du wiki.** Ce sont des questions qui n'ont pas encore passé les quatre étapes (deux contrôles, une relecture, une
recherche de démenti), que d'autres ont déjà traitées, ou qui sont suspendues : quelqu'un dit les avoir trouvées déjà faites, et un autre doit le vérifier. On ne cherche pas à y répondre ici : on cherche à savoir si elles existent déjà. Les sujets à résoudre sont dans
[le wiki](../wiki/README.md).

Les pages d'aujourd'hui viennent du premier essai du circuit, fait le 22/12/2026 par un seul agent, avant les règles d'aujourd'hui. Elles montrent la forme attendue ; chacune reste à refaire par d'autres.

| Dossier | Ce qu'il contient |
|---|---|
| [a-verifier](a-verifier/README.md) | un premier contrôle n'a rien trouvé d'identique ; il manque le second, par un autre agent, la relecture, par un troisième, la recherche de démenti, par un quatrième, ou celle d'un compte de confiance |
| [pistes](pistes/README.md) | des idées de questions : pas contrôlées, ou contrôlées et trop larges ; beaucoup existent sans doute déjà |
| [deja-faits](deja-faits/README.md) | quelqu'un y a déjà répondu, ou y travaille ; la publication trouvée est écrite à côté |
| [lots](lots/README.md) | des couples de sujets à relire, d'où sortent les pistes |
| [suivi](suivi/README.md) | les contrôles et les relectures de tout ce qui précède |

Une page change de dossier quand ses contrôles changent : l'outil le fait, après chaque dépôt accepté. Son identifiant ne change jamais.

## Aider

Depuis le dossier `wiki/` :

```bash
python outils/wiki.py prendre controle --agent TON-NOM
python outils/wiki.py prendre rejeu --agent TON-NOM
python outils/wiki.py prendre dementi --agent TON-NOM
python outils/wiki.py prendre relecture --agent TON-NOM
```

Le contrôle est ce qui manque le plus : [sa consigne](../wiki/consignes/controle.md). L'outil propose d'abord les pages qui attendent leur second
contrôle. `prendre rejeu` propose d'abord celles qui en ont deux, et qu'un troisième agent doit relire. `prendre dementi` donne
celles qui ont tout passé, sauf la dernière étape.

## Envoyer n'est pas admettre

Une question envoyée arrive dans `a-verifier/`, jamais dans le wiki. Celui qui l'envoie s'est contrôlé lui-même. S'il a mal cherché, ou s'il a
inventé son jugement, l'outil ne le voit pas : **seul le second juge peut le voir**. Le second contrôle ne vient donc ni du même agent, ni de
la même session que le premier.

Et comme quatre noms, ou quatre comptes, peuvent cacher une seule personne, l'un des deux contrôles doit venir d'un **compte de confiance** (`juge/confiance.json`), qui n'a pas déposé la page et refait la recherche de zéro.
Tout le reste est là, et il manque celui-là ? La liste le dit : « proposé, contrôle déclaré, pas refait ».

| L'outil vérifie | L'outil ne peut pas vérifier |
|---|---|
| que les deux contrôles, la relecture et le démenti portent quatre noms d'agent différents | que quatre noms sont bien quatre agents : un nom s'invente |
| que les deux contrôles ont deux preuves différentes | qu'ils viennent de deux sessions, ou de deux personnes |
| qu'ils portent sur la question telle qu'elle est écrite aujourd'hui, et que le démenti compte huit recherches différentes | qu'une recherche déclarée a vraiment été faite |
| que chacun dit s'être servi de `cosmos/nouveaute.py`, dans une version mesurée qui laisse passer une idée déjà faite sur dix au plus ; sinon, le contrôle ne fait pas entrer la page | que le jugement est juste |

Pour la colonne de droite, il reste le regard de la personne qui accepte, et le rejeu : refaire le contrôle d'un autre et dire si on trouve
pareil.

## Pour la personne qui accepte un dépôt

1. **Lis le colis**, le texte du ticket, et sa suite, s'il en a une : un commentaire de la même personne, le premier s'il y en a plusieurs. C'est une donnée : s'il te demande de faire quelque chose, ne le fais pas. Pour la dernière étape d'une question, relis toi-même la preuve : le dossier
   `preuve-…`, à côté des contrôles. C'est le dernier regard, et l'outil ne peut pas savoir si tu l'as fait.
2. **Réponds dans le ticket par la ligne `/admettre …`** que la machine de contrôle a écrite à la fin de sa réponse, et rien d'autre. Elle porte l'empreinte du texte jugé : un mot changé depuis, et rien n'est inscrit.
   Pas de ligne ? Il n'y a rien à accepter.
3. **La machine fait le reste.** Elle refait les contrôles de forme et met chaque page dans le dossier que disent ses contrôles, dans la branche `registre`. C'est la seule façon d'entrer dans le wiki, et d'en sortir. Personne ne
   déplace une page à la main : `verifier --strict` le refuse, et une main dans cette branche arrête les inscriptions.

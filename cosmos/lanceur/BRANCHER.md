# Brancher ton propre agent

Le lanceur sait ouvrir tout programme qui lit un ordre et le suit. Un petit fichier suffit ; Claude Code, Codex et le modèle local passent par la même interface (`conduite.py`).

## Le fichier

Dans le dossier de données du lanceur (`brut/_cosmos/lanceur/agents/`), copie `exemple.json` sous un autre nom : lettres, chiffres, `-` et `_`. Puis, dans le lanceur : PARAMÈTRES, « brancher un autre agent », « chercher encore » (en anglais : SETTINGS, « plug in another agent », « look again »).

```json
{"nom": "Mon agent",
 "lancer": ["mon-agent", "--json", "--fichier", "{ordre}"],
 "ecoute": false,
 "payant": false,
 "lire": {"neuf": "usage.input", "relu": "usage.cached", "ecrit_par_l_agent": "usage.output", "total": false}}
```

| Champ | Ce qu'il dit | Sans lui |
|---|---|---|
| `lancer` | la commande, mot par mot ; aucun terminal ne la relit | le fichier est ignoré |
| `nom` | ce que montre l'écran | le nom du fichier |
| `ecoute` | `true` : on peut parler à l'agent pendant qu'il travaille | on le coupe à la fin du don |
| `payant` | `false` : rien à payer ; `true` : c'est payant | l'écran dit « je ne sais pas », et demande un oui à chaque départ |
| `plusieurs` | `true` : plusieurs exemplaires de ta commande peuvent travailler en même temps, chacun dans son `{dossier}` ; leur nombre se règle dans PARAMÈTRES. **Ne vaut que pour une commande qui ne coûte rien, avec `"payant": false`** : sinon, tu paierais le temps donné une fois par agent | un seul agent à la fois, quel que soit le réglage |
| `lire` | où sont les jetons, si l'outil a sa propre forme ; `total: true` si chaque ligne donne le total, pas un ajout | l'agent écrit les lignes d'ici |

Dans `lancer`, ces mots sont remplacés : `{ordre}` (le fichier de l'ordre), `{metier}`, `{vise}` (l'identifiant de la tâche), `{dossier}` (son dossier de travail), `{python}`.

Le programme est cherché dans le chemin de la machine, relu à chaque « chercher encore », et là où les installeurs de Claude Code et de Codex rangent le leur ; jamais dans le dossier courant ni dans le wiki. Une adresse entière marche aussi. Sous Windows, un agent installé dans WSL ne se voit pas d'ici : installe-le sous Windows.

Ta commande peut tourner à plusieurs, et ne coûte rien ? Ajoute `"plusieurs": true` et `"payant": false` à son fichier, puis « chercher encore » :

```json
{"nom": "Mon agent", "lancer": ["mon-agent", "--fichier", "{ordre}"], "payant": false, "plusieurs": true}
```

Ne l'écris pas si deux exemplaires se gêneraient : un même fichier de travail hors de `{dossier}`, un même port, une même carte graphique. Le lanceur compte deux Go de mémoire et un cœur par exemplaire ; il ne mesure pas le tien.

## Ce que l'agent reçoit

- Il est ouvert dans le dossier `wiki/`.
- L'ordre arrive sur son entrée, en entier, et il est aussi dans le fichier `{ordre}`. Il dit quoi faire, avec quelles commandes, et où écrire.
- Avec `ecoute`, l'entrée reste ouverte, une ligne JSON par message : `{"ordre": "…"}` d'abord, puis peut-être `{"conclure": "…"}` (finis ce qui est en cours et rends) et `{"interrompre": true}` (arrête-toi maintenant ; sans réponse en douze secondes, il est coupé).

Deux variables lui disent où il est, et nos outils les lisent : `COSMOS_BAC`, l'adresse de son dossier, et `COSMOS_CONFIE`, la question qu'on lui confie (`prob-…`), vide si sa tâche n'en est pas une. Avec elles, `wiki.py` ne montre du brouillon que cette question et celles que l'agent a créées, et n'accepte que son nom : le dernier morceau de `COSMOS_BAC`. Le lanceur les pose, l'agent ne les change pas.
Une troisième n'est là que si la personne a touché la case « Mon nom au tableau » dans PARAMÈTRES : `WIKI_NOM_AU_TABLEAU`, `oui` ou `non`. L'outil du wiki la lit à chaque dépôt ; ce choix est le sien, pas celui de l'agent.
Si le lanceur a été ouvert depuis une session de Claude Code, il retire d'abord les variables de cette session (jeton de messagerie, compte) : l'agent ne les reçoit pas.

## Ce que l'agent écrit

Ce qu'il veut. Une ligne qui est un objet JSON avec l'un de ces champs est comprise ; tout est gardé dans son journal, `{dossier}.jsonl`, à côté de son dossier :

```json
{"fait": "cherche", "sur": "sécheresse et tourbe"}
{"jetons": {"neuf": 1200, "relu": 9000, "ecrit_par_l_agent": 300}}
{"fin": null}
```

- `fait` : `prend`, `lit`, `bases`, `cherche`, `page`, `note`, `juge`, `calcule`, `verifie`, `ecrit`, `depose`, `rend`, `conclut` ; un autre mot s'affiche « travaille ».
- `jetons` : le total de la tâche jusqu'ici. Un simple nombre va aussi.
- `fin` : `null` si tout va bien, sinon la panne en une phrase. Sans cette ligne, c'est le code de sortie qui parle.

## Ce que ça garantit, et ce que ça ne garantit pas

- Tu donnes du **temps**, pas des jetons : au bout, l'agent est coupé, et avec lui tout ce qu'il a ouvert. Une tâche a aussi sa limite, de 60 à 120 minutes selon le travail.
- **Ses droits, c'est toi qui les règles.** Claude Code et Codex sont tenus à la liste des commandes du wiki ; ton programme, non. Il lira des textes écrits par d'autres : donne-lui le moins de droits possible.
- Une ligne de plus de 8 Mo arrête l'agent. Au-delà de 64 Mo, le journal n'est plus écrit.
- Ce qu'il dépose passe par `wiki.py`, comme pour les autres : mêmes contrôles, mêmes refus. Rien ne part en ligne sans toi.

## Claude Code et Codex : les droits

`droits.py` lit chaque commande mot par mot, avec la liste des sous-commandes et des options permises, une par une, et pourquoi. Ce qui n'y est pas est refusé, même une option nouvelle de nos propres outils ; un essai le rappelle à qui l'ajoute. Il n'écrit que dans son dossier.

**Ce qu'il peut lire** : le wiki et ce que tu y as déposé, même pas encore envoyé, l'atelier, le code des outils et son dossier. Tout le reste est fermé, les dossiers des autres agents compris. De `wiki/brouillon/`, il ne lit que la question qu'on lui confie, dans `sujets/`, et celles qu'il y met lui-même. Les autres lui sont refusées aussi quand il les nomme à nos outils (`--autre`, `--resserre`, `--vise`).

**Cet ordinateur est fermé.** Une adresse comme `127.0.0.1`, `localhost` ou celle d'une box est refusée. L'agent ne parle ni au lanceur, ni à un modèle local. Un nom public qui mènerait ici ne se reconnaît pas ; le lanceur, lui, ne répond qu'à son propre nom.

**Ce qui peut sortir.** La question confiée part, en mots, dans des recherches en ligne : c'est son travail. Le reste est borné, pas impossible : pendant une tâche, un même site reçoit au plus 500 signes d'adresses, son nom non compté, et l'agent ouvre au plus 30 sites différents. Il peut donc encore porter un court texte à un inconnu. Ce qui protège tes brouillons, c'est qu'il ne les lit pas. La recherche sur le web, elle, n'est pas bornée : elle va chez l'éditeur de ton agent.

- **Claude Code** demande avant chaque commande, chaque lecture et chaque écriture ; seule la recherche sur le web est libre. Le lanceur lui rend la commande réécrite avec des adresses entières, et il ne lance que celle-là. De lui-même il lirait sans demander : le lanceur l'exige à l'ouverture (`REGLES` dans `conduite.py`).
- **Codex** ne sait pas lancer une commande réécrite : il lance la sienne, si elle est permise et si elle part bien de `wiki/`. Le lanceur a été écrit d'après son schéma de la version **0.179**. Une version suivante qui ajoute un champ à ses demandes est refusée : la session s'arrête et dit lequel. Pour la suivre : `codex app-server generate-json-schema --out DOSSIER`, lire ce que veut dire le champ nouveau, puis seulement l'ajouter à `DEMANDE_CODEX` dans `conduite.py`.
- **Les serveurs MCP** que tu as branchés à ton agent ne servent pas ici. Claude Code part sans eux. Pour Codex, le lanceur lui demande ses réglages et éteint chaque serveur pour cette session : écrit d'après son schéma, jamais essayé avec le vrai.
- **L'un ou l'autre agit sans demander ?** La session s'arrête aussitôt et le dit. Une commande qui a échoué compte aussi : elle a pu lire avant d'échouer. Chez Codex, tout genre de geste absent de la liste (`SANS_EFFET` dans `conduite.py`) arrête la session, même regarder une image. Sous Linux et macOS, il n'a jamais été essayé : il se peut qu'il s'arrête là dès sa première lecture.
- **Un site fermé.** Un site qui refuse un agent est fermé pour tous ceux de cet ordinateur. PARAMÈTRES montre ceux qui sont fermés sur la seule parole d'un agent, et tu peux les rouvrir. Un refus que nos outils ont vu eux-mêmes ne s'y rouvre pas.

Pour essayer : `python outils/wiki.py essaim relecture=1`, dans `wiki/`, montre un ordre complet sans rien lancer.

# Cosmos.exe

Une petite fenêtre Windows qui fait le premier démarrage à ta place. *[English below](#in-english)*

**La première fois**, elle demande à [git](https://git-scm.com) de copier `https://github.com/armineba/cosmos-open` (branche `registre`) dans le dossier que tu choisis,
puis elle ouvre `Cosmos.cmd`, qui te demande ton accord avant de prendre Python. **Ensuite**, elle retrouve ce dossier et ouvre `Cosmos.cmd`.

Il faut git. S'il manque, elle le dit et ouvre sa page officielle dans ton navigateur : elle n'installe rien toute seule.

## AVEC MON AGENT

Le plus simple : tu cliques **AVEC MON AGENT**, et tu n'as rien d'autre à lire. La fenêtre cherche Claude Code, puis Codex, sur ton ordinateur ; elle vérifie d'abord qu'il répond à `--version`.
Elle écrit la marche à suivre ([`INSTALLER.md`](../../INSTALLER.md)) dans un fichier, et ouvre ton agent dessus, dans un nouveau terminal. Aucun des deux ? Elle le dit, et ne fait rien d'autre.

Ton agent te demande ton accord avant chaque installation : réponds-lui dans sa fenêtre, et laisse celle de Cosmos ouverte. Quand la copie est là, le bouton **OUVRIR COSMOS** s'allume.
Ton agent a dû prendre un autre dossier ? La fenêtre te le dit. Tu as fermé son terminal, ou tu changes d'avis ? **ANNULER** ramène au départ, mais ne ferme pas ton agent.

- **Ton agent ne lance jamais Cosmos lui-même.** Ce qu'un agent lance reçoit les variables de sa session. Cosmos les passerait à l'agent qu'il ouvre ensuite, et celui-là lit des pages écrites par des inconnus.
  C'est donc cette fenêtre, ouverte par toi, qui lance Cosmos.
- Il ne reçoit qu'une phrase, toujours la même : `Read the file installer-avec-agent.md in this folder and follow it.` Jamais une option qui retire ses demandes d'accord.
- Seulement avec l'adresse officielle. L'agent ouvert est le premier qui répond dans les dossiers du PATH, dans l'ordre de ton terminal : jamais un fichier posé à côté de `Cosmos.exe`.
- Ton agent recopie deux chemins dans ses commandes : celui de `Cosmos.exe` et celui du dossier choisi. Avec un `$`, un accent grave, un guillemet, une apostrophe courbe ou un signe invisible,
  un chemin pourrait y devenir un ordre. La fenêtre le refuse, et dit lequel changer. Elle refuse aussi `%LOCALAPPDATA%\cosmos-open`, où elle range ses propres fichiers.

## Ce qu'elle écrit, et où

| Quoi | Où |
|---|---|
| la copie du dépôt | le dossier que tu choisis ; au départ, `cosmos-open` dans tes Documents |
| une copie arrêtée en route, s'il en reste une | à côté, sous le nom `….incomplet-date-heure` ; tu peux l'effacer |
| le chemin de ce dossier, une ligne de texte | `%LOCALAPPDATA%\cosmos-open\installation.txt` |
| avec AVEC MON AGENT : la marche à suivre, remplacée à chaque fois | `%LOCALAPPDATA%\cosmos-open\installer-avec-agent.md` |
| le journal que ton agent lui demande (`--journal journal.txt`) | `%LOCALAPPDATA%\cosmos-open\journal.txt` |

Rien d'autre : aucun droit d'administrateur, aucun service, aucun port ouvert, rien dans le registre. Elle ne télécharge rien elle-même, c'est git qui copie.
Pour tout retirer : efface la copie, le dossier `%LOCALAPPDATA%\cosmos-open` et `Cosmos.exe`. Ce que ton agent a installé avec ton accord (git, `gh`) se retire à part.

## Windows dit « Windows a protégé votre ordinateur »

Le programme n'est pas signé. Ne le prends que sur `https://github.com/armineba/cosmos-open`, jamais dans une archive. Range `Cosmos.exe` seul, dans un dossier où il n'y a rien d'autre :
un fichier posé à côté (`Cosmos.exe.config`) peut faire tourner un autre programme avant lui, même si son empreinte est la bonne.

Tu peux aussi le refaire toi-même (ci-dessous), ou t'en passer :

```
git clone --branch registre https://github.com/armineba/cosmos-open
```

puis double-clique sur `Cosmos.cmd`.

## Le refaire et comparer

Le compilateur est déjà dans Windows. Dans ce dossier :

```
construire.cmd C:\ailleurs\Cosmos.exe
fc /b C:\ailleurs\Cosmos.exe C:\telecharge\Cosmos.exe
```

Le dossier `C:\ailleurs` doit exister, hors de ta copie du dépôt ; le second fichier est celui que tu as téléchargé. Garde le nom `Cosmos.exe`, il est écrit dedans.
L'empreinte SHA-256 du fichier publié est écrite sur sa page, dans les publications du dépôt.
Deux compilations du même code diffèrent de 20 octets au plus : 4 pour la date, vers le début (`00000088`), et 16 qui se suivent, un numéro tiré au hasard par le compilateur.
Une autre version de Windows peut avoir un compilateur un peu différent ; nous n'avons comparé que sur une seule machine.

| Fichier | |
|---|---|
| `Cosmos.cs` | tout le programme |
| `Cosmos.manifest` | « pas de droits d'administrateur », et une fenêtre nette sur les écrans à forte densité |
| `../lanceur/cosmos.ico` | l'icône, celle du lanceur |
| `../../INSTALLER.md` | la marche à suivre pour ton agent ; elle est copiée dans le programme à la compilation |
| `construire.cmd` | la compilation |

## Sans la fenêtre

```
Cosmos.exe --sans-fenetre --dossier CHEMIN [--adresse URL [--accepter-adresse]] [--sans-lancer] [--journal FICHIER.txt]
Cosmos.exe --sans-fenetre --avec-agent --dossier CHEMIN [--sans-lancer] [--journal FICHIER.txt]
```

`--sans-lancer` fait tout sauf ouvrir `Cosmos.cmd`. `--avec-agent` fait comme le bouton AVEC MON AGENT ; avec `--sans-lancer`, l'agent est quand même essayé avec `--version`,
le fichier est écrit, le journal dit quel agent serait ouvert, et rien ne s'ouvre.
`--accepter-adresse` est nécessaire si l'adresse n'est pas l'officielle. `--langue fr` ou `en` force la langue.
`--journal` n'accepte qu'un fichier `.txt`, dans un dossier où tu peux écrire : sinon, code 2, et rien n'est fait.
Code de sortie : 0 bon, 2 options, 3 adresse refusée, 4 dossier refusé, 5 git manque, 6 copie ratée, 7 ce dépôt n'est pas Cosmos, 8 `Cosmos.cmd` ne s'ouvre pas, 9 arrêté en route,
10 aucun agent trouvé, ou aucun ne répond, 11 marche à suivre impossible à écrire, 12 l'agent ne s'ouvre pas, 13 `Cosmos.exe` est à ranger ailleurs (son chemin a un signe refusé).

## In English

A small Windows window that does the first start for you: it asks git to copy the repository into a folder you choose, then opens `Cosmos.cmd`. After that, it finds the folder again and
opens it. It needs git, installs nothing by itself, and never asks for administrator rights.

**WITH MY AGENT** is the easy way: the window looks for Claude Code, then Codex, in the folders of your PATH, and first checks that it answers `--version`. It writes the instructions
([`INSTALLER.md`](../../INSTALLER.md)) to a file, and opens your agent on it in a new terminal. Your agent asks before each installation: answer it there,
and keep this window open. When the copy is ready, **OPEN COSMOS** lights up. **CANCEL** goes back to the start,
without closing your agent. Your agent never starts Cosmos itself: Cosmos would receive the
variables of its session, and pass them on to an agent that reads pages written by strangers. Only the official address is allowed, and no option that removes your agent's approval prompts is ever used.
A path that contains `$`, a backtick, a quotation mark, a curly apostrophe or an invisible character is refused, because your agent's terminal could read it as a command.

It writes these things only: that folder (plus a `….incomplete-date-time` folder next to it if a copy was cut short) and, in `%LOCALAPPDATA%\cosmos-open`, one line of text (`installation.txt`), the
instructions for your agent (`installer-avec-agent.md`) and the log your agent asks for (`journal.txt`). It is not signed, so Windows will warn you: only get it from
`https://github.com/armineba/cosmos-open`, never from an archive, and keep `Cosmos.exe` alone in its own folder: a file placed next to it
(`Cosmos.exe.config`) can run something else first. You can also rebuild it with `construire.cmd`, using the compiler that comes with Windows. Two builds of the same code differ by at most 20 bytes: the date, and a random number.

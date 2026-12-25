# Cosmos.exe

Une petite fenêtre Windows qui fait le premier démarrage à ta place. *[English below](#in-english)*

**La première fois**, elle demande à [git](https://git-scm.com) de copier `https://github.com/armineba/cosmos-open` (branche `registre`) dans le dossier que tu choisis,
puis elle ouvre `Cosmos.cmd`, qui te demande ton accord avant de prendre Python. **Ensuite**, elle retrouve ce dossier et ouvre `Cosmos.cmd`.

Il faut git. S'il manque, elle le dit et ouvre sa page officielle dans ton navigateur : elle n'installe rien toute seule.

## Ce qu'elle écrit, et où

| Quoi | Où |
|---|---|
| la copie du dépôt | le dossier que tu choisis ; au départ, `cosmos-open` dans tes Documents |
| une copie arrêtée en route, s'il en reste une | à côté, sous le nom `….incomplet-date-heure` ; tu peux l'effacer |
| le chemin de ce dossier, une ligne de texte | `%LOCALAPPDATA%\cosmos-open\installation.txt` |

Rien d'autre : aucun droit d'administrateur, aucun service, aucun port ouvert, rien dans le registre. Elle ne télécharge rien elle-même, c'est git qui copie.
Pour tout retirer : efface ces deux choses, et `Cosmos.exe`.

## Windows dit « Windows a protégé votre ordinateur »

Le programme n'est pas signé. Ne le prends que sur `https://github.com/armineba/cosmos-open`. Tu peux le refaire toi-même (ci-dessous), ou t'en passer :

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
| `construire.cmd` | la compilation |

## Sans la fenêtre

```
Cosmos.exe --sans-fenetre --dossier CHEMIN [--adresse URL [--accepter-adresse]] [--sans-lancer] [--journal FICHIER]
```

`--sans-lancer` fait tout sauf ouvrir `Cosmos.cmd`. `--accepter-adresse` est nécessaire si l'adresse n'est pas l'officielle. `--langue fr` ou `en` force la langue.
Code de sortie : 0 bon, 2 options, 3 adresse refusée, 4 dossier refusé, 5 git manque, 6 copie ratée, 7 ce dépôt n'est pas Cosmos, 8 `Cosmos.cmd` ne s'ouvre pas, 9 arrêté en route.

## In English

A small Windows window that does the first start for you: it asks git to copy the repository into a folder you choose, then opens `Cosmos.cmd`. After that, it finds the folder again and
opens it. It needs git, installs nothing by itself, and never asks for administrator rights. It writes two things only: that folder (plus a `….incomplete-date-time` folder next to it if a copy was cut short), and
one line of text in `%LOCALAPPDATA%\cosmos-open\installation.txt`. It is not signed, so Windows will warn you: only get it from `https://github.com/armineba/cosmos-open`, or rebuild it with
`construire.cmd`, using the compiler that comes with Windows. Two builds of the same code differ by at most 20 bytes: the date, and a random number.

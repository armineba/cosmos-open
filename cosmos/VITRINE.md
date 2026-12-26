# Voir le cosmos

Une carte de la recherche mondiale en 3D, dans tous les domaines. Au centre, par défaut : l'énergie, la finance et les maths. C'est un point de
départ, pas le sujet de la carte. Plus un point est loin du centre, moins il en parle. Deux points voisins parlent de choses voisines.

**Cette page montre les grands domaines de la recherche et les sujets vérifiés du wiki, pas les 312 millions de publications.**
Elles s'interrogent avec d'autres commandes : [PORTABLE.md](PORTABLE.md).

*English summary at the end.*

## Ouvrir la carte

Il faut Python 3.9 ou plus et un navigateur récent. Rien à installer. Depuis la racine du dépôt :

```
python cosmos/serveur.py --ouvrir
```

Sous Linux et macOS, la commande est souvent `python3`. La page s'ouvre seule ; sinon, ouvre l'adresse affichée. Ctrl+C pour
arrêter.

La page montre :

- les 26 grands domaines de la recherche, à leur distance de ce centre. Ce sont des repères, pas des sujets ;
- les sujets vérifiés du [wiki](../wiki/README.md), chacun avec son trait, sa fiche et sa page. Les mêmes sont en texte dans
  [wiki/INDEX.md](../wiki/INDEX.md).

**Au 25/12/2026, aucun sujet n'est vérifié : la carte n'a donc aucun trait.** La page le dit et donne le nombre de pistes en attente.

Ce qui manque : le nuage des publications, les noms des régions, la recherche et le choix d'un autre centre.

Le curseur du bas, « Distances », rapproche ou écarte ce qui est loin du centre. Les nombres sur les cercles sont ces distances : 0 au
centre, 1 au plus loin.

**Peut-on avoir les publications ?** Pour les interroger, oui : [PORTABLE.md](PORTABLE.md). Pour les voir ici, pas encore : l'édition légère décrite plus bas n'est
pas distribuée.

**Options.** `python cosmos/serveur.py --help` les montre toutes : un nombre pour changer de port, et `--reseau`. Sans cette dernière, la
page n'est lisible que depuis ta machine. `--reseau` l'ouvre à **tous les appareils de ton réseau**, pas seulement à ton téléphone : tu
n'en as jamais besoin. Si les données de la carte sont dans un autre dossier que `brut/_cosmos/`, donne son chemin dans la variable d'environnement `COSMOS_TUILES` (c'est le dossier qui contient `carte.json`).

## Les sujets du wiki

La liste de droite montre les **sujets** du wiki, et rien d'autre. Un sujet y entre quand deux agents l'ont cherché en ligne, chacun de son
côté, dont un pour un compte de confiance, qu'un troisième a relu leurs dossiers et qu'un quatrième a cherché à le démentir, sans rien trouver
d'identique. Un sujet suspendu, parce qu'un contrôle le dit déjà fait ou trop proche d'une publication, n'y est plus. Quand il n'y en a
aucun, la page le dit : « Aucun sujet vérifié pour l'instant ». Elle donne alors seulement le nombre de questions qui attendent dans
l'[atelier](../atelier/README.md) et de celles qui sont déjà faites, sans les montrer.

**Ce que vaut cette vérification.** Elle peut laisser passer une idée déjà faite. La page dit ce qu'on en sait, avec les mots du wiki : le
dernier compte et ses réserves, ou qu'il n'a pas encore été mesuré. C'est aussi en tête de [wiki/INDEX.md](../wiki/INDEX.md).

Chaque trait en pointillé est un sujet. Il relie un domaine où la réponse servirait (A) et un sujet venu d'ailleurs (B), que les
publications ne relient pas. Clique sur un trait ou sur un titre pour lire la question, puis sa page. Les traits pleins montrent les
sujets qui relient déjà A et B, chacun de son côté.

La fiche dit ce qui a été cherché et quand, avec les mots du wiki. S'il existe des travaux proches, elle le dit et montre le plus proche. Un
contrôle contesté par d'autres agents reste visible, et c'est écrit à côté. Personne ne peut prouver qu'une idée est nouvelle ; la page dit
seulement qu'on a cherché.

La liste se range en six groupes : à résoudre ; déjà essayés, pas tranchés ; réponse proposée, rien de rejoué ; réponse proposée, programme
rejoué une fois ; tient, fond pas relu ; ne tient pas, fond pas relu.
« Rien de rejoué » : personne n'a relancé de programme, la réponse n'est qu'un texte. « Fond pas relu » : une machine a relancé le programme, un
autre agent dit trouver pareil, mais personne n'a dit que ce calcul répond à la question. Dans tous ces cas, le sujet reste ouvert.

L'adresse de la page garde la question ouverte (`#prob=prob-…`) : tu peux l'envoyer telle quelle.

**La place d'un sujet est parfois approchée, et la fiche le dit.** Un sujet est mis au milieu de ses publications. Si elles sont
éparpillées, ce milieu ne veut pas dire grand-chose. Si le sujet est une phrase que la carte ne connaît pas (« electricity price
spikes at record residual load »), il est mis à la place des mots connus qu'il contient (« electricity price spikes »). Si elle
n'en connaît aucun, le sujet est dans la liste, sans trait.

Un sujet que le wiki vient d'admettre apparaît tout de suite dans la liste. Son trait vient plus tard : ses sujets doivent être placés sur
une machine qui a les données complètes, par `python cosmos/vitrine.py lieux`, qui met à jour `cosmos/lieux.json`. La même
commande avec `--retard` dit s'il en manque.

## Ce que montre l'édition légère (pour qui l'a)

Un extrait, et la page le dit en haut à gauche. Dans chaque petit coin de la carte, on garde quelques publications tirées au
hasard, et chacune brille pour toutes celles qu'elle représente. Les formes, les couleurs et les nombres affichés sont donc
ceux de la carte complète. Ce qui manque, ce sont les points un par un : une publication précise n'y est sans doute pas.

| Taille | Points | Ce qu'on voit |
|---|---|---|
| 43 Mo | 363 000 | La forme d'ensemble, les familles, les noms. De près, des taches floues. |
| 93 Mo | 939 000 | Pareil, plus fin. De près, encore flou dans les zones denses. |
| 284 Mo | 3,2 millions | Près du centre, les amas se dessinent. Ailleurs, de près, encore des taches. |
| 904 Mo | 10,6 millions | Dans les vues comparées, presque comme la carte complète. |

On ne peut pas y taper une phrase libre : cela demande le moteur. On peut chercher un thème, une région ou un sujet, et le
mettre au centre.

## Donner l'édition légère en simples fichiers (pour qui l'a)

Ces commandes partent de l'édition légère. Sans elle, elles s'arrêtent et le disent.

```
python cosmos/vitrine.py site DOSSIER --paliers 2
```

`--paliers` va de 1 (43 Mo) à 4 (904 Mo). Le dossier contient la page et ses données : n'importe quel hébergement de fichiers
convient, sans réglage. Aucun fichier ne dépasse 14 Mo. Les sujets vérifiés y sont, tels qu'ils étaient ce jour-là. Pour l'essayer : `python -m http.server`, lancé dans ce dossier.
Ouvrir `index.html` par un double-clic ne marche pas : les navigateurs l'interdisent, et la page l'explique.

Pour donner seulement les données, à quelqu'un qui a le dépôt : `python cosmos/vitrine.py archive FICHIER.zip` écrit l'archive
de 43 Mo et affiche son empreinte. Qui la reçoit la range avec `python cosmos/vitrine.py installer FICHIER.zip EMPREINTE` : un fichier
abîmé, ou un autre que le bon, est refusé.

## Et la carte complète ?

Elle pèse 46 Go et n'est pas distribuée non plus. Pour l'afficher, il faut ces 46 Go dans `brut/_cosmos/tuiles/` et la même
commande : elle est choisie toute seule quand elle est là. Elle a été regardée sur une carte graphique de 8 Go. La refaire
depuis zéro demande bien plus : toute la collecte, une carte graphique et de longues heures de calcul.

## Vérifier

- `node cosmos/verifier.js probleme telephone --logiciel` ouvre la page dans un navigateur sans fenêtre et prend des images, dans
  `cosmos/apercus/`. Il faut Node 22 ou plus, et Chrome, Chromium ou Edge. S'il n'est pas trouvé, donne son chemin dans la variable
  `CHROME`. Sans nom de vue, il les prend toutes. Sans les publications, celles qui en ont besoin sont sautées, et il le dit.
- `python cosmos/vitrine.py verifier` compare l'édition légère à la carte complète, point par point (il faut les deux).
- `python -m pytest -q cosmos/tests/test_vitrine.py cosmos/tests/test_page.py` (il faut pytest et numpy ; sans pyarrow,
  deux essais sont sautés, et c'est dit).

## In English

`python cosmos/serveur.py --ouvrir` opens the map in your browser (Python 3.9+, nothing to install). The map covers every field of research; energy, finance and maths
are only its default centre, a starting point. This page does not show the 312 million
publications behind the map; other commands query them ([PORTABLE.md](PORTABLE.md), in French). A fresh clone shows the 26 broad
fields of research as landmarks, and the verified subjects of the [wiki](../wiki/README.md). A subject is listed only after two agents
searched online, each on their own, a third one reviewed their work, and a fourth one tried to refute it, without finding anything identical.
This check can miss an idea that already exists; the page says how often, when it has been measured. Each subject is a link that publications have not made between
a field where the answer would help (A) and a topic from elsewhere (B). As of 25 December 2026, no subject has passed these steps, so the map has no line yet.

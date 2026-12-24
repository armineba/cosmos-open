# Le format d'une édition du cosmos (version 2)

Ce qu'il faut savoir pour écrire un lecteur dans un autre langage. Le lecteur de référence est `portable.py`.

**Figé le 23/12/2026.** Tout changement qui empêcherait un lecteur de la version 2 de lire une édition changera le numéro de la première ligne de la racine.
La première édition construite avec les vraies données est `cosmos-2026-12`.

**Règles communes.** Tous les entiers sont sans signe et petit-boutistes. Une **empreinte** = les 16 premiers octets de SHA-256. Un octet
rendu vient toujours d'un morceau entier dont l'empreinte a été comparée ; sinon : panne, pas de réponse.

## 1. La racine : `racine.txt` (fichier numéro 0)

Texte UTF-8, une chose par ligne, champs séparés par une espace, chaque ligne finie par `\n` (jamais `\r\n`). **Son empreinte est celle de
l'édition** : elle couvre les pages, qui couvrent les blocs. Une ligne inconnue ou mal formée : l'édition est refusée.
Un nom d'édition ou de fichier que Windows réserve à un périphérique (`con`, `nul`, `aux`, `prn`, `com0` à `com9`, `lpt0` à `lpt9`, seul ou suivi d'un point) aussi.

```
cosmos-edition 2
nom NOM
lot NOM                              ce qui suit, jusqu'au prochain « lot », lui appartient
valeur NOM ENTIER                    notions, themes, publications, voisins_forts…
fichier NUMÉRO NOM OCTETS SHA-256    numéros 1, 2, 3… ; le premier fichier d'un lot est sa table des blocs
table NOM BASE NOMBRE PAR_BLOC BLOCS PAGE DÉBUT CHAMP…
page EMPREINTE                       32 signes hexadécimaux ; numérotées à partir de 0 dans tout le fichier
```

**Tout ce qui fait refuser une racine**, en plus d'une ligne inconnue (deux lecteurs doivent refuser les mêmes éditions) :

- un entier écrit autrement qu'en chiffres : seulement `0`, ou sans zéro devant, 18 chiffres au plus (donc ni `+1`, ni `1_0`, ni `007`) ;
- un nom mal formé : édition, `a-z`, `0-9` et `-`, pas de `-` en tête, 40 signes au plus ; fichier, `a-z`, `0-9` et `_`, 40 au plus, puis `.bin` ; table, les mêmes
  signes, 40 au plus ; valeur, des majuscules en plus ; lot, `a-z` et `_`, 20 au plus. Une empreinte s'écrit en minuscules ;
- deux lignes `nom`, ou un même nom deux fois : lot, valeur, fichier, table, champ d'une même table ; plus de 100 lots ;
- pas de ligne `nom`, pas de lot `socle`, un numéro de fichier qui ne suit pas le précédent, une ligne `fichier` ou `table` avant le premier `lot` ;
- une BASE autre que 0 ou 1 ; un type ou une façon de ranger inconnus ; `ecarts` ou `liste` sur un `texte` ;
- `PAR_BLOC` à 0 ; un `BLOCS` qui ne tombe pas juste ; des pages au-delà de la dernière ;
- une table à champ `liste` dont `PAR_BLOC` dépasse 65 536 (la place d'une ligne tient en u16) ; des blocs qui pourraient dépasser 32 000 000 octets (§ 3).

`NOMBRE` : lignes de la table ; `PAR_BLOC` : lignes par bloc ; `BLOCS` = NOMBRE / PAR_BLOC, arrondi au-dessus ; `PAGE` : numéro de sa
première page ; `DÉBUT` : octet où cette page commence dans la table des blocs du lot ; `BASE` : 1 si la table est toujours sur la machine, 0 sinon.
`CHAMP` : `nom:type`, `nom:type:ecarts` ou `nom:type:liste` ; types : `u8`, `u16`, `u32`, `u64`, `texte`. Un nombre signé ou à virgule est
rangé dans le type sans signe de même taille, octet pour octet ; ce que veut dire chaque colonne est en tête de `portable.py`.

Cinq lots, dans cet ordre : `socle` (les liens réels, § 4), `sens`, `mots`, `citations`, `seize_voisins`. L'édition est entière
quand ils y sont tous ; un lecteur qui ne sait répondre que du socle ne lit que lui. Ce qui dépend d'un lot absent se dit (« pas encore dans cette
édition »), jamais par un zéro. Ajouter un lot n'ajoute que des lignes au bout : l'édition d'avant est le début de la nouvelle, coupée juste avant la ligne `lot`.

Une racine bien écrite peut encore décrire une édition fausse : ce que chaque table doit contenir est au § 9.

## 2. La table des blocs : `table_<lot>.bin`

Des pages de 256 blocs ; la dernière page de chaque table peut en avoir moins. La page p d'une table commence à l'octet
`DÉBUT + p × 5132`. Une page de n blocs fait `12 + 20 × n` octets et se compare en entier à l'empreinte `PAGE + p` de la racine :

| Octets | Contenu |
|---|---|
| 0 à 3 | u32 : numéro du fichier où sont ces blocs (le même pour toute la page) |
| 4 à 11 | u64 : octet où commence le premier bloc |
| 4 × n suivants | u32 : taille de chaque bloc, tel qu'il est rangé ; ils se suivent sans trou |
| 16 × n suivants | empreinte de chaque bloc, tel qu'il est rangé (**avant** de décompresser) |

Une page ne désigne qu'un fichier de sa table (`<table>_NN.bin`), et ses blocs ne dépassent pas la fin de ce fichier : sinon l'édition est refusée. Qui sert des
octets par la table des blocs (la porte, § 5) ne rend une plage que si des blocs qui se touchent la couvrent en entier.

De loin, `portable.py` demande des plages d'octets (`Range`), en https seulement. Il s'annonce toujours sous le même nom, `edition-portable/1`, et n'envoie rien d'autre que le nom du
fichier et la plage. Un 429 ou un 503 est attendu une fois, 60 secondes au plus ; un morceau dont la liaison se coupe est demandé trois fois en tout ; une demande, renvois compris, qui ne finit pas en 90 secondes, plus
une par 8 000 octets voulus, est abandonnée, et celles parties avec elle aussi. Un refus arrête la demande et se retient d'un programme à l'autre, dans `refus.json`, à côté du dossier de l'édition : `{adresse: {"jusqua": secondes depuis
1970, "texte": …, "fois": refus de suite}}`. Rien n'est redemandé à cette adresse avant cette heure : le temps que le dépôt demande (`Retry-After`), un jour au plus. S'il ne le dit pas : une heure pour un 429 ou un 503, un jour
pour un 401 ou un 403 (où seules des secondes, 1 à 7 chiffres, sont lues). Un 429, un 503, ou un 401 ou 403 qui dit combien, s'il revient une fois ce temps passé et sans
lecture réussie entre les deux : une heure au moins la deuxième fois, un jour la troisième. L'erreur porte la même heure, à part de sa phrase : `{"erreur": …, "jusqua": …}`.
**Un dépôt n'est jamais cru** : un renvoi ne mène ni en `http`, ni vers cette machine ou son réseau local (derrière un relais, c'est le relais qui cherche où mène un nom : seul le nom est jugé ici) ;
son propre nom, une fois relié à une adresse d'internet, n'est plus suivi ailleurs ; ce qu'il écrit n'est pas recopié à l'écran sans être nettoyé ; un bloc n'entre dans le
cache qu'une fois comparé à son empreinte.

## 3. Un bloc, dans `<table>_NN.bin`

La ligne r d'une table est dans le bloc `r / PAR_BLOC`, à la place `r mod PAR_BLOC`. Un bloc est comprimé en DEFLATE nu (RFC 1951, sans
en-tête zlib ni gzip). Décomprimé, il contient ses champs l'un après l'autre, dans l'ordre de la ligne `table`, sans rien entre eux :

- **un champ d'entiers** de k lignes et de o octets : les k octets de poids faible, puis les k suivants… (o plans de k octets) ;
- **`ecarts`** : le premier entier tel quel, puis chaque écart au précédent, modulo 2 puissance (8 × o). La somme repart à chaque bloc ;
- **`liste`** : un u32, le nombre m de valeurs différentes du bloc ; ces m valeurs, croissantes, rangées comme un champ `ecarts` ; puis un champ
  u16 de k entiers : la place de chaque ligne dans cette liste, à partir de 0 ;
- **`texte`** : un champ u32 de k entiers (0 : rien ; sinon nombre d'octets + 1), puis les textes bout à bout, en UTF-8. Chaque texte est
  de l'UTF-8 juste à lui seul (un signe coupé entre deux textes ne l'est pas) : sinon l'édition est refusée, rien n'est remplacé.

Tout doit tomber juste : un octet en trop ou en moins est une panne.

Une édition peut venir d'un inconnu : on ne décompresse jamais sans borne. Une ligne de bloc fait au plus la somme des octets de ses champs, plus 2 par
champ `liste` ; une racine où `PAR_BLOC` fois cette somme dépasse 32 000 000 est refusée. Un bloc de k lignes, une fois décomprimé, fait au plus
k fois cette somme, plus 4 octets par champ, plus 32 000 000 octets s'il a un champ `texte` : au-delà, le lecteur s'arrête et refuse.

Trois blocs pour essayer un lecteur (en hexadécimal) :

| Champs | Lignes | Bloc rangé | Empreinte |
|---|---|---|---|
| `voisin:u32:ecarts n:u16` | (5, 1) (260, 2) (70000, 515) | `63fd9fc3c020c0c0c0c800c44ccc0c0c4c00` | `80e705f3967222739fc9b641bfea3e70` |
| `notion:u32:liste` | (70000) (5) (70000) (260) | `6366606060fd9fc3c020c0c0c0086433313081280600` | `7a2db3262bf88977891d8094117462cb` |
| `titre:texte` | « été », rien, texte vide | `636360648081c32b4b0eaf0400` | `9324c3e4e3873d0070a755bebd4d9d34` |

Le premier, décomprimé : `05 ff 6c  00 00 10  00 00 01  00 00 00  01 02 03  00 00 02`. Le deuxième :
`03 00 00 00  05 ff 6c  00 00 10  00 00 01  00 00 00  02 00 02 01  00 00 00 00`.

## 4. Trouver les lignes d'une notion

Une notion est un numéro : les thèmes d'abord, puis les mots-clés. Une publication est un rang. Dans `listes`, `liens`, `dates`, `forts` et
`forts_AAAA`, les lignes de la notion 0 viennent d'abord, puis celles de la notion 1… Leur nombre par notion est dans `notions_nombres` (table
de la base) : colonnes `n`, `liens`, `deg`, `forts` et `fortsAAAA`. La première ligne de la notion x est la somme de cette colonne pour les
notions 0 à x − 1.

Pour ne pas tout additionner : `notions_sommes` (base) a une ligne par bloc de `notions_nombres`, et les mêmes colonnes que ci-dessus. Sa ligne b donne la somme de
chaque colonne pour les notions 0 à b × PAR_BLOC − 1. Il reste à lire un seul bloc de `notions_nombres`. Une édition peut ne pas avoir cette table ; quand elle
l'a, `portable.py` compare les deux à l'ouverture et refuse l'édition si elles ne disent pas la même chose. Un lecteur qui ne lit qu'un bloc contrôle au moins
celui-là : ligne b + somme du bloc = ligne b + 1 ; ligne 0 = 0 ; après le dernier bloc, le nombre de lignes de la table comptée.

Exemple, « A et B ont-ils une publication commune ? » : prendre celui des deux qui a le moins de `liens` (à égalité, A), lire ses lignes de
`liens` (`voisin` y est croissant), y chercher l'autre. S'il y est : `n` publications communes. S'il n'y est pas : **aucune**, c'est sûr.
La demande `lien`, elle, donne aussi les années et des exemples : elle croise les deux `listes` (les publications de A et celles de B), puis lit `numeros` et
`titres` pour les exemples. La liste de ses lectures n'est donc pas celle de cet exemple.

**D'une publication.** Son numéro W donne son rang en deux lectures : `premiers_numeros` (base) dit quel bloc de `par_numero` le porterait ; ce bloc dit
dans quel bloc de `numeros` il est (`bloc`) ; sa place dans ce bloc finit le rang. Un numéro absent de `par_numero` n'est pas dans le cosmos. Les tables
`X_debuts` ont une ligne par rang, et une de plus à la fin : les lignes de la publication r dans `X` vont de `debuts[r]` à `debuts[r + 1]` − 1. Ainsi
se lisent ses notions (`etiquettes`), ce qu'elle cite (`cite`) et qui la cite (`citee`), en rangs croissants pour les deux dernières. Un couple qui cite
est dans les deux tables : on le lit du côté le plus court.

**Ses seize plus proches par le sens** : les lignes 16r à 16r + 15 de `proches`. Le premier voisin est `ecart` + r, modulo 2^32 ; chacun des autres,
le précédent plus son `ecart`. Ils viennent par rang croissant, pas par ressemblance : elle se recalcule avec les codes. Dans `sujets_proches` et
`moissons_proches`, le premier est `ecart` tel quel. Ces voisins sont toujours des publications : il n'en manque aucun. Mais `moissons_proches` n'a de lignes que
pour les fiches de l'édition, et une recherche dans les fiches ne rend qu'elles : celles dont la source n'est pas admise manquent (§ 9), sans être absentes du cosmos.

## 5. Les trois entrées de la porte

`lire(fichier, début, longueur)` rend des octets ; `taille(fichier)` ; `prevoir([(fichier, début, longueur)…])` annonce des lectures et ne
change aucune réponse. Deux fautes, jamais confondues : **lecture impossible** (panne : le programme est arrêté, sans réponse ni preuve) et
**demande fausse** (fichier inconnu, hors bornes, plus de 64 000 000 octets d'un coup : la même partout).

## 6. La liste des lectures d'une preuve

Chaque bloc lu pendant la demande, une seule fois, même s'il était déjà en mémoire. **Ni la base (tables où `BASE` vaut 1), ni les tables des
blocs n'y sont** : deux lecteurs qui cherchent un bloc autrement donnent la même liste. Un bloc y entre entier dès qu'un de ses octets sert ;
une lecture annoncée mais jamais faite n'y entre pas.

Une ligne par bloc, en ASCII, finie par `\n`, triées par numéro de fichier puis par début (des nombres, pas des textes) :

```
NOM_DU_FICHIER DÉBUT LONGUEUR EMPREINTE
```

La preuve porte le nombre de blocs, la somme de leurs longueurs et l'empreinte de cette liste. Une liste vide a pour empreinte celle de zéro
octet : `e3b0c44298fc1c149afbf4c8996fb924`.

## 7. La preuve

Chaque réponse sur une édition porte `preuve`, un objet JSON :

| Champ | Contenu |
|---|---|
| `edition` | l'empreinte de `racine.txt` (ou d'une édition d'avant : son début, voir § 1) |
| `demande` | une liste de mots (`["lien", "a", "b"]`, comme après `liens_reels.py`), ou un objet (`{"commande": "chercher", …}`, comme le service de `moteur.py`) |
| `reponse` | l'empreinte de la réponse, sans `preuve` ni `durees`, écrite comme ci-dessous |
| `vecteurs` | pour un objet seulement : ce que le modèle de langue a tiré des textes (ci-dessous) |
| `lectures` | `nombre`, `octets`, `liste` (§ 6) |

**Comment la réponse s'écrit avant d'être comparée.** En JSON et en UTF-8, sur une ligne, sans espace autour de `,` et `:`. À tous les niveaux, les champs sont
triés par leur nom, comparé octet par octet ; les listes gardent leur ordre. Dans un texte, seuls `"`, `\` et les signes de contrôle s'échappent (`\n`, `\r`, `\t`,
`\b`, `\f`, sinon `\u00` et deux chiffres) ; les accents restent tels quels. Un nombre à virgule est un flottant de 64 bits, écrit avec le moins de chiffres qui le
redonnent exactement : `1.13`, `450.0` (toujours une décimale) ; sous 0,0001 et à partir de 10^16, avec un exposant signé d'au moins deux chiffres. Avant cela, il a
été arrondi à quelques décimales (combien : `liens_reels.py` et `moteur.py` le disent champ par champ, par `round`). L'arrondi part de la valeur exacte du
flottant, pas de son écriture courte ; juste au milieu, il va vers le chiffre pair : 0,125 à deux décimales donne `0.12`, et 1,005, qui vaut un peu moins, donne `1.0`. Exemple :

```
{"a":{"B":"a\"b\n","b":true,"é":null},"z":[1.13,1e-05,450.0,1e+16]}
911e5248d10e9a727fc302b2721ac76a
```

**« Avec ces nombres, voici la liste. »** Passer d'un texte à des nombres demande un modèle de langue, dont les dernières décimales changent d'une
machine à l'autre. Un juge qui repartirait du texte n'aurait pas toujours la même liste. La preuve déclare donc ces nombres, et le juge repart d'eux. `vecteurs` est une liste de `[sorte, texte, nombres]` ; `nombres` : des flottants
de 32 bits petit-boutistes, en base64. Trois sortes : `adaptee` (deux fois 48 nombres : pour les publications, puis pour les autres couches),
`grand` (48), `place` (8 : où le texte tombe sur la carte : distance au centre, direction x, y, z, constellation, trois thèmes). Un texte coûte donc 512
signes dans la preuve, 256 de plus s'il faut `grand`, 44 de plus s'il faut `place`. Sans l'option `--preuve FICHIER`, la réponse ne donne que leur
nombre et leur empreinte, pour rester courte ; elle ne se rejoue alors que si ce nombre est 0. **Un juge contrôle la recherche, pas que ces nombres soient ceux du texte** : `rejouer` le redit dans
`pas_controle`.

**Tout le reste se recalcule pareil partout** : les ressemblances se font avec des sommes en 64 bits arrondies à 32, les égalités se départagent par le plus
petit numéro, et rien de ce qui est lu ne dépend de la mémoire ni du nombre de fils de la machine.

**Rejouer** : `python cosmos/portable.py rejouer FICHIER [--secondes 300]` écrit une ligne JSON. `verdict` : `identique` (code de sortie 0), `différente` (1),
`impossible` (2). Dans ce dernier cas `cause` dit laquelle des deux : `absente`, cette machine n'a pas de quoi rejouer (édition pas installée, bloc
illisible, réseau, trop à lire, temps dépassé) ; `refusée`, la preuve elle-même est en faute. Une preuve peut venir d'un inconnu : elle ne donne ni adresse
ni chemin, l'édition se trouve par son empreinte, et seules passent les demandes de lecture d'une liste fermée (`PERMIS` dans `portable.py` pour
`liens_reels.py`, `valider` dans `moteur.py`). De loin, `COSMOS_LECTURE_MAX_MO` (300) borne ce qu'une demande télécharge.

Une panne ne donne ni réponse ni preuve. `etat` et `chercher --relire` n'ont pas de preuve : le premier décrit la machine, le second fait trier les
titres par le modèle.

## 8. Ce qui demande le modèle de langue (2,3 Go de plus sur la machine)

| Sans modèle | Avec |
|---|---|
| tout `liens_reels.py` : `lien`, `absents`, `voisins`, `chaine`, `trouver`, `cite`, `citee`, `flux`, `absents_cit` | |
| `moteur.py` : `titre`, `voisins`, `point`, `groupe`, `region` par cellule ou direction, `chemin` et `mesurer` entre numéros (W, S, M, G) | `moteur.py` dès qu'un texte est donné : `chercher`, `situer`, `mesurer`, `ponts`, `chemin`, `region "texte"`, `centre "texte"` |
| SONDE : `kw`, `co`, `lack`, `link`, `chain`, `docs`, `title`, `nb`, `pt`, `find` et `rank` à partir d'un numéro | SONDE : `find "texte"`, `rank "texte"`, `words` (il note aussi le sens), `gap`, `pos "texte"`, `ctr "texte"`, `meas` et `path` avec un texte |

Le modèle est intfloat/multilingual-e5-large, version `3d7cfbdacd47fdda877c5cd8a79fbcc4f2a574f3`, prise à part chez son auteur (huggingface.co) par
`python cosmos/portable.py modele`, qui contrôle l'empreinte de ses six fichiers ; l'édition ne le contient pas, et aucune demande ne le télécharge d'elle-même. Licence déclarée : MIT (page du modèle, lue le
23/12/2026) ; licence du modèle de départ non vérifiée.

## 9. Ce que chaque table contient, et ce qui fait refuser une édition

Une empreinte juste dit qu'un bloc est celui de l'édition. Elle ne dit pas que l'édition est honnête : quelqu'un peut en fabriquer une fausse et la sceller comme
une vraie. Voici donc la forme de chaque table, une par ligne : `LOT TABLE LIGNES CHAMP…`. Ce texte est aussi `FORME` dans `portable.py`, mot pour mot.

```
socle notions notions nom:texte
socle notions_nombres notions n:u32 an1:u8 deg:u32 liens:u32 forts:u32 dominant:u16>themes? nAAAA:u32 degAAAA:u32 fortsAAAA:u32
socle notions_sommes? notions_nombres/ n:u64 deg:u64 liens:u64 forts:u64 fortsAAAA:u64
socle themes themes cle:texte nom:texte sous_champ:texte champ:texte domaine:texte
socle mots_rares - mot:texte n:u32
socle ordres - date:u16 notion:u32>notions place:u8
socle publications publications annee:u16 cites:u32
socle numeros publications numero:u64
socle titres publications titre:texte
socle par_numero publications numero:u64< bloc:u32>numeros/
socle premiers_numeros par_numero/ numero:u64<
socle listes =n rang:u32>publications^
socle liens =liens voisin:u32>notions^ n:u32+ an1:u8
socle dates =deg cAAAA:u32 sans:u32
socle forts =forts voisin:u32>notions^ n:u32+
socle forts_AAAA =fortsAAAA voisin:u32>notions^ n:u32+
socle etiquettes - notion:u32>notions
socle etiquettes_debuts publications+1 debut:u64>>etiquettes
sens axes axes prevision:u32
sens groupes - n:u32 nq:u32 d:u16 theme:u16>noms part:u8 an1:u8 an2:u8 an3:u8 cat[8]:u32 cat_q[8]:u32
sens groupes_centres axes*#groupes axe:u16
sens groupes_vecteurs axes*#groupes axe:u32
sens groupes_voisins groupes_proches*#groupes voisin:u32>groupes ressemblance:u16 liens:u32
sens groupes_representants 5*#groupes rang:u32>publications?
sens groupes_directions? 3*#groupes axe:u16
sens reperes publications d:u16 cat:u8>8 richesse:u8 type:u8 theme:u16>noms exemplaires:u32
sens directions 3*publications axe:u16
sens codes axes*publications axe:u8
sens cellules_autres - rang:u32>publications< cellule:u32
sens zone - d:u16<= rang:u32>publications
sens zone_codes axes*#zone axe:u8
sens echantillon - d:u16 an:u8 cat:u8>8 cites:u8
sens echantillon_directions? 3*#echantillon axe:u16
sens echantillon_rangs? #echantillon rang:u32>publications
sens annees 256 n:u32
sens mots_comptes - n:u32
sens eleve_mots - valeur:u32
sens pieces - nom:texte date:texte empreinte:texte octets:u32
sens pieces_octets - octet:u8
sens sujets? - d:u16 cat:u8>8 an:u8 theme:u16>noms cites:u8 ex:u16
sens sujets_codes?sujets axes*#sujets axe:u8
sens sujets_directions?sujets 3*#sujets axe:u16
sens sujets_cellules?sujets - rang:u32>sujets< cellule:u32
sens sujets_textes?sujets #sujets titre:texte ref:texte
sens moissons? - d:u16 cat:u8>8 an:u8 theme:u16>noms cites:u8 ex:u16
sens moissons_codes?moissons axes*#moissons axe:u8
sens moissons_directions?moissons 3*#moissons axe:u16
sens moissons_cellules?moissons - rang:u32>moissons< cellule:u32
sens moissons_textes?moissons #moissons titre:texte url:texte type_source:texte
sens sources?moissons - cle:texte admise:u8>2 dedans:u32 dehors:u32 nom:texte licence:texte mention:texte adresse:texte lue:texte phrase:texte raison:texte
sens moissons_origine?moissons #moissons numero:u32< source:u16>sources
mots mots_listes - rang:u32>publications^ nombre:u8
mots mots_debuts - debut:u64>>mots_listes
mots titres_exacts - empreinte:u16^= rang:u32>publications
mots titres_debuts - debut:u32>>titres_exacts
citations cite - rang:u32>publications^
citations cite_debuts publications+1 debut:u64>>cite
citations citee #cite rang:u32>publications^
citations citee_debuts publications+1 debut:u64>>citee
seize_voisins proches K*publications ecart:u32~publications
seize_voisins sujets_proches? K*#sujets ecart:u32~publications
seize_voisins moissons_proches? K*#moissons ecart:u32~publications
```

- **`TABLE?`** : elle peut manquer. `TABLE?X` : seulement si X manque aussi. `AAAA` : une fois pour chaque valeur `NAAAA` de la racine, dans l'ordre où la racine les
  donne. Des champs qui se suivent et portent `AAAA` se répètent ensemble : `n2015 deg2015 forts2015 n2018…`. `cat[8]` : `cat0` à `cat7`.
- **`LIGNES`** : `publications`, `notions`, `themes`, `axes`, `groupes_proches` sont des valeurs de la racine ; `#X`, les lignes de la table X ; `X/`, ses blocs ;
  `K`, les lignes de `proches` divisées par `publications` (seize) ; `=c`, la somme de la colonne `c` de `notions_nombres` ; `-`, libre. Quand c'est un produit
  `a*b`, `PAR_BLOC` est un multiple de `a`. Une table qui a un champ `>>` a deux lignes au moins.
- **`CHAMP`** : le nom, le type, puis ses règles. Les champs d'une table sont ceux-là, dans cet ordre, et aucun autre ; la façon de ranger (`ecarts`, `liste`) est libre.

| Règle | Chaque valeur du champ |
|---|---|
| `>T` | est une ligne de la table T : plus petite que son nombre de lignes |
| `>T?` | de même, ou bien le plus grand nombre du type : aucune |
| `>T/` | est un bloc de la table T |
| `>8`, `>2` | est plus petite que 8, que 2 |
| `>noms` | est une place dans la liste `noms` de themes.json (un des petits fichiers de `pieces`). Qui ne lit pas ce fichier ne contrôle pas cette règle |
| `>>T` | est un début dans T : la première vaut 0, la dernière le nombre de lignes de T, et aucune n'est plus petite que la précédente |
| `~T` | est un écart ; les K rangs qu'on en tire (§ 4) sont des lignes de T |
| `^` | est plus grande que la précédente **de la même liste** : celle d'une notion (`listes`, `liens`, `forts`…), d'une publication (`cite`, `citee`), d'une case de mots (`mots_listes`) |
| `^=` | de même, ou égale : `titres_exacts`, dans un seau |
| `<`, `<=` | est plus grande que la précédente de la table (`<=` : ou égale) |
| `+` | n'est pas nulle |

En plus : la racine donne ces valeurs : `publications`, `notions`, `themes`, `voisins_forts`, `seuil` (lot `socle`), `axes`, `groupes_proches`, `zone`, `graphe`, `mots`, `mot_vide` (lot `sens`) ; `publications`, `notions`, `axes` et
`groupes_proches` ne sont pas nulles, et il n'y a pas plus de thèmes que de notions. Dans `notions_nombres`, une notion dont `deg` ou `forts` n'est pas nul a un `n` qui ne
l'est pas non plus ; de même `degAAAA`, `fortsAAAA` et `nAAAA`. Dans `groupes`, la somme de `n` fait `publications`, et `nq` ne dépasse pas `n`.
Les tables `…directions` portent trois nombres par chose, à relire comme des entiers signés de 16 bits (32767 : 1). `groupes_directions` est la somme des directions des
publications du groupe, ramenée à la longueur 1 ; `echantillon_directions` va ligne à ligne avec `echantillon`. Les deux sont dans la base : de quoi dessiner le ciel sans rien lire d'autre.
`echantillon_rangs`, facultative, dans la base aussi, donne le rang de chaque ligne d'`echantillon` : de quoi en lire le titre, le numéro W et les notions.
Trois champs d'entiers se relisent comme des nombres à virgule : `valeur` d'`eleve_mots` et `axe` de `groupes_vecteurs` (32 bits), `ressemblance` de `groupes_voisins` (16 bits).
Chacun est un nombre, entre −1 000 000 et 1 000 000.
Dans `ordres`, les places d'une notion à une date sont 0, 1, 2… sans trou ni répétition, une par ligne de `forts` (date 0) ou `forts_AAAA`.
`sources` : sa première ligne a la clé `openalex` et compte les publications ; chaque clé n'y est qu'une fois ; une source admise a un `nom`, une `licence`, une `adresse`,
une date `lue` et une `phrase` ; une source qui ne l'est pas a `dedans` à 0. `dedans` est, source par source, le nombre de lignes de `moissons_origine` qui la portent. La racine donne
alors `fiches_dehors` (la somme de `dehors`), `sources_dehors` (combien ne sont pas admises), `openalex_cc0_lue` (la date `lue` d'`openalex`, AAAAMMJJ) et `liste_des_sources`.

**Ce que la racine annonce, contre ce qu'elle a.** Une racine de quelques Ko peut annoncer des milliards de lignes ; un lecteur qui fabrique une liste de cette longueur avant
d'avoir rien comparé remplit la mémoire. Avant toute lecture, donc :

- la table des blocs d'un lot tient dans son fichier (`DÉBUT` + 12 par page + 20 par bloc), et une page ne sert qu'à une table ;
- une table n'annonce pas plus de lignes que ses fichiers n'en peuvent rendre : DEFLATE ne donne jamais plus de 1 032 octets pour un ; une ligne compte pour la somme des tailles de ses
  champs (2 pour un champ `liste`, 4 pour un `texte`) ;
- un fichier présent a la taille que dit la racine ; `voisins_forts` ne dépasse pas 256 et aucune notion n'a plus de `forts` que lui ; dans `pieces`, un .json fait 4 Mo au plus, un .npz
  200 Mo une fois déplié, chacun de ses tableaux a juste la taille qu'il annonce, et liens/etat.json compte autant de groupes et de publications que l'édition.

`mots_comptes` a 2^26 lignes et `mots_debuts` une de plus : la case d'un mot se calcule, elle n'est pas dans l'édition.

Une édition juste ne manque jamais à ces règles. `portable.py` s'arrête aussi au-delà de 600 Mo pour une table lue en entier, et de 3 Go pour une lecture.

**Quand on contrôle.** Un manquement : l'édition est refusée, avec une phrase qui nomme la table (et le champ) ; ni réponse ni preuve.

1. **À l'ouverture**, une fois : la forme du socle d'après la racine ; puis sa base : `notions_nombres` (règles et sommes), son accord avec `notions_sommes`, `ordres`.
   Dans `portable.py`, `Edition` et `Porte` le font par le même code (`controler_base`) : un programme enfermé ne démarre pas sur une édition dont la base ment.
2. **Quand on se sert d'un autre lot** : sa forme, d'après la racine.
3. **À la lecture** : dans chaque bloc lu, toutes ses lignes, pour les règles `>`, `>>`, `~`, `<` et `+` ; dans chaque liste lue, son ordre (`^`) ; entre deux débuts de suite
   pris dans deux blocs, que le second n'est pas plus petit.
4. **`python cosmos/portable.py verifier`** : l'empreinte de chaque fichier, puis tous les blocs de toutes les tables présentes, y compris
   celles qui n'ont aucune règle, et toutes ces règles. C'est lui qui dit
   qu'une édition est saine : une fois par édition, pas à chaque demande.

**Ce que ces contrôles ne font pas.** Au fil des demandes, ils sont partiels par construction : on ne contrôle que ce qu'on lit. Deux lecteurs peuvent lire des blocs
différents ; sur une édition qui ment, l'un peut donc refuser là où l'autre répond sans avoir lu le bloc. Sur une édition saine, ils répondent pareil, toujours.
Et une colonne qui ment sans enfreindre une règle (une année fausse, un voisin remplacé par un autre qui existe, un lien retiré) n'est vue par aucun de ces contrôles, `verifier` compris.
**Seule l'empreinte de l'édition en protège : la comparer à celle que donne une source de confiance** (`installer ADRESSE --empreinte E` ; s'en passer demande `--sans-empreinte`).

Essai du 23/12/2026, sur deux petites éditions fabriquées : une colonne d'entiers faussée à la fois (tout à zéro, tout au plus grand, un sur trois au plus grand, plus 5 000), toutes les
empreintes refaites. Une « réponse changée » n'est pas celle de l'édition saine, et rien ne le dit :

| | Liens réels et citations | Moteur et SONDE |
|---|---|---|
| Éditions faussées (colonnes) | 200 (50) | 492 (123) |
| Demandes | 1 703 | 12 300 |
| Erreurs du programme | 0 | 0 |
| **Réponses changées sans refus** | **102, dans 40 éditions** | **1 222, dans 204 éditions** |
| dont dans une édition que `verifier` refuse | 6, dans 3 éditions | 3, dans 2 éditions |
| `verifier` refuse / accepte | 130 / 70 | 192 / 300 |

Ces cinq éditions-là ont une table de débuts entièrement à zéro : au fil des demandes, une liste y paraît vide ; seul `verifier` le voit. Aucune colonne qui désigne une ligne absente
n'a été acceptée par `verifier`.

**D'où viennent les fiches récoltées.** Une fiche n'est dans l'édition que si sa source est admise. `moissons_origine` dit, pour chaque ligne de `moissons`, son `numero` dans la
carte entière (`M<numero>` partout, dans l'édition aussi) et sa `source`, une ligne de `sources`. `sources` nomme toutes les sources de la récolte, les autres comprises, avec ce qui
est resté dehors et pourquoi : une fiche qui manque à l'édition n'est pas absente du cosmos, et un lecteur le dit quand on lui demande un numéro qu'il n'a pas.
Ces numéros M… sont des rangs dans le fichier des fiches récoltées qui a servi à la construction, refait à chaque reprise de la récolte : ceux de `cosmos-2026-12` sont ceux du fichier du
23/12/2026, et le même M… désigne une autre fiche ailleurs. Entre deux éditions, seuls W… et T…, donnés par OpenAlex, sont sûrs ; pour une fiche, citer son titre et son adresse.

- `python cosmos/portable.py construire NOM --sources LISTE.json` : sans liste, rien ne se construit. La liste est un objet JSON : `forme` (1) ; `openalex` ; `sources`, un objet dont
  les clés sont les noms des fichiers de récolte ; `adresses_ecartees`, des noms de sites dont aucune fiche n'entre, même d'une source admise. Chaque source a `admise` (vrai ou faux), puis, si elle
  l'est, `nom`, `licence`, `adresse` (la page où la licence se lit), `lue` (AAAA-MM-JJ), `phrase` (ses mots, recopiés) et parfois `mention` (ce qu'elle demande d'écrire) ; sinon `nom` et
  `raison`. Un champ inconnu, une clé écrite deux fois, un texte de plus de 1 000 signes ou de plus d'une ligne, une source que la récolte ne connaît pas : la liste entière est
  refusée. Une source récoltée que la liste ne nomme pas reste dehors.
- `liste_des_sources`, dans la racine : les 14 premiers chiffres hexadécimaux de la SHA-256 de cette liste, écrits comme un entier.
- `SOURCES.md`, à côté de la racine : les mêmes choses à lire, une ligne par source. L'empreinte de l'édition ne le couvre pas : il se refait d'après la table (`portable.py sources`, qui
  rend aussi la table, en JSON), et `verifier` signale un fichier absent ou changé.
- `source` est vrai de ce que la récolte a noté ; la licence est ce qu'une personne ou un agent a lu à cette date. Aucun contrôle de ce programme ne la relit.

**Les adresses mail des titres.** La source en contient ; une édition les retire. Dans `titres`, `sujets_textes` et `moissons_textes`, chaque adresse d'un `titre` est
remplacée par « [adresse retirée] » : un nom collé à une arobase (ou à « (at) », ou à son écriture en HTML), puis un nom de domaine qui finit par deux lettres ou par une
terminaison courante (`com`, `org`…), même collé au mot d'après. Une liste de noms entre crochets devant l'arobase, et une arobase entre deux espaces, sont vues aussi. De même une adresse
déguisée (« nom at exemple dot org », « nom[at]exemple[dot]org », « nom(a)exemple.fr ») ou coupée par des espaces (« nom@ exemple. fr », « nom @exemple.org »), quand elle finit par une
terminaison connue. La règle exacte est `ADRESSE` dans `portable.py`. Un nom de compte public (« @marque.id ») n'est pas une adresse : il reste, sauf chez une messagerie (« @gmail.com ») et
derrière un mot tout en minuscules quand sa terminaison n'est ni `id`, ni `co`, ni `me` (dix titres environ perdent ainsi un compte et le mot d'avant). Deux valeurs de la
racine, facultatives, disent combien de titres ont changé : `titres_sans_adresse` (lot `socle`) et `textes_sans_adresse` (lot `sens`, sujets et moissons). Un lecteur accepte une
ligne `valeur` dont il ne connaît pas le nom. Compté le 23/12/2026 dans la source, avant toute construction : 6 379 titres d'OpenAlex et 46 titres de moissons ont une adresse ;
environ 900 noms de comptes restent. Le compte juste d'une édition est celui de sa racine.

- `titres_exacts` range ces titres sous la clé de leur nouveau texte. Un lecteur applique donc la même règle au titre demandé avant d'en calculer la clé : le titre d'origine
  et le titre montré mènent à la même publication.
- `mots_listes` ne range un titre touché que sous les mots du titre montré : sous les autres, on aurait pu deviner l'adresse retirée. Un mot qui n'était que dans une adresse ne se cherche
  donc plus ; `nombre` reste celui des mots du titre d'origine. Les codes de sens viennent encore de ce titre-là : un vecteur, dont aucun mot ne se relit.
- Un mot né de la coupe ne ramène pas la publication : ceux de la marque (« numéro », « retiré »), et de rares bouts de mots qui étaient collés à ce qui est parti (71 dans 2 000 titres
  touchés, tirés au hasard le 24/12/2026). La carte entière ne la ramène pas non plus sous ces mots. Tous les mots présents dans les deux titres la ramènent (28 717 sur 28 717).
- Ce que la règle ne voit pas : un domaine en lettres non latines, une terminaison rare, mal écrite ou qui manque (« nom@math.exemple »), un domaine coupé par des espaces et écrit avec
  des majuscules. Compté sur la source entière le 24/12/2026 : les adresses déguisées ou coupées font environ 170 titres ; quelques-unes,
  sous ces dernières formes, restent.

**Les numéros de téléphone.** De même, dans les mêmes tables et dans le `nom` de `notions` : un numéro devient « [numéro retiré] », le mot qui l'annonce reste (« Tél. [numéro retiré] »). La
règle exacte est `NUMERO` dans `portable.py`, passée après `ADRESSE` ; un lecteur l'applique aussi au titre demandé. La racine compte : `titres_sans_numero`, `noms_sans_numero`,
`noms_sans_adresse` (lot `socle`), `textes_sans_numero` (lot `sens`).

- Où est la limite : **mieux vaut laisser un numéro douteux que casser un identifiant.** Un nombre seul ne part que sous une écriture qui ne sert qu'aux téléphones : un « + » et dix chiffres
  ou plus ; l'Amérique du Nord avec ses séparateurs, et ses numéros gratuits, même brouillés par n'importe quels signes (« 1+800+555+0100 », « 1➔800➔555➔0100 », « 1(800)(555)(0100) »,
  « 1/800/555/01+00 »), la virgule et les lettres exceptées ; les portables du Nigeria,
  d'Indonésie et, avec ses espaces seulement, de Turquie (« 0555 010 00 00 ») ; les indicatifs du Nigeria, des Émirats et de l'Arabie. Toute autre suite de chiffres demande juste devant
  elle un mot qui l'annonce (« tél. », « fax », « phone », « WhatsApp », « 电话 »…).
- Ce qui reste donc : dix chiffres nus ; un numéro sud-africain, indien ou espagnol sans mot devant ; une lettre à la place d'un chiffre (« O », « l ») ; un numéro collé au mot d'avant ; un
  numéro turc sans ses espaces (la même écriture sert à des numéros d'étudiant et à des ISBN) ; d'autres façons de brouiller. Une année, une suite d'années, un ISBN, un DOI, un brevet,
  une norme, une coordonnée, une mesure restent aussi : c'est voulu.
- Mesuré le 24/12/2026 sur la source entière :
  - **textes touchés : au moins 177 000**, presque tous de la publicité. 172 154 sont comptés un par un derrière un premier filtre, qui en manquait quelques milliers. La racine porte le compte
    exact de l'édition ;
  - **retirés à tort : 40 à 120, moins de 0,1 %**, sur échantillon (0 sur 320 parmi la publicité, 8 ou 9 sur 258 parmi 5 200 autres, 1 douteux sur 135 hors du premier filtre). Les deux
    écritures ajoutées en dernier, comptées sur toute la source : 634 textes pour les numéros gratuits brouillés, 1 762 pour l'écriture turque, aucun retrait faux parmi les 44 qui ne disent
    pas être une annonce, tous relus. Les numéros gratuits brouillés par d'autres signes encore : environ 380 textes, chaque forme relue, aucun retrait faux vu ;
  - **vrais numéros laissés : environ 4 200, soit 2 à 3 %.** C'est une estimation, qui peut aller de 2 500 à 7 000 : environ 2 800 derrière le premier filtre, et 1 400 hors de lui (6 010
    textes suspects trouvés dans toute la source, 321 relus). De la publicité dans tout ce qui a été relu.
- Des titres qui ne différaient que par le numéro deviennent le même titre : `titre` les rend tous, et son `nombre` est plus grand que sur la carte entière (au moins 1 496 titres montrés
  sont dans ce cas, 422 publications pour le plus répété).
- Un bout de numéro peut rester collé derrière la marque (« [numéro retiré] 47 ») : une centaine de titres gardent ainsi 2 à 5 chiffres, dont une partie n'a rien d'un téléphone (des pages, un prix).
- **Ces deux règles sont figées pour l'édition `cosmos-2026-12`.** Le titre demandé passe par la règle du code, le titre rangé est passé par celle du jour de la construction : si elles
  diffèrent, un titre touché n'est plus retrouvé, et c'est un faux « absent ». Une règle meilleure attend donc une édition neuve ; un essai garde la marque de celle-ci.

**Titre montré ou titre d'origine : ce que chaque table a lu.**

| Table | Elle vient… | Pourquoi ce n'est pas gênant |
|---|---|---|
| `titres`, `titres_exacts`, `titres_debuts`, `sujets_textes`, `moissons_textes` ; `nom` de `notions`, `mot` de `mots_rares` | du texte montré | |
| `rang` de `mots_listes`, `mots_debuts` | du titre montré, pour les titres touchés | |
| `nombre` de `mots_listes` | du titre d'origine | c'est un nombre de mots, gardé pour donner la même note que la carte entière |
| `mots_comptes` | des titres d'origine | un compte par case, sans aucun lien vers une publication ; gardé pour que chaque mot pèse autant que sur la carte entière |
| `richesse` de `reperes` | du titre d'origine | un seul nombre par publication |
| `codes`, `zone`, `zone_codes`, `directions`, `cellules_autres`, `groupes…`, `proches`, `echantillon…`, `sujets_codes`, `moissons_codes`, leurs directions et leurs cellules, `d` et `cat` de `reperes` | du sens du titre d'origine | des nombres qui disent à quoi il ressemble ; aucun mot n'y est écrit |
| `eleve_mots`, `axes`, `pieces`, `pieces_octets` | d'aucun titre de l'édition | ce sont les réglages des modèles et de l'index |

Les autres tables viennent des thèmes, des mots-clés, des citations et des numéros d'OpenAlex, pas des titres. Une case de `mots_comptes` peut donc compter plus de titres que sa liste
n'en porte (une adresse retirée, ou un mot trop courant pour avoir une liste) : c'est normal, et `verifier` ne compare pas les deux.

`etiquettes.json`, facultatif, est un des petits fichiers de `pieces` : la liste des noms de régions de la carte (`nom`, `niveau` : 0 champ, 1 sous-champ, 2 thème ; `dir`, sa direction ;
`d`, sa distance au centre ; `n`, son nombre de publications ; `cat`, sa famille), à leur vraie place. Les noms sont ceux des thèmes, sous-champs et champs d'OpenAlex (données libres, CC0), ceux des champs en
français ; les places sont calculées par ce projet. Il sert à qui dessine la carte ; aucune réponse n'en dépend, et une édition sans lui est juste.

Les petits fichiers de `pieces` : l'empreinte, la date et la lisibilité sont contrôlées, pas ce qu'ils disent. Un nombre mal rangé dedans peut encore arrêter le moteur sur une erreur.

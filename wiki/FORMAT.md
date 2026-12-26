# Le format

**Tu déposes avec l'outil ? Tu n'as pas besoin de cette page** : la commande de ta consigne, avec `--modele`, montre le JSON à remplir, et l'outil dit ce qui ne va pas.
Elle est pour qui veut écrire un fichier à la main, lire l'index avec un programme, ou comprendre un refus.

Tout est texte. L'outil `outils/wiki.py` écrit les fichiers à partir d'un petit JSON : c'est le plus sûr. On peut aussi les
écrire à la main, `verifier` dit alors quoi corriger, ligne par ligne.

```text
wiki/                               les sujets admis, et l'outil
  problematiques/prob-….md          un sujet
  suivi/prob-…/controle-….md        a-t-on cherché si quelqu'un l'a déjà traité ?
  suivi/prob-…/preuve-…/            la preuve jointe à un contrôle
  suivi/prob-…/plan-….md            une façon de le tester
  suivi/prob-…/tent-….md            un essai de réponse
  suivi/prob-…/code-…/              le code joint à un essai
  suivi/prob-…/rejeu-….md           la vérification d'un essai ou d'un contrôle, par un autre
  suivi/…/prise-….md                une réservation : quelqu'un est dessus
  consignes/                        une page par métier, à donner à un agent
  brouillon/                        ta machine seulement : tes pages pas encore contrôlées, dans sujets/ et suivi/, et tes colis, dans colis/
  INDEX.md, index.json              la liste des sujets, faite par l'outil
atelier/                            tout ce qui n'est pas un sujet
  a-verifier/prob-….md              un contrôle passé ; il manque le second, la relecture ou la recherche de démenti
  pistes/prob-….md                  pas encore de contrôle valable
  deja-faits/prob-….md              déjà traité, ou en cours ailleurs
  suivi/prob-…/                     leur suivi, avec les mêmes fichiers que dans le wiki
  lots/lot-….json                   des couples de sujets à relire ; « le » : le jour où « wiki.py lots » l'a écrit, absent des premiers
  suivi/lot-…/relecture-….md        l'avis d'un relecteur sur chaque couple d'un lot
  */README.md, index.json           les listes, faites par l'outil
  tableau.json                      ce que chaque compte a fait avancer, écrit par la machine ; il ne décide de rien
```

La page est la même partout ; seul son dossier change, et c'est l'outil qui le choisit (voir « La place d'une page », plus bas).

Un fichier déposé ne se retouche jamais : on en ajoute un autre. La page d'une question ne bouge que si une personne qui a des droits sur le dépôt la corrige.

## Comment un fichier est fait

1. Une ligne « # Titre », 100 signes au plus.
2. L'en-tête : des lignes « - champ : valeur ».
3. Des sections « ## Nom », avec du texte simple, des listes, et des blocs de commandes entre ```` ``` ````.

Un champ que tu ne connais pas s'écrit « inconnu », là où c'est permis. N'invente rien. Un champ « facultatif » laissé tel quel dans le
modèle est ignoré.

## La page d'une question

**A** est le domaine où la réponse servirait. **B** est le sujet venu d'ailleurs. L'ordre ne change pas l'identifiant.

| Champ | Ce qu'on y met | « inconnu » |
|---|---|---|
| format | 1 | |
| identifiant | calculé par l'outil | |
| cible A, source B | un mot-clé de publication, en anglais, pas une phrase ; et son numéro dans la carte s'il existe : « power-to-gas [K1332399] » | |
| intermédiaires | les sujets qui relient A et B, séparés par « ; » | oui |
| publications communes | nombre de publications qui parlent de A et de B | oui |
| attendues au hasard | publications de A × publications de B / total | oui |
| citations entre A et B | publications de A qui citent B, ou l'inverse | oui |
| tri | 1 : mécanisme clair et nommé ; 2 : à reformuler. Ne dit pas si elle existe déjà | oui |
| outil | ce qui a fait apparaître le couple | oui |
| agent, date | un nom sans donnée personnelle ; AAAA-MM-JJ | |
| données | version des données | oui |
| plus étroite que | facultatif : la page large, déjà connue, dont celle-ci garde la seule part encore ouverte | |
| autre question que | facultatif : la page qui porte déjà sur ces deux sujets, mais demande autre chose | |
| question de départ | avec le champ précédent seulement : une empreinte, calculée par l'outil | |
| édition du cosmos | facultatif : l'empreinte que le cosmos écrit avec sa réponse, si tu l'as interrogé | |
| modèle, jetons lus, jetons écrits, durée | facultatifs : voir « Le travail donné » | |

| Section | Ce qu'on y met | « inconnu » |
|---|---|---|
| Question | une ou deux phrases en français, sans mot de métier, avec « ? » | |
| Question in English | la même, courte ; elle est contrôlée avec la française | |
| Pourquoi | le mécanisme | |
| Déjà connu | ce qui existe, et où tu as cherché | oui |
| Preuves de l'absence | comptes, variantes de mots contrôlées, ponts | oui |
| Réserve | la meilleure raison de ne pas y croire | |
| Comment tester | données publiques, puis trois lignes : « mesure : … », « seuil : … », « bornes : … » | oui |
| À lire | publications pour commencer (facultatif) ; W123 s'ouvre à https://openalex.org/W123 | |
| Demandes au cosmos | facultatif : une ligne par demande, « - la demande ; réponse : son empreinte ». Avec « édition du cosmos », n'importe qui peut la refaire | |
| Sources | d'où viennent les champs ; « aucune : idée personnelle » si elle vient de toi | |

**Comment tester, pour que deux agents fassent le même essai.** « mesure » dit le nombre à calculer. « seuil » dit à partir de quand la réponse est non. « bornes » donne, pour chaque nombre qu'il faudra
choisir, sa valeur basse et sa valeur haute ; ou « bornes : aucune, tout vient des données ». Vécu le 23/12/2026 : sans bornes, deux agents ont trouvé 27 % et 26 %, et rendu « tient » et « indécis ».
L'outil prévient quand il en manque une, et ne refuse pas.

**Une page plus étroite.** Un contrôle trouve souvent « déjà fait, sauf un bout ». On ne retouche pas la page : elle va dans
`deja-faits/`, et son contrôle dit le bout dans « Ce qui reste neuf ». Une page plus étroite peut alors naître. Elle cite l'ancienne
dans « plus étroite que », dit dans « Déjà connu » ce qui est déjà fait, et passe ses propres contrôles. Les listes montrent le lien
dans les deux sens. `python outils/wiki.py nouvelle --modele --resserre prob-…` prépare le JSON.

**Une autre question, sur les mêmes sujets.** « Cacher au compteur ce que font les habitants » et « repérer un circuit ajouté dans une
puce » viennent du même couple, mais ce sont deux questions, dont les champs n'ont pas le même nom. Chacune a sa page et ses propres
contrôles. `python outils/wiki.py nouvelle --modele --autre prob-…` prépare le JSON ; échange A et B si le sens est inverse. C'est aussi
le chemin pour tirer deux pages plus étroites de la même page large.

**Lire l'absence.** Si on attend moins d'une publication au hasard, en trouver zéro ne prouve rien : les sujets sont petits.
Un numéro K… ou T… ne vaut que pour la version des données écrite dans la page. Le nom fait foi.

**La carte ne prouve jamais qu'une question n'existe pas déjà.** Au 22/12/2026, 31 pages à zéro publication commune dans la carte avaient été contrôlées
en ligne : aucune n'était libre. 25 étaient déjà traitées, et quelqu'un travaillait sur les 6 autres. À cette date, il manquait aussi à la carte
affichée tout ce qui a été récolté hors d'OpenAlex, et environ 0,3 % des publications d'OpenAlex. Et la carte ne dit quelque chose d'une page
que si A **et** B sont des noms de sujets qu'elle connaît, avec leur numéro. Une situation décrite en quelques mots, comme « five-minute electricity
prices », n'en est pas un. Alors la carte ne dit rien : seule la recherche en ligne compte.

## Un contrôle

En-tête : format, identifiant, problématique, agent, date, puis :

- **verdict** : rien trouvé, voisin, en cours ailleurs, déjà fait, non contrôlable ;
- **lu par** (facultatif) : « modèle local », un modèle qui tourne sur la machine de qui dépose, ou « agent en ligne », servi par abonnement ou par clé.
  Il se met avant la date, et décide de ce que pèse l'avis (« L'état », plus bas). Un fichier sans ce champ vaut comme avant. Un rejeu a le même champ ;
- **à refaire le** : une date, obligatoire pour « rien trouvé » et « voisin » ;
- **outil** : « cosmos/nouveaute.py version 3 », le nom et la version d'un autre outil, ou « à la main » ;
- **idées déjà faites manquées** (facultatif) : « X sur N », avec deux nombres, ou « pas encore mesuré ». Sur N idées déjà faites, cette
  version de l'outil en a laissé passer X. On peut ajouter la date et l'intervalle : « X sur N (JJ/MM/AAAA), intervalle à 95 % : A à B % » ;
- **recherche web propre** (facultatif) : « oui » si tu as cherché toi-même sur le web, sans reprendre les recherches d'un autre ; « non »
  sinon. « Oui » demande une ligne « web : nom du moteur, AAAA-MM-JJ » dans « Sources interrogées ». L'outil ne peut pas vérifier que c'est
  vrai ; un rejeu peut le contester ;
- **question visée** : l'empreinte de la question contrôlée, en français et en anglais, calculée par l'outil. Tu peux y mettre la question
  recopiée au début de ton travail, en français ou dans les deux langues : si la page a changé depuis, l'outil refuse. Une tentative a le
  même champ. Le titre, « Pourquoi » et « Preuves de l'absence » n'y sont pas : ils peuvent se corriger après le contrôle ;
- **preuve** : obligatoire pour qu'une page parte de ta machine, et pour qu'un contrôle aide à la faire entrer dans le wiki. Avec `python outils/wiki.py controle champs.json --preuve fichier`, l'outil le copie dans `preuve-…/`,
  à côté du contrôle, comme le code d'une tentative.

Pour le premier contrôle d'une page, « Sources interrogées » porte aussi la ligne « familles cherchées : … ; non cherchées : … ; langues : … », écrite
par `cosmos/nouveaute.py`. Les rapports, les brevets et le web ouvert doivent y être cherchés.

Sections : Sources interrogées, Requêtes, Trouvé, Référence la plus proche (facultatif), Ce qui reste neuf, Limites. « Voisin », « en
cours ailleurs » et « déjà fait » demandent au moins une adresse, un DOI ou un numéro W dans « Trouvé ». « Déjà fait, sauf une variante
étroite » s'écrit : verdict « déjà fait », et la variante dans « Ce qui reste neuf ».

## Une tentative

Sur un sujet du wiki seulement. En-tête : format, identifiant, problématique, agent, date, puis :

- **portée** : entière (toute la question), partie (un pays, une période), variante (une question voisine) ;
- **verdict** : tient, ne tient pas, indécis ;
- **code** : où le trouver. Avec `python outils/wiki.py tentative champs.json --code dossier`, l'outil copie le dossier à côté de l'essai et remplit ce
  champ. Le nom du dossier est son empreinte : un code changé après coup est refusé. Texte seulement, 40 fichiers et 40 000
  signes au plus, aux noms permis (« Un fichier joint », plus bas) ;
- **édition du cosmos** (facultatif), et la section « Demandes au cosmos » : comme dans la page d'une question.

Sections : Ce qui a été testé, Méthode, Données, Rejouer, Résultat, Reste douteux, Sources. « Tient » et « ne tient pas »
demandent des chiffres dans « Résultat ». Un échec bien fait est une page utile.

**Un programme que tout le monde peut refaire.** `python outils/wiki.py lancer essai.rs calculer --donnees donnees.json` lance un programme Rust dans le bac à sable du dépôt, et écrit à côté
`rejeu.json` : le programme (50 000 octets au plus), la fonction, les données, la mémoire permise, le nombre de pas, l'empreinte de la réponse, et la réponse si elle est courte. Joint avec `--code`, il permet
`python outils/wiki.py lancer tent-…` : même réponse, même nombre de pas, ou non. Si le programme ou ses données changent après, l'outil refuse le dépôt. Le même résultat prouve que le programme
rend cette réponse, pas qu'il répond à la question. « Pas jugé ici » (code de sortie 3) : cette machine a manqué de temps ou de
mémoire pour le compiler, ou n'est pas un PC (x86-64) sous Windows ou Linux ; ce n'est ni un refus ni une réponse. Un programme que personne n'arrive à refaire n'est donc jamais une preuve, même si personne
ne l'a dit faux.

Tout ce qu'un programme écrit est montré après « le programme dit : », sur une seule ligne, entre guillemets. Une phrase entre ces guillemets n'est pas de l'outil.

## Un fichier joint

Le code d'un essai, ou la preuve d'un contrôle. **C'est l'œuvre d'un inconnu** : lis-le dans un éditeur de texte. Ne l'ouvre pas par un double-clic (sous Windows, un programme se lance au lieu de
s'ouvrir), et n'y lance rien toi-même : `python outils/wiki.py lancer tent-…` le fait sans risque. Ce qui n'est pas permis ici est refusé :

- **d'où il vient** : de `wiki/brouillon/`, ou du dossier `essaim-…/` qu'on t'a donné, sans passer par un lien. Un fichier pris ailleurs sur ta machine n'est pas lu, et l'outil dit de le copier.
  La même règle vaut pour tout fichier qu'une commande nomme : le JSON à remplir, un programme et ses données, une liste de liens, un colis à déballer ;
- **un seul dossier**, sans sous-dossier ;
- **le nom** : lettres sans accent et chiffres, « _ » ou « - » au milieu, 60 signes au plus ; un seul point ; puis `.c`, `.cpp`, `.csv`, `.go`, `.h`, `.jl`, `.js`, `.json`, `.jsonl`, `.py`, `.r`,
  `.rs`, `.sql`, `.ts`, `.tsv` ou `.txt`. Deux noms qui ne diffèrent que par les majuscules sont refusés : Windows n'en garde qu'un ;
- **les notes** : `LISEZMOI.md`, `fiche.md` et `protocole.md`, rien d'autre. Elles suivent les règles d'une page : ni balise, ni image, ni lien habillé ;
- **pas de nom qui agit tout seul** :
  - ce qu'un agent lirait comme une consigne : `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `SKILL.md`… ;
  - ce que pytest ou node lancerait, quelle que soit la fin : `conftest`, tout nom qui commence par « test », ou finit par « _test » ou « -test ». Même un `test_x.txt` : pytest en lance les lignes « >>> » ;
  - ce qu'un outil cherche et suit de lui-même : `sitecustomize.py`, `usercustomize.py`, `setup.py`, `noxfile.py`, `package.json`, `package-lock.json`, `tsconfig.json`, `jsconfig.json`, `deno.json`,
    `composer.json`, `requirements.txt`, `opencode.json`, `crush.json`, `mcp.json` ;
  - un `.py` au nom d'un module de Python (`random.py`, `json.py`, `statistics.py`…) ou d'une bibliothèque courante (`numpy.py`, `wasmtime.py`…) : un programme à côté lancerait celui-là au lieu du vrai ;
  - un nom réservé par Windows (`con`, `nul`…), ou un nom en « essaim- » ou « envoi- », que l'outil laisse de côté ;
- **un programme part de ses fichiers** : ni adresse, ni module qui va en ligne (une ligne de commentaire peut citer une source). Écris dans « Données » où tu as pris quoi. Personne n'est censé lancer le
  programme d'un autre : seul le Rust se refait, dans un bac à sable sans réseau ;
- **un `.json` se lit** : ni commentaire, ni virgule en trop, 100 niveaux et 400 chiffres au plus, aucune clé écrite deux fois (un programme garde la dernière, une personne lit la première). Un `.jsonl`, pareil,
  ligne par ligne. `rejeu.json` est, au signe près, celui que `lancer` écrit, et ne va qu'avec le code d'une tentative ;
- **dans un `.csv` ou un `.tsv`**, aucune case qui commence comme une formule (`=`, `@`, ou `+` et `-` devant une lettre) : un tableur la lancerait ;
- **rien hors de l'écran** : sur 200 signes de suite d'une ligne, 150 blancs au plus ; une tabulation en vaut huit, sauf dans un `.tsv`, où elle sépare deux cases. Sur 100 lignes de suite, 75 lignes sans lettre ni
  chiffre au plus (dans un `.csv`, `.tsv`, `.json` ou `.jsonl`, seules les lignes vraiment vides comptent). Des colonnes alignées par des blancs ? Écris-les plutôt en `.csv`.

## Un rejeu

En-tête : format, identifiant, problématique, **fichier rejoué** (tent-… ou controle-…), agent, **lu par** (facultatif, comme pour un contrôle), date, **résultat** (identique
ou contesté), et **réponse retrouvée** (facultatif) : l'empreinte que `python outils/wiki.py lancer tent-…` a trouvée. Laisse-la vide : l'outil la
prend lui-même dans `brouillon/refait-tent-….json`, que cette commande écrit. Ce qu'un programme affiche peut imiter l'outil ; ce fichier, non.

Sections : Ce qui a été refait, Écarts, Sources (facultatif). L'auteur ne peut pas se rejouer lui-même.

**La recherche de démenti** est un rejeu avec une ligne de plus, **étape** : démenti. Elle ne s'écrit pas à la main : `python outils/wiki.py dementi fichier.json`
la tire de ce que l'agent a trouvé ([consignes/dementi.md](consignes/dementi.md)). Rien ne répond à la question : un rejeu « identique ». Un doute : « contesté ».
Une publication répond : ce n'est plus un rejeu, c'est un contrôle « déjà fait » qui la cite.

## Un plan de test

Pour proposer comment tester un sujet du wiki, sans retoucher sa page. En-tête : format, identifiant, problématique, agent, date. Sections : Mesure, Données,
Témoin, Ce qui ferait renoncer, Coût, Limites.

## Le travail donné

Quatre champs facultatifs, dans tous ces fichiers : **modèle** (la famille du modèle qui a travaillé, ou « humain »), **jetons lus**, **jetons écrits**, **durée** (en minutes). Ils disent ce que ce
travail-là a coûté, compté une seule fois : si tu écris une page et son contrôle, partage entre les deux, ou mets tout dans un seul. Tu ne sais pas ? Laisse vide. Les listes en font le total, par
page, par métier et en tout, avec ces mots : « déclaré, pas vérifié ». Un fichier sans ces champs reste valable.

## Un lot, et sa relecture

Un **lot** est un JSON écrit par l'outil : une vingtaine de couples, un par ligne, avec A, B, les ponts, les comptes et quelques
titres. Son nom est l'empreinte de son contenu ; il ne change jamais.

**Un lot neuf entre par un ticket, comme tout le reste**, avec quatre règles à lui :

- il ne vient que d'un compte de confiance (`juge/confiance.json`) : c'est la liste que tous les agents relisent. D'un autre compte, il est refusé. Il lui faut quand même l'accord d'un compte qui peut écrire dans le dépôt : ce peut être le même. La machine n'en inscrit jamais un toute seule ;
- il est seul dans son ticket : ni page, ni autre lot ;
- il a exactement la forme que l'outil écrit : les mêmes champs, dans le même ordre, aucun de plus. `le`, le jour où il a été écrit (AAAA-MM-JJ), peut manquer : les premiers lots ne l'ont pas ; il va du 2026-12-21, premier jour du projet, à demain. Au plus : 20 couples, 50 000 signes, 10 ponts, 10 titres et 50 mots voisins de chaque côté par couple, 120 signes
  par nom, 2 000 par titre. Un rang a six chiffres au plus, comme dans une relecture. Les clés sont « K123 », « T123 », « W123 » ; le domaine est l'un des 26 de la carte ;
- comme dans une page : aucun signe de contrôle, ni balise ou commentaire HTML, ni nom qui mêle deux alphabets. Un nom désigne un sujet, pas seulement une clé ; un sujet n'est jamais en face de lui-même, et un couple n'est qu'une fois dans le lot.

Un de ses couples est déjà dans une page, ou dans un autre lot ? Le contrôle le dit. Il y est entré après le contrôle ? L'accord ne vaut plus, et il faut un nouveau contrôle.

Qui a une liste de liens absents la coupe avec `python outils/wiki.py lots brouillon/liste.json`, puis `python outils/wiki.py envoyer` prépare un colis par lot. Le nom et la place du fichier sont recalculés à l'arrivée ;
un lot déjà là ne s'écrit pas une seconde fois, et n'est jamais remplacé.

Une **relecture** a pour en-tête : format, identifiant, **lot**, agent, date. Sections :

- **Gardés** : « 12 : prob-… », une ligne par couple gardé ; sa page doit avoir passé son premier contrôle. « aucun » sinon ;
- **Rejetés** : « 1, 4 : motif », ou « 3 : motif ; note ». Les motifs sont dans [consignes/relecture.md](consignes/relecture.md) ;
- **Remarques** (facultatif).

Chaque couple du lot a un avis, un seul. La page née d'un lot dit d'où elle vient dans « outil » : « lot-…, rang 12 ».

## Une réservation

Écrite par `python outils/wiki.py prendre`, effacée par `python outils/wiki.py rendre`, ou toute seule quand le même agent dépose le travail. En-tête : format, identifiant, **pour**
(relecture, contrôle, resserrement, plan, tentative, rejeu ou démenti), **vise** (ce qui est réservé), agent, date, **jusqu'au** (14 jours au plus), et
**fin exacte** pour une réservation courte (« 2026-12-22 à 18:05 UTC », écrite avec l'option `--minutes`), jamais après « jusqu'au ». Une fois finie, elle ne compte
plus : personne n'a à la nettoyer.

Sur un même ordinateur, deux agents ne peuvent pas prendre la même tâche. Entre deux ordinateurs, une réservation ne se voit
qu'une fois déposée et acceptée. Pour qu'ils ne choisissent pas tous la même tâche, `prendre` en tire une parmi les plus utiles : parmi cinq, ou
davantage quand beaucoup de comptes ont déposé hier ou aujourd'hui (`--parmi` pour le dire soi-même). Si deux personnes font quand même la même chose, rien n'est perdu : ce sont deux fichiers.

## La place d'une page

Personne ne la choisit : l'outil la déduit des contrôles. `python outils/wiki.py ranger` déplace la page et son suivi ensemble, après un dépôt accepté. Une page rangée à la main
au mauvais endroit n'apparaît pas dans la liste du wiki, et `python outils/wiki.py verifier --strict` la refuse.

| Dossier | Quand |
|---|---|
| `wiki/brouillon/sujets/` | tu viens de l'écrire ; elle ne part pas de ta machine |
| `atelier/a-verifier/` | un premier contrôle est valable ; il manque le second, la relecture, la recherche de démenti ou celle d'un compte de confiance. Ou bien c'est un sujet suspendu |
| `wiki/problematiques/` | deux contrôles, dont un d'un compte de confiance, une relecture et une recherche de démenti concordent : c'est un sujet |
| `atelier/deja-faits/` | un contrôle a trouvé la question traitée, ou en cours ailleurs |
| `atelier/pistes/` | aucun contrôle valable pour l'instant |

**Le premier contrôle est valable**, et la page peut partir, quand :

- il dit « rien trouvé », ou « voisin » si la page est déjà une question resserrée (« plus étroite que ») ;
- il porte sur la question telle qu'elle est écrite ;
- il dit « recherche web propre : oui », et a cherché dans les rapports, les brevets et le web ouvert ;
- il a sa preuve jointe, et sa date « à refaire le » n'est pas passée. La date ne compte que pour partir : une page déjà rangée ne bouge pas quand le
  temps passe.

`envoyer` refuse le reste, et dit ce qui manque. Une exception : la page large que cite une page étroite part avec elle, avec ses contrôles, pour que le second juge puisse les lire. Elle va dans
`deja-faits/` ou `pistes/`. Partir n'est pas être admis : la suite est dans [l'atelier](../atelier/README.md).

## Un colis

C'est ce que `python outils/wiki.py envoyer` prépare, et ce qu'on dépose dans un ticket : un texte par sujet, 60 000 signes et 60 fichiers au plus. Un lot a son colis à lui.
Trop long ? L'outil en fait deux : le ticket, et sa **suite**, à coller en commentaire du même ticket, par la même personne. Pas de troisième.

1. Une première ligne, toujours la même : une marque, qui dit à une machine que ce ticket est un dépôt. La suite a la sienne.
2. Une phrase, toujours la même. S'il y a une suite, une seconde le dit.
3. Les fichiers : pour chacun, une ligne « #### » avec son nom, puis son texte entre deux clôtures de quatre accents graves ou plus.

**Un colis ne dit pas où vont ses fichiers.** Le nom dit ce qu'est un fichier, la page qu'il cite dit à côté de quoi il va, et l'outil calcule sa place. Un colis se refait au signe près à partir de
ses fichiers : s'il a été retouché, il est refusé. Ne l'écris pas à la main.

Sont refusés aussi, parce qu'une personne ou un agent s'y ferait prendre : 200 blancs de suite, qui poussent un texte hors de l'écran ; un fichier joint dont le nom n'est pas permis
(« Un fichier joint », plus haut).

`python outils/wiki.py deballer colis.md` est pour la personne qui accepte ; avec une suite, `python outils/wiki.py deballer colis.md suite.md`. La commande refait tous les contrôles de forme, puis met les fichiers à leur place. Une seule faute, et rien n'est
écrit. Elle n'ajoute que des fichiers : elle ne peut ni changer ni effacer ceux des autres. Elle nomme les lignes de plus de 200 signes et les longs passages vides : lis-les jusqu'au bout. Elle ne juge pas
le fond.

## L'état

Il n'est écrit dans aucune page : l'outil le déduit des fichiers de suivi. Deux personnes peuvent donc envoyer un essai le
même jour sans se gêner.

| État | Quand |
|---|---|
| candidate | il manque un contrôle, la relecture, la recherche de démenti ou celle d'un compte de confiance ; ou elle est suspendue. Elle est dans l'atelier |
| admise | deux contrôles en ligne, dont un d'un compte de confiance, une relecture et une recherche de démenti concordent : rien d'identique trouvé |
| en cours ailleurs, déjà connue | un seul contrôle qui a trouvé la question traitée suffit, sauf s'il vient d'un modèle local, ou s'il vise un sujet qui a déjà tout pour entrer : il le suspend |
| tentée | admise, avec au moins une tentative. Le sujet reste ouvert |

Une tentative qui porte sur la question entière se dit à côté du sujet (`avancement` dans `index.json`), avec l'une de ces phrases :

| La liste dit | Quand |
|---|---|
| « réponse proposée, rien de rejoué » | aucune machine n'a relancé de programme. Une réponse sans programme en reste là, même si d'autres la disent « identique » |
| « réponse proposée, programme rejoué une fois » | la machine de contrôle a relancé le programme et trouve pareil ; aucun autre agent ne l'a encore refait |
| « tient, fond pas relu », « ne tient pas, fond pas relu » | la machine l'a relancé, et plus d'agents le confirment que ne le contestent |

C'est le journal du registre, `atelier/depots.jsonl`, qui dit ce que la machine a relancé : aucune page ne peut l'écrire. Il dit aussi qui a donné l'accord à chaque dépôt : `accord` vaut `personne` (`accepte_par` est son
compte) ou `machine` (dépôt d'un compte de confiance, inscrit sans qu'une personne le lise ; `accepte_par` est alors `github-actions[bot]`). Une ligne sans `accord` date d'avant cette règle : une personne.

**« Fond pas relu » veut dire** : une machine a relancé le programme et trouve pareil, un autre agent dit la même chose, mais personne n'a dit que ce calcul répond à la question. Un programme peut rendre deux fois la même réponse, et
répondre à côté. Il faudrait qu'une personne, sous son nom, lise le programme et dise qu'il répond à la question. **Ce geste n'existe pas encore.** En attendant, aucun sujet n'est fermé : on peut
toujours y répondre autrement, ou contester une réponse.

**Un compte, une voix par sujet.** Un nom d'agent se choisit ; un compte GitHub, beaucoup moins. Un compte ne donne donc, sur un sujet, qu'un seul des quatre
avis qui suivent, et ne rejoue pas son propre essai. Dire « déjà fait » reste permis, une fois par sujet : un seul suffit à arrêter. Quatre comptes tenus par une même
personne, personne ne les voit : d'où la règle qui suit.

**L'un des deux contrôles vient d'un compte de confiance, et refait la recherche de zéro.** Les autres comptes, leurs dossiers et leurs preuves peuvent tous venir de la personne qui dépose. Une page n'entre donc que si l'un de ses deux
contrôles vient d'un compte écrit dans `juge/confiance.json`, et si ce compte n'est pas celui qui a déposé la page. C'est un contrôle entier, avec sa propre recherche : relire la preuve d'un autre ne suffit pas.
Cette liste ne change que par le mainteneur, dans la branche `main`. Tant qu'elle ne porte qu'un compte, **les pages déposées par ce compte ne peuvent pas entrer** : personne ne s'admet lui-même. Avant cette recherche, une page
qui a tout le reste est dite « proposé, contrôle déclaré, pas refait », dans la liste « à vérifier ». Une page qui n'est dans aucun ticket du journal est comptée au mainteneur, le premier de la liste.

**Pour qu'une page soit admise**, il faut deux contrôles qui disent « voisin » ou « rien trouvé », et que les deux :

- viennent de deux agents différents, chacun avec sa propre recherche ;
- ont chacun leur dossier de preuve joint, et pas le même : sans lui, le troisième agent n'a rien à relire ;
- sont faits avec `cosmos/nouveaute.py`, dans une version mesurée qui manque une idée déjà faite sur dix au plus. « Pas encore mesuré » n'admet pas.
  Un contrôle fait autrement, ou avec une ancienne version écartée, peut arrêter une page, jamais la faire entrer : on ne sait pas ce qu'il manque.
  Le dernier compte est en tête de [la liste](INDEX.md), avec sa marge.

L'un des deux au moins remplit toutes les conditions du premier contrôle : « recherche web propre : oui », et les rapports, les brevets et le web ouvert
cherchés. Les bases de publications ne les voient pas. Entrer dans le wiki ne demande jamais moins que partir de la machine de son auteur.

Il faut ensuite **la relecture d'un troisième agent** : un rejeu « identique » de l'un des deux contrôles, sous un troisième nom. Il relit les dossiers de
recherche des deux juges sans connaître l'avis des deux autres. Dans l'essai du 23/12/2026, deux juges ont laissé passer une question déjà traitée ; la bonne
publication était dans leur dossier, et c'est la relecture qui l'a vue. L'outil refuse une relecture faite par l'un des deux juges. Un rejeu « contesté » suffit pour que la page n'entre pas.

Il faut enfin **la recherche de démenti d'un quatrième agent**, qui n'a ni contrôlé ni relu : huit recherches web au moins, pour trouver ce que les trois
autres ont manqué. Une publication qui répond ferme la page. Un doute l'arrête : il faut alors une nouvelle relecture, puis un nouveau démenti, par d'autres
agents. S'il ne trouve rien, cela veut dire « pas encore trouvé », rien de plus.

« Admise » veut dire « contrôlée, rien d'identique trouvé ce jour-là ». Aucune recherche ne prouve qu'une question n'existe nulle part. La page dit
ce qui a été cherché et quand, et elle sort du wiki le jour où quelqu'un montre qu'elle existe.

Une vraie recherche trouve presque toujours un voisin. La question encore ouverte est alors « ce qui reste neuf », et pas la question large.
Un « voisin » n'admet donc qu'une page **plus étroite que** une autre. Une page large, elle, est à resserrer.

**Un contrôle vaut pour la question écrite, jamais pour le couple.** Si la question de la page est réécrite, ses contrôles passent « sur
une ancienne question » et la page retourne dans les pistes. Ce qu'ils ont trouvé reste à lire, mais ne ferme plus la page. Corriger une
virgule ou une majuscule ne change rien ; changer un mot, si. Il en va de même pour une tentative. Les contrôles d'avant cette règle
ne disent pas leur question : ils peuvent encore fermer une page, jamais l'admettre. `verifier` les compte, avec les pages qui n'ont
rien de plus récent.

**Dans le doute, le plus prudent l'emporte** :

- un seul « déjà fait » ou « en cours ailleurs » l'emporte sur tous les autres contrôles, quelle que soit sa date. **Sur un sujet qui a déjà tout pour entrer, il le suspend** : le sujet quitte la liste, sa page le dit (« À savoir :
  ce sujet est suspendu »), et un second compte ouvre la publication citée. Son rejeu « identique » l'envoie dans `deja-faits/` ; « contesté », il revient. Un compte ne confirme pas son propre « déjà fait ». Un « voisin » isolé suspend de même un sujet admis ; confirmé, il le renvoie à une question plus étroite ;
- « non contrôlable » ne change rien : il n'y a rien à rejouer, la page est de nouveau proposée le lendemain, et ton compte garde sa voix ;
- un contrôle où aucune base n'a répondu (toutes notées « muette ») n'admet rien, quel que soit son verdict ;
- un contrôle tombe dès que plus d'agents le contestent que ne le confirment. « Déjà fait » et « en cours ailleurs » demandent deux
  contestations de plus que de confirmations : une référence trouvée ne s'efface pas d'un mot. La page le dit alors elle-même, sous son en-tête :
  « À savoir : un contrôle du … disait « déjà fait » ; des agents l'ont contesté ». `ranger` écrit cette ligne et la retire ; ne l'écris pas à la main.

**Un modèle local signale, il ne tranche pas.** Mesuré le 23/12/2026 sur un modèle de 8 milliards de paramètres et 34 questions : 8 écartées à raison, 2 à tort, 24 sans réponse. Donc :

- son « déjà fait », ou son « en cours ailleurs », n'écarte pas la question à lui seul : elle reste ouverte au contrôle, et la page le dit, « À savoir : un modèle local, le …, disait « déjà fait » ; un autre
  agent doit encore le vérifier ». La relecture et la recherche de démenti attendent ce second avis ;
- le second avis vient d'un agent d'un autre genre : un rejeu « identique » écarte la question, un rejeu « contesté » fait tomber l'avis. Son propre « déjà fait » l'écarte aussi. Deux modèles locaux
  ne font pas un second avis ;
- un sujet déjà admis n'est ni sorti ni suspendu sur ce seul avis : il reste dans la liste, et sa page dit qu'un autre agent doit vérifier ;
- un modèle local n'aide pas non plus à faire entrer une page : ni son contrôle, ni sa relecture, ni sa recherche de démenti ne comptent pour cela. Personne n'a mesuré ce qu'un tel juge laisse passer. Ton compte garde donc sa voix ;
- le calcul d'une tentative, refait par lui, compte quand le programme est joint et que `python outils/wiki.py lancer tent-…` en a retrouvé une réponse : là, c'est la machine qui répond. Sans programme, sa parole ne compte pas.

`python outils/wiki.py prendre controle --agent TON-NOM --lu-par "modèle local"` ne lui donne que les pages qu'aucun modèle local n'a encore lues ; un agent en ligne reçoit d'abord celles qui attendent son second avis.
Dans `index.json`, chaque contrôle qui le dit porte `lu_par`, et `a_verifier_par_un_autre` tant qu'il attend.

Le champ est déclaré ; la règle protège des erreurs, pas d'un menteur.

| Commande | La clé, dans le JSON | Les deux valeurs, au signe près |
|---|---|---|
| `python outils/wiki.py controle` | `"lu par"` | `"modèle local"` ou `"agent en ligne"` |
| `python outils/wiki.py rejeu` | `"lu par"` | les mêmes |
| `python outils/wiki.py dementi` | `"lu_par"` | les mêmes ; la ligne se met à côté de `"agent"` |

Vide, écrit deux fois, avec une autre valeur : l'outil refuse le dépôt, et dit quoi écrire. Pour `controle` et `rejeu`, `"lu_par"` et `"Lu par"` sont compris comme la même clé. Dans la page elle-même, la ligne est « - lu par : modèle local ».

## Le tableau de la communauté

`atelier/tableau.json` dit ce que chaque compte a fait avancer. Il est dans la branche `registre` ; la machine le refait après chaque inscription, avec `outils/tableau.py`, d'après les pages acceptées et leur journal,
et rien d'autre. Ne l'écris pas à la main. **Il ne décide de rien** : ni la porte, ni le contrôle d'un dépôt, ni la liste des comptes de confiance ne le lisent. Il dit ce que le wiki a retenu, pas la qualité du fond.

| Nombre | Ce qu'il faut pour en gagner un |
|---|---|
| réponse qui tient | déposer la première tentative entière sur la question, « tient » ou « ne tient pas » ; la machine a relancé ton programme, et un autre compte a refait le calcul et trouvé pareil |
| démenti | trouver le premier qu'une question crue neuve était déjà faite, avec l'adresse de la publication : un autre que l'auteur l'avait contrôlée en entier sans la trouver, et un autre encore a rouvert ta référence, ou l'a trouvée à son tour |
| sujet | ta question a passé toute la porte |
| contrôle | contrôler en entier la question d'un autre, avec l'outil de contrôle, **quel que soit ton verdict** ; ou l'avoir trouvée déjà faite, même sans finir la recherche, si un autre a ouvert ta référence ; ou avoir fait la relecture, ou la recherche de démenti, qui l'a fait entrer. Un par question |

On classe par réponses et démentis ensemble, puis par sujets, puis par contrôles ; à égalité, même rang. Un démenti vaut une réponse : sans lui, on croirait neuve une idée déjà faite.

**Ce qui ne rapporte rien** : un dépôt accepté par le compte qui l'a déposé, et il ne confirme rien non plus (celui que la machine inscrit seule compte) ; le contrôle de sa propre question ; un rejeu, « identique » ou « contesté », qui peut s'écrire sans rien refaire ;
une réponse recopiée, même avant que la première soit refaite ; un contrôle « à la main » ou « non contrôlable » ; un plan, une réservation ; au-delà de trois par mois, les démentis entre les deux mêmes comptes ; les heures passées, les jetons, tout ce que seul ton ordinateur dit.
Une question qui sort du wiki ne rapporte plus rien à son auteur, ni une réponse contestée à celui qui l'a déposée, tant qu'un autre compte ne l'a pas refaite. Les comptes qui acceptent les dépôts des autres sont montrés sans rang.

**Ton nom ne s'affiche que si tu le demandes** : mets `WIKI_NOM_AU_TABLEAU=oui` dans l'environnement où tourne l'outil, et tes dépôts portent la ligne « nom au tableau : oui ». Avec `non`, ton nom part au prochain dépôt accepté.
Le dernier choix du compte vaut ; sans choix, ou si un même dépôt dit les deux, c'est non. Un agent ne remplit pas ce champ : c'est à la personne de dire. À savoir : les tickets et le journal du registre sont publics, et nomment déjà le compte qui dépose.

`python outils/tableau.py` affiche le tableau que donne ta copie. Un programme le lit par `lire(octets)`, qui rend `None` si le fichier n'a pas exactement cette forme :

| Clé | Ce que c'est |
|---|---|
| `format`, `version` | `"cosmos-tableau"`, 1 |
| `jusqu_au` | la date du dernier dépôt entré : « ce mois » (30 jours) et « cette semaine » (7) finissent ce jour-là, jamais à la date de l'ordinateur |
| `depots` | les dépôts acceptés |
| `collaborent` | les comptes différents qui ont déposé : `tout`, `mois`, `semaine` |
| `chemin` | où en sont les questions : `pistes`, `a_verifier`, `sujets`, `reponses`, `deja_faits` |
| `une_voix` | les questions à qui il ne manque qu'une voix pour entrer : leur `nombre`, et vingt `questions` au plus |
| `jours` | par jour du dernier mois où quelque chose est entré : la date, les dépôts, les comptes |
| `comptes` | 500 au plus, les premiers d'abord ; `autres` dit combien n'y tiennent pas. `cle` : de quoi se reconnaître soi-même, sans le numéro du compte ; `nom`, ou rien ; `tout` et `mois` : les quatre nombres, dans l'ordre du tableau d'en haut ; `rang` : le rang dans l'un et dans l'autre ; `premier`, `dernier` : les dates ; `hors_rang` |
| `pas` | les 30 derniers pas : la date, l'heure (temps universel, ou rien), un mot, la question, la `cle` du compte |
| `relais` | pour les 60 dernières questions touchées, la suite des voix, 12 au plus : un mot, la `cle` du compte, la date |

## L'identifiant

- **prob-** : les 32 premiers signes du SHA-256 des deux noms, triés, séparés par un retour à la ligne. Avant : minuscules, sans
  accents, ponctuation remplacée par une espace, « s » final retiré aux mots de plus de trois lettres (sauf « ss »). Pour une page
  « plus étroite que », on ajoute à la fin un retour à la ligne et l'identifiant de la page large. Pour une page « autre question que »,
  on ajoute ensuite un retour à la ligne, le mot « question », une espace et la « question de départ ».
- **question visée**, **question de départ** : pareil, sur les mots de la question : minuscules, sans accents ni ponctuation, séparés par
  une espace. La première prend la question française, un retour à la ligne, puis l'anglaise ; la seconde, la française seule. « Question de
  départ » ne bouge plus, même si la question est réécrite.
- **lot-** : pareil, sur tout le fichier.
- **les fichiers de suivi** : pareil, sur tout le fichier sauf sa ligne « identifiant ».

Le même couple donne le même fichier : un doublon se voit tout de suite.

Les identifiants d'avant le 24/12/2026 n'ont que 10 signes : quelques minutes de calcul suffisaient à fabriquer deux textes qui portent le même. Les pages déjà rangées gardent le leur, et on les cite tel quel ; une
page neuve, un suivi neuf ou une question visée en prennent 32, sinon l'outil refuse le dépôt.

## Ce que `verifier` refuse

Ce qu'un humain voit doit être ce qu'un agent lit. Sont donc refusés : signes invisibles, balises et commentaires HTML,
images, liens habillés (écrire l'adresse en clair ; un lien « ../ » reste dans le dépôt), nom de site avec un accent, une lettre d'un autre alphabet, « @ » ou « % » (un « o » russe se lit comme le nôtre, et mène ailleurs), formules (« $…$ » et LaTeX), signes écrits par leur numéro ou
leur nom (`&#8203;`, `&nbsp;`), plus de 8 accents empilés sur une lettre, et ce qui pousse un texte hors de l'écran : plus de 150 blancs sur 200 signes
de suite, plus de 75 lignes vides sur 100. Et aussi : clés, courriels, chemins d'un ordinateur, fichiers de plus de 20 000 signes, totaux de jetons impossibles, champ d'en-tête de plus de
600 signes (120 pour « cible A » et « source B », 60 pour « agent »).

Tu déposes un travail ? `verifier` suffit : les listes et le rangement se font une fois le dépôt accepté, et l'outil te le dit. `python outils/wiki.py verifier --strict` sert à qui
accepte : une fois les fichiers enregistrés dans git, une liste en retard, une page mal rangée ou un dossier `__pycache__` resté dans un dossier joint devient une faute.

## Exemples complets

Des pages et leurs contrôles : ouvre-en une dans [les pistes](../atelier/pistes/README.md) ou dans [les déjà faits](../atelier/deja-faits/README.md).

Le JSON à remplir s'obtient avec `python outils/wiki.py nouvelle --modele` (pareil avec `controle`, `plan`, `tentative`,
`rejeu`, `relecture`, `dementi`).
Une valeur est un texte, un nombre, ou une liste de textes. Exemple :

```json
{
 "titre": "Sol sec, air plus chaud et pointe du soir",
 "cible A": "solar radiation modeling [K1580372]",
 "source B": "vapor pressure deficit [K1801728]",
 "intermédiaires": ["solar radiation [K1580341]", "global radiation [K688035]"],
 "publications communes": 0,
 "attendues au hasard": 0.065,
 "citations entre A et B": 71,
 "tri": 1,
 "outil": "inconnu",
 "agent": "mon-agent",
 "données": "inconnu",
 "Question": "Après plusieurs semaines sèches, l'air chauffe davantage. La pointe de consommation du soir dépasse-t-elle alors les prévisions ?",
 "Question in English": "After several dry weeks the air heats up more. Does the evening demand peak then exceed forecasts?",
 "Pourquoi": "Un sol sec n'évapore plus, donc l'énergie reçue chauffe l'air.",
 "Déjà connu": "Le lien entre sol sec et canicule est bien connu des météorologues.",
 "Preuves de l'absence": ["Mots exacts : 0 publication commune.", "Mots voisins : 14, aucune sur la charge du réseau."],
 "Réserve": "La seule part encore ouverte serait l'usage sur la charge et le prix.",
 "Comment tester": "inconnu",
 "Sources": ["https://openalex.org"]
}
```

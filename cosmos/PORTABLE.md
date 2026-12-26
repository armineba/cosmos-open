# Le cosmos sur ton ordinateur

Le cosmos est une carte de 312 millions de publications, de tous les domaines : quelles notions ont déjà été reliées, depuis quand, et lesquelles ne l'ont jamais été.
L'édition portable contient toutes ces publications et tous leurs liens. Ta machine n'en garde qu'une petite partie ; le reste se lit par morceaux, au moment où une demande en a
besoin. Les commandes et les réponses sont les mêmes que sur la grande machine où la carte a été faite.

## Ce qu'il faut

- Windows, Linux ou macOS (rien n'a encore été essayé sur un Mac), et Python 3.10 ou plus récent.
- Pour savoir ce qui a déjà été relié (`liens_reels.py`, et dans SONDE `link`, `lack`, `chain`, `co`, `kw`, `docs`), trois bibliothèques gratuites :
  `python -m pip install numpy pyarrow duckdb`. (SONDE est le langage court des agents ; `python cosmos/langage.py fiche` l'explique.)
- Pour chercher par le sens ou par les mots (`moteur.py`, et le reste de SONDE), deux de plus : `python -m pip install torch transformers`.
- Une demande de `moteur.py` qui contient un texte à lire veut en plus un modèle de langue de 2,3 Go : voir « Le modèle de langue », plus bas. Tout le reste marche sans.
- Sous Linux et macOS, écrire `python3` au lieu de `python` dans toutes les commandes de ce guide. Ubuntu et Debian refusent `pip install` dans leur Python : créer d'abord un
  environnement à part, `python3 -m venv ~/cosmos-venv`, puis écrire `~/cosmos-venv/bin/python` partout à la place de `python`. Si cette commande réclame le paquet
  `python3-venv`, l'installer d'abord (`sudo apt install python3-venv`). Le Python de Homebrew, sous macOS, demande le même environnement à part.
- S'il manque quelque chose, la commande s'arrête et dit quoi installer.
- Place sur le disque : 0,5 Go pour la base, le reste étant lu en ligne ; 83 Go pour l'édition entière (`cosmos-2026-12`). Avec la base seule, presque tout se demande : pas `moteur.py region`,
  ni une demande qui devrait lire plus de 300 Mo en ligne. Elle est alors refusée, avec la raison.
- Mémoire : 1,3 Go au plus pour les demandes sans texte à lire (`liens_reels.py`), 2,6 Go pour celles de `moteur.py` qui partent d'une publication. Une demande de `moteur.py` qui contient
  un texte garde 4 Go : il faut un ordinateur de 8 Go. S'il ne reste pas assez de mémoire, le programme le dit avant de charger le modèle, et n'en fait rien.
  Pour le charger quand même, au risque de figer la machine : poser la variable `COSMOS_MODELE_QUAND_MEME=1`. C'est à toi d'en décider, jamais à un agent.
  Sous macOS, installer aussi `psutil` : sans lui, le programme n'y voit pas ce qui reste de mémoire.
- Ni carte graphique, ni compte.

## Installer

    python cosmos/portable.py installer ADRESSE --empreinte EMPREINTE

Pour l'édition `cosmos-2026-12`, ces deux valeurs sont écrites dans `cosmos/lanceur/edition.json` : « origine » est l'ADRESSE, « empreinte » est l'EMPREINTE.

ADRESSE est celle du dépôt où l'édition est rangée, ou un dossier de ton disque. EMPREINTE désigne cette édition-là et pas une autre. Tout y est
comparé avant de servir : un fichier copié, à l'installation ; un morceau lu en ligne, à la lecture. Un seul octet changé, et il est refusé. Elle fait 32 signes ; la prendre ailleurs que chez qui donne les fichiers. Pour s'en passer, il faut l'écrire : `--sans-empreinte`. Rien ne garantit
alors cette édition : n'importe qui peut l'avoir fabriquée, et ses réponses peuvent être fausses.

- Sans rien de plus, seule la base est téléchargée ; le reste sera lu à la demande, et gardé pour la fois suivante.
- Avec `--tout`, l'édition entière est copiée sur le disque : plus aucune connexion ensuite.
- Une installation interrompue reprend où elle s'était arrêtée : relancer la même commande. Relancée sur une édition déjà là, elle relit ses fichiers et reprend ceux qui sont abîmés.
- Ce que le programme envoie à un site, pour l'édition comme pour le modèle de langue : le nom du fichier, la plage d'octets voulue, et son propre nom, `edition-portable/1`. Rien sur toi.
- Avec l'empreinte, peu importe à qui est le dépôt pour la justesse des réponses. Il voit pourtant quels morceaux sont lus, donc à peu près ce que tu cherches, et ton adresse sur le
  réseau : pour qu'il n'en sache rien, installer l'édition entière (`--tout`), puis plus rien ne lui est demandé.
- Le programme reste sobre : quatre à six demandes à la fois d'ordinaire, jamais plus de seize, et aucune pour ce qui a déjà été lu.
- Si le dépôt refuse, le programme s'arrête, et aucun autre ne lui redemande rien avant l'heure affichée. Trop de demandes à son goût : le temps qu'il
  demande (une heure s'il ne le dit pas) ; la deuxième fois de suite, une heure au moins ; la troisième, un jour. Une lecture réussie remet le compte à zéro. Un refus net (401, 403) qui ne dit pas
  combien attendre : un jour. C'est écrit dans `refus.json`, à côté du dossier de l'édition.
- Une liaison lente se voit à l'écran : au moins une phrase par minute. Une demande qui avance à moins de 8 Ko par seconde est abandonnée ; la même commande repart du
  dernier morceau rangé.

## Vérifier

    python cosmos/portable.py verifier

Cette commande relit tout ce qui est sur le disque, le compare aux empreintes, puis contrôle le contenu de chaque bloc. À faire une fois par édition. `python cosmos/portable.py tailles` dit ce qui est ici et ce qui est
lu au loin.

## Le modèle de langue (facultatif)

    python cosmos/portable.py modele

- **Sans lui** marchent `liens_reels.py` en entier, et toutes les demandes qui partent d'un numéro (W…). Il ne sert qu'à lire un texte : « les publications les plus proches de mon
  idée ». La liste est dans `FORMAT.md`, partie 8. Aucune demande ne le télécharge d'elle-même.
- C'est à toi de lancer cette commande, jamais à un agent : elle va en ligne et prend 2,3 Go. Elle refuse quand elle voit qu'un agent la lance ; elle ne le voit pas toujours.
- Il vient de chez son auteur, sur huggingface.co : `intfloat/multilingual-e5-large`, de Liang Wang et ses coauteurs, licence déclarée MIT. Nous ne le rediffusons pas. La version est
  fixée, et chaque fichier est comparé à son empreinte avant de servir. Une coupure se reprend, et un fichier abîmé se répare : relancer la même commande.
- Il est rangé dans `brut/_modeles/hub/models--intfloat--multilingual-e5-large`, à côté du dossier `cosmos` (ailleurs si la variable `HF_HUB_CACHE`, ou `HF_HOME`, est posée). Pour l'enlever, effacer ce dossier.

## D'où viennent les données, et ce qui n'y est pas

    python cosmos/portable.py sources

- Les publications viennent d'OpenAlex (CC0). S'y ajoutent des fiches récoltées ailleurs : thèses, projets, essais. Une fiche n'est dans l'édition que si sa source permet par écrit de la
  rediffuser. `SOURCES.md`, dans le dossier de l'édition, nomme chaque source, sa licence et la mention qu'elle demande.
- Les autres fiches sont restées dehors ; le même fichier dit combien, de quelles sources et pourquoi. **Une fiche qui manque ici n'est pas absente du cosmos** : les réponses le rappellent.
- Dans les titres, les adresses mail et les numéros de téléphone sont remplacés par « [adresse retirée] » et « [numéro retiré] ». La règle en laisse passer :
  quelques adresses écrites de travers, et de l'ordre de 4 000 numéros, presque tous de publicité (`FORMAT.md`, partie 9).

## Trois exemples

Réponses de l'édition `cosmos-2026-12`, copiées d'un essai fait le 24/12/2026 avec la base seule sur le disque. Les temps sont ceux de cet essai, fait sans passer par internet : les tiens dépendront de ta liaison.
Chaque réponse tient sur une ligne ; « […] » marque ce qui est coupé ici. Refaites plus tard, les mêmes demandes ne lisent plus rien en ligne.
Ces exemples parlent du prix de l'électricité ; les mêmes commandes servent pour les notions de tous les autres domaines.

**Ces deux notions ont-elles déjà été reliées ?** Oui : deux publications portent les deux, la première en 2013. (4 s, 0,1 Mo lu en ligne)

    python cosmos/liens_reels.py lien "electricity price" "queueing theory"

    {"requete": "lien", "a": {"cle": "K511136", "nom": "electricity prices", "n": 19185, […]}, "b": {"cle": "K1393090", "nom": "queueing theory", "n": 15739, […]},
     "n": 2, "premiere_annee": 2013, […] "par_annee": {"2013": 1, "2025": 1}, […] "exemples": [{"id": "W2109663130", "annee": 2013, "cites": 6, "titre": "Energy aware
     scheduling across ‘green’ cloud data centres"}, […]], […] "preuve": {"edition": "a517e59107794e9d5cdd0059d534b3d6", […]}}

**À quoi le prix de l'électricité n'a-t-il jamais été relié, hors de son domaine ?** Le premier de la liste : les émissions de l'aviation, qui partagent avec lui trois notions, dont
« carbon pricing ». (3 s, 1,4 Mo)

    python cosmos/liens_reels.py absents "electricity price" --loin

    {"requete": "absents", […] "comptes": "exacts", "max_liens": 0, […] "resultats": [{"cle": "K140408", "nom": "aviation emissions", "n": 9798, "champ": "Environmental Science",
     […] "n_avec_x": 0, "intermediaires": [{"cle": "K234967", "nom": "carbon pricing", […] "n_avec_x": 415, "n_avec_candidat": 432}, […]]}, […]], […]}

**Par quel chemin passe-t-on de l'un à l'autre ?** Cinq maillons, chacun porté par des milliers de publications. (14 s, 2,2 Mo)

    python cosmos/liens_reels.py chaine "electricity price" "queueing theory"

    {"requete": "chaine", […] "chemin": [{[…] "nom": "electricity prices", […]}, {[…] "nom": "Electric Power System Optimization", […]}, {[…] "nom": "Power System Reliability and
     Maintenance", […]}, {[…] "nom": "Reliability and Maintenance Optimization", […]}, {[…] "nom": "Advanced Queuing Theory Analysis", […]}, {[…] "nom": "queueing theory", […]}],
     […] "n_direct": 2, […]}

« electricity price » n'est pas une notion de la carte : l'outil a pris « electricity prices » et le dit dans `avertissement`. Lire ce champ avant de croire une réponse.

D'autres demandes, mêmes règles (`python cosmos/liens_reels.py --help` les donne toutes) :

| Question | Commande |
|---|---|
| Comment s'appelle cette notion dans la carte ? | `python cosmos/liens_reels.py trouver "queueing"` |
| À quoi est-elle le plus reliée ? | `python cosmos/liens_reels.py voisins "queueing theory"` |
| Que cite une publication ? Qui la cite ? | `python cosmos/liens_reels.py cite W…`, `python cosmos/liens_reels.py citee W…` |
| Un domaine lit-il l'autre ? Par année | `python cosmos/liens_reels.py flux "electricity price" "queueing theory"` |
| Les liens absents, avec les citations entre les deux bouts | `python cosmos/liens_reels.py absents_cit "electricity price" --loin` |
| Les publications les plus proches d'une idée, par le sens | `python cosmos/moteur.py chercher "mon idée, en anglais"` |

Une demande est lente partout : `moteur.py region`, qui parcourt les 312 millions de publications. Elle prend quelques minutes, et seulement avec l'édition entière sur le disque.

## Lire une réponse

- **« n = 0 »** : aucune publication de cette édition ne porte les deux notions. Cela ne veut pas dire que personne ne l'a fait : les mêmes idées
  s'écrivent avec d'autres mots, et la carte n'a pas tout. Essayer les variantes, puis chercher en ligne.
- **« pas encore dans cette édition »** : la partie qu'il faudrait n'y est pas. Ce n'est pas un zéro.
- **Les numéros** : W… (publication) et T… (thème) viennent d'OpenAlex et restent les mêmes d'une édition à l'autre. K… (mot), M… (fiche récoltée), S… (sujet) et G… (groupe) ne valent
  que pour l'édition qui les a donnés : d'une édition à l'autre, citer le nom ou le titre.
- **Une erreur de lecture** (connexion coupée, fichier abîmé) s'affiche comme une erreur. Jamais comme un zéro ni comme une liste vide.

## Prouver une réponse à quelqu'un d'autre

Chaque réponse porte un champ `preuve` (sauf `moteur.py etat` et `chercher --relire`) : l'empreinte de l'édition, la demande, l'empreinte de la réponse et les morceaux lus. Mettre la
réponse dans un fichier, en ajoutant `> FICHIER` au bout de la commande ; n'importe qui la rejoue :

    python cosmos/portable.py rejouer FICHIER

Une exception : la réponse d'une demande de `moteur.py` qui contient un texte ne suffit pas. Ajouter `--preuve FICHIER` à la demande : ce fichier-là se rejoue, sans modèle de langue. Il
déclare les nombres que le modèle a tirés du texte ; celui qui rejoue contrôle la recherche, pas ces nombres.

La commande répond « identique », « différente », ou dit quelle édition il faut installer.

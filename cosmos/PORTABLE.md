# Le cosmos sur votre ordinateur

Le cosmos est une carte de 312 millions de publications : quelles notions ont déjà été reliées, depuis quand, et lesquelles ne l'ont jamais été.
L'édition portable contient toutes ces publications et tous leurs liens. Votre machine n'en garde qu'une petite partie ; le reste se lit par morceaux, au moment où une demande en a
besoin. Les commandes et les réponses sont les mêmes que sur la grande machine où la carte a été faite.

## Ce qu'il faut

- Windows, Linux ou macOS, et Python 3.10 ou plus récent.
- Pour savoir ce qui a déjà été relié (`liens_reels.py`, et dans SONDE `link`, `lack`, `chain`, `co`, `kw`, `docs`), trois bibliothèques gratuites :
  `python -m pip install numpy pyarrow duckdb`.
- Pour chercher par le sens ou par les mots (`moteur.py`, et le reste de SONDE), deux de plus : `python -m pip install torch transformers`.
- Une demande de `moteur.py` qui contient un texte à lire veut en plus un modèle de langue de 2,3 Go : voir « Le modèle de langue », plus bas. Tout le reste marche sans.
- Sous Linux et macOS, écrire `python3` au lieu de `python` dans toutes les commandes de ce guide. Ubuntu et Debian refusent `pip install` dans leur Python : créer d'abord un
  environnement à part, `python3 -m venv ~/cosmos-venv`, puis écrire `~/cosmos-venv/bin/python` partout à la place de `python`.
- S'il manque quelque chose, la commande s'arrête et dit quoi installer.
- Place sur le disque : 0,5 Go pour la base, qui suffit pour tout demander en ligne ; 83 Go pour l'édition entière (`cosmos-2026-12`).
- Mémoire : 1,3 Go au plus pour les demandes sans texte à lire (`liens_reels.py`), 2,6 Go pour celles de `moteur.py` qui partent d'une publication. Une demande de `moteur.py` qui contient
  un texte garde 4 Go : il faut un ordinateur de 8 Go. S'il ne reste pas assez de mémoire, le programme le dit avant de charger le modèle, et n'en fait rien.
  Sous macOS, installer aussi `psutil` : sans lui, le programme n'y voit pas ce qui reste de mémoire.
- Ni carte graphique, ni compte.

## Installer

    python cosmos/portable.py installer ADRESSE --empreinte EMPREINTE

ADRESSE est celle du dépôt où l'édition est rangée, ou un dossier de votre disque. EMPREINTE désigne cette édition-là et pas une autre : si un seul
fichier a changé, l'installation refuse. Sans empreinte, l'édition est crue sur parole : prendre l'empreinte ailleurs que chez qui donne les fichiers.

- Sans rien de plus, seule la base est téléchargée ; le reste sera lu à la demande, et gardé pour la fois suivante.
- Avec `--tout`, l'édition entière est copiée sur le disque : plus aucune connexion ensuite.
- Une installation interrompue reprend où elle s'était arrêtée : relancer la même commande.
- Ce que le programme envoie à un site, pour l'édition comme pour le modèle de langue : le nom du fichier, la plage d'octets voulue, et son propre nom, `edition-portable/1`. Rien sur vous.
  Les plages lues peuvent laisser deviner quelle notion vous regardez ; avec `--tout`, plus rien n'est demandé ensuite.

## Vérifier

    python cosmos/portable.py verifier

Cette commande relit tout ce qui est sur le disque, le compare aux empreintes, puis contrôle le contenu de chaque bloc. À faire une fois par édition. `python cosmos/portable.py tailles` dit ce qui est ici et ce qui est
lu au loin.

## Le modèle de langue (facultatif)

    python cosmos/portable.py modele

- **Sans lui** marchent `liens_reels.py` en entier, et toutes les demandes qui partent d'un numéro (W…). Il ne sert qu'à lire un texte : « les publications les plus proches de mon
  idée ». La liste est dans `FORMAT.md`, partie 8. Aucune demande ne le télécharge d'elle-même.
- C'est à vous de lancer cette commande, jamais à un agent : elle va en ligne et prend 2,3 Go.
- Il vient de chez son auteur, sur huggingface.co : `intfloat/multilingual-e5-large`, de Liang Wang et ses coauteurs, licence déclarée MIT. Nous ne le rediffusons pas. La version est
  fixée, et chaque fichier est comparé à son empreinte avant de servir. Une coupure se reprend : relancer la même commande.
- Il est rangé dans `brut/_modeles/hub/models--intfloat--multilingual-e5-large`, à côté du dossier `cosmos` (ailleurs si la variable `HF_HOME` est posée). Pour l'enlever, effacer ce dossier.

## D'où viennent les données, et ce qui n'y est pas

    python cosmos/portable.py sources

- Les publications viennent d'OpenAlex (CC0). S'y ajoutent des fiches récoltées ailleurs : thèses, projets, essais. Une fiche n'est dans l'édition que si sa source permet par écrit de la
  rediffuser. `SOURCES.md`, dans le dossier de l'édition, nomme chaque source, sa licence et la mention qu'elle demande.
- Les autres fiches sont restées dehors ; le même fichier dit combien, de quelles sources et pourquoi. **Une fiche qui manque ici n'est pas absente du cosmos** : les réponses le rappellent.
- Dans les titres, les adresses mail et les numéros de téléphone sont remplacés par « [adresse retirée] » et « [numéro retiré] ». La règle en laisse passer :
  quelques adresses écrites de travers, et de l'ordre de 4 000 numéros, presque tous de publicité (`FORMAT.md`, partie 9).

## Trois exemples

Réponses de l'édition `cosmos-2026-12`, copiées d'un essai fait le 24/12/2026 avec la base seule sur le disque ; le reste venait d'un dépôt d'essai, sur la même machine, qui attendait
60 millièmes de seconde avant chaque réponse. Chaque réponse tient sur une ligne ; « […] » marque ce qui est coupé ici. Refaites plus tard, les mêmes demandes ne lisent plus rien en ligne.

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
| Comment s'appelle cette notion dans la carte ? | `liens_reels.py trouver "queueing"` |
| À quoi est-elle le plus reliée ? | `liens_reels.py voisins "queueing theory"` |
| Que cite une publication ? Qui la cite ? | `liens_reels.py cite W…`, `liens_reels.py citee W…` |
| Un domaine lit-il l'autre ? Par année | `liens_reels.py flux "electricity price" "queueing theory"` |
| Les liens absents, avec les citations entre les deux bouts | `liens_reels.py absents_cit "electricity price" --loin` |
| Les publications les plus proches d'une idée, par le sens | `moteur.py chercher "mon idée, en anglais"` |

Une demande est lente partout : `moteur.py region`, qui parcourt les 312 millions de publications. Elle prend quelques minutes, et seulement avec l'édition entière sur le disque.

## Lire une réponse

- **« n = 0 »** : aucune publication de cette édition ne porte les deux notions. Cela ne veut pas dire que personne ne l'a fait : les mêmes idées
  s'écrivent avec d'autres mots, et la carte n'a pas tout. Essayer les variantes, puis chercher en ligne.
- **« pas encore dans cette édition »** : la partie qu'il faudrait n'y est pas. Ce n'est pas un zéro.
- **Les numéros** : W… (publication) et T… (thème) viennent d'OpenAlex et restent les mêmes d'une édition à l'autre. K… (mot), M… (fiche récoltée), S… (sujet) et G… (groupe) ne valent
  que pour l'édition qui les a donnés : d'une édition à l'autre, citer le nom ou le titre.
- **Une erreur de lecture** (connexion coupée, fichier abîmé) s'affiche comme une erreur. Jamais comme un zéro ni comme une liste vide.

## Prouver une réponse à quelqu'un d'autre

Chaque réponse porte un champ `preuve` : l'empreinte de l'édition, la demande, l'empreinte de la réponse et les morceaux lus. Mettre la réponse dans un
fichier ; n'importe qui la rejoue :

    python cosmos/portable.py rejouer FICHIER

Pour une demande de `moteur.py` qui contient un texte, ajouter `--preuve FICHIER` à la demande : ce fichier-là se rejoue sans modèle de langue. Il déclare
les nombres que le modèle a tirés du texte ; celui qui rejoue contrôle la recherche, pas ces nombres.

La commande répond « identique », « différente », ou dit quelle édition il faut installer.

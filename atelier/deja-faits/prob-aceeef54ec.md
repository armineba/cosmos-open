# Le charbon en tas s'abîme : stock publié, stock utilisable

- format : 1
- identifiant : prob-aceeef54ec
- cible A : coal consumption [K307072]
- source B : coal spontaneous combustion [K307607]
- intermédiaires : bituminous coal [K182481] ; anthracite [K92110]
- publications communes : 0
- attendues au hasard : 0,082
- citations entre A et B : 162
- tri : 1
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Le charbon gardé en tas s'oxyde, s'échauffe et peut prendre feu tout seul. Le stock publié d'une centrale est-il donc plus grand que ce qu'elle peut vraiment brûler, et le prix à payer pour en avoir tout de suite monte-t-il plus tôt que prévu ?

## Question in English

Coal kept in piles oxidises, heats up and can ignite by itself. Do published stockpiles overstate the coal a plant can really burn, so that the premium for immediate availability rises earlier than expected?

## Pourquoi

Contrainte physique de stockage : le charbon en tas s'oxyde et s'échauffe, on ne peut pas le garder sans limite. Le côté marché n'est jamais relié.

Hypothèse du lecteur, écrite avant tout essai : le stock réellement utilisable d'une centrale vieillit plus vite par temps chaud et avec un charbon peu évolué : le stock publié surestimerait la réserve, et la prime de disponibilité monterait plus tôt.

## Déjà connu

Les 2 publications communes trouvées avec des mots voisins sont hors sujet. L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,082 attendue au hasard (5 837 publications pour A, 4 393 pour B).
- Citations entre les deux bouts : 162.
- Variantes de mots contrôlées : consommation, prix, marché et offre de charbon × combustion spontanée, auto-échauffement, oxydation : 2 publications communes (hors sujet), pour 16 441 et 22 531.
- Attendues au hasard pour ces variantes : 1 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 1 attendue au hasard, l'absence ne prouve que peu de chose.
- Ponts : bituminous coal (112 publications avec A, 104 avec B) ; anthracite (66 publications avec A, 73 avec B).

## Réserve

Les deux bouts sont dans la science du charbon et se citent (162 citations) : ce n'est lointain que par rapport au marché.

## Comment tester

inconnu

## À lire

- W1574187585 (2014) « Coal, Smoke, and Death: Bituminous Coal and American Home Heating »
- W3037491149 (2020) « Strategy on coal consumption and GHGs emission analysis based on the LEAP model: a case study »
- W2946080362 (2019) « Correlation analysis of the functional groups and exothermic characteristics of bituminous coal molecules during high-temperature oxidation »
- W2938572754 (2019) « A method for evaluating the spontaneous combustion of coal by monitoring various gases »

## Sources

- Projet COSMOS, `brut/_cosmos/predicteur/pistes_ef_relues.json`, rang 46 (hors dépôt)
- Projet COSMOS, rapport `liens-reels.md` du 2026-12-22, partie « Pistes pour les chasseurs »

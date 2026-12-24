# Des algorithmes choisissent les nouvelles : les prix bougent-ils plus fort ?

- format : 1
- identifiant : prob-baa8bab9aa
- cible A : news effects [K1144527]
- source B : algorithmic curation [K63732]
- intermédiaires : news consumption [K1144472] ; news reception [K1144659]
- publications communes : 0
- attendues au hasard : 0,01
- citations entre A et B : 19
- tri : 2
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Si des algorithmes choisissent les nouvelles que lisent les investisseurs, réagissent-ils davantage tous ensemble ? Les prix bougent-ils alors plus fort ?

## Question in English

If algorithms choose the news investors read, do investors react more in unison? Do prices then move more sharply?

## Pourquoi

Mécanisme clair : la même nouvelle montrée à tous au même moment crée des ordres dans le même sens.

Hypothèse du lecteur, écrite avant tout essai : une nouvelle mise en avant ferait bouger le prix plus fort, puis il reviendrait en partie.

## Déjà connu

Le lien est en train de se faire : 9 publications communes, dont quatre de 2025 et 2026 sur les réseaux sociaux et les petits investisseurs. L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,01 attendue au hasard (1 231 publications pour A, 2 639 pour B).
- Citations entre les deux bouts : 19.
- Variantes de mots contrôlées : réaction du marché, attention et sentiment des investisseurs, rendements × tri par algorithme, bulles de filtre, recommandation de nouvelles : 9 publications communes (5 attendues au hasard), dont quatre de 2025 et 2026 sur les réseaux sociaux et les petits investisseurs.
- Ponts : news consumption (29 publications avec A, 89 avec B) ; news reception (9 publications avec A, 5 avec B).

## Réserve

Les données de tri sont rarement publiques. Les deux bouts se citent (19 citations).

## Comment tester

inconnu

## À lire

- W2066584965 (1990) « Television News and the Informed Public: An Information-Processing Approach »
- W4210416522 (2021) « Social Media Information Environments and Their Implications for the Uses and Effects of News: The PINGS Framework »
- W3133423348 (2021) « The echo chamber effect on social media »
- W3134323617 (2021) « Social Media, News Consumption, and Polarization: Evidence from a Field Experiment »

## Sources

- Projet COSMOS, `brut/_cosmos/predicteur/pistes_coeur_2_relues_2026-12-22.json`, rang 78 (hors dépôt)

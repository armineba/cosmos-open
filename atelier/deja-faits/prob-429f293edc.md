# Des microbes mangent l'hydrogène stocké sous terre

- format : 1
- identifiant : prob-429f293edc
- cible A : seasonal energy storage [K1506801]
- source B : microbial hydrogen consumption [K1051527]
- intermédiaires : underground hydrogen storage [K1776305] ; salt caverns [K1486350] ; depleted gas reservoirs [K429036]
- publications communes : 0
- attendues au hasard : 0,00038
- citations entre A et B : 44
- tri : 1
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Sous terre, des microbes consomment une partie de l'hydrogène stocké, et la perte grandit avec le temps. Au bout de combien de temps ne vaut-il plus la peine de le garder, même si le prix est bien plus haut une saison plus tard ?

## Question in English

Underground, microbes consume part of the stored hydrogen, and the loss grows with time. After how long does holding it stop paying, even when the seasonal price gap is large?

## Pourquoi

Contrainte physique de stockage : des microbes consomment l'hydrogène stocké et produisent du méthane ou du sulfure. La perte grandit avec la durée ; les calculs de valeur du stockage n'en parlent pas.

Hypothèse : une perte qui dépend du temps agit comme un taux d'intérêt propre au site. Au-delà d'une certaine durée, garder l'hydrogène ne paie plus, même si l'écart de prix entre saisons est grand.

## Déjà connu

Pour le gaz naturel en aquifère, le sulfure est connu depuis 1979. Sur 13 publications communes, une seule parle de faisabilité économique (aquifères, 2025). L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,00038 attendue au hasard (1 102 publications pour A, 109 pour B).
- Citations entre les deux bouts : 44.
- Variantes de mots contrôlées : marché, prix et coût de l'hydrogène, marché du gaz et de l'électricité, arbitrage, options réelles, stockage saisonnier, stockage de gaz × microbes consommateurs d'hydrogène, méthanogènes, bactéries sulfato-réductrices : 13 publications communes (5 attendues au hasard), 12 de géologie ou de microbiologie et une seule de faisabilité économique (aquifères, 2025).
- Ponts : underground hydrogen storage (31 publications avec A, 56 avec B) ; salt caverns (20 publications avec A, 15 avec B) ; depleted gas reservoirs (12 publications avec A, 11 avec B).

## Réserve

Horizon long : il n'y a pas de marché liquide de l'hydrogène. Les deux bouts se citent (44 citations).

## Comment tester

inconnu

## À lire

- « Large-Scale Hydrogen Storage in Deep Saline Aquifers: Multiphase Flow, Geochemical–Microbial Interactions, and Economic Feasibility » (2025), https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12654327/ (trouvé par le contrôle)
- W3000175194 (2020) « Seasonal energy storage for zero-emissions multi-energy systems via underground hydrogen storage »
- W3025010539 (2020) « Feasibility analysis of utilising underground hydrogen storage facilities in integrated energy system: Case studies in China »
- W3120344562 (2021) « Microbial side effects of underground hydrogen storage – Knowledge gaps, risks and opportunities for successful implementation »
- W2041811301 (2015) « Mathematical modeling of unstable transport in underground hydrogen storage »

## Sources

- Lecture de la carte COSMOS du 2026-12-21

# Bulletins d'aéroport et erreurs de prévision du vent

- format : 1
- identifiant : prob-06f4dfe0c9
- cible A : wind energy potential [K1853476]
- source B : airport meteorology [K58286]
- intermédiaires : wind shear [K1853777] ; seasonal wind variability [K1507214]
- publications communes : 0
- attendues au hasard : 0,029
- citations entre A et B : 10
- tri : 1
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Les aéroports publient des bulletins sur le vent et le brouillard, écrits et corrigés par des prévisionnistes. Une correction de bulletin annonce-t-elle que la prévision éolienne ou solaire est fausse, avant que les modèles météo soient mis à jour ?

## Question in English

Airports publish wind and fog bulletins written and corrected by forecasters. Does a bulletin correction reveal an error in wind or solar power forecasts before weather models are updated?

## Pourquoi

Même phénomène mesuré par deux métiers : le cisaillement du vent près du sol. Les bulletins d'aéroport sont publics, horodatés et écrits par des prévisionnistes.

Hypothèse : une alerte ou une correction de bulletin d'aéroport (vent, brouillard) annoncerait une erreur de la prévision éolienne ou solaire avant la mise à jour des modèles.

## Déjà connu

Se servir du vent mesuré aux aéroports pour estimer un site éolien est déjà fait (Canada, 2011). L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,029 attendue au hasard (9 917 publications pour A, 924 pour B).
- Citations entre les deux bouts : 10.
- Variantes de mots contrôlées : prévision et potentiel éolien × météo d'aéroport, brouillard, cisaillement à basse altitude : 0 publication commune, pour 20 362 et 2 645 ; ressource éolienne × aéroports au sens large : 4.
- Attendues au hasard pour ces variantes : 0,17 (calcul : produit des deux nombres divisé par 312 280 206 publications).
- Lecture : 0,17 attendue au hasard, l'absence ne prouve rien à elle seule.
- Ponts : wind shear (131 publications avec A, 88 avec B) ; seasonal wind variability (145 publications avec A, 6 avec B).

## Réserve

La nouveauté serait seulement l'usage à court terme. Le second intermédiaire est mince : 6 publications avec B.

## Comment tester

inconnu

## À lire

- « The smoother the better? A comparison of six post-processing methods to improve short-term offshore wind power forecasts in the Baltic Sea » (2021), https://doi.org/10.5194/wes-6-1205-2021 (trouvé par le contrôle)
- W2481675536 (2018) « Wind Energy: Renewable Energy and the Environment »
- W2066552072 (2014) « Wind power potential assessment of 12 locations in western Himalayan region of India »
- W2073708598 (1982) « The Joint Airport Weather Studies Project »
- W2806295755 (2018) « Wind Hazard and Turbulence Monitoring at Airports with Lidar, Radar, and Mode-S Downlinks: The UFO Project »

## Sources

- Lecture de la carte COSMOS du 2026-12-21

# Sol sec, air plus chaud et pointe du soir

- format : 1
- identifiant : prob-ce2e2ba36f
- cible A : solar radiation modeling [K1580372]
- source B : vapor pressure deficit [K1801728]
- intermédiaires : solar radiation [K1580341] ; global radiation [K688035] ; diffuse radiation [K444352]
- publications communes : 0
- attendues au hasard : 0,065
- citations entre A et B : 71
- tri : 1
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Après plusieurs semaines sèches, le sol n'a plus d'eau à évaporer et l'air chauffe davantage. La température, la climatisation et la pointe de consommation du soir dépassent-elles alors les prévisions ?

## Question in English

After several dry weeks, soils have no water left to evaporate and the air heats up more. Do temperature, air conditioning and the evening demand peak then exceed forecasts?

## Pourquoi

Mécanisme physique, pas vocabulaire : le même ciel clair donne le rayonnement et assèche l'air et le sol. Un sol sec n'évapore plus, donc l'énergie reçue chauffe l'air. Les agronomes le mesurent, les prévisionnistes de charge non.

Hypothèse du lecteur, écrite avant tout essai : après plusieurs semaines sèches, la température de l'après-midi dépasserait la prévision, donc la climatisation aussi, un jour où le solaire produit déjà beaucoup : l'erreur porterait sur la pointe du soir, quand le soleil baisse.

## Déjà connu

Le lien entre sol sec et canicule est bien connu des météorologues. Aucune des 14 publications communes trouvées ne parle de l'effet du sol sec sur la charge du réseau ou sur le prix. L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,065 attendue au hasard (1 691 publications pour A, 11 918 pour B).
- Citations entre les deux bouts : 71.
- Variantes de mots contrôlées : demande, prévision de charge, marché et prix de l'électricité, pointe × déficit de vapeur, humidité du sol, couplage sol-atmosphère, sécheresse éclair, demande évaporative : 14 publications communes au lieu de 69 attendues au hasard ; les 14 titres lus parlent de serres, d'irrigation, de nivellement, de câbles enterrés ou de climat, aucun de l'effet du sol sec sur la charge du réseau ou sur le prix (vaut aussi pour le rang 79).
- Ponts : solar radiation (113 publications avec A, 688 avec B) ; global radiation (178 publications avec A, 110 avec B) ; diffuse radiation (126 publications avec A, 60 avec B).

## Réserve

Mécanisme proposé par le lecteur du tri à partir des intermédiaires. La nouveauté serait seulement l'usage sur la charge et le prix. Les deux bouts se citent (71 citations).

## Comment tester

inconnu

## À lire

- W4241279432 (2008) « Modeling Solar Radiation at the Earth’s Surface »
- W1582450370 (2011) « Solar Radiation in the Mcmurdo Dry Valleys, Antarctica »
- W2133178875 (2002) « Seasonality in CO2 and H2O flux at an eastern Amazonian rain forest »
- W2098488809 (2000) « A generic model of forest canopy conductance dependent on climate, soil water availability and leaf area index »

## Sources

- Projet COSMOS, `brut/_cosmos/predicteur/pistes_coeur_relues_2026-12-22.json`, rang 43 (hors dépôt)
- Projet COSMOS, rapport `liens-reels.md` du 2026-12-22, partie « Pistes pour les chasseurs »

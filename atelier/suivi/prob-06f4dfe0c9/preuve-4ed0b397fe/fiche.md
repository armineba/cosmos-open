Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## ef-186 — bulletins d'aéroport et erreur de prévision éolienne

- **Verdict : `variante étroite neuve`**

**Ce que j'ai trouvé.** La question large — corriger une prévision éolienne de court terme avec des
observations météo locales — est un champ bien installé, que le métier appelle **post-traitement**
(*post-processing*, ou *statistical calibration*) des prévisions.

1. *The smoother the better? A comparison of six post-processing methods to improve short-term
   offshore wind power forecasts in the Baltic Sea* (2021) — doi:10.5194/wes-6-1205-2021. Compare six
   méthodes de correction d'une prévision de production éolienne, calées sur des mesures locales
   (lidar, pas aéroport).
2. Documentation officielle du geste lui-même, côté aviation : *NWS Instruction 10-813, Terminal
   Aerodrome Forecasts* et la leçon « Amendments » du centre de formation du service météo américain
   — https://training.weather.gov/nwstc/aviation/TAF/lesson6/index.html. On y lit les critères qui
   déclenchent une correction de bulletin et le codage AAA/AAB/AAC des corrections successives.
   C'est une source de données publique, horodatée, exploitable — mais ce sont des règles de métier,
   pas une étude.

Ce que je **n'ai pas** trouvé : aucune étude qui se serve d'une **correction de bulletin
d'aéroport** (TAF amendé, alerte vent ou brouillard) comme signal avancé d'une erreur de prévision
éolienne ou solaire, ni comme signal de marché. Trois requêtes, rien. Le lien est systématiquement
fait avec des observations brutes (vent mesuré, assimilation) et jamais avec l'acte humain de
corriger un bulletin.

**Requêtes exactes.**
- `METAR TAF airport observations wind power forecast error short-term correction`
- `TAF amendment frequency indicator forecast uncertainty aviation forecaster amended terminal forecast`
- `aviation weather warning as leading indicator of day-ahead renewable forecast error electricity imbalance price`

**Question réécrite.** Quand un prévisionniste d'aéroport corrige son bulletin, est-ce que cela
annonce, avant la mise à jour des modèles, que la prévision de production du parc voisin est fausse ?

**Ce que je n'ai pas pu vérifier.** Google Scholar n'a pas été interrogé directement (pas de page de
résultats accessible sans risque de blocage automatique) ; je n'ai donc vu que ce que le moteur
généraliste remonte. Je n'ai pas vérifié la densité réelle du réseau d'aéroports près des parcs
éoliens, ni si les bulletins corrigés sont archivés assez longtemps pour une étude. Le rapport NOAA
sur le *Wind Forecast Improvement Project* est apparu dans les résultats mais je n'ai pas pu en
lire le titre exact : je ne le cite donc pas.



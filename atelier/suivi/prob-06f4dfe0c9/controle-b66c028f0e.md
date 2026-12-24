# Correction d'un bulletin d'aéroport comme signal d'erreur de prévision éolienne

- format : 1
- identifiant : controle-b66c028f0e
- problématique : prob-06f4dfe0c9
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-4ed0b397fe

## Sources interrogées

Moteur de recherche généraliste (22/12/2026) ; arXiv ; PMC ; Copernicus (wes) ; dépôts universitaires ; documents de régulateurs ; training.weather.gov. Google Scholar : non interrogé directement, pas de page de résultats accessible sans risque de blocage automatique. Aucun compte, aucun accès payant.

## Requêtes

- METAR TAF airport observations wind power forecast error short-term correction
- TAF amendment frequency indicator forecast uncertainty aviation forecaster amended terminal forecast
- aviation weather warning as leading indicator of day-ahead renewable forecast error electricity imbalance price

## Trouvé

- La question large — corriger une prévision éolienne de court terme avec des observations météo locales — est un champ bien installé, que le métier appelle post-traitement (« post-processing », ou « statistical calibration ») des prévisions.
- The smoother the better? A comparison of six post-processing methods to improve short-term offshore wind power forecasts in the Baltic Sea (2021), doi:10.5194/wes-6-1205-2021 : compare six méthodes de correction d'une prévision de production éolienne, calées sur des mesures locales (lidar, pas aéroport) — c'est le champ large, déjà constitué.
- Documentation officielle du geste lui-même, côté aviation : NWS Instruction 10-813, Terminal Aerodrome Forecasts, et la leçon « Amendments » du centre de formation du service météo américain, https://training.weather.gov/nwstc/aviation/TAF/lesson6/index.html : on y lit les critères qui déclenchent une correction de bulletin et le codage AAA/AAB/AAC des corrections successives ; source de données publique, horodatée, exploitable — mais ce sont des règles de métier, pas une étude.

## Ce qui reste neuf

Quand un prévisionniste d'aéroport corrige son bulletin, est-ce que cela annonce, avant la mise à jour des modèles, que la prévision de production du parc voisin est fausse ? Aucune étude trouvée ne se sert d'une correction de bulletin d'aéroport (TAF amendé, alerte vent ou brouillard) comme signal avancé d'une erreur de prévision éolienne ou solaire, ni comme signal de marché : trois requêtes, rien. Le lien est systématiquement fait avec des observations brutes (vent mesuré, assimilation) et jamais avec l'acte humain de corriger un bulletin.

## Limites

Google Scholar n'a pas été interrogé directement (pas de page de résultats accessible sans risque de blocage automatique) : seul ce que remonte le moteur généraliste a été vu. La densité réelle du réseau d'aéroports près des parcs éoliens n'a pas été vérifiée, ni si les bulletins corrigés sont archivés assez longtemps pour une étude. Le rapport NOAA sur le Wind Forecast Improvement Project est apparu dans les résultats mais son titre exact n'a pas pu être lu : il n'est donc pas cité. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.

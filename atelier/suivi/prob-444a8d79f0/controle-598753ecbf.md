# Durée restante d'une période sans vent par un modèle de survie

- format : 1
- identifiant : controle-598753ecbf
- problématique : prob-444a8d79f0
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-457cd540f3

## Sources interrogées

Moteur de recherche web généraliste, deux requêtes (22/12/2026) ; API OpenAlex, deux requêtes directes, gratuite, sans compte ni clé (22/12/2026), dont une qui ne renvoie que 8 documents, sans rapport ; arXiv.

## Requêtes

- survival analysis duration low wind events Dunkelflaute persistence hazard
- energy drought duration statistics wind lull persistence forecasting electricity prices
- time-to-event model wind calm spell duration covariates weather regime survival
- survival analysis electricity price spike duration renewable energy drought Cox hazard
- OpenAlex : survival analysis duration wind power lull Dunkelflaute (8 résultats)
- OpenAlex : Weibull hazard model duration of low wind speed periods energy

## Trouvé

- Le champ large existe et a un nom bien à lui : « Dunkelflaute », et en anglais « renewable energy drought » / « wind drought » / « energy drought ». Il mesure déjà fréquence, durée, période de retour et seuils.
- Measuring the Dunkelflaute: How (not) to analyze variable renewable energy shortage (2024), arXiv:2402.06758, https://arxiv.org/abs/2402.06758 : la mesure même de l'épisode sans vent y est discutée.
- Multi-threshold time series analysis enables characterization of variable renewable energy droughts in Europe (2024-2026), arXiv:2410.00244, https://arxiv.org/abs/2410.00244 : la durée maximale d'un portefeuille mixte baisse de 47 à 64 % par rapport à une technologie seule.
- Assessing the risk of future Dunkelflaute events for Germany using generative deep learning (2026), arXiv:2509.24788, https://arxiv.org/abs/2509.24788 : le risque de ces épisodes est déjà prévu par apprentissage.
- Modeling the Duration of Electricity Price Spikes Using Survival Analysis (2025), Energies 18(19) 5255, DOI 10.3390/en18195255 : estimateur de Kaplan-Meier, et les auteurs disent eux-mêmes que la durée du pic est moins explorée que son amplitude — l'analyse de survie est donc déjà entrée du côté prix.
- Nonhomogeneous hidden semi-Markov models for toroidal data (2023), arXiv:2312.14719, https://arxiv.org/abs/2312.14719 : durées de régime vent/vague modélisées par des régressions à risques proportionnels avec covariables météo, le plus proche du transfert mais sur un autre objet.

## Ce qui reste neuf

Sachant depuis combien de temps une période sans vent dure déjà, et quel temps il fait, peut-on dire mieux qu'une prévision heure par heure si elle finira dans les vingt-quatre heures ? Le transfert précis — un modèle de durée restante, avec covariables qui changent en cours de route, appliqué à la fin d'une période sans vent — n'apparaît nulle part après quatre requêtes.

## Limites

La distinction entre « ce champ calcule déjà des distributions de durée » et « ce champ ne conditionne pas sur l'âge en cours » repose sur les résumés, pas sur la lecture des méthodes. Un travail de praticien trouvé (billet de blog, modèle de Cox sur les épisodes de prix négatifs) n'est pas une publication : mentionné sans être compté. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.

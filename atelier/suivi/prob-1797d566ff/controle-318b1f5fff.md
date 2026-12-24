# Tri des alertes astronomiques appliqué aux premières minutes d'un pic de prix

- format : 1
- identifiant : controle-318b1f5fff
- problématique : prob-1797d566ff
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-883db6c61c

## Sources interrogées

Moteur de recherche général (22/12/2026) ; Crossref, pour les titres et DOI exacts ; arXiv. OpenAlex : a refusé toutes les requêtes (HTTP 429, quota de l'adresse IP épuisé, Retry-After ≈ 11 h). Google Scholar : non interrogé, refuse les robots. Actes de conférence IEEE : payants, non consultés.

## Requêtes

- early classification astronomical transient alert broker machine learning applied to power grid event detection
- early warning classification electricity price spike duration first minutes machine learning real-time
- PMU streaming event detection classification first seconds grid disturbance prioritization alert triage

## Trouvé

- Les deux bouts sont des champs établis, chacun de son côté. En astronomie on parle d'« alert brokers » et d'« early classification of transients » ; en électricité, la détection et la classification d'événements en temps réel sur les données de phaseurs (« PMU event detection and classification ») est un champ à part entière, et l'alerte précoce sur les pics de prix commence à exister.
- Narayan et al., « Machine Learning-based Brokers for Real-time Classification of the LSST Alert Stream », 2018, https://arxiv.org/pdf/1801.07323 : le dispositif astronomique lui-même.
- « Real-time Anomaly Detection and Classification in Streaming PMU Data », 2019, https://arxiv.org/pdf/1911.06316 : la tâche équivalente côté réseau est déjà traitée.
- « Explainable AI-Based Early Warning System for Electricity Price Spikes: Evidence from the Romanian Market », 2026, DOI 10.2478/picbe-2026-0352 : détecte 72,2 % des événements de prix élevé, la variable la plus utile est la prévision de charge résiduelle — l'alerte précoce sur les prix existe déjà.
- « Modeling the Duration of Electricity Price Spikes Using Survival Analysis », Energies, 2025, DOI 10.3390/en18195255 : la durée du pic est déjà modélisée.
- « A Few-Shot LLM Framework for Extreme Day Classification in Electricity Markets », 2026, https://arxiv.org/html/2602.16735v1 : apprentissage sur très peu d'exemples déjà appliqué, mais au pas de la journée, pas de la minute.

## Ce qui reste neuf

Les astronomes savent classer un événement rare avec très peu d'exemples et très peu de points de mesure ; leur façon de faire dit-elle, dès les premières minutes, lesquels des débuts de pic de prix vont durer ? La nouveauté n'est ni la tâche ni l'outil : c'est seulement l'emprunt du dispositif astronomique (hiérarchie de classes, priorité de suivi, apprentissage sur très peu d'exemples positifs), et aucun résultat ne montre ce transfert, ni dans un sens ni dans l'autre.

## Limites

La littérature des exploitants de réseau est en grande partie dans des actes de conférence IEEE payants ; il n'a pas été possible de voir si un centre de conduite emploie déjà une file d'alertes hiérarchisée de ce genre. OpenAlex a refusé toutes les requêtes (HTTP 429) et Google Scholar n'a pas été interrogé. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.

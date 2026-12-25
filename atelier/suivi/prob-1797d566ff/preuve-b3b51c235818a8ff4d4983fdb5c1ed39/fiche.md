Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## Tri des alertes astronomiques → reconnaître un pic de prix à ses premières minutes

**Verdict : déjà fait dans sa forme large ; une variante étroite reste à contrôler.**

Les deux bouts sont des champs établis, chacun de son côté. En astronomie on parle d'**alert brokers**
et d'**early classification of transients** ; en électricité, la détection et la classification
d'événements en temps réel sur les données de phaseurs (**PMU event detection and classification**) est
un champ à part entière, et l'alerte précoce sur les pics de prix commence à exister.

1. Narayan et al., « Machine Learning-based Brokers for Real-time Classification of the LSST Alert
   Stream », 2018 — https://arxiv.org/pdf/1801.07323
2. « Real-time Anomaly Detection and Classification in Streaming PMU Data », 2019 —
   https://arxiv.org/pdf/1911.06316
3. « Explainable AI-Based Early Warning System for Electricity Price Spikes: Evidence from the
   Romanian Market », 2026 — DOI 10.2478/picbe-2026-0352 (détecte 72,2 % des événements de prix élevé ;
   la variable la plus utile est la prévision de charge résiduelle)
4. « Modeling the Duration of Electricity Price Spikes Using Survival Analysis », *Energies*, 2025 —
   DOI 10.3390/en18195255
5. « A Few-Shot LLM Framework for Extreme Day Classification in Electricity Markets », 2026 —
   https://arxiv.org/html/2602.16735v1 (mais au pas de la journée, pas de la minute)

Ce qui reste n'est donc ni la tâche ni l'outil : c'est seulement l'emprunt du dispositif astronomique
(hiérarchie de classes, priorité de suivi, apprentissage sur très peu d'exemples positifs). Aucun
résultat ne montre ce transfert, ni dans un sens ni dans l'autre.

Requêtes exactes :
- `early classification astronomical transient alert broker machine learning applied to power grid event detection`
- `early warning classification electricity price spike duration first minutes machine learning real-time`
- `PMU streaming event detection classification first seconds grid disturbance prioritization alert triage`

Question réécrite : Les astronomes savent classer un événement rare avec très peu d'exemples et très
peu de points de mesure ; leur façon de faire dit-elle, dès les premières minutes, lesquels des débuts
de pic de prix vont durer ?

Pas pu vérifier : la littérature des exploitants de réseau est en grande partie dans des actes de
conférence IEEE payants ; je n'ai pas pu voir si un centre de conduite emploie déjà une file d'alertes
hiérarchisée de ce genre.



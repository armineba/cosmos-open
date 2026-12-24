Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## coeur1-99 — wind speed distribution × time-to-event data

**Verdict : `variante étroite neuve`**

**Ce que j'ai trouvé.** Le champ large existe et a un nom bien à lui : **« Dunkelflaute »**,
et en anglais **« renewable energy drought »** / **« wind drought »** / **« energy
drought »**. Il mesure déjà fréquence, durée, période de retour et seuils.

- *Measuring the Dunkelflaute: How (not) to analyze variable renewable energy shortage*
  (2024), arXiv:2402.06758 — https://arxiv.org/abs/2402.06758
- *Multi-threshold time series analysis enables characterization of variable renewable
  energy droughts in Europe* (2024-2026), arXiv:2410.00244 —
  https://arxiv.org/abs/2410.00244 (la durée maximale d'un portefeuille mixte baisse de
  47 à 64 % par rapport à une technologie seule)
- *Assessing the risk of future Dunkelflaute events for Germany using generative deep
  learning* (2026), arXiv:2509.24788 — https://arxiv.org/abs/2509.24788
- La réserve déjà notée est confirmée du côté prix : *Modeling the Duration of Electricity
  Price Spikes Using Survival Analysis* (2025), Energies 18(19) 5255,
  DOI 10.3390/en18195255 — estimateur de Kaplan-Meier, et les auteurs disent eux-mêmes que
  la durée du pic est moins explorée que son amplitude.
- Le plus proche de notre transfert, mais sur un autre objet : *Nonhomogeneous hidden
  semi-Markov models for toroidal data* (2023), arXiv:2312.14719 —
  https://arxiv.org/abs/2312.14719 — durées de régime vent/vague modélisées par des
  régressions à risques proportionnels avec covariables météo.

Le transfert précis — un modèle de durée restante, avec covariables qui changent en cours
de route, appliqué à la fin d'une période sans vent — n'apparaît nulle part après quatre
requêtes (deux sur le web, deux sur OpenAlex, dont une qui ne renvoie que 8 documents, sans
rapport).

**Requêtes exactes.**
1. `survival analysis duration low wind events Dunkelflaute persistence hazard`
2. `energy drought duration statistics wind lull persistence forecasting electricity prices`
3. `time-to-event model wind calm spell duration covariates weather regime survival`
4. `survival analysis electricity price spike duration renewable energy drought Cox hazard`
5. OpenAlex : `survival analysis duration wind power lull Dunkelflaute` (8 résultats) et
   `Weibull hazard model duration of low wind speed periods energy`

**Question réécrite.** Sachant depuis combien de temps une période sans vent dure déjà, et
quel temps il fait, peut-on dire mieux qu'une prévision heure par heure si elle finira dans
les vingt-quatre heures ?

**Ce que je n'ai pas pu vérifier.** La distinction entre « ce champ calcule déjà des
distributions de durée » et « ce champ ne conditionne pas sur l'âge en cours » repose sur
les résumés, pas sur la lecture des méthodes. Un travail de praticien trouvé (blog de
Tristan Beucher, modèle de Cox sur les épisodes de prix négatifs) n'est pas une
publication : je le mentionne sans le compter.



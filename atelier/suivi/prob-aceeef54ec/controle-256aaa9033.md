# Stock de charbon corrigé du vieillissement du tas et prix du charbon

- format : 1
- identifiant : controle-256aaa9033
- problématique : prob-aceeef54ec
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-8f3ea8757d

## Sources interrogées

Moteur de recherche général (22/12/2026) ; Crossref, pour les titres et DOI exacts ; usea.org ; powermag.com ; eia.gov ; revue Sharif (sjie.journals.sharif.edu). OpenAlex : a refusé toutes les requêtes (HTTP 429, quota de l'adresse IP épuisé, Retry-After ≈ 11 h), non contourné. Google Scholar : non interrogé, refuse les robots. Presse spécialisée payante (Argus, Platts) : inaccessible.

## Requêtes

- coal stockpile spontaneous combustion inventory losses power plant fuel availability
- coal stockpile degradation self-heating effect on coal price scarcity premium
- coal stockpile inventory heating value loss unit commitment dispatch fuel security coal stock days

## Trouvé

- Le champ large s'appelle, dans le métier, « spontaneous combustion / self-heating of coal stockpiles », et l'indicateur de marché s'appelle « days of burn » (stock exprimé en jours de combustion). Les deux existent, séparément, depuis longtemps.
- « Statistical Modeling of Spontaneous Combustion in Industrial-Scale Coal Stockpiles », 2009, DOI 10.1080/15567030802089656 : la combustion spontanée du tas est déjà modélisée.
- « Determination of Spontaneous Combustion in Industrial-scale Coal Stockpiles », 2010, DOI 10.1080/15567030802606129.
- « Assessing and managing spontaneous combustion of coal » (CCC/259, IEA Clean Coal Centre), https://usea.org/sites/default/files/media/Assessing%20and%20managing%20spontaneous%20combustion%20of%20coal%20-%20ccc259_new.pdf (année non vérifiée : la page de garde n'a pas été ouverte).
- « Who Moved My Btus? The Pitfalls of Extended Coal Storage », Power Magazine, https://www.powermag.com/who-moved-my-btus-the-pitfalls-of-extended-coal-storage/ (année non vérifiée) : décrit un tas resté plus de deux ans en place et la perte de pouvoir calorifique qui s'ensuit.
- « Coal stockpiles at U.S. coal power plants » / indicateur days of burn, U.S. EIA, https://www.eia.gov/todayinenergy/detail.php?id=48436 : l'indicateur de marché existe déjà.
- Deux choses entament l'hypothèse : des chiffres de pertes existent déjà (le régulateur indien retient 0,2 % pour les centrales en bouche de mine et 0,8 % ailleurs, alors que les mesures de terrain donnent 1,8 % à 6,6 % par an) ; et il existe au moins un modèle d'engagement de groupes qui intègre l'achat, le stockage et la reprise du charbon avec une pénalité de pouvoir calorifique manquant, revue Sharif, https://sjie.journals.sharif.edu/article_24153_e04f727550ad26170337577bb955a20b.pdf (année non vérifiée).

## Ce qui reste neuf

Quand on corrige le stock annoncé d'une centrale par ce que le tas a perdu en vieillissant, le chiffre corrigé annonce-t-il mieux que le chiffre brut le moment où le charbon devient cher ? La partie « marché » reste absente : aucun des résultats ne relie le vieillissement du tas à un prix ou à une prime de disponibilité.

## Limites

Les deux rapports de l'IEA Clean Coal Centre et l'article de Power Magazine sont sans date visible dans les extraits ; le texte complet de l'article de la revue Sharif n'a pas été lu ; la presse spécialisée payante (Argus, Platts), qui est l'endroit le plus probable pour un lien stock-prix, est inaccessible ; OpenAlex a refusé toutes les requêtes (HTTP 429) et Google Scholar n'a pas été interrogé. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.

# Retirer des recherches sur le chauffage la part due aux journaux

- format : 1
- identifiant : controle-b651e52b5a
- problématique : prob-27176ba3bd
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-e922442344

## Sources interrogées

Moteur de recherche web généraliste (22/12/2026) ; API OpenAlex, interrogée directement, gratuite, sans compte ni clé (22/12/2026) ; arXiv ; medRxiv ; jmir.org. Les revues d'économie de l'énergie n'ont pas été interrogées.

## Requêtes

- infodemiology disentangling media driven search from symptom driven search Google Trends
- Google Trends search volume heating energy demand nowcasting electricity gas consumption
- correcting Google Trends for media coverage news-induced search interest method

## Trouvé

- Les deux bouts sont établis, et la méthode de séparation aussi. Côté santé, le mot du métier est « infodemiology », et la séparation « besoin réel » / « effet des journaux » y est explicitement traitée.
- Assessment of the Impact of Media Coverage on COVID-19-Related Google Trends Data: Infodemiology Study (2020), Journal of Medical Internet Research 22(8) e19611, https://www.jmir.org/2020/8/e19611/ : conclut que les données de recherche sont plus liées à la couverture médiatique qu'à l'épidémie — c'est la séparation elle-même, déjà faite.
- Préprint medRxiv (2021), 10.1101/2021.01.18.21250056 : propose une méthode pour distinguer les recherches liées à la quête d'information générale (médias) de celles liées à une infection réelle.
- Using Google Trends as a proxy for occupant behavior to predict building energy consumption (2021), arXiv:2111.00426, https://arxiv.org/abs/2111.00426 : les recherches internet servent déjà à prévoir la consommation.
- Travail de TU Delft (2022-2023) croisant compteurs communicants de foyers et séries Google Trends quotidiennes pendant la crise énergétique européenne (titre inconnu, adresse inconnue).
- Côté correction, la pratique courante (apparier la série de recherches à une série de volume de presse, tester les décalages, utiliser des mots-témoins) est décrite dans un travail sur les traitements allégués du COVID (medRxiv 2024, 10.1101/2024.11.20.24317650) et une étude PLOS One sur les mots-témoins (titre et année inconnus, adresse inconnue).

## Ce qui reste neuf

Si l'on retire des recherches sur le chauffage la part due aux journaux, obtient-on un signal de la demande d'énergie plus utile que la série brute ? L'application de cette séparation aux recherches « chauffage » ou « coupure » pour un signal de demande d'énergie n'apparaît nulle part. Réserve dite franchement par la fiche : la « méthode des chercheurs en santé » est largement générique et la littérature financière de l'attention sépare déjà couverture de presse et volume de recherche ; la nouveauté porte seulement sur l'objet, pas sur l'outil, et le gain promis est donc probablement petit.

## Limites

Il n'a pas été vérifié que la séparation médias/besoin n'a jamais été appliquée aux séries de gaz ou d'électricité dans la littérature économique : les requêtes ont porté sur la santé et sur l'énergie séparément, pas sur les revues d'économie de l'énergie. Un changement de méthode de collecte de Google Trends au 1er janvier 2022 est signalé par une source de 2024 : il pèse sur toute reproduction. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.

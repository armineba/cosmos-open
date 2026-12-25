# Recherches internet sur le chauffage, sans la part due aux journaux

- format : 1
- identifiant : prob-a31e3fc69e
- cible A : investor attention [K861329]
- source B : infodemiology [K825021]
- intermédiaires : google trends [K694884] ; baidu index [K147543] ; internet search volume [K851582]
- publications communes : 0
- attendues au hasard : 0,011
- citations entre A et B : 4
- tri : 2
- outil : cosmos/predicteur.py pistes, puis question resserrée à la main après recherche en ligne
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex
- plus étroite que : prob-27176ba3bd

État du moment et tentatives : voir [la liste](README.md).

## Question

Si l'on retire des recherches internet sur le chauffage la part due aux journaux, obtient-on un signal de la demande d'énergie plus utile que la série brute ?

## Question in English

If the share driven by news coverage is removed from internet searches about heating, do we get a more useful signal of energy demand than the raw series?

## Pourquoi

Même donnée, deux littératures : la santé a dû apprendre à séparer la recherche due au besoin de celle due aux journaux ; dans ce qui a été lu, l'énergie se sert de la série brute.

## Déjà connu

La forme large de cette question est déjà traitée : voir [la page large](../deja-faits/prob-27176ba3bd.md). Cette piste n'y ajoute qu'une comparaison : le signal corrigé est-il plus utile que la série brute ? Ce point reste à contrôler.

Côté santé, la séparation est explicite et publiée (aussi dans un préprint medRxiv de 2021, DOI 10.1101/2021.01.18.21250056), et les recherches internet servent déjà à prévoir la consommation et le prix du gaz. Référence la plus proche : « Assessment of the Impact of Media Coverage on COVID-19-Related Google Trends Data », Journal of Medical Internet Research 22(8) e19611, 2020 — https://www.jmir.org/2020/8/e19611/

Ce qui n'est pas apparu dans ces recherches : la séparation elle-même, appliquée aux recherches sur le chauffage ou les coupures.

## Preuves de l'absence

- Question étroite : deux à quatre recherches en ligne le 2026-12-22, titres et résumés seulement ; aucun travail vu qui la traite. Ce n'est pas un contrôle complet. Les mots exacts sont dans le contrôle de la page large.
- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,011 attendue au hasard (3 385 publications pour A, 1 049 pour B).
- Citations entre les deux bouts : 4.
- Variantes de mots contrôlées : demande et prix de l'énergie, pétrole, attention des investisseurs, prévision boursière × infodémiologie, surveillance par les recherches internet : 0 publication commune, pour 283 928 et 5 033 (5 attendues au hasard).
- Ponts : google trends (140 publications avec A, 351 avec B) ; baidu index (59 publications avec A, 21 avec B) ; internet search volume (25 publications avec A, 14 avec B).

## Réserve

Données hebdomadaires, souvent révisées ; les deux bouts se citent (4).

## Comment tester

inconnu

## À lire

- « Assessment of the Impact of Media Coverage on COVID-19-Related Google Trends Data » (2020), https://www.jmir.org/2020/8/e19611/
- W4402828440 (2024) « Investor attention and corporate financialization: Evidence from internet search volume »
- W3111853578 (2020) « Telehealth Demand Trends During the COVID-19 Pandemic in the Top 50 Most Affected Countries: Infodemiological Evaluation »
- W2910155579 (2019) « Association Between Cancer Incidence and Mortality in Web-Based Data in China: Infodemiology Study »

## Sources

- prob-27176ba3bd
- controle-5a2e2decdbfd09581816e2979a5536ab

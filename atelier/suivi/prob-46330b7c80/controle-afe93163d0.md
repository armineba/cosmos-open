# Capacité dynamique des lignes et heures de courant bon marché pour un électrolyseur

- format : 1
- identifiant : controle-afe93163d0
- problématique : prob-46330b7c80
- agent : liens-reels
- date : 2026-12-22
- verdict : déjà fait
- à refaire le : inconnu
- outil : à la main
- preuve : preuve-e28eff94de

## Sources interrogées

Moteur de recherche web généraliste (22/12/2026) ; API OpenAlex, interrogée directement, gratuite, sans compte ni clé (22/12/2026) ; arXiv ; energy.gov ; projekter.aau.dk. Google Scholar : non interrogé.

## Requêtes

- dynamic line rating wind curtailment reduction congestion management
- electrolyser dynamic line rating curtailed wind negative electricity prices power-to-gas
- power-to-gas electrolyzer sizing curtailed wind hours negative prices business case

## Trouvé

- Les deux moitiés de la question sont chacune un champ connu, avec son mot de métier : côté ligne « dynamic line rating » (DLR), rangé sous « grid-enhancing technologies » (GETs) ; côté électrolyse « curtailment utilisation » et « power-to-X sur énergie écrêtée ».
- Dynamic Line Rating: Report to Congress (2019), U.S. Department of Energy, https://www.energy.gov/sites/prod/files/2019/08/f66/Congressional_DLR_Report_June2019_final_508_0.pdf : rapport officiel au Congrès américain, le refroidissement de la ligne par le vent et la baisse d'écrêtement y sont mesurés et chiffrés depuis au moins dix ans.
- Leveraging the Existing German Transmission Grid with Dynamic Line Rating (2023), arXiv:2303.02987, https://arxiv.org/abs/2303.02987 : de 16 lignes congestionnées en capacité fixe à 8 au maximum en capacité dynamique.
- Impact of Dynamic Line Rating on Dispatch Decisions and Integration of Variable RES Energy (2016), arXiv:1612.00867, https://arxiv.org/abs/1612.00867 : la capacité dynamique y est déjà reliée à l'appel des moyens de production et à l'intégration du renouvelable.
- Economics of converting renewable power to hydrogen (2019), Nature Energy, DOI 10.1038/s41560-019-0326-1 : ni l'éolien ni le power-to-gas ne sont rentables seuls, mais le couple l'est si les tailles relatives sont bien choisies.
- Comparative Techno-economic Assessment of Wind-Powered Green Hydrogen Pathways (2025), arXiv:2509.00136, https://arxiv.org/abs/2509.00136 : dimensionner un électrolyseur sur l'éolien est un champ établi.
- Le plus proche du transfert visé : un mémoire d'Aalborg, projekter.aau.dk/projekter/files/718505703, électrolyseur bridé par la surcharge de sa propre ligne de raccordement, qui pose le problème à l'envers (la ligne limite l'électrolyseur) et sans capacité dynamique.

## Ce qui reste neuf

Quand on installe des capteurs qui laissent les lignes porter plus de courant par grand vent, combien d'heures de courant presque gratuit disparaissent-elles pour une usine qui transforme l'électricité en gaz, et son équilibre financier y survit-il ? Le transfert précis — la capacité dynamique retire du surplus à l'électrolyseur, donc réduit son gisement d'heures bon marché — n'apparaît dans aucun des résultats.

## Limites

Le mémoire d'Aalborg n'a pas été ouvert (seul son résumé de résultat de recherche a été lu) : on ne sait pas s'il utilise une capacité fixe ou dynamique. Les deux rapports du DOE n'ont pas été lus au-delà du titre et des extraits. Google Scholar n'a pas été interrogé. premier regard, deux ou trois requêtes, titres et résumés seulement ; ce n'est pas un contrôle de nouveauté complet.

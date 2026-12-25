Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## Power-to-gas × dynamic line rating

**Verdict : déjà fait dans sa forme large ; une variante étroite reste à contrôler.**

**Ce que j'ai trouvé.** Les deux moitiés de la question sont chacune un champ bien établi,
et elles ont chacune leur mot de métier.

- Côté ligne : le métier dit **« dynamic line rating » (DLR)**, rangé sous l'étiquette plus
  large de **« grid-enhancing technologies » (GETs)**. Le fait que le vent refroidisse la
  ligne, fasse monter sa capacité et réduise l'écrêtement est mesuré et chiffré depuis au
  moins dix ans, y compris dans un rapport officiel au Congrès américain.
  - *Dynamic Line Rating: Report to Congress* (2019), U.S. Department of Energy —
    https://www.energy.gov/sites/prod/files/2019/08/f66/Congressional_DLR_Report_June2019_final_508_0.pdf
  - *Leveraging the Existing German Transmission Grid with Dynamic Line Rating* (2023),
    arXiv:2303.02987 — https://arxiv.org/abs/2303.02987 (de 16 lignes congestionnées en
    capacité fixe à 8 au maximum en capacité dynamique)
  - *Impact of Dynamic Line Rating on Dispatch Decisions and Integration of Variable RES
    Energy* (2016), arXiv:1612.00867 — https://arxiv.org/abs/1612.00867
- Côté électrolyse : dimensionner un électrolyseur sur l'énergie écrêtée et sur les heures
  à prix négatif est aussi un champ établi ; le métier parle d'**« curtailment
  utilisation »** et de **« power-to-X sur énergie écrêtée »**.
  - *Economics of converting renewable power to hydrogen* (2019), Nature Energy,
    DOI 10.1038/s41560-019-0326-1 (Glenk & Reichelstein : ni l'éolien ni le power-to-gas ne
    sont rentables seuls, mais le couple l'est si les tailles relatives sont bien choisies)
  - *Comparative Techno-economic Assessment of Wind-Powered Green Hydrogen Pathways*
    (2025), arXiv:2509.00136 — https://arxiv.org/abs/2509.00136

Le transfert précis — la capacité dynamique **retire** du surplus à l'électrolyseur, donc
réduit son gisement d'heures bon marché — n'apparaît dans aucun des résultats. Le plus
proche est un travail sur l'électrolyseur bridé par la surcharge de sa propre ligne de
raccordement (mémoire d'Aalborg, projekter.aau.dk/projekter/files/718505703), qui pose le
problème à l'envers (la ligne limite l'électrolyseur) et sans capacité dynamique.

**Requêtes exactes.**
1. `dynamic line rating wind curtailment reduction congestion management`
2. `electrolyser dynamic line rating curtailed wind negative electricity prices power-to-gas`
3. `power-to-gas electrolyzer sizing curtailed wind hours negative prices business case`

**Question réécrite.** Quand on installe des capteurs qui laissent les lignes porter plus
de courant par grand vent, combien d'heures de courant presque gratuit disparaissent-elles
pour une usine qui transforme l'électricité en gaz, et son équilibre financier y
survit-il ?

**Ce que je n'ai pas pu vérifier.** Le mémoire d'Aalborg n'a pas été ouvert (seul son
résumé de résultat de recherche a été lu) : je ne sais pas s'il utilise une capacité fixe
ou dynamique. Les deux rapports du DOE n'ont pas été lus au-delà du titre et des extraits.
Je n'ai pas interrogé Google Scholar.



# Le froid perdu du gaz liquéfié

- format : 1
- identifiant : prob-1de8c1f7b0
- cible A : european gas market [K559181]
- source B : lng cold energy recovery [K964172]
- intermédiaires : lng terminal [K964208] ; lng prices [K964191]
- publications communes : 0
- attendues au hasard : 0,00069
- citations entre A et B : 0
- tri : 2
- outil : cosmos/predicteur.py pistes, puis lecture une à une
- agent : liens-reels
- date : 2026-12-22
- données : carte COSMOS du 2026-12-21, 312 millions de publications OpenAlex

État du moment et tentatives : voir [la liste](README.md).

## Question

Le gaz liquéfié arrive par bateau à environ −160 °C, et ce froid est souvent perdu quand on le réchauffe. Combien vaut-il, et cette valeur change-t-elle le bon moment pour vendre le gaz ?

## Question in English

Liquefied gas arrives by ship at about -160 °C, and that cold is often wasted when the gas is reheated. What is it worth, and does its value change the best time to sell the gas?

## Pourquoi

Le froid est une énergie déjà payée. Sa valeur dépend du rythme d'arrivée des bateaux et du prix de l'électricité, deux choses que la littérature du froid tient pour fixes.

Hypothèse : un terminal qui valorise le froid aurait intérêt à regazéifier aux heures où l'électricité est chère, donc à livrer le gaz autrement.

## Déjà connu

Le lien commence : 3 publications communes, dont une sur le planning du lendemain avec stockage d'air liquide (2023). L'auteur de cette page n'a rien cherché en ligne.

## Preuves de l'absence

- Mots exacts de la carte : 0 publication commune, recompté le 2026-12-22 ; 0,00069 attendue au hasard (1 397 publications pour A, 155 pour B).
- Citations entre les deux bouts : 0.
- Variantes de mots contrôlées : prix et marché du gaz et de l'électricité, sécurité du gaz × énergie du froid du gaz liquéfié : 3 publications communes, dont une sur le planning du lendemain avec stockage d'air liquide (2023).
- Lecture : 0,00069 attendue au hasard, l'absence ne prouve rien à elle seule.
- Ponts : lng terminal (22 publications avec A, 12 avec B) ; lng prices (11 publications avec A, 2 avec B).

## Réserve

Le lien commence déjà à se faire. B est petit (155 publications).

## Comment tester

inconnu

## À lire

- « Economic Feasibility of Power Generation by Recovering Cold Energy during LNG (Liquefied Natural Gas) Regasification » (2018), https://agris.fao.org/search/en/records/65dff24c63b8185d9cb034cf (trouvé par le contrôle)
- W3125469148 (2009) « Perspectives of the European Natural Gas Markets Until 2025 »
- W3124884675 (2008) « LNG development across Europe: Infrastructural and regulatory analysis »
- W3198160098 (2021) « Novel integrated system of LNG regasification / electricity generation based on a cascaded two-stage Rankine cycle, with ternary mixtures as working fluids and seawater as hot utility »
- W4411227457 (2025) « Feasibility of integrating small-scale liquefied natural gas (LNG) terminal with combined cycle power plant to reduce carbon emissions and costs for data centers »

## Sources

- Lecture de la carte COSMOS du 2026-12-21

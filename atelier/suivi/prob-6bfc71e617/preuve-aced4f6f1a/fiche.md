Fiche de recherche en ligne du 2026-12-22, par liens-reels.

## ef-96 — force de réseau, onduleurs formeurs et prix négatifs

- **Verdict : `champ connu`**

**Ce que j'ai trouvé.** C'est un champ établi, avec son mot de métier : la **force de réseau**
(*system strength*), le **manque de force de réseau** (*system strength shortfall*) et sa
réparation par des **onduleurs formeurs de réseau** (*grid-forming inverters*, GFM). Ce n'est même
pas seulement un champ de recherche : c'est un cadre réglementaire écrit, en Australie en
particulier.

1. *2024 System Strength Report*, AEMO (2024) — https://aemo.com.au/-/media/files/electricity/nem/security_and_reliability/system_security_planning/2024-system-strength-report.pdf
   Dresse région par région les manques de force de réseau attendus sur trois ans.
2. Décision finale AEMC **ERC0300** sur la force de réseau (2021) —
   https://www.aemc.gov.au/sites/default/files/2021-10/ERC0300%20-%20Final%20determination_for%20publication.pdf
   Pose l'obligation : un raccordement nouveau doit soit réparer son impact (compensateur synchrone,
   batterie formeuse de réseau), soit payer une redevance. Dit noir sur blanc que les manques
   obligent l'opérateur à intervenir, à déplacer la production des onduleurs vers du thermique plus
   cher, et que cela coûte au consommateur.
3. *White Paper: Grid Forming Technology*, NERC —
   https://www.nerc.com/comm/RSTC_Reliability_Guidelines/White_Paper_Grid_Forming_Technology.pdf
   Explique que les onduleurs suiveurs exigent un minimum de force de réseau et que les formeurs
   pourraient débloquer de plus fortes pénétrations.
4. *Specifications for Grid-forming Inverter-based Resources, Version 1*, US DOE (2023) —
   https://www.energy.gov/sites/default/files/2023-09/Specs%20for%20GFM%20IBRs%20Version%201.pdf

Autrement dit, « la limite tombe-t-elle si le parc passe en mode formeur de réseau » est déjà la
question que se posent les régulateurs, et la réponse générale est oui. Ce que je n'ai **pas**
trouvé : une mesure chiffrée de l'effet sur les **prix** d'une zone, et en particulier sur la
fréquence des prix négatifs, après un passage en mode formeur. Deux requêtes, plus une troisième
ciblée sur les prix nodaux : aucune étude de ce type.

**Requêtes exactes.**
- `system strength constraint curtailment grid-forming inverter negative prices locational marginal price`
- `AEMO system strength remediation grid-forming inverter relieve curtailment constraint economic value market impact`
- `grid-forming battery retrofit wind farm curtailment relief study wholesale price impact nodal`

**Question réécrite.** Quand un parc change d'onduleurs pour aider le réseau à tenir, de combien
baisse ensuite le nombre d'heures où le courant se vend à prix négatif dans sa zone ?

**Ce que je n'ai pas pu vérifier.** Je n'ai lu que des résumés et des pages de sommaire de documents
AEMO/AEMC très longs : il est possible qu'une annexe chiffre déjà l'effet prix. Les études de cas
des opérateurs américains (ERCOT, CAISO) n'ont pas été fouillées une par une.



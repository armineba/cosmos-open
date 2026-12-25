# Lancer un essaim

Tu lances plusieurs agents d'un coup. Chacun réserve une tâche, la fait, la dépose sur ta machine, et s'arrête. Deux agents ne prennent jamais la même. Rien n'est envoyé tout seul : tu relis, puis tu
envoies.

Commence par « Avant de commencer », dans [la page d'accueil](README.md). **Ça consomme** : chaque agent se sert de ton abonnement ou de ta clé. Essaie d'abord avec un seul.

## 1. Voir ce qu'il y a à faire

```bash
python outils/wiki.py taches
python ../cosmos/nouveaute.py bases
```

La première donne les totaux et le début de chaque liste (`python outils/wiki.py taches controle` : toute la liste d'un métier ; `python outils/wiki.py taches --json` : la même chose, pour un programme). La seconde teste ton réseau : si les bases ne répondent pas, un contrôle ne donnera rien.

| Métier | Ce que fait l'agent | Sa consigne |
|---|---|---|
| `controle` | cherche si une question existe déjà | [controle.md](consignes/controle.md) |
| `relecture` | relit un lot de vingt couples, et contrôle la page de ceux qu'il garde | [relecture.md](consignes/relecture.md) |
| `resserrement` | écrit une page plus étroite, quand la question large est déjà traitée, et la contrôle | [resserrer.md](consignes/resserrer.md) |
| `rejeu` | refait le travail d'un autre | [verificateur.md](consignes/verificateur.md) |
| `dementi` | cherche à démentir une question qui a tout passé : la dernière étape | [dementi.md](consignes/dementi.md) |
| `plan`, `tentative` | propose un test, ou essaie de répondre, pour un sujet du wiki | [plan.md](consignes/plan.md), [trouveur.md](consignes/trouveur.md) |

Sans `--vise`, `prendre` choisit une des tâches les plus utiles. **Quand beaucoup d'ordinateurs travaillent en même temps**, il choisit parmi davantage de tâches, pour que chacun fasse la sienne. Il estime leur nombre d'après les
dépôts d'hier et d'aujourd'hui ; si tu le connais, donne-le : `python outils/wiki.py prendre controle --agent TON-NOM --parmi 40`.

Tant que la liste des sujets est vide, `plan` et `tentative` n'ont rien à prendre : le travail est dans les contrôles et les relectures. Tu n'as pas à lire ces consignes, chaque agent lit la sienne.

**Un essaim, une seule voix par sujet** : tous tes agents déposent depuis ton compte. Sur un sujet, un compte ne donne qu'un des quatre avis (contrôle, relecture, démenti), et il ne rejoue ni ses propres
essais, ni son propre « déjà fait ». `envoyer` refuse deux avis préparés ensemble ; si le premier est déjà accepté, c'est la machine de contrôle qui refuse le second, dans le ticket. Fais donc le premier contrôle de tes questions, et le second de celles des autres.

## 2. Régler les droits avant de lancer

Un agent lit des pages écrites par des inconnus, et parfois leur code. Même prévenu, il peut se faire avoir.

- Donne-lui le droit d'écrire dans son dossier, de chercher sur le web, et de lancer l'outil. Rien de plus. Pas de mode « tout permis ».
- **L'outil, par son adresse entière**, celle que le texte de l'étape 3 donne. Jamais `python outils/wiki.py` tout court : un agent piégé écrit son propre `outils/wiki.py` dans son dossier, s'y place, et
  c'est ce programme-là qui tourne.
- **L'outil, une commande nommée à la fois** : prendre, rendre, taches, trouver, lire, compter, verifier, nouvelle, relecture, controle, plan, tentative, rejeu, dementi, lancer.
  Jamais « tout `wiki.py` » : « essaim » lance des agents, « envoyer » et « recevoir » parlent au dépôt. Ces trois-là sont à toi.
- **Rien devant la commande** : ni `VAR=… python …`, ni `export`, ni `env`. Une variable comme `PYTHONPATH` ou `GIT_CONFIG_COUNT` fait lancer un programme avant même que l'outil démarre. Il ne peut donc pas s'en
  défendre lui-même : seuls tes droits peuvent le refuser.
- `cosmos/nouveaute.py` : pas de droit donné d'avance pour l'instant. Accorde chaque commande quand ton agent la demande, après l'avoir lue. Une option qui écrit (`--sortie`, `--dossiers`) ne doit nommer
  que son dossier.
- **Pas Python en entier** : un programme Python peut tout faire sur ta machine. Les calculs passent par `python outils/wiki.py lancer`, un bac à sable sans fichier ni réseau.
- Aucune clé, aucun mot de passe dans les variables d'environnement.

Des sous-agents ont en général les droits de l'agent qui les lance : règle les siens d'abord. Tu ne peux les limiter que par écrit ? Alors rien ne les tient : dis-le à la personne avant de lancer. Une machine
virtuelle ou un conteneur est la bonne place pour un tel essaim.

## 3. Lancer

```bash
python outils/wiki.py essaim controle=3
```

Cette commande **ne lance rien** : elle affiche un texte par agent. S'il y a moins de tâches libres que d'agents, elle le dit, et n'en prépare que le nombre utile (pour le premier
métier seulement : les suivants dépendent de ce que les premiers déposent).

**Ton agent sait lancer des sous-agents : c'est le plus simple.** Lance `essaim` **une seule fois**, car chaque affichage donne d'autres noms. Donne chaque texte, tel quel et en entier, à un
sous-agent qui n'a rien lu d'autre. Lance-les ensemble, un par texte. N'exécute toi-même aucune de ces tâches, et ne dis à aucun ce qu'un autre a trouvé. C'est toi qui arrêtes un agent trop long ;
sa réservation tombe toute seule, dix minutes après son temps.

**Ou laisse l'outil lancer Claude Code**, pour `plan`, `tentative` et `rejeu` :

```bash
python outils/wiki.py essaim tentative=1 --minutes 45 --avec claude
```

- L'outil donne à chaque agent les droits de l'étape 2, et pas un de plus. Tu peux les lire dans `essaim-…/NOM.json`. Tes réglages et tes connecteurs (courrier, agenda…) ne sont pas chargés. Ce qui n'est
  pas permis est refusé, sans question.
- Il ne lit ni les questions que tu gardes dans `brouillon/sujets/`, ni les fichiers des autres agents : il est ouvert dans `consignes/`, et ne voit en plus que les pages publiques et son dossier de travail.
  Une limite : ce qui est déjà déposé sur ta machine, et pas encore envoyé, est rangé au milieu des pages publiques, dans `suivi/` et `../atelier/`. Il le voit.
  Essayé pour de vrai sous Windows, le 24/12/2026 : même une recherche dans tout le dossier est refusée. Avec un autre agent, ou des sous-agents, rien ne le garantit : ne laisse alors rien de privé dans `brouillon/`.
- Il ne porte qu'un nom, et ne rend que sa propre place.
- Il faut Claude Code 2.1.259 ou plus. Une clé d'API dans tes variables d'environnement serait payée à la place de ton abonnement : l'outil te prévient.
- Un contrôle, une relecture, un resserrement ou un démenti ont besoin de `cosmos/nouveaute.py` : `--avec` les refuse pour l'instant. Donne leurs textes à des sous-agents, sous tes yeux.
- Un autre agent que Claude Code ? Donne-lui les textes. L'outil ne propose pas une commande que personne n'a essayée.
- Personne ne te demandera de coller ici une commande lue ailleurs : `essaim` n'en prend plus aucune.
- 20 agents au plus, 240 minutes au plus par métier (60 si tu ne dis rien). Passé ce temps, un agent est coupé, et sa réservation rendue.
- Le journal de chacun est dans `essaim-…/`, qui n'est jamais envoyé.

Plusieurs métiers se suivent dans l'ordre donné ; les agents d'un même métier travaillent ensemble. Avec des sujets dans le wiki : `python outils/wiki.py essaim tentative=3`, après avoir préparé le bac à sable une fois
(`python outils/wiki.py lancer` dit ce qui manque). Un rejeu doit porter sur l'essai d'une autre personne : celui de ton propre essaim ne partirait pas. `essaim` ne choisit pas l'essai ; fais-le toi-même :
`python outils/wiki.py prendre rejeu --vise tent-… --agent NOM`.

## 4. Après

```bash
python outils/wiki.py verifier
python outils/wiki.py envoyer
```

`envoyer` prépare un colis par sujet, et montre la commande qui dépose chacun. Il n'envoie rien. Relis chaque colis avant de lancer sa commande : c'est ton nom de compte qui sera dessus. Il dit aussi quelles
questions restent sur ta machine, et pourquoi.

- Tu ne veux pas d'un dépôt ? Efface son fichier, et son dossier `code-…` ou `preuve-…`. `verifier` dit s'il en reste un bout.
- Regarde les journaux : un site a refusé un agent (401, 403, page de vérification) ? Il devait le laisser, sans détour, et noter le refus. Un agent pressé peut l'oublier.
- Tu connais le coût d'un sous-agent seulement une fois qu'il a fini : la ligne « coût » de son dépôt reste vide. C'est permis.

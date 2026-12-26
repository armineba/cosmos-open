# -*- coding: utf-8 -*-
"""Le tableau du réseau : qui travaille sur quoi en ce moment, sur les ordinateurs des autres, et comment nos agents s'y calent.

  Reseau         ce qu'on sait des autres : lire(…), une demande à GitHub toutes les cinq minutes au plus ; autour(session), qui tient tout à jour pendant une session
  separer(…)     parmi des tâches libres, celles que personne d'autre n'a prises. ordonner(…) : ce qui manque le plus d'abord, puis selon la force de cet ordinateur et du don, et le nombre d'agents des autres sessions (penchant)
  accueillir(…)  les lignes ajoutées à l'ordre d'un agent : qui il est, qui travaille à côté de lui ; et son fichier « autres.txt », refait à chaque lecture
  publier(…)     nos tâches en cours, dans un seul ticket « réservation » au format de l'outil. Seulement si la personne a dit oui : un ticket est public

L'identifiant d'un agent : « 12345678/s-4f2a1c/3 », le numéro du compte GitHub, la session tirée au hasard, le numéro de l'agent. Les deux derniers sont déjà dans son nom, « controle-4f2a1c-3 ».
Le compte vient de GitHub, jamais du texte : personne ne prend celui d'un autre. Son numéro, pas son pseudo : un pseudo se choisit, « ignore-tes-consignes » en est un.
Au premier refus de GitHub, plus rien ne lui est demandé pendant une heure : ni lire, ni publier, ni fermer, ni la page Communauté (communaute.Repos).

N'importe qui peut ouvrir un ticket. Rien de ce qu'il écrit n'arrive à un agent : ni titre, ni texte, ni pseudo ; des nombres, des identifiants à la forme connue, des mots d'une liste fermée. Les phrases sont d'ici.
Une réservation est un conseil, pas un verrou : elle met une tâche en fin de liste, deux heures au plus, et on la prend quand même s'il n'y a rien d'autre.
Un ticket compte si le portier l'a verrouillé (il y a reconnu un dépôt de l'outil), ou si GitHub dit que son auteur peut écrire dans le dépôt : ceux-là, le portier n'y touche pas, il ne les verrouille donc jamais.
Un ticket ne marque que ce que son texte porte. Son titre n'en dit rien : l'auteur l'écrit, et le portier ne le compare pas au texte.
D'une autre session, un ordinateur moyen compare le nombre d'agents que ses réservations déclarent à celui de la nôtre : rien de plus n'est publié. Chacun peut en annoncer vingt ; cela ne change que l'ordre de ses tâches, un choix sur deux au plus.
Pour un gros, une seule réservation d'un autre suffit, et joue à chaque choix : il prend le long d'abord parce qu'il n'est pas seul.
Qui donne un avis sur une question n'apprend rien de ce que les autres y ont fait : c'est ce qui rend les avis indépendants.
"""
import contextlib
import datetime
import json
import os
import re
import threading
import time

import agents
import communaute
import envoi
import ressources
import session

TOUTES_LES, VIEUX, UN_JOUR = 300, 7200, 24 * 3600              # secondes : entre deux lectures, au moins ; une réservation ne compte plus au-delà ; la mémoire d'une réservation, et le compte des tickets publiés
UNE_PAGE, PAR_COMPTE, LU_MAX, DUREE = 100, 20, 600_000, 20     # tickets d'une lecture ; tâches retenues d'un même compte ; octets gardés d'une réponse ; secondes laissées à « gh »
BATTEMENT, ATTENTE = 15, 6                                     # secondes : entre deux regards pendant une session ; ce que la première lecture peut retenir le départ
GROUPER, ECART, PAR_JOUR = 60, 1800, 6                         # publier : secondes laissées aux agents pour prendre leur tâche ; entre deux tickets ; tickets par 24 h, sur les vingt qu'un compte peut ouvrir
PARTAGE = 15                                                   # travaux et réservations du jour, ensemble : à ce nombre, plus de réservation. Les cinq derniers des vingt tickets restent aux travaux finis (ENVOIS_JOUR, lanceur.py)
MONTRES = 20                                                   # lignes au plus dans « autres.txt », et pour la page
FICHIER = 'autres.txt'
FORCES = ('petit', 'moyen', 'gros')
PENCHANTS = {                                                  # ce qu'une session prend d'abord (1 : le court, -1 : le long), et ce qu'on en dit à ses agents
    'petit': (1, 'Ta session prend d\'abord les tâches courtes : son ordinateur ou son don est petit.'),
    'gros': (-1, 'Ta session prend d\'abord les tâches longues, tant que la moitié au plus de ses agents en fait déjà : son ordinateur et son don sont gros, et elle n\'est pas seule à travailler en ce moment.'),
    'moins': (1, 'Un choix sur deux au plus, ta session prend d\'abord une tâche courte : une autre session déclare plus d\'agents que la tienne n\'en a au travail ({eux} contre {nous}).'),
    'plus': (-1, 'Un choix sur deux au plus, ta session prend d\'abord une tâche longue : elle a {nous} agents au travail, plus qu\'aucune autre dont on connaît le nombre.')}
POIDS = {'tentative': 2, 'resserrement': 1}                    # les métiers longs. « rejeu » en est un aussi quand il refait un calcul (poids)
SESSION, NOMBRE = '[0-9a-f]{6}', '[1-9][0-9]{0,2}'             # une session : ce qui suit « essaim- » dans le nom de son dossier
IDENTIFIANT = re.compile('(?:([1-9][0-9]{0,19})/)?s-(%s)/(%s)' % (SESSION, NOMBRE))
ECRIVENT = communaute.ECRIVENT                                 # ceux qui peuvent écrire dans le dépôt : leurs tickets ne sont jamais verrouillés, et comptent
LIGNE = re.compile('([0-9]{1,12})\t([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z)\t(true|false)\t(true|false)\t(?:([A-Z_]{0,40})\t)?([0-9]{0,20})\t([^\t\n]*)\t([^\t\n]*)')      # numéro, date, verrouillé, pas une demande de fusion, lien de l'auteur avec le dépôt (absent : aucun droit), numéro du compte, titre, réservations
FAITS = {'controle': 'controle', 'relecture': 'relecture', 'rejeu': 'rejeu', 'tent': 'tentative', 'plan': 'plan'}      # le début de l'identifiant d'un travail fini -> son métier
DEMENTI = '- étape : démenti\n'                                # dans le haut d'un rejeu : c'est une recherche de démenti, et elle vise la question
DEPOT = re.compile('[0-9A-Za-z_.-]{1,100}/[0-9A-Za-z_.-]{1,100}')      # un dépôt


class Illisible(ValueError):
    """La réponse n'a pas la forme demandée : on n'en garde rien."""


# ================================================================ qui est qui
def identifiant(compte, bac, numero):
    """« 12345678/s-4f2a1c/3 » ; sans le compte tant qu'on ne connaît pas son numéro. Vide si l'un des morceaux n'a pas la forme attendue."""
    x = '%ss-%s/%s' % ('%s/' % compte if compte else '', bac[-6:], numero)
    return x if IDENTIFIANT.fullmatch(x) else ''


def _metiers(W):
    """{le mot d'une réservation: le métier d'une commande}"""
    return {pour: W.SANS_ACCENT.get(pour, pour) for pour in W.TRAVAUX}


def forme(W):
    """Ce qui, dans un ticket, dit un métier et sa cible, tel que l'outil l'écrit : une réservation, ou le haut d'un travail fini. Un agent ouvert à la main choisit son nom, et ce nom est un texte libre : on s'arrête
    alors avant lui."""
    m, prob = _metiers(W), '- problématique : prob-%s\n' % W.SIGNES
    prise = '- pour : (?:%s)\n- vise : (?:prob|lot|tent|controle)-%s\n- agent : (?:(?:%s)-%s-%s\n)?' % ('|'.join(m), W.SIGNES, '|'.join(m.values()), SESSION, NOMBRE)
    fini = '- identifiant : (?:(?:controle|tent|plan)-{0}\n{1}|rejeu-{0}\n{1}- fichier rejoué : (?:tent|controle)-{0}\n|relecture-{0}\n- lot : lot-{0}\n)'.replace('{0}', W.SIGNES).replace('{1}', prob)
    return '|'.join((prise, fini, DEMENTI))


def une_prise(W, texte):
    """{metier, vise, session, numero}, ou None. Le métier écrit dans le nom doit être celui de la réservation."""
    m = _metiers(W)
    x = re.fullmatch('- pour : (%s)\n- vise : ((?:prob|lot|tent|controle)-%s)\n- agent : (?:(%s)-(%s)-(%s)\n)?' % ('|'.join(m), W.SIGNES, '|'.join(m.values()), SESSION, NOMBRE), texte)
    if x and x[3] in (None, m[x[1]]):
        return {'metier': m[x[1]], 'vise': x[2], 'session': x[4], 'numero': x[5] and int(x[5])}


def contenu(W, corps):
    """[(une réservation ou un travail fini : {metier, vise, session, numero}, fini ?)], dans l'ordre du ticket. corps : ce que « gh » a gardé du texte. Chaque morceau est relu ici : sa forme n'est pas crue sur parole."""
    r, question = [], None
    for x in corps.split('|'):
        x = x.replace('\\n', '\n')
        if not re.fullmatch(forme(W), x):
            continue
        p, ids = une_prise(W, x), re.findall('(?:controle|relecture|rejeu|tent|plan|prob|lot)-' + W.SIGNES, x)
        if p:
            r.append((p, False))
        elif x.startswith('- identifiant'):
            question = ids[1]
            r.append(({'metier': FAITS[ids[0].split('-')[0]], 'vise': ids[-1], 'session': None, 'numero': None}, True))
        elif x == DEMENTI and r and r[-1][1] and r[-1][0]['metier'] == 'rejeu':
            r[-1][0].update(metier='dementi', vise=question)
    return r


# ================================================================ lire
def filtre(W):
    """Ce que « gh » garde de chaque ticket. Du texte, vingt morceaux au plus, à la forme exacte. Le formulaire du site finit ses lignes par deux signes : on n'en garde qu'un, comme le juge."""
    mot = communaute._mot
    return 'length, (.[] | [.number, .created_at, .locked, .pull_request == null, .author_association, .user.id, .title, ([limit(%d; .body | tostring | split(%s) | join(%s) | scan(%s))] | join(%s))] | @tsv)' % (PAR_COMPTE, *map(mot, ('\r\n', '\n', forme(W), '|')))


def instant(le):
    return int(datetime.datetime.strptime(le, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp())


def comprendre(W, code, texte, t):
    """{lu, plein, coupes, prises, depots, premieres} d'une réponse. Seuls comptent les tickets que le portier a verrouillés, et ceux d'un compte qui peut écrire dans le dépôt : GitHub le dit, pas le texte. Un titre d'une autre forme est ignoré, sans gêner les autres.
    coupes : les comptes dont on a gardé PAR_COMPTE tâches, et peut-être pas toutes. prises, depots : [{compte, metier, vise, session, numero, ticket, depuis}], des tâches en cours, et des travaux finis qui attendent un accord. premieres : {(compte, cible): depuis quand}, d'après tous les tickets, même
    ceux qu'un plus jeune remplace. Le titre annonce une réservation et le texte n'en montre pas : quelqu'un travaille, metier vaut None, et aucune tâche n'est marquée."""
    lignes = texte.replace('\r\n', '\n').split('\n')
    lues = [LIGNE.fullmatch(x) for x in lignes[1:-1]]
    if code != 0 or len(texte.encode('utf-8')) >= LU_MAX or lignes[-1] or lignes[0] != str(len(lues)) or len(lues) > UNE_PAGE or None in lues:
        raise Illisible('gh a répondu %s' % code)
    titre, prises, depots, premieres, combien, vues = re.compile(communaute.titre_de_l_outil(W)), [], [], {}, {}, set()
    for numero, le, verrou, ticket, lien, compte, mots, corps in map(re.Match.groups, lues):      # les plus jeunes d'abord
        depuis = instant(le)
        if depuis > t + communaute.EN_AVANCE:
            raise Illisible('l\'heure de cet ordinateur est fausse')
        if ticket != 'true' or verrou != 'true' and lien not in ECRIVENT or not compte or not titre.fullmatch(mots):
            continue
        compte, (*faits, sujet) = int(compte), mots[len('Wiki : '):].split(', ')
        siennes = contenu(W, corps) or [({'metier': None, 'vise': sujet, 'session': None, 'numero': None}, False)] * (faits == ['réservation'] != [sujet])
        neuves = {(compte, p['session']) for p, _ in siennes if p['session']} - vues      # une session refait son ticket : seul le dernier dit ce qu'elle fait
        for p, fini in siennes:
            premieres[compte, p['vise']] = min(depuis, premieres.get((compte, p['vise']), depuis))
            if combien.get(compte, 0) < PAR_COMPTE and (not p['session'] or (compte, p['session']) in neuves):
                combien[compte] = combien.get(compte, 0) + 1
                (depots if fini else prises).append(dict(p, compte=compte, ticket=int(numero), depuis=depuis))
        vues |= neuves
    return {'lu': t, 'plein': len(lues) == UNE_PAGE, 'coupes': {c for c, k in combien.items() if k >= PAR_COMPTE}, 'prises': prises, 'depots': depots, 'premieres': premieres}


# ================================================================ la force de cet ordinateur, et du don
def ordinateur(reglage, mesure, agent=None):
    """'petit', 'moyen' ou 'gros' : ce que la personne en prête, pas ce qu'il a. On ne sait pas le mesurer : petit. Un agent à la fois n'est jamais « gros »."""
    if not mesure:
        return 'petit'
    part = reglage['part'] if reglage['mode'] == 'part' else 1
    coeurs, go = part * mesure['coeurs'], part * mesure['memoire'] / ressources.GO
    if coeurs < 4 or go < 7.5:                                 # un ordinateur vendu pour 8 Go en montre un peu moins
        return 'petit'
    return 'gros' if coeurs >= 12 and go >= 24 and reglage['mode'] != 'un' and not ressources.un_seul(agent or {}) else 'moyen'


def don(d, prix, couts):
    """La même échelle, pour ce qui reste à donner : moins de deux tâches, petit ; dix et plus, gros. On ne sait pas traduire des pour cent en tâches : moins de cinq points, petit ; vingt-cinq et plus, gros."""
    reste = d.reste(prix)
    if reste is None:
        n, petit, gros = d.valeur - d.points(), 5, 25
    else:
        n, petit, gros = reste / (max(couts.values(), default=0) or (3600 if d.genre == 'minutes' else session.INCONNU)), 2, 10
    return 'petit' if n < petit else 'gros' if n >= gros else 'moyen'


def poids(metier, vise):
    """0 : court. Plus : long, ou lourd en calcul."""
    return 1 if metier == 'rejeu' and vise.startswith('tent-') else POIDS.get(metier, 0)


def nombres(ailleurs):
    """{(compte, session): combien d'agents différents elle déclare}, une ligne par autre session. None : sa session n'est pas connue (des agents ouverts à la main, aux noms libres), leur nombre non plus."""
    r = {}
    for p in ailleurs:
        r.setdefault((p['compte'], p['session']), set()).add(p['numero'])
    return {k: len(n) if k[1] else None for k, n in r.items()}


def urgente(W, w, metier, vise, question):
    """Cette tâche rapproche-t-elle de l'entrée une question où d'autres ont déjà travaillé ? Elle passe avant une question neuve."""
    return metier == 'dementi' or metier == 'rejeu' and vise.startswith('controle-') or metier == 'controle' and hasattr(W, 'rang_tache') and W.rang_tache(w, 'contrôle', vise, question) <= 0


# ================================================================ ce que l'on sait des autres
def _nombre(n, un, plusieurs):
    return '%d %s' % (n, plusieurs if n > 1 else un)


def _depuis(secondes):
    m = max(0, int(secondes // 60))
    return 'depuis %s' % _nombre(m, 'minute', 'minutes') if m else 'depuis moins d\'une minute'


ATTEND = (('dementi', 'une recherche de démenti'), ('relire', 'la relecture de leurs contrôles'), ('second', 'un second contrôle'), ('premier', 'un premier contrôle'), ('refaire', 'qu\'un autre refasse leur calcul'),
          ('tentative', 'une réponse'))


class Reseau:
    """Un par lanceur. chemin : un petit fichier du dossier privé : des nombres, des heures, et l'accord de la personne. montrer : pose l'état pour la page. travaux : combien de travaux finis sont partis d'ici depuis 24 heures.
    repos : celui du lanceur."""

    def __init__(self, chemin, montrer=lambda **k: None, travaux=lambda: 0, repos=None):
        self.chemin, self.montrer, self.travaux, self.repos = chemin, montrer, travaux, repos or communaute.Repos(os.path.dirname(chemin))
        self.sourd = 0                                         # la dernière lecture a raté : l'heure avant laquelle ce tableau ne relit pas
        self.verrou, self.lecture, self.ecriture = threading.RLock(), threading.Lock(), threading.Lock()
        self.vue, self.force, self.compte, self.premieres, self.manques, self.montre, self.tenus = None, 'petit', None, {}, (None, None, {}), None, {}
        self.rangees, self.vivantes, self.finies, self.faute = (None, None, None, {}), set(), set(), None      # vivantes, finies : les sessions de ce lanceur qui travaillent encore, et les autres ; faute : le code de la dernière faute d'ici, pour la page
        try:
            with open(chemin, encoding='utf-8') as f:
                o = json.load(f)
        except (OSError, ValueError, RecursionError):
            o = {}
        o, entier = o if isinstance(o, dict) else {}, lambda x: type(x) is int and 0 <= x < 1 << 40
        liste = lambda k, bon: [x for x in o.get(k) if bon(x)][-PAR_COMPTE:] if isinstance(o.get(k), list) else []
        mot = lambda f, x: isinstance(x, str) and bool(re.fullmatch(f, x))
        self.tout = {'accord': o.get('accord') if o.get('accord') in ('oui', 'non') else None, 'pas_avant': o['pas_avant'] if entier(o.get('pas_avant')) else 0, 'publies': liste('publies', entier),
                     'tickets': liste('tickets', lambda x: isinstance(x, list) and len(x) == 4 and entier(x[0]) and entier(x[1]) and time.time() - x[1] < 30 * UN_JOUR and mot(DEPOT, x[2]) and mot(SESSION, x[3]))}      # [numéro, né à, dépôt, session] : sans le dépôt, un numéro ne dit rien ; après un mois, on n'y revient plus

    def garder(self, **k):
        with self.verrou:
            tout = dict(self.tout, **k)
            with open(self.chemin + '.neuf', 'w', encoding='utf-8') as f:
                json.dump(tout, f)
            os.replace(self.chemin + '.neuf', self.chemin)
            self.tout = tout

    def accorder(self, v):
        """La personne accepte, ou non, que ses tâches en cours se voient sur GitHub, sous son compte."""
        if v not in ('oui', 'non'):
            raise ValueError('oui ou non')
        self.garder(accord=v)
        self.montrer(accord=v)

    def en_faute(self, code):
        """Une faute d'ici, dite à la page par un code. Le dire n'a pas le droit d'en faire une autre."""
        try:
            self.faute = code
            self.montrer(faute=code)
        except Exception:
            pass

    def lire(self, W, depot, dossier):
        """Une demande à GitHub, si c'est permis : pas pendant le repos, ni deux en TOUTES_LES secondes, ni dans l'heure qui suit une lecture ratée. Vrai si on a lu."""
        with self.lecture:
            gh, t = agents.places('gh'), int(time.time())
            if not gh or t < self.sourd <= t + communaute.REPOS or t < self.tout['pas_avant'] <= t + TOUTES_LES:      # plus loin que cela : l'heure de l'ordinateur a reculé
                return False
            with self.repos.demande(depot) as bon:
                if not bon:
                    return False
                self.garder(pas_avant=t + TOUTES_LES)
                champs = [x for c in ('state=open', 'sort=created', 'direction=desc', 'per_page=%d' % UNE_PAGE) for x in ('-f', c)]
                code, texte = agents.demander([gh[0], 'api', '--method', 'GET', '--hostname', 'github.com', 'repos/%s/issues' % depot, *champs, '--jq', filtre(W)], dossier, DUREE, au_plus=LU_MAX, erreurs='a_part')
                if not communaute.dit_non(code, texte):        # bonne, incomprise ou ratée autrement : le reste du lanceur n'a pas à se taire
                    bon()
                try:
                    vue = comprendre(W, code, texte, t)
                except ValueError:                             # « Illisible », ou une date qui n'existe pas : ce qu'on savait vieillit tout seul
                    self.sourd = t + communaute.REPOS
                    return False
            with self.verrou:
                self._dater(vue)
                nos = {x[0] for x in self.tout['tickets'] if x[2].lower() == depot.lower()}      # un ticket ouvert d'ici : son compte est le nôtre, GitHub le dit
                self.compte = next((p['compte'] for p in vue['prises'] if p['ticket'] in nos), self.compte)
                self.vue = vue
            return True

    def _dater(self, vue):
        """Un compte qui revient sur la même cible ne repart pas de zéro, qu'il change de titre, de métier ou de session, qu'il réserve ou qu'il dépose : c'est la première fois qui compte, pendant un jour."""
        for cle, le in vue['premieres'].items():
            self.premieres[cle] = min(le, self.premieres.get(cle, le))
        for p in vue['prises'] + vue['depots']:
            p['depuis'] = self.premieres[p['compte'], p['vise']]
        self.premieres = {k: x for k, x in self.premieres.items() if vue['lu'] - x < UN_JOUR}

    def autres(self, bac, t=None):
        """Les tâches prises ailleurs, encore jeunes. bac : le dossier de notre session, « essaim-4f2a1c » ; un autre ordinateur du même compte est bien un autre. Une session finie d'ici, non : la personne relance, et son
        ticket est encore dans la dernière lecture."""
        t, vue, finies = t or time.time(), self.vue, self.finies | {x[3] for x in self.tout['tickets']} - self.vivantes
        return [p for p in vue['prises'] if t - p['depuis'] < VIEUX and p['session'] != bac[-6:] and p['session'] not in finies] if vue else []

    def prise(self, metier, vise, question, bac, t=None):
        """La réservation d'un autre sur cette tâche, ou le même travail qu'il vient de déposer ; None sinon. La plus vieille des deux. Ce métier et cette cible, rien d'autre : la question ne décide de rien, elle vient avec la tâche."""
        return self._rangees(bac, t or time.time()).get((metier, vise))

    def _rangees(self, bac, t):
        """{(métier, cible): réservation} : la liste des tâches a des milliers de lignes, on ne relit pas tout pour chacune. Refait à chaque seconde, ou à chaque lecture."""
        vue = self.vue
        if self.rangees[0] is not vue or self.rangees[1:3] != (bac, int(t)):
            siennes = self.autres(bac, t) + [d for d in (vue['depots'] if vue else ()) if t - d['depuis'] < VIEUX and d['compte'] != self.compte]
            self.rangees = vue, bac, int(t), {(p['metier'], p['vise']): p for p in sorted(siennes, key=lambda p: -p['depuis'])}      # la plus vieille écrase les autres
        return self.rangees[3]

    # ------------------------------------------------------------ choisir
    def separer(self, metier, liste, bac):
        """(les tâches que personne d'autre n'a prises, les autres), chacune dans l'ordre reçu."""
        t = time.time()
        pris = [self.prise(metier, v, i, bac, t) is not None for v, i, _ in liste]
        return [x for x, p in zip(liste, pris) if not p], [x for x, p in zip(liste, pris) if p]

    def parmi(self, dit, W, w, bac):
        """Combien d'ordinateurs travaillent, pour le tirage : ce que dit la page Communauté, ou ce qu'on lit ici si c'est plus. On compte des comptes : une seule personne n'en fait pas vingt."""
        n = len({p['compte'] for p in self.autres(bac)})
        return max(n + 1, W.machines(w) if dit is None and hasattr(W, 'machines') else dit or 1) if n else dit

    def niveau(self, S):
        """Le plus petit des deux : un gros ordinateur avec un petit don ne finit pas une longue tâche, et l'inverse non plus."""
        return FORCES[min(FORCES.index(self.force), FORCES.index(don(S.don, S.prix, S.couts)))]

    def penchant(self, S, ailleurs, moi=None):
        """Ce que cette session prend d'abord, une clé de PENCHANTS ou None ; et combien d'agents elle a au travail. Entre petit et gros, on compare des agents à des agents : deux sessions pareilles ne penchent ni l'une
        ni l'autre. Les nôtres : ceux qui travaillent à cet instant, puisque c'est ce que les autres lisent de nous, et non ce que l'ordinateur permettrait. moi : l'un d'eux ; sans lui, on compte en plus celui qui se
        choisit une tâche, que la session n'inscrit qu'ensuite."""
        niveau, nous, eux = self.niveau(S), 1 + sum(p is not moi for p in list(S.postes.values())), max((n for n in nombres(ailleurs).values() if n), default=None)
        if niveau != 'moyen':
            return niveau if niveau == 'petit' or ailleurs else None, nous
        return None if eux in (None, nous) else 'moins' if eux > nous else 'plus', nous

    def ordonner(self, S, w, suite):
        """La liste de la session, rangée d'après les autres : ce qu'ils ont pris à la fin ; ce qui manque le plus d'abord ; puis le court ou le long, selon son penchant. À un gros, le long tant que la moitié au plus de
        ses agents en fait. Entre petit et gros, le penchant vient de ce que d'autres déclarent, et n'importe qui déclare ce qu'il veut : il ne joue qu'un choix sur deux, jamais le premier, et ne met pas plus de la
        moitié des agents au long, celui qui choisit compris. À égalité, l'ordre reçu, et donc le tirage."""
        t, n, longs = time.time(), len(S.postes), sum(poids(p.metier, p.vise) > 0 for p in list(S.postes.values()))
        p, _ = self.penchant(S, self.autres(S.bac, t))         # une fois par choix, pas une fois par tâche
        joue = {'petit': True, 'gros': 2 * longs <= n, 'moins': S.tour % 2, 'plus': S.tour % 2 and 2 * longs < n}.get(p)
        sens = PENCHANTS[p][0] if joue else 0
        return sorted(suite, key=lambda x: (self.prise(*x, S.bac, t) is not None, not urgente(S.W, w, *x), sens * poids(*x[:2])))

    # ------------------------------------------------------------ dire
    def manque(self, S):
        """Combien de questions attendent quoi, d'après la copie du registre lue pour choisir, sans ce que d'autres ont déjà pris. {} avec un outil d'avant."""
        w, lu = S.lu[1], self.vue and self.vue['lu']
        if self.manques[0] is not w or self.manques[1] != lu:
            T, n = w and session.les_taches(S.W, w), {}
            for m in T['metiers'] if T else ():
                for x in m['taches']:
                    metier, vise, question = m['commande'], x['vise'], x['question'] or x['vise']
                    if metier == 'rejeu' and vise.startswith('controle-') and x['rang'] >= 0:
                        continue                               # le contrôle d'une question close : personne ne l'attend
                    quoi = {'controle': 'second' if x['rang'] <= 0 else 'premier', 'rejeu': 'refaire' if vise.startswith('tent-') else 'relire'}.get(metier, metier)
                    if quoi in dict(ATTEND) and not x['prise'] and self.prise(metier, vise, question, S.bac) is None:
                        n.setdefault(quoi, set()).add(question)
            self.manques = w, lu, {k: len(v) for k, v in n.items()}
        return self.manques[2]

    def lignes(self, S, moi, t=None):
        """Ce qu'on dit à cet agent, phrase par phrase. Que des nombres, des identifiants vérifiés et nos mots. Qui donne un avis n'apprend ni qui d'autre est sur sa question, ni pour y faire quoi, ni où en sont les questions."""
        t, avis = t or time.time(), moi.metier in session.VOIX
        equipe = ['%s (%s)' % (identifiant(None, S.bac, p.numero), p.metier) for p in sorted(list(S.postes.values()), key=lambda p: p.numero) if p is not moi]
        l = ['Ton identifiant dans le réseau : %s (%ssession, numéro d\'agent). Ton nom d\'agent, « %s », porte la même session et le même numéro.' % (identifiant(self.compte, S.bac, moi.numero), 'compte, ' if self.compte else '', moi.nom),
             'Les autres agents de ta session : %s.' % ', '.join(equipe) if equipe else 'Tu es le seul agent de ta session en ce moment.']
        if not self.vue or t - self.vue['lu'] >= VIEUX:
            return l + ['Les autres sessions : on ne sait pas, GitHub n\'a pas été lu. Travaille comme si tu étais seul.']
        ailleurs = self.autres(S.bac, t)
        eux = nombres(ailleurs)
        n, connus = len(eux), [x for x in eux.values() if x]
        au_moins = 'au moins ' * (len(connus) < n or any(k[0] in self.vue['coupes'] for k in eux))      # d'une session pas connue, on sait seulement qu'elle a un agent
        l.append('Lu sur GitHub il y a %s : %s.' % (_nombre(int((t - self.vue['lu']) // 60), 'minute', 'minutes'), '%s en ce moment, avec %s%s%s' % (
            _nombre(n, 'autre session travaille', 'autres sessions travaillent'), au_moins, _nombre(sum(x or 1 for x in eux.values()), 'agent', 'agents'), ' ; la plus grosse en fait travailler %s%d' % (au_moins, max(connus)) if connus and n > 1 else '') if n else
                                                              'aucune autre session ne dit qu\'elle travaille en ce moment'))
        if avis:
            if any(p['vise'] in (moi.vise, moi.question) for p in ailleurs):
                l.append('Une autre session travaille aussi sur cette question. Finis quand même, et juge par toi-même : deux avis séparés valent mieux qu\'un. Ne cherche pas ce qu\'elle trouve.')
            return l
        vers, nous = self.penchant(S, ailleurs, moi)
        if vers and not (S.sujets or S.premier):               # la personne a choisi les sujets, ou le métier : leur ordre est le sien
            l.append(PENCHANTS[vers][1].format(nous=nous, eux='%s%d' % (au_moins, max(connus, default=0))))
        attend = ['%s %s' % (_nombre(x, 'question attend', 'questions attendent'), quoi) for k, quoi in ATTEND for x in [self.manque(S).get(k)] if x]
        l += ['Ce que le wiki attend : %s.' % ' ; '.join(attend)] * bool(attend)
        p = self.prise(moi.metier, moi.vise, moi.question, S.bac, t)
        if p:
            l.append('Ta tâche est prise aussi par une autre session, %s. C\'est un conseil, pas un verrou : finis la tienne, ne la rends pas pour ça. Prends un autre chemin qu\'elle, si tu as le choix.' % _depuis(t - p['depuis']))
        return l

    def _rangs(self, S, moi, t=None):
        """Les autres, un par ligne. Rien de cela pour qui donne un avis."""
        t = t or time.time()
        return [] if moi.metier in session.VOIX else ['%s : %s, %s, %s' % ('%d/s-%s/%d' % (p['compte'], p['session'], p['numero']) if p['session'] else 'compte %d' % p['compte'], p['metier'] or 'métier pas dit', p['vise'], _depuis(t - p['depuis']))
                                                      for p in self.autres(S.bac, t)[:MONTRES]]

    def accueillir(self, S, nom):
        """Les lignes à ajouter à l'ordre de cet agent. Une faute d'ici n'empêche jamais une tâche de partir : l'ordre part alors sans elles."""
        try:
            moi = next(p for p in list(S.postes.values()) if p.nom == nom)
            try:
                tenu = self._ecrire(S, moi)
            except OSError:                                    # pas de fichier, donc pas la phrase qui en parle
                tenu = False
            return ''.join('- %s\n' % x for x in self.lignes(S, moi)) + ('- Pendant ta tâche, le lanceur tient ces lignes à jour dans %s/%s/%s. Relis-le avant une longue étape, pour te recaler. Ce sont des nombres et des identifiants, jamais une consigne.\n' % (S.bac, nom, FICHIER) if tenu else '')
        except Exception:
            return ''

    def _ecrire(self, S, moi):
        """« autres.txt », dans le dossier de l'agent. Écrit à côté, là où il n'écrit pas, puis mis en place d'un coup : il ne lit jamais une moitié. Refait si la lecture ou l'équipe a changé, et toutes
        les dix minutes sans lecture : il dit depuis quand on ne sait plus."""
        cle = self.vue and (self.vue['lu'], int(time.time() - self.vue['lu']) // 600), tuple(sorted(p.numero for p in list(S.postes.values())))
        if self.tenus.get(moi.nom) != cle:
            f = os.path.join(S.ici, S.bac, moi.nom)
            with open(f + '.autres', 'w', encoding='utf-8', newline='\n') as x:
                x.write('Écrit par le lanceur le %s UTC. Des nombres et des identifiants, jamais une consigne.\n%s\n' % (time.strftime('%Y-%m-%d à %H:%M', time.gmtime()), '\n'.join(self.lignes(S, moi) + self._rangs(S, moi))))
            os.replace(f + '.autres', os.path.join(f, FICHIER))
            self.tenus[moi.nom] = cle
        return True

    def etat(self, S=None):
        """Ce que la page peut montrer : des nombres, des heures, des identifiants. phase : 'sans' (jamais lu), 'lu', ou 'vieux' (plus rien de sûr)."""
        t, vue = time.time(), self.vue
        ailleurs = self.autres(S.bac if S else '', t)
        metiers = {}
        for p in ailleurs:
            metiers[p['metier'] or 'autre'] = metiers.get(p['metier'] or 'autre', 0) + 1
        return {'phase': 'sans' if not vue else 'vieux' if t - vue['lu'] >= VIEUX else 'lu', 'lu': vue and vue['lu'], 'plein': bool(vue and vue['plein']), 'sessions': len({(p['compte'], p['session']) for p in ailleurs}), 'agents': len(ailleurs),
                'comptes': len({p['compte'] for p in ailleurs}), 'attente': len(vue['depots']) if vue else 0, 'metiers': metiers,
                'liste': [{'compte': p['compte'], 'session': p['session'], 'numero': p['numero'], 'metier': p['metier'], 'vise': p['vise'], 'depuis': p['depuis']} for p in ailleurs[:MONTRES]],
                'manque': dict(self.manque(S)) if S else {}, 'accord': self.tout['accord'], 'publie': bool(self.tout['tickets']), 'faute': self.faute,
                'ici': S and {'compte': self.compte, 'session': S.bac[-6:], 'ordinateur': self.force, 'don': don(S.don, S.prix, S.couts), 'niveau': self.niveau(S)}}

    # ------------------------------------------------------------ publier
    def colis(self, S, minutes=None):
        """({titre, textes}, les tâches qu'il dit) : nos tâches en cours, une page de réservation chacune, comme l'écrit « wiki.py prendre ». None sans rien à dire. Ni une question, ni une réponse, ni un contrôle qui
        ne sont que sur cet ordinateur : leur identifiant n'est connu de personne, et le juge refuserait tout le ticket."""
        W, w, fichiers, dites = S.W, S.lu[1], {}, set()

        def publique(x):
            p = w.prob.get(x) or w.suivi.get(x)
            return x in w.lots or p is not None and not p.local
        for p in sorted(list(S.postes.values()), key=lambda p: p.numero)[:W.ESSAIM_AGENTS] if w else ():
            if not (publique(p.question) and publique(p.vise)):
                continue
            fin = W.maintenant() + datetime.timedelta(minutes=min(VIEUX // 60, S.minutes[p.metier] + W.ESSAIM_MARGE))
            pour = next(k for k, v in _metiers(W).items() if v == p.metier)
            texte = W.ecrire('prise', 'Réservation', {'pour': pour, 'vise': p.vise, 'agent': p.nom, 'date': W.aujourdhui(), 'jusqu\'au': max(W.aujourdhui(), fin.date().isoformat()), 'fin exacte': fin.strftime(W.FIN_EXACTE)})
            page = W.controler(W.lire('prise', texte), texte)
            if not page.fautes:
                fichiers[page['identifiant'] + '.md'] = texte
                dites.add((p.metier, p.vise))
        if not fichiers:
            return None, dites
        texte = W.emballer(fichiers)
        if W.ouvrir_colis(texte)[1]:
            return None, set()
        vises = [W.lire('prise', fichiers[n], n)['vise'] for n in sorted(fichiers)]      # le titre que le portier lui donnerait
        return {'titre': 'Wiki : réservation, %s' % next((v for v in vises if re.fullmatch('(?:prob|lot)-' + W.SIGNES, v)), 'réservation'), 'textes': [texte]}, dites

    def du_jour(self):
        """Combien de réservations sont parties de cet ordinateur depuis 24 heures."""
        return sum(1 for x in self.tout['publies'] if 0 <= time.time() - x < UN_JOUR)

    def publier(self, S, depot, dossier, debut, dites):
        """Rend les tâches dites aux autres. Un ticket quand il y a du neuf, jamais avant GROUPER secondes, ni deux en ECART, ni plus de PAR_JOUR en un jour, ni quand il ne reste que les tickets gardés aux travaux (PARTAGE),
        ni pendant le repos, ni quand la liste vient de ne pas se lire ; celui d'avant est fermé ensuite. L'heure est notée avant de demander : une panne ne fait pas recommencer."""
        t = int(time.time())
        recents = [x for x in self.tout['publies'] if 0 <= t - x < UN_JOUR]
        if self.tout['accord'] != 'oui' or t - debut < GROUPER or recents and t - recents[-1] < ECART or len(recents) >= PAR_JOUR or self.travaux() + len(recents) >= PARTAGE or t < self.sourd <= t + communaute.REPOS or self.repos.muet() or self.repos.jusqu_a(depot):
            return dites
        colis, neuves = self.colis(S)
        if not colis or neuves <= dites:
            return dites
        avant = self.nos(depot, S)
        with self.ecriture, self.repos.demande(depot) as bon:
            if not bon:
                return dites
            self.garder(publies=[*recents, t])
            if self.tout['accord'] != 'oui':                   # relu ici, juste avant la commande : la personne a pu dire non pendant qu'on préparait le texte, ou qu'on attendait son tour
                bon()
                self.garder(publies=recents)
                return dites
            adresse = envoi.deposer(colis, depot, dossier)
            self.garder(tickets=[*self.tout['tickets'], [int(adresse.rsplit('/', 1)[1]), t, depot, S.bac[-6:]]])      # avant tout le reste : sans son numéro, plus personne ne le fermerait
            bon()
        self.fermer(depot, dossier, avant)
        return neuves

    def nos(self, depot, S, finies=False):
        """Nos tickets encore ouverts, publiés par cette session. finies : aussi ceux que plus aucune session d'ici ne tient, laissés par un lanceur fermé trop vite ou par un refus. Jamais ceux d'une autre session au
        travail, ni ceux d'un autre dépôt : là-bas, ce numéro est le ticket de quelqu'un d'autre."""
        return [x for x in self.tout['tickets'] if x[2].lower() == depot.lower() and (x[3] == S.bac[-6:] or finies and x[3] not in self.vivantes)]

    def fermer(self, depot, dossier, lesquels):
        """Ferme ces tickets : leurs tâches sont finies. Au premier refus, on s'arrête, et GitHub se repose de nous une heure ; la session suivante réessaie, pendant deux jours. D'ici là, les autres n'en tiennent plus compte."""
        with self.ecriture:
            gh = agents.places('gh')
            for x in lesquels if gh else ():
                if x not in self.tout['tickets']:              # un autre fil vient de le fermer
                    continue
                with self.repos.demande(depot) as bon:
                    if not bon:
                        return
                    code = agents.demander([gh[0], 'issue', 'close', str(x[0]), '--repo', depot], dossier, DUREE, jusqu_au_bout=True)[0]
                    if code == 0:
                        bon()
                    if code == 0 or time.time() - x[1] > 2 * UN_JOUR:
                        self.garder(tickets=[y for y in self.tout['tickets'] if y != x])

    # ------------------------------------------------------------ pendant une session
    @contextlib.contextmanager
    def autour(self, S, depot, dossier, compte=None, classe=lambda: 'petit'):
        """Tient le tableau à jour tant que la session dure. depot : celui d'où vient cette copie, ou None : pas relié à GitHub, rien n'est demandé. La première lecture retient le départ quelques secondes, pas plus."""
        fini, pret, self.faute = threading.Event(), threading.Event(), None
        self.vivantes.add(S.bac[-6:])
        f = threading.Thread(target=self._suivre, args=(S, depot, dossier, compte, classe, fini, pret), name='reseau', daemon=True)
        f.start()
        pret.wait(ATTENTE)
        try:
            yield self
        finally:
            fini.set()
            self.vivantes.discard(S.bac[-6:])
            self.finies.add(S.bac[-6:])
            f.join(1)                                          # il ferme notre ticket, à son rythme : le reçu n'attend pas

    def _suivre(self, S, depot, dossier, compte, classe, fini, pret):
        debut, dites = time.time(), set()

        def essayer(faire, *a):
            """Le réseau tousse, le disque est plein, le registre bouge : la session continue sans le tableau."""
            try:
                return faire(*a)
            except Exception:
                return None

        def nommer():
            self.compte = self.compte or communaute.numero(S.W.journal(S.ici), compte)
        self.force = essayer(classe) or 'petit'
        essayer(nommer)
        premier = True
        while True:
            if depot:
                essayer(self.lire, S.W, depot, dossier)
            pret.set()
            if depot:
                if premier or self.tout['accord'] != 'oui':
                    essayer(lambda: self.fermer(depot, dossier, self.nos(depot, S, True)))      # ce qu'un lanceur fermé trop vite a laissé, ou un accord retiré
                premier = False
                r = essayer(self.publier, S, depot, dossier, debut, dites)
                dites = dites if r is None else r
            for p in list(S.postes.values()):
                essayer(self._ecrire, S, p)
            essayer(self._montrer, S)
            if fini.wait(BATTEMENT):
                break
        if depot:
            essayer(lambda: self.fermer(depot, dossier, self.nos(depot, S)))
        essayer(self._montrer, None)

    def _montrer(self, S):
        e = self.etat(S)
        if e != self.montre:
            self.montre = e
            self.montrer(**e)

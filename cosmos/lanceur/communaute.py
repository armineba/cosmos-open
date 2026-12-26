# -*- coding: utf-8 -*-
"""La page « Communauté » : ce qui sert le plus maintenant, ce qui manque, combien de comptes ont déposé depuis une heure, et le tableau de ce que chacun a fait avancer.

  panneaux(…)       ce qui se calcule ici, avec la copie du registre que la personne a déjà ; rien n'est demandé à personne
  lire_actifs(…)    le seul nombre qui se lit chez GitHub, par l'outil « gh » de la personne : deux lectures, jamais une écriture
  tableau(…)        ce que la page montre d'atelier/tableau.json, écrit par la machine du dépôt et venu avec la mise à jour. Il se montre, et ne décide de rien
  Memoire           ce qui reste d'une fois à l'autre : la dernière visite, le dernier nombre, et l'heure avant laquelle on ne redemande rien
  Repos             après un refus de GitHub, une heure sans rien lui demander : ni cette page, ni le tableau du réseau (reseau.py)

N'importe qui peut écrire un ticket. Rien de ce qu'il écrit ne sort d'ici : ni titre, ni texte, ni nom de compte ; seulement des nombres, des heures, des identifiants à la forme connue et des
mots d'une liste fermée. Le titre d'une question vient de la copie du registre, mais un inconnu a pu l'écrire : il est nettoyé, coupé, et la page le montre comme du texte.
"""
import contextlib
import datetime
import json
import os
import re
import stat
import threading
import time
import unicodedata

import agents
import conduite
import maj
import session

HEURE, TOUTES_LES, REPOS = 3600, 600, 3600                     # secondes : la durée regardée ; entre deux lectures, au moins ; après une lecture ratée, plus rien pendant ce temps
UNE_PAGE, LU_MAX, DUREE, EN_AVANCE = 100, 20_000, 20, 300      # tickets d'une lecture ; octets gardés d'une réponse ; secondes laissées à « gh » ; une date plus loin que cela dans l'avenir : c'est l'heure d'ici qui est fausse
VUES, TITRE = 5, 80                                            # questions montrées, les plus avancées d'abord ; signes gardés d'un titre
RELAIS, COUREURS, BARRES = 5, 4, 14                            # du tableau : questions montrées, comptes d'une ligne (les derniers), jours de la petite suite de barres
MACHINE, VERDICT = 'github-actions[bot]', '<!-- cosmos-verdict v1 -->'      # le compte des machines du dépôt, et la première ligne de leur réponse à un dépôt (juge/juger.py)
IDENTIFIANT = re.compile('(?:prob|lot)-[0-9a-f]{10}(?:[0-9a-f]{22})?')
_QUAND = '([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z)'
ECRIVENT = ('OWNER', 'MEMBER', 'COLLABORATOR')                # le lien que GitHub donne entre l'auteur d'un ticket et le dépôt : ceux dont le portier laisse les tickets tranquilles (juge/portier.py, la même liste)
TICKET = re.compile('([0-9]{1,12})\t%s\t(true|false)\t(true|false)\t(true|false)\t([0-9]{0,20})(?:\t([A-Z_]{0,40}))?' % _QUAND)      # numéro, date, verrouillé, pas une demande de fusion, titre de l'outil, numéro du compte, lien de l'auteur avec le dépôt (absent : aucun droit)
REPONSE = re.compile('([0-9]{1,12})\t%s\t(true|false)\t(true|false)' % _QUAND)                                   # numéro du ticket, date, écrit par la machine, un verdict
UTILES = (('dementi', 'dementi', 'chercher'), ('troisieme_voix', 'rejeu', 'chercher'), ('rejeu', 'rejeu', 'resoudre'), ('second_controle', 'controle', 'chercher'), ('tentative', 'tentative', 'resoudre'), ('controle', 'controle', 'chercher'),
          ('resserrement', 'resserrement', 'chercher'), ('relecture', 'relecture', 'chercher'))      # du plus utile au moins utile : ce qui fait entrer une question ou tenir une réponse, puis ce qui le prépare


class Illisible(ValueError):
    """La réponse n'a pas la forme demandée : on n'en garde rien."""


class Refus(Illisible):
    """GitHub a dit non."""


# ================================================================ ce qui se calcule ici
PORTE = (('pas_mesure', r'on n\'a pas encore mesuré combien'),      # pourquoi aucune question n'entre encore dans le wiki, tel que le dit wiki.py -> un code (conduite.code_de)
         ('laisse', r'le contrôle laisse encore passer (\d+) idées? déjà faites? sur (\d+)(?:, mesuré le ([\d/]+))?(?: \(intervalle à 95 % : (.+)\))?'))


def panneaux(S, index, titres, siens, compte, depuis):
    """S : une session qui ne partira pas ; elle sait ce que cet agent-là pourrait prendre. index : wiki/index.json. siens : ce que la personne a déposé d'ici ; compte : son nom chez GitHub, ou None ;
    depuis : combien de lignes avait le registre à sa dernière visite, ou None. Un panneau sans donnée vaut None, ou une liste vide."""
    w = S.W.Wiki(S.ici)
    T = session.les_taches(S.W, w)                             # None avec un outil d'avant : ni « le plus utile », ni les quatre cases
    manquent = voix(T, titres) if T else []
    porte = T and T['porte']
    r = {'chemin': chemin(S.W, index), 'utile': T and utile(S, w, T), 'porte': porte, 'porte_code': porte and conduite.code_de(porte, PORTE), 'voix': manquent[:VUES], 'autres': len(manquent[VUES:]), 'visite': None, 'lignes': None, 'numero': None}
    try:
        lignes = S.W.journal(S.ici)
    except S.W.JournalAbime:                                   # l'outil le dira à qui dépose ; ici, il manque un panneau, et la visite d'avant reste la dernière
        return r
    return dict(r, visite=visite(S.W, w, lignes, siens, compte, depuis), lignes=len(lignes), numero=numero(lignes, compte))


def chemin(W, index):
    """[pistes, à vérifier, sujets, réponses qui tiennent], tels que l'outil les a comptés."""
    compte = lambda x: x if type(x) is int and x >= 0 else None
    index = index if isinstance(index, dict) else {}
    a, c = (x if isinstance(x, dict) else {} for x in (index.get('atelier'), index.get('comptes')))
    r = [compte(a.get('pistes')), compte(a.get('a_verifier')), None if not c or None in map(compte, c.values()) else sum(c.values()), compte(c.get(W.TIENT))]
    return None if None in r else r


def utile(S, w, T):
    """Ce qui sert le plus, parmi ce que cet agent peut prendre d'ici : {quoi, combien, metier, travail}, ou None."""
    rangs = {(m['commande'], t['vise']): t['rang'] for m in T['metiers'] for t in m['taches']}
    for quoi, metier, travail in UTILES:
        l = S.tirees(w, metier, session.REFAIT[travail])
        n = len({i for _, _, i in l}) if quoi == 'troisieme_voix' else sum(quoi != 'second_controle' or rangs.get((metier, v), 1) <= 0 for _, v, _ in l)      # une question attend, avec ses deux contrôles à relire ; rang 0 et moins : un premier avis est là, il en faut un autre
        if n:
            return {'quoi': quoi, 'combien': n, 'metier': metier, 'travail': travail}


def titres_en_chemin(atelier):
    """{identifiant: titre} des questions qui ne sont pas encore des sujets, d'après atelier/index.json."""
    return titres(atelier, 'a_verifier', 'pistes')


def titres(index, *cles):
    """{identifiant: titre} des questions rangées sous ces mots dans wiki/index.json ou atelier/index.json."""
    listes = [index.get(k) for k in cles] if isinstance(index, dict) else []
    return {p['id']: p['titre'] for l in listes if isinstance(l, list) for p in l if isinstance(p, dict) and isinstance(p.get('id'), str) and isinstance(p.get('titre'), str)}


def au_propre(titre):
    """Sur une ligne, sans signe de contrôle ni signe invisible (certains retournent le sens de lecture), et coupé ; None s'il ne reste rien."""
    return conduite.court(''.join(' ' if unicodedata.category(x)[0] == 'C' else x for x in titre), TITRE) or None


def voix(T, titres):
    """Les questions en chemin : quatre cases (deux contrôles, la relecture, la recherche de démenti) et ce qu'attend chacune. Pas celles où tout reste à faire : elles sont dans « à contrôler »."""
    r = []
    for ident, v in T['voix'].items():
        cases = [v['controles'] > 0, v['controles'] > 1, v['relecture'], v['dementi']]
        attend = 'avis' if v['suspendue'] else 'controle' if not cases[1] else 'confiance' if not v['confiance'] else 'relecture' if not cases[2] else 'dementi' if not cases[3] else None
        if any(cases) and attend and IDENTIFIANT.fullmatch(ident):
            r.append({'id': ident, 'titre': au_propre(titres.get(ident) or ''), 'cases': cases, 'attend': attend})
    return sorted(r, key=lambda x: (-sum(x['cases']), x['id']))


def visite(W, w, lignes, siens, compte, depuis):
    """Ce que le registre a reçu pour cette personne depuis sa dernière visite : des nombres, ou None. Le registre ne fait que grandir ; plus court qu'avant, c'en est un autre, et il n'y a rien à dire."""
    if depuis is None:
        return None
    noms = lambda j: {f[:-3] for f in j['fichiers']}
    siens = set(siens).union(*(noms(j) for j in lignes if compte and str(j.get('compte')).lower() == compte.lower()))
    pages, neuves = {p['identifiant']: p for g in W.CREES for p in w.pages[g]}, lignes[depuis:]
    autres = [pages[x] for j in neuves for x in noms(j) - siens if x in pages]
    vises = lambda genre, champ: [p[champ] for p in autres if p.genre == genre and p[champ] in siens]
    r = {'acceptes': sum(bool(noms(j) & siens) for j in neuves), 'controlees': len(set(vises('controle', 'problématique'))), 'refaits': len(set(vises('rejeu', 'fichier rejoué'))), 'reponses': len(vises('tent', 'problématique'))}
    return r if any(r.values()) else None


# ================================================================ le tableau de la communauté
def tableau(depot, *reste):
    """Ce que la page montre d'atelier/tableau.json (montrer), ou None : pas de fichier, pas d'outil (une vieille copie), un lien, une autre forme, une autre version. Ce n'est pas une panne :
    il manque un panneau, et tout le reste marche. L'outil juge le fichier, clé par clé ; ici, il n'est ni deviné, ni recalculé."""
    f = os.path.join(depot, 'atelier', 'tableau.json')
    vrai = os.path.join(os.path.realpath(depot), 'atelier', 'tableau.json')
    try:
        if not stat.S_ISREG(os.lstat(f).st_mode) or os.path.normcase(os.path.realpath(f)) != os.path.normcase(vrai):      # lui, ou le dossier où il est rangé, mène ailleurs
            return None
        T = session.wiki(depot, ('wiki', 'outils', 'tableau.py'))
        with open(f, 'rb') as x:
            t = T.lire(x.read(T.OCTETS + 1))
        return montrer(T, t, *reste) if t else None
    except Exception:                                          # un outil d'une autre version peut manquer de n'importe quoi, ou accepter une forme inconnue ici
        return None


def numero(lignes, compte):
    """Le numéro de ce compte, d'après son dernier dépôt au registre, ou None. « gh » ne donne ici que le nom, et on ne demande rien de plus à GitHub."""
    vus = [j.get('compte_id') for j in lignes if compte and str(j.get('compte')).lower() == compte.lower()]
    return vus[-1] if vus and type(vus[-1]) is int and vus[-1] > 0 else None


def instant(le, heure):
    """Le jour et l'heure d'un pas, en secondes, ou None : l'heure manque, ou ne se lit pas (29:59, des chiffres d'une autre écriture). Reste alors le jour."""
    if not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}', '%s %s' % (le, heure)):
        return None
    try:
        return int(datetime.datetime.strptime('%s %s' % (le, heure), '%Y-%m-%d %H:%M').replace(tzinfo=datetime.timezone.utc).timestamp())
    except ValueError:
        return None


def montrer(T, t, en_chemin, admis, numero, maintenant):
    """Le tableau tel que la page le reçoit, ou None si rien n'est encore entré. en_chemin, admis : les titres des questions de l'atelier et de celles du wiki. numero : le compte de la personne, ou None.
    Aucune « cle » ne part vers la page : elle y devient « toi », un nom que la personne a demandé à montrer, ou rien."""
    if not t['depots']:
        return None
    moi, noms, heures = numero and T.cle(numero), {x['cle']: x['nom'] for x in t['comptes']}, {}
    for le, heure, _, sujet, cle in t['pas']:
        quand = instant(le, heure)
        for k in (sujet, cle) if quand is not None else ():
            heures[k] = max(heures.get(k, ('', 0)), (le, quand))
    entre = lambda k, le: [le, heures[k][1] if heures.get(k, ('',))[0] == le else None]      # le jour d'un accord, et son heure si on la sait
    qui = lambda cle: cle and {'toi': cle == moi, 'nom': noms.get(cle)}                      # un pas d'avant les tickets n'a pas de compte
    comptes = [{'toi': x['cle'] == moi, 'nom': x['nom'], 'part': x['hors_rang'], 'tout': x['tout'], 'mois': x['mois'], 'rang': x['rang'], 'entre': entre(x['cle'], x['dernier'])}
               for x in t['comptes'] if any(x['tout'] + x['mois']) or x['cle'] == moi]      # sans aucun nombre, une ligne ne dit rien ; elle compte dans « collaborent »
    jours = {}
    for le, n, _ in t['jours']:
        jours[le] = jours.get(le, 0) + n
    ici = datetime.datetime.fromtimestamp(maintenant, datetime.timezone.utc).date()          # le jour universel, comme ceux du tableau
    barres = [jours.get((ici - datetime.timedelta(days=k)).isoformat(), 0) for k in reversed(range(BARRES))]
    relais = []
    for ident, pas in t['relais'].items():
        suite = []
        for mot, cle, _ in pas:
            if not suite or suite[-1][0] != cle:
                suite.append((cle, []))
            suite[-1][1].append(mot)
        if len(suite) > 1:                                     # quelqu'un est passé après un autre
            a_toi = moi is not None and pas[0][:2] == ['question', moi]
            relais.append({'id': ident, 'titre': au_propre(admis.get(ident) or en_chemin.get(ident) or ''), 'admis': ident in admis, 'avant': len(suite) > COUREURS, 'suite': [{'qui': qui(c), 'mots': m} for c, m in suite[-COUREURS:]],
                           'entre': entre(ident, pas[-1][2]), 'controlee': a_toi and any(mot in ('contrôle', 'déjà fait') and cle not in (None, moi) for mot, cle, _ in pas)})
    return {'jusqu_au': t['jusqu_au'], 'collaborent': t['collaborent'], 'une_voix': t['une_voix']['nombre'], 'colonnes': list(T.COLONNES), 'comptes': comptes, 'autres': t['autres'], 'semaine': sum(barres[-7:]), 'barres': barres,
            'relais': sorted(relais, key=lambda x: not x['controlee'])[:RELAIS]}      # d'abord les questions de la personne, puis les dernières touchées


# ================================================================ ce qui reste d'une fois à l'autre
class Repos:
    """Le repos promis à GitHub après un refus, commun à tout ce que le lanceur lui demande de lui-même : lire les actifs, lire le tableau du réseau, y publier, y fermer, envoyer un travail. Un petit fichier du
    dossier privé : {dépôt: heure avant laquelle on ne lui demande rien}. Il est relu à chaque fois : la page et le tableau ne se connaissent pas, et un lanceur rouvert doit le retrouver.
    Il est d'abord retenu ici : le fichier ne se lit pas, ou ne s'écrit pas ? On fait comme s'il n'existait pas. muet : ce lanceur a une autre raison de se taire (git a été refusé)."""
    VERROUS = {}                                               # un par fichier : la page et le tableau attendent chacun leur tour

    def __init__(self, dossier, muet=lambda: False):
        self.chemin, self.muet, self.fins = os.path.join(dossier, 'repos.json'), muet, {}
        self.verrou = self.VERROUS.setdefault(os.path.normcase(os.path.abspath(self.chemin)), threading.RLock())

    @staticmethod
    def _obstine(faire):
        """Un antivirus tient parfois un fichier un instant : trois essais. None si rien n'y fait."""
        for attend in (0.2, 0.2, 0):
            try:
                return faire()
            except OSError:
                time.sleep(attend)

    def _lus(self):
        try:
            with open(self.chemin, encoding='utf-8') as f:
                o = json.load(f)
        except (FileNotFoundError, ValueError, RecursionError):
            o = None
        return {k: v for k, v in o.items() if type(v) is int} if isinstance(o, dict) else {}

    def _noter(self, depot, fin):
        self.fins[depot.lower()] = fin

        def ecrire():
            tout = dict(self._lus(), **{depot.lower(): fin})
            with open(self.chemin + '.neuf', 'w', encoding='utf-8') as f:
                json.dump({k: v for k, v in tout.items() if v > time.time()}, f)
            os.replace(self.chemin + '.neuf', self.chemin)
        self._obstine(ecrire)

    def jusqu_a(self, depot):
        """La fin du repos de ce dépôt, ou 0. L'heure de l'ordinateur a pu reculer depuis : on n'attend jamais plus d'une heure."""
        with self.verrou:
            t = int(time.time())
            fin = max(x.get(depot.lower(), 0) for x in (self.fins, self._obstine(self._lus) or {}))
            if fin > t + REPOS:
                fin = t + REPOS
                self._noter(depot, fin)
            return fin if fin > t else 0

    def refuser(self, depot):
        """GitHub vient de dire non à autre chose qu'une demande faite ici : à un clic, ou à git."""
        with self.verrou:
            self._noter(depot, int(time.time()) + REPOS)

    @contextlib.contextmanager
    def demande(self, depot):
        """« with repos.demande(depot) as bon » : une demande à la fois. bon vaut None pendant le repos : ne rien demander. Sinon le repos est déjà noté quand la demande part, et seul bon() le lève :
        un refus, une exception ou un lanceur fermé au milieu le laissent. Sauf un disque d'ici qui refuse : GitHub n'y est pour rien."""
        with self.verrou:
            if self.muet() or self.jusqu_a(depot):
                yield None
            else:
                self._noter(depot, int(time.time()) + REPOS)
                try:
                    yield lambda: self._noter(depot, 0)
                except OSError:
                    self._noter(depot, 0)
                    raise


class Memoire:
    """Un petit fichier dans le dossier privé du lanceur : des nombres et des heures, jamais un nom."""
    CLES = ('lignes', 'visite', 'nombre', 'lu', 'pas_avant')

    def __init__(self, chemin, repos=None):
        self.chemin, self.verrou, self.lecture, self.repos = chemin, threading.Lock(), threading.Lock(), repos or Repos(os.path.dirname(chemin))
        try:
            with open(chemin, encoding='utf-8') as f:
                o = json.load(f)
        except (OSError, ValueError, RecursionError):
            o = None
        self.tout = {k: v for k, v in o.items() if k in self.CLES and type(v) is int and 0 <= v < 1 << 40 or k == 'genre' and v in ('juste', 'moins', 'plus')} if isinstance(o, dict) else {}
        self.avant = {k: self.tout.get(k) for k in ('lignes', 'visite')}      # la visite d'avant : elle reste celle-là tant que le lanceur est ouvert, sinon le panneau s'effacerait à la seconde ouverture

    def garder(self, **k):
        with self.verrou:
            tout = dict(self.tout, **k)
            with open(self.chemin + '.neuf', 'w', encoding='utf-8') as f:
                json.dump(tout, f)
            os.replace(self.chemin + '.neuf', self.chemin)
            self.tout = tout

    def libre(self, t):
        """A-t-on le droit de demander ? L'heure de l'ordinateur a pu reculer depuis : on n'attend jamais plus d'une heure."""
        if self.tout.get('pas_avant', 0) > t + REPOS:
            self.garder(pas_avant=t + REPOS)
        return t >= self.tout.get('pas_avant', 0)

    def actifs(self, t):
        """Le dernier nombre lu, avec son heure ; {} s'il n'y en a pas, ou s'il a plus d'un jour. vieux : on a voulu le relire depuis, sans y arriver."""
        o = self.tout
        return dict({k: o[k] for k in ('nombre', 'genre', 'lu')}, vieux=o.get('pas_avant', 0) > o['lu'] + TOUTES_LES) if {'nombre', 'genre', 'lu'} <= o.keys() and 0 <= t - o['lu'] < 24 * HEURE else {}

    def parmi(self, t):
        """Combien d'ordinateurs travaillent en ce moment, pour tirer une tâche ; None si on ne l'a pas lu depuis une heure."""
        o = self.actifs(t)
        return max(1, o['nombre']) if o and t - o['lu'] < HEURE else None


# ================================================================ les actifs dans l'heure
def _mot(texte):
    """Un texte écrit par les numéros de ses lettres : le filtre n'a aucun guillemet, que Windows lirait de travers s'il passait par un fichier .cmd."""
    return '([%s]|implode)' % ','.join(str(ord(x)) for x in texte)


def titre_de_l_outil(W):
    """Le titre que l'outil écrit, et que le portier exige (« titre_permis »)."""
    mots = '|'.join(sorted({g['mot'] for g in W.GENRES.values()} | {'démenti'}))
    return '^Wiki : (?:%s)(?:, (?:%s))*, (?:(?:prob|lot)-%s|réservation)$' % (mots, mots, W.SIGNES)


def filtres(W):
    """Ce que « gh » garde de chaque réponse, avant que rien n'arrive ici : combien il y en a, puis une ligne chacun. Un titre et un texte y deviennent « oui » ou « non »."""
    return ('length, (.[] | [.number, .created_at, .locked, .pull_request == null, (.title | test(%s)), .user.id, .author_association] | @tsv)' % _mot(titre_de_l_outil(W)),
            'length, (.[] | [(.issue_url | split(%s) | last), .created_at, (.user.login == %s and .user.type == %s), (.body | tostring | startswith(%s))] | @tsv)' % tuple(map(_mot, ('/', MACHINE, 'Bot', VERDICT))))


def dit_non(code, texte):
    """GitHub a-t-il refusé, d'après ce que « gh » dit de sa panne ? Coupée par nous, pas de réseau, 404, 5xx : non. Code 0 : le texte est la réponse, avec les mots de n'importe qui."""
    return bool(code and maj.NON.search(texte))


def _demander(gh, adresse, filtre, forme, depuis, dossier):
    """Une page de cent lignes au plus. « --method GET » : sans lui, « gh » ferait de ces champs un envoi."""
    champs = [x for c in ('state=all', 'sort=created', 'direction=desc', 'per_page=%d' % UNE_PAGE, 'since=' + depuis) for x in ('-f', c)]
    code, texte = agents.demander([gh, 'api', '--method', 'GET', '--hostname', 'github.com', adresse, *champs, '--jq', filtre], dossier, DUREE, au_plus=LU_MAX, erreurs='a_part')
    lignes = texte.splitlines()
    lues = [forme.fullmatch(x) for x in lignes[1:]]
    if dit_non(code, texte):
        raise Refus('gh a répondu %s' % code)
    if code != 0 or len(texte) >= LU_MAX or lignes[:1] != [str(len(lues))] or len(lues) > UNE_PAGE or None in lues:
        raise Illisible('gh a répondu %s' % code)
    return [m.groups() for m in lues]


def compter(tickets, reponses, t):
    """(nombre, 'juste' | 'moins' : au moins autant | 'plus' : plus de cent). Compte un compte dont un ticket reconnu est né dans l'heure, ou a reçu dans l'heure un verdict de la machine.
    Reconnu : au titre de l'outil, et verrouillé par le portier, ou d'un compte qui peut écrire dans le dépôt : le portier ne touche pas à ceux-là, et c'est GitHub qui le dit, pas le texte."""
    def dans_l_heure(le):
        x = t - datetime.datetime.strptime(le, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()
        if x < -EN_AVANCE:
            raise Illisible('l\'heure de cet ordinateur est fausse')
        return x <= HEURE
    reconnus = {n: compte for n, _, verrou, ticket, titre, compte, lien in tickets if ticket == titre == 'true' and (verrou == 'true' or lien in ECRIVENT) and compte}
    actifs = {reconnus[n] for n, le, *_ in tickets if dans_l_heure(le) and n in reconnus} | {reconnus[n] for n, le, machine, verdict in reponses if dans_l_heure(le) and machine == verdict == 'true' and n in reconnus}
    plein = UNE_PAGE in (len(tickets), len(reponses))
    return len(actifs), 'plus' if len(actifs) >= UNE_PAGE else 'moins' if plein else 'juste'


def lire_actifs(M, W, depot, dossier):
    """Lit le nombre, si c'est permis. Le repos d'une heure est écrit avant de demander, et raccourci si la lecture est bonne : un refus, une panne ou un lanceur fermé au milieu ne font jamais redemander plus tôt."""
    with M.lecture:                                            # deux demandes au même instant : la seconde attend, puis voit que c'est trop tôt
        gh, t = agents.places('gh'), int(time.time())
        if not gh or not M.libre(t):
            return
        with M.repos.demande(depot) as bon:                    # un refus fait au tableau du réseau vaut aussi pour cette lecture, et l'inverse
            if not bon:                                        # le nombre montré n'a pas pu être relu : la page le dit (« vieux »)
                return M.garder(pas_avant=M.repos.jusqu_a(depot) or t + REPOS)
            M.garder(pas_avant=t + REPOS)
            depuis = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t - HEURE - EN_AVANCE))
            try:                                               # l'une après l'autre : si la première est refusée, la seconde ne part pas
                tickets, reponses = (_demander(gh[0], 'repos/%s/%s' % (depot, ou), filtre, forme, depuis, dossier) for ou, filtre, forme in zip(('issues', 'issues/comments'), filtres(W), (TICKET, REPONSE)))
                nombre, genre = compter(tickets, reponses, t)
            except Refus:                                      # le repos reste ; le dernier nombre aussi, avec son heure
                return
            except ValueError:                                 # coupée, pas de réseau, 404, 5xx, ou on n'y comprend rien (« Illisible », ou une date qui n'existe pas) : cette page attend une heure, elle seule
                return bon()
            bon()
            M.garder(nombre=nombre, genre=genre, lu=t, pas_avant=t + TOUTES_LES)

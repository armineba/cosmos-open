# -*- coding: utf-8 -*-
"""La page « Communauté » : ce qui sert le plus maintenant, ce qui manque, et combien de comptes ont déposé depuis une heure.

  panneaux(…)       ce qui se calcule ici, avec la copie du registre que la personne a déjà ; rien n'est demandé à personne
  lire_actifs(…)    le seul nombre qui se lit chez GitHub, par l'outil « gh » de la personne : deux lectures, jamais une écriture
  Memoire           ce qui reste d'une fois à l'autre : la dernière visite, le dernier nombre, et l'heure avant laquelle on ne redemande rien

N'importe qui peut écrire un ticket. Rien de ce qu'il écrit ne sort d'ici : ni titre, ni texte, ni nom de compte ; seulement des nombres, des heures, des identifiants à la forme connue et des
mots d'une liste fermée. Le titre d'une question vient de la copie du registre, mais un inconnu a pu l'écrire : il est nettoyé, coupé, et la page le montre comme du texte.
"""
import datetime
import json
import os
import re
import threading
import time
import unicodedata

import agents
import conduite
import session

HEURE, TOUTES_LES, REPOS = 3600, 600, 3600                     # secondes : la durée regardée ; entre deux lectures, au moins ; après une lecture ratée, plus rien pendant ce temps
UNE_PAGE, LU_MAX, DUREE, EN_AVANCE = 100, 20_000, 20, 300      # tickets d'une lecture ; octets gardés d'une réponse ; secondes laissées à « gh » ; une date plus loin que cela dans l'avenir : c'est l'heure d'ici qui est fausse
VUES, TITRE = 5, 80                                            # questions montrées, les plus avancées d'abord ; signes gardés d'un titre
MACHINE, VERDICT = 'github-actions[bot]', '<!-- cosmos-verdict v1 -->'      # le compte des machines du dépôt, et la première ligne de leur réponse à un dépôt (juge/juger.py)
IDENTIFIANT = re.compile('(?:prob|lot)-[0-9a-f]{10}(?:[0-9a-f]{22})?')
_QUAND = '([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z)'
TICKET = re.compile('([0-9]{1,12})\t%s\t(true|false)\t(true|false)\t(true|false)\t([0-9]{0,20})' % _QUAND)      # numéro, date, verrouillé, pas une demande de fusion, titre de l'outil, numéro du compte
REPONSE = re.compile('([0-9]{1,12})\t%s\t(true|false)\t(true|false)' % _QUAND)                                   # numéro du ticket, date, écrit par la machine, un verdict
UTILES = (('dementi', 'dementi', 'chercher'), ('rejeu', 'rejeu', 'resoudre'), ('second_controle', 'controle', 'chercher'), ('tentative', 'tentative', 'resoudre'), ('controle', 'controle', 'chercher'),
          ('resserrement', 'resserrement', 'chercher'), ('relecture', 'relecture', 'chercher'))      # du plus utile au moins utile : ce qui fait entrer une question ou tenir une réponse, puis ce qui le prépare


class Illisible(ValueError):
    """La réponse n'a pas la forme demandée : on n'en garde rien."""


# ================================================================ ce qui se calcule ici
def panneaux(S, index, titres, siens, compte, depuis):
    """S : une session qui ne partira pas ; elle sait ce que cet agent-là pourrait prendre. index : wiki/index.json. siens : ce que la personne a déposé d'ici ; compte : son nom chez GitHub, ou None ;
    depuis : combien de lignes avait le registre à sa dernière visite, ou None. Un panneau sans donnée vaut None, ou une liste vide."""
    w = S.W.Wiki(S.ici)
    T = session.les_taches(S.W, w)                             # None avec un outil d'avant : ni « le plus utile », ni les quatre cases
    manquent = voix(T, titres) if T else []
    r = {'chemin': chemin(S.W, index), 'utile': T and utile(S, w, T), 'porte': T and T['porte'], 'voix': manquent[:VUES], 'autres': len(manquent[VUES:]), 'visite': None, 'lignes': None}
    try:
        lignes = S.W.journal(S.ici)
    except S.W.JournalAbime:                                   # l'outil le dira à qui dépose ; ici, il manque un panneau, et la visite d'avant reste la dernière
        return r
    return dict(r, visite=visite(S.W, w, lignes, siens, compte, depuis), lignes=len(lignes))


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
        n = sum(quoi != 'second_controle' or rangs.get((metier, v), 1) <= 0 for _, v, _ in S.tirees(w, metier))      # rang 0 et moins : un premier avis est là, il en faut un autre
        if n:
            return {'quoi': quoi, 'combien': n, 'metier': metier, 'travail': travail}


def titres_en_chemin(atelier):
    """{identifiant: titre} des questions qui ne sont pas encore des sujets, d'après atelier/index.json."""
    listes = [atelier.get(k) for k in ('a_verifier', 'pistes')] if isinstance(atelier, dict) else []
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


# ================================================================ ce qui reste d'une fois à l'autre
class Memoire:
    """Un petit fichier dans le dossier privé du lanceur : des nombres et des heures, jamais un nom."""
    CLES = ('lignes', 'visite', 'nombre', 'lu', 'pas_avant')

    def __init__(self, chemin):
        self.chemin, self.verrou, self.lecture = chemin, threading.Lock(), threading.Lock()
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
    return ('length, (.[] | [.number, .created_at, .locked, .pull_request == null, (.title | test(%s)), .user.id] | @tsv)' % _mot(titre_de_l_outil(W)),
            'length, (.[] | [(.issue_url | split(%s) | last), .created_at, (.user.login == %s and .user.type == %s), (.body | tostring | startswith(%s))] | @tsv)' % tuple(map(_mot, ('/', MACHINE, 'Bot', VERDICT))))


def _demander(gh, adresse, filtre, forme, depuis, dossier):
    """Une page de cent lignes au plus. « --method GET » : sans lui, « gh » ferait de ces champs un envoi."""
    champs = [x for c in ('state=all', 'sort=created', 'direction=desc', 'per_page=%d' % UNE_PAGE, 'since=' + depuis) for x in ('-f', c)]
    code, texte = agents.demander([gh, 'api', '--method', 'GET', '--hostname', 'github.com', adresse, *champs, '--jq', filtre], dossier, DUREE, au_plus=LU_MAX)
    lignes = texte.splitlines()
    lues = [forme.fullmatch(x) for x in lignes[1:]]
    if code != 0 or len(texte) >= LU_MAX or lignes[:1] != [str(len(lues))] or len(lues) > UNE_PAGE or None in lues:
        raise Illisible('gh a répondu %s' % code)
    return [m.groups() for m in lues]


def compter(tickets, reponses, t):
    """(nombre, 'juste' | 'moins' : au moins autant | 'plus' : plus de cent). Compte un compte dont un ticket reconnu par le portier est né dans l'heure, ou a reçu dans l'heure un verdict de la machine."""
    def dans_l_heure(le):
        x = t - datetime.datetime.strptime(le, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()
        if x < -EN_AVANCE:
            raise Illisible('l\'heure de cet ordinateur est fausse')
        return x <= HEURE
    reconnus = {n: compte for n, _, verrou, ticket, titre, compte in tickets if verrou == ticket == titre == 'true' and compte}
    actifs = {reconnus[n] for n, le, *_ in tickets if dans_l_heure(le) and n in reconnus} | {reconnus[n] for n, le, machine, verdict in reponses if dans_l_heure(le) and machine == verdict == 'true' and n in reconnus}
    plein = UNE_PAGE in (len(tickets), len(reponses))
    return len(actifs), 'plus' if len(actifs) >= UNE_PAGE else 'moins' if plein else 'juste'


def lire_actifs(M, W, depot, dossier):
    """Lit le nombre, si c'est permis. Le repos d'une heure est écrit avant de demander, et raccourci si la lecture est bonne : un refus, une panne ou un lanceur fermé au milieu ne font jamais redemander plus tôt."""
    with M.lecture:                                            # deux demandes au même instant : la seconde attend, puis voit que c'est trop tôt
        gh, t = agents.places('gh'), int(time.time())
        if not gh or not M.libre(t):
            return
        M.garder(pas_avant=t + REPOS)
        depuis = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t - HEURE - EN_AVANCE))
        try:                                                   # l'une après l'autre : si la première est refusée, la seconde ne part pas
            tickets, reponses = (_demander(gh[0], 'repos/%s/%s' % (depot, ou), filtre, forme, depuis, dossier) for ou, filtre, forme in zip(('issues', 'issues/comments'), filtres(W), (TICKET, REPONSE)))
            nombre, genre = compter(tickets, reponses, t)
        except ValueError:                                     # « Illisible », ou une date qui n'existe pas : le dernier nombre reste, avec son heure
            return
        M.garder(nombre=nombre, genre=genre, lu=t, pas_avant=t + TOUTES_LES)

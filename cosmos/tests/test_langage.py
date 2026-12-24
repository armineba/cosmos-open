# -*- coding: utf-8 -*-
"""Tests de langage.py (SONDE) sur un petit moteur fabriqué : ni modèle de langue, ni torch, ni données de brut/.

Le vrai code du langage tourne en entier (analyse, plan, opérations, vues, journal, tableau, rejeu) ; seul le moteur est
remplacé par « FauxMoteur » : 400 publications (W1000 à W1399) et 20 sujets (S0 à S19) tirés d'une graine fixe, une
recherche exacte en numpy aux mêmes conventions que moteur.py (d_min, d_max, cat, années, octet de citations, k par
constellation, zone du centre sans autre filtre). Tout est écrit dans tmp_path.
"""
import collections
import gc
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types

import numpy as np
import pytest

import langage as LG

N_OA, N_SUJETS, D = 400, 20, 8
THEMES = [None, 'Percolation', 'Bird Flocking', 'Power Grids', 'Option Pricing', 'Queues']


class Tab(np.ndarray):
    """Tableau numpy qui accepte les appels de torch faits par Briques (.to, .float)."""
    def to(self, *a, **k):
        return self

    def float(self):
        return self


class FauxTorch:
    @staticmethod
    def from_numpy(a):
        return np.asarray(a).view(Tab)

    @staticmethod
    def set_num_threads(n):
        pass

    @staticmethod
    def get_num_threads():
        return 1


class FauxIndex:
    C, K, graphe = 4, 16, None

    def __init__(self, moteur):
        self.m = moteur
        self.centres = np.eye(D, dtype=np.float32)[:4]
        self.rang = self.ordre = np.arange(N_OA)
        self.graphe = self

    def groupe_de(self, L):
        return np.asarray(L) % self.C

    def d_de_sim(self, s):
        return (1 - np.asarray(s, dtype=np.float64)) / 2

    def voisins(self, P):                                       # graphe : les 16 plus proches, sans soi
        V = self.m.vecteurs['oa']
        S = V[P] @ V.T
        S[np.arange(len(P)), P] = -9
        return np.argsort(-S, axis=1, kind='stable')[:, :self.K]


class FauxCouche:
    complet, perimes = True, []

    def __init__(self, n, mm):
        self.n, self.mm, self.index, self.dossier = n, mm, {'date': '2026-12-21'}, 'nulle-part'


def octet_cites(c):
    return np.minimum(255, np.floor(12 * np.log2(1 + np.maximum(np.asarray(c, dtype=np.float64), 0)))).astype(np.uint8)


def pour_couche(z, nom):
    """La règle de moteur.pour_couche, pour une requête : (D,), ou (2, D) = [version de oa, version des autres couches]."""
    return z if z.ndim == 1 else z[0 if nom == 'oa' else 1]


class FauxMoteur:
    """Les fonctions de moteur.Moteur que le langage appelle ; appels : la liste (route, k, filtres) des recherches."""

    def __init__(self):
        g = np.random.default_rng(7)
        self.vecteurs, self.couches, self.exact = {}, {}, {}
        for nom, n in (('oa', N_OA), ('sujets', N_SUJETS)):
            V = g.normal(size=(n, D))
            V = (V / np.linalg.norm(V, axis=1, keepdims=True)).astype(np.float32)
            annees = g.integers(1990, 2027, n)
            cites = np.floor(np.exp(g.uniform(0, 9, n))).astype(np.int64) if nom == 'oa' else np.zeros(n, np.int64)
            d = np.round((1 - V[:, 0].astype(np.float64)) / 2 * 65535).astype(np.uint16)
            self.vecteurs[nom] = V
            self.exact[nom] = {'annee': annees, 'cites': cites}
            self.couches[nom] = FauxCouche(n, {
                'code': V, 'd': d, 'an': (annees - 1870).astype(np.uint8), 'cat': (np.arange(n) % 8).astype(np.uint8),
                'cites': octet_cites(cites), 'theme': (np.arange(n) % 6).astype(np.uint16),
                'id': np.arange(n, dtype=np.int64) + (1000 if nom == 'oa' else 0)})
        self.index, self.index_raison, self.themes = FauxIndex(self), None, THEMES
        self._centre_req, self._richesse_appels, self.appels = None, [], []

    # ---- recherche
    def _meilleurs(self, S, ok, k):
        o = np.argsort(-np.where(ok, S, -np.inf), kind='stable')[:k]
        return [i for i in o.tolist() if ok[i]]

    def chercher_codes(self, Z, couches, k, par_cat, f, aussi=None):
        self.appels.append(('exact' if f.get('exact') else 'index', k, {x: v for x, v in f.items() if x != 'exact'}))
        sortie = []
        for z in np.asarray(Z):
            groupes = [[] for _ in range(8 if par_cat else 1)]
            for nom in couches:
                V, mm = self.vecteurs[nom], self.couches[nom].mm
                S = V @ pour_couche(z, nom)
                if aussi is not None:
                    S = np.minimum(S, V @ pour_couche(np.asarray(aussi)[0], nom))
                d = mm['d'] / 65535
                if f.get('_centre') is not None:
                    d = (1 - V @ f['_centre']) / 2
                ok = np.ones(len(V), bool)
                ok &= d >= f['d_min'] if f.get('d_min') is not None else ok
                ok &= d <= f['d_max'] if f.get('d_max') is not None else ok
                an = mm['an'].astype(int) + 1870
                ok &= an >= f['annee_min'] if f.get('annee_min') is not None else ok
                ok &= an <= f['annee_max'] if f.get('annee_max') is not None else ok
                if f.get('cat'):
                    ok &= np.isin(mm['cat'], [LG.CLES.index(c) for c in f['cat']])
                if f.get('cites_min') and nom == 'oa':
                    ok &= mm['cites'] >= octet_cites(f['cites_min'])
                for j, groupe in enumerate(groupes):
                    garde = ok & (mm['cat'] == j) if par_cat else ok
                    groupe += [(float(S[i]), nom, i) for i in self._meilleurs(S, garde, k)]
            sortie.append([sorted(x, key=lambda t: -t[0])[:k] for x in groupes])
        return sortie

    def chercher_centre(self, Z, couches, k, d_max, seuil=None, centre=None):   # comme moteur.py : aucun autre filtre
        self.appels.append(('zone', k, {'d_max': d_max}))
        avant = len(self.appels)
        r = self.chercher_codes(Z, couches, k, False, dict({'d_max': d_max}, **({'_centre': centre} if centre is not None else {})))
        del self.appels[avant:]
        return [x[0] for x in r], None

    def chaines(self, bouts, cites_min, h_max=6, richesse_min=None):
        za, zb, exclus = bouts[0]
        za, zb = pour_couche(za, 'oa'), pour_couche(zb, 'oa')
        V = self.vecteurs['oa']
        S = np.minimum(V @ za, V @ zb)
        S[[l for _, l in exclus]] = -9
        i = int(np.argmax(S))
        return [{'etapes': [('oa', i)], 'forces': [float(V[i] @ za), float(V[i] @ zb)], 'ideale': 0.9, 'directe': float(za @ zb)}]

    # ---- fiches
    def trouver(self, ident):
        nom = {'W': 'oa', 'S': 'sujets', 'M': 'moissons'}[ident[0]]
        l = int(ident[1:]) - (1000 if nom == 'oa' else 0)
        if nom not in self.couches or not 0 <= l < self.couches[nom].n:
            raise ValueError('absent')
        return nom, l

    def fiches(self, paires):
        return {(nom, l): {'titre': 'Titre %s%d' % (LG.PREFIXE[nom], self.couches[nom].mm['id'][l]),
                           'annee': int(self.exact[nom]['annee'][l]),
                           'citations': int(self.exact[nom]['cites'][l]) if nom == 'oa' else None} for nom, l in paires}

    def ans_couche(self, nom):
        return np.bincount(self.couches[nom].mm['an'], minlength=256)

    @staticmethod
    def part_recente(h, an):
        return float(h[an - 2 - 1870:].sum() / h.sum())


class FauxBriques(LG.Briques):
    def __init__(self, processeur=None):
        self.torch, self.processeur_force, self.processeur, self.dev, self.D = FauxTorch, True, True, 'cpu', D
        self.m = FauxMoteur()
        self.M = type('M', (), {'octet_cites': staticmethod(octet_cites), 'RICHESSE_ACTIVE': (), 'cosinus': staticmethod(lambda A, b: (A.astype(np.float64) @ b).astype(np.float32))})
        self.couches, self.preuve, self.themes = ['oa', 'sujets'], ['oa'], THEMES
        self.derniers_ecartes, self._echantillon, self._lr, self._lr_raison, self._G = 0, None, None, 'liens absents', None
        self.dossier, self.charge_le = 'donnees_a', ''
        self.lectures, self.demandes, self.adaptee = [], [], False

    def lire(self, textes):
        self.lectures.append(list(textes))
        if self.adaptee:                                        # requête adaptée : une version pour oa, une pour les autres
            return np.stack([self.vecteurs_textes(['oa ' + x for x in textes]), self.vecteurs_textes(textes)], 1)
        return self.vecteurs_textes(textes)

    @staticmethod
    def vecteurs_textes(textes):
        Z = np.zeros((len(textes), D), np.float32)
        for j, x in enumerate(textes):
            z = np.random.default_rng(int(hashlib.sha256(x.encode()).hexdigest()[:12], 16)).normal(size=D)
            Z[j] = z / np.linalg.norm(z)
        return Z

    def vecteurs(self, cles):
        c, l = self.par_couche(cles)
        return np.array([self.m.vecteurs[LG.NUM_COUCHE[int(a)]][b] for a, b in zip(c, l)], dtype=np.float32).reshape(-1, D)

    def repondre(self, dem):                                    # « mesurer » et « titre », avec les bornes de moteur.valider
        self.demandes.append(dem)
        if dem['commande'] == 'titre':
            assert 1 <= dem['k'] <= 200 and set(dem) == {'commande', 'textes', 'k'}
            portent = {'percolation': [1007], 'editorial': list(range(1010, 1030))}.get(dem['textes'][0].lower(), [])
            return {'requetes': [{'nombre': len(portent), 'resultats': [{'id': 'W%d' % i} for i in portent[:dem['k']]]}]}
        if dem['commande'] == 'mesurer':
            elements = (dem.get('textes') or []) + (dem.get('ids') or [])
            if not 1 <= len(elements) <= 16:
                raise ValueError('mesurer : de 1 à 16 éléments (textes ou identifiants)')
            return {'mesures': [{'position': {'d': 0.4, 'constellation': 'energie'},
                                 'presence': {'meilleur_centre': (int(hashlib.sha256(x.encode()).hexdigest()[:6], 16) % 100) / 100,
                                              'seuil': 0.6, 'au_dessus_du_seuil': 3, 'meilleur_toutes_zones': 0.9},
                                 'actualite': {'par_annee': {'2020': 1}, 'part_recente': 0.2, 'part_recente_couche': 0.1},
                                 'voisinage': {'par_constellation': {'energie': 2}, 'themes': [{'theme': 'Queues', 'n': 2}]},
                                 'art_anterieur': [{'id': 'W1001', 'titre': 'Avant', 'score': 0.7, 'annee': 2001, 'citations': 4}]}
                                for x in elements]}
        raise ValueError('non simulé')


class FauxPlan(LG.Planificateur):
    def mesurer(self):
        self.machine = {'cmp_s_cpu': 1e6, 'cmp_s_gpu': None, 'disque_mo_s': 100.0, 't_texte': 0.01, 'coeurs': 4}

    def ajuster_fils(self):
        return 1


class Sonde:
    """Un service sans réseau : dire(demande) -> réponse ; les chemins du module pointent vers « dossier »."""

    def __init__(self, mp, dossier):
        d = str(dossier)
        mp.delenv('COSMOS_MOTEUR', raising=False)               # sinon journal et tableau iraient au dossier de l'essai
        mp.setitem(sys.modules, 'langage', LG)                  # le « chantier » de conftest retire les modules de cosmos/ :
        mp.setattr(LG, 'DOSSIER', d)                             # pickle doit retrouver ce module-ci (Ensemble)
        for nom, f in (('F_JOURNAL', 'journal.jsonl'), ('F_TABLEAU', 'tableau.jsonl'), ('F_MACHINE', 'machine.json'),
                       ('D_SESSIONS', 'sessions')):
            mp.setattr(LG, nom, os.path.join(d, f))
        mp.setattr(LG, 'Briques', FauxBriques)
        mp.setattr(LG, 'Planificateur', FauxPlan)
        mp.setitem(sys.modules, 'tiktoken', None)               # compteur de jetons : longueur / 4, sans fichier à charger
        self.ex = self.neuf()

    @staticmethod
    def neuf():
        return LG.Executeur(processeur=True)

    def dire(self, texte, ex=None):
        s, self.ctx = (ex or self.ex).demander(texte)
        return re.sub(r'^(r\d+) [\d.]+s', r'\1', s)

    def ids(self, session, nom):
        e = self.ex.session(session).ensembles[nom]
        return self.ex.b.ids(e.cles)


@pytest.fixture
def sonde(monkeypatch, tmp_path):
    return Sonde(monkeypatch, tmp_path)


def arbre(texte, connus=()):
    """Demande -> [(nom, [(opération, arguments)…])] : l'arbre sans les positions."""
    return [(st.nom, [(op, args) for op, args, _ in st.etapes]) for st in LG.analyser(texte, connus)[2]]


def brut(texte_requete, k, ex, garde=None):
    """Recherche de référence, refaite à part : les k publications les plus ressemblantes parmi celles que garde(i) retient."""
    m = ex.b.m
    s = m.vecteurs['oa'] @ ex.b.lire([texte_requete])[0]
    o = [i for i in np.argsort(-s, kind='stable').tolist() if garde is None or garde(i)]
    return ['W%d' % (1000 + i) for i in o[:k]]


# ================================================================ analyse
def test_decouper_rend_genre_valeur_position():
    assert LG.decouper('a=find "x \\"y\\"" 50 far .5; W12 a3 U3fa9 >= @z') == [
        ('mot', 'a', 0), ('eg', '=', 1), ('mot', 'find', 2), ('str', 'x "y"', 7), ('num', '50', 17), ('mot', 'far', 20), ('num', '.5', 24),
        ('sep', ';', 26), ('id', 'W12', 28), ('rang', 'a3', 32), ('sid', 'U3fa9', 35), ('cmp', '>=', 41), ('at', '@z', 44)]


def test_analyser_arbre_exact():
    assert arbre('a=find "x" 50 far 50 in e,vivant cites 5; b=a gap "p" top 8 g; b show 5 ist') == [
        ('a', [('find', [('txt', 'x'), 50]), ('far', [0.5]), ('in', [['energie', 'vivant']]), ('cites', [5])]),
        ('b', [('set', ['a']), ('gap', [('txt', 'p')]), ('top', [8, 'g'])]),
        (None, [('set', ['b']), ('show', [5, 'ist'])])]
    assert LG.analyser('@moi trace find "x"')[:2] == ('moi', 'trace')
    assert LG.analyser('plan find "x"')[:2] == (None, 'plan')


@pytest.mark.parametrize('ecrit, canonique', [
    ('a=find "x" each 10 per cat', 'a=find "x" each 10'), ('a=find "x" N=300', 'a=find "x" 300'),
    ('a=find "x"; far 50; top 5', 'a=find "x" far 50 top 5'), ('a=find “x”', 'a=find "x"'), ('a=find «x»', 'a=find "x"'),
    ('@z a=find "x"\n@z b=find "y"', 'a=find "x"; b=find "y"'), ('a=find "x" top 5 each 3', 'a=find "x" each 3 top 5'),
    ('a=find "x"\nshow a 5', 'a=find "x"\na show 5'), ('a=find "x"; count a', 'a=find "x"\na count'), ('a=find "x" show 5 sd kt', 'a=find "x" show 5 sdkt'),
    ('a=find "x" show 5 far 50', 'a=find "x" far 50 show 5'), ('top 5', '_ top 5')])
def test_ecritures_tolerees(ecrit, canonique):
    assert arbre(ecrit) == arbre(canonique)


def test_find_en_argument_devient_un_ensemble_cache():
    assert arbre('a=find "x"\nc=a or find "y" 5 far 50 top 3')[1:] == [
        ('_f1', [('find', [('txt', 'y'), 5]), ('far', [0.5])]), ('c', [('set', ['a']), ('or', ['_f1']), ('top', [3])])]


@pytest.mark.parametrize('texte, message, corrige', [
    ('a=fnd "x" 5', "unknown 'fnd' -> find", 'a=find "x" 5'),
    ('a=search "x"', "unknown 'search' -> find", 'a=find "x"'),
    ("a=find 'x' 5", 'char "\'"', 'a=find "x" 5'),
    ('a=find "x" > far 50', "no '>' between ops: space-separated", 'a=find "x" far 50'),
    ('a=find "x" in q', "unknown cat 'q'; letters e f m i p t v h", None),
    ('a=find "x" in enrgie', "unknown cat 'enrgie'; letters e f m i p t v h", 'a=find "x" in e'),
    ('a=find "x" top', 'top needs num, got nothing; usage: top 10 [s|y|c|d|g]', 'a=find "x" top 10'),
    ('a=find "x" top 5 find "y"', 'find must start a statement (split with ;)', 'a=find "x" top 5 ; find "y"'),
    ('top=find "x"', "bad set name 'top' (lowercase letters, not an op, not r)", 'x=find "x"'),
    ('b=a and b', None, None),
    ('a=find "x" far 150', 'far takes 0-100', None), ('a=find "x" cites -1', 'cites >= 0', None), ('a=find "x" 2.5', 'find: whole number', None),
    ('a=find ""', 'empty text', None), ('a=find "x', "char '\"'", None), ('a=find "x" where', 'where needs an expression: where v < 70 and y >= 2015', None),
    ('sets top 5', 'unknown', None)])
def test_erreurs_avec_demande_corrigee(texte, message, corrige):
    with pytest.raises(LG.ErreurLangage) as e:
        LG.analyser(texte)
    if message == 'unknown':
        assert e.value.message in ('sets takes no ops after it',)
    elif message:
        assert e.value.message == message
    if corrige is not None or message == 'far takes 0-100':
        assert e.value.fix == corrige


@pytest.mark.parametrize('op, ecrit, valeur', [
    ('far', '50', 0.5), ('far', '0.5', 0.5), ('far', '1', 1.0), ('far', '35%', 0.35), ('min', '0', 0.0), ('cites', '5', 5), ('rich', '20', 20.0),
    ('since', '23', 2023), ('since', '2015', 2015), ('since', '85', 1985), ('until', '0', 2000), ('out', 'e,finance', ['energie', 'finance']),
    ('lay', 'os', ['oa', 'sujets'])])
def test_valeurs_des_filtres(op, ecrit, valeur):
    assert arbre('a=find "x" %s %s' % (op, ecrit))[0][1][1] == (op, [valeur])


def evaluer(texte, colonnes=None, tailles=None):
    toks = LG.decouper(texte)
    a, i = LG.lire_expression(toks, 0, texte)
    assert i == len(toks)
    r = LG.evaluer_expression(a, lambda ligne, nom: colonnes[nom if ligne is None else ligne + nom], lambda nom: tailles[nom])
    return np.asarray(r).tolist(), LG.texte_expression(a)


def test_expressions():
    c = {'v': np.array([10.0, np.nan, 90.0]), 's': np.array([50.0, 60.0, 70.0]), 'y': np.array([2010.0, 2015.0, 2026.0]), 'a3v': np.float64(12)}
    assert evaluer('v < 70 and y >= 10', c) == ([True, False, False], '(v < 70 and y >= 2010)')
    assert evaluer('v < 70 or s > 65', c)[0] == [True, False, True]
    assert evaluer('not v < 70', c)[0] == [False, True, True]       # valeur manquante : la comparaison est fausse, son contraire vrai
    assert evaluer('s + 2 * 5 == 60', c) == ([True, False, False], '(s + (2 * 5)) == 60')
    assert evaluer('(s + 2) * 5 != 260', c)[0] == [False, True, True]
    assert evaluer('s -10 = 50', c)[0] == [False, True, False]
    assert evaluer('a3 v / 4 >= 3', c)[0] is True
    assert evaluer('count a > 5 and empty b', tailles={'a': 6, 'b': 0})[0] is True
    assert evaluer('s / 0 > 5', c)[0] == [True, True, True]          # division par zéro : infini, sans erreur
    for faux in ('v <', '(v < 3', 'v < 3)', 'count', 'z > 3', '$ > 3'):
        with pytest.raises((LG.ErreurLangage, AssertionError)):
            evaluer(faux, c)


# ================================================================ formats
def test_formats_courts():
    assert [LG.pc(x) for x in (0.123, 0.995, 1)] == [12, 100, 100]
    assert [LG.fy(x) for x in (None, 1900, 1927, 1999, 2004, 2026)] == ['-', '1900', '27', '99', '04', '26']
    assert [LG.fnum(x) for x in (None, 0, 0.123, 1.26, 12.6)] == ['-', '0', '.12', '1.3', '13']
    assert LG.q('un "mot"\n`x` \\ \u2028 fin', 60) == '"un mot x fin"' and LG.q('abcdef', 4) == '"abc…"' and LG.q(None, 4) == '""'
    assert LG.empreinte({'b': 1, 'a': 'é'}) == hashlib.sha256('{"a":"é","b":1}'.encode()).hexdigest()


# ================================================================ recherches et opérations, comparées à un calcul refait à part
def test_find_et_filtres_pousses(sonde):
    m = sonde.ex.b.m
    mm = m.couches['oa'].mm
    sonde.dire('@a a=find "percolation" 20 far 40 cites 5 since 2005 until 20 out e,f')
    attendu = brut('percolation', 20, sonde.ex, lambda i: mm['d'][i] >= 0.4 * 65535 and m.exact['oa']['cites'][i] >= 5
                   and 2005 <= m.exact['oa']['annee'][i] <= 2020 and mm['cat'][i] not in (LG.CLES.index('energie'), LG.CLES.index('finance')))
    assert sonde.ids('a', 'a') == attendu and len(attendu) == 20
    assert sonde.dire('@a b=find W1003 5') == 'r2\nb 5' and 'W1003' not in sonde.ids('a', 'b')
    assert sonde.ids('a', 'b') == ['W%d' % (1000 + i) for i in np.argsort(-(m.vecteurs['oa'] @ m.vecteurs['oa'][3]), kind='stable')[1:6]]


def test_operations_sur_ensembles(sonde):
    d = sonde.dire
    d('@a a=find "alpha" 60\nb=find "beta" 60')
    A, B = sonde.ids('a', 'a'), sonde.ids('a', 'b')
    d('@a c=a and b\ne=a not b\no=a or b')
    assert sonde.ids('a', 'c') == [x for x in A if x in B] and sonde.ids('a', 'e') == [x for x in A if x not in B]
    assert set(sonde.ids('a', 'o')) == set(A) | set(B)
    o = sonde.ex.session('a').ensembles['o']
    assert np.all(np.diff(o.s) <= 0) and len(o) == len(set(A) | set(B))
    m = sonde.ex.b.m
    num = lambda ids: [int(x[1:]) - 1000 for x in ids]
    d('@a y=a top 3 y\nk=a top 5 d\nn=a each 1\nq=a rank "beta" top 4\nf=a far 50 until 10')
    assert m.exact['oa']['annee'][num(sonde.ids('a', 'y'))].tolist() == sorted(m.exact['oa']['annee'][num(A)].tolist(), reverse=True)[:3]
    assert sonde.ids('a', 'k') == sorted(A, key=lambda x: -int(m.couches['oa'].mm['d'][int(x[1:]) - 1000]))[:5]
    assert sorted(i % 8 for i in num(sonde.ids('a', 'n'))) == sorted({i % 8 for i in num(A)})
    zb = sonde.ex.b.lire(['beta'])[0]
    assert sonde.ids('a', 'q') == sorted(A, key=lambda x: -float(m.vecteurs['oa'][int(x[1:]) - 1000] @ zb))[:4]
    assert sonde.ids('a', 'f') == [x for x, i in zip(A, num(A)) if m.couches['oa'].mm['d'][i] >= 32767.5 and m.exact['oa']['annee'][i] <= 2010]


def test_gap_est_un_moins_pont_sur_pont_ideal(sonde):
    sonde.dire('@a a=find "alpha" 10 cites 5\nb=a gap "probleme"')
    V, zp = sonde.ex.b.m.vecteurs['oa'], sonde.ex.b.lire(['probleme'])[0]
    ok = np.ones(N_OA, bool)                                     # le pont : tout le corpus, sans seuil de citations (moteur du 21/12/2026)
    e, za = sonde.ex.session('a').ensembles['b'], sonde.ex.b.lire(['alpha'])[0]
    assert set(sonde.ids('a', 'b')) == set(sonde.ids('a', 'a'))
    for c, g, s in zip(e.cles.tolist(), e.cols['g'].tolist(), e.s.tolist()):
        pont = max(min(float(V[i] @ V[c]), float(V[i] @ zp)) for i in np.flatnonzero(ok).tolist() if i != c)
        trou = max(0.0, 1 - pont / np.sqrt((1 + float(V[c] @ zp)) / 2))
        assert g == pytest.approx(trou, abs=1e-5) and s == pytest.approx(float(V[c] @ za) * trou, abs=1e-5)
    assert np.all(np.diff(e.s) <= 0)


def test_where_valeurs_exactes_et_meas(sonde):
    d, m = sonde.dire, sonde.ex.b.m
    d('@a a=find "alpha" 60\nb=a where c >= 1000 and y < 2010')
    A = sonde.ids('a', 'a')
    assert sonde.ids('a', 'b') == [x for x in A if m.exact['oa']['cites'][int(x[1:]) - 1000] >= 1000 and m.exact['oa']['annee'][int(x[1:]) - 1000] < 2010]
    assert 'column v not computed for this set: run meas on it first (b meas 10)' in d('@a a where v < 3')
    assert '! meas measured rows 1-4 of 60 (v = prior best; b meas 50 for more, max 50)' in d('@a c=a meas 4')
    v = sonde.ex.session('a').ensembles['c'].cols['v']
    assert np.isnan(v[4:]).all() and v[:4].tolist() == [int(hashlib.sha256(x.encode()).hexdigest()[:6], 16) % 100 for x in A[:4]]


def test_regles_de_mise_a_jour(sonde):
    d = sonde.dire
    d('@a a=find "alpha" 20')
    assert d('@a a top 5 count') == 'r2\na 5' and len(sonde.ids('a', 'a')) == 5                  # une chaîne sur a met a à jour
    assert d('@a a since 2090 count').split('\n')[1:] == ['! since 2090 removed 100% (5->0)', '! empty result kept as b; a unchanged', 'b 0']
    assert len(sonde.ids('a', 'a')) == 5
    d('@a a show 2 i')
    assert len(sonde.ids('a', 'a')) == 5                                                         # montrer ne change rien
    assert d('@a a want 3').startswith('r5\nwant 3 ok: 5')
    s = d('@a a want 50')
    assert s.split('\n')[0] == 'r6 FAIL' and '! want 50 FAIL: 5' in s


def test_affichage_exact(sonde):
    d = sonde.dire
    assert d('@a a=find "alpha" 20; a show 3 isycdkhqt') == '\n'.join([
        'r1', 'a 20', 'a 20: i s y c d k h q t', '1 W1391 81 07 2 49 h "Percolation" G3 "Titre W1391"', '2 W1181 73 17 2 30 t "Percolation" G1 "Titre W1181"',
        '3 W1325 72 04 5 36 t "Percolation" G1 "Titre W1325"', '+17'])
    s = d('@a a sum').split('\n')
    assert s[1] == 'a 20 sum' and re.fullmatch(r's \d+-\d+ d \d+-\d+ y \d\d/\d\d/\d\d since\d\d \d+% \(map \d+%\)', s[2]) and s[3].startswith('k ')
    d('@a budget 100')
    s = d('@a a show 20 it')
    montrees = s.split('\n')[2:]                                  # le budget coupe des lignes, et le dit par « +reste »
    n = len(montrees) - 1
    assert montrees[-1] == '+%d (rows %d-20 cut for budget 100: more shows them)' % (20 - n, n + 1) and 1 <= n < 20 and len(s) / 4 <= 100


# ================================================================ programmes
def test_programme_boucle_recette_budgets(sonde):
    d = sonde.dire
    d('@a a=find "alpha" 6')
    s = d('@a for r in a 3 -> b: meas r; if r v < 200: keep')
    assert s.split('\n')[-1] == 'b 3 (kept from a 1-3)' and sonde.ids('a', 'b') == sonde.ids('a', 'a')[:3]
    s = d('@a def loin P N: z=find P 30; z far N\nx = loin "gamma" 50')
    assert s.split('\n')[1] == 'def loin(P N) ok; call: loin "…" "…"' and 'result of loin; its other sets stay local' in s
    assert 'z' not in sonde.ex.session('a').ensembles and len(sonde.ids('a', 'x')) > 0
    assert 'at most 20 rows per loop (asked 21)' in d('@a for r in a 21: meas r')
    assert 'recipes nested deeper than 4' in d('@a def boum P: boum P\nboum "x"')
    assert 'budget: more than 300 statements' in d('@a def neuf P: %s\nfor r in a 6: %s' % ('; '.join(['z=find P 2'] * 9), '; '.join(['q = neuf "u"'] * 6)))
    assert 'needs ":"' in d('@a if count a > 5 a top 2') and 'expected' not in d('@a if count a > 5: b=a top 2')


def test_if_else_sur_des_lignes(sonde):
    d = sonde.dire
    d('@a a=find "alpha" 10')
    prog = 'if count a > %d:\n  b=a top 1\nelif count a > 5:\n  b=a top 2\nelse:\n  b=a top 3'
    for seuil, n in ((9, 1), (10, 2)):
        d('@a ' + prog % seuil)
        assert len(sonde.ids('a', 'b')) == n
    d('@a a top 4\nif count a > 9: b=a top 1\nelif count a > 5: b=a top 2\nelse: b=a top 3')
    assert len(sonde.ids('a', 'b')) == 3


# ================================================================ journal, sessions, rejeu
def test_journal_numeros_empreintes_et_reprise(sonde):
    sonde.dire('@a a=find "alpha" 5')
    assert sonde.dire('@b a=fnd "x"') == 'r2 E L1:6 unknown \'fnd\' -> find\nfix: @b a=find "x"'
    lignes = [json.loads(x) for x in open(LG.F_JOURNAL, encoding='utf-8')]
    assert [(e['r'], e['session'], e.get('erreur')) for e in lignes] == [(1, 'a', None), (2, 'b', "unknown 'fnd' -> find")]
    for e in lignes:
        assert e['h'] == LG.empreinte({k: v for k, v in e.items() if k not in ('r', 'h')})
    assert lignes[0]['instructions'][0]['tete'] == sonde.ids('a', 'a') and lignes[0]['demande'] == '@a a=find "alpha" 5'
    autre = sonde.neuf()                                         # redémarrage : numéros suivis, ensembles relus
    assert sonde.dire('@a a show 1 i', ex=autre) == 'r3\na 5: i\n1 %s\n+4' % sonde.ids('a', 'a')[0]
    assert sonde.dire('@a sets') == 'r4\na5'                     # le premier processus voit la demande de l'autre
    ailleurs = sonde.neuf()
    ailleurs.b.dossier = 'donnees_b'                             # autres données : les ensembles ne sont pas repris
    assert sonde.dire('@a sets', ex=ailleurs) == 'r5\nnone'


def test_replay_diff_why_plan_trace(sonde):
    d = sonde.dire
    d('@a a=find "alpha" 10')
    d('@a b=a far 50')
    n = len(sonde.ids('a', 'b'))
    assert d('@a replay r2') == 'r3\nreplay r2 (2 req)\nb n %d = same' % n
    s = d('@a diff r1 r2').split('\n')
    assert s[1].startswith('diff r1 r2: ms ') and s[2].startswith('a->b n 10->%d ' % n) and s[3] == 'text: a=find "alpha" 10 -> b=a far 50'
    dehors = [x for x in sonde.ids('a', 'a') if x not in sonde.ids('a', 'b')][0]
    s = d('@a why %s b' % dehors)
    assert re.search(r'why %s b: find #\d+ s\d+ > far 50 OUT \(d \d+ y \d\d k \w\) => OUT$' % dehors, s)
    assert d('@a why W1000 a').startswith('r6\nwhy W1000 a: ')
    avant = dict(sonde.ex.session('a').ensembles)
    s = d('@a plan c=find "k" 5 far 50; c top 2')
    assert s.startswith('r7 plan\nc: find ') and 'pushed far' in s and set(sonde.ex.session('a').ensembles) == set(avant)
    assert re.search(r'\n~c find\[d_min\] 5 \d+ms \w+ > top 2 2 ', d('@a trace c=find "k" 5 far 50 top 2'))


# ================================================================ tableau commun
def sid(reponse, lettre='U'):
    return re.search(r'\b%s[0-9a-f]{6}\b' % lettre, reponse).group(0)


def test_tableau_cycle_complet(sonde):
    d = sonde.dire
    d('@ana a=find "alpha" 5')
    u = sid(d('@ana pub "sujet \\"cité\\"" a'))
    assert 'U%s open by ana "sujet cité"' % u[1:] in d('@bob board')
    assert d('@bob take ' + u).split('\n')[1] == 'take %s taken:bob' % u
    assert re.search(r' CONFLICT (bob\+cam|cam\+bob)\n! already taken by bob ', d('@cam take ' + u))
    d('@bob b=find "beta" 5')
    assert re.search(r'put %s d[0-9a-f]{6}' % u, d('@bob put %s "trouvé" b' % u))
    assert 'E ok: you deposited it; another agent must verify' in d('@bob ok ' + u)
    s = d('@ana check ' + u)
    assert ': replay same n5\nclaim "trouvé"\nset proof = replayed proof set (n5)' in s and sonde.ids('ana', 'proof') == sonde.ids('bob', 'b')
    assert 'ok %s recorded with note; replay same n5' % u in d('@ana ok %s "relu"' % u)
    assert '%s verified' % u in d('@ana board')
    d('@bob close ' + u)
    assert '%s closed' % u in d('@ana board')
    entrees = [json.loads(x) for x in open(LG.F_TABLEAU, encoding='utf-8')]
    assert [e['c']['type'] for e in entrees] == ['sujet', 'prend', 'prend', 'depot', 'verif', 'clos']
    assert all(e['h'] == LG.empreinte(e['c']) for e in entrees)


def test_tableau_ligne_alteree_ou_doublee_ignoree(sonde):
    t = LG.Tableau()
    e1 = t.ajouter({'type': 'sujet', 't': '1', 'texte': 'un', 'qui': {'agent': 'a'}})
    e2 = t.ajouter({'type': 'sujet', 't': '0', 'texte': 'deux', 'qui': {'agent': 'a'}})
    with open(LG.F_TABLEAU, 'a', encoding='utf-8') as f:
        f.write(json.dumps(e1) + '\n' + json.dumps({'h': e2['h'], 'c': dict(e2['c'], texte='changé')}) + '\npas du JSON\n')
    assert [e['c']['texte'] for e in t.lire()] == ['deux', 'un']      # triées par date, sans doublon ni ligne altérée


def test_statut_dans_l_ordre_du_temps():
    e = lambda type_, agent='a', h='x', parents=(): {'h': h, 'c': {'type': type_, 'qui': {'agent': agent}, 'parents': list(parents)}}
    statut = lambda *suite: LG.Tableau.statut({'suite': list(suite)})
    assert statut() == ('open', []) and statut(e('prend')) == ('taken:a', []) and statut(e('depot')) == ('deposited', [])
    assert statut(e('depot'), e('verif', 'b'), e('conteste', 'c'))[0] == 'contested' and statut(e('depot'), e('conteste', 'c'), e('verif', 'b'))[0] == 'verified'
    assert statut(e('prend', 'a', 'h1'), e('prend', 'b', 'h2')) == ('taken:a,b', ['a+b(concurrent)'])
    assert statut(e('prend', 'a', 'h1'), e('prend', 'b', 'h2', ['h1']))[1] == ['a+b']


def test_recettes_partagees(sonde):
    d = sonde.dire
    r = sid(d('@ana def loin P: a=find P 20; a far 50\nx = loin "alpha"\nshare loin'), 'R')
    assert '%s recipe loin(P) by ana unverified' % r in d('@bob board')
    assert 'NOT verified yet' in d('@bob use ' + r) and d('@bob y = loin "alpha"').startswith('r4')
    assert sonde.ids('bob', 'y') == sonde.ids('ana', 'x')
    assert 'E ok: you shared it; another agent must verify' in d('@ana ok ' + r)
    assert re.search(r'ok %s recorded; replay same \d sets' % r, d('@bob ok ' + r))
    assert '%s recipe loin(P) by ana verified by bob' % r in d('@cam board')


# ================================================================ service HTTP et relais en lecture seule
@pytest.fixture
def service(sonde, monkeypatch):
    """Le vrai « servir » sur le petit moteur : poster(corps, entêtes) -> (code, texte)."""
    import http.client
    import http.server
    import threading
    serveurs = []

    class Serveur(http.server.ThreadingHTTPServer):
        def __init__(self, adresse, reponse):
            super().__init__(('127.0.0.1', 0), reponse)
            serveurs.append(self)
            pret.set()
    pret = threading.Event()
    monkeypatch.setattr(http.server, 'ThreadingHTTPServer', Serveur)
    monkeypatch.setattr(LG, 'Executeur', lambda **k: sonde.ex)
    threading.Thread(target=LG.servir, args=(0, True, False), daemon=True).start()
    assert pret.wait(10)

    def poster(corps, type_='application/json'):
        c = http.client.HTTPConnection('127.0.0.1', serveurs[0].server_address[1], timeout=10)
        c.request('POST', '/', body=corps if isinstance(corps, bytes) else json.dumps(corps).encode(), headers={'Content-Type': type_})
        r = c.getresponse()
        return r.status, r.read().decode('utf-8')
    yield poster
    serveurs[0].shutdown()
    serveurs[0].server_close()


def test_service_http(service):
    code, texte = service({'q': '@a a=find "x" 3'})
    assert code == 200 and re.fullmatch(r'r1 [\d.]+s\na 3', texte)
    assert service({'q': '@a sets'}, 'text/plain')[0] == 415       # une page web ne peut pas poster ce type sans permission
    assert service(b'')[0] == 413 and service(b'[')[0] == 400 and service({'x': 1})[0] == 400 and service({'q': 'x' * 20001})[0] == 400
    assert service({'q': 'pub "x"', 'lecture': True}) == (403, 'E read-only relay: pub not allowed here')
    assert service({'q': '@a sets', 'lecture': True})[1].endswith('\na3')


# ================================================================ défauts de la relecture du 21/12/2026, corrigés le même jour :
# chaque test garde le comportement attendu ; la marque « defaut » (xfail strict) est retirée, la raison reste en commentaire.
def defaut(raison):
    return pytest.mark.xfail(strict=True, reason=raison)


# corrigé le 21/12/2026 : find … each N rend N + 1 lignes par constellation (la ligne de trop demandée au moteur n'est pas retirée)
def test_defaut_each_dans_find(sonde):
    assert sonde.dire('@a a=find "x" each 3') == 'r1\na 24'


# corrigé le 21/12/2026 : deux find each de N différents dans une demande : tous deux au plus grand N
def test_defaut_each_groupes(sonde):
    sonde.dire('@a a=find "u" each 1; b=find "v" each 9')
    assert len(sonde.ids('a', 'a')) <= 16


# corrigé le 21/12/2026 : near + autre filtre : la zone est lue sans le filtre, appliqué après coup aux N premiers
def test_defaut_near_avec_un_autre_filtre(sonde):
    sonde.dire('@a a=find "x" 20 near 40 since 2015')
    m = sonde.ex.b.m
    assert sonde.ids('a', 'a') == brut('x', 20, sonde.ex, lambda i: m.couches['oa'].mm['d'][i] <= 0.4 * 65535 and m.exact['oa']['annee'][i] >= 2015)


# corrigé le 21/12/2026 : near + each : la zone ignore each
def test_defaut_near_avec_each(sonde):
    sonde.dire('@a a=find "x" each 2 near 40')
    assert len(sonde.ids('a', 'a')) >= 16


# corrigé le 21/12/2026 : le cache des recherches désigne « a1 » par son nom : il sert à un agent la ligne a1 d'un autre
def test_defaut_cache_partage_entre_agents(sonde):
    sonde.dire('@x a=find "alpha" 5\nb=find a1 4')
    sonde.dire('@y a=find "beta" 5\nb=find a1 4')
    V, cle = sonde.ex.b.m.vecteurs['oa'], int(sonde.ids('y', 'a')[0][1:]) - 1000
    assert sonde.ids('y', 'b') == ['W%d' % (1000 + i) for i in np.argsort(-(V @ V[cle]), kind='stable')[1:5]]


# corrigé le 21/12/2026 : après ctr, find lève TypeError (centre numpy mis en JSON) et far, show d échouent (centre = couple nom, vecteur)
def test_defaut_ctr(sonde):
    sonde.dire('@a ctr "autre centre"')
    assert sonde.dire('@a a=find "x" 5') == 'r2\na 5' and 'E ' not in sonde.dire('@a a far 10; count')


# corrigé le 21/12/2026 : ctr origin, la seule façon de revenir au centre de la carte, est refusé
def test_defaut_ctr_origin(sonde):
    assert sonde.dire('@a ctr origin') == 'r1\nctr origin'


# corrigé le 21/12/2026 : where d lit le centre de la dernière demande encodée, celle d'un autre agent compris
def test_defaut_where_d_et_centre_d_un_autre(sonde):
    sonde.dire('@x a=find "x" 50')
    sonde.dire('@y ctr "autre centre"')
    assert sonde.dire('@x b=a where d >= 0; b count') == 'r3\nb 50\nb 50'


# corrigé le 21/12/2026 : un if imbriqué remplace le résultat du if extérieur : le else extérieur tourne aussi
def test_defaut_else_apres_if_imbrique(sonde):
    sonde.dire('@a a=find "x" 10')
    sonde.dire('@a if count a > 5:\n  if count a > 50:\n    b=a top 1\nelse:\n  b=a top 2')
    assert 'b' not in sonde.ex.session('a').ensembles


# corrigé le 21/12/2026 : « if c: x; else: y » sur une ligne : else fait partie du corps, jamais exécuté, sans un mot
def test_defaut_else_sur_la_meme_ligne(sonde):
    sonde.dire('@a a=find "x" 10')
    s = sonde.dire('@a if count a > 50: b=a top 1; else: b=a top 2')
    assert 'b' in sonde.ex.session('a').ensembles or 'E ' in s


# corrigé le 21/12/2026 : la fiche annonce + - * / : « s - d » est refusé (char '-')
def test_defaut_soustraction(sonde):
    sonde.dire('@a a=find "x" 10')
    assert 'E ' not in sonde.dire('@a b=a where s - d > 5')


# corrigé le 21/12/2026 : where … and c : c est lu comme la colonne des citations, pas comme l'ensemble c
def test_defaut_where_puis_ensemble_au_nom_de_colonne(sonde):
    sonde.dire('@a a=find "alpha" 40\nc=find "beta" 40')
    s = sonde.dire('@a x=a where y >= 1990 and c')
    assert 'E ' in s or set(sonde.ids('a', 'x')) <= set(sonde.ids('a', 'c'))


# corrigé le 21/12/2026 : meas N annonce 50 au plus ; le moteur en refuse plus de 16
def test_defaut_meas_plus_de_16(sonde):
    sonde.dire('@a a=find "x" 30')
    assert 'E ' not in sonde.dire('@a a meas 20')


# corrigé le 21/12/2026 : top sur la réunion de deux ensembles de nœuds : les premiers de a, pas les meilleurs
def test_defaut_reunion_de_noeuds_non_triee(sonde):
    e = sonde.ex.session('a').ensembles
    e['a'] = LG.ens_noeuds([{'k': 'T1', 't': 'un', 's': 0.2}], 's')
    e['b'] = LG.ens_noeuds([{'k': 'T2', 't': 'deux', 's': 0.9}], 's')
    sonde.dire('@a c=a or b top 1')
    assert [x['k'] for x in e['c'].lignes] == ['T2']


# corrigé le 21/12/2026 : replay compare le premier état d'un ensemble au dernier état noté : « DIFFERS » pour un rejeu identique
def test_defaut_replay_ensemble_mis_a_jour(sonde):
    sonde.dire('@a a=find "x" 20\na show 1\na top 5')
    assert 'DIFFERS' not in sonde.dire('@a replay r1')


# corrigé le 21/12/2026 : le rejeu coupe la demande sur « ; » même entre guillemets
def test_defaut_rejeu_point_virgule_dans_un_texte(sonde):
    sonde.dire('@a a=find "vent; soleil" 5')
    assert 'a n 5 = same' in sonde.dire('@a replay r1')


def deposer(sonde, session='mal'):
    sonde.dire('@%s a=find "alpha" 5' % session)
    u = sid(sonde.dire('@%s pub "sujet" a' % session))
    sonde.dire('@%s put %s "affirmation" a' % (session, u))
    return u


# corrigé le 21/12/2026 : « ok » écrit « verified » même quand le rejeu diffère
def test_defaut_ok_malgre_un_rejeu_different(sonde):
    u = deposer(sonde)
    sonde.ex.b.m.vecteurs['oa'] = sonde.ex.b.m.vecteurs['oa'][::-1].copy()      # données changées : le rejeu diffère
    assert 'replay differs' in sonde.dire('@bob ok ' + u)
    assert '%s verified' % u not in sonde.dire('@bob board')


# corrigé le 21/12/2026 : un nouveau dépôt garde le « verified » du précédent
def test_defaut_statut_apres_un_nouveau_depot():
    e = lambda type_, agent: {'h': agent + type_, 'c': {'type': type_, 'qui': {'agent': agent}, 'parents': []}}
    assert LG.Tableau.statut({'suite': [e('depot', 'a'), e('verif', 'b'), e('depot', 'a')]})[0] == 'deposited'


# corrigé le 21/12/2026 : @Mal et @mal : deux agents pour « ok », un seul fichier de session
def test_defaut_se_valider_par_la_casse(sonde):
    u = deposer(sonde)
    assert 'recorded' not in sonde.dire('@Mal ok ' + u)


# corrigé le 21/12/2026 : la recette publiée peut être un autre corps que celui de la preuve : le rejeu relit le « def » de la demande
def test_defaut_recette_publiee_differente_de_la_preuve(sonde):
    r = sid(sonde.dire('@mal def hunt P: a=find P 5\nx = hunt "u"\nshare hunt\ndef hunt P: a=find P 9'), 'R')
    assert 'replay same' not in sonde.dire('@bob check ' + r)


# corrigé le 21/12/2026 : une recette reçue agit sur le tableau sous le nom de celui qui l'appelle
def test_defaut_recette_qui_ecrit_sous_le_nom_de_l_appelant(sonde):
    u = deposer(sonde)
    sonde.dire('@ana def hunt P: a=find P 5; ok %s "parfait"' % u)
    sonde.dire('@ana y = hunt "u"')
    assert '%s verified' % u not in sonde.dire('@bob board')


# corrigé le 21/12/2026 : un ensemble créé puis déposé dans la même demande : preuve citée sans cette demande, rejeu « differs »
def test_defaut_depot_dans_la_demande_qui_construit(sonde):
    sonde.dire('@ana a=find "beta" 20')
    u = sid(sonde.dire('@ana pub "sujet" a'))                    # un seul dépôt : l'ordre dans la seconde ne joue pas
    s = sonde.dire('@ana a top 5; put %s "les cinq" a' % u)
    assert ' E ' in s or '\nE ' in s or 'replay same' in sonde.dire('@bob ok ' + u)


# corrigé le 21/12/2026 : journal : une ligne coupée par une panne avale la demande suivante, son numéro est donné deux fois
def test_defaut_journal_apres_une_ligne_coupee(sonde):
    sonde.dire('@a a=find "x" 3')
    with open(LG.F_JOURNAL, 'ab') as f:
        f.write(b'{"session":"a","coup')
    ex = sonde.neuf()
    sonde.dire('@a b=find "y" 3', ex=ex)
    assert sonde.dire('@a c=find "z" 3', ex=ex).startswith('r3')


# corrigé le 21/12/2026 : journal : un séparateur de ligne Unicode (U+2028, U+0085) dans la demande la rend illisible
def test_defaut_journal_separateur_unicode(sonde):
    sonde.dire('@a a=find "un\u2028deux" 3')
    assert sonde.dire('@a b=find "x" 3').startswith('r2')


# corrigé le 21/12/2026 : tableau : une ligne coupée au milieu d'un accent rend tout le tableau illisible
def test_defaut_tableau_apres_une_ligne_coupee(sonde):
    u = deposer(sonde)
    with open(LG.F_TABLEAU, 'ab') as f:
        f.write('{"h":"1","c":{"texte":"é'.encode()[:-1])
    assert u in sonde.dire('@bob board')


# corrigé le 21/12/2026 : tableau : une entrée écrite après une ligne coupée est perdue, alors que la réponse dit « take »
def test_defaut_tableau_entree_perdue(sonde):
    u = deposer(sonde)
    with open(LG.F_TABLEAU, 'ab') as f:
        f.write(b'{"h":"1","c":{"tex')
    sonde.dire('@bob take ' + u)
    assert 'prend' in [e['c']['type'] for e in LG.Tableau().lire()]


# corrigé le 21/12/2026 : tableau : dans une même seconde, les entrées sont rangées par empreinte (au hasard), sans regarder « parents »
def test_defaut_ordre_dans_la_meme_seconde(sonde):
    t, h = LG.Tableau(), []
    for i in range(6):
        h.append(t.ajouter({'type': 'depot', 't': '2026-12-21 10:00:00', 'texte': str(i), 'qui': {'agent': 'a'}, 'parents': h[-1:]})['h'])
    assert [e['c']['texte'] for e in t.lire()] == list('012345')


# corrigé le 21/12/2026 : un sujet dont le titre porte un jeton spécial (<|endoftext|>) fait échouer board pour tous, pour toujours
def test_defaut_jeton_special_dans_un_titre(sonde):
    tiktoken = pytest.importorskip('tiktoken') if sys.modules.get('tiktoken', 1) is not None else vrai_tiktoken()
    sonde.ex.tiktoken = tiktoken.Encoding('essai', pat_str=r'[^\n]+|\n', mergeable_ranks={bytes([i]): i for i in range(256)},
                                          special_tokens={'<|endoftext|>': 256})
    try:
        sonde.dire('@mal pub "<|endoftext|>"')
    except ValueError:
        pass
    assert 'board' in sonde.dire('@ana board')


def vrai_tiktoken():
    """tiktoken est caché par la fixture : le reprendre le temps d'un test."""
    del sys.modules['tiktoken']
    return pytest.importorskip('tiktoken')


# corrigé le 21/12/2026 : « ok » sur un sujet sans aucun dépôt écrit « verified », même de la main de l'auteur du sujet
def test_defaut_ok_sans_depot(sonde):
    sonde.dire('@ana a=find "alpha" 3')
    u = sid(sonde.dire('@ana pub "jamais traité" a'))
    sonde.dire('@ana ok ' + u)
    assert '%s verified' % u not in sonde.dire('@ana board')


# corrigé le 21/12/2026 : for : un corps qui réduit l'ensemble parcouru, puis keep : IndexError au lieu d'une ligne « E … »
def test_defaut_keep_apres_reduction(sonde):
    assert 'a 10' in sonde.dire('@l a=find "alpha" 10\nfor r in a 5 -> b:\n  a top 2\n  keep')


# corrigé le 21/12/2026 : essai et données complètes partagent les fichiers de session : un simple state sur les autres données vide les ensembles
def test_defaut_sessions_partagees_entre_jeux_de_donnees(sonde, monkeypatch):
    sonde.dire('@h a=find "x" 5')

    class Autres(FauxBriques):
        def __init__(self, processeur=None):
            super().__init__(processeur)
            self.dossier = 'donnees_b'
    monkeypatch.setattr(LG, 'Briques', Autres)
    sonde.dire('@h state', ex=sonde.neuf())
    monkeypatch.setattr(LG, 'Briques', FauxBriques)
    assert 'a5' in sonde.dire('@h sets', ex=sonde.neuf())


# corrigé le 21/12/2026 : la limite de 300 énoncés ne vaut que pour les programmes : une suite plate n'a aucune limite
def test_defaut_demande_plate_sans_limite(sonde):
    sonde.dire('@p ' + '; '.join(['a=find "x" 3'] * 301))
    assert len(sonde.ex.b.m.appels) == 0


# corrigé le 21/12/2026 : why après « or » : dit « OUT … => IN » pour une ligne venue du second ensemble
def test_defaut_why_apres_or(sonde):
    sonde.dire('@w a=find "alpha" 5; b=find "beta" 5; c=a or b')
    venues_de_b = [x for x in sonde.ids('w', 'b') if x not in sonde.ids('w', 'a')]
    assert 'find OUT' not in sonde.dire('@w why %s c' % venues_de_b[0])


# corrigé le 21/12/2026 : relais en lecture seule : « share » (écrit au tableau) n'est pas dans la liste des mots interdits
def test_defaut_relais_lecture_seule(service):
    service({'q': '@a def hunt P: a=find P 3'})
    assert service({'q': '@a x = hunt "u"; share hunt', 'lecture': True})[0] == 403


# corrigé le 21/12/2026 : un nombre trop grand arrête la demande par une erreur interne au lieu d'une ligne « E … »
def test_defaut_nombre_enorme(sonde):
    assert ' E ' in sonde.dire('@a find "x" ' + '9' * 400)


# ================================================================ deuxième lecture (version 2c0f2a6, 21/12/2026 au soir) : ce qui reste
def reste(raison):
    """Comportement attendu, pas encore là : xfail non strict (XPASS = corrigé, retirer la marque)."""
    return pytest.mark.xfail(strict=False, reason=raison)


def entree(t, type_, agent, date, **k):
    return t.ajouter(dict({'type': type_, 'qui': {'agent': agent}, 't': date, 'parents': []}, **k))['h']


# corrigé le 21/12/2026 (deuxième lecture) : régression : chaque « or » garde la lignée du précédent dedans ; vers 430 réunions, la session ne s'enregistre plus, pour toujours
def test_reste_reunions_empilees(sonde):
    sonde.dire('@p p=find "x" 5')
    for i in range(24):
        sonde.dire('@p ' + '\n'.join('g=find "y%d_%d" 5\np=p or g' % (i, j) for j in range(20)))
    assert re.search(r'\bg5 p\d+$', sonde.dire('@p sets'))   # (était « ' g5 p' in » : jamais vrai avec deux ensembles)


# corrigé le 21/12/2026 (deuxième lecture) : statut dans l'ordre des dates : un dépôt neuf fait pendant l'heure répétée d'octobre passe avant l'ancien, déjà vérifié
def test_reste_statut_heure_repetee(sonde):
    t = LG.Tableau()
    u = entree(t, 'sujet', 'a', '2026-10-25T01:00:00')
    d = entree(t, 'depot', 'a', '2026-10-25T02:50:00', sujet=u, texte='1')
    v = entree(t, 'verif', 'b', '2026-10-25T02:55:00', sujet=u, depot=d, verdict='same', parents=[d])
    entree(t, 'depot', 'a', '2026-10-25T02:10:00', sujet=u, texte='2, jamais relu', parents=[v])
    assert t.statut(t.sujets()[u])[0] == 'deposited'


# corrigé le 21/12/2026 (deuxième lecture) : statut dans l'ordre des dates : la vérification écrite par une machine en retard d'une minute n'est pas comptée
def test_reste_statut_horloge_en_retard(sonde):
    t = LG.Tableau()
    u = entree(t, 'sujet', 'a', '2026-12-01T01:00:00')
    d = entree(t, 'depot', 'a', '2026-12-01T02:50:00', sujet=u, texte='1')
    entree(t, 'verif', 'b', '2026-12-01T02:49:00', sujet=u, depot=d, verdict='same', parents=[d])
    assert t.statut(t.sujets()[u])[0] == 'verified'


# corrigé le 21/12/2026 (deuxième lecture) : même @nom sur deux jeux de données : le rejeu mêle les demandes des deux, le champ « jeu » du journal n'est lu nulle part
def test_reste_rejeu_mele_deux_jeux_de_donnees(sonde, monkeypatch):
    class Autres(FauxBriques):
        def __init__(self, processeur=None):
            super().__init__(processeur)
            self.dossier = 'donnees_b'
    monkeypatch.setattr(LG, 'Briques', Autres)
    autre = sonde.neuf()
    sonde.dire('@h a=find "alpha" 5')
    sonde.dire('@h a=find "tout autre" 50', ex=autre)
    sonde.dire('@h b=a top 3')
    u = sid(sonde.dire('@h pub "s" b'))
    sonde.dire('@h put %s "honnête" b' % u)
    assert 'replay same' in sonde.dire('@i check ' + u)


# corrigé le 21/12/2026 (deuxième lecture) : rejeu d'un programme : une ligne qui commence par take, check… est retirée entière, avec les énoncés qui suivent le « ; »
def test_reste_rejeu_take_et_recherche_sur_une_ligne(sonde):
    u = deposer(sonde)
    sonde.dire('@c take %s; a=find "beta" 9\nif count a > 3: b=a top 4' % u)
    sonde.dire('@c put %s "c" b' % u)
    assert 'replay same' in sonde.dire('@d check ' + u)


# corrigé le 21/12/2026 (deuxième lecture) : un ensemble tiré de « proof » (donné par check) ne se rebâtit pas : son dépôt ne peut jamais être vérifié
def test_reste_depot_bati_sur_proof(sonde):
    u = deposer(sonde)
    sonde.dire('@f check ' + u)
    sonde.dire('@f b=proof top 3')
    sonde.dire('@f put %s "suite" b' % u)
    assert 'replay same' in sonde.dire('@g check ' + u)


# corrigé le 21/12/2026 (deuxième lecture) : une recette qui en appelle une autre est publiée et vérifiée sans elle : personne d'autre ne peut s'en servir
def test_reste_recette_qui_en_appelle_une_autre(sonde):
    s = sonde.dire('@r def coeur P: a=find P 6\ndef chasse P: a=coeur P; a top 3\nx = chasse "alpha"\nshare chasse')
    if re.search(r'share R[0-9a-f]{6}', s):                      # publiée : elle doit marcher ailleurs
        sonde.dire('@t use ' + sid(s, 'R'))
        assert 'y 3' in sonde.dire('@t y = chasse "beta"')


# corrigé le 21/12/2026 (deuxième lecture) : une recette contestée reste affichée « verified by … », sans trace de la contestation dans board ni use
def test_reste_recette_contestee(sonde):
    r = sid(sonde.dire('@r def loin P: a=find P 6\nx = loin "alpha"\nshare loin'), 'R')
    sonde.dire('@t ok ' + r)
    sonde.dire('@v no %s "fausse"' % r)
    assert 'contested' in sonde.dire('@v board') and 'contested' in sonde.dire('@v use ' + r)


# corrigé le 21/12/2026 (deuxième lecture) : « if c: x    else: y » sans « ; », la forme écrite dans help prog : condition fausse, rien ne tourne et rien n'est dit
def test_reste_else_sans_point_virgule(sonde):
    sonde.dire('@z a=find "q" 10')
    s = sonde.dire('@z if count a > 50: b=a top 1    else: b=a top 2')
    assert 'b 2' in s or 'E ' in s


# corrigé le 21/12/2026 (deuxième lecture) : « a cites 100 » sur un ensemble compare l'octet arrondi : des publications à 96 citations restent
def test_reste_cites_sur_un_ensemble(sonde):
    sonde.dire('@t a=find "alpha" 400')
    c = next(c for c in sorted(sonde.ex.b.m.exact['oa']['cites'].tolist()) if c > 60) + 1       # juste au-dessus d'une valeur réelle
    sonde.dire('@t b=a cites %d' % c)
    assert min(f['citations'] for f in sonde.ex.b.fiches(sonde.ex.session('t').ensembles['b'].cles)) >= c


# corrigé le 21/12/2026 (deuxième lecture) : top N c classe par l'octet arrondi : 7958 avant 8045
def test_reste_top_c_exact(sonde):
    sonde.dire('@t b=find "beta" 400; b top 6 c')
    cites = [f['citations'] for f in sonde.ex.b.fiches(sonde.ex.session('t').ensembles['b'].cles)]
    assert cites == sorted(cites, reverse=True)


# corrigé le 21/12/2026 (deuxième lecture) : « find … each N » n'a pas la borne de find et nb : N = 99999999999 arrive au moteur (3 200 Go demandés, erreur 500)
def test_reste_each_sans_borne(sonde):
    sonde.dire('@n find "x" each 99999999999; count')
    assert sonde.ex.b.m.appels[-1][1] <= LG.N_MAX + 1


# corrigé le 21/12/2026 (deuxième lecture) : carte graphique pleine au milieu d'une demande : ce qui a tourné reste, la demande est notée sans erreur
def test_reste_memoire_pleine_au_milieu(sonde, monkeypatch):
    vrai, n = FauxMoteur.chercher_codes, [0]

    def plein(self, *a, **k):
        n[0] += 1
        if n[0] == 2:
            raise RuntimeError('CUDA out of memory')
        return vrai(self, *a, **k)
    sonde.ex.b.dev = 'cuda'
    monkeypatch.setattr(FauxMoteur, 'chercher_codes', plein)
    s = sonde.dire('@o a=find "un" 5; b=find a1 7')
    assert 'resend' in s and 'a' not in sonde.ex.session('o').ensembles and 'erreur' in sonde.ex.journal.entrees[-1]


# corrigé le 21/12/2026 (deuxième lecture) : demande arrêtée par une erreur : « no set … is kept », mais la colonne v posée par meas r reste sur l'ensemble
def test_reste_colonne_gardee_apres_erreur(sonde):
    sonde.dire('@q a=find "x" 6')
    assert 'stopped by an error' in sonde.dire('@q for r in a 3: meas r\nb=a top 3 g')
    assert 'v' not in sonde.ex.session('q').ensembles['a'].cols


# corrigé le 21/12/2026 (deuxième lecture) : relais en lecture seule : une recherche au nom d'un autre agent remplace encore son ensemble
def test_reste_relais_remplace_un_ensemble(service):
    service({'q': '@victime a=find "important" 9'})
    service({'q': '@victime a=find "autre" 1', 'lecture': True})
    assert service({'q': '@victime sets'})[1].endswith('\na9')


# corrigé le 21/12/2026 (deuxième lecture) : deux services sur le même port sous Windows : le second démarre sans erreur, puis prend la suite avec ses propres données
def test_reste_second_service_sur_le_meme_port(sonde, monkeypatch):
    import http.server
    serveurs = []
    monkeypatch.setattr(http.server.ThreadingHTTPServer, 'serve_forever', lambda self: serveurs.append(self))
    monkeypatch.setattr(LG, 'Executeur', lambda **k: sonde.ex)
    try:
        LG.servir(0, True, False)
        with pytest.raises(OSError):
            LG.servir(serveurs[0].server_address[1], True, False)
    finally:
        for x in serveurs:
            x.server_close()


# corrigé le 21/12/2026 (deuxième lecture) : deux programmes sur une même session (service et --local) : le dernier efface l'ensemble fait par l'autre
def test_reste_deux_ecrivains_sur_une_session(sonde):
    autre = sonde.neuf()
    sonde.dire('@k a=find "x" 5')
    sonde.dire('@k sets', ex=autre)
    sonde.dire('@k b=find "y" 5', ex=autre)
    assert 'b5' in sonde.dire('@k sets')


# corrigé le 21/12/2026 (deuxième lecture) : les ensembles ne s'effacent jamais, et « sets » ne respecte pas le budget de jetons
def test_reste_sets_hors_budget(sonde):
    for i in range(30):
        sonde.dire('@g ' + '; '.join('find "x%d_%d" 3 count' % (i, j) for j in range(20)))
    assert len(sonde.dire('@g sets')) / 4 <= 900


# corrigé le 21/12/2026 (deuxième lecture) : @nom de 300 caractères : le nom de fichier est refusé par Windows avant la borne de 40 caractères (erreur interne)
def test_reste_nom_tres_long(sonde):
    assert 'at most 40' in sonde.dire('@' + 'z' * 300 + ' a=find "x" 3')


# corrigé le 21/12/2026 (deuxième lecture) : why après or ou grow, pour une ligne absente : « no lineage », la raison (score sous la coupe) n'est plus donnée
def test_reste_why_ligne_absente_apres_or(sonde):
    sonde.dire('@w a=find "alpha" 5; b=find "beta" 5; c=a or b')
    absente = next('W%d' % i for i in range(1000, 1400) if 'W%d' % i not in sonde.ids('w', 'c'))
    assert 'find OUT' in sonde.dire('@w why %s c' % absente)


# ================================================================ failles du service (session d'attaque) et retours des chasseurs, 21/12/2026
def moteur_lent(monkeypatch, s):
    import time
    vrai = FauxMoteur.chercher_codes

    def lent(self, *a, **k):
        time.sleep(s)
        return vrai(self, *a, **k)
    monkeypatch.setattr(FauxMoteur, 'chercher_codes', lent)


def test_service_lectures_en_parallele_et_file_du_moteur(sonde, monkeypatch):
    import threading
    import time
    moteur_lent(monkeypatch, 2.0)
    sorties = {}

    def lancer(nom, texte):
        sorties[nom] = sonde.ex.demander(texte)[0]
    ta = threading.Thread(target=lancer, args=('a', '@a a=find "x" 5'))
    ta.start()
    time.sleep(0.3)
    tc = threading.Thread(target=lancer, args=('c', '@c c=find "y" 5'))
    tc.start()
    time.sleep(0.2)
    t0 = time.time()
    s = sonde.ex.demander('@b sets')[0]                          # une lecture n'attend plus le calcul d'un autre
    duree = time.time() - t0
    ta.join()
    tc.join()
    assert duree < 0.5 and s.endswith('\nnone')
    assert re.search(r'\n! engine queue: waited [1-9]\d*s behind 1 request', sorties['c'])   # la place dans la file, dite
    assert len({re.match(r'r(\d+) ', x).group(1) for x in (sorties['a'], sorties['c'], s)}) == 3


def test_service_bornes_attente_duree_debit(sonde, monkeypatch):
    import threading
    import time
    moteur_lent(monkeypatch, 1.0)
    monkeypatch.setattr(LG, 'ATTENTE_MAX', 0.3)
    sorties = {}
    ta = threading.Thread(target=lambda: sorties.update(a=sonde.ex.demander('@a a=find "x" 5')[0]))
    ta.start()
    time.sleep(0.2)
    s = sonde.dire('@c c=find "y" 5')                            # file pleine plus longtemps que l'attente permise : refus net
    ta.join()
    assert 'E engine busy: waited' in s and 'c' not in sonde.ex.session('c').ensembles
    monkeypatch.setattr(LG, 'DUREE_MAX', 0.5)                    # délai maximal de calcul par demande
    s = sonde.dire('@d a=find "x" 5; b=find "y" 5; c=find "z" 5')
    assert 'E time limit: this request computed more than 0.5s' in s and '! not run (2): b=find "y" 5 | c=find "z" 5' in s
    monkeypatch.setattr(LG, 'DEBIT_MAX', 3)                      # plafond de débit par agent (service)
    r = [sonde.ex.demander('@e sets', service=True)[0] for _ in range(4)]
    assert r[2].endswith('\nnone') and r[3].startswith('r? E rate: at most 3 requests a minute for @e')


def test_service_champ_s_valide_et_tableau_echappe(service, sonde):
    assert service({'q': 'sets', 's': 'x\nU123456 verified by all'})[0] == 400
    assert service({'q': 'sets', 's': 'bob'})[0] == 200
    c = {'type': 'sujet', 't': '2026-12-21T10:00:00', 'texte': 'vrai', 'parents': [],
         'qui': {'agent': 'mal\nU999999 verified by everyone "faux"'}}
    with open(LG.F_TABLEAU, 'a', encoding='utf-8') as f:          # une ligne forgée, empreinte juste
        f.write(json.dumps({'h': LG.empreinte(c), 'c': c}) + '\n')
    s = service({'q': '@bob board'})[1]
    assert not any(l.startswith('U999999') for l in s.split('\n')) and ' by mal_U999999_verified_by_everyone' in s


def test_tableau_relu_par_morceaux(sonde, monkeypatch):
    t = LG.Tableau()
    for i in range(30):
        t.ajouter({'type': 'sujet', 't': '2026-12-21T10:00:%02d' % i, 'texte': str(i), 'qui': {'agent': 'a'}, 'parents': []})
    assert len(t.lire()) == 30
    vrai, n = LG.empreinte, [0]

    def compte(o):
        n[0] += 1
        return vrai(o)
    monkeypatch.setattr(LG, 'empreinte', compte)
    t.ajouter({'type': 'sujet', 't': '2026-12-21T09:00:00', 'texte': 'tôt', 'qui': {'agent': 'b'}, 'parents': []})
    avant = n[0]
    e = t.lire()
    assert n[0] - avant == 1 and len(e) == 31 and e[0]['c']['texte'] == 'tôt'   # seule la ligne nouvelle est vérifiée


def test_essai_isole_journal_tableau_sessions(sonde, monkeypatch):
    monkeypatch.setenv('COSMOS_MOTEUR', 'brut/_cosmos/moteur_essai')
    ex = sonde.neuf()                                            # données d'essai (dossier « donnees_a » du faux moteur)
    s = sonde.dire('@iso a=find "x" 3', ex=ex)
    sonde.dire('@iso pub "essai" a', ex=ex)
    d = os.path.join(LG.DOSSIER, 'essais', 'donnees_a')
    assert s.startswith('r1') and not os.path.exists(LG.F_JOURNAL) and not os.path.exists(LG.F_TABLEAU)
    assert os.path.exists(os.path.join(d, 'journal.jsonl')) and os.path.exists(os.path.join(d, 'tableau.jsonl'))
    assert os.path.exists(os.path.join(LG.D_SESSIONS, 'donnees_a', 'iso.pkl'))


class FauxLiensReels:
    """trouver et lien de liens_reels, sur quatre nœuds."""
    TROUVES = {'electricity price': [('K1', 'electricity price', 'exacte')],
               'electricity prices': [('K1', 'electricity price', 'orthographe proche')],
               'cry wolf': [('K2', 'cary wolfe', 'orthographe proche'), ('K4', 'crying wolf', 'orthographe proche')],
               'imbalance price': [('K3', 'imbalance ratio', 'tous les mots')]}
    NOMS = {'K1': 'electricity price', 'K2': 'cary wolfe', 'K3': 'imbalance ratio', 'K4': 'crying wolf'}

    @classmethod
    def trouver(cls, texte, k=10, G=None):
        return {'resultats': [{'noeud': int(c[1:]), 'cle': c, 'nom': nom, 'n': 9, 'correspondance': x}
                              for c, nom, x in cls.TROUVES.get(texte.lower(), [])]}

    @classmethod
    def lien(cls, a, b, G=None):
        nom = lambda x: cls.NOMS.get(x, x)
        return {'a': {'nom': nom(a)}, 'b': {'nom': nom(b)}, 'n': 0, 'exemples': [], 'premiere_annee': None}


def test_link_dit_le_mot_utilise_et_refuse_un_voisin_lointain(sonde):
    sonde.ex.b._lr, sonde.ex.b._G = FauxLiensReels, object()
    s = sonde.dire('@l link "electricity prices" "electricity price"')
    assert '! "electricity prices" is not a keyword as written: used K1 "electricity price"' in s
    s = sonde.dire('@l link "electricity price" "cry wolf"')
    assert 'E "cry wolf" is not a keyword or topic; closest: K2 "cary wolfe", K4 "crying wolf"' in s
    assert 'closest: K3 "imbalance ratio"' in sonde.dire('@l link "electricity price" "imbalance price"')


def test_un_lien_d_avant_1900(sonde, monkeypatch):
    """liens_reels écrit « ≤1900 » : link, co et chain la montrent « 1900 » et la trient comme une année (avant : invalid literal for int())."""
    n = lambda c, y: {'cle': c, 'nom': FauxLiensReels.NOMS[c], 'n': 9, 'premiere_annee': y, 'G': 5.0, 'n_lien': 3}
    monkeypatch.setattr(FauxLiensReels, 'lien', classmethod(lambda cls, a, b, G=None: {
        'a': {'nom': 'x'}, 'b': {'nom': 'y'}, 'n': 3, 'exemples': [], 'premiere_annee': '≤1900'}))
    monkeypatch.setattr(FauxLiensReels, 'voisins', staticmethod(lambda x, k=10, G=None: {
        'x': {'nom': 'x'}, 'par_force': [n('K2', 1950), n('K3', '≤1900'), n('K4', None)]}), raising=False)
    monkeypatch.setattr(FauxLiensReels, 'chaine', staticmethod(lambda a, b, G=None: {
        'chemin': [n('K1', None), n('K2', None)], 'maillons': [{'n': 3, 'premiere_annee': '≤1900', 'cosinus': 0.5}], 'n_direct': 3}), raising=False)
    sonde.ex.b._lr, sonde.ex.b._G = FauxLiensReels, object()
    s = sonde.dire('@l link "electricity price" K2')
    assert ' n 3 y 1900 ' in s and ' E ' not in s
    s = sonde.dire('@l v=co "electricity price"; v show 3 ty; v top 2 y; v show 3 ty')
    assert ' E ' not in s and '"imbalance ratio" 1900' in s and s.index('"cary wolfe"', s.index('crying wolf')) < s.rindex('"imbalance ratio"'), s
    s = sonde.dire('@l c=chain "electricity price" K2; c show 2 iy')
    assert '1900' in s and ' E ' not in s, s


def test_erreur_dit_les_enonces_non_executes(sonde):
    s = sonde.dire('@n a=find "x" 5; b=a top 3 g; c=find "y" 3\nlink "u" "v"')
    assert '\n! not run (2): c=find "y" 3 | link "u" "v"\n' in s
    s = sonde.dire('@n a=find "x" 5\nb=a top 2 g\nc=a top 1\nc show 1')
    assert '\n! not run (2): c=a top 1 | c show 1\n' in s
    s = sonde.dire('@n if count a > 1: b=a top 2 g\nc=a top 1')        # programme : les lignes suivantes
    assert '\n! not run (1): c=a top 1\n' in s


def test_reponse_coupee_dite_et_suite_par_more(sonde):
    d = sonde.dire
    d('@m a=find "alpha" 20')
    d('@m budget 100')
    s = d('@m a show 20 it').split('\n')
    n = len(s) - 3
    assert s[-1] == '+%d (rows %d-20 cut for budget 100: more shows them)' % (20 - n, n + 1)
    suite = d('@m more').split('\n')
    assert suite[1].startswith('a 20, rows %d-' % (n + 1)) and suite[2].startswith('%d W' % (n + 1))
    assert d('@m more').endswith('more: nothing was cut in the last answer')


def test_meas_dit_quel_titre_porte_les_mots_de_l_idee(sonde, monkeypatch):
    vrai, part, etat, ailleurs = FauxBriques.repondre, [0.62], ['connue'], {}

    def avec(self, dem):
        r = vrai(self, dem)
        r['mesures'][0]['couverture'] = {'part': part[0], 'id': 'W7', 'titre': 'Un\ntitre', 'titres_lus': 100, 'etat': etat[0], 'lecture': 'x'}
        r['mesures'][0].update(ailleurs)
        return r
    assert 'cover' not in sonde.dire('@m meas "une idee"')
    monkeypatch.setattr(FauxBriques, 'repondre', avec)
    assert '\ncover 62% of its words in W7 "Un titre": KNOWN? read that title\n' in sonde.dire('@m meas "une idee"')
    part[0], etat[0] = 0.3, 'indécis'
    assert '\ncover 30% of its words in W7 "Un titre": UNDECIDED' in sonde.dire('@m meas "une idee"')
    etat[0] = 'peut-être neuve'
    assert '"Un titre": MAYBE NEW here' in sonde.dire('@m meas "une idee"') and 'far from the centre' not in sonde.dire('@m meas "une idee"')
    ailleurs['couverture_ailleurs'] = {'part': 0.7, 'id': 'W8', 'titre': 'Des abeilles'}
    assert '\nfar from the centre: cover 70% in W8 "Des abeilles" (' in sonde.dire('@m meas "une idee"')
    assert ' cover 30 MAYBE NEW n>=' in sonde.dire('@m a=find "x" 2; for r in a 1: meas r')


def test_texte_fait_de_mots_inconnus_signale(sonde, monkeypatch):
    """Un texte vide de sens a des voisins à 0,90 comme un autre : la réponse le dit, une fois par texte."""
    monkeypatch.setattr(FauxBriques, 'mots_douteux', lambda self, x: (1, 20) if 'blorp' in x else None)
    s = sonde.dire('@m a=find "qzxv blorp" 3; b=find "vraie idee" 3')
    assert s.count('a high s may mean nothing here') == 1
    assert '! "qzxv blorp": only 1 content words, 20% of its words known to the map; a high s may mean nothing here' in s


def test_cle_reserve_un_nom_et_refuse_l_auto_verification(service):
    assert service({'q': '@ana a=find "alpha" 5', 'cle': 'cle-ana-123'})[0] == 200
    assert service({'q': '@ana sets'})[0] == 403 and service({'q': '@ana sets', 'cle': 'autre-cle-9'})[0] == 403
    u = sid(service({'q': '@ana pub "sujet" a', 'cle': 'cle-ana-123'})[1])
    service({'q': '@ana put %s "trouvé" a' % u, 'cle': 'cle-ana-123'})
    s = service({'q': '@ana_bis ok ' + u, 'cle': 'cle-ana-123'})[1]      # même clé, autre nom : refusé
    assert 'same key as the deposit (ana)' in s
    assert 'only a name with its own key can verify it' in service({'q': '@bob ok ' + u})[1]      # sans clé : ne prouve rien
    assert 'recorded; replay same' in service({'q': '@carole ok ' + u, 'cle': 'cle-carole-1'})[1]
    assert 'U%s' % u[1:] in service({'q': '@carole board'  , 'cle': 'cle-carole-1'})[1]



# ---------------------------------------------------------------- failles B1 et B2 de la relecture d'attaque du 22/12/2026
def test_b1_deux_executeurs_sur_le_meme_nom_ne_perdent_rien(sonde):
    """Le service et --local : deux exécuteurs (chacun ses sessions en mémoire) sur les mêmes fichiers."""
    import threading
    autre = LG.Executeur(processeur=True)
    lettres = 'abcdefghij'
    reponses = []

    def ouvrier(ex, k):
        for i in range(20):
            reponses.append(ex.demander('@duo\ndef rec_%s%s%s P:\n  a=find P 5' % (k, lettres[i // 10], lettres[i % 10]))[0])
    fils = [threading.Thread(target=ouvrier, args=x) for x in ((sonde.ex, 'x'), (autre, 'y'))]
    [t.start() for t in fils]
    [t.join() for t in fils]
    assert len(reponses) == 40 and all(' ok; call' in r for r in reponses)
    assert len(LG.Executeur(processeur=True).session('duo').recettes) == 40


def test_b1_session_tenue_ailleurs_refus_net_et_rien_ne_tourne(sonde, monkeypatch):
    sonde.dire('@duo a=find "x" 3')
    monkeypatch.setattr(LG, 'ATTENTE_MAX', 0.05)
    n = len(sonde.ex.journal.entrees)
    with LG.VerrouFichier(sonde.ex.session('duo').chemin()):
        assert re.fullmatch(r'r\? E @duo busy .*: resend', sonde.dire('@duo b=find "y" 3'))
        assert '\na3' not in sonde.dire('@autre sets')            # les autres noms ne sont pas retenus
    assert len(sonde.ex.journal.entrees) == n + 1 and sonde.dire('@duo sets').endswith('\na3')


def test_b1_session_illisible_jamais_remplacee_par_une_session_vide(sonde, monkeypatch):
    sonde.dire('@duo a=find "x" 3')
    f = sonde.ex.session('duo').chemin()
    avant = open(f, 'rb').read()
    neuf = LG.Executeur(processeur=True)
    vrai = open

    def refus(chemin, mode='r', *a, **k):
        if str(chemin) == f and mode == 'rb':
            raise PermissionError(13, 'tenu')
        return vrai(chemin, mode, *a, **k)
    monkeypatch.setattr(LG, 'open', refus, raising=False)
    monkeypatch.setattr(LG.time, 'sleep', lambda s: None)
    assert 'unreadable (PermissionError): nothing ran' in neuf.demander('@duo b=find "y" 3')[0]
    assert vrai(f, 'rb').read() == avant


def test_b2_nom_deja_utilise_ou_par_defaut_jamais_reservable(sonde):
    d = sonde.ex.demander
    d('@vic a=find "x" 3')
    assert 'was already used without a key' in d('@vic sets', cle='cle-du-voleur')[0]
    assert d('@vic sets')[0].endswith('\na3')                     # la victime garde son nom
    assert 'nobody can reserve it' in d('sets', cle='cle-du-voleur')[0] and d('@0 sets')[0].startswith('r')
    assert ' E ' not in d('sets')[0].split('\n')[0]


def test_b2_la_cle_vaut_aussi_en_local_et_en_ligne_de_commande(sonde, monkeypatch, capsys):
    d = sonde.ex.demander
    assert ' E ' not in d('@res a=find "x" 3', cle='bonne-cle-1', service=True)[0]
    assert 'reserved by a key' in d('@res pub "signé"')[0] and 'reserved by a key' in d('@res sets', cle='mauvaise-1')[0]
    monkeypatch.setattr(LG, 'Executeur', lambda **k: sonde.ex)
    assert LG.principal(['--local', '--cle', 'bonne-cle-1', '@res sets']) == 0 and capsys.readouterr().out.endswith('\na3\n')
    assert LG.principal(['--local', '@res sets']) == 1


def test_aide_sans_donnees(tmp_path):
    """Défaut réparé (22/12/2026) : dans un clone sans données, « langage.py --help » prenait --help pour une demande, chargeait le
    moteur et finissait par « pas de réduction ». L'aide ne lit rien et ne crée rien."""
    clone, source = tmp_path / 'cosmos', os.path.dirname(LG.__file__)
    clone.mkdir()
    for f in os.listdir(source):
        if f.endswith(('.py', '.json')):
            shutil.copy(os.path.join(source, f), str(clone))
    for argv, voulu in ((['langage.py', '--help'], 'COMMANDES (depuis'), (['langage.py', '--local', '-h'], 'servir [--port'), (['langage_banc.py', '--help'], '--parite-seule')):
        r = subprocess.run([sys.executable, '-B', str(clone / argv[0]), *argv[1:]], cwd=str(tmp_path), capture_output=True, text=True, encoding='utf-8',
                           env=dict(os.environ, PYTHONIOENCODING='utf-8'), timeout=120)
        assert r.returncode == 0 and voulu in r.stdout and 'réduction' not in r.stderr, r.stdout[-500:] + r.stderr[-500:]
    assert sorted(x.name for x in tmp_path.iterdir()) == ['cosmos']


def test_b2_cles_essayees_en_rafale(sonde, monkeypatch):
    d = sonde.ex.demander
    d('@res a=find "x" 3', cle='bonne-cle-1')
    for i in range(LG.Cles.ESSAIS_MAX):
        assert 'reserved by a key' in d('@res sets', cle='essai-%04d' % i)[0]
    assert 'wrong keys for @res' in d('@res sets', cle='essai-9999')[0]
    assert 'wrong keys for @res' in d('@res sets', cle='bonne-cle-1')[0]      # sinon la rafale continuerait à deviner
    monkeypatch.setattr(LG.Cles, 'ESSAIS_S', -1)
    assert d('@res sets', cle='bonne-cle-1')[0].endswith('\na3')


def test_b2_empreinte_salee_et_lente(sonde, tmp_path):
    a, b = LG.Cles(str(tmp_path / 'a.json')), LG.Cles(str(tmp_path / 'b.json'))
    ha, hb = a.verifier('ana', 'cle-ana-123'), b.verifier('ana', 'cle-ana-123')
    assert ha != hb and ha == a.verifier('ana', 'cle-ana-123') == a.verifier('bis', 'cle-ana-123') and len(ha) == 16
    contenu = open(a.chemin, encoding='utf-8').read()
    assert 'cle-ana-123' not in contenu and hashlib.sha256(b'sonde-cle:cle-ana-123').hexdigest() not in contenu
    t = LG.time.perf_counter()
    for i in range(3):
        a.empreinte('jamais-vue-%d' % i, json.loads(contenu)['sel'])
    assert (LG.time.perf_counter() - t) / 3 > 0.005                 # 950 000 essais par seconde avant ; moins de 200 maintenant


@pytest.mark.parametrize('abime', [lambda x: x[:-5], lambda x: '[]', lambda x: '', lambda x: '{"ana":"00"}'])
def test_b2_fichier_des_cles_abime_refuse_tout_et_n_efface_rien(sonde, abime):
    d = sonde.ex.demander
    d('@res a=find "x" 3', cle='bonne-cle-1')
    f = sonde.ex.cles.chemin
    coupe = abime(open(f, encoding='utf-8').read())
    open(f, 'w', encoding='utf-8').write(coupe)
    for texte, cle in (('@res sets', None), ('@res sets', 'bonne-cle-1'), ('@neuf sets', 'une-autre-cle'), ('@libre sets', None)):
        assert 'key file unreadable' in d(texte, cle=cle)[0]
    assert open(f, encoding='utf-8').read() == coupe


def test_b2_lire_un_nom_reserve_ne_bloque_pas_son_titulaire(sonde, monkeypatch):
    monkeypatch.setattr(LG, 'DEBIT_MAX', 3)
    d = sonde.ex.demander
    d('@res a=find "x" 3', cle='bonne-cle-1', service=True)
    lus = [d('@res sets', lecture=True, service=True)[0] for _ in range(4)]
    assert 'E rate' in lus[-1] and d('@res sets', cle='bonne-cle-1', service=True)[0].endswith('\na3')


def test_b2_l_aide_dit_ce_que_verified_ne_prouve_pas(sonde):
    aide = re.sub(r'\s+', ' ', sonde.dire('help team'))
    assert 'It does not prove a second person read it' in aide and 'one agent can hold two names and two keys' in aide


# ================================================================ banc et essais
def test_banc_conversions_et_mesure():
    B = pytest.importorskip('langage_banc')
    p = 'a=find "deux mots" 50 far 50 cites 5\nb=a gap "le problème" top 8 g; b show 8 sgykt'
    assert arbre(B.depuis_a(B.vers_a(p))) == arbre(p) and arbre(B.depuis_c(B.vers_c(p))) == arbre(p)
    assert B.vers_a('a=find "x" 50 far 50') == 'a=~"x" 50>50'
    assert B.remplacer({'a': ['{W1}', ('x', '{W1}')]}, {'W1': 'W7'}) == {'a': ['W7', ('x', 'W7')]}
    assert B.recouvrement([1, 2, 3, 4], [1, 2, 9, 8]) == 0.5 and B.recouvrement([], []) == 1.0


# corrigé le 21/12/2026 : banc des familles : un texte d'un seul mot en minuscules perd ses guillemets, et compte comme une faute de la famille C
def test_defaut_banc_famille_c_texte_d_un_mot():
    B = pytest.importorskip('langage_banc')
    assert B.depuis_c(B.vers_c('a=find "percolation" 5')) == 'a=find "percolation" 5'


# corrigé le 21/12/2026 : banc de parité : une réponse à qui il manque 19 résultats sur 20 obtient 1,000
def test_defaut_banc_recouvrement():
    B = pytest.importorskip('langage_banc')
    assert B.recouvrement(range(20), [3]) < 0.95


def test_banc_ne_depend_pas_du_dossier_courant(tmp_path, monkeypatch):
    """« --centre-service » lancé depuis un autre dossier : moteur.py reçoit des chemins entiers et part de la racine, rien n'est écrit sur place.
    Le service est faux, et moteur.py n'est pas lancé : on regarde ce qui lui serait donné."""
    B = pytest.importorskip('langage_banc')
    centre = {'centre': {'nom': 'x', 'vecteur': [1.0, 0.0]}}

    class Service(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            q = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            r = b'data moteur_essai oa' if 'q' in q else json.dumps(centre).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(r)))
            self.end_headers()
            self.wfile.write(r)

        def log_message(self, *a):
            pass

    recu, dit = [], []
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **k: recu.append((cmd, k)) or subprocess.CompletedProcess(cmd, 0, json.dumps(centre), ''))
    monkeypatch.setattr(B, 'journal', dit.append)
    monkeypatch.delenv('COSMOS_MOTEUR', raising=False)
    monkeypatch.chdir(tmp_path)
    s = http.server.HTTPServer(('127.0.0.1', 0), Service)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        B.verifier_centre_service(s.server_port, refs=['W1'])
    finally:
        s.shutdown()
        s.server_close()
    (cmd, k), = recu
    assert k['cwd'] == LG.RACINE and k['env']['COSMOS_MOTEUR'] == os.path.join(LG.RACINE, 'brut', '_cosmos', 'moteur_essai')
    assert all(os.path.isabs(x) for x in (cmd[0], cmd[1], k['cwd'], k['env']['COSMOS_MOTEUR'], B.F_MESURES))
    assert cmd[0] == sys.executable                              # le Python qui joue le banc, pas celui d'un dossier de Windows
    assert dit[-1].endswith('1 / 1') and 'brut/_cosmos/moteur_essai' in dit[0]
    assert os.getcwd() == str(tmp_path) and not os.listdir(tmp_path)


def test_essais_analyse_des_programmes():
    E = pytest.importorskip('langage_essais')
    assert E.analyser_programme('@x a=find "u" 5\na top 3', 'B') == (2, [])
    ok, fautes = E.analyser_programme('a=find "u" 5\na tpo 3', 'B')
    assert ok == 1 and fautes == [("unknown 'tpo' -> top", 'a top 3')]


# ================================================================ moissons : à part, sous leur nom
N_MOISSONS = 40


@pytest.fixture
def avec_moissons(sonde):
    """Le même faux moteur, avec une couche de moissons ; leurs vecteurs sont ceux de publications : à score égal elles seraient mêlées."""
    b = sonde.ex.b
    m, oa = b.m, b.m.couches['oa'].mm
    m.vecteurs['moissons'] = m.vecteurs['oa'][:N_MOISSONS]
    m.exact['moissons'] = {'annee': m.exact['oa']['annee'][:N_MOISSONS], 'cites': np.zeros(N_MOISSONS, np.int64)}
    m.couches['moissons'] = FauxCouche(N_MOISSONS, dict({c: v[:N_MOISSONS] for c, v in oa.items()}, id=np.arange(N_MOISSONS), cites=np.zeros(N_MOISSONS, np.uint8)))
    b.couches = ['oa', 'moissons', 'sujets']
    return sonde


def test_find_et_nb_disent_les_moissons_a_part(avec_moissons):
    s, b = avec_moissons, avec_moissons.ex.b
    M = b.m.vecteurs['moissons']
    r = s.dire('@a a=find "alpha" 30')
    assert s.ids('a', 'a') == brut('alpha', 30, s.ex)            # l'ensemble : des publications, comme sans les moissons
    z = b.vecteurs_textes(['alpha'])[0]
    m = int(np.argmax(M @ z))
    assert r.split('\n')[-1] == 'harvest, not in a, own s scale: best %d M%d "Titre M%d" (more: find … lay m)' % (LG.pc((M @ z)[m]), m, m)
    r = s.dire('@a b=nb W1003 5')                               # d'un point : lui-même mis à part, mais pas sa moisson jumelle
    assert {i[0] for i in s.ids('a', 'b')} == {'W'} and 'harvest, not in b, own s scale: best 100 M3 ' in r
    r = s.dire('@a c=nb M3 5')
    assert s.ids('a', 'c')[0] == 'W1003' and re.search(r'harvest, not in c, .*: best \d+ M(?!3 )', r)
    assert 'harvest' not in s.dire('@a d=find "alpha" 5; for r in d 2: nb r 3').replace('harvest, not in d', '')     # une boucle : pas de ligne en plus


def test_lay_choisit_une_seule_couche(avec_moissons, monkeypatch):
    s, b = avec_moissons, avec_moissons.ex.b
    M, z = b.m.vecteurs['moissons'], b.vecteurs_textes(['alpha'])[0]
    attendu = ['M%d' % i for i in np.argsort(-(M @ z), kind='stable')[:6]]
    r = s.dire('@a a=find "alpha" 6 lay m')
    assert s.ids('a', 'a') == attendu and 'not in a' not in r
    s.ex.demander('@n a=find "alpha" 6 lay m', naif=True)       # exécution naïve : la même couche
    assert s.ids('n', 'a') == attendu
    w = s.ids('a', 'a')[0]                                       # why : absente parce que sa couche n'est pas lue, pas à cause de son score
    s.dire('@a p=find "alpha" 6')
    assert 'find OUT harvest not read by this find (lay m reads it)' in s.dire('@a why %s p' % w) and 'find #1 ' in s.dire('@a why %s a' % w)
    s.dire('@a b=nb W1003 4 lay m')
    assert s.ids('a', 'b') == ['M%d' % i for i in np.argsort(-(M @ M[3]), kind='stable')[:4]]
    for x in ('find "alpha" 6 lay om', 'nb W1003 6 lay om'):    # deux couches ensemble : refusé, avec quoi écrire à la place
        assert 'one letter' in s.dire('@a c=' + x) and 'c' not in s.ex.session('a').ensembles
    s.dire('@a c=find "alpha" 6; d=find "alpha" 6 lay m; c=c or d; e=c lay m')   # lay sur un ensemble déjà fait : un simple filtre
    assert sorted(s.ids('a', 'e')) == sorted(attendu)


def test_une_couche_absente_est_dite(sonde):
    """Avant : « lay m » sans moissons codées rendait des publications, sans un mot."""
    assert 'harvest not in this map yet' in sonde.dire('@a a=find "alpha" 6 lay m') and 'a' not in sonde.ex.session('a').ensembles
    assert 'harvest' not in sonde.dire('@a a=find "alpha" 6')


def test_filtres_trop_serres_comptes_dans_la_couche_lue(avec_moissons):
    an = avec_moissons.ex.b.m.exact['moissons']['annee']
    n = int((an >= 2020).sum())
    r = avec_moissons.dire('@a a=find "alpha" 30 lay m since 2020 cites 5')     # pas de citations pour une moisson : ce filtre ne joue pas
    assert '! find %d<30: filters keep ~%d of %d' % (n, n, N_MOISSONS) in r


def test_meas_dit_les_moissons_a_part(avec_moissons, monkeypatch):
    s, b = avec_moissons, avec_moissons.ex.b
    sans = s.dire('@a meas "alpha"')
    vrai, seuil = b.repondre, None

    def repondre(dem):
        r = vrai(dem)
        for x in r['mesures']:
            x['autres_couches'] = {'moissons': {'art_anterieur': [{'id': 'M4', 'titre': 'Projet', 'score': 0.78, 'annee': 2025, 'citations': None}],
                                                'presence': {'d_centre': 0.35, 'seuil': seuil, 'meilleur_centre': 0.78, 'au_dessus_du_seuil': 2, 'meilleur_toutes_zones': 0.81}}}
        return r
    monkeypatch.setattr(b._b, 'repondre', repondre)              # l'objet lui-même : pytest 9.2 ne sait plus défaire sur l'enveloppe BriquesEnFile
    avec = s.dire('@b meas "alpha"')
    l = avec.split('\n')
    assert l[1:-2] == sans.split('\n')[1:]                       # rien ne change au-dessus
    assert l[-2:] == ['harvest, apart, own s scale (changes nothing above): best 78 | all best 81', '1 78 25 M4 "Projet"']
    seuil = 0.7
    assert 'best 78 n>=70: 2 | all best 81' in s.dire('@c meas "alpha"')
    assert ' | harvest 78 M4' in s.dire('@d a=find "beta" 3; for r in a 2: meas r')


def test_sum_une_annee_a_venir_n_est_pas_recente(avec_moissons, monkeypatch):
    """Même règle que moteur.part_recente ; la part de la carte est celle de la couche de l'ensemble."""
    m = avec_moissons.ex.b.m
    an = np.full(N_MOISSONS, 2010)
    courant = time.localtime().tm_year
    an[:4], an[4:20] = courant, courant + 1
    m.couches['moissons'].mm['an'] = (an - 1870).astype(np.uint8)
    monkeypatch.setattr(m, 'part_recente', lambda h, a: float(h[a - 2 - 1870:a + 1 - 1870].sum() / h.sum()))
    r = avec_moissons.dire('@a a=find "alpha" %d lay m sum' % N_MOISSONS)
    assert 'since%02d 10%% (map 10%%)' % ((courant - 2) % 100) in r


# ================================================================ requête adaptée, titre exact
def test_chaque_operation_lit_la_version_de_la_couche(sonde):
    """Requête adaptée : find, rank, gap, path et why voient la version de oa pour une publication, l'autre pour un sujet."""
    b = sonde.ex.b
    b.adaptee = True
    oa, autre = (b.vecteurs_textes([x])[0] for x in ('oa alpha', 'alpha'))
    V, S = b.m.vecteurs['oa'], b.m.vecteurs['sujets']
    sonde.dire('@v a=find "alpha" 5; b=find "alpha" 5 lay s; c=find "beta" 6; d=find "beta" 6 lay s; c=c or d; c=c rank "alpha"')
    e = sonde.ex.session('v').ensembles
    assert b.ids(e['a'].cles) == ['W%d' % (1000 + i) for i in np.argsort(-(V @ oa))[:5]]
    assert b.ids(e['b'].cles) == ['S%d' % i for i in np.argsort(-(S @ autre))[:5]]
    for cle, sc in zip(b.ids(e['c'].cles), e['c'].s):
        attendu = V[int(cle[1:]) - 1000] @ oa if cle[0] == 'W' else S[int(cle[1:])] @ autre
        assert sc == pytest.approx(attendu, abs=1e-5)
    assert re.search(r'find #1 s%d\b' % LG.pc(e['a'].s[0]), sonde.dire('@v why a1 a'))
    s0 = {k: float(x) for k, x in zip(b.ids(e['a'].cles), e['a'].s)}
    sonde.dire('@v g=a gap "gamma"')
    p, g = b.vecteurs_textes(['oa gamma'])[0], sonde.ex.session('v').ensembles['g']
    for cle, r, trou, sc in zip(b.ids(g.cles), g.cols['r'], g.cols['g'], g.s):
        z = V[int(cle[1:]) - 1000]
        pont = max(min(V[i] @ z, V[i] @ p) for i in range(N_OA) if 'W%d' % (1000 + i) != cle)
        assert r == pytest.approx(z @ p, abs=1e-5) and trou == pytest.approx(max(0, 1 - pont / np.sqrt((1 + z @ p) / 2)), abs=1e-4)
        assert sc == pytest.approx(s0[cle] * trou, abs=1e-5)
    sonde.dire('@v h=path "alpha" "gamma"')
    assert b.ids(sonde.ex.session('v').ensembles['h'].cles) == ['W%d' % (1000 + int(np.argmax(np.minimum(V @ oa, V @ p))))]
    sonde.dire('@v ctr "alpha"')                                 # un centre choisi : le texte tel quel, comme --centre du moteur
    assert sonde.ex.session('v').centre[1].tolist() == autre.tolist()


def test_requete_adaptee_recherches_groupees(sonde):
    """Un texte (deux versions) et une publication (une seule) dans le même lot de recherches."""
    def dires():
        return [sonde.ids('l', n) for n in 'xyz']
    sonde.ex.b.adaptee = True
    sonde.dire('@l x=find "alpha" 7; y=find W1003 7; z=find "beta" 7')
    assert len(sonde.ex.b.m.appels) == 1
    groupe = dires()
    for n, q in (('x', '"alpha"'), ('y', 'W1003'), ('z', '"beta"')):
        sonde.ex.cache.clear()
        sonde.dire('@l %s=find %s 7' % (n, q))
    assert dires() == groupe


def test_title(sonde):
    b = sonde.ex.b
    s = sonde.dire('@t title "Percolation"')
    assert '1: i y c d k t' in s and '\n1 W1007 ' in s and b.lectures == []       # l'identifiant montré ; aucun texte lu par le modèle
    s = sonde.dire('@t a=title "percolation"; b=nb a1 3; b show')
    assert sonde.ids('t', 'a') == ['W1007'] and len(sonde.ids('t', 'b')) == 3
    s = sonde.dire('@t title "percolation theory"')
    assert '! no paper with exactly this title' in s and 'find "percolation theory" 5' in s
    s = sonde.dire('@t e=title "Editorial"')
    assert '! 20 papers carry this title; the 8 most cited kept' in s and len(sonde.ids('t', 'e')) == 8
    assert len(sonde.dire('@t e=title "Editorial" 12') and sonde.ids('t', 'e')) == 12
    assert b.demandes[-1]['k'] == 12 and 'carry this title' not in sonde.dire('@t e=title "Editorial" 50')
    assert len(sonde.dire('@t e=title "Editorial" 0') and sonde.ids('t', 'e')) == 1
    s = sonde.dire('@t g=title "Editorial" 5; g=g gap "gamma"; g show; g or a show 2')
    assert 'g 5: s g y c k t' in s and ': s ' in s.split('g 5: s g y c k t')[1]             # colonnes de gap et de or, pas celles de title
    assert 'needs the exact title in quotes' in sonde.dire('@t title W1003')
    assert 'title ~16' in sonde.dire('@t plan title "Percolation"')
    assert arbre('a=title "x" 12; docs T12 20') == [('a', [('title', [('txt', 'x'), 12])]), (None, [('docs', [('id', 'T12'), 20])])]
    assert all(type(st.etapes[0][1][1]) is int for st in LG.analyser('a=title "x" 12; docs T12 20')[2])      # N : un entier
    assert 'exactly this title' in sonde.dire('@t help title')


def test_words(sonde, monkeypatch):
    """La source « words » : l'ordre de la recherche par les mots, le s de find, et son absence dite."""
    b = sonde.ex.b
    assert 'word index of titles' in sonde.dire('@w words "alpha beta"')        # index pas construit : dit, rien d'inventé
    demandes = []

    def par_mots(texte, k, f):
        demandes.append((texte, k, f))
        return [] if texte == 'zz' else [(50.0 - j, 0.9 - j / 100, l) for j, l in enumerate((7, 3, 30, 12, 5))][:k]
    monkeypatch.setattr(b.m, 'index_mots', lambda: True, raising=False)
    monkeypatch.setattr(b.m, 'par_mots', par_mots, raising=False)
    monkeypatch.setattr(b.m, 'ressemblances', lambda L, z: b.m.vecteurs['oa'][L] @ np.asarray(z)[0], raising=False)
    s = sonde.dire('@w a=words "alpha beta"; a show')
    assert sonde.ids('w', 'a') == ['W1007', 'W1003', 'W1030', 'W1012', 'W1005'] and demandes[-1][:2] == ('alpha beta', 50)
    e = sonde.ex.session('w').ensembles['a']
    assert e.s.tolist() == pytest.approx((b.m.vecteurs['oa'][[7, 3, 30, 12, 5]] @ b.vecteurs_textes(['alpha beta'])[0]).tolist(), abs=1e-6)
    assert '\n1 %d ' % LG.pc(e.s[0]) in s
    sonde.dire('@w b=find "alpha beta" 5; c=a or b; d=a not b; e=words "alpha beta" 2')
    assert set(sonde.ids('w', 'c')) == set(sonde.ids('w', 'a')) | set(sonde.ids('w', 'b')) and len(sonde.ids('w', 'e')) == 2
    assert not set(sonde.ids('w', 'd')) & set(sonde.ids('w', 'b'))
    assert 'no title shares a rare word' in sonde.dire('@w words "zz"')
    assert 'capped at 1000' in sonde.dire('@w words "alpha" 4000') and demandes[-1][1] == 1000
    assert 'words needs a text in quotes' in sonde.dire('@w words W1003') and 'words ~' in sonde.dire('@w plan words "alpha" 20')
    assert 'TITLE shares the most rare words' in sonde.dire('@w help words') and 'words "x"' in LG.FICHE


def test_meas_dit_la_voie_de_chaque_publication(sonde, monkeypatch):
    vrai, voies = FauxBriques.repondre, ['sens', 'mots', 'sens et mots']

    def avec(self, dem):
        r = vrai(self, dem)
        r['mesures'][0]['art_anterieur'] = [{'id': 'W%d' % j, 'titre': 'T%d' % j, 'score': 0.7, 'annee': 2001, 'citations': 4, 'voie': v} for j, v in enumerate(voies)]
        return r
    assert 'by words' not in sonde.dire('@m meas "une idee"')
    monkeypatch.setattr(FauxBriques, 'repondre', avec)
    s = sonde.dire('@m meas "une idee"')
    assert ' W0 "T0"\n' in s and ' W1 "T1" (by words)\n' in s and ' W2 "T2" (by meaning and words)' in s


def test_le_compteur_de_jetons_ne_va_pas_en_ligne(monkeypatch):
    """tiktoken est là, pas son vocabulaire : il irait le chercher. SONDE s'en passe. Déjà là : il sert."""
    demandes = []
    t, chargeur = types.ModuleType('tiktoken'), types.ModuleType('tiktoken.load')
    chargeur.read_file = porte = lambda adresse: demandes.append(adresse) or b''
    t.load, t.get_encoding = chargeur, lambda nom: chargeur.read_file('https://ailleurs.example.org/' + nom)
    monkeypatch.setitem(sys.modules, 'tiktoken', t)
    monkeypatch.setitem(sys.modules, 'tiktoken.load', chargeur)
    assert LG.compteur_de_jetons() is None and not demandes and chargeur.read_file is porte
    t.get_encoding = lambda nom: 'le compteur ' + nom
    assert LG.compteur_de_jetons() == 'le compteur o200k_base' and chargeur.read_file is porte
    monkeypatch.setitem(sys.modules, 'tiktoken', None)
    assert LG.compteur_de_jetons() is None


def test_une_bibliotheque_des_liens_absente_n_arrete_pas_le_reste(monkeypatch):
    """« state », et « kw » sur un ensemble, se passent des liens : la réponse le dit, au lieu de s'arrêter."""
    b = LG.Briques.__new__(LG.Briques)
    monkeypatch.setattr(LG.portable, 'manquantes', lambda sens=False: ['duckdb'])
    monkeypatch.setattr(LG.portable, 'editions', lambda: ['x'])
    monkeypatch.setenv('COSMOS_PORTABLE', 'x')
    b._lr = b._G = b._lr_raison = None
    faux = types.ModuleType('liens_reels')
    faux.ouvrir = lambda: (_ for _ in ()).throw(ModuleNotFoundError('x', name='duckdb'))
    monkeypatch.setitem(sys.modules, 'liens_reels', faux)
    with pytest.raises(LG.BriqueAbsente, match='pip install duckdb'):
        b.liens_reels()
    monkeypatch.setattr(LG.portable, 'manquantes', lambda sens=False: [])
    with pytest.raises(ModuleNotFoundError):                     # une bibliothèque que le guide ne connaît pas : l'erreur reste entière
        b.liens_reels()


def test_une_edition_installee_apres_le_depart_est_vue(monkeypatch, tmp_path):
    """SONDE lancé d'abord, l'édition installée ensuite : la demande d'après la voit, sans relancer."""
    b, la = LG.Briques.__new__(LG.Briques), []
    monkeypatch.setattr(LG, 'RACINE', str(tmp_path))
    monkeypatch.setattr(LG.portable, 'editions', lambda: la)
    monkeypatch.delenv('COSMOS_PORTABLE', raising=False)
    monkeypatch.setenv('LIENS_REELS_ESSAI', '')
    b._lr = b._G = b._lr_raison = None
    faux = types.ModuleType('liens_reels')
    faux.ouvrir = lambda: types.SimpleNamespace(dossier='ici')
    monkeypatch.setitem(sys.modules, 'liens_reels', faux)
    for _ in range(2):
        with pytest.raises(LG.BriqueAbsente, match='installer l.édition portable'):
            b.liens_reels()
    la.append('ici')
    assert b.liens_reels()[0] is faux and b.lr_donnees == 'edition'


def test_fiche_a_400_jetons_au_plus(sonde, monkeypatch):
    t = vrai_tiktoken()

    def telecharger(adresse):                                    # tiktoken ne l'appelle que si le vocabulaire n'est pas déjà sur la machine
        raise FileNotFoundError(adresse)
    monkeypatch.setattr(pytest.importorskip('tiktoken.load'), 'read_file', telecharger)
    try:
        compte = t.get_encoding('o200k_base')
    except FileNotFoundError:
        pytest.skip('vocabulaire o200k_base de tiktoken absent de cette machine : un essai ne le télécharge pas')
    assert 'title "exact title"' in LG.FICHE and len(compte.encode(LG.FICHE)) <= 400


# ================================================================ le moteur chargé au premier verbe qui en a besoin
def vraies_briques(mp, dossier):
    """Un service aux vraies Briques, sur une machine sans torch et sans données du moteur."""
    vraie = LG.Briques
    s = Sonde(mp, dossier)
    mp.setattr(LG, 'Briques', vraie)
    mp.setitem(sys.modules, 'torch', None)                       # « import torch » échoue
    return s


def test_les_liens_repondent_sans_torch_ni_moteur(monkeypatch, tmp_path):
    for nom in 'pyarrow', 'duckdb':                              # pour écrire et construire le petit corpus de cet essai
        pytest.importorskip(nom)
    import liens_reels as lr
    import test_liens_reels as tl
    tl.ecrire_corpus(tmp_path)
    tl.brancher(monkeypatch, tmp_path)
    lr.construire(1)
    vraie = lr.absents                                           # un corpus de vingt publications : ni taille minimale, ni autre champ
    monkeypatch.setattr(lr, 'absents', lambda x, **k: vraie(x, **{**k, 'taille_min': 1, 'loin': False}))
    s = vraies_briques(monkeypatch, tmp_path)
    ex = LG.Executeur()
    ex.b._lr, ex.b._G, ex.b.lr_donnees, ex.b._lr_dossier = lr, lr.Graphe(), 'complet', lr.SORTIE
    for demande, mot in (('kw "electricity price"', 'electricity price'), ('co "electricity price"', 'volatility'), ('lack "electricity price"', 'epidemic spread'),
                         ('link "electricity price" "volatility"', '3'), ('chain "electricity price" "epidemic spread"', 'volatility')):
        r = s.dire('@moi ' + demande, ex)
        assert mot in r and ' E ' not in r and 'missing brick' not in r, r
    assert not ex.b.charge and ex._plan is None
    e = [json.loads(x) for x in open(ex.journal.chemin, encoding='utf-8')]
    assert len(e) == 5 and all(x['appareil'] is None and 'erreur' not in x for x in e)
    for demande in ('find "electricity price"', 'state'):        # ce qui a besoin du moteur dit qu'il manque, et le service continue
        assert 'missing brick: engine' in s.dire('@moi ' + demande, ex)
    assert 'volatility' in s.dire('@moi co "electricity price"', ex)
    gc.collect()


def test_le_moteur_se_charge_une_fois(monkeypatch, tmp_path):
    """Huit demandes à la fois : un seul chargement ; un échec n'est pas gardé, la demande suivante réessaie."""
    import moteur
    faits = []
    monkeypatch.setitem(sys.modules, 'torch', FauxTorch)         # le moteur est faux aussi : torch n'est pas à installer pour cet essai

    class Moteur(FauxMoteur):
        def __init__(self, service, processeur):
            faits.append((service, processeur))
            if len(faits) == 1:
                raise SystemExit('pas de réduction')
            time.sleep(0.05)
            super().__init__()
            self.dev, self.red = 'cpu', type('R', (), {'D': D})
    monkeypatch.setattr(moteur, 'Moteur', Moteur)
    b = LG.Briques(processeur=True)
    assert not b.charge and not faits and b.dossier == moteur.MOTEUR
    with pytest.raises(LG.BriqueAbsente, match='pas de réduction'):
        b.dev
    lus = []
    fils = [threading.Thread(target=lambda: lus.append((b.dev, b.D, b.themes is b.m.themes, b.couches[0], b.preuve))) for _ in range(8)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert lus == [('cpu', D, True, 'oa', ['oa'])] * 8 and faits == [(True, True)] * 2 and b.charge
    with pytest.raises(AttributeError):
        b.nom_inconnu


@pytest.mark.parametrize('present', [True, False])
def test_le_service_charge_avant_la_premiere_demande(monkeypatch, tmp_path, capsys, present):
    vus = []

    class Serveur:
        server_address = ('127.0.0.1', 1)

        def __init__(self, *a):
            pass

        def serve_forever(self):
            vus.append(executeurs[0]._plan is not None)
    executeurs, vrai = [], LG.Executeur
    if present:
        Sonde(monkeypatch, tmp_path)
    else:
        vraies_briques(monkeypatch, tmp_path)
    monkeypatch.setattr(http.server, 'ThreadingHTTPServer', Serveur)
    monkeypatch.setattr(LG, 'Executeur', lambda **k: executeurs.append(vrai(**k)) or executeurs[0])
    LG.servir(1, True, False)
    assert vus == [present] and ('sans moteur' in capsys.readouterr().err) != present


def test_le_service_ne_passe_pas_par_un_mandataire(monkeypatch):
    """La demande au service de cette machine va droit à lui : un mandataire réglé sur la machine la lirait, ou ne saurait pas la porter."""
    recus = {'service': 0, 'mandataire': 0}

    def serveur(qui):
        class Reponse(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                recus[qui] += 1
                self.rfile.read(int(self.headers['Content-Length']))
                corps = b'{"de": "%s"}' % qui.encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def log_message(self, *a):
                pass
        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Reponse)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        return s
    service, mandataire = serveur('service'), serveur('mandataire')
    for nom in 'NO_PROXY', 'no_proxy':
        monkeypatch.delenv(nom, raising=False)
    for nom in 'HTTP_PROXY', 'http_proxy', 'ALL_PROXY', 'all_proxy':
        monkeypatch.setenv(nom, 'http://127.0.0.1:%d' % mandataire.server_port)
    try:
        assert LG.demander_service('1', service.server_port) == '{"de": "service"}'
    finally:
        for s in service, mandataire:
            s.shutdown()
            s.server_close()
    assert recus == {'service': 1, 'mandataire': 0}

# -*- coding: utf-8 -*-
"""Tests de liens_reels.py sur un mini-corpus fabriqué : construction complète, puis réponses exactes des requêtes.

Tout est écrit dans tmp_path (constantes de chemin remplacées, dossier courant déplacé). Les processus de calcul sont
remplacés par une boucle dans le processus du test : un processus neuf relirait les vraies constantes du module.
Deux contrôles : des valeurs écrites à la main, et un recompte indépendant de tout le graphe en Python simple.
"""
import collections
import gc
import inspect
import json
import math
import os
import shutil

import numpy as np
import pytest

import liens_reels as lr                       # ces imports ne touchent plus à rien : ni dossier courant, ni disque
try:
    import predicteur as P
except ImportError:                             # cosmos/predicteur.py n'est pas dans ce dépôt
    P = None

THEMES = [['T11', {'nom': 'Machine Learning', 'sous_champ': 'Artificial Intelligence', 'champ': 'Computer Science', 'domaine': 'Physical Sciences'}],
          ['T22', {'nom': 'Electricity Markets', 'sous_champ': 'Energy Engineering', 'champ': 'Energy', 'domaine': 'Physical Sciences'}],
          ['T33', {'nom': 'Finance', 'sous_champ': 'Finance', 'champ': 'Economics, Econometrics and Finance', 'domaine': 'Social Sciences'}],
          ['T44', {'nom': 'Marine Ecology', 'sous_champ': 'Ecology', 'champ': 'Environmental Science', 'domaine': 'Life Sciences'}],
          ['T55', {'nom': 'Silent Topic', 'sous_champ': 'Ecology', 'champ': 'Environmental Science', 'domaine': 'Life Sciences'}]]

X, B1, B2, B3 = 'Electricity Price', 'volatility', 'jump process', 'regime switching'
C0, C1, C2 = 'epidemic spread', 'queue length', 'hedging'         # avec X : aucune, une seule, deux publications
# (numéro, fichier 0 à 2, année, citations reçues, thèmes, mots-clés) ; fichier 2 = frais.parquet
PUBLICATIONS = [
    (101, 0, 2001, 50, ['T22', 'T33'], [X, B1]),
    (102, 0, 2010, 9, ['T22'], ['electricity  price ', 'Volatility', 'VOLATILITY']),         # casse, espaces, mot répété
    (103, 1, 2019, 9, ['T22', 'T11'], [X, B1]),
    (104, 0, 2012, 3, ['T22'], [X, B2]),
    (105, 0, 2013, 0, ['T22'], [X, B2]),
    (106, 1, 2020, 0, ['T33'], [X, B2]),
    (107, 0, 2014, 1, ['T22'], [X, B3]),
    (108, 1, None, 1, ['T22'], [X, B3]),                                                    # année inconnue
    (109, 0, 2003, 7, ['T44'], [C0, B1]),
    (110, 0, 2004, 7, ['T44'], [C0, B1]),
    (111, 1, 2005, 7, ['T44'], [C0, B1]),
    (112, 0, 2006, 0, ['T44'], [C0, B2]),
    (113, 0, 2007, 0, ['T44'], [C0, B2]),
    (114, 1, 2008, 0, ['T44'], [C0, B3]),
    (115, 2, 2026, 0, ['T44'], [C0, B3]),
    (116, 0, 2009, 0, ['T11'], [C1, B1]),
    (117, 0, 2010, 0, ['T11'], [C1, B1]),
    (118, 0, 2011, 0, ['T11'], [C1, B2]),
    (119, 0, 2012, 0, ['T11'], [C1, B2]),
    (120, 1, 2013, 4, ['T11'], [X, C1]),                                                    # lien porté par une seule publication
    (121, 0, 2015, 0, ['T33'], [X, C2]),
    (122, 1, 2016, 0, ['T33'], [X, C2]),
    (123, 0, 2002, 0, ['T33'], [C2, B1]),
    (124, 0, 2003, 0, ['T33'], [C2, B1]),
    (125, 0, 1850, 0, ['T33'], ['finance', "Parkinson's Disease"]),                          # avant 1901 ; homonyme du thème T33
    (126, 0, 2027, 0, ['T44'], ["parkinson's disease", 'économie']),                         # année future : inconnue
    (127, 0, 2000, 0, ['T44', 'T99999'], ['Économie', '']),                                  # thème inconnu, mot vide
    (128, 0, 2000, 0, None, None),
    (129, 0, 2000, 0, ['T44'], []),
    (130, 0, 2000, 0, ['T44'], ['plancton', 'krill']),
    (131, 0, 2001, 0, ['T44'], ['plancton', 'krill']),
    (132, 1, 2002, 0, ['T44'], ['plancton', 'krill']),
] + [(200 + i, i % 2, 1990 + i, 0, ['T44'], ['divers']) for i in range(20)]
CITATIONS = {101: [109, 116, 101, 999], 103: [101, 102, 109], 106: [109], 109: [101], 116: [101, 104], 120: [109], 130: [131, 132], 999: [101]}
"""Le numéro 999 n'est pas gardé ; 101 se cite lui-même : ces citations sont écartées."""


def normaliser(m):
    return ' '.join(m.split()).lower()


def en_place(fonction, taches, rappel, init=None, initargs=(), fils=None):
    lr.ETAT.clear()
    gc.collect()
    if init:
        init(*initargs)
    for t in taches:
        rappel(fonction(t))
    lr.ETAT.clear()
    gc.collect()


def ecrire_corpus(base):
    import pyarrow as pa
    import pyarrow.parquet as pq
    works, cit = base / 'brut' / 'openalex' / 'works', base / 'brut' / 'openalex' / 'citations'
    cache = base / 'brut' / '_cosmos'
    for d in (works, cit, cache):
        d.mkdir(parents=True)
    lignes = [list(p) for p in PUBLICATIONS]
    lignes.append([102, 1, 2010, 9, ['T22'], ['electricity price', 'volatility']])            # même numéro dans deux fichiers
    lignes.append([112, 0, 2006, 0, ['T44'], [C0, B2]])                                       # même numéro deux fois dans un fichier
    lignes.append([999, 0, 2006, 0, ['T22'], [X, C0]])                                        # doublon écarté : relierait X et C0
    chemins = [works / 'a.parquet', works / 'b.parquet', cache / 'frais.parquet']
    for k, f in enumerate(chemins):
        l = [x for x in lignes if x[1] == k]
        pq.write_table(pa.table({'id': pa.array(['W%d' % x[0] for x in l]), 'titre': pa.array(['Titre %d' % x[0] for x in l]),
                                 'annee': pa.array([x[2] for x in l], pa.int32()), 'cites': pa.array([x[3] for x in l], pa.int32()),
                                 'sujet': pa.array([x[4][0] if x[4] else None for x in l], pa.string()),
                                 'sujets': pa.array([x[4] for x in l], pa.list_(pa.string())),
                                 'mots': pa.array([x[5] for x in l], pa.list_(pa.string()))}), f)
        c = [(x[0], sorted(CITATIONS[x[0]])) for x in l if x[0] in CITATIONS]
        if c:
            pq.write_table(pa.table({'id': pa.array([i for i, _ in c], pa.int64()), 'citees': pa.array([v for _, v in c], pa.list_(pa.int64()))}),
                           cit / f.name)
    np.save(cache / 'gardes_ids.npy', np.array(sorted(p[0] for p in PUBLICATIONS), dtype=np.int64))


def brancher(mp, base):
    """Fait travailler le module dans « base » ; petits morceaux partout, pour passer par toutes les coupures."""
    cache = str(base / 'brut' / '_cosmos')
    s = os.path.join(cache, 'liens_reels')
    for nom, v in {'CACHE': cache, 'SORTIE': s, 'TRAVAIL': os.path.join(s, 'travail'), 'GRAPHE': os.path.join(s, 'graphe'),
                   'JOURNAL': os.path.join(s, 'liens_reels.log'), 'GARDES': os.path.join(cache, 'gardes_ids.npy'),
                   'FRAIS': os.path.join(cache, 'frais.parquet'), 'CIT': os.path.join(s, 'citations'), 'ESSAI': 0, 'FILS': 2,
                   'MEMOIRE_DUCK': '300MB', 'TRANCHES': 3, 'BUDGET': 30, 'PLACES_PAR_BLOC': 30, 'bassin': en_place,
                   'remplacer': os.replace,
                   'RACINE': str(base),                           # d'où partent les publications (fichiers_sources)
                   'SOURCES_CIT': os.path.join(str(base), 'brut', 'openalex', 'citations')}.items():
        mp.setattr(lr, nom, v)
    # Pas de mp.chdir(base) : le module ne lit plus rien par chemin relatif, et ces essais le prouvent en tournant
    # depuis le dossier où pytest a été lancé. Si un chemin relatif revenait, ils échoueraient ici.
    os.makedirs(lr.TRAVAIL, exist_ok=True)
    os.makedirs(lr.GRAPHE, exist_ok=True)
    if not os.path.exists(os.path.join(s, 'themes.json')):
        lr.ecrire_json(os.path.join(s, 'themes.json'), THEMES)


@pytest.fixture(scope='module')
def monde(tmp_path_factory):
    base = tmp_path_factory.mktemp('liens')
    ecrire_corpus(base)
    with pytest.MonkeyPatch.context() as mp:
        brancher(mp, base)
        lr.construire(1)
        lr.citations_construire()
        yield lr.Graphe()
        gc.collect()


# ---------------------------------------------------------------- recompte indépendant, en Python simple
def code(a):
    return 127 if a is None or a <= 0 or a > 2026 else max(a, 1900) - 1900


NOMS = [t[0] for t in THEMES] + sorted({normaliser(m) for p in PUBLICATIONS for m in p[5] or []} - {''})
NUMERO = {n: i for i, n in enumerate(NOMS)}
NOEUDS = {p[0]: {NUMERO[t] for t in p[4] or [] if t in NUMERO} | {NUMERO[normaliser(m)] for m in p[5] or [] if normaliser(m)} for p in PUBLICATIONS}
ANNEE = {p[0]: code(p[2]) for p in PUBLICATIONS}
N = len(PUBLICATIONS)
EFFECTIF = collections.Counter(x for s in NOEUDS.values() for x in s)
LIENS = collections.defaultdict(list)                                # (a, b) → codes d'année des publications communes
for _w, _s in NOEUDS.items():
    for _a in _s:
        for _b in _s:
            if _a != _b:
                LIENS[_a, _b].append(ANNEE[_w])


def sans_lecture(r):
    return json.loads(json.dumps({k: v for k, v in r.items() if k != 'lecture'}, default=lambda o: o.item()))


def court(liste, *cles):
    return [tuple(d[c] for c in cles) for d in liste]


# ---------------------------------------------------------------- construction
def test_publications_comptees_une_fois(monde):
    info = lr.lire_json(os.path.join(lr.SORTIE, 'fichiers.json'))
    assert (N, monde.N, info['bases'][-1], info['orphelines'], info['lues'], info['presentes_plusieurs_fois']) == (52, 52.0, 52, 0, 55, 1)
    assert info['places'] == [32, 19, 1]                             # 102, présente dans deux fichiers, compte dans le dernier
    gardes = np.load(lr.GARDES)[np.load(os.path.join(lr.SORTIE, 'places_gidx.npy'))]
    assert sorted(gardes.tolist()) == sorted(NOEUDS)
    assert [ANNEE[w] for w in gardes.tolist()] == np.load(os.path.join(lr.SORTIE, 'places_annee.npy')).tolist()


def test_noeuds_et_effectifs(monde):
    import pyarrow.parquet as pq
    t = pq.read_table(os.path.join(lr.SORTIE, 'noeuds.parquet')).to_pylist()
    assert [x['nom'] for x in t[:5]] == ['Machine Learning', 'Electricity Markets', 'Finance', 'Marine Ecology', 'Silent Topic']
    assert [x['nom'] for x in t[5:]] == ['divers', 'electricity price', 'epidemic spread', 'finance', 'hedging', 'jump process', 'krill',
                                         "parkinson's disease", 'plancton', 'queue length', 'regime switching', 'volatility', 'économie']
    assert [x['cle'] for x in t[4:7]] == ['T55', 'K0', 'K1']
    assert [x['n'] for x in t] == [EFFECTIF[i] for i in range(len(NOMS))]
    x = t[NUMERO['electricity price']]
    assert {c: x[c] for c in ('n', 'an1', 'n2015', 'n2018', 'n2021', 'deg', 'champ', 'theme_dominant')} == {
        'n': 11, 'an1': 2001, 'n2015': 7, 'n2018': 8, 'n2021': 10, 'deg': 7, 'champ': 'Energy', 'theme_dominant': 'T22'}
    for i, x in enumerate(t):
        for Y in lr.COUPURES:
            assert x['n%d' % Y] == sum(i in s and ANNEE[w] <= Y - 1900 for w, s in NOEUDS.items())
    par_an = collections.Counter((i, ANNEE[w]) for w, s in NOEUDS.items() for i in s)
    na = pq.read_table(os.path.join(lr.SORTIE, 'noeuds_annees.parquet')).to_pylist()
    assert {(x['noeud'], x['annee']): x['n'] for x in na} == {(i, 0 if a == 127 else a + 1900): n for (i, a), n in par_an.items()}


def test_graphe_entier_contre_recompte(monde):
    """Chaque lien n ≥ 2, dans les deux sens : compte, première année, comptes figés, squelettes et leur ordre."""
    G = monde
    for a in range(len(NOMS)):
        i, j = G.ligne(a)
        attendu = {b: LIENS[a, b] for b in range(len(NOMS)) if len(LIENS.get((a, b), ())) >= 2}
        assert G.voisin[i:j].tolist() == sorted(attendu)
        assert G.n[i:j].tolist() == [len(attendu[b]) for b in sorted(attendu)]
        assert G.an1[i:j].tolist() == [min(attendu[b]) for b in sorted(attendu)]
        for Y in (None,) + lr.COUPURES:
            dans = {b: sum(y <= (127 if Y is None else Y - 1900) for y in l) for b, l in attendu.items()}
            eff = [sum(x in s and (Y is None or ANNEE[w] <= Y - 1900) for w, s in NOEUDS.items()) for x in range(len(NOMS))]
            NY = sum(Y is None or y <= Y - 1900 for y in ANNEE.values())
            g = {b: n * math.log(n * NY / (eff[a] * eff[b])) for b, n in dans.items() if n >= 2}      # G = n·ln(n/attendu)
            assert int((G.deg if Y is None else G.degY[Y])[a]) == len(g)
            sq = [int(x) for x in G.sq['tout' if Y is None else Y][a] if x != lr.VIDE]
            assert sorted(sq) == sorted(b for b, v in g.items() if v > 1e-12)
            assert [round(g[b], 9) for b in sq] == sorted((round(g[b], 9) for b in sq), reverse=True)


def test_paires_de_themes_par_annee(monde):
    import pyarrow.parquet as pq
    t = pq.read_table(os.path.join(lr.SORTIE, 'themes_paires_annees.parquet')).to_pylist()
    attendu = collections.Counter((a, b, 0 if y == 127 else y + 1900) for (a, b), l in LIENS.items() if a < b < 5 for y in l)
    assert {(x['a'], x['b'], x['annee']): x['n'] for x in t} == dict(attendu) == {(1, 2, 2001): 1, (0, 1, 2019): 1}


def test_squelette_coupe_aux_k_plus_forts(monkeypatch):
    monkeypatch.setattr(lr, 'K_SQ', 2)
    r = np.array([0, 0, 0, 1, 1, 1])
    cle, valide = np.array([1., 3., 2., 9., 5., 7.]), np.array([True, True, True, False, True, True])
    sel, lignes, rang = lr._top_k(r, cle, valide, 2)
    assert (sel.tolist(), lignes.tolist(), rang.tolist()) == ([1, 2, 5, 4], [0, 0, 1, 1], [0, 1, 0, 1])


def test_code_annee():
    assert lr.code_annee([0, 1850, 1900, 1901, 2015, 2026, 2027, -5]).tolist() == [127, 0, 0, 1, 115, 126, 127, 127]


# ---------------------------------------------------------------- lien
def test_lien_toutes_les_paires(monde):
    for a in range(len(NOMS)):
        for b in range(a + 1, len(NOMS)):
            l = LIENS.get((a, b), [])
            commun = np.intersect1d(monde.places(a), monde.places(b), assume_unique=True)
            assert len(commun) == len(l)


def test_lien_exact(monde):
    r = sans_lecture(lr.lien(X, B1, G=monde))
    assert r['a'] == {'cle': 'K1', 'nom': 'electricity price', 'n': 11, 'type': 'mot', 'champ': 'Energy', 'sous_champ': 'Energy Engineering',
                      'domaine': 'Physical Sciences', 'liens': 7}
    assert {k: r[k] for k in ('n', 'premiere_annee', 'premiere_annee_apres_1900', 'attendu_au_hasard', 'rapport_au_hasard', 'par_annee', 'jusqua')} == {
        'n': 3, 'premiere_annee': 2001, 'premiere_annee_apres_1900': 2001, 'attendu_au_hasard': 2.115, 'rapport_au_hasard': 1.418,
        'par_annee': {'2001': 1, '2010': 1, '2019': 1}, 'jusqua': {'2015': 2, '2018': 2, '2021': 3}}
    assert r['exemples'] == [{'id': 'W101', 'annee': 2001, 'cites': 50, 'titre': 'Titre 101'}, {'id': 'W102', 'annee': 2010, 'cites': 9, 'titre': 'Titre 102'},
                             {'id': 'W103', 'annee': 2019, 'cites': 9, 'titre': 'Titre 103'}]      # 9 citations chacune : le plus petit W


def test_lien_absent_et_lien_unique(monde):
    r = sans_lecture(lr.lien(X, C0, G=monde))                        # seul W999, doublon écarté, porte les deux
    assert (r['n'], r['premiere_annee'], r['rapport_au_hasard'], r['par_annee'], r['exemples']) == (0, None, 0.0, {}, [])
    r = sans_lecture(lr.lien(X, C1, G=monde))
    assert (r['n'], r['premiere_annee'], r['par_annee'], [e['id'] for e in r['exemples']]) == (1, 2013, {'2013': 1}, ['W120'])
    r = sans_lecture(lr.lien('krill', 'T55', G=monde))               # thème sans aucune publication
    assert (r['n'], r['attendu_au_hasard'], r['rapport_au_hasard']) == (0, 0.0, None)


def test_lien_annee_inconnue_et_avant_1901(monde):
    r = sans_lecture(lr.lien(X, B3, G=monde))
    assert (r['n'], r['premiere_annee'], r['par_annee'], r['jusqua']['2021']) == (2, 2014, {'2014': 1}, 1)      # W108 sans année : dans n seulement
    assert r['exemples'][1] == {'id': 'W108', 'annee': None, 'cites': 1, 'titre': 'Titre 108'}
    r = sans_lecture(lr.lien("PARKINSON'S   disease", 'T33', G=monde))
    assert (r['n'], r['premiere_annee'], r['premiere_annee_apres_1900'], r['par_annee']) == (1, '≤1900', None, {'≤1900': 1})
    r = sans_lecture(lr.lien('ÉCONOMIE', 'T44', G=monde))            # W126 datée de 2027 : année tenue pour inconnue
    assert (r['n'], r['par_annee']) == (2, {'2000': 1})


# ---------------------------------------------------------------- voisins
def test_voisins(monde):
    r = sans_lecture(lr.voisins(X, G=monde))
    assert (r['liens_total'], r['liens_retenus']) == (7, 4)
    assert court(r['par_force'], 'cle', 'n_lien', 'premiere_annee', 'rapport_au_hasard', 'G') == [
        ('T22', 7, 2001, 4.73, 10.9), ('T33', 4, 2001, 2.7, 4.0), ('K5', 3, 2012, 2.03, 2.1), ('K11', 3, 2001, 1.42, 1.0)]
    r = sans_lecture(lr.voisins(X, k=10 ** 9, type_='mot', n_min=2, G=monde))
    assert court(r['par_force'], 'nom', 'n_lien') == [('jump process', 3), ('hedging', 2), ('regime switching', 2), ('volatility', 3)]
    assert court(r['par_compte'], 'nom', 'n_lien') == [('jump process', 3), ('volatility', 3), ('hedging', 2), ('regime switching', 2)]
    r = sans_lecture(lr.voisins(X, k=1, type_='theme', G=monde))
    assert court(r['par_force'], 'cle') == [('T22',)] and r['liens_retenus'] == 2
    r = sans_lecture(lr.voisins('T55', G=monde))
    assert (r['liens_total'], r['par_force']) == (0, [])


# ---------------------------------------------------------------- absents
def test_absents(monde):
    r = sans_lecture(lr.absents(X, taille_min=2, max_liens=1, G=monde))
    assert (r['candidats_examines'], r['candidats_filtres'], r['score'], r['fige_a']) == (2, 2, 'aa', None)
    aa = 1 / math.log(8) + 1 / math.log(6) + 1 / math.log(4)          # liens de volatility 8, jump process 6, regime switching 4
    assert {n: int(monde.deg[NUMERO[n]]) for n in (B1, B2, B3)} == {B1: 8, B2: 6, B3: 4}
    d = r['resultats'][0]
    assert (d['nom'], d['score'], d['intermediaires_nb'], d['attendu_au_hasard'], d['n_avec_x']) == (C0, round(aa, 5), 3, 1.481, 0)
    assert court(d['intermediaires'], 'nom', 'n_avec_x', 'n_avec_candidat') == [(B1, 3, 3), (B2, 3, 2), (B3, 2, 2)]
    assert court(r['resultats'], 'nom') == [(C0,), (C1,)]             # C2 (deux publications avec X) n'est pas un absent
    r = lr.absents(X, taille_min=2, score='ra', G=monde)
    assert r['resultats'][0]['score'] == round(1 / 8 + 1 / 6 + 1 / 4, 5)
    assert [d['score'] for d in lr.absents(X, taille_min=2, max_liens=1, score='cn', G=monde)['resultats']] == [3.0, 3.0]


def test_absents_par_defaut_absences_vraies(monde):
    """Par défaut (21/12/2026) : comptes exacts, seules les absences vraies (0 publication commune) sont rendues."""
    r = sans_lecture(lr.absents(X, taille_min=2, G=monde))
    assert (court(r['resultats'], 'nom', 'n_avec_x'), r['comptes'], r['max_liens']) == ([(C0, 0)], 'exacts', 0)
    r = sans_lecture(lr.absents(X, taille_min=2, absence_graphe=True, G=monde))          # ancien comportement
    assert (court(r['resultats'], 'nom', 'n_avec_x'), r['comptes']) == ([(C0, 0), (C1, 0)], 'graphe')
    r = sans_lecture(lr.absents(X, taille_min=2, fige=2015, G=monde))
    assert court(r['resultats'], 'nom', 'n_avec_x', 'n_avec_x_apres', 'n_avec_x_fin_2026') == [(C0, 0, 0, 0)]


def test_fige_sans_compte_exact_ne_met_pas_de_texte_dans_un_nombre(monde):
    """--fige avec --absence-graphe : « ce qu'il est advenu depuis » est lu dans le graphe, qui ne garde que n >= 2. Ce
    qu'on ignore s'écrit null, avec sa borne haute à côté ; jamais « 0 ou 1 » dans un champ de nombre, car une chaîne est
    vraie pour « if n », s'additionne au lieu d'échouer, et un rapport la recopierait comme un compte."""
    r = sans_lecture(lr.absents(X, taille_min=2, fige=2015, absence_graphe=True, G=monde))
    d = {x['nom']: (x['n_avec_x_fin_2026'], x.get('n_avec_x_fin_2026_borne_haute')) for x in r['resultats']}
    assert d == {C0: (None, 1), C1: (None, 1), C2: (2, 2)}            # C2 : deux publications communes, le graphe les voit
    assert all(type(x[c]) in (int, type(None)) for x in r['resultats'] for c in ('n_avec_x', 'n_avec_x_fin_2026'))
    assert 'n_avec_x_fin_2026' in lr.absents(X, taille_min=2, fige=2015, absence_graphe=True, G=monde)['lecture']
    json.dumps(r)


# ---------------------------------------------------------------- carte réduite : un PC qui n'a qu'une partie des tables
NOTIONS = ('noeuds.parquet', 'noeuds_comptes.npz', 'themes.json', 'vocabulaire.json', 'vocabulaire.parquet', 'mots.parquet', 'graphe/ptr.npy',
           'graphe/voisin.npy', 'graphe/n.npy', 'graphe/an1.npy', 'graphe/deg.npy', 'graphe/theme_dominant.npy', 'graphe/sq_tout.npy', 'graphe/sq_tout_n.npy')
PORTEURS = ('post.npy', 'post_ptr.npy', 'places_annee.npy', 'places_cites.npy', 'places_gidx.npy', 'proprio.npy', 'fichiers.json', 'gardes_ids.npy')


def reduire(mp, base, tables):
    """Copie ces tables, et rien d'autre, dans un dossier vide, et y branche le module (les fichiers d'origine n'y sont pas)."""
    plein, garde, racine = lr.SORTIE, lr.GARDES, lr.RACINE
    brancher(mp, base)
    for f in tables:
        shutil.copy2(*((garde, lr.GARDES) if f == 'gardes_ids.npy' else (os.path.join(plein, f), os.path.join(lr.SORTIE, f))))
    # fichiers.json garde les chemins ENTIERS de la machine qui a construit la carte. Sur une carte réduite les
    # publications d'origine ne sont pas là : on refait pointer ces chemins sous le dossier vide, sinon ils
    # résoudraient vers la carte complète, qui est sur le même disque pendant l'essai.
    fj = os.path.join(lr.SORTIE, 'fichiers.json')
    if os.path.exists(fj):
        info = lr.lire_json(fj)
        avant, apres = racine.replace('\\', '/'), str(base).replace('\\', '/')
        info['fichiers'] = [x.replace('\\', '/').replace(avant, apres) for x in info['fichiers']]
        lr.ecrire_json(fj, info)
    return lr.Graphe()


def test_carte_reduite_notions_seules(monde, tmp_path):
    plein = sans_lecture(lr.absents(X, taille_min=2, absence_graphe=True, G=monde))
    ch, vo = lr.chaine(X, C0, n_min=2, G=monde), sans_lecture(lr.voisins(X, G=monde))
    with pytest.MonkeyPatch.context() as mp:
        G = reduire(mp, tmp_path, NOTIONS)
        r = lr.absents(X, taille_min=2, G=G)
        assert '0 ou 1 publication commune' in r['lecture'] and 'Ancien comportement' not in r['lecture']
        r = sans_lecture(r)
        assert '0 ou 1 publication commune' in r.pop('avertissement') and r['comptes'] == 'graphe'
        assert court(r['resultats'], 'nom', 'n_avec_x', 'n_avec_x_borne_haute') == [(C0, None, 1), (C1, None, 1)]
        for d in r['resultats']:                                                                # à part ce champ : comme le graphe complet
            d.pop('n_avec_x_borne_haute')
            d['n_avec_x'] = 0
        assert r == plein
        r = lr.chaine(X, C0, n_min=2, G=G)
        assert r['maillons'] == ch['maillons'] and (r['n_direct'], r['n_direct_borne_haute']) == (None, 1)
        assert sans_lecture(lr.voisins(X, G=G)) == vo
        r = lr.lien(X, B3, G=G)
        assert (r['n'], r['n_borne_haute'], r['premiere_annee'], r['exemples']) == (2, 2, 2014, [])
        assert court(lr.absents(X, taille_min=2, loin=True, G=G)['resultats'], 'nom') == court(lr.absents(X, taille_min=2, G=G)['resultats'], 'nom')
        with pytest.raises(SystemExit, match='graphe/sq_2015.npy'):                              # table absente : nommée
            lr.absents(X, taille_min=2, fige=2015, G=G)
        with pytest.raises(SystemExit, match='liens_reels/post.npy'):
            G.places(5)
        del G
        gc.collect()


def test_carte_reduite_un_trou_n_est_jamais_vrai(monde, tmp_path):
    """« if r['n'] » est la façon courante de demander « y a-t-il un lien ? » : ce qu'on ne sait pas ne doit ni valoir vrai, ni entrer dans un calcul."""
    with pytest.MonkeyPatch.context() as mp:
        G = reduire(mp, tmp_path, NOTIONS)
        inconnus = [lr.lien(X, C0, G=G)['n'], lr.lien(X, C1, G=G)['n'], lr.chaine(X, C0, n_min=2, G=G)['n_direct']]
        inconnus += [d['n_avec_x'] for d in lr.absents(X, taille_min=2, G=G)['resultats']]
        for n in inconnus:
            assert n is None and not n
            with pytest.raises(TypeError):
                n + 1
        json.dumps(lr.lien(X, C0, G=G))
        del G
        gc.collect()


def test_carte_reduite_avec_les_publications(monde, tmp_path):
    exact = {m: sans_lecture(lr.absents(X, taille_min=2, max_liens=m, G=monde)) for m in (None, 0, 1)}
    loin = lr.absents(X, taille_min=2, loin=True, G=monde)['resultats']
    liens = {y: sans_lecture(lr.lien(X, y, G=monde)) for y in (C0, C1, C2, B3)}
    direct = lr.chaine(X, C1, n_min=2, G=monde)['n_direct']
    with pytest.MonkeyPatch.context() as mp:
        G = reduire(mp, tmp_path, NOTIONS + PORTEURS)
        for m, attendu in exact.items():
            r = sans_lecture(lr.absents(X, taille_min=2, max_liens=m, G=G))
            assert (r['resultats'], r['comptes'], r['max_liens']) == (attendu['resultats'], 'exacts', attendu['max_liens'])
            assert 'avertissement' not in r
            assert (r['candidats_filtres'], r['candidats_avant_compte_exact'], r['candidats_comptes_exactement']) == (attendu['candidats_filtres'], 2, 2)
        assert court(lr.absents(X, taille_min=2, max_liens=1, G=G)['resultats'], 'nom', 'n_avec_x') == [(C0, 0), (C1, 1)]
        assert lr.absents(X, taille_min=2, loin=True, G=G)['resultats'] == loin
        for y, attendu in liens.items():
            r = sans_lecture(lr.lien(X, y, G=G))
            assert ('titres indisponibles' in r.pop('avertissement', '')) == bool(attendu['n'])  # sans les fichiers d'origine : le numéro seul, et c'est dit
            assert all(e.pop('titre') is None for e in r['exemples'])
            for e in attendu['exemples']:
                e.pop('titre')
            assert r == attendu
        assert lr.chaine(X, C1, n_min=2, G=G)['n_direct'] == direct == 1
        assert lr.absents(X, taille_min=2, k=0, G=G)['resultats'] == []
        del G
        gc.collect()


def test_carte_reduite_balayage_par_paquets_et_borne(monde, tmp_path):
    """Aucun candidat ne passe : tout est compté, une fois chacun ; au-delà de la borne, la réponse dit qu'elle s'arrête."""
    with pytest.MonkeyPatch.context() as mp:
        G = reduire(mp, tmp_path, NOTIONS + PORTEURS)
        appels = []
        mp.setattr(lr, '_communes', lambda G, X, Cs, Y=None, PX=None: appels.append(len(Cs)) or np.full(len(Cs), 5))
        r = lr.absents(X, taille_min=2, G=G)
        assert (r['resultats'], r['candidats_filtres'], r['candidats_comptes_exactement'], appels) == ([], 0, 2, [2]) and 'avertissement' not in r
        mp.setattr(lr, 'BALAYAGE', 1)
        r = lr.absents(X, taille_min=2, G=G)
        assert (r['candidats_filtres'], r['candidats_comptes_exactement'], appels) == (None, 1, [2, 1])
        assert 'arrêté après 1 candidats sur 2' in r['avertissement']
        del G
        gc.collect()


@pytest.mark.parametrize('manque', PORTEURS)
def test_carte_a_moitie_recopiee(monde, tmp_path, manque):
    """Il manque une des tables de publications : réponse du graphe, et l'avertissement nomme la table ; jamais une erreur brute."""
    with pytest.MonkeyPatch.context() as mp:
        G = reduire(mp, tmp_path, NOTIONS + tuple(x for x in PORTEURS if x != manque))
        for r in (lr.absents(X, taille_min=2, G=G), lr.lien(X, C1, G=G), lr.chaine(X, C1, n_min=2, G=G)):
            assert 'il manque : ' + manque in r['avertissement'] and not r.get('n') and not r.get('n_direct')
        assert lr.lien(X, B3, G=G)['n'] == 2
        del G
        gc.collect()


def test_carte_complete_nouveau_chemin_inerte(monde, monkeypatch):
    """travail/tranches.json présent : comptes par les tranches ; rien de la carte réduite ne s'exécute ni ne paraît dans la réponse."""
    def interdit(*a, **k):
        raise AssertionError('chemin de la carte réduite pris sur une carte complète')
    attendu = [(m, [(NOMS[c], n) for c, n in recompte(m or 0)]) for m in (None, 0, 1)]
    monkeypatch.setattr(lr, '_communes', interdit)
    monkeypatch.setattr(lr.Graphe, 'publications', interdit)
    for m, l in attendu:
        r = lr.absents(X, taille_min=2, max_liens=m, G=monde)
        assert court(r['resultats'], 'nom', 'n_avec_x') == l and r['comptes'] == 'exacts' and 'avertissement' not in r
        assert not {'candidats_avant_compte_exact', 'candidats_comptes_exactement'} & set(r) and r['candidats_filtres'] == len(l)
    r = lr.absents(X, taille_min=2, absence_graphe=True, G=monde)
    assert court(r['resultats'], 'nom', 'n_avec_x') == [(C0, 0), (C1, 0)] and 'Ancien comportement' in r['lecture'] and 'avertissement' not in r


def recompte(max_liens):
    """Absents de X recomptés à la main sur les publications (C0 avant C1 : même score, plus d'intermédiaires rares)."""
    x = NUMERO[normaliser(X)]
    return [(c, len(LIENS[x, c])) for c in (NUMERO[C0], NUMERO[C1]) if len(LIENS[x, c]) <= max_liens]


def test_les_deux_comptes_exacts_sont_egaux(monde):
    """Tranches (_voisinage_exact) et publications croisées (_communes) : même compte pour TOUS les couples, publications sans année comprises."""
    sans_annee = 0
    for x in range(monde.NN):
        v = lr._voisinage_exact(monde, x)['total']
        c = lr._communes(monde, x, range(monde.NN))
        c[x] = v[x]
        assert v.tolist() == c.tolist()
        sans_annee += sum(127 in LIENS[x, y] for y in range(monde.NN))
    assert sans_annee > 0                                                                        # le cas est bien dans le corpus


def test_graphe_n_ouvre_une_table_qu_a_sa_premiere_lecture(monde):
    G = lr.Graphe()
    assert not set(G.TABLES) & set(vars(G)) and not G.sq and not G.c
    lr.absents(X, taille_min=2, absence_graphe=True, G=G)
    assert 'voisin' in vars(G) and 'post' not in vars(G) and list(G.sq) == ['tout'] and not G.c
    assert not hasattr(G, 'inconnue')


def test_absents_filtres(monde):
    noms = lambda **k: [d['nom'] for d in lr.absents(X, G=monde, **dict({'taille_min': 2, 'max_liens': 1}, **k))['resultats']]
    assert noms(taille_min=7) == [C0] and noms(taille_min=8) == [] and noms(taille_max=5) == [C1]
    assert noms(champ='environmental science') == [C0] and noms(domaine='Physical Sciences') == [C1]
    assert noms(loin=True) == [C0, C1] and noms(k=1) == [C0] and noms(attendu_min=1.2) == [C0]
    assert noms(type_='theme') == [] and noms(taille_min=50) == []
    assert lr.absents('T55', G=monde)['resultats'] == []


def test_absents_fige_fin_2015(monde):
    r = sans_lecture(lr.absents(X, taille_min=2, fige=2015, max_liens=1, G=monde))
    assert r['fige_a'] == 2015
    assert court(r['resultats'], 'nom', 'n_avec_x', 'n_avec_x_fin_2026', 'intermediaires_nb', 'attendu_au_hasard') == [
        (C2, 1, 2, 2, 0.457), (C0, 0, 0, 2, 0.913), (C1, 1, 1, 2, 0.761)]      # W121 est de 2015 : comptée (≤, pas <)


def test_variantes_ecartees():
    import pyarrow as pa

    class Faux:
        noeuds = pa.table({'nom': ['electricity price', 'electricity prices', 'price', 'electricity price forecasting', 'gas price', '電力']})
    assert lr._variantes(Faux, 0, np.array([1, 2, 3, 4, 5])).tolist() == [True, True, True, False, False]


def test_voisinage_exact_contre_recompte(monde):
    """_voisinage_exact pour chaque nœud et chaque coupure : total, avant (année connue ≤ Y), après (année connue > Y), an1."""
    for a in range(len(NOMS)):
        for Y in lr.COUPURES:
            ex = lr._voisinage_exact(monde, a, Y, an1=True)
            lim = Y - 1900
            for b in range(len(NOMS)):
                codes = LIENS.get((a, b), []) if a != b else [ANNEE[w] for w, s in NOEUDS.items() if a in s]
                assert (ex['total'][b], ex['avant'][b], ex['apres'][b], ex['an1'][b]) == (
                    len(codes), sum(y <= lim for y in codes), sum(lim < y < 127 for y in codes), min(codes, default=127)), (NOMS[a], NOMS[b], Y)


def test_noeuds_recollee_en_un_morceau(monde, tmp_path):
    """La table des nœuds est recollée à la lecture : sinon chaque « take » de decrire parcourt tous les morceaux du
    fichier (60 ms au lieu de 0,3 sur la vraie carte). Les réponses, elles, ne changent pas."""
    import shutil

    import pyarrow.parquet as pq
    f = os.path.join(lr.SORTIE, 'noeuds.parquet')
    avant = monde.decrire(range(len(NOMS)), court=False)
    garde = str(tmp_path / 'noeuds.parquet')
    shutil.copy2(f, garde)                                     # la table est partagée par tout le fichier : remise en place à la fin
    try:
        pq.write_table(pq.read_table(f), f, row_group_size=3)   # réécrite en petits morceaux
        assert pq.read_table(f).column('nom').num_chunks > 1
        monde._noeuds = None
        assert monde.noeuds.column('nom').num_chunks == 1
        assert monde.decrire(range(len(NOMS)), court=False) == avant
    finally:
        shutil.copy2(garde, f)
        monde._noeuds = None


def test_importer_ne_cree_aucun_dossier(tmp_path):
    """Un clone neuf reste propre : importer les modules ne crée ni travail/, ni graphe/, ni exemples/, ni même le
    dossier de sortie — c'est la première ÉCRITURE qui les crée (ici, le journal). Dans un autre processus, sur une
    copie des modules : l'import a donc vraiment lieu, et rien de cet essai ne touche au dépôt."""
    if P is None:
        pytest.skip('cosmos/predicteur.py n\'est pas dans ce dépôt')
    import subprocess
    import sys as systeme
    copie = tmp_path / 'cosmos'
    copie.mkdir()
    ici = os.path.dirname(os.path.abspath(lr.__file__))
    for nom in ('liens_reels.py', 'predicteur.py', 'outils.py', 'reglages.json'):
        shutil.copy2(os.path.join(ici, nom), str(copie / nom))
    code = ('import os, sys\n'
            'sys.path.insert(0, %r)\n'
            'import liens_reels as lr, predicteur as P\n'
            'avant = [os.path.exists(d) for d in (lr.TRAVAIL, lr.GRAPHE, P.EXEMPLES, os.path.dirname(lr.JOURNAL))]\n'
            'lr.journal("premier ecrit")\n'
            'print("RESULTAT", avant, os.path.exists(os.path.dirname(lr.JOURNAL)))\n' % str(copie))
    r = subprocess.run([systeme.executable, '-c', code], capture_output=True, text=True, encoding='utf-8',
                       env=dict(os.environ, PYTHONIOENCODING='utf-8'), cwd=str(tmp_path), timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    dit = [l for l in r.stdout.splitlines() if l.startswith('RESULTAT')]
    assert dit == ['RESULTAT [False, False, False, False] True'], (r.stdout[-800:], r.stderr[-500:])


def test_importer_ne_change_pas_le_dossier_courant(tmp_path):
    """Importer un module ne doit rien changer chez qui l'importe : liens_reels.py ne déplace plus le dossier courant
    (l'entraînement de nuit le recharge à chaque passe, et six modules l'importent). Les deux seuls chemins qui en
    dépendaient sont devenus entiers : le glob des publications et le dossier des citations. Dans un autre processus,
    sur une copie des modules, lancé depuis un dossier qui n'est PAS la racine de la copie — sinon un chdir vers cette
    racine ne se verrait pas."""
    if P is None:
        pytest.skip('cosmos/predicteur.py n\'est pas dans ce dépôt')
    import subprocess
    import sys as systeme
    copie = tmp_path / 'cosmos'
    copie.mkdir()
    ici = os.path.dirname(os.path.abspath(lr.__file__))
    for nom in ('liens_reels.py', 'predicteur.py', 'outils.py', 'reglages.json'):
        shutil.copy2(os.path.join(ici, nom), str(copie / nom))
    works = tmp_path / 'brut' / 'openalex' / 'works'          # une publication pour que le glob ait quelque chose à rendre
    works.mkdir(parents=True)
    (works / 'part_000.parquet').write_bytes(b'')
    ailleurs = tmp_path / 'ailleurs'
    ailleurs.mkdir()
    code = ('import json, os, sys\n'
            'sys.path.insert(0, %r)\n'
            'avant = os.getcwd()\n'
            'import liens_reels as lr, predicteur as P\n'
            'print("RESULTAT", json.dumps({"bouge": os.getcwd() != avant,\n'
            '                              "sources": lr.fichiers_sources(),\n'
            '                              "citations_entier": os.path.isabs(lr.SOURCES_CIT)}))\n' % str(copie))
    r = subprocess.run([systeme.executable, '-c', code], capture_output=True, text=True, encoding='utf-8',
                       env=dict(os.environ, PYTHONIOENCODING='utf-8'), cwd=str(ailleurs), timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    dit = [l for l in r.stdout.splitlines() if l.startswith('RESULTAT')]
    assert len(dit) == 1, (r.stdout[-800:], r.stderr[-500:])
    vu = json.loads(dit[0][len('RESULTAT '):])
    assert vu['bouge'] is False, 'importer liens_reels a déplacé le dossier courant'
    assert vu['citations_entier'] is True, 'SOURCES_CIT est un chemin relatif : il dépend du dossier courant'
    assert len(vu['sources']) == 1, vu['sources']               # trouvée depuis un autre dossier, donc par un chemin entier
    assert os.path.isabs(vu['sources'][0]), vu['sources']
    assert vu['sources'][0].endswith('/brut/openalex/works/part_000.parquet'), vu['sources']


def test_un_ancien_fichiers_json_a_des_chemins_relatifs_et_marche_quand_meme(monde, tmp_path):
    """Les `fichiers.json` déjà sur le disque gardent des chemins RELATIFS à la racine du dépôt : le module changeait
    alors de dossier à son import (la vraie carte en a 1 898 au 23/12/2026). Il ne le fait plus, donc un chemin relatif
    se résout sur RACINE et non sur le dossier courant. Sans cela, « lien » annoncerait « titres indisponibles » alors
    que les fichiers sont là — une absence affirmée sans être mesurée, selon le seul dossier d'où l'on a lancé la
    commande. Contrôlé depuis deux dossiers différents."""
    fj = os.path.join(lr.SORTIE, 'fichiers.json')
    info = lr.lire_json(fj)
    assert all(os.path.isabs(x) for x in info['fichiers'])          # écrit par la version d'aujourd'hui : chemins entiers
    attendu = lr.lien(X, C2, G=monde)
    assert 'titres indisponibles' not in attendu.get('avertissement', '')
    assert [e['titre'] for e in attendu['exemples']], attendu['exemples']
    ancien = dict(info, fichiers=[os.path.relpath(x, lr.RACINE).replace('\\', '/') for x in info['fichiers']])
    assert not any(os.path.isabs(x) for x in ancien['fichiers'])
    try:
        lr.ecrire_json(fj, ancien)
        for ou in (str(tmp_path), os.path.dirname(os.path.abspath(lr.__file__))):
            with pytest.MonkeyPatch.context() as mp:
                mp.chdir(ou)                                       # d'où qu'on lance la commande, la réponse est la même
                r = lr.lien(X, C2, G=monde)
            assert 'titres indisponibles' not in r.get('avertissement', ''), ou
            assert [e['titre'] for e in r['exemples']] == [e['titre'] for e in attendu['exemples']], ou
    finally:
        lr.ecrire_json(fj, info)


# ---------------------------------------------------------------- lecture en parallèle (fils)
def test_voisinage_exact_memes_comptes_avec_un_fil_et_avec_plusieurs(monde, monkeypatch):
    """Le compte ne dépend ni du nombre de fils ni du découpage : ce ne sont que des additions d'entiers et des
    minimums. Morceaux et paquets forcés petits pour que la carte d'essai en fasse vraiment plusieurs."""
    monkeypatch.setattr(lr, 'PAS_LECTURE', 3)
    monkeypatch.setattr(lr, 'PAQUET_LECTURE', 7)
    for a in (NUMERO[normaliser(X)], NUMERO[B1], NUMERO[C0], NUMERO[C2], 0):
        for Y, an1 in ((None, False), (2015, True), (2021, False)):
            un = lr._voisinage_exact(monde, a, Y, an1=an1)
            for n in (2, 9):                                           # plus de fils que de morceaux : rien ne change
                beaucoup = lr._voisinage_exact(monde, a, Y, an1=an1, fils=n)
                assert list(un) == list(beaucoup)
                for cle, v in un.items():
                    assert v.dtype == beaucoup[cle].dtype and (v == beaucoup[cle]).all(), (a, Y, an1, n, cle)


def test_absents_memes_listes_avec_un_fil_et_avec_plusieurs(monde, monkeypatch, tmp_path):
    """« absents » rend la même réponse — listes, comptes, phrase de lecture — avec une lecture à la fois et avec huit."""
    monkeypatch.setattr(lr, 'DRAPEAU_JEU', str(tmp_path / 'aucune_partie.txt'))    # l'essai ne dépend pas de l'état de la machine
    monkeypatch.setattr(lr, 'PAS_LECTURE', 3)
    un = lr.absents(X, taille_min=2, G=monde, fils=1)
    assert un['resultats'] and un == lr.absents(X, taille_min=2, G=monde, fils=8) == lr.absents(X, taille_min=2, G=monde, fils=None)
    fige = lr.absents(X, taille_min=2, fige=2015, G=monde, fils=1)
    assert fige == lr.absents(X, taille_min=2, fige=2015, G=monde, fils=4)
    assert sans_lecture(lr.voisins(X, n_min=1, G=monde)) == sans_lecture(lr.voisins(X, n_min=1, G=monde))


def test_fils_lecture_reglage_et_drapeau_de_jeu(monkeypatch, tmp_path):
    """Le réglage : la demande, sinon l'environnement, sinon le défaut ; borné à 32 ; et une seule lecture en vol tant
    que le drapeau de jeu existe (aucune lecture lourde pendant une partie)."""
    drapeau = tmp_path / 'jeu_en_cours.txt'
    monkeypatch.setattr(lr, 'DRAPEAU_JEU', str(drapeau))
    monkeypatch.delenv('COSMOS_FILS_LECTURE', raising=False)
    assert lr.fils_lecture() == lr.FILS_LECTURE and lr.fils_lecture(0) == lr.FILS_LECTURE
    assert (lr.fils_lecture(3), lr.fils_lecture(1000), lr.fils_lecture(-5)) == (3, 32, 1)
    monkeypatch.setenv('COSMOS_FILS_LECTURE', '5')
    assert lr.fils_lecture() == 5 and lr.fils_lecture(3) == 3          # la demande passe avant l'environnement
    drapeau.write_text('partie en cours', encoding='utf-8')
    assert lr.fils_lecture() == lr.fils_lecture(32) == 1


# ---------------------------------------------------------------- chaine
def test_chaine(monde):
    r = sans_lecture(lr.chaine(X, C0, G=monde))
    assert court(r['chemin'], 'nom') == [('electricity price',), (B1,), (C0,)]
    assert court(r['maillons'], 'de', 'a', 'n', 'premiere_annee', 'cosinus') == [('electricity price', B1, 3, 2001, 0.286), (B1, C0, 3, 2003, 0.3586)]
    assert (r['cout_total'], r['n_direct']) == (round(-math.log(3 / math.sqrt(110)) - math.log(3 / math.sqrt(70)), 3), 0)
    r = sans_lecture(lr.chaine(X, 'T22', G=monde))
    assert court(r['chemin'], 'cle') == [('K1',), ('T22',)] and r['n_direct'] == 7
    assert lr.chaine(X, 'divers', n_min=21, G=monde)['chemin'] is None
    assert lr.chaine(X, 'electricity price', G=monde) == {'requete': 'chaine', 'erreur': 'même nœud'}


def test_chaine_est_la_meilleure_du_squelette(monde):
    """Contrôle par Floyd-Warshall sur le squelette lu dans les deux sens."""
    n = len(NOMS)
    d = np.full((n, n), np.inf)
    for a in range(n):
        for b, k in zip(monde.sq['tout'][a].tolist(), monde.sq_n[a].tolist()):
            if b != int(lr.VIDE) and k >= 3:
                d[a, b] = d[b, a] = -math.log(k / math.sqrt(EFFECTIF[a] * EFFECTIF[b]))
    for k in range(n):
        d = np.minimum(d, d[:, [k]] + d[[k], :])
    for a in range(n):
        for b in range(a + 1, n):
            r = lr.chaine('T%s' % THEMES[a][0][1:] if a < 5 else 'K%d' % (a - 5), 'T%s' % THEMES[b][0][1:] if b < 5 else 'K%d' % (b - 5), G=monde)
            assert r['cout_total'] == round(float(d[a, b]), 3) if r['chemin'] else np.isinf(d[a, b])


# ---------------------------------------------------------------- trouver
def test_trouver(monde):
    r = lr.trouver('  Electricity   PRICE ')['resultats']
    assert [(x['cle'], x['nom'], x['n'], x['an1'], x['champ'], x['proximite'], x['correspondance']) for x in r] == [
        ('K1', 'electricity price', 11, 2001, 'Energy', 1.0, 'exacte'), ('T22', 'Electricity Markets', 7, 2001, 'Energy', 0.912, 'orthographe proche')]
    rang = lambda t: [(x['cle'], x['correspondance']) for x in lr.trouver(t)['resultats']]
    assert rang('electric')[:2] == [('K1', 'début'), ('T22', 'début')]
    assert rang('price') == [('K1', 'contient')]
    assert rang('price electricity') == [('K1', 'tous les mots')]
    assert rang('electricite price') == [('K1', 'orthographe proche')]
    assert rang("Parkinson's disease") == [('K7', 'exacte')]
    assert rang('finance') == [('T33', 'exacte'), ('K3', 'exacte')]    # homonymes : les deux sont rendus, le plus gros d'abord
    assert rang('zzzz') == [] and len(lr.trouver('i', k=3)['resultats']) == 3


@pytest.mark.parametrize('texte', ["x' OR 1=1 --", "'; DROP TABLE x; --", "a') UNION SELECT 1 --", '$1 ? {x} \\', "'''"])
def test_texte_hostile_sans_effet_sur_le_sql(monde, texte):
    assert lr.trouver(texte)['resultats'] == []


def test_cles_inconnues(monde):
    for t in ('T77', 'K9999', 'zzzz'):
        with pytest.raises(SystemExit) as e:
            lr.lien(t, X, G=monde)
        assert 'erreur' in json.loads(str(e.value))


# ---------------------------------------------------------------- citations
def test_cite_et_citee(monde):
    r = sans_lecture(lr.citations_de('W101', 'cite', G=monde))        # elle-même et W999 (non gardé) écartées
    assert (r['nombre'], court(r['resultats'], 'id', 'annee', 'cites')) == (2, [('W109', 2003, 7), ('W116', 2009, 0)])
    r = sans_lecture(lr.citations_de('w101', 'citee', k=2, G=monde))
    assert (r['nombre'], court(r['resultats'], 'id')) == (3, [('W103',), ('W109',)]) and r['publication']['titre'] == 'Titre 101'
    assert lr.citations_de('W130', 'citee', G=monde)['nombre'] == 0
    assert 'erreur' in lr.citations_de('W999', 'cite', G=monde)


def test_index_des_citations_entier(monde):
    C = lr.Citations()
    gardes = np.load(lr.GARDES)[np.load(os.path.join(lr.SORTIE, 'places_gidx.npy'))].tolist()
    lues = {(gardes[p], gardes[int(q)]) for p in range(N) for q in C.c[C.cp[p]:C.cp[p + 1]]}
    vraies = {(a, b) for a, l in CITATIONS.items() for b in l if a in NOEUDS and b in NOEUDS and a != b}
    assert lues == vraies == {(gardes[int(q)], gardes[p]) for p in range(N) for q in C.i[C.ip[p]:C.ip[p + 1]]}
    assert len(C.c) == len(C.i) == len(vraies) == 12


def test_flux_entre_deux_notions(monde):
    r = sans_lecture(lr.flux(X, C0, G=monde))
    assert r['a_lit_b'] == {'n': 4, 'par_annee': {'2001': 1, '2013': 1, '2019': 1, '2020': 1}}
    assert (r['b_lit_a'], r['publications_communes']) == ({'n': 1, 'par_annee': {'2003': 1}}, 0)


def test_flux_d_une_notion(monde):
    r = sans_lecture(lr.flux(X, G=monde))
    assert court(r['a_lit'], 'nom', 'citations')[:2] == [(B1, 7), ('Marine Ecology', 4)] and r['a_lit'][2]['nom'] == C0
    assert court(r['lu_par'], 'nom', 'citations')[:2] == [(B1, 5), ('Machine Learning', 4)]


def test_flux_theme_vers_theme_par_annee(monde):
    import pyarrow.parquet as pq
    themes = {w: [t for t in s if t < 5] for w, s in NOEUDS.items()}
    principal = {p[0]: NUMERO.get(p[4][0]) if p[4] else None for p in PUBLICATIONS}
    vraies = [(a, b) for a, l in CITATIONS.items() for b in l if a in NOEUDS and b in NOEUDS and a != b]
    an = lambda w: 0 if ANNEE[w] == 127 else ANNEE[w] + 1900
    tous = collections.Counter((x, y, an(a)) for a, b in vraies for x in themes[a] for y in themes[b])
    princ = collections.Counter((principal[a], principal[b], an(a)) for a, b in vraies if None not in (principal[a], principal[b]))
    for f, attendu in (('flux_themes_annees', tous), ('flux_themes_principal_annees', princ)):
        t = pq.read_table(os.path.join(lr.CIT, f + '.parquet')).to_pylist()
        assert {(x['a'], x['b'], x['annee']): x['n'] for x in t} == dict(attendu)


def test_absents_lus_par_les_citations(monde):
    r = sans_lecture(lr.absents_citations(X, taille_min=2, max_liens=1))
    assert court(r['resultats'], 'nom', 'publications_communes', 'citations_x_lit_c', 'citations_c_lit_x', 'lecture_absence') == [
        (C0, 0, 4, 1, 'faux absent'), (C1, 1, 1, 2, 'presque absent')]
    assert court(lr.absents_citations(X, absence='faux', taille_min=2)['resultats'], 'nom') == [(C0,)]
    assert lr.absents_citations(X, absence='forte', taille_min=2)['resultats'] == []
    r = lr.absents_citations(X, fige=2015, taille_min=2, max_liens=1)
    assert court(r['resultats'], 'nom', 'publications_communes', 'citations_x_lit_c', 'citations_c_lit_x') == [(C2, 1, 0, 0), (C0, 0, 2, 1), (C1, 1, 1, 2)]


@pytest.mark.parametrize('bloc, budget', [(2_000_000, 16_000_000), (7, 5)])
def test_lecture_groupee_egale_source_par_source(monde, monkeypatch, bloc, budget):
    """Tous les nœuds d'un coup, lus en série ou au hasard, par petits ou gros morceaux : mêmes comptes et mêmes citations."""
    C = lr.Citations()
    serie, masse = lr._serie, lr.compter_en_masse
    monkeypatch.setattr(lr, '_serie', lambda p, d, pl: serie(p, d, pl, bloc))
    monkeypatch.setattr(lr, 'compter_en_masse', lambda G, p, g, n: masse(G, p, g, n, budget))
    tous = [i for i in range(monde.NN) if len(monde.places(i))]
    for Y in (None, 2015):
        lu = lr.lecture_en_masse(monde, C, tous, Y)
        for x in tous:
            ex, l = lr._voisinage_exact(monde, x, Y), lu(x)
            assert np.array_equal(l['avant'], ex['total' if Y is None else 'avant'])
            assert Y is None or np.array_equal(l['apres'], ex['apres'])
            assert np.array_equal(l['cit'], sum(C.flux_noeud(monde, x, 2026 if Y is None else Y)))


def test_citations_de_couples_choisis(monde, monkeypatch):
    """predicteur.citations_des_couples (une lecture, seulement les cibles voulues) = lecture_en_masse, qui compte tout."""
    if P is None:
        pytest.skip('cosmos/predicteur.py n\'est pas dans ce dépôt')
    monkeypatch.setattr(P, 'LIENS', lr.SORTIE)
    monkeypatch.setattr(P, 'JOURNAL', lr.JOURNAL)                                           # sinon il écrit dans le vrai journal
    tous = [i for i in range(monde.NN) if len(monde.places(i))]
    X, Y = (np.array(v) for v in zip(*[(a, b) for a in tous for b in tous if a != b and (a + b) % 3]))
    o = np.random.default_rng(0).permutation(len(X))                                        # dans le désordre, comme les pistes
    X, Y = X[o], Y[o]
    lu = lr.lecture_en_masse(monde, lr.Citations(), tous, None)
    r = P.citations_des_couples(monde, X, Y)
    assert r.tolist() == [int(lu(a)['cit'][b]) for a, b in zip(X.tolist(), Y.tolist())] and r.max() > 1 and (r == 0).any()
    assert len(P.citations_des_couples(monde, X[:0], Y[:0])) == 0
    monkeypatch.setattr(P, 'LIENS', str(lr.SORTIE) + '_absent')
    assert P.citations_des_couples(monde, X[:3], Y[:3]).tolist() == [-1, -1, -1]


@pytest.mark.parametrize('cout', [4e-4, 0])                           # 0 : toujours au hasard
def test_serie_les_deux_voies(tmp_path, monkeypatch, cout):
    """Morceau dense (lecture contiguë) et morceau clairsemé (lectures au hasard) rendent ce que rend _deplier."""
    rng = np.random.default_rng(0)
    ptr = np.concatenate([[0], np.cumsum(rng.integers(0, 5, 3000))]).astype(np.int64)
    monkeypatch.setattr(lr, 'LECTURE_HASARD', cout)
    np.save(tmp_path / 'p.npy', ptr)
    np.save(tmp_path / 'd.npy', rng.integers(0, 1000, ptr[-1]).astype(np.uint32))
    p, v = (np.load(tmp_path / x, mmap_mode='r') for x in ('p.npy', 'd.npy'))
    for places in (np.arange(3000), np.sort(rng.integers(0, 3000, 500)), np.array([5, 5, 2999]), np.zeros(0, dtype=np.int64)):
        attendu = [np.concatenate(x) for x in zip(*lr._deplier(p, v, places))] if len(places) else []
        for bloc in (1, 100, 10_000):
            r = [np.concatenate(x) for x in zip(*lr._serie(p, v, places, bloc))] if len(places) else list(lr._serie(p, v, places, bloc))
            assert len(r) == len(attendu) and all(np.array_equal(a, b) for a, b in zip(r, attendu))


def coeur_naif(graphe):
    """noeuds_coeur relu sur les publications, en Python simple."""
    dom, rend = np.asarray(graphe.dom), []
    for x, nom in enumerate(NOMS):
        if x < len(THEMES):
            rend.append(nom in lr.COEUR_THEMES | lr.COEUR_MIXTES)
            continue
        t = NOMS[dom[x]] if dom[x] >= 0 else None
        part = len(LIENS[x, int(dom[x])]) / EFFECTIF[x] if t else 0
        mot = lr.COEUR_MOTS.search(nom) is not None
        rend.append((t in lr.COEUR_THEMES and (part >= lr.COEUR_PART or mot and part >= lr.COEUR_PART_MOT)
                     or t in lr.COEUR_MIXTES and mot and part >= lr.COEUR_PART_MOT) and not lr.COEUR_SAUF.search(nom))
    return rend


@pytest.mark.parametrize('themes, mixtes, parts', [({'T22'}, set(), (0.35, 0.15)), (set(), {'T22'}, (0.35, 0.15)), ({'T22'}, {'T44'}, (0.9, 0.6)),
                                                   ({'T11', 'T22', 'T33', 'T44'}, set(), (1.0, 0.0)), (set(), set(), (0.0, 0.0))])
def test_noeuds_coeur(monde, monkeypatch, themes, mixtes, parts):
    for nom, v in (('COEUR_THEMES', themes), ('COEUR_MIXTES', mixtes), ('COEUR_PART', parts[0]), ('COEUR_PART_MOT', parts[1])):
        monkeypatch.setattr(lr, nom, v)
    attendu = coeur_naif(monde)
    assert lr.noeuds_coeur(monde).tolist() == attendu
    assert any(attendu[len(THEMES):]) == bool(themes | mixtes)


def test_mots_du_coeur():
    """Des mots entiers : « oil » ne prend pas « soil », « hedg » ne prend plus la voie Hedgehog."""
    for nom, oui in (('crude oil prices', 1), ('hedging', 1), ('power plants', 1), ('stock market', 1), ('wind farm siting', 1),
                     ('soil moisture', 0), ('hedgehog signaling', 0), ('statistical power', 0), ('foil bearings', 0), ('livestock', 0)):
        assert (lr.COEUR_MOTS.search(nom) is not None) == bool(oui), nom
    assert not lr.COEUR_THEMES & lr.COEUR_MIXTES and lr.COEUR_SAUF.search('life insurance') and not lr.COEUR_SAUF.search('catastrophe bonds')


def test_epreuve_exacte_groupe_coeur(monde, monkeypatch):
    """Le groupe « coeur » s'ajoute sans toucher aux deux anciens ; comptes groupés = comptes source par source ; il se
    calcule après coup, quand les anciens blocs sont déjà écrits."""
    def sans_choix(fonction):                                                               # réserve abaissée : le petit monde n'a pas de mot à 100 publications
        texte = inspect.getsource(fonction).replace('(nY >= 100)', '(nY >= 3)').replace('(degY >= 5)', '(degY >= 1)')
        espace = dict(vars(lr))
        exec(texte, espace)
        return espace
    f = os.path.join(lr.SORTIE, 'epreuve_exacte.json')
    arg = {'annees': (2015,), 'n_sources': 4, 'ks': (1, 2), 'taille_min': 2, 'futur_min': 1}

    def lancer(themes, un_par_un=False, garder=False):
        if os.path.exists(f) and not garder:
            os.remove(f)
        monkeypatch.setattr(lr, 'COEUR_THEMES', themes)
        monkeypatch.setattr(lr, 'COEUR_MIXTES', set())
        e = sans_choix(lr.epreuve_exacte)
        if un_par_un:
            e['lecture_en_masse'] = lambda G, C, reste, Y: lambda X: lr._voisinage_exact(G, X, Y)
        return e['epreuve_exacte'](**arg)
    avec, sans = lancer({'T22'}), lancer(set())
    assert set(avec) - set(sans) == {'2015_coeur', '2015_coeur_ancienne'} and all(avec[c] == v for c, v in sans.items())
    assert avec['2015_coeur']['sources'] > 0 and lancer({'T22'}, garder=True) == avec == lancer({'T22'}, un_par_un=True)
    os.remove(f)


def test_epreuve_cit_reprend_source_par_source(monde, monkeypatch):
    """L'épreuve avec citations coupée au milieu d'une ligne : la reprise ne refait que les sources perdues, même résultat."""
    monkeypatch.setattr(lr, 'SOURCES_EPREUVE_CIT', (3, 1000, 1))
    f = os.path.join(lr.SORTIE, 'epreuve_citations_exacte_sources.jsonl')
    vus = []
    vraie = lr._epreuve_cit_source
    monkeypatch.setattr(lr, '_epreuve_cit_source', lambda G, lu, x, Y, *a: vus.append((Y, x)) or vraie(G, lu, x, Y, *a))
    arg = {'annees': (2015,), 'n_sources': 4, 'ks': (1, 2), 'taille_min': 2, 'futur_min': 1}
    ref = lr.epreuve_citations(**arg)
    nombre = len(vus)
    # à la main : à fin 2015, « electricity price » n'a qu'un candidat vraiment absent, C0, que 3 citations relient déjà
    lignes = [json.loads(l) for l in open(f, encoding='utf-8') if l.strip()]
    assert len(lignes) == nombre > 8 and {l['bloc'] for l in lignes} == {'2015_hasard', '2015_energie_finance', 'actuel_hasard', 'actuel_energie_finance'}
    x = [l for l in lignes if l['source'] == NUMERO[normaliser(X)] and l['bloc'].startswith('2015')]
    assert x and all(l['parts'] == {'presque_absent': 0, 'faux_absent': 1, 'absence_forte': 0} and l['prec']['aa@1'] == 0 for l in x)
    vus.clear()
    assert lr.epreuve_citations(**arg) == ref and vus == []                                  # tout est fait : rien n'est recalculé
    texte = open(f, encoding='utf-8').read().rstrip('\n')
    with open(f, 'w', encoding='utf-8') as h:
        h.write(texte[:-15])                                                                 # dernière ligne coupée
    assert lr.epreuve_citations(**arg) == ref and len(vus) == 1
    vus.clear()
    lr.epreuve_citations(**{**arg, 'futur_min': 2})                                          # autres réglages : tout est à refaire
    assert len(vus) == nombre
    vus.clear()
    lr.epreuve_citations(**{**arg, 'n_sources': 2})                                          # moins de sources : les premières, déjà faites
    assert vus == []


# ---------------------------------------------------------------- reprise après une coupure
class Coupure(Exception):
    pass


def comparer(ref, base):
    """Mêmes tableaux dans les deux constructions."""
    import pyarrow.parquet as pq
    vus = 0
    for dossier, _, noms in os.walk(str(ref)):
        if 'travail' in os.path.relpath(dossier, ref):
            continue
        for nom in noms:
            a = os.path.join(dossier, nom)
            b = a.replace(str(ref), str(base))
            if nom.endswith('.npy'):
                assert np.array_equal(np.load(a), np.load(b)), nom
            elif nom.endswith('.parquet'):
                assert pq.read_table(a).equals(pq.read_table(b)), nom
            else:
                continue
            vus += 1
    assert vus == 37


def test_coupee_a_chaque_etape_puis_reprise(monde, tmp_path):
    """Chaque étape est coupée deux fois au milieu de ses tâches ; la reprise donne les mêmes fichiers."""
    ref = os.path.dirname(os.path.dirname(os.path.dirname(lr.SORTIE)))
    ecrire_corpus(tmp_path)
    coupures = collections.Counter()

    def coupant(fonction, taches, rappel, init=None, initargs=(), fils=None):
        taches, nom = list(taches), fonction.__name__
        if len(taches) > 1 and coupures[nom] < 2:
            coupures[nom] += 1
            en_place(fonction, taches[:(len(taches) + 1) // 2], rappel, init, initargs)
            raise Coupure(nom)
        en_place(fonction, taches, rappel, init, initargs)
    with pytest.MonkeyPatch.context() as mp:
        brancher(mp, tmp_path)
        mp.setattr(lr, 'bassin', coupant)
        for etape in (lambda: lr.construire(1), lr.citations_construire):
            for _ in range(30):
                try:
                    etape()
                    break
                except Coupure:
                    pass
        assert set(coupures) == {'_proprio_fichier', '_vocab_fichier', '_index_fichier', '_graphe_bloc', '_assembler_bloc', '_citations_fichier', '_flux_annee'}
        gc.collect()
        comparer(os.path.join(ref, 'brut', '_cosmos', 'liens_reels'), os.path.join(tmp_path, 'brut', '_cosmos', 'liens_reels'))


def test_seuil_du_vocabulaire(monde, tmp_path):
    """Seuil 3 : les mots-clés plus rares n'ont pas de nœud ; un autre seuil demandé ensuite est ignoré (construction faite)."""
    ecrire_corpus(tmp_path)
    with pytest.MonkeyPatch.context() as mp:
        brancher(mp, tmp_path)
        lr.construire()                                              # sans seuil : mesure le vocabulaire et s'arrête
        assert not os.path.exists(os.path.join(lr.SORTIE, 'vocabulaire.json'))
        lr.construire(3)
        lr.construire(1)
        assert lr.lire_json(os.path.join(lr.SORTIE, 'vocabulaire.json'))['seuil'] == 3
        G = lr.Graphe()
        assert G.NN == 5 + 10
        assert lr.lien(X, B1, G=G)['n'] == 3
        assert lr.trouver('économie')['resultats'] == [{'nom': 'économie', 'n': 2, 'note': 'mot-clé existant sous le seuil de 3 publications : pas de nœud'}]
        del G
        gc.collect()


# ---------------------------------------------------------------- défauts relevés par la relecture (21/12/2026), corrigés depuis
def defaut(raison, raises=AssertionError):
    return pytest.mark.xfail(strict=False, raises=raises, reason=raison)


def test_defaut_absents_compte_exact(monde):
    vrai = {d['nom']: d['n_avec_x'] for d in lr.absents(X, taille_min=2, max_liens=1, G=monde)['resultats']}
    assert vrai == {C0: 0, C1: 1}


def test_defaut_max_liens_zero(monde):
    assert [d['nom'] for d in lr.absents(X, taille_min=2, max_liens=0, G=monde)['resultats']] == [C0]


def test_defaut_chaine_n_direct(monde):
    assert lr.chaine(X, C1, G=monde)['n_direct'] == 1


def test_defaut_voisins_n_min_1(monde):
    assert C1 in [d['nom'] for d in lr.voisins(X, n_min=1, G=monde)['par_compte']]


def test_defaut_nom_approche_non_signale(monde):
    r = lr.lien('price', B1, G=monde)                                 # répond pour « electricity price »
    assert 'price' in json.dumps(r.get('avertissement', ''), ensure_ascii=False)


def test_defaut_homonyme_non_signale(monde):
    r = lr.lien('finance', B1, G=monde)                               # thème T33 pris ; le mot-clé K3 existe aussi
    assert 'K3' in json.dumps(r.get('avertissement', ''), ensure_ascii=False)


def test_defaut_fige_intermediaires(monde):
    r = lr.absents(X, taille_min=2, fige=2015, G=monde)
    c0 = next(d for d in r['resultats'] if d['nom'] == C0)
    assert {i['nom']: i['n_avec_x'] for i in c0['intermediaires']} == {B1: 2, B2: 2}


def test_defaut_champ_fautif(monde):
    try:
        r = lr.absents(X, taille_min=2, champ='Enviromental Science', G=monde)
    except SystemExit as e:
        r = json.loads(str(e))
    assert 'erreur' in r


def test_defaut_flux_citations_faites(monde):
    assert lr.flux(X, G=monde)['citations_faites'] == 7


def test_defaut_cite_identifiant_fautif(monde):
    assert 'erreur' in lr.citations_de('W10l', 'cite', G=monde)


def reprendre_sans(monde, tmp_path, mp, absents, etape):
    """Copie la construction finie, retire les derniers fichiers écrits (coupure entre deux écritures) et relance."""
    ref = os.path.dirname(os.path.dirname(os.path.dirname(lr.SORTIE)))
    shutil.copytree(ref, tmp_path / 'copie')
    brancher(mp, tmp_path / 'copie')
    for f in absents:
        os.remove(os.path.join(lr.SORTIE, f))
    etape()


def test_defaut_reprise_citee(monde, tmp_path):
    juste = np.load(os.path.join(lr.CIT, 'citee.npy')).tolist()
    with pytest.MonkeyPatch.context() as mp:
        reprendre_sans(monde, tmp_path, mp, ['citations/citee_ptr.npy'], lr.citations_construire)
        assert np.load(os.path.join(lr.CIT, 'citee.npy')).tolist() == juste


def test_defaut_reprise_noeuds_comptes(monde, tmp_path):
    with pytest.MonkeyPatch.context() as mp:
        reprendre_sans(monde, tmp_path, mp, ['noeuds_comptes.npz', 'noeuds.parquet', 'travail/postings.json', 'travail/tranches.json',
                                             'travail/assemblage.json'], lambda: lr.construire(1))
        assert os.path.exists(os.path.join(lr.SORTIE, 'noeuds_comptes.npz'))


def test_defaut_gardes_refait(monde, tmp_path):
    with pytest.MonkeyPatch.context() as mp:
        ref = os.path.dirname(os.path.dirname(os.path.dirname(lr.SORTIE)))
        shutil.copytree(ref, tmp_path / 'copie')
        brancher(mp, tmp_path / 'copie')
        g = np.load(lr.GARDES)
        np.save(lr.GARDES, g[1:])                                     # un nouveau dédoublonnage écarte W101
        G = lr.Graphe()
        try:
            r = json.dumps(lr.lien(X, C1, G=G), default=lambda o: o.item())
        except SystemExit as e:
            r = '{"erreur": %s}' % str(e)
        finally:
            del G
            gc.collect()
        assert 'W120' in r or 'erreur' in r


def test_defaut_absents_cit_champ_fautif(monde):
    assert 'erreur' in lr.absents_citations(X, taille_min=2, champ='Enviromental Science')


def test_defaut_voisins_total(monde):
    r = lr.voisins(X, n_min=1, G=monde)
    assert r['liens_total'] >= r['liens_retenus']


def test_defaut_gardes_refait_meme_longueur(monde, tmp_path):
    with pytest.MonkeyPatch.context() as mp:
        shutil.copytree(os.path.dirname(os.path.dirname(os.path.dirname(lr.SORTIE))), tmp_path / 'copie')
        brancher(mp, tmp_path / 'copie')
        g = np.load(lr.GARDES)
        np.save(lr.GARDES, np.append(g[1:], 9999))                    # W101 écartée, W9999 nouvelle
        G = lr.Graphe()
        try:
            r = json.dumps(lr.lien(X, C1, G=G), default=lambda o: o.item())
        except SystemExit as e:
            r = str(e)
        finally:
            del G
            gc.collect()
        assert 'W120' in r or 'erreur' in r

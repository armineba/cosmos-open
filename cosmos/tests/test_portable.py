# -*- coding: utf-8 -*-
"""Essais de portable.py : l'édition portable répond comme la carte entière, ou dit pourquoi elle ne répond pas ; jamais un faux « absent ».

Un petit corpus tiré au hasard (graine écrite) est construit deux fois par les vrais programmes : la carte entière
(liens_reels.construire), puis l'édition (portable.construire). Un troisième compte, fait ici en Python simple, sert de juge aux deux, et
un petit lecteur écrit à part, d'après la seule description du format, relit les fichiers. Aucune donnée du projet, aucun réseau (le
dépôt d'essai écoute sur 127.0.0.1) ; tout est écrit dans un dossier temporaire. Les blocs, les fichiers et les paquets sont minuscules,
pour passer par toutes les coupures.
"""
import collections
import gc
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types
import zlib

import numpy as np
import pytest

import liens_reels as lr
import portable as po
from test_liens_reels import brancher, code

ICI = os.path.dirname(os.path.abspath(po.__file__))
THEMES = [['T%d' % (11 * (i + 1)), {'nom': 'Topic %s' % x, 'sous_champ': 'Sub %d' % (i % 5), 'champ': 'Field %d' % (i % 4), 'domaine': 'Domain %d' % (i % 2)}]
          for i, x in enumerate(['energy', 'finance', 'optics', 'ecology', 'medicine', 'logic', 'music', 'silent'])]
MOTS = ['notion %s%s' % (a, b) for a in 'abcdefghijklmnop' for b in 'rstuvwxyz'] + ['-omics', 'économie', "l'eau", 'topic optics', '价格']
OPERATIONS = po.REJOUABLES
LIEN, ABSENTS, VOISINS = ['lien', 'Topic energy', 'Topic finance'], ['absents', 'Topic optics', '--taille-min', '3'], ['voisins', 'Topic energy', '--n-min', '1']
FLUX, FLUX_SEUL, LUS = ['flux', 'Topic energy', 'Topic finance'], ['flux', 'Topic optics'], ['absents_cit', 'Topic optics', '--taille-min', '3']


def publications(nombre=1500, graine=20261223):
    """(numéro, fichier, année, citations, thèmes, mots) : des familles de mots par thème, un peu de mélange, beaucoup d'ex æquo."""
    rng = np.random.default_rng(graine)
    numeros = rng.permutation(np.arange(1000, 1000 + 7 * nombre, 7))          # le numéro W ne suit ni l'année ni le fichier
    out = []
    for w in numeros.tolist():
        t = int(min(rng.zipf(1.6) - 1, 6))
        themes = [THEMES[t][0]] + ([THEMES[int(rng.integers(7))][0]] if rng.random() < .3 else [])
        base = 20 * t
        mots = {MOTS[(base + int(min(rng.zipf(1.4), 25))) % len(MOTS)] for _ in range(int(rng.integers(0, 6)))}
        mots |= {MOTS[int(rng.integers(len(MOTS)))]} if rng.random() < .4 else set()
        annee = None if rng.random() < .05 else int(rng.choice([1850, 1899, 2027, 0])) if rng.random() < .04 else int(rng.integers(1995, 2027))
        out.append((w, int(rng.integers(3)), annee, int(rng.integers(4)), list(dict.fromkeys(themes)) if rng.random() < .97 else None, sorted(mots)))
    return out


PUBLICATIONS = publications()
ANNEE = {p[0]: p[2] or 0 for p in PUBLICATIONS}
JUGE = {p[0]: ({x for x in p[4] or []} | set(p[5]), code(p[2]), p[3]) for p in PUBLICATIONS}
PRINCIPAL = {p[0]: int(p[4][0][1:]) // 11 - 1 if p[4] else 0xFFFF for p in PUBLICATIONS}           # la « case » de chaque publication
PORTEURS = collections.defaultdict(set)
for _w, (_s, _, _) in JUGE.items():
    for _x in _s:
        PORTEURS[_x].add(_w)


def citations():
    """{publication: ce que sa source dit qu'elle cite} : une sur trois n'a pas de références ; quelques vedettes ; soi-même, des répétitions, des inconnues."""
    rng, w = np.random.default_rng(12), [p[0] for p in PUBLICATIONS]
    out = {}
    for x in w:
        if rng.random() < .67:
            l = [w[int(i)] for i in rng.integers(0, 40 if rng.random() < .4 else len(w), int(rng.integers(0, 9)))]
            out[x] = l + l[:1] * (rng.random() < .1) + [x] * (rng.random() < .1) + [x + 1, 999_999_999] * (rng.random() < .1)
    out[w[0]] = w[:300]                                          # une liste plus longue que plusieurs blocs
    return out


CITATIONS = citations()
CITE = {w: {x for x in CITATIONS.get(w, ()) if x in JUGE and x != w} for w in JUGE}
CITEE = collections.defaultdict(set)
for _w, _l in CITE.items():
    for _x in _l:
        CITEE[_x].add(_w)


def ecrits():
    """{publication: (thèmes, mots-clés)} tels que la source les écrit : en désordre, des mots répétés, en capitales ou mal espacés, un vide, un thème inconnu."""
    rng, out = np.random.default_rng(7), {}
    for w, _, _, _, themes, mots in PUBLICATIONS:
        l = [mots[i] for i in rng.permutation(len(mots))]
        for m in l[:]:
            if rng.random() < .3:
                l.insert(int(rng.integers(len(l) + 1)), ' ' + m.upper().replace(' ', ' \t ') + ' ')
        out[w] = (themes and themes + ['T9999'] * (rng.random() < .1) + themes[:1] * (rng.random() < .1), l + ['  '] * (rng.random() < .1) if l or rng.random() < .5 else None)
    return out


ECRITS = ecrits()


def etiquettes(w):
    """Les notions d'une publication, dans l'ordre de sa source."""
    themes, l = ECRITS[w]
    return [x for x in themes or [] if x != 'T9999'] + list(dict.fromkeys(' '.join(m.split()).lower() for m in l or [] if m.strip()))


def titre(w, mail='[adresse retirée]'):
    """Ce que l'édition en dit ; mail=None : ce que dit la source, où un titre sur treize donne une adresse."""
    return None if w % 5 == 0 else '' if w % 11 == 0 else 'Titre n° %d — 价%s' % (w, '' if w % 13 else ' (%s) ici' % (mail or 'x.%d@example.org' % w))


def ecrire_corpus(base):
    import pyarrow as pa
    import pyarrow.parquet as pq
    works, cache, cit = base / 'brut' / 'openalex' / 'works', base / 'brut' / '_cosmos', base / 'brut' / 'openalex' / 'citations'
    for d in (works, cache, cit):
        d.mkdir(parents=True)
    for k, f in enumerate([works / 'a.parquet', works / 'b.parquet', cache / 'frais.parquet']):
        l = [x for x in PUBLICATIONS if x[1] == k]
        pq.write_table(pa.table({'id': pa.array(['W%d' % x[0] for x in l]), 'titre': pa.array([titre(x[0], None) for x in l], pa.string()),
                                 'annee': pa.array([x[2] for x in l], pa.int32()), 'cites': pa.array([x[3] for x in l], pa.int32()),
                                 'sujet': pa.array([x[4][0] if x[4] else None for x in l], pa.string()), 'sujets': pa.array([ECRITS[x[0]][0] for x in l], pa.list_(pa.string())),
                                 'mots': pa.array([ECRITS[x[0]][1] for x in l], pa.list_(pa.string()))}), f)
        l = [x[0] for x in l if x[0] in CITATIONS]
        pq.write_table(pa.table({'id': pa.array(l, pa.int64()), 'citees': pa.array([CITATIONS[x] for x in l], pa.list_(pa.int64()))}), cit / f.name)
    np.save(cache / 'gardes_ids.npy', np.array(sorted(JUGE), dtype=np.int64))
    (cache / 'liens_reels').mkdir()
    lr.ecrire_json(str(cache / 'liens_reels' / 'themes.json'), THEMES)


@pytest.fixture(scope='module')
def monde(tmp_path_factory):
    """La carte entière et l'édition « essai » ; rend le graphe de la carte."""
    base = tmp_path_factory.mktemp('portable')
    ecrire_corpus(base)
    with pytest.MonkeyPatch.context() as mp:
        brancher(mp, base)
        mp.delenv('COSMOS_PAUSE', raising=False)
        for nom, v in {'K_SQ': 10, 'BUDGET': 3000, 'PLACES_PAR_BLOC': 400, 'DRAPEAU_JEU': str(base / 'jeu'), 'borner_memoire': lambda *a: True}.items():
            mp.setattr(lr, nom, v)
        lignes = {'listes': 12, 'liens': 12, 'dates': 24, 'numeros': 16, 'titres': 8, 'publications': 100, 'notions': 40, 'notions_nombres': 50, 'forts': 24,
                  'par_numero': 12, 'premiers_numeros': 50, 'etiquettes': 60, 'etiquettes_debuts': 16, 'cite': 40, 'citee': 40, 'cite_debuts': 50, 'citee_debuts': 50}
        for nom, v in {'EDITIONS': str(base / 'editions'), 'LIGNES': lignes, 'FICHIER_MAX': 2000, 'PAQUET': 700, 'RANGES': 400, 'GROSSE': 200, 'SEAU': 333, 'CITATIONS': 900, 'PORTION': 7, 'BLOCS_VAGUE': 5,
                       'LIBRE_MIN': 0, 'DISQUE_MIN': 0}.items():
            mp.setattr(po, nom, v)
        mp.setattr(po.CitationsEdition, 'PAR', 130)
        lr.construire(1)
        lr.citations_construire()
        po.construire('essai')
        yield lr.Graphe()
        gc.collect()


@pytest.fixture
def ailleurs(tmp_path, monkeypatch):
    """Une machine où rien n'est encore installé : rend le dossier de ses éditions."""
    monkeypatch.setattr(po, 'EDITIONS', str(tmp_path / 'installees'))
    return tmp_path / 'installees'


def la(nom='essai'):
    return os.path.join(po.EDITIONS, nom)


@pytest.fixture
def E(monde):
    return po.ouvrir(lr, la())


def demander(G, *demande):
    try:
        return lr.principal([str(x) for x in demande], G)
    except SystemExit as e:
        return json.loads(str(e))


def noms(G):
    return [t[0] for t in THEMES] + G.noeuds.column('nom').to_pylist()[G.NT:]


# ---------------------------------------------------------------- le format
def sur_disque(dossier):
    """(numéro, nom) -> octets du fichier ; le 0 est la racine."""
    return lambda k, nom: open(os.path.join(str(dossier), nom), 'rb').read()


def par_la_porte(p):
    """La même chose par les trois entrées seulement, et en petits morceaux qui ne tombent sur aucun bord de bloc."""
    return lambda k, nom: b''.join(p.lire(k, a, min(997, p.taille(k) - a)) for a in range(0, p.taille(k), 997))


def lecteur_simple(prendre):
    """{table: colonnes} lu sans portable.py ni numpy, d'après la description du format ; chaque empreinte est refaite."""
    h = lambda o: hashlib.sha256(o).digest()[:16]
    lignes = prendre(0, 'racine.txt').decode('utf-8').split('\n')
    fichiers, tables, pages, valeurs, index = {}, {}, [], {}, None
    for l in lignes[1:-1]:
        quoi, *m = l.split(' ')
        if quoi == 'lot':
            index = len(fichiers) + 1
        elif quoi == 'fichier':
            fichiers[int(m[0])] = prendre(int(m[0]), m[1])
            assert len(fichiers[int(m[0])]) == int(m[2]) and hashlib.sha256(fichiers[int(m[0])]).hexdigest() == m[3]
        elif quoi == 'table':
            tables[m[0]] = (index, *map(int, m[2:7]), [c.split(':') for c in m[7:]])
        elif quoi == 'page':
            pages.append(bytes.fromhex(m[0]))
        elif quoi == 'valeur':
            valeurs[m[0]] = int(m[1])
    out = {}
    for nom, (index, nombre, par_bloc, blocs, page, debut, champs) in tables.items():
        colonnes = [[] for _ in champs]
        for b in range(blocs):
            if b % 256 == 0:
                combien, la_ = min(256, blocs - b), debut + b // 256 * (12 + 20 * 256)
                p = fichiers[index][la_:la_ + 12 + 20 * combien]
                assert h(p) == pages[page + b // 256]
                f, a = int.from_bytes(p[:4], 'little'), int.from_bytes(p[4:12], 'little')
            i = b % 256
            taille = int.from_bytes(p[12 + 4 * i:16 + 4 * i], 'little')
            o = fichiers[f][a:a + taille]
            a += taille
            assert h(o) == p[12 + 4 * combien + 16 * i:][:16]
            o, n, k = zlib.decompress(o, -15), min(par_bloc, nombre - b * par_bloc), 0
            for c, (_, type_, *code_) in zip(colonnes, champs):
                t = {'u8': 1, 'u16': 2, 'u32': 4, 'u64': 8, 'texte': 4}[type_]
                if code_ == ['liste']:
                    m, liste = int.from_bytes(o[k:k + 4], 'little'), [0]
                    for i in range(m):
                        liste.append(liste[-1] + sum(o[k + 4 + j * m + i] << 8 * j for j in range(t)))
                    k += 4 + m * t
                    c += [liste[1 + o[k + i] + 256 * o[k + n + i]] for i in range(n)]
                    k += 2 * n
                    continue
                x = [sum(o[k + j * n + i] << 8 * j for j in range(t)) for i in range(n)]
                k += n * t
                if type_ == 'texte':
                    for l in x:
                        c.append(None if l == 0 else o[k:k + l - 1].decode('utf-8'))
                        k += max(l - 1, 0)
                else:
                    avant = 0
                    for v in x:
                        avant = (avant + v) % 256 ** t if code_ else v
                        c.append(avant)
            assert k == len(o)
        assert all(len(c) == nombre for c in colonnes)
        out[nom] = dict(zip([c[0] for c in champs], colonnes))
    return valeurs, out


def test_le_format_se_lit_d_apres_sa_description(monde):
    """Un lecteur écrit à part retrouve chaque publication, chaque liste et TOUS les voisins comptés ici en Python simple."""
    valeurs, t = lecteur_simple(sur_disque(la()))
    assert valeurs['publications'] == len(JUGE) == len(t['numeros']['numero']) and len(t['listes']['rang']) == sum(len(x) for x in PORTEURS.values())
    w = t['numeros']['numero']
    assert w == sorted(JUGE, key=lambda x: (PRINCIPAL[x], -JUGE[x][2], ANNEE[x], x))                 # l'ordre dit par le format
    assert t['titres']['titre'] == [titre(x) for x in w]
    assert t['publications'] == {'annee': [ANNEE[x] for x in w], 'cites': [JUGE[x][2] for x in w]}
    qui = t['themes']['cle'] + t['notions']['nom'][valeurs['themes']:]
    assert len(qui) == valeurs['notions'] and set(PORTEURS) <= set(qui)
    e, d = t['etiquettes']['notion'], t['etiquettes_debuts']['debut']
    assert [[qui[x] for x in e[i:j]] for i, j in zip(d, d[1:])] == [etiquettes(x) for x in w] and (d[0], d[-1], len(d)) == (0, len(e), len(w) + 1)
    x = t['par_numero']
    assert x['numero'] == sorted(JUGE) and all(k in w[b * 16:b * 16 + 16] for k, b in zip(x['numero'], x['bloc'])) and t['premiers_numeros']['numero'] == x['numero'][::12]
    n, l, d, a, b, c = t['notions_nombres'], t['liens'], t['dates'], 0, 0, 0
    for x, nom in enumerate(qui):
        assert {w[r] for r in t['listes']['rang'][a:a + n['n'][x]]} == PORTEURS[nom]
        a += n['n'][x]
        attendu = {}
        for y, autre in enumerate(qui):
            commun = PORTEURS[nom] & PORTEURS[autre] if y != x else ()
            if commun:
                attendu[y] = (len(commun), min(JUGE[p][1] for p in commun), [sum(JUGE[p][1] <= Y - 1900 for p in commun) for Y in lr.COUPURES] + [sum(JUGE[p][1] == 127 for p in commun)])
        z = slice(b, b + n['liens'][x])
        assert l['voisin'][z] == sorted(attendu) and [l['n'][z], l['an1'][z]] == [[attendu[y][i] for y in sorted(attendu)] for i in (0, 1)]
        forts = [y for y in sorted(attendu) if attendu[y][0] >= 2]
        assert n['deg'][x] == len(forts)
        for i, k in enumerate(['c%d' % Y for Y in lr.COUPURES] + ['sans']):
            assert d[k][c:c + len(forts)] == [attendu[y][2][i] for y in forts]
        b, c = z.stop, c + len(forts)
    assert (a, b, c) == (len(t['listes']['rang']), len(l['n']), len(d['sans'])) and {1, 2} <= set(l['n'])
    r = po.lire_racine(la())
    for table, vraies in (('cite', CITE), ('citee', CITEE)):
        x, d = t[table]['rang'], t[table + '_debuts']['debut']
        assert (d[0], d[-1], len(d)) == (0, len(x), len(w) + 1) and all(x[i:j] == sorted(x[i:j]) and {w[r] for r in x[i:j]} == vraies.get(y, set()) for y, i, j in zip(w, d, d[1:]))
    assert min(r.tables[x].blocs for x in ('listes', 'liens')) > po.PAR_PAGE and sum(f[0].startswith('liens_') for f in r.fichiers.values()) > 1


# ---------------------------------------------------------------- la porte à trois entrées (le noyau)
def programme(p, a, b, annoncer=True):
    """« Combien de publications portent a et b ? » écrit comme le ferait un programme enfermé : lire, taille, prevoir, et rien d'autre."""
    lignes, fichiers, tables, index, pages = p.lire(0, 0, p.taille(0)).decode().split('\n')[1:-1], {}, {}, None, []
    for quoi, *m in (l.split(' ') for l in lignes):
        if quoi == 'lot':
            index = len(fichiers) + 1
        elif quoi == 'fichier':
            fichiers[int(m[0])] = int(m[2])
        elif quoi == 'table':
            tables[m[0]] = (index, *map(int, m[2:7]))
    assert all(p.taille(k) == n for k, n in fichiers.items())

    def bloc(nom, l):                                            # les blocs l de cette table, décomprimés
        index, nombre, par, blocs, page, debut = tables[nom]
        ou = []
        for k in l:
            o = p.lire(index, debut + k // 256 * (12 + 20 * 256), 12 + 4 * min(256, blocs - k // 256 * 256))
            t = [int.from_bytes(o[12 + 4 * i:16 + 4 * i], 'little') for i in range(k % 256 + 1)]
            ou.append((int.from_bytes(o[:4], 'little'), int.from_bytes(o[4:12], 'little') + sum(t[:-1]), t[-1]))
        if annoncer:
            p.prevoir(ou)
        return [zlib.decompress(p.lire(*x), -15) for x in ou]

    def entiers(o, n, ecarts):
        r, avant = [], 0
        for i in range(n):
            v = sum(o[i + j * n] << 8 * j for j in range(4))
            avant = (avant + v) % 2 ** 32 if ecarts else v
            r.append(avant)
        return r
    _, NN, par, blocs, *_ = tables['notions_nombres']            # n est la première colonne
    n = [x for k, o in enumerate(bloc('notions_nombres', range(blocs))) for x in entiers(o, min(par, NN - k * par), False)]
    par, total, listes = tables['listes'][2], tables['listes'][1], []
    for x in (a, b):
        d, f = sum(n[:x]), sum(n[:x + 1])
        l = range(d // par, -(-f // par)) if f > d else range(0)
        listes.append([y for k, o in zip(l, bloc('listes', l)) for y in entiers(o, min(par, total - k * par), True)][d - l.start * par:f - l.start * par])
    return len(set(listes[0]) & set(listes[1]))


def test_un_programme_enferme_compte_juste(E, loin, depot, tmp_path):
    """Trois entrées suffisent ; même compte et même trace sur le disque et à distance, avec ou sans annonce, au premier lancement comme au dixième ; et un
    juge qui n'a que la base et les morceaux de la trace retrouve le compte."""
    qui, ici, P, L = noms(E), E.dossier, po.Porte(E.dossier), po.Porte(loin.dossier)          # « loin » change la(), pas E.dossier
    assert P.empreinte == L.empreinte == E.racine.empreinte and not P.lecteur.source.depot and L.lecteur.source.depot
    rng = np.random.default_rng(8)
    for a, b in rng.integers(0, E.NN, (12, 2)).tolist():
        traces = set()
        for p, annoncer in ((P, True), (P, False), (L, True), (L, False)):
            p.recommencer()
            assert programme(p, a, b, annoncer) == len(PORTEURS[qui[a]] & PORTEURS[qui[b]])
            traces.add(po.liste_lectures(p.racine, p.lectures()))
        E.demande = []                                           # la même question posée au lecteur de référence : les mêmes blocs, ni plus ni moins
        assert len(E.communes(a, b)) == len(PORTEURS[qui[a]] & PORTEURS[qui[b]])
        assert traces == {po.liste_lectures(E.racine, E.lecteur.lectures())}
    base = {E.racine.fichiers[k][0] for k in E.racine.de_la_base()}
    os.makedirs(tmp_path / 'juge')
    shutil.copy(os.path.join(ici, 'racine.txt'), tmp_path / 'juge')
    for nom, octets, _ in E.racine.fichiers.values():
        o = open(os.path.join(ici, nom), 'rb').read()
        vide = bytearray(o if nom in base else octets)
        for x, d, n, e in P.lectures():
            if E.racine.fichiers[x][0] == nom:
                vide[d:d + n] = o[d:d + n]
        (tmp_path / 'juge' / nom).write_bytes(vide)
    assert programme(po.Porte(str(tmp_path / 'juge')), a, b) == len(PORTEURS[qui[a]] & PORTEURS[qui[b]])


def test_la_porte_rend_les_octets_ranges(E):
    """N'importe quelle plage de n'importe quel fichier, à cheval ou non sur des blocs ; tout le format se relit par la porte."""
    p, rng = po.Porte(la()), np.random.default_rng(4)
    vrais = {0: open(os.path.join(la(), 'racine.txt'), 'rb').read(), **{k: open(os.path.join(la(), f[0]), 'rb').read() for k, f in p.racine.fichiers.items()}}
    for k, o in vrais.items():
        assert p.taille(k) == len(o)
        for _ in range(30):
            a, b = sorted(rng.integers(0, len(o) + 1, 2).tolist())
            assert p.lire(k, a, b - a) == o[a:b]
            b = min(len(o), a + 3)
            assert p.lire(k, a, b - a) == o[a:b]
    assert lecteur_simple(par_la_porte(p)) == lecteur_simple(sur_disque(la()))


def test_la_porte_demande_fausse(E, monkeypatch):
    p = po.Porte(la())
    f = max(p.racine.fichiers)
    for x in ((0, 0, p.taille(0) + 1), (f, -1, 3), (f, 0, -1), (f, p.taille(f), 1), (f, 2 ** 70, 1), (f + 1, 0, 0), (-1, 0, 1)):
        with pytest.raises(po.DemandeFausse):
            p.lire(*x)
        p.prevoir([x])                                           # annoncer une bêtise ne fait rien
    with pytest.raises(po.DemandeFausse):
        p.taille(f + 1)
    assert p.lire(f, p.taille(f), 0) == b'' and p.trace == set()
    monkeypatch.setattr(po, 'LIRE_MAX', 10)
    with pytest.raises(po.DemandeFausse):
        p.lire(f, 0, 11)


def autre_bloc(o):
    """Un autre bloc DEFLATE de même taille, qui se décompresse sans erreur : ce que DEFLATE ne voit pas."""
    for i in range(len(o) - 1, 0, -1):
        for bit in range(8):
            x = o[:i] + bytes([o[i] ^ 1 << bit]) + o[i + 1:]
            try:
                d = zlib.decompressobj(-15)
                y = d.decompress(x)
                if d.eof and not d.unused_data and len(y) == len(zlib.decompress(o, -15)) and y != zlib.decompress(o, -15):
                    return x
            except zlib.error:
                pass
    raise AssertionError('aucun')


@pytest.mark.parametrize('quoi', ['bloc', 'page', 'racine'])
def test_la_porte_ne_rend_que_des_octets_controles(E, tmp_path, quoi):
    """Un bloc changé qui se décompresse encore, une page de la table changée : panne, rien n'est rendu. Une racine changée : une autre empreinte."""
    d = tmp_path / 'fausse'
    shutil.copytree(la(), d)
    r = E.racine
    k = next(k for k, f in r.fichiers.items() if f[0] == 'listes_00.bin') if quoi != 'page' else r.lots['socle']
    if quoi == 'racine':
        o = (d / 'racine.txt').read_bytes()
        (d / 'racine.txt').write_bytes(o.replace(b'\nnom essai\n', b'\nnom autre\n', 1))
        assert po.Porte(str(d)).empreinte == po.empreinte((d / 'racine.txt').read_bytes()) != r.empreinte
        return
    p = po.Porte(str(d))
    f, a, n, e = p._morceaux(k, 0, p.taille(k))[2 if quoi == 'bloc' else 0]
    del p
    gc.collect()
    o = bytearray((d / r.fichiers[k][0]).read_bytes())
    o[a:a + n] = autre_bloc(bytes(o[a:a + n])) if quoi == 'bloc' else bytes([o[a] ^ 1]) + o[a + 1:a + n]
    (d / r.fichiers[k][0]).write_bytes(o)
    p = po.Porte(str(d))
    for x in ((k, a, n), (k, a + n - 1, 1), (k, max(a - 5, 0), 20)):
        with pytest.raises(po.LectureImpossible, match='bloc différent'):
            p.lire(*x)
    assert p.lire(k, a + n, 10) == bytes(o[a + n:a + n + 10])    # le voisin, lui, est bon


def test_la_porte_une_annonce_ne_change_rien(E, loin, depot, horloge, monkeypatch):
    p = po.Porte(loin.dossier)
    k = next(k for k, f in p.racine.fichiers.items() if f[0] == 'liens_00.bin')
    vrai = open(os.path.join(E.dossier, 'liens_00.bin'), 'rb').read()
    assert p.lire(k, 0, 10) == vrai[:10]                         # la porte sait maintenant où sont les blocs du début
    monkeypatch.setattr(po, 'PREVU_MAX', 3000)
    vus = len(depot.journal)
    p.prevoir([(k, 0, p.taille(k))] * 5)                         # démesurée : ignorée
    p.prevoir([(k, 0, 10 ** 12), (99, 0, 1)])
    assert len(depot.journal) == vus
    p.prevoir([(k, 1000, 500)])
    assert len(depot.journal) > vus
    vus = len(depot.journal)
    assert p.lire(k, 1000, 500) == vrai[1000:1500] and len(depot.journal) == vus                         # déjà là
    lu = p.lecteur.source.lu
    for i in range(20):                                          # des annonces jamais suivies : bornées, et la limite de la demande reste entière
        p.prevoir([(k, 2000 + 200 * i, 100)])
    assert sum(len(p.lecteur.source.recus[x]) for x in p.lecteur.source.annoncees) <= 3000 and p.lecteur.source.lu == lu
    depot.panne = 'absent'
    assert p.lecteur.source.recus
    p.recommencer()
    assert not p.lecteur.source.recus and not p.lecteur.source.annoncees                                 # rien ne reste du lancement d'avant
    p.lire(k, 0, 10)
    p.prevoir([(k, 9000, 100)])                                  # le dépôt est en panne : l'annonce se tait, la lecture le dit
    with pytest.raises(po.LectureImpossible):
        p.lire(k, 9000, 100)
    depot.panne = None
    assert p.lire(k, 9000, 100) == vrai[9000:9100]
    p.recommencer()
    p.lire(k, 0, 10)
    p.prevoir([(k, 7000, 100)])                                  # pas encore dans le cache
    assert p.lecteur.source.annoncees
    monkeypatch.setattr(po, 'LECTURE_MAX', 0)                    # ce qui était annoncé compte quand on le lit
    with pytest.raises(po.LectureImpossible, match='sur le disque'):
        p.lire(k, 7000, 100)


@pytest.mark.parametrize('n', [1, 2, 37, 300])
def test_un_bloc_aller_retour(n):
    rng = np.random.default_rng(n)
    champs = [('a', 'u8'), ('b', 'u16', 'ecarts'), ('t', 'texte'), ('c', 'u32'), ('d', 'u64', 'ecarts'), ('u', 'texte')]
    entiers = [rng.integers(0, 2 ** b, n, dtype=np.uint64, endpoint=False) if b < 64 else np.array([2 ** 64 - 1 - i for i in range(n)], np.uint64) for b in (8, 16, 32, 64)]
    textes = [None if i % 3 == 0 else b'' if i % 3 == 1 else ('é价' * (i % 9)).encode() for i in range(n)]
    o = po.coder(champs, [entiers[0], entiers[1], textes, entiers[2], entiers[3], [None] * n])
    a, b, t, c, d, u = po.decoder(champs, n, o)
    for j, w in enumerate((1, 2, 4, 8)):                         # « liste » : peu de valeurs différentes, sans ordre ; et toutes différentes
        for x in (entiers[j][rng.integers(0, min(n, 5), n)], entiers[j]):
            o = po.coder([('x', 'u%d' % (8 * w), 'liste'), ('y', 'u8')], (x, entiers[0]))
            r, y = po.decoder([('x', 'u%d' % (8 * w), 'liste'), ('y', 'u8')], n, o)
            assert (r == x).all() and r.dtype.itemsize == w and (y == entiers[0]).all()
    assert all((x == y).all() and x.dtype.itemsize == w for x, y, w in zip((a, b, c, d), entiers, (1, 2, 4, 8)))
    assert t[0].tolist() == [0 if x is None else len(x) + 1 for x in textes] and bytes(t[1]) == b''.join(x or b'' for x in textes) and not u[0].any()


def test_les_fils_du_constructeur_ne_changent_aucun_octet(tmp_path, monkeypatch):
    """Un fil, quatre fils, lignes ajoutées d'un coup ou en miettes : les mêmes fichiers et le même plan."""
    monkeypatch.setattr(po, 'LIGNES', {'t': 50})
    monkeypatch.setattr(po, 'FICHIER_MAX', 20_000)
    monkeypatch.setattr(po, 'DISQUE_MIN', 0)
    g = np.random.default_rng(6)
    x, y, vus = np.sort(g.integers(0, 1 << 31, 40_013)), [None if i % 7 == 0 else b'%d' % (i * i) for i in range(40_013)], []
    for fils, pas in ((1, 40_013), (4, 40_013), (4, 777), (3, 49)):
        d = tmp_path / ('%d_%d' % (fils, pas))
        d.mkdir()
        monkeypatch.setattr(po, 'FILS', fils)
        monkeypatch.setattr(po.Ecrire, 'fils', None)
        e = po.Ecrire(str(d), 't', 'rang:u32:ecarts titre:texte')
        for a in range(0, len(x), pas):
            e.ajouter(x[a:a + pas], y[a:a + pas])
        assert e.clore() == len(x)
        with np.load(d / 't.plan.npz') as z:
            vus.append(({f: (d / f).read_bytes() for f in sorted(os.listdir(d)) if f.endswith('.bin')}, {k: z[k].tolist() for k in z.files}))
    assert len(vus[0][0]) > 3 and all(v == vus[0] for v in vus)
    monkeypatch.setattr(po, 'coder', lambda *a: 1 / 0)           # une erreur dans un fil arrête l'écriture
    with pytest.raises(ZeroDivisionError):
        po.Ecrire(str(d), 't', 'rang:u32:ecarts').ajouter(x)


def test_racine_fausse_refusee(monde):
    """Une racine coupée, retouchée au mauvais endroit ou d'une autre version n'est jamais lue."""
    o = open(os.path.join(la(), 'racine.txt'), 'rb').read()
    po.Racine(o)
    for x in (b'', o[:-1], o[:-40], o.replace(b'edition 2', b'edition 3', 1), o.replace(b'nom essai', b'nom ../dehors', 1), o.replace(b' listes_00.bin', b' ../listes_00.bin', 1),
              o.replace(b' listes_00.bin', b' titres_00.bin', 1), o.replace(b'fichier 2 ', b'fichier 3 ', 1), o + b'bonjour\n', o.replace(b'voisin:u32', b'voisin:f32', 1),
              o.replace(b'\nlot socle', b'', 1), o + b'lot socle\n', b'\n'.join(o.split(b'\n')[:-2]) + b'\n'):
        with pytest.raises(ValueError):
            po.Racine(x)


@pytest.mark.parametrize('avant, apres', [(rb'(\nvaleur notions )', rb'\1+'), (rb'(\nvaleur notions )\d+', rb'\1-1'), (rb'(\nvaleur notions )', rb'\g<1>0'), (rb'(\nvaleur notions \d)', rb'\1_'),
                                          (rb'(\nvaleur notions )\d+', rb'\g<1>' + b'9' * 19), (rb'(\nvaleur notions )\d+', '\\1٣'.encode()), (rb'(\nvaleur )notions ', rb'\1not.ions '),
                                          (rb'(\nfichier )2 ', rb'\1+2 '), (rb'(\nfichier 2 \S+ )', rb'\g<1>0'), (rb'(\ntable listes )0 ', rb'\g<1>2 '), (rb'(\ntable listes )0 ', rb'\g<1>00 '),
                                          (rb'(\ntable listes 0 )', rb'\1+'), (rb'(\ntable listes 0 \d+ )', rb'\g<1>0'), (rb'(\ntable )listes( 0 .*)', rb'\1listes\2\1Listes\2'), (rb'(\nlot socle)', rb'\ntable a 0 1 1 1 0 0 a:u8\1'),
                                          (rb'(\ntable publications .*) cites:', rb'\1 annee:'), (rb'(\npage )[0-9a-f]{4}', rb'\1ABCD'), (rb'(\npage )[0-9a-f]{4}', rb'\1\t\t0a'),
                                          (rb'\nnom essai', rb'\nnom -essai'), (rb'\nnom essai', b'\nnom ' + b'a' * 41), (rb'(\nnom essai)', rb'\1\1'), (rb'\nnom essai\n', rb'\n'), (rb' listes_00.bin', b' ' + b'a' * 41 + b'.bin'),
                                          (rb'\ntable listes ', b'\ntable ' + b'a' * 41 + b' '), (rb'\nvaleur notions ', b'\nvaleur ' + b'a' * 41 + b' '), (rb'(\nvaleur notions \d+)', rb'\1\1'), (rb'(\ntable listes [^\n]*)', rb'\1\1'),
                                          (rb'\nlot citations\n', rb'\nlot citations2\n'), (rb'\nlot citations\n', b'\nlot ' + b'a' * 21 + b'\n'), (rb'(\nfichier 1 \S+ \d+ )[0-9a-f]{4}', rb'\1ABCD'),
                                          (rb':ecarts', rb':ecart'), (rb'nom:texte', rb'nom:texte:ecarts'), (rb'(\ntable listes 0 \d+ )\d+ ', rb'\g<1>0 '), (rb'(\ntable listes 0 \d+ \d+ )', rb'\g<1>1'),
                                          (rb'(\ntable listes 0 \d+ \d+ \d+ )', rb'\g<1>9999'), (rb'(\ntable etiquettes 0 \d+) \d+ \d+ ', rb'\1 65537 1 ')])
def test_une_racine_ecrite_autrement_est_refusee(monde, avant, apres):
    """Chaque raison de refus écrite dans FORMAT.md, partie 1 : un autre lecteur refuse sur cette liste, celui-ci aussi. Dont ce que « int » de Python accepterait."""
    o = open(os.path.join(la(), 'racine.txt'), 'rb').read()
    x = re.sub(avant, apres, o, count=1)
    assert x != o
    with pytest.raises(ValueError, match='refusé|même nom|incomplète|inconnu|impossible|trop longs'):
        po.Racine(x)


# ---------------------------------------------------------------- une édition fausse, scellée comme une vraie
def trafiquer(source, dossier, table, champ, faux, sans=()):
    """La même édition, sauf cette colonne : faux(ses valeurs, une copie) à la place ; champ None : faux est la liste de toutes les colonnes. sans : les tables laissées de côté. Toutes
    ses empreintes sont justes."""
    r, L = po.lire_racine(source), po.Lecteur(source)
    os.makedirs(dossier)
    avant, valeurs = ('%s\nnom %s\n' % (po.ENTETE, r.nom)).encode(), r.valeurs
    for lot, index in r.lots.items():
        tables = [t for t in r.tables.values() if t.index == index and t.nom not in sans]
        for t in tables:
            e = po.Ecrire(dossier, t.nom, ' '.join(':'.join(c) for c in t.champs), t.base)
            e.par_bloc = t.par_bloc
            if t.nom == table and champ is None:
                e.ajouter(*faux)
            elif t.nombre:
                blocs = L.lire([(t.nom, range(t.blocs))])[0]
                colonnes = [L.textes(t.nom, range(t.nombre), i) if c[1] == 'texte' else np.concatenate([blocs[b][i] for b in range(t.blocs)]) for i, c in enumerate(t.champs)]
                e.ajouter(*(x if (t.nom, c[0]) != (table, champ) else faux(x.copy()).astype(x.dtype) if hasattr(x, 'dtype') else faux(x.copy()) for c, x in zip(t.champs, colonnes)))
            e.clore()
        po.sceller(dossier, lot, valeurs, [t.nom for t in tables], avant)
        valeurs, avant = {}, open(os.path.join(dossier, 'racine.txt'), 'rb').read()
    return dossier


def mettre(ou, valeur):
    """-> faux : cette valeur à ces lignes."""
    def faux(x):
        x[ou] = valeur(x) if callable(valeur) else valeur
        return x
    return faux


def nue(r):
    """Une réponse sans ce qui nomme l'édition."""
    return json.dumps({k: v for k, v in r.items() if k not in ('edition', 'preuve', 'lecture', 'durees')}, ensure_ascii=False, sort_keys=True)


def verifiee(mp, dossier, capsys):
    """(« verifier » l'accepte-t-il, ce qu'il en dit) pour cette édition-là seulement."""
    mp.setenv('COSMOS_PORTABLE', str(dossier))
    mp.setattr(po, 'EDITIONS', str(dossier) + '_aucune')
    capsys.readouterr()
    return po.verifier(), capsys.readouterr().out


GRAND = 0xFFFFFFFF
MENSONGES = [
    ('listes', 'rang', mettre(slice(None, None, 3), GRAND)), ('listes', 'rang', lambda x: np.repeat(x[::2], 2)[:len(x)]), ('liens', 'voisin', mettre(slice(1, None, 3), GRAND)),
    ('liens', 'voisin', lambda x: x[::-1]), ('liens', 'n', mettre(slice(None, None, 4), 0)), ('forts', 'voisin', mettre(slice(None), GRAND)), ('forts_2015', 'voisin', lambda x: x + 5000),
    ('etiquettes', 'notion', mettre(slice(None, None, 5), GRAND)), ('etiquettes_debuts', 'debut', lambda x: x + 5000), ('etiquettes_debuts', 'debut', mettre(-1, 0)),
    ('par_numero', 'bloc', mettre(slice(None), GRAND)), ('par_numero', 'numero', lambda x: x[::-1]), ('notions_nombres', 'dominant', mettre(slice(None), 60000)),
    ('notions_nombres', 'liens', mettre(0, lambda x: x[0] + 1)), ('notions_nombres', 'n2015', mettre(slice(None), 0)), ('notions_sommes', 'n', mettre(-1, 0)), ('cite', 'rang', lambda x: x + 5000), ('cite', 'rang', lambda x: np.zeros_like(x)),
    ('citee', 'rang', mettre(slice(None, None, 3), GRAND)), ('cite_debuts', 'debut', lambda x: x[::-1]), ('citee_debuts', 'debut', lambda x: x + 5000)]


@pytest.mark.parametrize('k', range(len(MENSONGES)), ids=['%s.%s' % x[:2] for x in MENSONGES])
def test_une_edition_qui_ment_est_refusee(monde, E, tmp_path, monkeypatch, capsys, k):
    """Une colonne enfreint sa règle (FORMAT.md, partie 9) : la réponse de l'édition saine, ou un refus qui nomme la table ; jamais une exception, jamais autre chose."""
    table, champ, faux = MENSONGES[k]
    q, vedette = noms(E), next(w for w in JUGE if len(CITE[w]) > 1 and len(CITEE[w]) > 1)
    demandes = [LIEN, ['lien', q[E.NT + 1], q[E.NT + 3]], ABSENTS, ABSENTS + ['--fige', '2015'], VOISINS, ['voisins', q[E.NT + 1]], ['chaine', q[0], q[E.NT + 9]], ['cite', 'W%d' % vedette], ['citee', 'W%d' % vedette],
                FLUX, FLUX_SEUL, LUS]
    saines = [demander(E, *x) for x in demandes]
    d = trafiquer(la(), str(tmp_path / 'fausse'), table, champ, faux)
    bon, dit = verifiee(monkeypatch, d, capsys)
    assert not bon and 'édition refusée' in dit and '« %s »' % table in dit
    refus = 0
    for x, saine in zip(demandes, saines):
        try:
            r = demander(po.ouvrir(lr, d), *x)
        except po.LectureImpossible as e:
            r = json.loads(str(e))
        assert 'édition refusée' in r['erreur'] and '« %s »' % table in r['erreur'] if 'erreur' in r else nue(r) == nue(saine), x
        rejeu = po.rejouer({'preuve': dict(saine['preuve'], edition=po.lire_racine(d).empreinte)})
        assert (rejeu['verdict'], rejeu.get('cause')) == (('impossible', 'absente') if 'erreur' in r else ('identique' if r['preuve']['reponse'] == saine['preuve']['reponse'] else 'différente', None)), (x, rejeu)
        assert 'erreur du programme' not in rejeu.get('raison', '')
        refus += 'erreur' in r
    assert refus or table == 'par_numero' and champ == 'numero'
    if table.startswith('notions_'):                             # la base ment : aucun programme ne démarre
        assert refus == len(demandes) and table in str(pytest.raises(po.LectureImpossible, po.Porte, d).value)
    else:
        assert po.Porte(d)


@pytest.mark.parametrize('avant, apres, mot', [(rb'\ntable dates ', rb'\ntable datez ', '« date'), (rb' sans:u32', rb' sanz:u32', 'champs attendus'), (rb' an1:u8\n', rb' an1:u8 an9:u8\n', 'champs attendus'),
                                               (rb'\nvaleur seuil \d+', b'', 'la valeur « seuil »'), (rb'(\nvaleur themes )\d+', rb'\g<1>99999', 'la valeur « themes »'),
                                               (rb'(\nvaleur publications )\d+', rb'\g<1>1499', 'nombre de lignes'), (rb'(\ntable titres 0 )1500', rb'\g<1>1499', 'nombre de lignes')])
def test_une_edition_sans_la_bonne_forme_est_refusee(monde, tmp_path, avant, apres, mot):
    """La racine est bien écrite, mais elle ne décrit pas les tables attendues : un refus dès l'ouverture, pour l'édition et pour la porte."""
    d = tmp_path / 'edition'
    shutil.copytree(la(), d)
    o = (d / 'racine.txt').read_bytes()
    x = re.sub(avant, apres, o, count=1)
    assert x != o and po.Racine(x)
    (d / 'racine.txt').write_bytes(x)
    for ouvrir in (lambda: po.ouvrir(lr, str(d)), lambda: po.Porte(str(d))):
        with pytest.raises(po.LectureImpossible, match='édition refusée') as e:
            ouvrir()
        assert mot in json.loads(str(e.value))['erreur']


def truquer(dossier, table, page=lambda p, n: p, fichier=lambda o: o):
    """La même édition, sauf la première page de cette table (page(octets, nombre de blocs)) et son fichier ; la racine donne les nouvelles empreintes."""
    shutil.copytree(la(), dossier)
    r, x = po.lire_racine(la()), (dossier / 'racine.txt').read_bytes()
    t, sha = r.tables[table], lambda o: hashlib.sha256(o).hexdigest().encode()
    nom, avant = (r.fichiers[t.index][0], r.fichiers[r.fichiers_de(table)[0]][0]), []
    o, b = (dossier / nom[0]).read_bytes(), (dossier / nom[1]).read_bytes()
    n = min(po.PAR_PAGE, t.blocs)
    p = o[t.debut:t.debut + 12 + 20 * n]
    q, c = page(p, n), fichier(b)
    y = o[:t.debut] + q + o[t.debut + len(p):]
    for f, z in zip(nom, (y, c)):
        (dossier / f).write_bytes(z)
    (dossier / 'racine.txt').write_bytes(x.replace(b'page ' + sha(p)[:32], b'page ' + sha(q)[:32]).replace(b'%d %s' % (len(o), sha(o)), b'%d %s' % (len(y), sha(y))).replace(
        b'%d %s' % (len(b), sha(b)), b'%d %s' % (len(c), sha(c))))
    return str(dossier)


U4 = lambda v: v.to_bytes(4, 'little')                           # noqa: E731


@pytest.mark.parametrize('table', ['liens', 'notions_nombres', 'titres'])
@pytest.mark.parametrize('page', [lambda p, n: U4(99999) + p[4:], lambda p, n: U4(0) + p[4:], lambda p, n: U4(1) + p[4:], lambda p, n: p[:4] + (1 << 63).to_bytes(8, 'little') + p[12:],
                                  lambda p, n: p[:4] + (10 ** 6).to_bytes(8, 'little') + p[12:], lambda p, n: p[:12] + U4(GRAND) * n + p[12 + 4 * n:]],
                         ids=['fichier inconnu', 'fichier 0', 'fichier d une autre', 'début énorme', 'début au-delà', 'tailles énormes'])
def test_une_table_des_blocs_qui_ment_est_refusee(monde, tmp_path, monkeypatch, capsys, table, page):
    """Avant : KeyError, OverflowError. « titres » n'a aucune règle de FORME : « verifier » le relit quand même."""
    d = truquer(tmp_path / 'fausse', table, page)
    dit = 'édition refusée : « %s » : la table des blocs désigne des octets qui ne sont pas à elle' % table
    with pytest.raises(po.LectureImpossible) as e:
        lr.principal(list(LIEN if table == 'titres' else VOISINS), po.ouvrir(lr, d))
        raise AssertionError('aucun refus')
    assert json.loads(str(e.value))['erreur'] == dit
    assert verifiee(monkeypatch, d, capsys) == (False, '« essai » : %s\n' % dit)


def test_la_porte_ne_rend_pas_un_octet_pour_un_autre(monde, tmp_path, monkeypatch):
    """Un octet de plus en tête du fichier, que la table des blocs saute : aucun bloc ne le couvre. Avant, la porte rendait à sa place le dernier octet du bloc."""
    d = truquer(tmp_path / 'fausse', 'liens', lambda p, n: p[:4] + (int.from_bytes(p[4:12], 'little') + 1).to_bytes(8, 'little') + p[12:], lambda o: b'?' + o)
    P, Q = po.Porte(la()), po.Porte(d)
    f = P.racine.fichiers_de('liens')[0]
    assert Q.lire(f, 1, 50) == P.lire(f, 0, 50)
    for n in (1, 9):
        with pytest.raises(po.LectureImpossible, match='ne couvre pas cette plage'):
            Q.lire(f, 0, n)
    monkeypatch.setattr(P, '_morceaux', lambda f, a, b: [x for x in ((f, 0, 10, b''), (f, 11, 10, b'')) if x[1] < b and x[1] + x[2] > a])       # un trou d'un octet entre deux pages
    monkeypatch.setattr(P, '_garder', lambda m: [b'%d' % (x[1] % 7) * x[2] for x in m])
    assert P.lire(f, 2, 8) == b'0' * 8
    with pytest.raises(po.LectureImpossible, match='ne couvre pas cette plage'):
        P.lire(f, 5, 8)


@pytest.mark.parametrize('table, champ', [('titres', 'titre'), ('notions', 'nom'), ('themes', 'champ')])
@pytest.mark.parametrize('faux', [lambda x: [b'\xff'] + x[1:], lambda x: ['é'.encode()[:1], 'é'.encode()[1:]] + x[2:]], ids=['octet impossible', 'signe coupé en deux'])
def test_un_texte_qui_n_est_pas_de_l_utf8_est_refuse(monde, tmp_path, monkeypatch, capsys, table, champ, faux):
    champ = champ if champ in [c[0] for c in po.lire_racine(la()).tables[table].champs] else next(c[0] for c in po.lire_racine(la()).tables[table].champs if c[1] == 'texte')
    d = trafiquer(la(), str(tmp_path / 'fausse'), table, champ, faux)
    with pytest.raises(po.LectureImpossible, match='un texte n.est pas de l.UTF-8'):
        po.ouvrir(lr, d).lecteur.textes(table, [0])
    bon, dit = verifiee(monkeypatch, d, capsys)
    assert not bon and 'un texte n\'est pas de l\'UTF-8' in dit


def test_un_fichier_plus_court_que_promis_est_une_panne_dite(monde, tmp_path, monkeypatch):
    """Vu avec le lanceur : installer depuis un dossier dont un fichier est coupé ne finissait jamais. Réparé, la même commande reprend."""
    source, nom = tmp_path / 'source', po.lire_racine(la()).fichiers[po.lire_racine(la()).fichiers_de('titres')[0]][0]
    shutil.copytree(la(), source)
    entier = (source / nom).read_bytes()
    monkeypatch.setattr(po, 'EDITIONS', str(tmp_path / 'installees'))
    vrai, reste = po.Dossier.plages, [2000]

    def comptee(self, voulues):
        reste[0] -= 1
        assert reste[0], 'il redemande sans fin'
        return vrai(self, voulues)
    monkeypatch.setattr(po.Dossier, 'plages', comptee)
    for k in (0, len(entier) // 2, len(entier) - 1):
        (source / nom).write_bytes(entier[:k])
        with pytest.raises(po.InstallationImpossible, match='%s est coupé là d.où il vient : %d octets sur %d' % (nom, k, len(entier))):
            po.installer(str(source), tout=True)
        assert not os.path.exists(tmp_path / 'installees' / 'essai' / (nom + '.verrou'))
    (source / nom).write_bytes(entier)
    assert fichiers_bons(po.installer(str(source), tout=True))


def test_un_ordre_qui_n_en_est_pas_un_est_refuse(monde, E, monkeypatch):
    """« ordres » garde les places d'une notion quand son ordre ne se recalcule pas : 0, 1, 2… une par ligne."""
    vraie, x = po.Lecteur.entiere, int(np.flatnonzero(E.t['forts'] >= 3)[0])
    n = int(E.t['forts'][x])
    for places, bon in ((range(n)[::-1], True), ([0] * n, False), (range(1, n + 1), False), (range(n - 1), False)):
        o = {'date': np.zeros(len(places), np.uint16), 'notion': np.full(len(places), x, np.uint32), 'place': np.array(places, np.uint8)}
        monkeypatch.setattr(po.Lecteur, 'entiere', lambda self, nom: o if nom == 'ordres' else vraie(self, nom))
        if bon:
            assert po.ouvrir(lr, la()).voisins_forts([x])[0][0].tolist() == sorted(E.voisins_forts([x])[0][0].tolist(), reverse=True)
        else:
            with pytest.raises(po.LectureImpossible, match='« ordres »'):
                po.ouvrir(lr, la())


@pytest.mark.parametrize('ouvrir', [po.Porte, lambda d: po.ouvrir(lr, d)], ids=['porte', 'édition'])
def test_un_ordre_d_une_notion_ou_d_une_date_inconnue_est_refuse(monde, E, tmp_path, ouvrir):
    """Un numéro trop grand servirait d'indice : il est arrêté par la règle de sa colonne, à la lecture du bloc."""
    n, x = len(E.t['forts']), int(np.flatnonzero(E.t['forts'] == 1)[0])
    for i, (date, notion, dit) in enumerate(((0, x, None), (0, n, 'sort de « notions »'), (0, GRAND, 'sort de « notions »'), (1, x, "n'est pas un ordre"), (65535, x, "n'est pas un ordre"))):
        d = trafiquer(la(), str(tmp_path / str(i)), 'ordres', None, [np.array([date], np.uint16), np.array([notion], np.uint32), np.zeros(1, np.uint8)])
        vu = pic(lambda: ouvrir(d))[0]
        assert vu is None if dit is None else '« ordres »' in str(vu) and dit in vu, (date, notion, vu)


# ---------------------------------------------------------------- un nombre lu dans une édition ne fait rien fabriquer avant d'être comparé
def pic(faire):
    """(ce que dit le refus, ou None ; octets pris au plus pendant ce temps)."""
    import tracemalloc
    tracemalloc.start()
    try:
        faire()
        dit = None
    except po.LectureImpossible as e:
        dit = json.loads(str(e))['erreur']
    finally:
        pris = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    return dit, pris


@pytest.mark.parametrize('ouvrir', [po.Porte, lambda d, r: po.ouvrir(lr, d, r)], ids=['porte', 'édition'])
def test_quatre_milliards_de_lignes_annoncees_ne_prennent_pas_la_memoire(monde, E, monkeypatch, ouvrir):
    """Le défaut trouvé le 23/12/2026 : « forts » démesuré dans « notions_nombres », et « ordres » qui en parle ; l'ouverture fabriquait une liste de cette longueur. Six millions d'abord :
    un lecteur qui la fabrique encore échoue là, sans remplir la machine."""
    vraie, x = po.Lecteur.entiere, int(np.flatnonzero(E.t['forts'] >= 3)[0])
    o = {'date': np.zeros(1, np.uint16), 'notion': np.full(1, x, np.uint32), 'place': np.zeros(1, np.uint8)}
    for n in (6_000_000, GRAND):
        for gros, mot in ((False, '« forts » annonce'), (True, '« ordres »')):              # gros : la racine ment aussi sur la taille du fichier
            r = po.lire_racine(la())
            t = vraie(po.Lecteur(la()), 'notions_nombres')
            t['forts'][x] = n
            del r.tables['notions_sommes']
            r.tables['forts'] = r.tables['forts']._replace(nombre=int(t['forts'].astype(np.int64).sum()))
            if gros:
                k, = r.fichiers_de('forts')
                r.fichiers[k] = (r.fichiers[k][0], 10 ** 12, r.fichiers[k][2])
                monkeypatch.setattr(po, 'manque', lambda *a: ([], []))
            monkeypatch.setattr(po.Lecteur, 'entiere', lambda self, nom: {'ordres': o, 'notions_nombres': t}.get(nom) or vraie(self, nom))
            dit, pris = pic(lambda: ouvrir(la(), r))
            assert mot in str(dit) and pris < 20_000_000, (n, dit, pris)
            monkeypatch.undo()


def reecrire(dossier, change):
    """La racine de cette édition, passée par change(texte)."""
    f = os.path.join(dossier, 'racine.txt')
    with open(f, 'rb') as x:
        o = change(x.read().decode())
    with open(f, 'wb') as x:
        x.write(o.encode())
    return dossier


@pytest.mark.parametrize('change, mot', [
    (lambda o: o + 'table partagee %s\n' % re.findall(r'\ntable \w+ (.*)', o)[-1], 'blocs, et la table des blocs ne les a pas'),
    (lambda o: re.sub(r'(\ntable listes 0 )\d+ \d+ \d+ ', r'\g<1>40000000000 4000000 10000 ', o) + ('page %s\n' % ('0' * 32)) * 40, '« listes » annonce 10 000 blocs'),
    (lambda o: re.sub(r'(\ntable listes 0 )\d+ \d+ (\d+) ', lambda m: m[1] + '%d 4000000 %s ' % (int(m[2]) * 4_000_000, m[2]), o), 'lignes, et ses fichiers'),
    (lambda o: re.sub(r'(\nvaleur voisins_forts )\d+', r'\g<1>1000000000000', o), '« voisins_forts »'), (lambda o: re.sub(r'(\nvaleur voisins_forts )\d+', r'\g<1>2', o), '« voisins_forts »')],
    ids=['pages partagées', 'dix mille blocs', 'plus de lignes que d’octets', 'mille milliards de voisins', 'deux voisins'])
def test_une_racine_qui_annonce_plus_que_ses_fichiers_est_refusee(monde, tmp_path, change, mot):
    d = reecrire(shutil.copytree(la(), tmp_path / 'edition'), change)
    dit, pris = pic(lambda: demander(po.ouvrir(lr, str(d)), *ABSENTS))
    assert mot in str(dit) and pris < 20_000_000, (dit, pris)


def test_un_fichier_qui_n_a_pas_la_taille_annoncee_est_refuse(monde, tmp_path):
    """La porte ne regardait que les blocs qu'elle lisait."""
    d = str(shutil.copytree(la(), tmp_path / 'edition'))
    P = po.Porte(d)
    k = P.racine.fichiers_de('listes')[0]
    with open(os.path.join(d, P.racine.fichiers[k][0]), 'ab') as f:
        f.write(b'?')
    assert 'n\'a pas la taille que dit la racine' in str(pic(lambda: P.lire(k, 0, 10))[0])


def test_une_table_lue_en_entier_a_une_borne(monde, monkeypatch):
    monkeypatch.setattr(po, 'ENTIERE_MAX', 2000)
    monkeypatch.setattr(po.Lecteur, 'lire', lambda *a: pytest.fail('des blocs ont été lus'))
    assert 'remplirait la mémoire' in str(pic(lambda: po.Lecteur(la()).entiere('publications'))[0])


def test_verifier_lit_par_vagues_de_64_mo():
    t = po.Table('x', 1, False, 10 ** 9, 4_000_000, 250, 0, 0, [('a', 'u32')])
    v = list(po.vagues(t))
    assert [y for x in v for y in x] == list(range(250)) and {len(x) for x in v[:-1]} == {4} and [len(x) for x in po.vagues(t._replace(par_bloc=1024, blocs=130))] == [64, 64, 2]


@pytest.mark.parametrize('table', ['etiquettes_debuts', 'cite_debuts', 'citee_debuts'])
def test_deux_debuts_de_suite_dans_deux_blocs(monde, E, tmp_path, monkeypatch, capsys, table):
    """Chaque bloc est en ordre ; mais le second commence avant la fin du premier. La publication à cheval : un refus, jamais une liste vide."""
    v, x = E.racine.tables[table].par_bloc, po.Lecteur(la()).entiere(table)['debut']
    k = next(i for i in range(v, len(x) - 1, v) if x[i - 1] > 0 and (table == 'etiquettes_debuts' or PUBLICATIONS[i - 1][0] in JUGE))
    d = trafiquer(la(), str(tmp_path / 'fausse'), table, 'debut', mettre(k, 0))
    with pytest.raises(po.LectureImpossible, match='« %s », champ « debut » : un début après le suivant' % table):
        G = po.ouvrir(lr, d)
        G.notions_de([k - 1]) if table == 'etiquettes_debuts' else lr.principal([table[:-7], 'W%d' % G.numeros_de(np.array([k - 1]))[0]], G)
    bon, dit = verifiee(monkeypatch, d, capsys)
    assert not bon and '« %s »' % table in dit


@pytest.mark.parametrize('table, champ, paquet', [('par_numero', 'numero', 1), ('par_numero', 'numero', 64), ('premiers_numeros', 'numero', 1), ('listes', 'rang', 1), ('listes', 'rang', 64)])
def test_verifier_compare_aussi_un_bloc_a_celui_d_avant(monde, E, tmp_path, monkeypatch, capsys, table, champ, paquet):
    """Chaque bloc croît ; mais la première valeur d'un bloc répète la dernière du bloc d'avant. « verifier » lit 64 blocs à la fois : aussi d'un paquet à l'autre."""
    v, x, n = E.racine.tables[table].par_bloc, po.Lecteur(la()).entiere(table)[champ], po.Lecteur(la()).entiere('notions_nombres')['n'].astype('i8')
    k = next(k for k in range(v * paquet, len(x), v * paquet) if table != 'listes' or k not in np.cumsum(n))      # pour une liste : qu'elle passe d'un bloc à l'autre
    d = trafiquer(la(), str(tmp_path / 'fausse'), table, champ, mettre(k, lambda x: x[k - 1]))
    assert po.Lecteur(d).entiere(table)[champ][k] == x[k - 1]
    bon, dit = verifiee(monkeypatch, d, capsys)
    assert not bon and '« %s », champ « %s »' % (table, champ) in dit and 'croissante' in dit


@pytest.mark.parametrize('champ, table', [('n', 'listes'), ('liens', 'liens'), ('deg', 'dates'), ('forts', 'forts')])
def test_les_comptes_des_notions_font_les_lignes_des_tables(monde, E, tmp_path, monkeypatch, capsys, champ, table):
    """« notions_nombres » et « notions_sommes » mentent ensemble, d'accord entre elles : une ligne de plus que la table n'en a."""
    d = trafiquer(la(), str(tmp_path / 'a'), 'notions_nombres', champ, mettre(0, lambda x: x[0] + 1))
    t = po.Lecteur(d).entiere('notions_nombres')[champ].astype(np.int64)
    d = trafiquer(d, str(tmp_path / 'b'), 'notions_sommes', champ, lambda x: po._sommes(t, E.racine.tables['notions_nombres'].par_bloc))
    dit = '« %s » n\'a pas le nombre de lignes qu\'annonce « notions_nombres »' % table
    with pytest.raises(po.LectureImpossible) as e:
        po.ouvrir(lr, d)
    assert dit in json.loads(str(e.value))['erreur']
    with pytest.raises(po.LectureImpossible) as e:
        po.Porte(d)
    assert dit in json.loads(str(e.value))['erreur'] and dit in verifiee(monkeypatch, d, capsys)[1]


@pytest.mark.parametrize('regle, type_, bons, mauvais', [
    ('>', 'u2', [[0, 9]], [[0, 10], [65535, 0]]), ('?', 'u2', [[0, 9, 65535]], [[10, 65535]]), ('+', 'u1', [[1, 1]], [[1, 0]]), ('<', 'u4', [[3, 4, 9]], [[3, 3], [4, 3]]), ('<=', 'u4', [[3, 3, 9]], [[3, 2]]),
    ('>>', 'u8', [[2, 2, 7], [0, 10]], [[3, 2], [2, 11], [2, 2 ** 64 - 1]]), ('>>0', 'u8', [[0, 0, 7]], [[1, 7]]), ('>>2', 'u8', [[7, 10]], [[7, 9], [7, 7]]),
    (2, 'u4', [[0, 9, 9, 0]], [[0, 10, 0, 0], [0, 0, 9, 1], [2 ** 32 - 1, 1, 0, 0]])])
def test_chaque_regle_au_bord(regle, type_, bons, mauvais):
    """La table visée a 10 lignes : la dernière passe, la suivante non. « >>0 » : le premier de trois blocs, « >>2 » : le dernier, sinon celui du milieu."""
    L, t, b = object.__new__(po.Lecteur), collections.namedtuple('Table', 'nom par_bloc blocs')('vue', 4, 3), int(str(regle)[2:] or 1) if str(regle)[:2] == '>>' else 1
    L.regles = {'vue': [(0, 'ici', '>>' if str(regle)[:2] == '>>' else regle, 'visee', 10)]}
    for x in bons:
        L._controler(t, b, [np.array(x, '<' + type_)])
    for x in mauvais:
        with pytest.raises(po.LectureImpossible, match='« vue », champ « ici »'):
            L._controler(t, b, [np.array(x, '<' + type_)])


def test_une_liste_croit_d_un_numero_au_suivant():
    L = object.__new__(po.Lecteur)
    L.regles, listes = {'a': [(0, 'ici', '^', '', 0)], 'b': [(0, 'ici', '^=', '', 0)]}, np.array([0, 0, 1, 1])
    L.croissante('a', np.array([4, 5, 2, 3]), listes)            # une nouvelle liste repart d'où elle veut
    L.croissante('b', np.array([4, 4, 2, 2]), listes)
    L.croissante('c', np.array([4, 3]))                          # aucune règle
    for nom, x, l in (('a', [4, 4, 2, 3], listes), ('a', [4, 5, 3, 2], listes), ('a', [4, 5, 2, 3], None), ('b', [4, 3, 2, 2], listes)):
        with pytest.raises(po.LectureImpossible, match='« %s », champ « ici » : une liste n.est pas croissante' % nom):
            L.croissante(nom, np.array(x), l)


def test_la_page_du_format_porte_la_meme_forme():
    with open(os.path.join(ICI, 'FORMAT.md'), encoding='utf-8') as f:
        page = f.read()
    assert '\n```\n%s\n```\n' % po.FORME.strip() in page and all('`%s`' % x in page for l in po.VALEURS.values() for x in l.split())


def test_les_sommes_des_notions_ne_mentent_pas(monde, E, monkeypatch):
    """« notions_sommes » redit « notions_nombres » : faites ici en Python simple ; une édition où les deux ne s'accordent pas ne s'ouvre pas ; sans cette table, elle s'ouvre."""
    _, t = lecteur_simple(sur_disque(la()))
    n, s = t['notions_nombres'], t['notions_sommes']
    assert list(s) == ['n', 'deg', 'liens', 'forts'] + ['forts%d' % Y for Y in lr.COUPURES] and len(s['n']) == -(-len(n['n']) // 50) >= 2
    for k in s:
        assert s[k] == [sum(n[k][:50 * b]) for b in range(len(s[k]))]
    vraie = po.Lecteur.entiere
    for faux in (lambda x: {k: v + (k == 'liens') * (np.arange(len(v)) == len(v) - 1) for k, v in x.items()}, lambda x: {k: v for k, v in x.items() if k != 'forts'}):
        monkeypatch.setattr(po.Lecteur, 'entiere', lambda self, nom: faux(vraie(self, nom)) if nom == 'notions_sommes' else vraie(self, nom))
        with pytest.raises(SystemExit, match='notions_sommes'):
            po.ouvrir(lr, la())
    monkeypatch.setattr(po.Lecteur, 'entiere', vraie)
    r = po.lire_racine(la())
    del r.tables['notions_sommes']
    assert po.Edition(la(), r).NN == E.NN


# ---------------------------------------------------------------- les adresses mail des titres
@pytest.mark.parametrize('texte, attendu', [
    ('Contact: a.b+c@example.com. Site', 'Contact: [adresse retirée]. Site'), ('(b_c@mail.example.it)', '([adresse retirée])'), ('cc @ math.example.it', '[adresse retirée]'),
    ('K. Bab@ example. org).', 'K. [adresse retirée]).'), ('e‑mail：z‐t@example.edu.cn', 'e‑mail：[adresse retirée]'), ('x (at) uni-example.de', '[adresse retirée]'), ('x&#64;example.org', '[adresse retirée]'),
    ('{a, b}@example.fr', '[adresse retirée]'), ('邮箱zhang@example.com', '邮箱[adresse retirée]'), ('a＠EXAMPLE.CO.JP', '[adresse retirée]'), ('t@example.org, u@example.net', '[adresse retirée], [adresse retirée]'),
    ('écrire @ example.info', '[adresse retirée]'), ('au nom de @gmail.com', 'au nom de [adresse retirée]'), ('Mail: j.d@example.comFakultas Ekonomi', 'Mail: [adresse retirée]Fakultas Ekonomi'),
    ('e@example.orgFull text', '[adresse retirée]Full text'), ('i@man1.example.idHalaman', '[adresse retirée]Halaman'), ('[a, b] @ tsc.example.edu', '[adresse retirée]'), ('(a.b) @ example.ca', '[adresse retirée]'),
    ('例文@dept.example.jp', '例文[adresse retirée]'), ('user@host.bitnet', '[adresse retirée]'),
    # le point en lettres, l'arobase aussi ; « (a) »
    ('écrire à jean at example dot org, merci', 'écrire à [adresse retirée], merci'), ('b.c AT cs DOT example DOT edu', '[adresse retirée]'), ('x_y (at) st (dot) uni-example (dot) de)', '[adresse retirée])'),
    ('nom[at]cse[dot]example[dot]edu.', '[adresse retirée].'), ('nom (at) cse dot example dot edu dot au', '[adresse retirée]'), ('Nom At example Dot edu', '[adresse retirée]'), ('ab{at}x{dot}example{dot}edu', '[adresse retirée]'),
    ('jean dot petit at pg dot example dot it', '[adresse retirée]'), ('ab at me dot com', '[adresse retirée]'), ('J. Petit j.petit(a)uni-example.fr', 'J. Petit [adresse retirée]'), ('ab<at>example<dot>org', '[adresse retirée]'),
    # coupée par des espaces
    ('(contact@ example. fr)', '([adresse retirée])'), ('<ab@ mail. example. edu >', '<[adresse retirée] >'), ('ab[at] example. ac. uk', '[adresse retirée]'), ('ab@example. ac. uk WWW', '[adresse retirée] WWW'),
    ('ab @ nv. example. edu', '[adresse retirée]'), ('E-mail: Ab@Example. Ru', 'E-mail: [adresse retirée]'), ('mail: Ab @example . com;', 'mail: [adresse retirée];'), ('ab@x.example. org', '[adresse retirée]'),
    # une espace avant l'arobase seulement ; une fin longue
    ('at jean @math.example.gov/99', 'at [adresse retirée]/99'), ('Jean @example.edu', '[adresse retirée]'), ('J.Petit @un-example.de', '[adresse retirée]'), ('(voir petit @example.org)', '(voir [adresse retirée])'),
    ('petit@example.social', '[adresse retirée]')] + [(x, x) for x in (
        'une ville at Utah DOT and more', 'Works at the Dot and beyond', 'at Palace Dot Tunis', 'SHIP [at] S.S. GEORGIA', 'Men [at] Ft. Belvoir', 'Labs{at}Labs.Prosperity', 'a quantum dot at the dot in', 'light at a dot com',
        'Works @ online. Deadline', 'au @uned. Nueva', 'vue @ CMU. For', 'Le compte marque @marque.id', 'akun Instagram kuliner @marque.co.id', 'le site @example.me', 'le site @Example.org', 'Vente @Example.Com', 'of @Example.edu', 'x@the.internet',
        'code(a)b.c', 'vitamin(a)in. This', 'Section 5(a)of.the', 'run@run.time', 'fichier@v2.pdf', 'Fe@Au. In', 'Pd@ Ni. Co', 'connect the dot com era', 'dot com',
        'Instagram @marque.id: une étude', '@Example.edu - 2004', 'Models@Run.time', 'le compte @Un.Compte.COM', 'un titre sans rien', 'Fe3O4@SiO2 core', 'Dorado hac@v4.2.0)', 'Rock 123@1.0A Core', '$@@‐@@18.00', 'DAF@11_Exemple_2. Plan', 'Ataxia (AT) in 3.5', "Aid @ St. Kate's", 'Instagram @un.compte', 'a' * 100_000 + '@b', '@', '', None)], ids=lambda x: str(x)[:30])
def test_une_adresse_mail_se_retire(texte, attendu):
    """Le reste du titre ne bouge pas ; le refaire non plus. Un titre très long ne prend pas de temps."""
    assert po.sans_adresse(texte) == attendu == po.sans_adresse(attendu)
    touches = {}
    assert po._retirer([None if texte is None else texte.encode()], 7, touches) == [None if attendu is None else attendu.encode()]
    assert touches == ({} if texte == attendu else {7: attendu})


NUL = '[numéro retiré]'


@pytest.mark.parametrize('texte, attendu', [
    ('Call us: +1 303 555 0100 now', 'Call us: %s now'), ('Helpline (303) 555-0100', 'Helpline %s'), ('a 303-555-0100, b', 'a %s, b'), ('x 303.555.0100', 'x %s'), ('Toll free 1-800-555-0100!', 'Toll free %s!'),
    ('Support 18005550100 usa', 'Support %s usa'), ('Tél. 01 99 00 12 34 (matin)', 'Tél. %s (matin)'), ('Telefon: 0303/555010-0', 'Telefon: %s'), ('Phone number: 555-0100-22', 'Phone number: %s'), ('电话：0303-5550100', '电话：%s'),
    ('+1 303 555 0100 / +1 303 555 0199', '%s'), ('call O803 555 O1OO', 'call %s'), ('WhatsApp +1(303)555-0100 et 303-555-0142', 'WhatsApp %s et %s'), ('contact 0303555010', 'contact %s'), ('+44 7700 900123', '%s'),
    ('Fax (0303) 555 010', 'Fax %s'), ('08801 800 1 800 303-555-0100', '%s %s'),
    # brouillés exprès, et l'écriture turque
    ('HELPLINE @((1+800+555+0100) now', 'HELPLINE @((%s) now'), ('++1=800==555=0100#', '++%s#'), ('number ++1!!800!!555!!0100++', 'number ++%s++'), ('1^800^^555**0100', '%s'), ('x #=1-800-555-0100', 'x #=%s'),
    ('1_800_555_0100', '%s'), ('1|800|555|0100', '%s'), ('USA 1*800-555*O1OO', 'USA %s'), ('hattı 0555 010 00 00 whatsapp', 'hattı %s whatsapp'), ('(0555 010 00 00)-SATIN AL', '(%s)-SATIN AL'),
    ('0 555 010 00 00.0555 010 00 01', '%s.%s'), ('(0555) 010 00 00', '%s'),
    # les numéros gratuits d'Amérique du Nord, brouillés par n'importe quels signes
    ('(+1➔800➔555➔0100)', '(+%s)'), ('a 1/800/555/0100 b', 'a %s b'), ('1"800"555"0100', '%s'), ('1\\\\800\\\\555\\\\0100', '%s'), ('✍1800✍555✍0100✍', '✍%s✍'), ('1800·555·0100 @', '%s @'), ('1 (800) (555) (0100)', '%s)'),
    ('Aide1-800-555-0100', 'Aide%s'), ('Aide-1::800::555::0100', 'Aide-%s'), ('1‑800‑555‑0100', '%s'), ('+1/800/555/01+00', '+%s'), ('1-800-555-010-0$', '%s$'), ('...1.8.0.0.5.5.5.0.1.0.0,', '...%s,'), ('((_18005550100_))', '((_%s_))'),
    ('1卐800卐555卐0100', '%s'), ('1✓ ✔✓800✓ ✔✓555✓ ✔✓0100', '%s'), ('1800┌┛555┌┛0100', '%s')] + [(x, x) for x in (
        'v1.8.0.0.5.5.5.0.1.0.0.2', '1/8/0/0/5/5', '1800・555、0100', 'Eu 1800555 (1992', 'IMG_18005550100_a', 'ref 2-1/800/555/0100', '1/800/555/0100-3', '1.8.1.0.5.5.5.0.1.0.0', '1833-1844, 1855-1866',
        '1+80+555+0100', '1+800+55+0100', '1+800+555+01001', 'a1+800+555+01001', '1, 800, 555, 0100', '1+900+555+0100', '1=800=555', 'NIM 05550100000', '0555 010 0000', '0555 010 00 001', '0655 010 00 00', '10555 010 00 00',
        '2+800+555+0100 = 1457',
        'Prix de 1990-2015', '1914-1918, 1939-1945', 'ISSN 0303-5550', 'ISBN 303-555-0100', 'ISBN 978-3-030-55501-0', 'doi:10.5550/303.555.0100', 'US 5,550,100', 'EP 0303555', 'ISO 9001:2015', 'loi n° 2005-102 du 11.02.2005',
        '30.3555, -10.0123', '3035550100', 'pp. 303-555', '555 0100', '(+14.6) 10.14469', 'à +20 (1992-2012)', 'the phone system, 1997', 'Tel Aviv 1995 2005', 'un appel de 2010', 'NCT03035550', 'CAS 7440-44-0', '810-980-1420 nm',
        'hotline-asia-mar-27', 'call 911', '10 000 000 000', '303-555-01001', 'A303-555-0100', '', None)], ids=lambda x: str(x)[:30])
def test_un_numero_de_telephone_se_retire(texte, attendu):
    """Le numéro part, le mot qui l'annonce reste ; une année, un ISBN, une norme, une coordonnée, une mesure restent. Le refaire ne change rien."""
    attendu = attendu and attendu.replace('%s', NUL)
    assert po.titre_montre(texte) == attendu == po.titre_montre(attendu)
    touches = {}
    assert po._retirer([None if texte is None else texte.encode()], 7, touches) == [None if attendu is None else attendu.encode()]
    assert touches == ({} if texte == attendu else {7: attendu})


def test_la_regle_des_titres_montres_est_figee():
    """L'édition cosmos-2026-12 a été rangée avec cette règle, et un titre cherché passe par elle avant d'être comparé. Avec une autre règle, un titre où l'édition a retiré une adresse
    ou un numéro ne serait plus retrouvé : un faux « absent ». Elle ne change donc qu'avec une édition neuve ; ne pas refaire cette marque pour que l'essai passe."""
    regle = [po.ADRESSE.pattern, po.AROBASE.pattern, po.NUMERO.pattern, po.CODE.pattern, po.RETIREE, po.NUMERO_RETIRE]
    assert hashlib.sha256('\n'.join(regle).encode()).hexdigest()[:16] == '3ff66f351162bb5e', 'la règle des titres montrés a changé : voir FORMAT.md, partie 9'


def test_une_adresse_et_un_numero_partent_ensemble():
    """Relu, un titre montré ne change plus : sinon la recherche par ce titre-là manquerait sa publication."""
    rng, morceaux = np.random.default_rng(20261224), ['+', '1', ' ', '303', '555', '0100', '-', '(', ')', 'tel', 'call ', '@', 'example.org', 'a', '/', ', ', '2015', 'ISBN ', NUL, '[adresse retirée]', '.', 'O', 'fax: ', '00', '8',
                                                             ' at ', ' dot ', '[at]', '(dot)', '(a)', 'com', 'ab', '➔', '1800', 'mail: ']
    changes = 0
    for _ in range(40_000):
        t = ''.join(morceaux[i] for i in rng.integers(len(morceaux), size=int(rng.integers(2, 14))))
        x = po.titre_montre(t)
        assert po.titre_montre(x) == x and (x == t or po.AROBASE_OCTETS.search(t.encode()) or po.CHIFFRES_OCTETS.search(t.encode())), t      # le filtre rapide n'en manque aucun
        changes += x != t
    assert changes > 400


@pytest.mark.parametrize('motif', ['1', '1 ', '+1', '1-', '(1', 'tel ', 'tel 1', 'tel. 303-', '303-555-', '+1 303 555 01', 'call 0', 'ISBN 1', '0303 ', '1/', '800-', '(303) ', 'a1', '. 1', '08', '+1 303 555 0100 ',
                                   'x dot y at ', ' at ab dot ', 'ab@ab. ', 'ab @ab .', 'ab(a)', 'mail: ab@ ', 'dot_', '1.8.0.0.', '1➔800➔', '1800/555/', '_1800'], ids=repr)
def test_un_titre_hostile_ne_prend_pas_de_temps(motif):
    """Seize fois plus long : seize fois plus de temps, pas 256. La limite est entre les deux, à quatre fois l'un et l'autre : une machine chargée n'y change rien. Sinon un seul
    titre arrêterait la construction, ou la demande de celui qui le cherche."""
    def duree(n):
        t = (motif * (n // len(motif) + 1))[:n]
        return min(_chrono(lambda: po.titre_montre(t)) for _ in range(3))
    mesures = []
    while len(mesures) < 5 and not (mesures and mesures[-1][1] < 64 * max(mesures[-1][0], 0.002)):      # une machine occupée allonge parfois une mesure ; un vrai défaut se voit à chaque fois
        mesures.append((duree(10_000), duree(160_000)))
    assert mesures[-1][1] < 64 * max(mesures[-1][0], 0.002), mesures


def _chrono(faire):
    t = time.perf_counter()
    faire()
    return time.perf_counter() - t


def textes_de(dossier):
    """{table: tous ses textes} d'une édition."""
    L = po.Lecteur(dossier)
    return {t: [y for c, v in L.entiere(t).items() if dict(x[:2] for x in L.tables[t].champs)[c] == 'texte' for y in v.to_pylist() if y] for t in L.tables if any(x[1] == 'texte' for x in L.tables[t].champs)}


def test_l_edition_n_a_aucune_adresse_mail(monde):
    """La source en a ; l'édition dit combien de titres ont changé. La carte et l'édition ne diffèrent que par là."""
    source = [titre(w, None) for w in JUGE]
    n = sum('@' in (t or '') for t in source)
    assert n > 60 and po.lire_racine(la()).valeurs['titres_sans_adresse'] == n
    lus = textes_de(la())
    assert not any(re.search('@', t) for l in lus.values() for t in l) and sum('[adresse retirée]' in t for t in lus['titres']) == n
    w = next(w for w in sorted(JUGE) if '@' in (titre(w, None) or ''))
    assert po.difference({'t': titre(w, None)}, {'t': titre(w)}) == '' != po.difference({'t': titre(w)}, {'t': titre(w, None)})
    assert po.difference({'t': titre(w, None)}, {'t': titre(w) + '.'})


# ---------------------------------------------------------------- même réponse que la carte entière
@pytest.mark.parametrize('operation', OPERATIONS)
def test_l_edition_repond_comme_la_carte(monde, operation):
    """La même réponse partout, au champ « edition » et à la preuve près."""
    b = po.comparer('essai', 120, 3, (operation,))[operation]
    assert dict(b) == {'identique': 120}


def test_le_comparateur_voit_une_reponse_fausse(monde, E):
    """Le juge des essais, jugé : un nombre, un ordre, un titre faux ou un champ qui manque ne passent pas."""
    vrai, x = demander(monde, *LIEN), demander(E, *LIEN)
    assert po.difference(vrai, x) == '' and vrai['n'] > 8
    for change in (lambda r: r.update(n=r['n'] + 1), lambda r: r['exemples'].reverse(), lambda r: r['exemples'][0].update(titre='autre'), lambda r: r.pop('jusqua'),
                   lambda r: r.update(exemples=[]), lambda r: r.update(exemples=None), lambda r: r['exemples'].pop(), lambda r: r.update(premiere_annee=None),
                   lambda r: r.update(avertissement='autre chose')):
        faux = json.loads(po.en_json(x))
        change(faux)
        assert po.difference(vrai, faux)


def test_le_comparateur_reprend_son_journal(monde, tmp_path):
    f = str(tmp_path / 'j.jsonl')
    a = po.comparer('essai', 12, 5, ('lien',), f)
    lignes = open(f, encoding='utf-8').read().splitlines()
    assert len(lignes) == 12 and all(json.loads(l)['verdict'] == 'identique' and json.loads(l)['octets'] > 0 for l in lignes)
    assert po.comparer('essai', 15, 5, ('lien',), f)['lien']['identique'] == 15 and a['lien']['identique'] == 12
    assert len(open(f, encoding='utf-8').read().splitlines()) == 15


def test_l_edition_contre_un_compte_independant(E):
    """Des milliers de couples, contre le compte fait en Python simple : années, exemples, et zéro seulement quand c'est zéro."""
    qui, vus = noms(E), collections.Counter()
    for a in range(0, E.NN, 3):
        for b in range(a + 1, E.NN, 5):
            commun = PORTEURS[qui[a]] & PORTEURS[qui[b]]
            ans, ex = E.en_commun(a, b)
            assert sorted(ans.tolist()) == sorted(JUGE[w][1] for w in commun) and E.direct(a, b)['n_direct'] == len(commun)
            tri = sorted(commun, key=lambda w: (-JUGE[w][2], w))[:5]
            tri += [w for w in sorted(commun, key=lambda w: (JUGE[w][1], -JUGE[w][2], w))[:3] if w not in tri]
            assert [(int(x['id'][1:]), x['titre'], x['cites']) for x in ex] == [(w, titre(w), JUGE[w][2]) for w in tri]
            vus['zéro' if not commun else 'compte'] += 1
    assert min(vus['zéro'], vus['compte']) > 100


def test_comptes_a_chaque_date(monde, E):
    """En tout, avant une date, après : chaque notion contre toutes les autres, comme la carte ; une publication sans année n'est ni avant ni après."""
    C, sans = np.arange(E.NN), 0
    for x in range(E.NN):
        autres = C[C != x]
        for Y in (None,) + lr.COUPURES:
            a, b = E.comptes_exacts(x, autres, Y), monde.comptes_exacts(x, autres, Y)
            assert a.keys() == b.keys() and all((a[k] == b[k]).all() for k in a), (x, Y)
            assert (E.compte_graphe(x, autres, Y) == monde.compte_graphe(x, autres, Y)).all()
            sans += int((a['total'] - a['avant'] - a['apres']).sum()) if Y else 0
    assert sans > 100


def test_les_voisins_les_plus_forts_dans_l_ordre(monde, E):
    """L'ordre recalculé à la lecture est celui de la carte, ligne par ligne et à chaque date ; ce qu'il ne sait pas départager est gardé tel quel."""
    for Y in ('tout',) + lr.COUPURES:
        for x in range(E.NN):
            assert (E.sq[Y][x] == monde.sq[Y][x]).all()
    assert (E.sq_n[np.arange(E.NN)] == np.asarray(monde.sq_n)).all()
    with pytest.raises(SystemExit, match='figé'):                # une date jamais figée : refus, pas une liste
        E.sq[2016]


def test_ordre_garde_tel_quel(monde, ailleurs, monkeypatch):
    """Une carte dont l'ordre des voisins ne se recalcule pas (deux places échangées) : l'édition rend cet ordre-là."""
    vrai = lr.Graphe
    echange = {Y: np.array(monde.sq[Y]) for Y in ('tout',) + lr.COUPURES}
    for sq in echange.values():
        x = np.flatnonzero(sq[:, 2] != lr.VIDE)[::2]
        sq[x, 0], sq[x, 2] = sq[x, 2], sq[x, 0].copy()

    class Autre(vrai):
        def __init__(self):
            super().__init__()
            self.sq = echange
    monkeypatch.setattr(lr, 'Graphe', Autre)
    po.construire('ordre')
    monkeypatch.setattr(lr, 'Graphe', vrai)
    G = po.ouvrir(lr, la('ordre'))
    assert G.lecteur.tables['ordres'].nombre > 100
    for Y, sq in echange.items():
        assert (G.sq[Y][np.arange(G.NN)] == sq).all() and (sq != np.asarray(monde.sq[Y])).any()
    gc.collect()


# ---------------------------------------------------------------- preuve
def test_preuve_rejouee(E):
    """La même demande sur la même édition : la même empreinte ; une réponse retouchée ou une édition absente se voient."""
    for d in (LIEN, ['absents', 'T33', '--k', '5', '--taille-min', '3', '--loin'], VOISINS, ['chaine', 'Topic energy', 'T77'], ['trouver', 'notion', '--k', '3'], ['absents', 'T11', '--taille-min', '3', '--fige', '2018']):
        r = demander(E, *d)
        p = r['preuve']
        assert p['demande'] == d and p['edition'] == po.empreinte(open(os.path.join(la(), 'racine.txt'), 'rb').read()) == E.racine.empreinte
        sans = {k: v for k, v in r.items() if k != 'preuve'}
        assert p['reponse'] == po.empreinte(json.dumps(sans, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=lambda o: o.item()).encode('utf-8'))
        j = json.loads(po.en_json(r))
        x = po.rejouer(j)
        assert x['verdict'] == 'identique' and json.loads(po.en_json(x['reponse'])) == j                 # les lectures aussi
        assert po.rejouer(j['preuve'])['verdict'] == 'identique'
        assert po.rejouer({**p, 'reponse': '0' * 32})['verdict'] == 'différente'
        assert po.rejouer({**p, 'edition': '0' * 32})['verdict'] == 'impossible'
        assert po.rejouer({**p, 'edition': '0' * 32})['cause'] == 'absente'
    for faux in ({'preuve': {**p, 'demande': ['construire']}}, {**p, 'demande': []}, {**p, 'demande': [1]}, {**p, 'edition': 3}, [], 'x', None):
        assert po.rejouer(faux)['verdict'] == 'impossible' and po.rejouer(faux)['cause'] == 'refusée'


def test_preuve_d_un_inconnu(E, tmp_path, monkeypatch, capsys):
    """Seules les demandes de lecture de la liste passent ; le reste n'atteint pas liens_reels.py. Ce que la machine n'a pas n'est pas la faute de la preuve."""
    p = demander(E, *LIEN)['preuve']
    vraie, lancees = lr.principal, []
    monkeypatch.setattr(lr, 'principal', lambda d, G=None: lancees.append(d) or vraie(d, G))
    for d in (['construire'], ['etat'], ['lien', 'a'], ['lien', 'a', 'b', 'c'], ['lien', 'a', 'b', '--k', '3'], ['lien', '-h', 'a'], ['absents', 'T33', '--fils-lecture', '32'], ['absents', 'T33', '--k'],
              ['absents', 'T33', '--k', '1001'], ['absents', 'T33', '--k', '-1'], ['absents', 'T33', '--k', '3', '--k', '4'], ['absents', 'T33', '--k=3'], ['absents', 'T33', '--tail', '3'],
              ['absents', 'T33', '--score', 'x'], ['absents', 'T33', '--attendu-min', 'inf'], ['absents', 'T33', '--champ', '--loin'], ['voisins', 'x' * 2001], ['voisins', None], ['trouver'],
              ['flux', 'a', 'b', 'c'], ['flux'], ['cite', 'W1', 'W2'], ['absents_cit', 'T33', '--score', 'aa'], ['absents_cit', 'T33', '--absence', 'x'], ['epreuve_cit'], 'lien', {'commande': 'etat'}, {'commande': 'chercher', 'textes': ['x'], 'relire': 100}):
        r = po.rejouer({**p, 'demande': d, 'vecteurs': []})
        assert r['verdict'] == 'impossible' and (r['cause'] == 'refusée' or isinstance(d, dict)), (d, r)       # un objet : cette édition n'a pas de moteur
    assert lancees == [] and 'COSMOS_PORTABLE' not in os.environ
    assert all(po._permise(d) for d in (['absents', '--k', '3', '--loin', '--', '-x'], ['absents', 'T33', '--attendu-min', '0.5', '--fige', '2018', '--type', 'mot', '--champ', 'Energy'], ['lien', '--', '-a', '--b'],
                                               ['flux', 'a'], ['flux', 'a', 'b', '--k', '3'], ['cite', 'W1'], ['absents_cit', 'T33', '--absence', 'faux', '--loin']))
    monkeypatch.setattr(lr, 'principal', lambda d, G=None: po.impossible('le dépôt ne répond pas'))
    assert po.rejouer(p) == {'verdict': 'impossible', 'cause': 'absente', 'raison': 'le dépôt ne répond pas'}
    monkeypatch.setattr(lr, 'principal', lambda d, G=None: 1 / 0)
    f = tmp_path / 'preuve.json'
    f.write_bytes(po.en_json(p))
    capsys.readouterr()
    assert po.principal(['rejouer', str(f)]) == 2 and json.loads(capsys.readouterr().out)['cause'] == 'absente'      # jamais 1, qui veut dire « différente »
    arrets = []
    monkeypatch.setattr(po.os, '_exit', arrets.append)
    monkeypatch.setattr(lr, 'principal', lambda d, G=None: time.sleep(0.5) or vraie(d, G))
    capsys.readouterr()
    po.principal(['rejouer', str(f), '--secondes', '0.1'])
    r = json.loads(capsys.readouterr().out.splitlines()[0])
    assert arrets == [2] and r['cause'] == 'absente' and 'pas fini en 0.1 secondes' in r['raison']


def test_les_lectures_ne_dependent_pas_de_ce_qui_precede(E):
    """La même demande, seule ou après d'autres : les mêmes lectures, donc la même preuve."""
    demandes = [LIEN, ABSENTS, VOISINS, LIEN, ['voisins', 'Topic finance'], LIEN, ABSENTS]
    suite = [demander(E, *d)['preuve'] for d in demandes]
    assert suite == [demander(po.ouvrir(lr, la()), *d)['preuve'] for d in demandes] and suite[0] == suite[3] == suite[5]


def test_un_juge_n_a_besoin_que_des_blocs_de_la_liste(E, ailleurs, tmp_path):
    """Tout ce qui n'est ni dans la base ni dans la liste des lectures est effacé : la preuve se rejoue quand même ; une autre demande est refusée."""
    source, r = E.dossier, E.racine
    for d in (LIEN, ABSENTS, VOISINS, FLUX, FLUX_SEUL, LUS, ['cite', 'W%d' % PUBLICATIONS[0][0]]):
        p = demander(E, *d)['preuve']
        liste = po.liste_lectures(r, E.lecteur.lectures())
        assert po.empreinte(liste) == p['lectures']['liste'] and p['lectures']['nombre'] == liste.count(b'\n') > 0
        shutil.copytree(source, ailleurs / 'essai', dirs_exist_ok=True)
        base = {r.fichiers[k][0] for k in r.de_la_base()}
        for nom, octets, _ in r.fichiers.values():
            if nom not in base:
                (ailleurs / 'essai' / nom).write_bytes(bytes(octets))
        for l in liste.decode().splitlines():
            nom, a, n, e = l.split(' ')
            with open(os.path.join(source, nom), 'rb') as f, open(ailleurs / 'essai' / nom, 'r+b') as g:
                f.seek(int(a))
                g.seek(int(a))
                g.write(f.read(int(n)))
        assert po.rejouer(p, str(tmp_path / 'lectures.txt'))['verdict'] == 'identique' and (tmp_path / 'lectures.txt').read_bytes() == liste
        autre = demander(po.ouvrir(lr, str(ailleurs / 'essai')), 'lien', 'T55', 'T66')
        assert set(autre) == {'erreur'} and 'bloc différent' in autre['erreur']
        gc.collect()


def test_nom_qui_commence_par_un_tiret(E):
    r = lr.lien('-omics', 'T11', G=E)
    assert r['preuve']['demande'] == ['lien', '--', '-omics', 'T11'] and po.rejouer(r)['verdict'] == 'identique'
    r = lr.absents('-omics', k=3, taille_min=2, G=E)
    assert r['preuve']['demande'] == ['absents', '--k', '3', '--taille-min', '2', '--', '-omics'] and po.rejouer(r)['verdict'] == 'identique'


# ---------------------------------------------------------------- les lots
def sans_citations(dossier):
    """La même édition, avant que ce lot lui soit ajouté."""
    shutil.copytree(la(), dossier)
    (dossier / 'racine.txt').write_bytes(list(po.lire_racine(str(dossier)).d_avant())[1].octets)
    return str(dossier)


def ajouter_un_lot(dossier, lot='seize_voisins'):
    t = po.Ecrire(str(dossier), lot, 'x:u32:ecarts')
    t.ajouter(np.arange(10_000) * 3)
    t.clore()
    e = po.sceller(str(dossier), lot, {'essai_' + lot: 7}, (lot,), (dossier / 'racine.txt').read_bytes())
    os.remove(dossier / (lot + '.plan.npz'))
    return e


def fichiers_bons(dossier):
    """Chaque fichier a son empreinte. (« verifier » lit aussi ce qu'ils disent : ces lots-là sont inventés, il les refuse.)"""
    return all(po.empreinte_fichier(os.path.join(dossier, f)) == e for f, _, e in po.lire_racine(dossier).fichiers.values())


def test_un_lot_ajoute_ne_perime_aucune_preuve(E, ailleurs):
    """Les blocs déjà là ne bougent pas, l'édition change d'empreinte, et une preuve d'avant se rejoue sur la nouvelle."""
    entiere, d = E.dossier, ailleurs / 'essai'
    shutil.copytree(entiere, d)
    (d / 'racine.txt').write_bytes(list(E.racine.d_avant())[1].octets)
    E = po.ouvrir(lr, str(d))
    avant, p = E.racine, [demander(E, *d)['preuve'] for d in (LIEN, ABSENTS)]
    ajoutes = [ajouter_un_lot(d, lot) for lot in po.LOTS[1:]]
    e3, r = ajoutes[-1], po.lire_racine(str(d))
    assert len({avant.empreinte, *ajoutes}) == len(po.LOTS) and [x.empreinte for x in r.d_avant()] == ajoutes[::-1] + [avant.empreinte] and r.octets.startswith(avant.octets)
    assert all(r.fichiers[k] == v for k, v in avant.fichiers.items()) and list(r.lots) == list(po.LOTS)
    assert 'il manque sens, mots, citations, seize voisins' in avant.dire() and r.dire().endswith('(entière)')
    assert po.Lecteur(str(d)).entiere('citations')['x'].tolist() == list(range(0, 30_000, 3))
    for x in p:
        assert po.rejouer(x)['verdict'] == 'identique'
    neuve = demander(po.ouvrir(lr, str(d)), *LIEN)
    assert neuve['preuve']['edition'] == e3 and po.rejouer(neuve)['verdict'] == 'identique' and 'entière' in neuve['edition']
    assert neuve['preuve']['lectures'] == p[0]['lectures'] and fichiers_bons(str(d))


# ---------------------------------------------------------------- comme on s'en sert
def lancer(programme, *args, **env):
    """Un vrai processus, sans réglage de langue ni d'encodage hérité."""
    e = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'COSMOS', 'LC_', 'LANG'))}
    return subprocess.run([sys.executable, os.path.join(ICI, programme), *args], capture_output=True, env={**e, **env}, timeout=120)


def test_memes_octets_dans_un_autre_processus(monde, tmp_path):
    """La commande de tous les jours, avec la seule édition : du JSON en UTF-8, une ligne, sans chemin ; deux lancements, deux dossiers : mêmes octets."""
    ailleurs = tmp_path / 'un autre dossier é'
    shutil.copytree(la(), ailleurs)
    for d in (['lien', '价格', 'T33'], ['absents', 'économie', '--taille-min', '3']):
        a = lancer('liens_reels.py', *d, COSMOS_PORTABLE=la())
        b = lancer('liens_reels.py', *d, COSMOS_PORTABLE=str(ailleurs), PYTHONIOENCODING='cp1252')
        assert a.returncode == 0, a.stderr.decode('utf-8', 'replace')
        assert a.stdout == b.stdout and a.stdout.count(b'\n') == 1 and b'\r' not in a.stdout
        r = json.loads(a.stdout.decode('utf-8'))
        assert r['edition'].startswith('édition portable « essai »') and str(tmp_path) not in a.stdout.decode('utf-8')
        assert r['preuve']['demande'] == d
    # K_SQ vaut 100 dans un vrai processus et 10 ici : seule la phrase « lecture » le montre, donc on ne compare pas à demander()


def test_ce_que_l_edition_ne_couvre_pas_est_refuse(monde, tmp_path):
    """Une machine qui n'a que l'édition : une commande qui lit autre chose le dit, jamais une liste vide, et n'écrit rien."""
    os.makedirs(tmp_path / 'cosmos')
    for f in ('liens_reels.py', 'portable.py', 'outils.py', 'reglages.json'):
        shutil.copy(os.path.join(ICI, f), tmp_path / 'cosmos')
    seule = str(tmp_path / 'cosmos' / 'liens_reels.py')
    sans = sans_citations(tmp_path / 'cosmos' / 'sans')
    for env, mot in (({'COSMOS_PORTABLE': la()}, 'pas encore dans cette édition'), ({'COSMOS_PORTABLE': sans}, 'pas encore dans cette édition'), ({}, 'aucune donnée du cosmos')):
        for d in {la(): (['epreuve'],), sans: (['flux', 'T11', 'T22'], ['cite', 'W1000'], ['citee', 'W1000'], ['absents_cit', 'T11'])}.get(env.get('COSMOS_PORTABLE'), (LIEN, ['cite', 'W1000'])):
            r = lancer(seule, *d, **env)
            assert r.returncode == 1 and r.stdout == b''
            e = json.loads(r.stderr.decode('utf-8'))
            assert e['pas_dans_cette_edition'] and e['erreur'].startswith(mot)
    assert os.listdir(tmp_path) == ['cosmos']


def test_les_donnees_completes_passent_d_abord(monde, monkeypatch):
    assert not hasattr(lr.ouvrir(), 'racine')
    monkeypatch.setenv('COSMOS_PORTABLE', la())
    assert lr.ouvrir().nom == 'essai'
    monkeypatch.delenv('COSMOS_PORTABLE')
    monkeypatch.setattr(lr, 'SORTIE', os.path.join(lr.SORTIE, 'nulle_part'))
    r = lr.lien('T11', 'T22')
    assert r['edition'].startswith('édition portable « essai »') and r['n'] == len(PORTEURS['T11'] & PORTEURS['T22'])


def test_sans_edition(ailleurs, capsys):
    assert po.ouvrir(lr) is None and not po.tailles() and not po.verifier()
    assert po.principal(['--help']) == 0 and not ailleurs.exists() and 'installer ADRESSE' in capsys.readouterr().out


def test_les_commandes(E, tmp_path, capsys):
    """tailles, verifier, rejouer et comparer, comme on les tape ; le code de sortie dit le verdict."""
    r = demander(E, *LIEN)
    f, l = tmp_path / 'preuve.json', tmp_path / 'lectures.txt'
    capsys.readouterr()
    for quoi, code_ in ((r, 0), ({**r['preuve'], 'reponse': '0' * 32}, 1), ({**r['preuve'], 'edition': '0' * 32}, 2)):
        f.write_bytes(po.en_json(quoi))
        assert po.principal(['rejouer', str(f), '--lectures', str(l)]) == code_
        assert json.loads(capsys.readouterr().out)['verdict'] == ('identique', 'différente', 'impossible')[code_]
    assert po.empreinte(l.read_bytes()) == r['preuve']['lectures']['liste']
    f.write_text('bonjour')
    pytest.raises(SystemExit, po.principal, ['rejouer', str(f)])
    assert po.principal(['tailles']) == po.principal(['verifier']) == 0 and E.racine.empreinte in capsys.readouterr().out
    assert po.principal(['comparer', 'essai', '--demandes', '6', '--operations', 'lien,voisins']) == 0
    assert json.loads(capsys.readouterr().out) == {'lien': {'identique': 6}, 'voisins': {'identique': 6}}


# ---------------------------------------------------------------- construire
def test_construire_reprend_ou_il_s_est_arrete(monde, ailleurs, monkeypatch):
    """Coupé en route, le travail fini n'est pas refait ; mêmes données, mêmes octets : l'empreinte ne dépend ni du dossier ni de l'heure."""
    attendue, vrai = po.lire_racine(os.path.join(os.path.dirname(os.path.dirname(lr.SORTIE)), '..', 'editions', 'essai')).empreinte, po._titres

    def coupure(*a):
        raise KeyboardInterrupt
    monkeypatch.setattr(po, '_titres', coupure)
    pytest.raises(KeyboardInterrupt, po.construire, 'essai')
    gc.collect()
    d = ailleurs / 'essai.en_cours'
    assert not (ailleurs / 'essai').exists() and not (d / 'racine.txt').exists() and not po.editions()
    avant = {f: os.stat(d / f).st_mtime_ns for f in os.listdir(d) if f.endswith('.bin')}
    monkeypatch.setattr(po, '_titres', vrai)
    for x in ('_publications', '_listes', '_liens', '_forts', '_notions'):
        monkeypatch.setattr(po, x, coupure)
    po.construire('essai')
    assert len(avant) > 10 and avant == {f: os.stat(ailleurs / 'essai' / f).st_mtime_ns for f in avant}
    assert po.lire_racine(la()).empreinte == attendue and not [x for x in os.listdir(la()) if 'tmp' in x or 'plan' in x]
    assert 'existe déjà' in str(pytest.raises(SystemExit, po.construire, 'essai').value)
    pytest.raises(SystemExit, po.construire, '../dehors')


def test_les_voisins_reprennent_tranche_par_tranche(monde, ailleurs, monkeypatch):
    """Coupé à n'importe quel moment, le long calcul ne refait que la tranche en cours, et les octets sont les mêmes que d'une traite."""
    attendue, compter, faites = po.lire_racine(os.path.join(os.path.dirname(os.path.dirname(lr.SORTIE)), '..', 'editions', 'essai')).empreinte, po._voisins_comptes, []

    def essayer(quand, ou):
        def couper(*a):
            if len(faites) == quand and ou == 'avant':
                raise KeyboardInterrupt
            faites.append(a[-2:])
            return compter(*a)
        ajouter = po.Ecrire.ajouter

        def ajouter_coupe(self, *c):
            ajouter(self, *c)
            if self.nom == 'dates' and len(faites) == quand and ou == 'apres':       # les deux tables ont écrit, l'état n'est pas noté
                raise KeyboardInterrupt
        with monkeypatch.context() as mp:
            mp.setattr(po, '_voisins_comptes', couper)
            mp.setattr(po.Ecrire, 'ajouter', ajouter_coupe)
            pytest.raises(KeyboardInterrupt, po.construire, 'essai')
        gc.collect()
        with open(max((ailleurs / 'essai.en_cours').glob('liens_*.bin'), default=ailleurs / 'essai.en_cours' / 'rien.bin'), 'ab') as f:
            f.write(b'un bloc a moitie ecrit')
    essayer(0, 'avant'), essayer(1, 'apres'), essayer(4, 'avant'), essayer(9, 'apres')
    assert len(faites) == 9 and len(set(faites)) == 8            # une seule tranche refaite ; la dernière le sera au lancement suivant
    assert po.construire('essai', 'dates') == str(ailleurs / 'essai.en_cours') and po.faite(str(ailleurs / 'essai.en_cours'), 'liens', 'dates') and not po.editions()
    assert "pas de table" in str(pytest.raises(SystemExit, po.construire, 'essai', 'rien').value)
    po.construire('essai')
    assert po.lire_racine(la()).empreinte == attendue


def test_construire_attend_et_s_arrete_quand_il_faut(monde, ailleurs, tmp_path, monkeypatch, capsys):
    """Une partie ou une pause demandée : il attend, puis reprend. Trop peu de mémoire libre : il s'arrête et le dit. Une carte changée en route : il refuse."""
    f = tmp_path / 'pause'
    f.write_text('')
    with monkeypatch.context() as mp:
        mp.setattr(lr, 'DRAPEAU_JEU', str(f))
        mp.setattr(po.time, 'sleep', lambda s: f.unlink())
        po._patienter(lr)
    assert not f.exists() and 'je reprends' in capsys.readouterr().err
    with monkeypatch.context() as mp:
        mp.setattr(po, 'LIBRE_MIN', 1e18)
        assert 'reprend où j' in str(pytest.raises(SystemExit, po.construire, 'essai').value)
    for limite, dit in (((3000, 1000), 'fichier trop gros'), ((10 ** 9, 3), 'fichiers : l\'édition ne pourrait pas être déposée')):       # ce qu'un hébergeur ne prendrait pas se voit dès la première étape
        with monkeypatch.context() as mp:
            mp.setattr(po, 'HEBERGE', limite)
            assert dit in str(pytest.raises(SystemExit, po.construire, 'essai').value) and not po.editions()
    po.construire('essai', 'publications')
    s = os.stat(lr.GARDES)
    os.utime(lr.GARDES)
    try:
        assert 'gardes_ids.npy' in str(pytest.raises(SystemExit, po.construire, 'essai').value) and not po.editions()
    finally:
        os.utime(lr.GARDES, ns=(s.st_atime_ns, s.st_mtime_ns))   # la même carte sert aux essais suivants


def test_construire_lot_par_lot(monde, ailleurs):
    """Arrêtée après un lot, l'édition se lit et prouve ; le lancement suivant ajoute le reste sans refaire une table, et finit sur la même édition que d'une traite."""
    attendue = po.lire_racine(os.path.join(os.path.dirname(os.path.dirname(lr.SORTIE)), '..', 'editions', 'essai'))
    d = ailleurs / 'essai.en_cours'
    assert po.construire('essai', jusqua='mots') == str(d) and list(po.lire_racine(str(d)).lots) == ['socle'] and not po.faite(str(d), 'cite') and not po.editions()
    E = po.ouvrir(lr, str(d))
    p, avant = demander(E, *LIEN)['preuve'], {f: os.stat(d / f).st_mtime_ns for f in os.listdir(d) if f.endswith('.bin') and not f.startswith('table_')}
    assert 'pas encore dans cette édition' in demander(E, *FLUX)['erreur']
    del E
    gc.collect()
    po.construire('essai')
    r = po.lire_racine(la())
    assert r.octets == attendue.octets and p['edition'] in [x.empreinte for x in r.d_avant()] and po.rejouer(p)['verdict'] == 'identique'
    assert len(avant) > 10 and avant == {f: os.stat(ailleurs / 'essai' / f).st_mtime_ns for f in avant}


@pytest.mark.parametrize('quand', [0, 12, 25, -1])
def test_construire_s_arrete_avant_de_remplir_le_disque(monde, ailleurs, monkeypatch, quand):
    """D'autres écrivent sur le même disque : sous la borne, il s'arrête et le dit, ne laisse aucun gros fichier provisoire, et reprend une fois la place revenue."""
    vues, vrai = [], shutil.disk_usage
    if quand < 0:                                                # au tout dernier regard
        with monkeypatch.context() as mp:
            mp.setattr(po, 'EDITIONS', str(ailleurs) + '_avant')
            mp.setattr(po, '_de_la_place', lambda d: vues.append(os.path.exists(d + '/titres_000.tmp.arrow') and not os.path.exists(d + '/titres_00.bin')))
            po.construire('essai')
        quand = len(vues) - 1
        assert quand > 25 and any(vues)                          # il regarde aussi pendant que les titres se rangent en vrac, avant leur premier bloc
        vues.clear()

    def place(d):
        vues.append(d)
        return types.SimpleNamespace(free=20e9 if len(vues) <= quand else 14e9)
    with monkeypatch.context() as mp:
        mp.setattr(po, 'DISQUE_MIN', 15e9)
        mp.setattr(po.shutil, 'disk_usage', place)
        assert 'moins de 15 Go libres' in str(pytest.raises(SystemExit, po.construire, 'essai').value)
    gc.collect()
    d = ailleurs / 'essai.en_cours'
    assert len(vues) == quand + 1 and set(vues) == {str(d)} and not list(d.glob('*.arrow')) and not (d / 'racine.txt').exists() and shutil.disk_usage is vrai
    po.construire('essai')
    assert po.lire_racine(la()).octets == po.lire_racine(os.path.join(os.path.dirname(os.path.dirname(lr.SORTIE)), '..', 'editions', 'essai')).octets


def test_une_carte_qui_se_contredit_ne_donne_pas_d_edition(monde, ailleurs, monkeypatch):
    """Les voisins sont recomptés dans les publications : un graphe qui dit autre chose arrête la construction."""
    vrai = lr.Graphe

    class Faux(vrai):
        def __init__(self):
            super().__init__()
            self.n = np.array(self.n)
            self.n[len(self.n) // 2] += 1
    monkeypatch.setattr(lr, 'Graphe', Faux)
    assert 'différents du graphe' in str(pytest.raises(SystemExit, po.construire, 'essai').value)
    assert not po.editions()
    gc.collect()


def test_des_citations_qui_se_contredisent_ne_donnent_pas_d_edition(monde, ailleurs, monkeypatch):
    """« Qui cite » doit dire les mêmes couples que « ce que cite » : un seul couple changé arrête la construction ; l'ordre, lui, ne compte pas."""
    vrai = np.load(os.path.join(lr.CIT, 'citee.npy'))
    ptr, charger = np.load(os.path.join(lr.CIT, 'citee_ptr.npy')), np.load
    i = int(np.flatnonzero(np.diff(ptr) > 1)[0])
    a, b = int(ptr[i]), int(ptr[i + 1])
    faux, tourne = vrai.copy(), vrai.copy()
    faux[a] = next(x for x in range(len(ptr) - 1) if x not in vrai[a:b])
    tourne[a:b] = vrai[a:b][::-1]
    rang = np.arange(len(ptr) - 1, dtype=np.uint32)
    for x, bon in ((faux, False), (tourne, True)):
        monkeypatch.setattr(np, 'load', lambda f, *k, **n: x if str(f).endswith('citee.npy') else charger(f, *k, **n))
        d = ailleurs / str(bon)
        os.makedirs(d)
        if not bon:
            assert 'mêmes couples' in str(pytest.raises(SystemExit, po._citations, lr, monde, str(d), rang).value)
        else:
            po._citations(lr, monde, str(d), rang)
        monkeypatch.setattr(np, 'load', charger)
        assert [po.faite(str(d), t) for t in po.CITEES] == [bon] * 4


# ---------------------------------------------------------------- un dépôt de fichiers, sur 127.0.0.1
class Serveur:
    """Un dépôt de fichiers qui sert des plages, comme ceux qu'on trouve gratuitement : noms à plat, renvoi vers une autre adresse, qui expire ;
    deux plages dans une demande sont refusées. panne : ce qu'il fait de travers."""

    def __init__(self, dossier, panne=None):
        import http.server
        moi, self.dossier, self.panne, self.journal, self.jeton, self.verrou = self, str(dossier), panne, [], 0, threading.Lock()
        self.en_cours = self.pointe = 0
        self.horloge, self.ferme_jusqua = None, 0

        class Reponse(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def rendre(self, code_, corps=b'', **entetes):
                self.send_response(code_)
                for k, v in entetes.items():
                    self.send_header(k.replace('_', '-'), v)
                self.send_header('Content-Length', str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def do_GET(self):
                with moi.verrou:
                    moi.journal.append((self.path, self.headers.get('Range'), dict(self.headers)))
                    moi.en_cours += 1
                    moi.pointe = max(moi.pointe, moi.en_cours)
                    n = len(moi.journal)
                try:
                    if moi.panne == 'lent':
                        threading.Event().wait(0.01)
                    self.servir(n)
                finally:
                    with moi.verrou:
                        moi.en_cours -= 1

            def servir(self, n):
                plage = self.headers.get('Range')
                if moi.panne in ('attendre', 'attendre longtemps', 'attendre une fois'):
                    longtemps = {'attendre': '30', 'attendre longtemps': '600', 'attendre une fois': '7'}[moi.panne]
                    moi.panne = None if moi.panne == 'attendre une fois' else moi.panne
                    return self.rendre(429, Retry_After=longtemps)
                if moi.horloge and moi.horloge.monotonic() < moi.ferme_jusqua:
                    return self.rendre(429, Retry_After='7')
                if moi.panne == 'hoquet' and n % 3 == 1:
                    return self.rendre(502)
                if self.path.startswith('/depot/'):
                    return self.rendre(302, Location='/signe/%d/%s' % (moi.jeton, self.path[7:]))
                _, _, jeton, nom = self.path.split('/')
                if int(jeton) != moi.jeton:
                    return self.rendre(403)
                chemin = os.path.join(moi.dossier, nom)
                if moi.panne == 'absent' or not os.path.exists(chemin):
                    return self.rendre(404)
                with open(chemin, 'rb') as f:
                    tout = f.read()
                if moi.panne == 'sans plages':
                    return self.rendre(200, tout)
                if ',' in plage:
                    return self.rendre(501)
                a, b = (int(x) for x in plage[6:].split('-'))
                o = tout[a:b + 1]
                if moi.panne == 'abime':
                    o = bytes([o[0] ^ 1]) + o[1:]
                if moi.panne == 'coupe':
                    self.send_response(206)
                    self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, b, len(tout)))
                    self.send_header('Content-Length', str(len(o)))
                    self.end_headers()
                    self.wfile.write(o[:-1])
                    self.close_connection = True
                    return None
                return self.rendre(206, o, Content_Range='bytes %d-%d/%d' % (a, a + len(o) - 1, len(tout)))

        self.s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Reponse)
        self.s.daemon_threads = True
        self.adresse = 'http://127.0.0.1:%d/depot' % self.s.server_port
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.s.shutdown()
        self.s.server_close()


@pytest.fixture
def depot(monde):
    """Le dépôt d'essai. Après une panne, des lectures restent en vol dans les fils du lecteur : elles finissent ici, sinon elles feraient avancer l'horloge de l'essai suivant."""
    nes, naitre = [], po.Depot.__init__
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(po.Depot, '__init__', lambda self, *a, **k: (nes.append(self), naitre(self, *a, **k))[1])
        with Serveur(la()) as s:
            yield s
            for d in nes:
                if getattr(d, 'fils', None):
                    d.fils.shutdown(cancel_futures=True)
                po.retirer(d.carnet)                             # un refus retenu ne vaut que pour cet essai
    nes.clear()
    gc.collect()


@pytest.fixture
def loin(E, depot, ailleurs):
    """L'édition installée par la commande, base seulement : tout le reste est lu dans le dépôt."""
    G = po.ouvrir(lr, po.installer(depot.adresse, E.racine.empreinte))
    depot.journal.clear()
    return G


# ---------------------------------------------------------------- installer
def test_installer_la_base_puis_tout(E, depot, ailleurs, capsys):
    d = po.installer(depot.adresse, E.racine.empreinte)
    base = {E.racine.fichiers[k][0] for k in E.racine.de_la_base()}
    assert set(os.listdir(d)) == base | {'racine.txt', 'origine.json'} and len(base) < len(E.racine.fichiers) / 2
    assert po.verifier() and po.tailles() and 'de loin' in capsys.readouterr().out
    n = len(depot.journal)
    po.installer(depot.adresse, tout=True)                       # le reste ; la base n'est pas reprise
    assert not any(x in p for p, _, _ in depot.journal[n:] for x in base) and not os.path.exists(os.path.join(d, 'origine.json'))
    assert po.verifier() and demander(po.ouvrir(lr), *LIEN) == demander(E, *LIEN)
    for f in E.racine.fichiers.values():
        assert po.empreinte_fichier(os.path.join(d, f[0])) == f[2]


def test_installer_depuis_un_dossier(E, ailleurs):
    source = E.dossier
    assert 'ajouter --tout' in str(pytest.raises(po.InstallationImpossible, po.installer, source).value) and not po.editions()
    assert not list(ailleurs.rglob('*'))                         # dit avant de copier : le 24/12/2026, 443 Mo partaient d'abord
    assert po.verifier() is False
    po.installer(source, E.racine.empreinte, tout=True)
    assert po.verifier() and demander(po.ouvrir(lr), *ABSENTS) == demander(E, *ABSENTS)


def test_la_memoire_libre_se_lit_sans_psutil(monkeypatch, capsys):
    """Le guide ne demande pas psutil : sans lui, moteur.py plantait à l'ouverture sous Linux et macOS, et « construire » ne surveillait plus la mémoire."""
    import moteur as M
    assert M.ram_libre is po.ram_libre
    monkeypatch.setitem(sys.modules, 'psutil', None)
    assert M.ram_libre() > 1e8
    monkeypatch.setattr(po, 'open', lambda *a, **k: io.StringIO('MemTotal: 900 kB\nMemAvailable:   50 kB\n'), raising=False)
    assert M.ram_libre('posix') == 50 * 1024
    monkeypatch.setattr(po, 'open', lambda *a, **k: io.StringIO('MemTotal: 900 kB\n'))
    monkeypatch.setattr(M.os, 'sysconf', {'SC_PAGE_SIZE': 4096, 'SC_PHYS_PAGES': 7}.__getitem__, raising=False)
    po.dire_une_fois.cache_clear()
    capsys.readouterr()
    assert M.ram_libre('posix') == M.ram_libre('posix') == 7 * 4096
    assert capsys.readouterr().err.count('la mémoire libre ne se lit pas') == 1      # macOS : dit, une fois
    monkeypatch.setattr(po, 'ram_libre', lambda: 10)
    monkeypatch.setattr(po, 'LIBRE_MIN', 11)
    with pytest.raises(SystemExit, match='de mémoire libre : je m.arrête'):
        po._patienter(types.SimpleNamespace(DRAPEAU_JEU='', en_pause=lambda f: f))


def test_le_modele_de_langue_dit_la_memoire_qu_il_faut(monkeypatch):
    """Sur une machine trop petite, la demande est refusée avec une phrase, avant de charger quoi que ce soit."""
    import moteur as M
    charges, m = [], M.Moteur.__new__(M.Moteur)
    m._grand, m.pol = None, {'modele': 'cpu'}
    monkeypatch.setattr(M, 'charger_grand', lambda ou: charges.append(ou) or 'le modèle')
    monkeypatch.setattr(M, 'ram_libre', lambda: M.MEMOIRE_MODELE - 1)
    monkeypatch.delenv('COSMOS_MODELE_QUAND_MEME', raising=False)
    with pytest.raises(ValueError, match='modèle de langue qui prend 3.5 Go.*partir d.une publication.*à la personne d.en décider') as e:
        m.grand()
    assert len(str(e.value)) <= 400 and 'QUAND_MEME' not in str(e.value)      # SONDE coupe là ; et la phrase ne donne pas à un agent de quoi passer outre
    assert not charges
    monkeypatch.setenv('COSMOS_MODELE_QUAND_MEME', '1')
    monkeypatch.setenv('COSMOS_BAC', 'x')
    with pytest.raises(ValueError, match='à la personne'):       # un agent qui l'aurait posée
        m.grand()
    monkeypatch.delenv('COSMOS_BAC')
    assert m.grand() == 'le modèle' and m.grand() == 'le modèle' and charges == ['cpu']
    monkeypatch.delenv('COSMOS_MODELE_QUAND_MEME')
    for m._grand, m.pol, libre in ((None, {'modele': 'cuda'}, 0), (None, {}, M.MEMOIRE_MODELE)):          # sur la carte graphique, ou avec assez de place : rien ne change
        monkeypatch.setattr(M, 'ram_libre', lambda libre=libre: libre)
        assert m.grand() == 'le modèle'


def test_verifier_borne_sa_memoire_vive(E, monkeypatch, capsys):
    """Relire toute l'édition ne remplit pas la machine : les pages des fichiers comptent, sous Windows."""
    bornes = []
    monkeypatch.setattr(lr, 'borner_memoire', lambda *a: bornes.append(a))
    assert po.principal(['verifier']) == 0 and len(bornes) == 1


def test_installer_reprend_apres_une_coupure(E, depot, ailleurs, monkeypatch):
    """Ce qui est déjà reçu n'est pas redemandé ; tant que tout n'est pas là, l'édition n'est pas dite installée."""
    monkeypatch.setattr(po, 'PLAGE_MAX', 150)
    vrai, reste = po.Depot.plages, [12]

    def coupee(self, voulues):
        reste[0] -= 1
        if reste[0] == 0:
            raise KeyboardInterrupt
        return vrai(self, voulues)
    monkeypatch.setattr(po.Depot, 'plages', coupee)
    pytest.raises(KeyboardInterrupt, po.installer, depot.adresse)
    assert not po.editions()
    recus = sum(os.path.getsize(ailleurs / 'essai' / x) for x in os.listdir(ailleurs / 'essai') if x.endswith(('.bin', '.recu')) and not x.startswith('racine'))
    assert recus > 5000
    n = len(depot.journal)
    po.installer(depot.adresse)
    demandes = [tuple(int(x) for x in p[6:].split('-')) for u, p, _ in depot.journal[n:] if '/signe/' in u and 'racine' not in u]
    base = sum(E.racine.fichiers[k][1] for k in E.racine.de_la_base())
    assert sum(b - a + 1 for a, b in demandes) == base - recus and po.verifier()


def test_mauvais_depot_refuse(E, ailleurs, tmp_path):
    """Une racine retouchée, un fichier retouché, une autre édition que celle attendue, ou du même nom : refusés, et rien n'est dit installé."""
    d = tmp_path / 'depot'
    shutil.copytree(E.dossier, d)
    bonne, o = E.racine.empreinte, (d / 'racine.txt').read_bytes()
    assert 'autre édition' in str(pytest.raises(po.InstallationImpossible, po.installer, str(d), '0' * 32, True).value)
    (d / 'racine.txt').write_bytes(o + b'x')
    assert 'autre édition' in str(pytest.raises(po.InstallationImpossible, po.installer, str(d), bonne, True).value)
    assert 'édition refusée' in str(pytest.raises(po.InstallationImpossible, po.installer, str(d), None, True).value) and not ailleurs.exists()
    (d / 'racine.txt').write_bytes(o)
    f = d / 'listes_00.bin'
    bon = f.read_bytes()
    f.write_bytes(bon[:40] + bytes([bon[40] ^ 1]) + bon[41:])
    assert 'listes_00.bin : empreinte différente' in str(pytest.raises(po.InstallationImpossible, po.installer, str(d), bonne, True).value) and not po.editions()
    f.write_bytes(bon)
    po.installer(str(d), bonne, True)
    ici = (ailleurs / 'essai' / 'racine.txt').read_bytes()
    (d / 'racine.txt').write_bytes(o.replace(b'valeur seuil 1', b'valeur seuil 2'))
    assert 'une autre édition' in str(pytest.raises(po.InstallationImpossible, po.installer, str(d), None, True).value)
    assert (ailleurs / 'essai' / 'racine.txt').read_bytes() == ici == o and po.verifier()


def test_un_verrou_date_de_plus_tard_ne_bloque_pas(E, depot, ailleurs):
    """Vu avec le lanceur : l'horloge recule, le verrou d'un programme mort est daté de demain ; l'installation attendait sans fin."""
    nom, fois = E.racine.fichiers[1][0], []
    os.makedirs(ailleurs / 'essai')
    (ailleurs / 'essai' / (nom + '.verrou')).write_bytes(b'')
    os.utime(ailleurs / 'essai' / (nom + '.verrou'), (time.time() + 86400,) * 2)

    def suivi(faits, en_tout):
        fois.append(faits)
        assert fois[-20:] != [faits] * 20, 'il attend sans fin'
    assert po.installer(depot.adresse, None, True, suivi) == str(ailleurs / 'essai') and po.verifier()


def test_ecrire_attend_le_disque_avant_de_renommer(tmp_path, monkeypatch):
    """Une coupure de courant juste après ne laisse pas un fichier vide sous son nom."""
    fait, sync, remplacer = [], os.fsync, os.replace
    monkeypatch.setattr(po.os, 'fsync', lambda f: (fait.append(os.fstat(f).st_size), sync(f)))
    monkeypatch.setattr(po.os, 'replace', lambda a, b: (fait.append('nom'), remplacer(a, b)))
    po.ecrire(str(tmp_path / 'a' / 'x.txt'), b'12345')
    assert fait == [5, 'nom'] and (tmp_path / 'a' / 'x.txt').read_bytes() == b'12345'


def test_le_cache_sert_a_plusieurs_fils(tmp_path):
    """Vu avec le lanceur : dès qu'un second fil lisait un titre de loin, le cache était abandonné."""
    c, vus = po.Cache(str(tmp_path / 'cache.sqlite')), []

    def fil(k):
        c.garder([(k, a, b'%d %d' % (k, a)) for a in range(20)])
        vus.append([c.lire(k, a) for a in range(20)] == [b'%d %d' % (k, a) for a in range(20)] and c.lire(99, 1) == b'x')
        c.oublier(k, 3)
    c.garder([(99, 1, b'x')])
    fils = [threading.Thread(target=fil, args=(k,)) for k in range(8)]
    [f.start() for f in fils], [f.join() for f in fils]
    assert vus == [True] * 8 and c.b is not None and c.lire(5, 3) is None and c.lire(5, 4) == b'5 4'
    c.b.close()


def test_un_cache_mis_de_cote_pendant_qu_un_fil_ecrit(tmp_path):
    """Un fil attend son tour pour écrire ; un autre, qui avait le sien, tombe sur une panne et met le cache de côté."""
    c, fautes = po.Cache(str(tmp_path / 'cache.sqlite')), []

    def fil(f, *a):
        try:
            f(*a)
        except BaseException as e:
            fautes.append(repr(e))
    c.verrou.acquire()
    fils = [threading.Thread(target=fil, args=x) for x in ((c.garder, [(1, 0, b'x')]), (c.oublier, 1, 0), (c.lire, 1, 0))]
    [f.start() for f in fils]
    time.sleep(0.3)
    b, c.b = c.b, None
    c.verrou.release()
    [f.join() for f in fils]
    b.close()
    assert not fautes and c.lire(1, 0) is None


@pytest.mark.parametrize('page', ['cp850', 'cp437', 'cp1252', None, 'utf-8-sig', 'utf-8'])
def test_une_reponse_mise_en_fichier_par_la_console(page):
    """« > » de PowerShell 5.1 : vu le 24/12/2026 sous Windows 11, avec ces trois pages de code, puis avec une console en UTF-8 (None)."""
    juste = {'a': 'électricité — ‘green’ 量子 À Ý \u0301', 'b': [1, None]}
    octets = json.dumps(juste, ensure_ascii=False).encode() + b'\n'
    if page in ('utf-8', 'utf-8-sig'):
        o = octets.decode().encode(page)
    elif page:
        o = b'\xff\xfe' + ''.join(chr(x) if page == 'cp1252' and x in (0x81, 0x8d, 0x8f, 0x90, 0x9d) else bytes([x]).decode(page) for x in octets).replace('\n', '\r\n').encode('utf-16-le')
    else:
        o = octets.decode().encode('utf-16')
    assert po.lire_reponse(o) == juste
    for mot in ('énergie', 'électricité', 'prévision', 'réseau électrique'):      # un seul accent, toujours le même : une autre page de code saurait le lire, de travers
        o = json.dumps(mot, ensure_ascii=False).encode()
        for p in ('cp850', 'cp437', 'cp1252'):
            assert po.lire_reponse(b'\xff\xfe' + o.decode(p).encode('utf-16-le')) == mot
    for x in (b'\xff\xfe{', b'\xff', b'\xff\xfe' + 'pas du JSON'.encode('utf-16-le'), b''):
        with pytest.raises(ValueError):
            po.lire_reponse(x)


@pytest.mark.skipif(os.name != 'nt', reason='PowerShell 5.1 est celui de Windows')
def test_une_preuve_ecrite_par_powershell_se_rejoue(monde, tmp_path):
    """De bout en bout, comme le guide le dit : la réponse mise en fichier par « > », puis « rejouer »."""
    env = {**os.environ, 'COSMOS_PORTABLE': la()}
    commande = "[Console]::OutputEncoding = [Text.Encoding]::GetEncoding(850); & '%s' '%s' lien 'Topic energy' 'Topic finance' > '%s'" % (sys.executable, os.path.join(ICI, 'liens_reels.py'), tmp_path / 'r.json')
    p = subprocess.run(['powershell.exe', '-NoProfile', '-Command', commande], env=env, capture_output=True, timeout=120)
    assert (tmp_path / 'r.json').read_bytes()[:2] == b'\xff\xfe', p.stderr[-500:]
    r = subprocess.run([sys.executable, os.path.join(ICI, 'portable.py'), 'rejouer', str(tmp_path / 'r.json')], env=env, capture_output=True, timeout=120)
    assert r.returncode == 0 and json.loads(r.stdout)['verdict'] == 'identique', (r.stdout[-500:], r.stderr[-500:])


def test_une_racine_a_mille_lots_est_refusee():
    """Vu avec le lanceur : la lire prenait un temps qui croît comme le carré du nombre de lots."""
    racine = lambda n: ('\n'.join([po.ENTETE, 'nom petite', 'lot socle'] + ['lot x%s' % ''.join(chr(97 + int(c)) for c in str(i)) for i in range(n - 1)]) + '\n').encode()
    assert len(po.Racine(racine(po.LOTS_MAX)).lots) == po.LOTS_MAX
    with pytest.raises(ValueError, match='ligne refusée : lot'):
        po.Racine(racine(po.LOTS_MAX + 1))


def test_installer_dit_ou_il_en_est_et_se_laisse_arreter(E, depot, ailleurs, monkeypatch):
    """« suivi » reçoit les octets déjà là et le total ; ce qu'il lève arrête l'installation, sans verrou oublié ; la fois d'après repart de là."""
    monkeypatch.setattr(po, 'PLAGE_MAX', 150)
    vus, total = [], sum(x[1] for x in E.racine.fichiers.values())

    class Arret(Exception):
        pass

    def suivi(faits, en_tout):
        vus.append((faits, en_tout))
        if faits > total // 2:
            raise Arret
    pytest.raises(Arret, po.installer, depot.adresse, None, True, suivi)
    d, arret = ailleurs / 'essai', vus[-1][0]
    assert vus[0] == (0, total) and vus == sorted(vus) and len(vus) > 20 and not po.editions() and not [x for x in os.listdir(d) if x.endswith('.verrou')]
    assert sum(os.path.getsize(d / x) for x in os.listdir(d) if x.endswith(('.bin', '.recu')) and x != 'racine.recue') == arret
    vus.clear()
    assert po.installer(depot.adresse, None, True, lambda *x: vus.append(x)) == str(d)
    assert total // 4 < vus[0][0] <= vus[1][0] <= arret <= vus[2][0] and vus == sorted(vus) and vus[-1] == (total, total) and po.verifier()
    vus.clear()
    assert po.installer(depot.adresse, None, True, lambda *x: vus.append(x)) and vus == sorted(vus) and vus[-1] == (total, total) and vus[0][0] == total      # rien à prendre : dit quand même
    os.remove(d / 'racine.txt')                                  # l'installation à refaire, un fichier abîmé : ce qui est relu ne passe pas pour du téléchargement, et l'arrêt est entendu
    nom, taille = max(E.racine.fichiers.values(), key=lambda x: x[1])[:2]
    b = bytearray((d / nom).read_bytes())
    b[taille // 2] ^= 1
    (d / nom).write_bytes(b)
    vus.clear()

    class Vite(Horloge):                                         # neuf secondes à chaque regard
        def monotonic(self):
            self.t += 9
            return self.t
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(po, 'time', Vite())
        po.installer(depot.adresse, None, True, lambda *x: vus.append(x))
    assert vus[0] == (total, total) and len(vus) > len(E.racine.fichiers) and min(vus) == (total - taille, total) and vus[-1] == (total, total) and po.verifier()


def test_installer_dit_ce_qui_manque(E, ailleurs, monkeypatch, capsys):
    """Une erreur qui s'attrape, avec sa cause ; pour la place, combien. Ce qui est déjà reçu d'un fichier n'est plus à compter."""
    total, nom = sum(x[1] for x in E.racine.fichiers.values()), max(E.racine.fichiers.values(), key=lambda x: x[1])[0]
    libre = [total - 1]
    monkeypatch.setattr(po.shutil, 'disk_usage', lambda d: types.SimpleNamespace(free=libre[0]))
    e = pytest.raises(po.InstallationImpossible, po.installer, E.dossier, None, True).value
    assert (e.cause, e.faut, e.reste) == ('place', total, total - 1) and 'rien n\'a été téléchargé' in str(e) and not isinstance(e, SystemExit)
    (ailleurs / 'essai' / (nom + '.recu')).write_bytes(open(os.path.join(E.dossier, nom), 'rb').read(100))
    libre[0] = total - 101
    assert pytest.raises(po.InstallationImpossible, po.installer, E.dossier, None, True).value.faut == total - 100
    libre[0] = total - 100
    assert pytest.raises(po.InstallationImpossible, po.installer, E.dossier).value.cause == 'demande'
    with pytest.raises(SystemExit, match='ajouter --tout'):
        po.principal(['installer', E.dossier, '--sans-empreinte'])       # la commande : une phrase et le code 1
    assert po.principal(['installer', E.dossier, '--tout', '--sans-empreinte']) in (0, None) and 'Rien ne garantit cette édition' in capsys.readouterr().out and po.verifier()
    assert pytest.raises(po.InstallationImpossible, po.installer, E.dossier, '0' * 32, True).value.cause == 'édition'


def test_installer_un_lot_de_plus(E, ailleurs, tmp_path):
    """Le dépôt a reçu un lot : la même commande ne prend que lui."""
    d = tmp_path / 'depot'
    shutil.copytree(E.dossier, d)
    po.installer(str(d), tout=True)
    avant = {f: os.stat(ailleurs / 'essai' / f).st_mtime_ns for f in os.listdir(ailleurs / 'essai') if f.endswith('.bin')}
    e = ajouter_un_lot(d)
    po.installer(str(d), e, tout=True)
    assert avant == {f: os.stat(ailleurs / 'essai' / f).st_mtime_ns for f in avant} and fichiers_bons(str(ailleurs / 'essai')) and list(po.lire_racine(la()).lots) == ['socle', 'citations', 'seize_voisins']


def test_verifier_voit_un_octet_change(E, ailleurs, capsys):
    shutil.copytree(E.dossier, ailleurs / 'essai')
    assert po.verifier()
    p = ailleurs / 'essai' / 'listes_00.bin'
    o = p.read_bytes()
    p.write_bytes(o[:40] + bytes([o[40] ^ 1]) + o[41:])
    capsys.readouterr()
    assert not po.verifier() and 'listes_00.bin' in capsys.readouterr().out
    p.write_bytes(o[:-1])
    assert 'listes_00.bin' in str(pytest.raises(SystemExit, po.ouvrir, lr).value)
    p.unlink()
    assert not po.verifier() and 'manque listes_00.bin' in capsys.readouterr().out
    assert 'listes_00.bin' in str(pytest.raises(SystemExit, po.ouvrir, lr).value)


def test_installer_sans_rien_d_autre_que_python(monde, tmp_path):
    """Sur une machine neuve : ni numpy, ni pyarrow, ni duckdb pour installer et vérifier (-S : les bibliothèques ajoutées ne sont pas vues)."""
    os.makedirs(tmp_path / 'cosmos')
    shutil.copy(po.__file__, tmp_path / 'cosmos' / 'portable.py')
    for args in (['installer', la(), '--tout', '--sans-empreinte'], ['tailles'], ['verifier']):
        r = subprocess.run([sys.executable, '-S', '-I', str(tmp_path / 'cosmos' / 'portable.py'), *args], capture_output=True, timeout=120)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')
    assert 'fichiers bons' in r.stdout.decode('utf-8') and os.path.exists(tmp_path / 'brut' / '_cosmos' / 'portable' / 'essai' / 'racine.txt')


# ---------------------------------------------------------------- ce qu'il faut sur la machine
# Un Python où rien d'autre n'est installé que les bibliothèques nommées et ce qu'elles demandent elles-mêmes, puis le programme. Le 24/12/2026, le guide oubliait duckdb, et personne ne
# l'avait vu : les essais tournent sur une machine qui a tout.
SEULEMENT = r"""
import importlib.machinery, importlib.metadata as md, os, re, runpy, sys
file, vus = sys.argv.pop(1).split(','), set()
while file:
    d = re.match(r'[A-Za-z0-9._-]+', file.pop()).group().lower().replace('_', '-')
    if d not in vus:
        vus.add(d)
        try:
            file += [x for x in md.requires(d) or [] if 'extra ==' not in x]
        except md.PackageNotFoundError:
            pass
caches, gardes = set(), set()                                  # les modules de chaque bibliothèque, d'après ses fichiers : md.packages_distributions en oublie sous Python 3.10
for x in md.distributions():
    noms = {f.parts[0].split('.')[0] for f in x.files or [] if f.parts[0] != '..' and not f.parts[0].endswith(('.dist-info', '.data')) and (len(f.parts) > 1 or f.suffix in ('.py', '.pyd', '.so'))}
    (gardes if (x.metadata['Name'] or '').lower().replace('_', '-') in vus else caches).update(noms)
caches -= gardes
chercher = importlib.machinery.PathFinder.find_spec
importlib.machinery.PathFinder.find_spec = staticmethod(lambda nom, path=None, target=None: None if nom in caches else chercher(nom, path, target))
assert 'pytest' in caches and 'numpy' in gardes
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name='__main__')
"""


def lancer_avec(bibliotheques, programme, *args, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'COSMOS', 'LC_', 'LANG'))}
    return subprocess.run([sys.executable, '-c', SEULEMENT, ','.join(bibliotheques), str(programme), *args], capture_output=True, env={**e, 'PYTHONIOENCODING': 'utf-8', **env}, timeout=300)


def test_le_guide_nomme_les_bibliotheques_du_programme():
    page = open(os.path.join(ICI, 'PORTABLE.md'), encoding='utf-8').read()
    assert re.findall(r'pip install ([a-z ]+)`', page) == [' '.join(x) for x in po.BIBLIOTHEQUES]
    assert 'python cosmos/portable.py modele' in page and 'jamais à un agent' in page and all(x in page for x in ('brut/_modeles/hub/models--intfloat--multilingual-e5-large', 'MIT', 'Liang Wang'))
    assert po.MODELE[1] in open(os.path.join(ICI, 'FORMAT.md'), encoding='utf-8').read()


def test_les_bibliotheques_du_guide_suffisent_pour_les_liens(monde, tmp_path):
    """Chaque demande de liens_reels.py, en vraie ligne de commande, avec les trois bibliothèques du guide et aucune autre : la même réponse qu'avec tout ce qui est installé ici."""
    for op in ('lien', 'absents', 'voisins', 'chaine', 'trouver', 'cite', 'flux', 'absents_cit'):
        d = [str(x) for x in next(iter(po.tirages(monde, op, 1, 5)))]
        r, tout = lancer_avec(po.BIBLIOTHEQUES[0], os.path.join(ICI, 'liens_reels.py'), *d, COSMOS_PORTABLE=la()), lancer('liens_reels.py', *d, COSMOS_PORTABLE=la())
        assert r.stdout, (d, r.stderr.decode('utf-8', 'replace')[-800:])
        assert r.stdout == tout.stdout and 'erreur' not in json.loads(r.stdout.decode('utf-8')), d


def test_les_bibliotheques_du_guide_suffisent_pour_le_moteur(tmp_path):
    """Tout ce que moteur.py et SONDE chargent en route se charge avec les cinq."""
    (tmp_path / 'tout.py').write_text('import sys\nsys.path.insert(0, sys.argv[1])\nimport moteur, langage, liens, eleve, liens_reels, portable, torch, transformers\n'
                                      'from carte import fabriquer_boussole\nfrom transformers import AutoModel, AutoTokenizer\nassert moteur.ram_libre() > 1e6\n'
                                      'assert portable.manquantes(True) == []\nprint("tout y est")\n', encoding='utf-8')
    r = lancer_avec(sum(po.BIBLIOTHEQUES, ()), tmp_path / 'tout.py', ICI)
    assert r.stdout.decode('utf-8').strip().endswith('tout y est'), r.stderr.decode('utf-8', 'replace')[-800:]


@pytest.mark.parametrize('programme, demande, combien', [('liens_reels.py', ['lien', 'a', 'b'], 1), ('langage.py', ['kw "x"'], 1), ('moteur.py', ['voisins', 'W1'], 2)])
def test_une_machine_nue_dit_tout_ce_qui_manque_en_une_phrase(programme, demande, combien):
    r = subprocess.run([sys.executable, '-S', os.path.join(ICI, programme), *demande], capture_output=True, env=dict(os.environ, PYTHONIOENCODING='utf-8'), timeout=120)
    dit = r.stderr.decode('utf-8', 'replace')
    assert r.returncode == 1 and 'Traceback' not in dit and dit.startswith('il manque ') and len(dit.splitlines()) == 1, dit[-600:]
    assert 'pip install ' + ' '.join(sum(po.BIBLIOTHEQUES[:combien], ())) in dit, dit


def test_une_bibliotheque_absente_se_dit_sans_les_autres(monde, monkeypatch, tmp_path):
    """Sans duckdb seulement : liens_reels.py, SONDE et « rejouer » nomment duckdb, et rien d'autre. Une bibliothèque que le guide ne connaît pas : l'erreur reste entière."""
    p = lancer_avec(('numpy', 'pyarrow'), os.path.join(ICI, 'liens_reels.py'), *LIEN, COSMOS_PORTABLE=la())
    dit = p.stderr.decode('utf-8', 'replace')
    assert p.returncode == 1 and not p.stdout and 'il manque duckdb à ce Python' in dit and 'Traceback' not in dit, dit[-600:]
    os.makedirs(tmp_path / 'cosmos')                             # une copie du programme : SONDE écrit son journal à côté de lui
    for f in os.listdir(ICI):
        if f.endswith(('.py', '.json')):
            shutil.copy(os.path.join(ICI, f), tmp_path / 'cosmos' / f)
    s = lancer_avec(('numpy', 'pyarrow'), tmp_path / 'cosmos' / 'langage.py', '--local', 'link "Topic energy" "Topic finance"', COSMOS_PORTABLE=la())
    assert 'pip install duckdb' in s.stdout.decode('utf-8', 'replace'), (s.stdout[-600:], s.stderr[-600:])
    monkeypatch.setattr(po, 'manquantes', lambda sens=False: ['duckdb'])
    monkeypatch.setattr(po, '_rejouer', lambda *a: (_ for _ in ()).throw(ModuleNotFoundError('x', name='duckdb')))
    v = po.rejouer({})
    assert (v['verdict'], v['cause']) == ('impossible', 'absente') and 'pip install duckdb' in v['raison']
    monkeypatch.setattr(po, 'manquantes', lambda sens=False: [])
    with pytest.raises(ModuleNotFoundError):
        po.bibliotheque_absente(ModuleNotFoundError('autre', name='autre'))


def test_un_visiteur_ne_voit_jamais_une_trace_de_python(monde, tmp_path):
    """Les commandes qu'on tape d'abord, sans rien d'installé ou presque : une phrase qui dit quoi faire, et pour quoi."""
    os.makedirs(tmp_path / 'cosmos')
    for f in os.listdir(ICI):
        if f.endswith(('.py', '.json')):
            shutil.copy(os.path.join(ICI, f), tmp_path / 'cosmos' / f)
    trois, cinq, ici = po.BIBLIOTHEQUES[0], sum(po.BIBLIOTHEQUES, ()), {'COSMOS_PORTABLE': la()}
    torch, rien, carte = 'Pour moteur.py, qui cherche par le sens et par les mots, il faut torch et transformers ; liens_reels.py s.en passe', 'installer l.édition portable', 'refait la carte : il faut les données'
    for libs, prog, args, env, dit in ((trois, 'moteur.py', ['etat'], {}, torch), (trois, 'moteur.py', ['etat'], ici, torch), (trois, 'moteur.py', ['chercher', 'wind'], ici, torch),
                                       (cinq, 'moteur.py', ['etat'], {}, rien), (cinq, 'moteur.py', ['base'], {}, carte), (cinq, 'moteur.py', ['base'], ici, carte),
                                       (trois, 'liens_reels.py', ['lien', 'a', 'b'], {}, rien), (trois, 'liens_reels.py', ['construire'], {}, carte), (trois, 'liens_reels.py', ['epreuve'], ici, 'données complètes'),
                                       (trois, 'langage.py', ['--local', 'kw "energy"'], {}, rien), (trois, 'langage.py', ['--local', 'find "wind"'], {}, torch), (cinq, 'langage.py', ['--local', 'find "wind"'], {}, rien),
                                       (trois, 'portable.py', ['tailles'], {}, 'aucune édition installée : «'), (trois, 'portable.py', ['verifier'], {}, 'aucune édition installée : «'),
                                       (trois, 'portable.py', ['sources'], {}, 'aucune édition installée : «'), (trois, 'portable.py', ['rejouer', 'absent.json'], {}, 'ne se lit pas')):
        r = lancer_avec(libs, tmp_path / 'cosmos' / prog, *args, **env)
        lu = (r.stdout + r.stderr).decode('utf-8', 'replace')
        assert 'Traceback' not in lu and re.search(dit, lu) and (r.returncode or prog == 'langage.py'), (libs, prog, args, env, lu[-600:])


def test_la_commande_affichee_est_celle_de_la_machine(monkeypatch, tmp_path):
    """« python » n'existe pas sous Ubuntu ; et « python » peut y mener à un autre Python que celui qui tourne."""
    for chemins, ici, voulu in (({'python': '/u/python'}, '/u/python', 'python'), ({'python3': '/u/python3'}, '/u/python3', 'python3'),
                                ({'python': '/u/python', 'python3': '/u/python3'}, '/v/bin/python', '/v/bin/python'), ({}, '/mon dossier/python', '"/mon dossier/python"')):
        monkeypatch.setattr(po.shutil, 'which', chemins.get)
        monkeypatch.setattr(po.sys, 'executable', ici)
        assert po.nom_python() == voulu
    monkeypatch.setattr(po.sysconfig, 'get_path', lambda nom: str(tmp_path))
    monkeypatch.setattr(po.sys, 'prefix', sys.base_prefix)
    assert po.comment_installer(['duckdb']).endswith('« "/mon dossier/python" -m pip install duckdb »')
    (tmp_path / 'EXTERNALLY-MANAGED').write_text('')             # Ubuntu, Debian : pip refuse ; un environnement à part
    assert '-m venv ~/cosmos-venv », puis « ~/cosmos-venv/bin/python -m pip install numpy duckdb »' in po.comment_installer(['numpy', 'duckdb'])
    monkeypatch.setattr(po.sys, 'prefix', '/v')                  # déjà dans un environnement : pip y marche
    assert 'venv' not in po.comment_installer(['duckdb'])


def test_installer_dit_ce_qui_manque_avant_d_essayer(E, ailleurs, monkeypatch, capsys):
    monkeypatch.setattr(po, 'manquantes', lambda sens=False: ['pyarrow', 'duckdb'])
    assert not po.principal(['installer', E.dossier, '--tout', '--empreinte', E.racine.empreinte.upper()])
    dit = capsys.readouterr().out
    assert dit.index('il manque pyarrow, duckdb à ce Python') < dit.index('Pour essayer : %s cosmos/liens_reels.py lien' % po.nom_python())
    monkeypatch.setattr(po, 'manquantes', lambda sens=False: [])
    po.principal(['installer', E.dossier, '--tout', '--empreinte', E.racine.empreinte])
    assert 'pip install' not in capsys.readouterr().out


def test_un_depot_vide_dit_que_l_edition_n_est_pas_publiee(depot, loin, monkeypatch, tmp_path):
    depot.panne = 'absent'
    r = demander(loin, *LIEN)
    assert re.search(r'le dépôt refuse \S+\.bin \(réponse 404\) : il manque un fichier', r['erreur'])
    monkeypatch.setattr(po, 'EDITIONS', str(tmp_path / 'vide'))
    with pytest.raises((SystemExit, po.InstallationImpossible), match=r"le dépôt refuse racine.txt \(réponse 404\) : l'adresse est fausse, ou l'édition n'est pas encore publiée"):
        po.installer(depot.adresse)


@pytest.fixture
def auteur(monkeypatch, tmp_path):
    """Un faux site de l'auteur, sur 127.0.0.1, et un faux modèle de deux petits fichiers. Comme le vrai : chaque fichier est renvoyé vers un stockage. « panne » dit ce qui cloche."""
    import http.server
    vrais = {'config.json': b'{"a": 1}', 'model.safetensors': bytes(range(256)) * 40}
    x = types.SimpleNamespace(vrais=vrais, panne=None, journal=[], vers=None, dossier=tmp_path / 'hub' / 'models--intfloat--multilingual-e5-large' / 'snapshots' / 'version1')
    chemin = '/intfloat/multilingual-e5-large/resolve/version1/'

    class Site(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def rendre(self, code, corps=b'', **tetes):
            self.send_response(code)
            for k, v in tetes.items():
                self.send_header(k.replace('_', '-'), v)
            self.send_header('Content-Length', str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def do_GET(self):
            nom, plage = self.path.split('?')[0].rsplit('/', 1)[1], self.headers['Range']
            x.journal.append((self.path, plage, self.headers['User-Agent']))
            if self.path.startswith(chemin):
                if x.panne in (401, 403, 404):
                    return self.rendre(x.panne, b'<html>prove you are human</html>')
                if x.panne == 'page':
                    return self.rendre(200, b'<html>prove you are human</html>' * 300)
                if x.panne in ('attendre', 'attendre une fois'):
                    x.panne = 'attendre' if x.panne == 'attendre' else None
                    return self.rendre(429, Retry_After='7')
                return self.rendre(302, Location=(x.vers or '/stock/') + nom + '?signe=1')
            o, (a, b) = vrais[nom], (int(y) for y in plage[6:].split('-'))
            if x.panne == 'court':
                o = o[:-5]
            if x.panne == 'entier' and nom == 'config.json':
                return self.rendre(200, o)
            corps = o[a:b + 1]
            if x.panne == 'change' and nom != 'config.json' and a == 0:
                corps = bytes([corps[0] ^ 1]) + corps[1:]
            if x.panne == 'coupe' and a >= 4000:
                self.send_response(206)
                self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, b, len(o)))
                self.send_header('Content-Length', str(len(corps)))
                self.end_headers()
                self.wfile.write(corps[:-1])
                self.close_connection = True
                return None
            return self.rendre(206, corps, Content_Range='bytes %d-%d/%d' % (a, a + len(corps) - 1, len(o)))

    with http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site) as site:
        site.daemon_threads = True
        threading.Thread(target=site.serve_forever, daemon=True).start()
        x.port = site.server_port
        monkeypatch.setenv('HF_HUB_CACHE', str(tmp_path / 'hub'))
        monkeypatch.setattr(po, 'EDITIONS', str(tmp_path / 'editions'))
        monkeypatch.delenv('COSMOS_BAC', raising=False)
        monkeypatch.setattr(po, 'PLAGE_MAX', 1000)
        monkeypatch.setattr(po, 'MODELE_CHEZ', ('http://127.0.0.1:%d' % x.port, ('127.0.0.1',)))
        monkeypatch.setattr(po, 'MODELE', (po.MODELE[0], 'version1', {f: (len(o), hashlib.sha256(o).hexdigest()) for f, o in vrais.items()}))
        yield x
        site.shutdown()
    assert {u for _, _, u in x.journal} <= {po.CLIENT}           # chaque demande porte le même nom, avant et après un refus, une attente, une coupure ou un renvoi


def prendre(capsys):
    capsys.readouterr()
    code = po.principal(['modele'])
    return code, capsys.readouterr().out


def test_prendre_le_modele(auteur, capsys):
    """Absent : pris chez l'auteur, à la version fixée. Déjà là : rien n'est redemandé. Abîmé depuis, à la même taille : dit."""
    pytest.raises(ValueError, po.modele_ici)
    code, dit = prendre(capsys)
    assert code == 0 and 'Liang Wang' in dit and 'MIT' in dit and 'empreintes bonnes. Pour l\'enlever, effacer %s' % auteur.dossier.parent.parent in dit
    assert po.modele_ici() == str(auteur.dossier) and {f: (auteur.dossier / f).read_bytes() for f in os.listdir(auteur.dossier)} == auteur.vrais
    n = len(auteur.journal)
    assert prendre(capsys)[0] == 0 and len(auteur.journal) == n
    (auteur.dossier / 'config.json').write_bytes(b'{"a": 2}')
    assert po.modele_ici('un/autre') == 'un/autre'
    with pytest.raises(ValueError, match=r'abîmé \(config.json\) : il ne sert pas.*portable.py modele'):
        po.modele_ici()
    assert prendre(capsys)[0] == 0 and po.modele_ici() and (auteur.dossier / 'config.json').read_bytes() == auteur.vrais['config.json']
    assert auteur.journal[n:] and all('config.json' in x[0] for x in auteur.journal[n:])      # réparé : seulement ce qui était abîmé
    f = auteur.dossier / 'config.json'
    t = os.stat(f).st_mtime_ns
    f.write_bytes(b'{"a": 3}')                                   # abîmé par le disque : ni sa taille ni sa date ne le disent
    os.utime(f, ns=(t, t))
    assert prendre(capsys)[0] == 0 and f.read_bytes() == auteur.vrais['config.json']      # la commande de réparation relit tout, sans croire ce qui était retenu


def test_le_modele_est_compare_avant_de_servir(auteur, capsys, monkeypatch):
    """Six fichiers de la bonne taille, remplis de zéros : ils ne servent pas. Les bons sont relus une fois, pas à chaque demande ; et là où l'on ne peut pas le retenir, à chaque fois."""
    os.makedirs(auteur.dossier)
    for f, o in auteur.vrais.items():
        (auteur.dossier / f).write_bytes(bytes(len(o)))
    for _ in range(2):
        with pytest.raises(ValueError, match=r'abîmé \(config.json, model.safetensors\)'):
            po.modele_ici()
    for f, o in auteur.vrais.items():
        (auteur.dossier / f).write_bytes(o)
    vraie, relus = po.empreinte_fichier, []
    monkeypatch.setattr(po, 'empreinte_fichier', lambda f: relus.append(os.path.basename(f)) or vraie(f))
    assert po.modele_ici() == po.modele_ici() == str(auteur.dossier) and relus == ['config.json', 'model.safetensors']
    os.utime(auteur.dossier / 'config.json', (1, 1))             # changé depuis
    assert po.modele_ici() and len(relus) == 4
    monkeypatch.setattr(po, 'EDITIONS', str(auteur.dossier / 'config.json'))      # un dossier qui ne peut pas exister
    assert po.modele_ici() and po.modele_ici() and len(relus) == 8 and not auteur.journal
    monkeypatch.setattr(po, 'empreinte_fichier', lambda f: (_ for _ in ()).throw(PermissionError(13, 'interdit', f)))      # à quelqu'un d'autre
    with pytest.raises(ValueError, match='ne se lit pas : le disque refuse .interdit : config.json'):
        po.modele_ici()
    assert prendre(capsys)[1].startswith('le disque refuse (interdit : config.json) : rien n') and not auteur.journal


@pytest.mark.parametrize('panne, mot, combien', [(401, 'réponse 401', 1), (403, 'réponse 403', 1), (404, "réponse 404) : ce fichier n'y est pas", 1), ('page', 'une page est venue à la place de config.json', 1),
                                                 ('court', 'il manque la fin de config.json', 2), ('change', 'model.safetensors : empreinte différente', None), ('ailleurs', 'adresse refusée (hors de 127.0.0.1)', 1)])
def test_prendre_le_modele_un_refus_arrete_tout(auteur, capsys, panne, mot, combien):
    """Un refus, une page contre les robots, un renvoi hors du site de l'auteur, un fichier court ou changé : une phrase, aucune insistance, et aucun fichier sous son vrai nom."""
    auteur.panne, auteur.vers = panne, 'http://localhost:%d/stock/' % auteur.port if panne == 'ailleurs' else None
    code, dit = prendre(capsys)
    assert code == 1 and mot in dit and 'la même commande reprend' in dit and 'Traceback' not in dit, dit
    assert combien is None or len(auteur.journal) == combien, auteur.journal
    assert set(os.listdir(auteur.dossier)) <= {'config.json.recu'} | ({'config.json'} if panne == 'change' else set())
    pytest.raises(ValueError, po.modele_ici)
    auteur.panne = auteur.vers = None
    if panne in (401, 403):                                      # un refus net : la même commande ne redemande rien avant un jour
        assert prendre(capsys)[0] == 1 and len(auteur.journal) == combien
        os.remove(os.path.join(po.EDITIONS, 'refus.json'))
    assert prendre(capsys)[0] == 0 and (auteur.dossier / 'model.safetensors').read_bytes() == auteur.vrais['model.safetensors']


def test_prendre_le_modele_attend_une_fois(auteur, capsys, horloge):
    auteur.panne = 'attendre'
    code, dit = prendre(capsys)
    assert code == 1 and re.search(r'demande d.attendre \(429, 7 s\) : réessayer plus tard. Rien ne lui est redemandé avant le \d\d/\d\d à \d\d:\d\d. Ce qui', dit) and horloge.pauses == [1] * 7 and len(auteur.journal) == 2
    os.remove(os.path.join(po.EDITIONS, 'refus.json'))
    auteur.panne = 'attendre une fois'
    assert prendre(capsys)[0] == 0 and horloge.pauses == [1] * 14


def test_prendre_le_modele_coupe_au_milieu_reprend(auteur, capsys):
    """La liaison tombe après 4 000 octets, trois fois : une phrase. Relancée, la commande ne redemande pas ce qu'elle a. Un site qui rend un petit fichier entier au lieu d'une plage convient."""
    auteur.panne = 'coupe'
    code, dit = prendre(capsys)
    assert code == 1 and 'dépôt injoignable' in dit and (auteur.dossier / 'model.safetensors.recu').stat().st_size == 4000
    assert not (auteur.dossier / 'model.safetensors').exists()
    n, auteur.panne = len(auteur.journal), None
    assert prendre(capsys)[0] == 0
    assert all(p.split('?')[0].endswith('model.safetensors') and int(q[6:].split('-')[0]) >= 4000 for p, q, _ in auteur.journal[n:])
    os.remove(auteur.dossier / 'config.json')
    auteur.panne = 'entier'
    assert prendre(capsys)[0] == 0 and (auteur.dossier / 'config.json').read_bytes() == auteur.vrais['config.json']


@pytest.mark.parametrize('ou', ['COSMOS_BAC', 'wiki/brouillon/x', 'wiki/brouillon', 'wiki/essaim-7/x'])
def test_prendre_le_modele_pas_par_un_agent(auteur, capsys, monkeypatch, tmp_path, ou):
    """COSMOS_BAC : le lanceur la pose à tout agent qu'il lance. Sinon, le dossier d'où part la commande."""
    if ou == 'COSMOS_BAC':
        monkeypatch.setenv('COSMOS_BAC', 'x')
    else:
        monkeypatch.setattr(po, 'ICI', str(tmp_path / 'projet' / 'cosmos'))
        os.makedirs(tmp_path / 'projet' / ou)
        monkeypatch.chdir(tmp_path / 'projet' / 'wiki')
        assert not po.chez_un_agent()
        monkeypatch.chdir(tmp_path / 'projet' / ou)
    code, dit = prendre(capsys)
    assert code == 1 and 'à la personne' in dit and not auteur.journal and not auteur.dossier.exists()


def test_prendre_le_modele_sans_place(auteur, capsys, monkeypatch):
    monkeypatch.setattr(po.shutil, 'disk_usage', lambda d: types.SimpleNamespace(free=100))
    code, dit = prendre(capsys)
    assert code == 1 and "rien de plus n'a été téléchargé" in dit and not auteur.journal
    (auteur.dossier / 'model.safetensors.recu').write_bytes(auteur.vrais['model.safetensors'][:-50])      # presque fini : ce qui manque tient sur le disque
    assert prendre(capsys)[0] == 0 and {x[1] for x in auteur.journal if 'model' in x[0]} == {'bytes=%d-%d' % (len(auteur.vrais['model.safetensors']) - 50, len(auteur.vrais['model.safetensors']) - 1)}


def test_le_modele_vient_de_chez_son_auteur_seulement():
    """Les vraies adresses, sans rien demander : https, le site de l'auteur et ses stockages ; aucun autre, même au nom voisin."""
    d = po.Depot(po.MODELE_CHEZ[0] + '/x', po.MODELE_CHEZ[1])
    for u in ('https://huggingface.co/a', 'https://cdn-lfs.huggingface.co/a', 'https://cas-bridge.xethub.hf.co/a?x=1'):
        d._permise(u)
    for u in ('http://huggingface.co/a', 'https://exemple.org/a', 'https://huggingface.co.exemple.org/a', 'https://xhf.co/a', 'https://127.0.0.1/a', 'https://huggingface.co@exemple.org/a'):
        with pytest.raises(po.LectureImpossible, match='adresse refusée'):
            d._permise(u)


def test_sans_le_modele_une_phrase_dit_comment_le_prendre(auteur):
    """Le moteur ne télécharge jamais rien de lui-même : jusqu'au 24/12/2026, le guide disait le contraire et la demande finissait sur une exception."""
    import moteur as M
    assert M.REGLAGES['modele'] == po.MODELE[0] and os.environ['HF_HUB_OFFLINE'] == '1'
    dit = str(pytest.raises(ValueError, M.charger_grand, 'cpu').value)
    assert 'cosmos/portable.py modele' in dit and 'Sans lui marchent liens_reels.py' in dit and len(dit) <= 400 and not auteur.journal          # SONDE coupe une erreur à 400 signes


def test_un_seul_nom_de_client(E, depot, loin, horloge):
    """Un site doit savoir qui lui parle : le même nom pour tout, écrit à un seul endroit et dans les deux guides ; un refus n'y change rien."""
    for panne in ('absent', 'attendre une fois', None):
        depot.panne = panne
        demander(loin, *LIEN), demander(loin, *ABSENTS)
    assert len(depot.journal) > 5 and {h['User-Agent'] for _, _, h in depot.journal} == {po.CLIENT}
    assert re.fullmatch(r'[a-z-]+/\d+', po.CLIENT) and open(po.__file__, encoding='utf-8').read().count('User-Agent') == 1
    for page in ('PORTABLE.md', 'FORMAT.md'):
        assert '`%s`' % po.CLIENT in open(os.path.join(ICI, page), encoding='utf-8').read(), page


def test_l_empreinte_du_vrai_modele_est_entiere():
    assert len(po.MODELE[1]) == 40 and sum(n for n, _ in po.MODELE[2].values()) == 2_261_764_467
    assert all(re.fullmatch('[0-9a-f]{64}', h) for _, h in po.MODELE[2].values())


# ---------------------------------------------------------------- lire de loin
def test_de_loin_memes_octets_que_sur_le_disque(monde, E, depot, loin):
    """Les mêmes demandes, sans les listes ni les titres sur le disque : mêmes réponses, preuve comprise. Une seconde fois : rien n'est redemandé."""
    demandes = [d for op in OPERATIONS for d in po.tirages(monde, op, 25, 11)]
    for d in demandes:
        assert po.en_json(demander(loin, *d)) == po.en_json(demander(E, *d)), d
    assert loin.source.compte['demandes_loin'] and not E.source.compte['demandes_loin']
    assert all(p and p.startswith('bytes=') and ',' not in p for _, p, _ in depot.journal)            # une plage par demande
    vus = len(depot.journal)
    encore = po.ouvrir(lr, loin.dossier)                         # un autre lancement : tout vient du cache
    for d in demandes:
        demander(encore, *d)
    assert len(depot.journal) == vus and not encore.source.compte['demandes_loin'] and encore.source.compte['lectures']


def test_de_loin_peu_d_aller_retours(loin):
    """Le nombre de vagues (une vague = un aller-retour, tous ses blocs partent ensemble) ne dépend pas de la taille des listes."""
    for d, au_plus in ((LIEN, 7), (['voisins', 'Topic energy', '--k', '5'], 3), (ABSENTS, 14)):
        avant = loin.source.compte['vagues']
        assert 'erreur' not in demander(loin, *d)
        assert loin.source.compte['vagues'] - avant <= au_plus, d


def test_de_loin_poli(E, depot, ailleurs, monkeypatch, capsys):
    """Jamais plus de demandes à la fois que le réglage ; rien n'est envoyé que le nom et la plage ; beaucoup de lectures : c'est dit."""
    for nom, v in (('EN_VOL', 3), ('ECART', 0), ('DEMANDES_DITES', 8)):
        monkeypatch.setattr(po, nom, v)
    depot.panne = 'lent'
    G = po.ouvrir(lr, po.installer(depot.adresse))
    capsys.readouterr()
    assert demander(G, *LIEN) == demander(E, *LIEN)
    assert 1 < depot.pointe <= 3 and 'plus de 8 lectures' in capsys.readouterr().err
    assert {frozenset(k.lower() for k in h) for _, _, h in depot.journal} == {frozenset(('host', 'range', 'accept-encoding', 'user-agent'))}
    assert {h['User-Agent'] for _, _, h in depot.journal} == {po.CLIENT}


class Horloge:
    """Une horloge d'essai : dormir la fait avancer, sans attendre."""

    def __init__(self):
        self.t, self.pauses, self.verrou = 1000.0, [], threading.Lock()

    def monotonic(self):
        return self.t

    def sleep(self, s):
        fin = self.t + s
        with self.verrou:
            self.pauses.append(s)
            self.t = max(self.t, fin)

    def __getattr__(self, nom):
        return getattr(time, nom)


@pytest.fixture
def horloge(monkeypatch):
    h = Horloge()
    monkeypatch.setattr(po, 'time', h)
    yield h
    for x in gc.get_objects():                                   # une demande encore en vol attendrait cette heure-là à la vraie horloge : sur une machine à peine démarrée, des minutes à la sortie
        if type(x) is po.Depot:
            if x.fils:                                           # elles finissent d'abord, à la fausse heure : remettre « reprise » à zéro ne suffit pas, l'une d'elles pouvait encore l'écrire
                x.fils.shutdown(cancel_futures=True)
                x.fils = None
            x.reprise = 0


@pytest.mark.parametrize('panne,mot', [('abime', 'bloc différent'), ('coupe', 'dépôt injoignable'), ('sans plages', 'morceau de fichier'),
                                       ('attendre', '30 s'), ('attendre longtemps', '600 s'), ('absent', 'refuse')])
def test_de_loin_une_panne_n_est_jamais_une_reponse(E, depot, loin, horloge, panne, mot):
    pauses = horloge.pauses
    depot.panne = panne
    for d in (LIEN, ABSENTS, VOISINS):
        r = demander(loin, *d)
        assert set(r) == {'erreur'} | ({'jusqua'} if panne.startswith('attendre') else set()) and mot in r['erreur'], r
    if panne.startswith('attendre'):                             # retenu : ni les questions suivantes, ni le programme suivant ne redemandent
        n = len(depot.journal)
        assert 'jusqua' in demander(po.ouvrir(lr, loin.source.dossier), *LIEN) and len(depot.journal) == n
        os.remove(loin.source.depot.carnet)
    assert 30 * (panne == 'attendre') <= pauses.count(1) <= 46 * (panne == 'attendre') and max(pauses, default=0) < 4      # une attente courte, une fois, seconde par seconde (seize demandes en vol) ; une longue, jamais
    depot.panne = None                                           # rien de faux n'est resté dans le cache
    assert demander(loin, *LIEN) == demander(E, *LIEN)


def test_de_loin_attente_demandee(E, depot, loin, horloge):
    depot.panne = 'attendre une fois'
    assert demander(loin, *LIEN) == demander(E, *LIEN) and 7 <= horloge.pauses.count(1) == len(horloge.pauses) <= 22


def test_de_loin_seize_a_la_fois(E, depot, loin, horloge, monkeypatch):
    """Seize demandes en vol : l'adresse de renvoi d'un fichier est demandée une fois, même quand elle expire ; une attente vaut pour toutes."""
    monkeypatch.setattr(po, 'ECART', 0)
    renvois = lambda: collections.Counter(p for p, _, _ in depot.journal if p.startswith('/depot/'))
    depot.panne = 'lent'
    noms = [x[0] for x in loin.racine.fichiers.values() if x[0].startswith(('listes', 'liens'))]
    plages = [(nom, i, i + 5) for i in range(40) for nom in noms]
    attendu = [open(os.path.join(depot.dossier, nom), 'rb').read()[a:b] for nom, a, b in plages]
    D = po.Depot(depot.adresse)
    assert D.plages(plages) == attendu and depot.pointe > 4 and renvois() == {'/depot/' + x: 1 for x in noms}
    for expire in (True, False):                                 # expirée d'un coup, puis passée d'âge
        depot.journal.clear()
        if expire:
            depot.jeton += 1
        else:
            horloge.t += po.RENVOI + 1
        assert D.plages(plages) == attendu and renvois() == {'/depot/' + x: 1 for x in noms}
    depot.horloge, depot.ferme_jusqua = horloge, horloge.t + 7
    assert D.plages(plages) == attendu and set(horloge.pauses) == {1} and 7 <= len(horloge.pauses) <= 7 * 16
    depot.ferme_jusqua = horloge.t + 7                           # il le redemande : on n'insiste pas
    with pytest.raises(SystemExit, match='réessayer plus tard'):
        D.plages(plages)


def test_de_loin_hoquets_et_adresse_qui_expire(E, depot, loin, horloge, monkeypatch):
    monkeypatch.setattr(po, 'EN_VOL', 1)
    monkeypatch.setattr(po, 'ECART', 0)
    renvois = lambda: collections.Counter(p for p, _, _ in depot.journal if p.startswith('/depot/'))
    assert demander(loin, *ABSENTS) == demander(E, *ABSENTS)
    assert set(renvois().values()) == {1} and len(depot.journal) > 2 * sum(renvois().values())           # l'adresse de renvoi sert à plusieurs demandes
    depot.jeton += 1                                             # … jusqu'à ce qu'elle expire
    depot.panne = 'hoquet'
    assert demander(loin, *VOISINS) == demander(E, *VOISINS)
    depot.panne = None
    depot.journal.clear()
    monkeypatch.setattr(po, 'RENVOI', -1)                        # avant son terme : redemandée sans attendre le refus
    assert demander(loin, 'lien', 'T55', 'T66') == demander(E, 'lien', 'T55', 'T66')
    assert 2 * sum(renvois().values()) == len(depot.journal) > 0


def test_de_loin_trop_a_lire_est_refuse(E, loin, monkeypatch):
    monkeypatch.setattr(po, 'LECTURE_MAX', 300)
    r = demander(loin, *VOISINS)
    assert r['pas_a_distance'] is True and "l'édition complète sur le disque" in r['erreur'] and 'resultats' not in r
    monkeypatch.setattr(po, 'LECTURE_MAX', 10 ** 9)              # la limite levée : la réponse entière
    assert demander(loin, *VOISINS) == demander(E, *VOISINS)


def test_la_limite_vaut_par_demande(monde, E, loin, monkeypatch):
    """Vingt demandes de suite, chacune sous la limite : aucune n'est refusée pour ce que les autres ont lu."""
    demandes, poids = list(po.tirages(monde, 'lien', 20, 5)), []
    lu = lambda G: G.source.compte['octets_loin']
    for d in demandes:
        avant = lu(loin)
        demander(loin, *d)
        poids.append(lu(loin) - avant)
    vide = loin.dossier + '_vide'
    shutil.copytree(loin.dossier, vide, ignore=shutil.ignore_patterns('cache*'))
    monkeypatch.setattr(po, 'LECTURE_MAX', max(poids))
    G = po.ouvrir(lr, vide)
    assert all('erreur' not in demander(G, *d) for d in demandes) and lu(G) > 2 * max(poids)


def test_un_bloc_abime_sur_le_disque_n_est_pas_cru(E, tmp_path):
    shutil.copytree(E.dossier, tmp_path / 'abimee')
    for f in sorted((tmp_path / 'abimee').glob('listes_*.bin')):
        o = bytearray(f.read_bytes())
        o[::9] = bytes(x ^ 255 for x in o[::9])
        f.write_bytes(o)
    r = demander(po.ouvrir(lr, str(tmp_path / 'abimee')), *LIEN)
    assert set(r) == {'erreur'} and 'bloc différent' in r['erreur'] and 'verifier' in r['erreur']


def test_cache_abime_ou_plein(monde, E, depot, loin, tmp_path, monkeypatch):
    attendu = demander(E, *LIEN)
    assert demander(loin, *LIEN) == attendu
    loin.source.cache.b.execute('UPDATE blocs SET octets = zeroblob(length(octets))')                    # un cache faux : redemandé, jamais cru
    loin.source.cache.b.commit()
    vus = len(depot.journal)
    assert demander(po.ouvrir(lr, loin.dossier), *LIEN) == attendu and len(depot.journal) > vus
    monkeypatch.setattr(po, 'CACHE_MAX', 30_000)
    for d in po.tirages(monde, 'lien', 20, 3):
        assert demander(loin, *d) == demander(E, *d)
    loin.source.cache.b.close()
    autre = tmp_path / 'autre'
    shutil.copytree(loin.dossier, autre, ignore=shutil.ignore_patterns('cache*'))
    (autre / 'cache.sqlite').write_bytes(b'pas une base' * 500)
    assert demander(po.ouvrir(lr, str(autre)), *LIEN) == attendu


@pytest.mark.parametrize('adresse', ['http://exemple.org/x', 'ftp://127.0.0.1/x', 'file:///etc/passwd'])
def test_adresse_refusee(adresse):
    with pytest.raises(SystemExit, match='https seulement'):
        po.Depot(adresse)


def test_un_renvoi_ne_sort_pas_de_https():
    """Ni vers un autre site en http, ni vers la machine de celui qui lit, même s'il est parti d'un dépôt local."""
    en_ligne, ici = po.Depot('https://exemple.org/x'), po.Depot('http://127.0.0.1:9/x')
    for depot, url, venant_de in ((en_ligne, 'http://exemple.org/y', 'https://exemple.org/x/'), (en_ligne, 'http://127.0.0.1:80/y?z', 'https://exemple.org/x/'), (en_ligne, 'http://localhost/y', 'https://exemple.org/x/'),
                                  (ici, 'http://127.0.0.1:80/y', 'https://exemple.org/x/'), (ici, 'http://exemple.org/y', 'http://127.0.0.1:9/x/')):
        with pytest.raises(SystemExit, match='https seulement'):
            depot._permise(url, venant_de)
    assert en_ligne._permise('https://ailleurs.org/y', 'https://exemple.org/x/').hostname == 'ailleurs.org' and ici._permise('http://localhost:9/y', 'http://127.0.0.1:9/x/').port == 9
    with pytest.raises(SystemExit, match='https seulement'):
        en_ligne._permise('http://127.0.0.1/x')


@pytest.mark.parametrize('chemin', [['https://exemple.org/x'], ['http://127.0.0.1:9/x', 'https://ailleurs.org/z']])
def test_un_depot_en_ligne_ne_fait_pas_interroger_la_machine(chemin, monkeypatch):
    """Un dépôt en https répond « va voir http://127.0.0.1:PORT/… » : rien n'y est demandé, même si le premier pas était local."""
    demandes, renvois = [], chemin[1:] + ['http://127.0.0.1:8789/x?y=1']

    class Liaison:
        sock = None

        def __init__(self, u):
            self.u = u

        def request(self, *a, **k):
            demandes.append(self.u.geturl())

        def getresponse(self):
            vers = renvois[len(demandes) - 1]
            return type('R', (), {'status': 302, 'getheader': lambda self, x: vers if x == 'Location' else None})()

        def close(self):
            pass
    depot = po.Depot(chemin[0])
    monkeypatch.setattr(depot, '_liaison', lambda u: ({'c': Liaison(u)}, 'c'))
    with pytest.raises(SystemExit, match='https seulement'):
        depot.plage('racine.txt', 0, 10)
    assert demandes == [chemin[0] + '/racine.txt'] + chemin[1:]


@pytest.mark.parametrize('nom', ['con', 'nul', 'aux', 'prn', 'com1', 'lpt9'])
def test_les_noms_reserves_de_windows_sont_refuses(monde, nom):
    """Un périphérique, pas un fichier : ni le nom de l'édition, ni un fichier de la racine, ni un petit fichier du moteur. « nul_00.bin » et « console » sont des noms comme les autres."""
    o = open(os.path.join(la(), 'racine.txt'), 'rb').read()
    for x in (o.replace(b'nom essai', b'nom ' + nom.encode(), 1), o.replace(b' listes_00.bin', b' ' + nom.encode() + b'.bin', 1)):
        with pytest.raises(ValueError, match='ligne refusée'):
            po.Racine(x)
    assert not po.PIECE.fullmatch(nom + '.npz') and not po.PIECE.fullmatch('liens/' + nom + '.json') and po.PIECE.fullmatch('liens/etat.json')
    assert po.NOM.fullmatch(nom + '-2026') and po.NOM.fullmatch(nom + 'sole') and po.FICHIER.fullmatch(nom + '_00.bin')


def test_un_bloc_gonfle_est_refuse_sans_etre_deplie(monkeypatch):
    """Un Go de zéros tient dans 1 Mo : le lecteur s'arrête à ce que la table annonce, sans remplir la mémoire. Un texte a sa propre borne ; le constructeur s'y tient aussi."""
    import tracemalloc

    def gonfle(o, debut=b''):
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        return c.compress(debut) + b''.join(c.compress(bytes(1 << 20)) for _ in range(o >> 20)) + c.flush()
    champs, piege = [('a', 'u32'), ('b', 'u16', 'liste')], gonfle(1 << 28)
    assert len(piege) < 1 << 19
    tracemalloc.start()
    with pytest.raises(po.LectureImpossible, match='plus de 808 octets'):
        po.decoder(champs, 100, piege)
    assert tracemalloc.get_traced_memory()[1] < 5_000_000
    tracemalloc.stop()
    monkeypatch.setattr(po, 'BLOC_MAX', 100_000)
    texte = [('t', 'texte')]
    with pytest.raises(po.LectureImpossible, match='mal formé'):
        po.decoder(texte, 1, gonfle(1 << 21, (1 << 21).to_bytes(4, 'little')))
    assert po.decoder(texte, 1, po.coder(texte, ([b'x' * 100_000],)))[0][1] == b'x' * 100_000
    with pytest.raises(ValueError, match='trop gros'):
        po.coder(texte, ([b'x' * 100_005],))


@pytest.mark.parametrize('fin', [b'suite', None])
def test_un_bloc_coupe_ou_suivi_d_autre_chose_est_refuse(fin):
    champs = [('a', 'u32')]
    o = po.coder(champs, (np.arange(500) * 77,))
    for x in (o + fin,) if fin else (o[:-1], o[:9], b'', bytes([255]) * 40):
        with pytest.raises(po.LectureImpossible, match='mal formé'):
            po.decoder(champs, 500, x)


def test_une_racine_qui_annonce_trop_est_refusee(monde, monkeypatch):
    """Des blocs de milliards de lignes, ou une lecture qui remplirait la mémoire : une phrase, pas un arrêt de la machine."""
    o = open(os.path.join(la(), 'racine.txt'), 'rb').read()
    l = next(x for x in o.split(b'\n') if x.startswith(b'table listes '))
    m = l.split(b' ')
    m[3], m[4], m[5] = b'9000000000', b'9000000000', b'1'
    with pytest.raises(ValueError, match='blocs trop gros'):
        po.Racine(o.replace(l, b' '.join(m), 1))
    monkeypatch.setattr(po, 'LUS_MAX', 2000)
    with pytest.raises(po.LectureImpossible, match='remplirait la mémoire'):
        po.Lecteur(la()).entiere('notions')


def test_les_exemples_de_la_page_du_format():
    """FORMAT.md est la page que lit celui qui écrit un lecteur ailleurs : ses blocs d'exemple sont de vrais blocs."""
    page = open(os.path.join(ICI, 'FORMAT.md'), encoding='utf-8').read()
    blocs = re.findall(r'^\| `([^`]+)` \| .+ \| `([0-9a-f]+)` \| `([0-9a-f]{32})` \|$', page, re.M)
    lignes = [([5, 260, 70000], [1, 2, 515]), ([70000, 5, 70000, 260],), (['été'.encode(), None, b''],)]
    assert len(blocs) == len(lignes)
    for (champs, bloc, empreinte), colonnes in zip(blocs, lignes):
        champs, bloc = [tuple(c.split(':')) for c in champs.split()], bytes.fromhex(bloc)
        assert po.empreinte(bloc) == empreinte
        lu = po.decoder(champs, len(colonnes[0]), bloc)
        assert zlib.decompress(bloc, -15).hex() in page.replace(' ', '').replace('`', '') or champs[0][1] == 'texte'
        assert zlib.decompress(bloc, -15) == zlib.decompress(po.coder(champs, [np.array(c) if champs[0][1] != 'texte' else c for c in colonnes]), -15)
        if champs[0][1] == 'texte':
            assert lu[0][0].tolist() == [0 if x is None else len(x) + 1 for x in colonnes[0]] and lu[0][1] == 'été'.encode()
        else:
            assert [c.tolist() for c in lu] == list(colonnes)
    exemple, e = re.search(r'```\n(\{.+\})\n([0-9a-f]{32})\n```', page).groups()               # une réponse telle qu'elle s'écrit pour son empreinte
    x = json.loads(exemple)
    x = dict(reversed([(k, dict(reversed(v.items())) if isinstance(v, dict) else v) for k, v in x.items()]))
    assert list(x) == ['z', 'a'] and po.en_json(x, separators=(',', ':')) == exemple.encode() and po.empreinte(exemple.encode()) == e
    assert po.ENTETE in page and 'mod PAR_BLOC' in page
    assert '`DÉBUT + p × %d`' % (12 + 20 * po.PAR_PAGE) in page and 'pages de %d blocs' % po.PAR_PAGE in page and '{:,}'.format(po.LIRE_MAX).replace(',', ' ') in page and '{:,}'.format(po.BLOC_MAX).replace(',', ' ') in page


@pytest.mark.parametrize('n', [2, 4])
def test_un_bloc_qui_ne_tombe_pas_juste_est_refuse(n):
    champs = [('voisin', 'u32', 'ecarts'), ('n', 'u16')]
    with pytest.raises(po.LectureImpossible, match='mal formé'):
        po.decoder(champs, n, po.coder(champs, (np.arange(3), np.arange(3))))
    champs = [('x', 'u32', 'liste')]
    brut = (2).to_bytes(4, 'little') + bytes([5, 9] + [0] * 6) + bytes([0, 1, n, 0, 0, 0])               # deux valeurs, et la place n
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    with pytest.raises(po.LectureImpossible, match='mal formé'):
        po.decoder(champs, 3, c.compress(brut) + c.flush())


# ---------------------------------------------------------------- SONDE lit l'édition
def test_les_plus_citees(monde, E, loin):
    """« docs » : à égalité de citations, le plus petit numéro W, avec les données complètes comme avec l'édition."""
    for x, nom in enumerate(noms(E)):
        attendu = sorted(PORTEURS[nom], key=lambda w: (-JUGE[w][2], w))
        for G in (monde, E, loin):
            w, c, total = G.plus_citees(x, 7)
            assert (w.tolist(), c.tolist(), total) == (attendu[:7], [JUGE[y][2] for y in attendu[:7]], len(attendu))


def test_qui_cite_qui(monde, E, loin):
    """Contre le compte fait ici : chaque publication, dans les deux sens ; les plus citées d'abord, à égalité le plus petit numéro W, sur la carte comme sur l'édition."""
    ex_aequo = 0
    for w in [PUBLICATIONS[0][0]] + sorted(JUGE)[::9]:
        for sens, vraies in (('cite', CITE), ('citee', CITEE)):
            attendu = sorted(vraies.get(w, ()), key=lambda x: (-JUGE[x][2], x))
            ex_aequo += len({JUGE[x][2] for x in attendu[:5]}) < len(attendu[:5])
            for G in (monde, E, loin):
                r = demander(G, sens, 'W%d' % w, '--k', '5')
                assert (r['nombre'], [int(x['id'][1:]) for x in r['resultats']]) == (len(attendu), attendu[:5]) and r['publication']['id'] == 'W%d' % w
                assert [x['titre'] for x in r['resultats']] == [titre(x, None) if G is monde else titre(x) for x in attendu[:5]]
            assert po.rejouer(demander(E, sens, 'W%d' % w))['verdict'] == 'identique'
    assert ex_aequo > 50
    for w in ('W1', 'W%d' % (min(JUGE) + 1), 'bonjour'):
        a, b = demander(monde, 'cite', w), demander(E, 'cite', w)
        assert 'erreur' in a and 'resultats' not in b and po.difference(a, b) == '' and po.rejouer(b)['verdict'] == 'identique'


def test_flux_contre_un_compte_independant(monde, E, monkeypatch):
    """Entre deux notions, dans les deux sens et par année ; ce qu'une notion lit et qui la lit ; et les absents lus par les citations."""
    qui = noms(E)
    an = lambda w: '≤1900' if JUGE[w][1] == 0 else str(JUGE[w][1] + 1900) if JUGE[w][1] != 127 else 'None'
    vus = 0
    for a, b in np.random.default_rng(4).integers(0, E.NT + 60, (60, 2)).tolist():
        r = demander(E, 'flux', E.decrire([a])[0]['cle'], E.decrire([b])[0]['cle'])
        for quoi, x, y in (('a_lit_b', a, b), ('b_lit_a', b, a)):
            attendu = collections.Counter(an(w) for w in PORTEURS[qui[x]] for v in CITE[w] if v in PORTEURS[qui[y]])
            assert r[quoi] == {'n': sum(attendu.values()), 'par_annee': dict(attendu)} and list(r[quoi]['par_annee']) == sorted(attendu)
            vus += r[quoi]['n'] > 0
    assert vus > 40
    for a in range(0, E.NN, 7):
        P = PORTEURS[qui[a]]
        r = demander(E, 'flux', E.decrire([a])[0]['cle'], '--k', '1000')
        for quoi, sens in (('a_lit', CITE), ('lu_par', CITEE)):
            attendu = collections.Counter(x for w in P for v in sens.get(w, ()) for x in JUGE[v][0])
            del attendu[qui[a]]
            assert {qui[monde_noeud(E, x['cle'])]: x['citations'] for x in r[quoi]} == dict(attendu)
            assert [(-x['citations'], monde_noeud(E, x['cle'])) for x in r[quoi]] == sorted((-x['citations'], monde_noeud(E, x['cle'])) for x in r[quoi])
        assert r['citations_faites'] == sum(len(CITE[w]) for w in P)
    lectures = collections.Counter()
    for a in [*range(E.NT), *range(E.NT, E.NN, 9)]:              # un mot rare lit peu : c'est là que « jamais cité » se trouve
        for absence in ('forte', 'faux'):
            r = demander(E, 'absents_cit', E.decrire([a])[0]['cle'], '--taille-min', '2', '--absence', absence, '--type', 'tout')
            assert r['preuve']['demande'][0] == 'absents_cit' and po.rejouer(r)['verdict'] == 'identique' and po.difference(demander(monde, *r['preuve']['demande']), r) == ''
            for x in r.get('resultats', []):
                X, C = PORTEURS[qui[a]], PORTEURS[qui[monde_noeud(E, x['cle'])]]
                lit, lu = (sum(v in C for w in X for v in sens.get(w, ())) for sens in (CITE, CITEE))
                assert not X & C and (x['citations_x_lit_c'], x['citations_c_lit_x']) == (lit, lu) and (lit + lu == 0) == (absence == 'forte')
                lectures[absence] += 1
    assert min(lectures['forte'], lectures['faux']) > 5


def monde_noeud(G, cle):
    return lr._noeud_de(G, cle)


def test_les_notions_d_une_publication(monde, E, loin):
    """Par son numéro W : ses notions dans l'ordre de la source. Un numéro qui n'est pas dans le cosmos n'a pas de rang, et n'emprunte pas celui d'un autre."""
    qui = [t[0] for t in THEMES] + noms(E)[E.NT:]
    for G in (E, loin):
        G.demande = ['kw']
        w = [x[0] for x in PUBLICATIONS[:400]]
        r = G.rangs_de(w)
        assert G.numeros_de(r).tolist() == w and [[qui[i] for i in l] for l in G.notions_de(r)] == [etiquettes(x) for x in w]
        absents = [0, min(JUGE) - 1, min(JUGE) + 1, max(JUGE) - 1, max(JUGE) + 1, 2 ** 63]
        assert G.rangs_de(absents).tolist() == [-1] * 6 and G.rangs_de([]).tolist() == [] and G.notions_de([]) == []
    E.demande = ['kw']
    E.notions_de(E.rangs_de([w[0]]))
    assert len(E.lecteur.lectures()) <= 7                        # où est-elle, son bloc de numéros, ses bornes (2 au plus), ses notions (2 au plus)


def test_sonde_repond_de_l_edition(monde, E, loin, monkeypatch, tmp_path):
    """kw, co, lack, link et chain rendent le même texte avec les données complètes, l'édition sur le disque et l'édition à distance ; sans torch ni moteur.
    Ce que l'édition n'a pas encore le dit ; une panne du dépôt est une erreur, jamais une liste vide."""
    import langage as LG
    import test_langage as tl
    demandes = ['kw "topic"', 'co "topic energy" 9', 'lack "topic optics" 5', 'link "topic energy" "topic finance"', 'link "topic energy" "topic silent"',
                'chain "topic music" "notion ar"', 'lack "topic optics" until 18'] + ['kw W%d' % x[0] for x in PUBLICATIONS[:6]] + ['kw W1']
    s, textes = tl.vraies_briques(monkeypatch, tmp_path), []
    sans_duree = lambda r: re.sub(r'\b[\d.]+ ?m?s\b|\br\d+\b', '', r)
    for nom, dossier in (('un', None), ('deux', E.dossier), ('trois', loin.dossier)):
        monkeypatch.setenv('COSMOS_PORTABLE', dossier) if dossier else monkeypatch.delenv('COSMOS_PORTABLE', raising=False)
        ex = LG.Executeur()
        if not dossier:
            ex.b._lr, ex.b._G, ex.b.lr_donnees, ex.b._lr_dossier = lr, monde, 'complet', lr.SORTIE
            monkeypatch.setattr(LG, 'RACINE', os.path.dirname(os.path.dirname(os.path.dirname(lr.SORTIE))))
        textes.append([sans_duree(s.dire('@%s %s' % (nom, d), ex)) for d in demandes])
        assert not ex.b.charge and bool(ex.b._G.edition) == bool(dossier)
    assert textes[0] == textes[1] == textes[2] and not any('missing brick' in t for t in textes[0])
    assert ' y 1900 ' in textes[0][3]                             # un premier lien d'avant 1900 s'affiche : il faisait planter link, co et chain
    with pytest.raises(LG.BriqueAbsente, match='not in this portable edition yet'):
        ex.b.references(['W1'])
    assert ex.b.themes_cles()['Topic optics'] == 'T33'


def test_sonde_dit_une_edition_abimee(monde, monkeypatch, tmp_path):
    import langage as LG
    import test_langage as tl
    s = tl.vraies_briques(monkeypatch, tmp_path)
    monkeypatch.setenv('COSMOS_PORTABLE', str(tmp_path / 'rien'))
    ex = LG.Executeur()
    r = s.dire('@moi co "topic energy"', ex)
    assert 'missing brick: liens_reels' in r
    monkeypatch.setenv('COSMOS_PORTABLE', la())                   # réparée : la demande suivante répond, sans relancer le service
    assert 'missing brick' not in s.dire('@moi co "topic energy"', ex)


# ---------------------------------------------------------------- chercher par le sens : le vrai moteur, sur la carte entière et sur l'édition
class Moteurs:
    """Le petit monde de test_moteur, lu deux fois par le même programme : ses fichiers d'origine, puis l'édition faite d'eux."""

    def __init__(self, M, L, ref, dossiers):
        import torch
        self.M, self.L, self.ref, self.dossiers, self.m, self.ouvertures = M, L, ref, dossiers, {}, 0
        torch.set_num_threads(2)

    def brancher(self, mp, cote):
        """Les chemins de moteur.py et de liens.py, comme ils sont à l'import quand l'édition est lue."""
        d, cache = self.dossiers[cote]
        for nom, f in (('MOTEUR', ''), ('F_RED', 'reduction.npz'), ('F_THEMES', 'themes.json'), ('F_ADAPT', 'adaptateur.npz')):
            mp.setattr(self.M, nom, os.path.join(d, f) if f else d)
        p = 'pt' if cote == 'entier' else 'npz'
        for nom, f in (('F_CARTE', 'carte.' + p), ('F_ELEVE_PT', 'eleve.' + p), ('F_IDS', 'gardes_ids.npy'), ('F_MOISSONS', 'moissons.parquet'), ('PLACES', 'places')):
            mp.setattr(self.M, nom, os.path.join(cache, f))
        mp.setattr(self.M, 'EDITION', None if cote == 'entier' else os.path.dirname(d))
        mp.setattr(self.L, 'DOSSIER', os.path.join(d, 'liens'))
        for nom, f in (('F_ETAT', 'etat.json'), ('F_MANIFESTE', 'manifeste.json')):
            mp.setattr(self.L, nom, os.path.join(d, 'liens', f))

    def demander(self, cote, **dem):
        with pytest.MonkeyPatch.context() as mp:
            self.brancher(mp, cote)
            if cote not in self.m:
                self.m[cote] = m = self.M.Moteur(processeur=True)
                m.B, m.PART_BALAYAGE = 256, 9.0                  # plusieurs blocs par balayage ; l'index même dans un petit monde
                if cote == 'entier':
                    restreindre(m)
            try:
                r = self.m[cote].repondre(self.M.valider(dem))
            except ValueError as e:
                return {'erreur': str(e)}
            assert ('preuve' in r) == (cote == 'édition' and dem['commande'] != 'etat' and not dem.get('relire'))
            return {k: v for k, v in r.items() if k != 'durees'}

    def pareil(self, **dem):
        """La même demande des deux côtés : la même réponse, au signe près. La rend."""
        a, b = (self.demander(c, **dem) for c in ('entier', 'édition'))
        assert b.pop('edition', None) if 'erreur' not in b else True
        b.pop('preuve', None)
        assert not re.search('%s|%s' % (COURRIEL, TELEPHONE), json.dumps([x.get('resultats') for x in b.get('requetes', [])]))
        assert sans_rien(json.dumps(a, ensure_ascii=False)) == sans_rien(json.dumps(b, ensure_ascii=False)), dem
        return b


COURRIEL = r'[\w.-]+@[\w-]+(\.[\w-]+)*\.(org|com)\b'            # celles de ces essais, d'une autre écriture que portable.ADRESSE
TELEPHONE = r'(?<!ISBN )(\+1 |1-)?\(?\b\d{3}\)?[ -]555[ -]01\d\d'      # de même ; des numéros que personne n'a (555-01xx) ; après « ISBN », c'est un livre
sans_rien = lambda x: re.sub(TELEPHONE, '[numéro retiré]', re.sub(COURRIEL, '[adresse retirée]', x))      # noqa: E731
APPEL = 'spam call number +1 303 555 0100'                       # un mot-clé qui porte un numéro
# les quarante fiches récoltées : deux sources admises, une qui ne l'est pas, une que la liste ne nomme pas ; et des adresses chez un site écarté, ou qui le citent seulement
RECOLTE = ['gamma' if i % 3 == 0 else 'delta' if i in (4, 10) else 'oai_alpha' if i % 3 == 1 else 'projets_beta' for i in range(40)]
ADRESSES = {7: 'HTTPS://qui@WWW.Ecartee.example:443/x', 8: ' //www.ecartee.example', 11: 'https://ok.example/?u=www.ecartee.example', 13: 'https://www.ecartee.example.org/x', 14: 'http://ok.example/www.ecartee.example/'}
ENTREES = [i for i, x in enumerate(RECOLTE) if x in ('oai_alpha', 'projets_beta') and i not in (7, 8)]


def liste_des_sources(**sources):
    """Une liste comme celle que reçoit « construire --sources » ; sources : {nom: ce qui change, ou None pour l'enlever}."""
    dite = lambda nom, licence, mention='': {'admise': True, 'nom': nom, 'licence': licence, 'mention': mention, 'adresse': 'https://%s.example/licence' % nom.lower(), 'lue': '2026-12-23', 'phrase': 'Reuse is free.', 'raison': ''}      # noqa: E731
    s = {'oai_alpha': dite('Alpha', 'CC BY 4.0', 'Fonds Alpha, « tous droits » <b>partagés</b>'), 'projets_beta': dite('Beta', 'CC0'), 'gamma': {'admise': False, 'nom': 'Gamma', 'raison': 'licence non commerciale'}}
    for k, v in sources.items():
        s[k] = dict(s.get(k, {}), **v) if v is not None else s.pop(k) and None
    x = dict(dite('OpenAlex', 'CC0'), lue='2026-12-24')
    return {'forme': 1, 'openalex': {k: v for k, v in x.items() if k not in ('admise', 'raison')}, 'adresses_ecartees': ['www.ecartee.example'], 'sources': {k: v for k, v in s.items() if v}}


def restreindre(m):
    """La carte entière, sans les fiches que l'édition laisse dehors : leurs numéros ne changent pas."""
    c = m.couches['moissons']
    c.mm, c.n = {x: np.asarray(v)[ENTREES] for x, v in c.mm.items()}, len(ENTREES)


def titres_varies(n):
    """Des mots courants et rares, des pluriels, des accents, des titres en double, vides de mots ou d'une seule lettre près."""
    g = np.random.default_rng(13)
    mots = ['wind', 'price', 'prices', 'storage', 'énergie', 'ÉNERGIE', 'risk', 'risks', 'market', 'le', '价格'] + [''.join(g.choice(list('bcdfglmnprtvaeiou'), g.integers(3, 8))) for _ in range(300)]
    p = 1 / np.arange(1, len(mots) + 1)
    t = [' '.join(g.choice(mots, g.integers(1, 9), p=p / p.sum())) for _ in range(n)]
    t[100:180] = [t[3]] * 40 + [t[4].upper()] * 20 + [t[4]] * 20   # quatre-vingts titres en double, départagés par les citations puis le numéro W
    t[180:183] = ['?!', 'Titre é 3', 'Wind‐price “storage”']
    t[190:195] = ['Écrire a.b@example.org', 'écrire c-d@mail.example.com !', 'ÉCRIRE E.F@EXAMPLE.ORG', 'wind price (g_h@example.org), storage', 'Fe3O4@SiO2 wind']
    t[195:200] = ['Wind helpline 303-555-0100, price', 'WIND helpline: (303) 555-0199 price', 'wind price 1990-2015, vol. 303', 'ISBN 303-555-0100 wind', 'ÉOLIENNE‐Pilote h.i@example.org']
    return t


def petit_monde(mp, base):
    """Écrit la carte entière (moteur et liens réels sur les mêmes publications) dans base/brut/_cosmos."""
    import eleve
    import liens
    import moteur
    import pyarrow as pa
    import pyarrow.parquet as pq
    import test_moteur as tm
    import torch
    import transformers
    cache, works = base / 'brut' / '_cosmos', base / 'brut' / 'openalex' / 'works'
    works.mkdir(parents=True)
    d = str(cache / 'moteur')
    tm.brancher(mp, d, str(cache))
    tm.faux_textes(mp, moteur)
    vrais = liens.mots_titres
    mp.setattr(liens, 'mots_titres', lambda o, l: (vrais(o, l)[0], vrais(o, l)[1] >> 14))         # 4 096 cases au lieu de 67 millions
    mp.setattr(liens, 'CASES_MOTS', 4096)
    ref = tm.fabriquer(moteur, liens, d, str(cache), titres_varies(tm.N))
    p = pq.read_table(cache / 'moissons.parquet').to_pydict()    # une adresse mail dans un sujet et dans deux moissons
    p['titre'][5], p['titre'][31], p['titre'][17], p['titre'][0] = 'moissons 5, x@example.org', 'y@example.org', 'moissons 17, tel. +1 303 555 0100', 'moissons 0, z@example.org'      # la dernière n'entre pas
    p['url'] = [ADRESSES.get(i, u) for i, u in enumerate(p['url'])]
    pq.write_table(pa.table(dict(p, fichier=RECOLTE)), cache / 'moissons.parquet')
    p = lr.lire_json(os.path.join(d, 'sujets', 'titres.json'))
    p['noms'][3] += ' (z@example.org)'
    p['noms'][9] += ', call 1-800-555-0100'
    lr.ecrire_json(os.path.join(d, 'sujets', 'titres.json'), p)
    # ce que test_moteur ne fabrique pas : l'élève, l'adaptateur, les comptes des mots
    vocabulaire, dim = 64, 12
    torch.manual_seed(5)
    el = eleve.fabriquer(torch, vocabulaire, 5, dim)
    torch.save({'etat': el.state_dict(), 'themes': ['T%d' % i for i in range(1, 6)], 'vocabulaire': vocabulaire, 'dim': dim, 'exemples': 3}, cache / 'eleve.pt')
    themes = lr.lire_json(os.path.join(d, 'themes.json'))
    lr.ecrire_json(os.path.join(d, 'themes.json'), dict(themes, ids=[None] + ['T%d' % i for i in range(1, 6)]))
    os.makedirs(cache / 'tuiles', exist_ok=True)
    lr.ecrire_json(str(cache / 'tuiles' / 'etiquettes.json'), REGIONS)
    mp.setattr(eleve, 'jetons', lambda tok, textes: np.array([[2 + ord(c) % (vocabulaire - 2) for c in x[:20]] + [1] * (20 - len(x[:20])) for x in textes], dtype=np.int32))
    mp.setattr(transformers.AutoTokenizer, 'from_pretrained', lambda nom: None)
    mp.setattr(po, 'modele_ici', lambda nom: nom)
    for nom, f in (('F_ELEVE_PT', cache / 'eleve.pt'), ('F_ADAPT', cache / 'moteur' / 'adaptateur.npz')):
        mp.setattr(moteur, nom, str(f))
    np.savez(moteur.F_ADAPT, W=np.random.default_rng(3).normal(size=(16 + dim + 1, tm.D)).astype(np.float32), reduction=moteur.Reduction().empreinte,
             eleve=moteur.date_fichier(moteur.F_ELEVE_PT), carte=moteur.date_fichier(moteur.F_CARTE))
    t = [x.encode() for x in ref['oa']['titres']]
    _, cases = liens.mots_titres(np.frombuffer(b''.join(t), np.uint8), np.array([len(x) for x in t]))
    np.save(liens.fichier('richesse_comptes'), (np.bincount(cases, minlength=4096) + np.arange(4096) % 7).astype(np.uint32))
    etat, f = liens.lire_etat(), liens.fichier('etat_richesse', '.json')
    lr.ecrire_json(f, dict(lr.lire_json(f) if os.path.exists(f) else {}, signature=etat['signature'], passe1=2))
    lr.ecrire_json(liens.fichier('etat_fiches', '.json'), {'signature': etat['signature'], 'fini': True})
    liens._FICHES.clear()
    un = types.SimpleNamespace(fils=1)
    liens.etape_mots(None, etat, None, None, un)
    liens.etape_titres(None, etat, None, None, un)
    n, g = len(ref['oa']['id']), np.random.default_rng(21)        # les voisins des sujets, en désordre ; ceux des moissons ne sont pas faits
    V = np.stack([g.permutation(n)[:liens.lire_etat()['K']] for _ in range(len(ref['sujets']['id']))])
    liens.sauver('sujets_voisins', V.astype(np.uint32))
    liens.sauver('sujets_groupe', np.zeros(len(V), np.uint32))
    # les mêmes publications pour les liens réels, dans le même ordre
    rng = np.random.default_rng(9)
    for f in ('oa_0000.parquet', 'oa_0002.parquet'):
        p = pq.read_table(cache / 'places' / f)
        n = len(p)
        pq.write_table(pa.table({'id': ['W%d' % w for w in p['id'].to_pylist()], 'titre': p['titre'], 'annee': pa.array(p['annee'].to_pylist(), pa.int32()), 'cites': p['cites'],
                                 'sujet': ['T11'] * n, 'sujets': [['T11', 'T22'][:1 + i % 2] for i in range(n)],
                                 'mots': [[MOTS[int(x)] if x else APPEL for x in rng.integers(30, size=2)] for _ in range(n)]}), works / f)
    pq.write_table(pq.read_table(works / f).slice(0, 0), cache / 'frais.parquet')
    brancher(mp, base)
    lr.ecrire_json(os.path.join(lr.SORTIE, 'themes.json'), THEMES)
    return moteur, liens, ref, (d, str(cache))


REGIONS = [{'nom': 'Énergie', 'niveau': 0, 'dir': [0.6, -0.48, 0.64], 'd': 0.25, 'n': 7, 'cat': 1, 'code': [1.5, -2.0]},
           {'nom': 'Réseaux (z@example.org)', 'niveau': 2, 'dir': [0.0, 1.0, 0.0], 'd': 0.5, 'n': 3, 'cat': 1, 'code': [0.5, 3.0]}]


@pytest.fixture(scope='module')
def S(tmp_path_factory):
    for nom in 'torch', 'transformers', 'zstandard':
        pytest.importorskip(nom, reason='%s manque : le petit monde du moteur ne se fabrique pas' % nom)
    base = tmp_path_factory.mktemp('sens')
    with pytest.MonkeyPatch.context() as mp:
        M, L, ref, entier = petit_monde(mp, base)
        mp.delenv('COSMOS_PAUSE', raising=False)
        lignes = {'notions_nombres': 10, 'codes': 16, 'reperes': 24, 'directions': 24, 'zone': 16, 'zone_codes': 16, 'groupes_vecteurs': 4, 'groupes_voisins': 4, 'groupes_representants': 4, 'eleve_mots': 4,
                  'moissons_codes': 16, 'moissons_textes': 8, 'pieces_octets': 1 << 14, 'mots_comptes': 1000, 'listes': 100, 'liens': 100, 'numeros': 16, 'titres': 8, 'par_numero': 12,
                  'mots_listes': 32, 'mots_debuts': 64, 'titres_exacts': 16, 'titres_debuts': 16, 'proches': 16, 'sujets_proches': 8, 'moissons_proches': 8, 'moissons_origine': 5}
        for nom, v in {'EDITIONS': str(base / 'editions'), 'LIGNES': lignes, 'FICHIER_MAX': 9000, 'PAQUET': 2400, 'RANGES': 400, 'LIBRE_MIN': 0, 'DISQUE_MIN': 0}.items():
            mp.setattr(po, nom, v)
        for nom, v in {'K_SQ': 10, 'BUDGET': 3000, 'PLACES_PAR_BLOC': 400, 'DRAPEAU_JEU': str(base / 'jeu'), 'borner_memoire': lambda *a: True}.items():
            mp.setattr(lr, nom, v)
        lr.construire(1)
        assert '--sources' in str(pytest.raises(SystemExit, po.construire, 'sens').value) and not [x for x in os.listdir(base / 'editions' / 'sens.en_cours') if x.endswith('.bin')]      # dit avant la première étape, pas des heures après
        lr.ecrire_json(str(base / 'liste.json'), liste_des_sources())
        d = po.construire('sens', sources=str(base / 'liste.json'))
        yield Moteurs(M, L, ref, {'entier': entier, 'édition': (os.path.join(d, 'moteur'),) * 2})
        gc.collect()


W = lambda S, l: 'W%d' % S.ref['oa']['id'][l]                    # noqa: E731


def test_sens_les_colonnes_sont_celles_de_la_carte(S):
    """Chaque colonne que le moteur lit, publication par publication."""
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    a, b = S.m['entier'], S.m['édition']
    ici = np.array([b.edition.trouver(int(w)) for w in S.ref['oa']['id']])
    assert sorted(ici.tolist()) == list(range(len(ici)))
    for c, v in a.couches['oa'].mm.items():
        x = b.couches['oa'].mm[c][ici]
        assert x.dtype == v.dtype and np.array_equal(x, np.asarray(v)), c
    for nom in ('sujets', 'moissons'):
        for c, v in a.couches[nom].mm.items():
            assert np.array_equal(np.asarray(b.couches[nom].mm[c]), np.asarray(v)), (nom, c)
    assert np.array_equal(a.index.richesse_lignes, b.index.richesse_lignes[ici])
    assert np.array_equal(a.index.groupe_de(np.arange(len(ici))), b.index.groupe_de(ici))
    for c in ('centres', 'gv', 'gs', 'gl', 'debut', 'tailles', 'nq', 'cat', 'cat_q'):
        assert np.array_equal(np.asarray(getattr(a.index, c)), np.asarray(getattr(b.index, c))), c


def test_sens_un_titre_sans_son_adresse_se_retrouve(S):
    """Par le titre d'origine comme par celui que l'édition montre : jamais « absent » parce qu'une adresse en est partie."""
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    la = os.path.dirname(S.dossiers['édition'][0])
    v, lus = po.lire_racine(la).valeurs, textes_de(la)
    assert (v['titres_sans_adresse'], v['textes_sans_adresse'], v['noms_sans_adresse']) == (5, 3, 0)
    assert not any(re.search(COURRIEL, t) for l in lus.values() for t in l)
    assert lus['sujets_textes'].count('sujets 3 ([adresse retirée])') == 1 and {'moissons 5, [adresse retirée]', '[adresse retirée]'} <= set(lus['moissons_textes'])
    r = S.pareil(commande='titre', textes=[TITRES[193], TITRES[194]])
    assert [x['nombre'] for x in r['requetes']] == [1, 1] and r['requetes'][0]['resultats'][0]['lettre_a_lettre']
    trois, cites = [W(S, i) for i in (190, 191, 192)], np.asarray(S.m['entier'].couches['oa'].mm['cites'])
    for t in TITRES[190:193] + ['Écrire [adresse retirée]', 'ecrire adresse retiree']:
        x = S.demander('édition', commande='titre', textes=[t])['requetes'][0]
        assert x['texte'] == t and x['nombre'] == 3 and {y['id'] for y in x['resultats']} == set(trois), t      # trois titres que seule l'adresse séparait
        ordre = [y['id'] for y in x['resultats'] if not y['lettre_a_lettre']]
        assert ordre == sorted(ordre, key=lambda w: (-int(cites[190 + trois.index(w)]), int(w[1:])))
    L, B = S.m['édition'].edition.lecteur, len(S.m['édition'].index.titres.debuts)
    assert L.entiere('titres_debuts')['debut'][-1] == L.tables['titres_exacts'].nombre == sum(bool(S.L.titre_normal(t)) for t in TITRES[:len(S.ref['oa']['id'])]) and B == len(L.entiere('titres_debuts')['debut'])


def test_sens_un_titre_sans_son_numero_se_retrouve(S):
    """De même pour un numéro de téléphone, dans un titre, un sujet, une fiche ou le nom d'une notion ; la racine dit combien. Une année, un ISBN restent."""
    la = os.path.dirname(S.dossiers['édition'][0])
    v, lus = po.lire_racine(la).valeurs, textes_de(la)
    assert (v['titres_sans_numero'], v['textes_sans_numero'], v['noms_sans_numero']) == (2, 2, 1)
    assert [t for l in lus.values() for t in l if re.search(TELEPHONE.replace('(?<!ISBN )', ''), t)] == [TITRES[198]] and {TITRES[197], TITRES[198]} <= set(lus['titres'])
    assert 'sujets 9, call [numéro retiré]' in lus['sujets_textes'] and 'moissons 17, tel. [numéro retiré]' in lus['moissons_textes'] and 'spam call number [numéro retiré]' in lus['notions']
    deux = {W(S, 195), W(S, 196)}
    for t in TITRES[195:197] + ['wind helpline [numéro retiré] price', 'Wind helpline 212-555-0142 price']:
        x = S.demander('édition', commande='titre', textes=[t])['requetes'][0]
        assert x['texte'] == t and {y['id'] for y in x['resultats']} == deux and x['nombre'] == 2, t      # deux titres que seul le numéro séparait
    for t in TITRES[197:199]:
        assert S.pareil(commande='titre', textes=[t])['requetes'][0]['nombre'] == 1
    G, E = lr.Graphe(), po.ouvrir(lr, la)
    cle = demander(G, 'trouver', APPEL, '--k', '1')['resultats'][0]['cle']
    for nom in (APPEL, 'spam call number [numéro retiré]', 'Spam  CALL number'):
        b = demander(E, 'trouver', nom, '--k', '1')
        assert b['resultats'][0]['nom'] == 'spam call number [numéro retiré]' and b['resultats'][0]['cle'] == cle and b['texte'] == nom, nom
    vrai, x = demander(G, 'lien', APPEL, MOTS[3]), demander(E, 'lien', APPEL, MOTS[3])
    assert x['n'] == vrai['n'] > 0 and po.difference(vrai, x) == ''


# ---------------------------------------------------------------- d'où viennent les fiches récoltées
def test_sens_chaque_fiche_porte_sa_source(S):
    """Le juge, en Python simple : quelles fiches entrent, d'où vient chacune, combien restent dehors ; la même chose dans la racine, la table et SOURCES.md."""
    la = os.path.dirname(S.dossiers['édition'][0])
    r, L = po.lire_racine(la), po.Lecteur(la)
    s, o = ({k: v.tolist() if hasattr(v, 'tolist') else v.to_pylist() for k, v in L.entiere(t).items()} for t in ('sources', 'moissons_origine'))
    assert s['cle'] == ['openalex', 'oai_alpha', 'projets_beta', 'gamma', 'delta'] and s['admise'] == [1, 1, 1, 0, 0] and o['numero'] == ENTREES and [s['cle'][i] for i in o['source']] == [RECOLTE[i] for i in ENTREES]
    entrees, toutes = collections.Counter(RECOLTE[i] for i in ENTREES), collections.Counter(RECOLTE)
    assert s['dedans'] == [r.valeurs['publications']] + [entrees[x] for x in s['cle'][1:]] and s['dehors'] == [0] + [toutes[x] - entrees[x] for x in s['cle'][1:]]
    with open(os.path.join(os.path.dirname(os.path.dirname(la)), 'liste.json'), 'rb') as f:
        assert '%014x' % r.valeurs['liste_des_sources'] == hashlib.sha256(f.read()).hexdigest()[:14]
    assert [r.valeurs[k] for k in ('fiches_dehors', 'sources_dehors', 'openalex_cc0_lue')] == [40 - len(ENTREES), 2, 20261224] and s['raison'][3:] == ['licence non commerciale', 'absente de la liste des sources admises']
    with open(os.path.join(la, 'SOURCES.md'), encoding='utf-8') as f:
        t = f.read()
    assert '- **Alpha** (`oai_alpha`, %d fiches) — CC BY 4.0. Fonds Alpha, « tous droits » &lt;b>partagés&lt;/b>. https://alpha.example/licence (lue le 2026-12-23)\n' % entrees['oai_alpha'] in t
    assert '- **OpenAlex** (`openalex`, %s publications) — CC0. https://openalex.example/licence (lue le 2026-12-24)\n' % po.milliers(r.valeurs['publications']) in t
    assert '- `gamma` : %d fiches — licence non commerciale\n' % toutes['gamma'] in t and '- `oai_alpha` : 1 fiches — à une adresse écartée\n' in t and t.count('\n- ') == 7


def test_sens_une_fiche_dit_sa_source_et_garde_son_numero(S):
    """Le même champ sur la carte entière et dans l'édition. Une fiche restée dehors n'est pas dite absente du cosmos."""
    for i in ENTREES:
        x = S.pareil(commande='point', id='M%d' % i)['point']
        assert (x['id'], x['ligne'], x['source'], x['url']) == ('M%d' % i, i, RECOLTE[i], ADRESSES.get(i, 'http://x/%d' % i))
    r = S.pareil(commande='chercher', textes=['price'], couche=['moissons'], k=40)['requetes'][0]['resultats']
    assert sorted(int(x['id'][1:]) for x in r) == ENTREES and all(x['source'] == RECOLTE[int(x['id'][1:])] for x in r)
    assert {tuple(x) for x in S.pareil(commande='chercher', textes=['price'], couche=['moissons'], champs=['id', 'source'])['requetes'][0]['resultats']} == {('id', 'source')}
    for i in sorted(set(range(40)) - set(ENTREES)):
        assert S.demander('édition', commande='point', id='M%d' % i)['erreur'] == 'pas de M%d ; %d fiches récoltées sont restées dehors (« portable.py sources »)' % (i, 40 - len(ENTREES))
    assert 'restées dehors' in S.demander('édition', commande='point', id='M5')['edition'] and 'dehors' not in S.demander('édition', commande='point', id='S60')['erreur']


def test_sens_sonde_ne_dit_pas_absente_une_fiche_restee_dehors(S, tmp_path):
    P = Sondes(S, tmp_path)
    assert 'not in this edition, which leaves some harvest records out' in P.dire('édition', '@moi pt M0') and 'not in the map' in P.dire('édition', '@moi pt S99')
    assert 'moissons 5' in P.dire('édition', '@moi pt M5')


@pytest.mark.parametrize('dit, change', [
    ('ne se lit pas', None), ('pas du JSON', b'{"forme": 1,'), ('pas du JSON', b'\xff\xfe'), ('écrite deux fois', b'{"forme": 1, "sources": {"a": {"admise": true, "admise": false}}}'), ('il lui faut « forme »', b'[]'),
    ('il lui faut « forme »', dict(forme=2)), ('il lui faut « forme »', dict(sources=[])), ('« adresses_ecartees »', dict(adresses_ecartees=['https://www.ecartee.example'])),
    ('« projets_beta » : admise sans « phrase »', dict(projets_beta=dict(phrase=' '))), ('« oai_alpha » : admise sans « licence »', dict(oai_alpha=dict(licence=''))), ('sans « lue »', dict(oai_alpha=dict(lue='2026-02-30'))),
    ('sans « lue »', dict(oai_alpha=dict(lue='hier'))), ('sans « adresse »', dict(oai_alpha=dict(adresse='alpha.example'))), ('« gamma » : laissée dehors sans « raison »', dict(gamma=dict(raison=''))),
    ('« gamma » : admise sans « licence »', dict(gamma=dict(admise=True))), ('vrai ou faux', dict(gamma=dict(admise=1))), ('vrai ou faux', dict(gamma=dict(licens='CC0'))), ('sur une ligne', dict(gamma=dict(raison='a\nb'))),
    ('sur une ligne', dict(gamma=dict(raison='a\u202eb'))), ('sur une ligne', dict(gamma=dict(raison='a' * 1001))), ('« openalex » nomme déjà', dict(openalex=dict(admise=False, nom='x', raison='y'))),
    ('ne peut pas être le nom', {'../x': dict(admise=False, nom='x', raison='y')}), ('aucune fiche ne vient de : oai_alfa', dict(oai_alfa=dict(admise=False, nom='x', raison='y'))),
    ('aucune fiche n\'est admise', dict(oai_alpha=dict(admise=False, raison='non'), projets_beta=dict(admise=False, raison='non')))], ids=lambda x: x[:40] if isinstance(x, str) else '')
def test_sens_une_liste_de_sources_douteuse_arrete_tout(S, tmp_path, dit, change):
    """Une source inconnue de la récolte, admise sans sa phrase, un fichier absent… : rien n'est construit, et la faute est nommée."""
    f = tmp_path / 'liste.json'
    if isinstance(change, bytes):
        f.write_bytes(change)
    elif change:
        tete = {k: v for k, v in change.items() if k in ('forme', 'adresses_ecartees') or k == 'sources'}
        f.write_text(json.dumps(dict(liste_des_sources(**{k: v for k, v in change.items() if k not in tete}), **tete)), encoding='utf-8')
    with pytest.raises(SystemExit) as e:
        with pytest.MonkeyPatch.context() as mp:
            S.brancher(mp, 'entier')
            po._sources(S.M, str(tmp_path), po.lire_sources(str(f)))
    assert str(e.value).startswith('liste des sources refusée : ') and dit in str(e.value) and not list(tmp_path.glob('*.plan.npz'))


@pytest.mark.parametrize('table, champ, faux, dit', [
    ('moissons_origine', 'source', mettre(0, 3), 'ce ne sont pas les fiches'), ('moissons_origine', 'source', mettre(0, 0), 'ce ne sont pas les fiches'), ('moissons_origine', 'source', mettre(0, 5), 'ce ne sont pas les fiches'),
    ('moissons_origine', 'source', lambda x: 3 - x, 'ce ne sont pas les fiches'), ('moissons_origine', 'numero', lambda x: x[::-1], 'pas croissante'), ('sources', 'admise', mettre(1, 0), 'qui n\'est pas admise'),
    ('sources', 'admise', mettre(3, 1), 'sans sa licence'), ('sources', 'admise', mettre(1, 2), 'qui n\'est pas admise'), ('sources', 'dedans', mettre(3, 1), 'qui n\'est pas admise'), ('sources', 'dedans', mettre(1, 99), 'ne compte pas'),
    ('sources', 'dehors', mettre(3, 0), 'ne dit pas la même chose que la racine'), ('sources', 'licence', mettre(1, b''), 'sans sa licence'), ('sources', 'cle', mettre(2, b'oai_alpha'), 'une seule fois'),
    ('sources', 'lue', mettre(0, b'2026-12-23'), 'que la racine')])
def test_sens_une_edition_qui_ment_sur_ses_sources_est_refusee(S, tmp_path, monkeypatch, capsys, table, champ, faux, dit):
    """« verifier » la refuse toujours ; la fiche d'une source non admise ne se montre pas, même sans lui."""
    X, d = fausse(S, tmp_path / 'fausse', table, champ, faux)
    try:
        r = X.demander('édition', commande='point', id='M%d' % (1 if champ != 'numero' else 5))
    except po.LectureImpossible as e:
        r = json.loads(str(e))
    assert 'édition refusée : « %s »' % table in r['erreur'] if 'erreur' in r else champ == 'source' and dit == 'ce ne sont pas les fiches' and r['point']['source'] in ('projets_beta',), r
    bon, dites = verifiee(monkeypatch, d, capsys)
    assert not bon and 'édition refusée : « %s »' % table in dites and dit in dites


def test_sens_une_edition_sans_ses_sources_est_refusee(S, tmp_path):
    """Des fiches, et pas de table qui dise d'où elles viennent : c'est l'édition d'avant."""
    d = tmp_path / 'edition'
    shutil.copytree(os.path.dirname(S.dossiers['édition'][0]), d)
    o = (d / 'racine.txt').read_bytes()
    for avant, apres, mot in ((rb'\ntable moissons_origine ', rb'\ntable moissons_origina ', '« moissons_origina »'), (rb'\nvaleur fiches_dehors [0-9]+', b'', 'que la racine'), (rb'\nvaleur liste_des_sources [0-9]+', b'', 'que la racine')):
        x = re.sub(avant, apres, o, count=1)
        assert x != o
        (d / 'racine.txt').write_bytes(x)
        assert mot in json.loads(str(pytest.raises(po.LectureImpossible, po.Sens, str(d)).value))['erreur']


def test_sens_les_mentions_suivent_l_edition(S, tmp_path, monkeypatch, capsys):
    """SOURCES.md : refait d'après la table à l'installation (jamais celui du dépôt), contrôlé par « verifier », refait par « sources », qui rend aussi la table."""
    vraie = os.path.dirname(S.dossiers['édition'][0])
    with open(os.path.join(vraie, 'SOURCES.md'), 'rb') as f:
        bon = f.read()
    depot = tmp_path / 'depot'
    shutil.copytree(vraie, depot, ignore=shutil.ignore_patterns('moteur'))
    (depot / 'SOURCES.md').write_text('tout est à nous', encoding='utf-8')
    monkeypatch.setattr(po, 'EDITIONS', str(tmp_path / 'installees'))
    d = po.installer(str(depot), None, True)
    f = os.path.join(d, 'SOURCES.md')
    assert open(f, 'rb').read() == bon and po.verifier()
    for abimer in (lambda: os.remove(f), lambda: open(f, 'ab').write(b'x')):
        abimer()
        capsys.readouterr()
        assert not po.verifier() and 'SOURCES.md manque ou a changé' in capsys.readouterr().out
        assert po.principal(['sources']) == 0 and open(f, 'rb').read() == bon and po.verifier()
    capsys.readouterr()
    po.principal(['sources'])
    x = json.loads(capsys.readouterr().out)
    assert x['edition'] == 'sens' and x['fiches_dehors'] == 40 - len(ENTREES) and [s['cle'] for s in x['sources'] if not s['admise']] == ['gamma', 'delta'] and x['sources'][1]['mention'].startswith('Fonds Alpha')


def test_sens_la_liste_ne_change_pas_en_route(S, tmp_path, monkeypatch):
    """L'étape des fiches finie, une autre liste est refusée : la racine porte l'empreinte de celle qui a servi. Les seize voisins des fiches sont ceux des fiches entrées."""
    base = os.path.dirname(os.path.dirname(os.path.dirname(S.dossiers['édition'][0])))
    monkeypatch.setattr(po, 'EDITIONS', str(tmp_path / 'editions'))
    bonne, autre = os.path.join(base, 'liste.json'), str(tmp_path / 'autre.json')
    lr.ecrire_json(autre, liste_des_sources(gamma=dict(raison='autre raison')))
    with pytest.MonkeyPatch.context() as mp:
        S.brancher(mp, 'entier')
        K, n = S.L.lire_etat()['K'], S.demander('entier', commande='etat') and len(S.ref['oa']['id'])
        V = np.stack([np.random.default_rng(i).permutation(n)[:K] for i in range(40)]).astype(np.uint32)
        mp.setattr(S.L, 'couche_accordee', lambda nom, etat: True)
        mp.setattr(S.L, 'fichier', lambda nom, *a, vrai=S.L.fichier: str(tmp_path / 'voisins.npy') if nom == 'moissons_voisins' else vrai(nom, *a))
        np.save(tmp_path / 'voisins.npy', V)
        d = po.construire('sens', 'moissons', sources=bonne)
        assert 'a changé depuis' in str(pytest.raises(SystemExit, po.construire, 'sens', sources=autre).value)
        d = po.construire('sens')                                # la liste a déjà servi : inutile de la redonner
        r, L = po.lire_racine(d), po.Lecteur(d)
        numeros = L.entiere('numeros')['numero']
        x = po.rangs_des_voisins(L.entiere('moissons_proches')['ecart'], K)
        assert [set(numeros[y].tolist()) for y in x] == [{int(S.ref['oa']['id'][j]) for j in V[i]} for i in ENTREES]
        lu = po.lire_racine(os.path.join(base, 'editions', 'sens')).valeurs
        assert r.valeurs == lu


def test_sens_les_directions_pour_dessiner_le_ciel(S):
    """Dans la base : la direction de chaque point de l'échantillon, et celle de chaque groupe, la moyenne de ses publications."""
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    m, sens = S.m['entier'], S.m['édition'].edition
    L, dirs = sens.lecteur, np.asarray(m.couches['oa'].mm['dir'])
    n = len(dirs)
    lignes = np.unique(np.linspace(0, n - 1, min(n, 200000)).astype(np.int64))
    lu = lambda t: L.entiere(t)['axe'].view('<i2').reshape(-1, 3)
    assert np.array_equal(lu('echantillon_directions'), dirs[lignes]) and all(sens.racine.tables[t].base for t in ('echantillon_directions', 'groupes_directions'))
    for g, x in enumerate(lu('groupes_directions').tolist()):
        s = [sum(int(v) for v in dirs[np.flatnonzero(np.asarray(m.index.groupe_de(np.arange(n))) == g), i]) for i in range(3)]
        assert x == [round(v / math.sqrt(sum(w * w for w in s)) * 32767) for v in s], g
    assert po.direction_moyenne(np.array([[5, 0, 0], [-5, 0, 0], [0, 3, 4]], np.int16), np.array([2, 0, 1])).tolist() == [[0, 0, 0], [0, 0, 0], [0, 19660, 26214]]


def test_sens_le_rang_de_chaque_point_de_l_echantillon(S, tmp_path, monkeypatch, capsys):
    """De quoi lire le titre et le numéro W de chaque point du ciel. La table est facultative : sans elle, ou pour un lecteur qui ne la connaît pas, rien ne change."""
    demandes = [dict(commande='chercher', textes=['wind price'], k=9), dict(commande='voisins', id=W(S, 3), k=5), dict(commande='titre', textes=[TITRES[50]])]
    saines = [S.demander('édition', **x) for x in demandes]
    source, sens = os.path.dirname(S.dossiers['édition'][0]), S.m['édition'].edition
    L, ici = sens.lecteur, np.array([sens.trouver(int(w)) for w in S.ref['oa']['id']])
    r = L.entiere('echantillon_rangs')['rang']
    assert np.array_equal(r, ici[np.unique(np.linspace(0, len(ici) - 1, min(len(ici), 200000)).astype(np.int64))]) and L.tables['echantillon_rangs'].base
    for x in ('d', 'cat'):
        assert np.array_equal(L.entiere('echantillon')[x], L.entiere('reperes')[x][r]), x
    sans = trafiquer(source, str(tmp_path / 'sans'), '', '', None, ('echantillon_rangs',))
    assert set(L.tables) - set(po.lire_racine(sans).tables) == {'echantillon_rangs'}
    po.poser_sources(sans, po.lire_racine(sans))
    ligne = 'sens echantillon_rangs? #echantillon rang:u32>publications\n'
    assert po.FORME.count(ligne) == 1
    for d, forme in ((sans, po.FORME), (source, po.FORME.replace(ligne, ''))):
        with monkeypatch.context() as mp:
            mp.setattr(po, 'FORME', forme)
            assert verifiee(mp, d, capsys)[0]
            mp.setenv('COSMOS_PORTABLE', d)
            X = Moteurs(S.M, S.L, S.ref, {'édition': (os.path.join(d, 'moteur'),) * 2})
            assert [nue(X.demander('édition', **x)) for x in demandes] == [nue(x) for x in saines]
    faux = trafiquer(source, str(tmp_path / 'faux'), 'echantillon_rangs', 'rang', mettre(5, len(ici)))
    bon, dit = verifiee(monkeypatch, faux, capsys)
    assert not bon and '« echantillon_rangs »' in dit and 'une valeur sort de « publications »' in dit


def test_sens_un_mot_retire_d_un_titre_n_est_plus_dans_l_index(S):
    """Les morceaux d'une adresse retirée, et tout ce qui est parti avec un numéro : ni la recherche par les mots, ni les listes lues une à une ne les donnent. Rien d'autre ne change."""
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    sens = S.m['édition'].edition
    L, ici = sens.lecteur, np.array([sens.trouver(int(w)) for w in S.ref['oa']['id']])
    montres = L.entiere('titres')['titre'].to_pylist()
    mots = lambda t: {m for m in re.findall(rb'[a-z0-9\x80-\xff]+', t.lower().replace('‐', ' ').encode()) if len(m) > 1 and not m.isdigit()}      # d'une autre écriture que liens.mots_titres
    cases = lambda t: {int(S.L.mots_titres(np.frombuffer(m, np.uint8), np.array([len(m)]))[1][0]) for m in mots(t)}
    with pytest.MonkeyPatch.context() as mp:                     # les listes de la carte entière, rang par rang ; les mots les plus courants n'en ont pas
        S.brancher(mp, 'entier')
        carte = {c: sorted(ici[S.m['entier'].index_mots().lignes(c)].tolist()) for c in range(4096)}
    titre, touches = dict(zip(ici.tolist(), TITRES)), {r for r, t in zip(ici.tolist(), TITRES) if montres[r] != t}
    restent = {r: cases(montres[r]) for r in touches}
    attendu = {c: [r for r in l if r not in touches or c in restent[r]] for c, l in carte.items()}
    partis = [titre[r] for c, l in carte.items() for r in l if r not in attendu[c]]
    assert len(touches) == 7 and all(ici[199] in attendu[c] for c in cases('éolienne pilote'))      # les mots se coupent comme dans l'index de la carte
    debuts, rangs = L.entiere('mots_debuts')['debut'].astype(np.int64), L.entiere('mots_listes')['rang'].tolist()
    assert len(debuts) == 4097 and {c: rangs[debuts[c]:debuts[c + 1]] for c in attendu} == attendu
    assert set(partis) >= set(TITRES[190:194])
    voies = lambda cote, texte: {x['id'] for q in S.demander(cote, commande='chercher', textes=[texte], mots=True, k=60, richesse_min=0)['requetes'] for x in q['resultats'] if 'mots' in x['voie']}
    quatre = {W(S, i) for i in range(190, 194)}
    for texte in ('example org', 'org example'):
        assert quatre & voies('entier', texte) and not quatre & voies('édition', texte), texte
    assert {W(S, 195), W(S, 196)} <= voies('édition', 'helpline wind') & voies('entier', 'helpline wind')      # par un mot qui reste


def test_sens_une_ligne_hors_de_la_table_se_refuse(S):
    """Une colonne calculée répondait à toute ligne : numpy la parcourait sans fin, jusqu'à prendre toute la mémoire (23/12/2026)."""
    S.demander('édition', commande='centre')
    m = S.m['édition']
    for nom in ('oa', 'sujets', 'moissons'):
        n = m.couches[nom].n
        for c, v in m.couches[nom].mm.items():
            assert len(v) == n and np.array_equal(np.asarray(v[[-1]]), np.asarray(v[[n - 1]])), (nom, c)
            for i in (n, -n - 1, [0, n], np.array([n + 5])):
                with pytest.raises(IndexError):
                    v[i]
    x = po.Calculee(3, lambda i: i * 2)
    assert list(x) == [0, 2, 4] and np.array_equal(np.asarray(x), [0, 2, 4]) and np.array_equal(x[1:], [2, 4])


TITRES = titres_varies(900)
DEMANDES = [
    dict(commande='titre', textes=[TITRES[3], TITRES[4], TITRES[4].upper() + ' !', 'Titre é 3', '?!', 'absent', TITRES[700]]), dict(commande='titre', textes=[TITRES[3]], k=2),
    dict(commande='chercher', textes=['wind price storage'], mots=True), dict(commande='chercher', textes=['wind prices risk', TITRES[50]], mots=True, k=40, richesse_min=0),
    dict(commande='chercher', textes=['énergie market'], mots=True, cites_min=5, d_max=.55, cat=['finance', 'energie', 'formel']), dict(commande='chercher', textes=['价格 le'], mots=True, k=60, richesse_min=0),
    dict(commande='chercher', textes=['wind risk'], mots=True, centre='G3', d_max=.6), dict(commande='mesurer', textes=['wind price storage']), dict(commande='mesurer', textes=[TITRES[33], 'market risks']),
    dict(commande='chercher', textes=['wind', 'storage']), dict(commande='chercher', textes=['wind'], k=40, requete='grand'), dict(commande='chercher', textes=['price'], par='cat', k=3),
    dict(commande='chercher', textes=['price'], par='cat', cat=['finance', 'energie'], k=5), dict(commande='chercher', textes=['price'], d_min=.5, d_max=.6, annee_min=1990, annee_max=2015),
    dict(commande='chercher', textes=['price'], cites_min=100, k=15), dict(commande='chercher', textes=['price'], cites_min=3, k=15), dict(commande='chercher', textes=['price'], richesse_min=0, k=60),
    dict(commande='chercher', textes=['price'], exact=True, k=30), dict(commande='chercher', textes=['price'], couche=['moissons']), dict(commande='chercher', textes=['price'], couche=['sujets', 'oa']),
    dict(commande='chercher', textes=['price'], centre='G3', d_max=.6), dict(commande='chercher', textes=['price', 'x'], centre='wind', d_min=.4, champs=['id', 'd_centre', 'groupe', 'richesse']),
    dict(commande='voisins', id='W0', graphe=True, k=4), dict(commande='voisins', id='W1', graphe=True, k=2), dict(commande='voisins', id='S7', graphe=True, k=3),
    dict(commande='voisins', id='M5', graphe=True, k=3), dict(commande='voisins', id='W0'), dict(commande='voisins', id='W1', k=30, d_max=.5), dict(commande='voisins', id='S7'), dict(commande='voisins', id='M5', couche=['oa', 'moissons']),
    dict(commande='region', textes=['wind']), dict(commande='region', direction=[0, 0, 1], angle=90), dict(commande='region', direction=[1, 0, 0], angle=90, annee_max=1950, richesse_min=0),
    dict(commande='region', direction=[1, 0, 0], angle=40, cites_min=5), dict(commande='region', cellule=0),
    dict(commande='region', direction=[0, 1, 0], angle=60, centre='W2', d_max=.6, richesse_min=20), dict(commande='point', id='M5'), dict(commande='point', id='S7'),
    dict(commande='situer', textes=['wind'], centre='G2'), dict(commande='mesurer', textes=['titre 12'], mots=False), dict(commande='mesurer', ids=['W3', 'S4'], d_centre=.5),
    dict(commande='mesurer', textes=['wind'], mots=False, centre='W5', d_centre=.6), dict(commande='mesurer', textes=['titre wind'], mots=False, d_centre=.9, n=50),
    dict(commande='ponts', textes=['price'], mecanismes=['wind', 'storage'], k=3), dict(commande='chemin', depart='wind', arrivee='price'), dict(commande='chemin', depart='W4', arrivee='centre', cites_min=0),
    dict(commande='chemin', depart='G1', arrivee='S3'), dict(commande='centre', centre='W4'), dict(commande='centre'), dict(commande='groupe', id='G3'), dict(commande='groupe', id='g14', k=3),
    dict(commande='groupe', id='G99'), dict(commande='point', id='W999999'), dict(commande='voisins', id='S999')]


@pytest.mark.parametrize('dem', DEMANDES, ids=lambda d: ' '.join(str(x) for x in d.values())[:60])
def test_sens_l_edition_repond_comme_la_carte(S, dem):
    """« W0 » : la publication de la ligne 0. Une erreur aussi doit être la même."""
    dem = {k: [W(S, int(x[1:])) if x[0] == 'W' else x for x in v] if k == 'ids' else W(S, int(v[1:])) if k in ('id', 'centre', 'depart', 'arrivee') and re.fullmatch(r'W\d{1,3}', v) else v
           for k, v in dem.items()}
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    r = S.pareil(**dem)
    assert ('erreur' in r) == (dem.get('id') in ('G99', 'W999999', 'S999')), r


def test_sens_les_themes_a_egalite_sortent_dans_le_meme_ordre(S):
    """« mesurer » compte les thèmes des voisins ; à égalité, l'ordre suivait celui des lignes, qui n'est pas le même dans l'édition et dans la carte entière
    (vu sur la vraie édition le 24/12/2026). Maintenant : le plus petit numéro de thème d'abord."""
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    egaux = 0
    for i in range(0, 120, 2):
        n = [x['n'] for x in S.pareil(commande='mesurer', ids=[W(S, i)], n=12 + i)['mesures'][0]['voisinage']['themes']]
        egaux += len(n) - len(set(n))
    assert egaux > 10                                            # l'essai voit bien des égalités


def test_sens_les_seize_voisins_sont_ceux_du_graphe(S):
    """Chaque publication, chaque sujet : les mêmes voisins que le graphe de la carte. Une demande ne lit que le bloc de sa publication."""
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    a, b, n = S.m['entier'].index, S.m['édition'], len(S.ref['oa']['id'])
    ici = np.array([b.edition.trouver(int(w)) for w in S.ref['oa']['id']])
    V = np.asarray(a.ordre[a.graphe.voisins(np.asarray(a.rang[np.arange(n)]).astype(np.int64)).ravel()]).reshape(n, -1)
    assert np.array_equal(b.index.graphe.voisins(ici), np.sort(ici[V], axis=1)) and b.index.graphe.version == a.graphe.version and b.index.graphe.K == a.graphe.K
    assert np.array_equal(b.index.numeros(ici), S.ref['oa']['id'])          # ce qui départage deux voisins de même force
    assert set(b.index.couches) == set(a.couches) >= {'sujets'}
    for nom in a.couches:
        v = a.couches[nom][0]
        assert all(np.array_equal(b.index.couches[nom][0][l], np.sort(ici[v[l]])) for l in range(len(v))), nom
    b.edition.lecteur.trace.clear()
    b.index.graphe.voisins([7, 9])
    assert b.edition.lecteur.trace == {('proches', 0)}


def test_sens_la_version_du_graphe_est_celle_que_la_carte_sert():
    """La seconde version ne sert que finie et mesurée, comme dans liens.Index."""
    lue = lambda **g2: po._version_du_graphe(types.SimpleNamespace(lire_etat=lambda: {'etapes': {'graphe': {'fini': True}, 'graphe2': g2}}))
    assert [lue(), lue(fini=True), lue(rappel=.8), lue(fini=True, rappel=.8)] == [1, 1, 1, 2]


def test_les_voisins_d_un_groupe_entier_decodes_d_un_coup():
    """Le constructeur décode le graphe par groupes entiers ; liens.Graphe point par point : mêmes voisins, pour toutes les largeurs, avec des groupes vides."""
    import liens as LI
    rng, C, places, K = np.random.default_rng(8), 40, 12, 16
    tailles = rng.integers(0, 400, C) * (rng.random(C) > .2)
    n, gv = int(tailles.sum()), np.stack([rng.permutation(C)[:places] for _ in range(C)])
    debut, groupe = np.append(0, np.cumsum(tailles)), np.repeat(np.arange(C), tailles)
    total = tailles[gv].sum(1)[groupe]
    V = np.stack([np.sort(rng.integers(0, max(1, int(t) >> int(rng.integers(0, 12))), K)) for t in total])                   # d'un bit à la largeur entière
    V[::40] = 0
    w, octets = LI.encoder(V)
    assert w.min() == 1 and w.max() >= 9
    o = (K * w.astype(np.int64) + 7) // 8

    class Faux(LI.Graphe):
        def __init__(self, blocs):
            self.K, self.n, self.debut, self.tailles, self.gv, self.largeur, self.donnees, self.blocs = K, n, debut, tailles, gv, w, octets, blocs
    blocs = (np.cumsum(o) - o)[::LI.BLOC_GRAPHE]
    g = Faux(blocs)
    for g0, g1 in ((0, C), (3, 4), (5, 21), (C - 1, C)):
        a, b = int(debut[g0]), int(debut[g1])
        assert np.array_equal(po._voisins_du_graphe(LI, g, g0, g1), g.voisins(np.arange(a, b)) if b > a else np.zeros((0, K)))
    blocs = blocs.copy()
    blocs[5] += 1
    assert 'accordent pas' in str(pytest.raises(SystemExit, po._voisins_du_graphe, LI, Faux(blocs), 0, C).value)
    g.tailles = tailles - (tailles > 0)                          # des groupes plus courts que ce que disent les voisins
    g.gv = gv[:, :1]
    assert 'hors de ses groupes' in str(pytest.raises(SystemExit, po._voisins_du_graphe, LI, g, 0, C).value)


def test_sens_ce_que_l_edition_n_a_pas_se_dit(S, tmp_path):
    w = W(S, 8)
    a, b = (S.demander(c, commande='point', id=w)['point'] for c in ('entier', 'édition'))
    assert {k for k in a if a[k] != b[k]} == {'source', 'ligne_source', 'ligne'} and b['source'] is b['ligne_source'] is b['ligne'] is None
    assert 'sans le fichier ni la ligne' in S.demander('édition', commande='point', id=w)['lecture']
    d = tmp_path / 'avant'                                       # la même, avant que le lot des seize voisins lui soit ajouté
    shutil.copytree(os.path.dirname(S.dossiers['édition'][0]), d)
    (d / 'racine.txt').write_bytes(list(po.lire_racine(str(d)).d_avant())[1].octets)
    S.dossiers['avant'] = (str(d / 'moteur'),) * 2
    for dem in (dict(commande='voisins', id=w, graphe=True, k=2), dict(commande='voisins', id='S3', graphe=True, k=2)):
        assert 'pas encore dans cette édition' in S.demander('avant', **dem)['erreur'], dem
    del S.dossiers['avant'], S.m['avant']


def test_sens_une_edition_n_apporte_aucun_programme(S, tmp_path, monkeypatch):
    """Aucun .pt, que torch.load pourrait exécuter ; et un .npz trop gros une fois déplié n'est pas écrit."""
    import torch
    d = tmp_path / 'edition'
    shutil.copytree(os.path.dirname(S.dossiers['édition'][0]), d, ignore=shutil.ignore_patterns('moteur', 'cache*'))
    monkeypatch.setattr(po, 'PIECE_MAX', 10)
    with pytest.raises(po.LectureImpossible, match='trop gros'):
        po.Sens(str(d))
    assert not list((d / 'moteur').rglob('*.npz'))
    monkeypatch.undo()
    assert po.Sens(str(d)).n and {f.suffix for f in (d / 'moteur').rglob('*') if f.is_file()} == {'.npz', '.json'} and not po.PIECE.fullmatch('carte.pt')
    monkeypatch.setattr(torch, 'load', lambda *a, **k: pytest.fail('torch.load a servi'))
    for f in ('carte.npz', 'eleve.npz'):
        assert po.lire_poids(str(d / 'moteur' / f))


def test_les_poids_reviennent_tels_quels(tmp_path):
    torch = pytest.importorskip('torch', reason='torch manque : le modèle et les poids ne se lisent pas')
    x = {'mu': torch.randn(5), 'V': torch.randn(3, 4).T, 'pente': 0.957216891446706, 'themes': ['T1', 'T2'], 'cat': torch.tensor([1, 2], dtype=torch.uint8), 'etat': {'a.weight': torch.randn(2, 2).half(), 'b.bias': torch.randn(1)}}
    o = po.archive_de_poids(x, {'etat/mots.weight': (7, 3)})
    assert o == po.archive_de_poids(x, {'etat/mots.weight': (7, 3)})
    (tmp_path / 'x.npz').write_bytes(o)
    y = po.lire_poids(str(tmp_path / 'x.npz'))
    assert y['etat'].pop('mots.weight').isnan().all() and y.keys() == x.keys() and y['etat'].keys() == x['etat'].keys() and (y['pente'], y['themes']) == (x['pente'], x['themes'])
    assert all(torch.equal(a[k], b[k]) and a[k].dtype == b[k].dtype for a, b in ((x, y), (x['etat'], y['etat'])) for k in a if hasattr(a[k], 'dtype'))


def test_sens_l_eleve_lit_ses_mots_dans_l_edition(S):
    """Les vecteurs des mots restent dans leurs blocs : même vecteur, au bit près, et seuls les mots du texte sont lus."""
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    X = np.random.default_rng(4).integers(0, 64, size=(50, 9))
    T = np.random.default_rng(4).integers(0, 6, size=(50, 3))
    with pytest.MonkeyPatch.context() as mp:
        S.brancher(mp, 'entier')
        a = S.M.Eleve('cpu').lire_jetons(X, T).numpy()
        S.brancher(mp, 'édition')
        e = S.m['édition'].edition
        b = e.eleve(S.M.Eleve)
        assert np.array_equal(a, b.lire_jetons(X, T).numpy()) and not np.isnan(a).any()
        e.lecteur.trace.clear()
        b.lire_jetons(np.array([[9, 1, 1, 50]]))
    assert {x for x in e.lecteur.trace} == {('eleve_mots', 0), ('eleve_mots', 2), ('eleve_mots', 12)}


def test_sens_la_meme_demande_lit_toujours_les_memes_blocs(S):
    lus, e = [], None
    for _ in range(2):
        for dem in (dict(commande='mesurer', textes=['titre 12'], mots=False), dict(commande='chercher', textes=['price'], centre='G3', d_max=.6)):
            S.demander('édition', **dem)
            e = S.m['édition'].edition
            lus.append(e.lecteur.lectures())
    assert lus[0] and lus[1] and lus[:2] == lus[2:]
    for _ in range(2):                                           # une petite couche est gardée en mémoire : ses blocs sont dans la preuve à chaque fois
        S.demander('édition', commande='chercher', textes=['price'], couche=['moissons'])
        assert {('moissons_codes', b) for b in range(e.lecteur.tables['moissons_codes'].blocs)} <= e.lecteur.trace


def test_sens_la_zone_rangee_s_arrete_ou_elle_le_dit(S, monkeypatch):
    """Au-delà de la distance rangée : le bon compte si tout est sur le disque ; sinon un refus, jamais le compte de la zone."""
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    a, b = S.m['entier'].index, S.m['édition'].index
    z = b.sens.racine.valeurs['zone']
    comptes = []
    for cote, x in (('entier', a), ('édition', b)):
        with pytest.MonkeyPatch.context() as mp:
            S.brancher(mp, cote)
            comptes.append([x.taille_de_zone(s) for s in (0, z // 2, z, z + 1, (z + 65535) // 2, 65535)])
    assert comptes[0] == comptes[1] and comptes[0][2] < comptes[0][4] <= comptes[0][5] == len(S.ref['oa']['id'])
    monkeypatch.setattr(b.sens.lecteur.source, 'de_loin', lambda fichier: True)
    assert b.taille_de_zone(z) == comptes[0][2]
    for f in (b.taille_de_zone, b.zone):
        with pytest.raises(po.LectureImpossible, match='toutes les publications'):
            f(z + 1)


def test_sens_les_listes_de_mots_portent_le_compte_de_leur_titre(S):
    S.demander('entier', commande='centre'), S.demander('édition', commande='centre')
    m = S.m['édition']
    ligne = np.argsort([m.edition.trouver(int(w)) for w in S.ref['oa']['id']])                           # rang dans l'édition -> ligne de la carte
    with pytest.MonkeyPatch.context() as mp:
        S.brancher(mp, 'entier')
        nombre = np.asarray(S.L.ouvrir('mots_nombre')[:])
    r, n = (np.asarray(x) for x in m._index_mots.listes)
    assert len(r) and len(np.unique(n)) > 1 and np.array_equal(n, nombre[ligne[r]])


def sans_modele(S, mp):
    """Une machine où le modèle de langue n'existe pas."""
    def absent(*a, **k):
        raise AssertionError('le modèle de langue a servi')
    for nom in ('lire_textes', 'grand', 'eleve'):
        mp.setattr(S.M.Moteur, nom, absent)


def rejouer(S, preuve, tmp_path=None):
    """Comme « portable.py rejouer », dans un moteur neuf, et là où le modèle de langue n'existe pas."""
    with pytest.MonkeyPatch.context() as mp:
        S.brancher(mp, 'édition')
        sans_modele(S, mp)
        mp.setattr(S.M.Moteur, 'PART_BALAYAGE', 9.0)             # l'index même dans un petit monde, comme dans S.demander
        mp.setenv('COSMOS_PORTABLE', S.M.EDITION)
        return po.rejouer(preuve, tmp_path and str(tmp_path / 'lectures.txt'))


def test_sens_la_preuve_se_rejoue_sans_modele_de_langue(S, tmp_path):
    vues = 0
    for dem in DEMANDES:
        dem = {k: [W(S, int(x[1:])) if x[0] == 'W' else x for x in v] if k == 'ids' else W(S, int(v[1:])) if k in ('id', 'centre', 'depart', 'arrivee') and re.fullmatch(r'W\d{1,3}', v) else v
               for k, v in dem.items()}
        court, x = S.demander('édition', **dem), S.demander('édition', preuve=True, **dem)
        if 'erreur' in x:
            continue
        p = json.loads(json.dumps(x))['preuve']                  # telle qu'elle voyage
        assert court['preuve'] == dict(p, vecteurs={'nombre': len(p['vecteurs']), 'empreinte': po.empreinte(po.en_json(p['vecteurs'], separators=(',', ':')))}), dem
        r = rejouer(S, p, tmp_path)
        assert r['verdict'] == 'identique' and r['reponse']['preuve'] == p, (dem, r)
        assert po.empreinte((tmp_path / 'lectures.txt').read_bytes()) == p['lectures']['liste'], dem
        assert bool(r['pas_controle']) == bool(p['vecteurs'])
        r = rejouer(S, court)                                    # la réponse ordinaire, mise en fichier sans rien demander de plus
        assert r['verdict'] == ('impossible' if p['vecteurs'] else 'identique') and ('--preuve FICHIER' in r.get('raison', '')) == bool(p['vecteurs']), (dem, r)
        vues += bool(p['vecteurs'])
    assert vues > 20


def test_sens_un_autre_processeur_rejoue_les_memes_reponses(S, tmp_path):
    """Un vrai second programme, sans modèle de langue, avec les instructions d'un vieux processeur, un seul fil et d'autres tailles de blocs : la même
    réponse et les mêmes lectures, demande par demande."""
    preuves = []
    for dem in DEMANDES:
        dem = {k: [W(S, int(x[1:])) if x[0] == 'W' else x for x in v] if k == 'ids' else W(S, int(v[1:])) if k in ('id', 'centre', 'depart', 'arrivee') and re.fullmatch(r'W\d{1,3}', v) else v
               for k, v in dem.items()}
        x = S.demander('édition', preuve=True, **dem)
        preuves += [x['preuve']] if 'preuve' in x else []
    (tmp_path / 'preuves.json').write_text(json.dumps(preuves), encoding='utf-8')
    code = '''import json, sys
sys.path.insert(0, sys.argv[1])
import liens, moteur, portable
moteur.Moteur.PART_BALAYAGE = 9.0
vrais = liens.mots_titres
liens.mots_titres, liens.CASES_MOTS = lambda o, l: (vrais(o, l)[0], vrais(o, l)[1] >> 14), 4096      # les cases du petit monde
for p in json.load(open(sys.argv[2], encoding='utf-8')):
    r = portable.rejouer(p)
    print(json.dumps([r['verdict'], r.get('raison'), r.get('reponse', {}).get('preuve', {}).get('lectures') == p['lectures'], p['demande']]))
'''
    vieux = getattr(getattr(np, '_core', None) or np.core, '_multiarray_umath').__cpu_dispatch__
    env = dict(os.environ, COSMOS_PORTABLE=os.path.dirname(S.dossiers['édition'][0]), ATEN_CPU_CAPABILITY='default', MKL_ENABLE_INSTRUCTIONS='SSE4_2', NPY_DISABLE_CPU_FEATURES=' '.join(vieux),
               OMP_NUM_THREADS='1', PYTHONIOENCODING='utf-8', HF_HUB_OFFLINE='1', COSMOS_MOTEUR='')
    p = subprocess.run([sys.executable, '-W', 'ignore', '-c', code, os.path.dirname(po.__file__), str(tmp_path / 'preuves.json')], capture_output=True, text=True, encoding='utf-8', env=env)
    r = [json.loads(l) for l in p.stdout.splitlines()]
    assert len(r) == len(preuves) > 40 and [x for x in r if x[:3] != ['identique', None, True]] == [], p.stderr[-2000:]


def test_sens_une_preuve_fausse_ne_passe_pas(S):
    x = json.loads(json.dumps(S.demander('édition', commande='chercher', textes=['price', 'wind'], centre='wind', k=5, preuve=True)))
    p = x['preuve']
    assert {v[0] for v in p['vecteurs']} == {'adaptee', 'grand', 'place'} and rejouer(S, x)['verdict'] == 'identique'
    n = [v[2] for v in p['vecteurs'] if v[:2] == ['adaptee', 'price']][0]
    autre = [[a, b, n if a == 'adaptee' else c] for a, b, c in p['vecteurs']]                             # les nombres d'un autre texte : une autre réponse
    assert rejouer(S, dict(p, vecteurs=autre))['verdict'] == 'différente' == rejouer(S, dict(p, reponse='0' * 32))['verdict']
    for faux, mot in ((dict(p, vecteurs=p['vecteurs'][:1]), 'ne porte pas'), (dict(p, vecteurs=[['adaptee', 'price', n[:-8]]]), 'refusée'), (dict(p, vecteurs=[[1]]), 'refusée'),
                      (dict(p, vecteurs={'nombre': 2}), '--preuve'), (dict(p, edition='0' * 64), 'aucune édition'), (dict(p, demande={'commande': 'effacer'}), 'refusée'), (dict(p, demande={}), 'refusée')):
        r = rejouer(S, faux)
        assert r['verdict'] == 'impossible' and mot in r['raison'], (faux, r)


def test_sens_le_centre_choisi_est_dans_la_preuve(S):
    """Les blocs lus pour trouver le centre demandé comptent comme les autres."""
    w = W(S, 5)
    S.demander('édition', commande='chercher', textes=['price'], centre=w, k=1)
    e = S.m['édition'].edition
    assert ('codes', e.trouver(int(w[1:])) // 16) in e.lecteur.trace and any(t == 'par_numero' for t, _ in e.lecteur.trace)


class Sondes:
    """SONDE sur la carte entière et sur l'édition : chacune son service, son journal et ses sessions."""

    def __init__(self, S, base):
        import langage as LG
        self.S, self.LG, self.base, self.ex = S, LG, base, {}

    def dire(self, cote, texte):
        LG, d = self.LG, str(self.base / ('entier' if cote == 'entier' else 'edition'))
        with pytest.MonkeyPatch.context() as mp:
            self.S.brancher(mp, cote)
            mp.setitem(sys.modules, 'tiktoken', None)
            mp.setitem(sys.modules, 'langage', LG)               # pickle doit retrouver ce module-ci
            mp.setattr(LG, 'DOSSIER', d)
            for nom, x in (('F_JOURNAL', 'journal.jsonl'), ('F_TABLEAU', 'tableau.jsonl'), ('F_MACHINE', 'machine.json'), ('D_SESSIONS', 'sessions')):
                mp.setattr(LG, nom, os.path.join(d, x))
            vraie = LG.Planificateur.estimer                     # la carte entière choisit l'index, comme sur les vraies données
            mp.setattr(LG.Planificateur, 'estimer', lambda self, route, *a: vraie(self, route, *a) + (1e6 if route == 'exact' else 0))
            if cote not in self.ex:
                self.ex[cote] = LG.Executeur(processeur=True)
                self.ex[cote].b.m.B, self.ex[cote].b.m.PART_BALAYAGE = 256, 9.0
                if cote == 'entier':
                    restreindre(self.ex[cote].b.m)
            return self.ex[cote].demander(texte)[0]


@pytest.fixture(scope='module')
def P(S, tmp_path_factory):
    yield Sondes(S, tmp_path_factory.mktemp('sonde'))


SONDE = ['a=find "wind" 12; a show 12 itycdskhq', 'find "price" each 2', 'b=find "price" far 45 cites 5 since 1990 until 2015; b sum', 'c=find "storage" 40 in e,f rich 0; c top 5 c',
         'c near 55; c rank "wind" show 5', 'nb a1', 'nb M5 lay m', 'd=find "wind" 6 lay m; d show 6 itd', 'e=a and c; count e', 'e=a or b; e show 20 i', 'e=b not a; e show 20 is', 'a gap "price"', 'pt a1', 'pt S7',
         'pos "wind"', 'pos a2', 'reg a1', 'path a1 "price"', 'ctr "storage"; f=find "wind" 9 near 60; f show 9 id', 'ctr origin; find a3 5', 'find G3 5', 'g=find "price" near 30; g show 10 id', 'show W999999', 'a where y >= 2000 show 5 iy',
         'a cats e top 3 y', 'a top 12 d show 12 id', 'a top 12 g', 'h=words "wind price storage" 20; h show 20 its', 'words "énergie" 5', 'title "%s"' % TITRES[3], 'title "nulle part"',
         'meas "wind price storage"', 'a meas 3', 'i=find a3 near 30; i show 10 id', 'j=a grow 3; j show 40 is', 'a top 2 grow; count', 'i grow 2 near 60 show 30 id']


def test_sens_ce_qui_ne_demande_pas_le_modele_de_langue(S, monkeypatch, tmp_path):
    """La liste de FORMAT.md, § 8. SONDE neuve : son démarrage non plus ne demande pas le modèle."""
    P, w = Sondes(S, tmp_path), W(S, 9)
    sans_modele(S, monkeypatch)
    for dem in (dict(commande='titre', textes=[TITRES[3]]), dict(commande='voisins', id=w), dict(commande='point', id=w), dict(commande='groupe', id='G3'), dict(commande='region', cellule=0),
                dict(commande='region', direction=[1, 0, 0], angle=40), dict(commande='chemin', depart=w, arrivee='S3'), dict(commande='chemin', depart='G1', arrivee='centre'), dict(commande='mesurer', ids=[w, 'S4'])):
        r = S.demander('édition', **dem)
        assert 'erreur' not in r and r['preuve']['vecteurs']['nombre'] == 0, (dem, r)
    for x in ('kw "wind"', 'title "%s"' % TITRES[3], 'q=nb %s 5; q show 5 it' % w, 'pt %s' % w, 'q=find %s 5; q rank G3 show 5 is' % w, 'path %s S3' % w):
        r = P.dire('édition', '@sans ' + x)
        assert not re.search(r'(?m)^E ', r) and 'a servi' not in r, (x, r)
    with pytest.raises(AssertionError, match='a servi'):
        S.demander('édition', commande='chercher', textes=['un texte jamais lu'])


def test_sens_sonde_dit_une_erreur_entiere(S, monkeypatch, tmp_path):
    """Coupée à 200 signes jusqu'au 24/12/2026 : l'agent ne voyait pas ce qui lui restait à faire."""
    P = Sondes(S, tmp_path)

    def refuser(*a, **k):
        raise ValueError('mot ' * 95 + 'la fin')
    monkeypatch.setattr(S.M.Moteur, 'lire_textes', refuser)
    r = P.dire('édition', '@coupe find "un texte jamais lu"')
    assert re.search(r'(?m)^E mot .* la fin$', r), r


def test_sens_sonde_repond_comme_sur_la_carte(P):
    """Les mêmes demandes, dans le même ordre, sous le même nom : les mêmes lignes, aux adresses mail et aux numéros de téléphone près. (« near » hors de la zone rangée le dit en plus.)"""
    dites = []
    for x in SONDE:
        a, b = (re.sub(r'\d+(\.\d+)?m?s\b', 'T', P.dire(c, '@ana ' + x)) for c in ('entier', 'édition'))
        lignes = [l for l in b.split('\n') if not l.startswith('! near: index search in this portable edition')]
        dites += [x] * (len(b.split('\n')) - len(lignes))
        assert sans_rien(b) == b, x
        assert sans_rien(a).split('\n') == lignes, x
    assert [x[:20] for x in dites] == ['ctr "storage"; f=fin', 'g=find "price" near ']      # autre centre ; filtre des titres vides. « i » : par la zone, comme la carte


def test_sens_grow_a_egalite_le_plus_petit_numero(P, monkeypatch):
    """« grow » garde les K voisins les plus ressemblants de chaque source ; à ressemblance égale, le plus petit numéro W : la même liste sur toute machine."""
    P.dire('entier', '@zoe a=find "wind" 1')
    b, egaux = P.ex['entier'].b, 0
    ix, n, vrais = b.m.index, P.S.ref['oa']['id'], b.vecteurs
    briques = object.__getattribute__(b, '_b')                   # l'objet lui-même : « b » ne fait que transmettre, et pytest 9.2 ne sait pas y remettre l'ancienne valeur
    monkeypatch.setattr(briques, 'vecteurs', lambda cles: np.round(vrais(cles) * 4) / 4)       # des codes grossiers : beaucoup d'ex æquo
    for l in range(0, len(n), 97):
        v = np.asarray(ix.ordre[ix.graphe.voisins(np.asarray(ix.rang[[l]]).astype(np.int64)).ravel()]).astype(np.int64)
        z = b.vecteurs(np.array([l, *v])).astype(np.float64)
        s = (z[1:] * z[0]).sum(1).astype(np.float32)
        suite = sorted((-float(x), int(n[j])) for x, j in zip(s, v) if j != l)
        for k in (2, 16):
            r = P.dire('entier', '@zoe a=W%d; b=a grow %d rich 0; b show 40 i' % (n[l], k))
            lus = [int(x) for x in re.findall(r'W(\d+)', r) if int(x) != n[l]]
            assert lus == [w for _, w in suite[:k]], (l, k, r)
        egaux += len({x for x, _ in suite}) < len(suite)
    assert egaux > 3                                             # sans ex æquo, l'essai ne dirait rien


def test_sens_sonde_dit_ses_donnees_et_ses_pannes(P, monkeypatch):
    """Le journal porte l'empreinte de l'édition, la même sur toute machine ; une panne de lecture est une erreur dite, pas une réponse."""
    P.dire('édition', '@bob a=find "wind" 5')
    ex = P.ex['édition']
    jeu = 'edition-' + po.lire_racine(os.path.dirname(P.S.dossiers['édition'][0])).empreinte
    assert ex.journal.entrees[-1]['c']['jeu'] == jeu if 'c' in ex.journal.entrees[-1] else ex.journal.entrees[-1]['jeu'] == jeu
    assert 'same' in P.dire('édition', '@bob replay r%d' % ex.journal.entrees[-1]['r'])
    s = P.dire('édition', '@bob state')
    assert 'data edition sens %s W900' % jeu[8:16] in s and 'graph K4' in s, s
    e, n = ex.b.m.edition.lecteur, len(ex.journal.entrees)
    e.decodes.clear()
    monkeypatch.setattr(e.source, 'lire', lambda *a: po.impossible('le dépôt ne répond pas'))
    r = P.dire('édition', '@bob b=find "price" 5; b show 5')
    assert 'le dépôt ne répond pas' in r and 'b n' not in r, r


# ---------------------------------------------------------------- une édition fausse, scellée comme une vraie : le sens, les mots, les seize voisins
def fausse(S, dossier, table, champ, faux):
    """Le même petit monde, lu dans une édition dont cette colonne ment."""
    d = trafiquer(os.path.dirname(S.dossiers['édition'][0]), str(dossier), table, champ, faux)
    return Moteurs(S.M, S.L, S.ref, {'édition': (os.path.join(d, 'moteur'),) * 2}), d


@pytest.mark.parametrize('quoi', ['écart énorme', 'somme qui dépasse'])
def test_sens_un_voisin_au_dela_des_publications_est_refuse(S, tmp_path, quoi):
    """La demande de l'orchestrateur (23/12/2026) : « voisins --graphe » et « grow » sur une table de voisins qui ment. Avant, une exception de Python."""
    n = S.demander('édition', commande='etat') and S.m['édition'].couches['oa'].n
    faux = mettre(slice(1, None, 4), 0xFFFFFFFF) if quoi == 'écart énorme' else mettre(slice(1, None, 4), n)      # la seconde : chaque écart paraît possible, pas leur somme
    for table, w in (('proches', W(S, 0)), ('sujets_proches', 'S7')):
        X, d = fausse(S, tmp_path / table, table, 'ecart', faux)
        dit = 'édition refusée : « %s », champ « ecart » : une valeur sort de « publications »' % table
        with pytest.raises(po.LectureImpossible) as e:
            r = X.demander('édition', commande='voisins', id=w, graphe=True, k=3)
            raise po.LectureImpossible(json.dumps(r, ensure_ascii=False))
        assert json.loads(str(e.value))['erreur'] == dit
        assert 'erreur' not in X.demander('édition', commande='voisins', id=w, k=3)             # sans cette table, elle répond
    r = Sondes(fausse(S, tmp_path / 'grow', 'proches', 'ecart', faux)[0], tmp_path / 'sonde').dire('édition', '@zoe a=nb %s 5; b=a grow 3; b show 5 is' % W(S, 0))
    assert 'E édition refusée : « proches », champ « ecart »' in r and 'internal' not in r and 'Error' not in r


@pytest.mark.parametrize('table, champ, faux', [
    ('groupes', 'n', mettre(0, 0)), ('groupes', 'nq', mettre(slice(None), GRAND)), ('groupes', 'theme', mettre(slice(None), 60000)), ('groupes_voisins', 'voisin', lambda x: x + 5000),
    ('groupes_representants', 'rang', lambda x: x + 5000), ('reperes', 'theme', mettre(slice(None), 60000)), ('reperes', 'cat', mettre(slice(None), 200)), ('sujets', 'theme', mettre(slice(None), 60000)),
    ('moissons', 'cat', mettre(slice(None), 8)), ('zone', 'rang', mettre(slice(None), GRAND)), ('zone', 'd', lambda x: x[::-1]), ('mots_listes', 'rang', mettre(slice(None), GRAND)), ('mots_listes', 'rang', lambda x: np.zeros_like(x)),
    ('mots_debuts', 'debut', lambda x: x[::-1]), ('titres_exacts', 'rang', mettre(slice(None), GRAND)), ('titres_debuts', 'debut', lambda x: x + 5000)])
def test_sens_une_edition_qui_ment_est_refusee(S, tmp_path, monkeypatch, capsys, table, champ, faux):
    X, d = fausse(S, tmp_path / 'fausse', table, champ, faux)
    refus = 0
    ix = S.demander('édition', commande='etat') and S.m['édition'].index_mots()
    mots = sorted({m for t in TITRES for m in ix.termes(t or '')}, key=lambda m: (-sum(len(ix.lignes(c)) for c in ix.termes(m)[m][1]), m))[:3]      # ceux que le plus de titres portent
    for dem in (dict(commande='voisins', id=W(S, 1), k=4), dict(commande='voisins', id='S7', graphe=True, k=3), dict(commande='point', id='M5'), dict(commande='titre', textes=TITRES[3:6]),
                dict(commande='chercher', textes=[' '.join(mots)], mots=True, k=4), dict(commande='chercher', textes=['price'], par='cat', k=3), dict(commande='mesurer', textes=['wind price']),
                dict(commande='groupe', id='G3'), dict(commande='chemin', depart=W(S, 4), arrivee='centre', cites_min=0)):
        saine = S.demander('édition', **dem)
        try:
            r = X.demander('édition', **dem)
        except po.LectureImpossible as e:
            r = json.loads(str(e))
        assert 'édition refusée : « %s »' % table in r['erreur'] if 'erreur' in r else nue(r) == nue(saine), dem
        refus += 'erreur' in r
    assert refus
    bon, dit = verifiee(monkeypatch, d, capsys)
    assert not bon and 'édition refusée : « %s »' % table in dit


@pytest.mark.parametrize('table, champ, faux', [('eleve_mots', 'valeur', 0x7FC00000), ('eleve_mots', 'valeur', 0x7F7FFFFF), ('groupes_vecteurs', 'axe', 0xFF800000), ('groupes_voisins', 'ressemblance', 0xFFFF), ('groupes_voisins', 'ressemblance', 0x7C00)],
                         ids=['pas un nombre', 'énorme', 'infini', 'pas un nombre, 16 bits', 'infini, 16 bits'])
def test_sens_un_nombre_a_virgule_impossible_est_refuse(S, tmp_path, monkeypatch, capsys, table, champ, faux):
    """Une question lue avec un tel nombre donnait « pas un nombre » partout, puis une exception de Python dans SONDE (vu le 23/12/2026)."""
    d = trafiquer(os.path.dirname(S.dossiers['édition'][0]), str(tmp_path / 'fausse'), table, champ, mettre(1, faux))
    with pytest.raises(po.LectureImpossible, match='« %s », champ « %s » : ce n.est pas un nombre' % (table, champ)):
        po.Sens(d).lecteur.lire([(table, [0])])
    bon, dit = verifiee(monkeypatch, d, capsys)
    assert not bon and '« %s », champ « %s »' % (table, champ) in dit


def test_sens_une_tranche_demesuree_ne_se_fabrique_pas(S, monkeypatch):
    """Des lignes annoncées, jamais lues : la liste de leurs numéros prendrait des milliers de Go."""
    S.demander('édition', commande='etat')
    m = S.m['édition']
    L, ix = m.edition.lecteur, m.index
    for nom, faire in (('codes', lambda: po.Colonne(L, 'codes', None, 'i1', m.edition.D)[5:]), ('sujets', lambda: po.Gardee(L, 'sujets', 'd')[0])):
        monkeypatch.setitem(L.tables, nom, L.tables[nom]._replace(nombre=m.edition.D << 40))
        assert 'remplirait la mémoire' in str(pic(faire)[0])
    monkeypatch.setattr(ix, 'tailles', ix.tailles + (1 << 40))
    for faire in (lambda: ix.rassembler([0, 1], False), lambda: ix.groupes_vers(np.zeros(m.edition.D), -1.0)):
        assert 'remplirait la mémoire' in str(pic(faire)[0])


def avec_piece(S, dossier, nom, o):
    """L'édition du petit monde, où ce petit fichier-là dit autre chose. Toutes ses empreintes sont justes."""
    d = os.path.dirname(S.dossiers['édition'][0])
    x = {k: v.to_pylist() if hasattr(v, 'to_pylist') else v.tolist() for k, v in po.Lecteur(d).entiere('pieces').items()}
    i = x['nom'].index(nom)
    a, b = sum(x['octets'][:i]), sum(x['octets'][:i + 1])
    for k, (table, champ, faux) in enumerate([
            ('pieces_octets', 'octet', lambda y: np.concatenate([y[:a], np.frombuffer(o, np.uint8), y[b:]])), ('pieces', 'octets', mettre(i, len(o))),
            ('pieces', 'empreinte', lambda y: y[:i] + [hashlib.sha256(o).hexdigest().encode()] + y[i + 1:])]):
        d = trafiquer(d, str(dossier) + str(k), table, champ, faux)
    return d


def tableau_qui_ment():
    """Un .npz dont un tableau annonce mille milliards de lignes et en donne une."""
    import io
    import zipfile
    f = io.BytesIO()
    with zipfile.ZipFile(f, 'w') as z:
        o = io.BytesIO()
        np.lib.format.write_array_header_1_0(o, {'descr': '<f4', 'fortran_order': False, 'shape': (10 ** 12, 48)})
        z.writestr('V.npy', o.getvalue() + bytes(192))
    return f.getvalue()


@pytest.mark.parametrize('nom, o', [('reduction.npz', tableau_qui_ment()), ('liens/etat.json', b'{"C": "%s"}' % (b'x' * 4_000_000))], ids=['tableau démesuré', 'json démesuré'])
def test_sens_un_petit_fichier_demesure_est_refuse(S, tmp_path, nom, o):
    """À la première ouverture, et aussi quand le dossier est arrivé avec ce fichier déjà posé."""
    d = avec_piece(S, tmp_path / 'e', nom, o)
    dit = 'édition refusée : %s est illisible, ou trop gros' % nom
    assert dit in str(pic(lambda: po.Sens(d))[0]) and not os.path.exists(os.path.join(d, 'moteur', nom))
    os.makedirs(os.path.dirname(os.path.join(d, 'moteur', nom)), exist_ok=True)
    with open(os.path.join(d, 'moteur', nom), 'wb') as f:
        f.write(o)
    assert dit in str(pic(lambda: po.Sens(d))[0])


@pytest.mark.parametrize('table', ['mots_comptes', 'mots_debuts'])
def test_sens_une_table_des_mots_sans_toutes_ses_cases_est_refusee(S, tmp_path, table):
    """La case d'un mot se calcule sans l'édition : une table plus courte ferait échouer la lecture au milieu d'une réponse."""
    source = os.path.dirname(S.dossiers['édition'][0])
    n = po.lire_racine(source).tables['mots_listes'].nombre
    faux = [np.full(5, 7, np.uint32)] if table == 'mots_comptes' else [np.array([0, n, n, n, n], np.uint64)]
    d = trafiquer(source, str(tmp_path / 'e'), table, None, faux)
    X = Moteurs(S.M, S.L, S.ref, {'édition': (os.path.join(d, 'moteur'),) * 2})
    assert '« %s » a %d cases, il en faut' % (table, 5 - (table == 'mots_debuts')) in str(pic(lambda: X.demander('édition', commande='etat'))[0])


@pytest.mark.parametrize('champ', ['C', 'n'])
def test_sens_l_etat_de_l_index_compte_comme_l_edition(S, tmp_path, champ):
    source = os.path.dirname(S.dossiers['édition'][0])
    S.demander('édition', commande='etat')                       # pose les petits fichiers dans moteur/
    etat = po.lire_json(source, 'moteur', 'liens', 'etat.json')
    d = avec_piece(S, tmp_path / 'e', 'liens/etat.json', json.dumps(dict(etat, **{champ: 10 ** 15})).encode())
    X = Moteurs(S.M, S.L, S.ref, {'édition': (os.path.join(d, 'moteur'),) * 2})
    assert 'liens/etat.json ne compte pas' in str(pic(lambda: X.demander('édition', commande='etat'))[0])


def test_des_poids_absents_demesures_sont_refuses(tmp_path):
    torch = pytest.importorskip('torch', reason='torch manque : le modèle et les poids ne se lisent pas')
    for forme in ((7, 10 ** 12), (7, 0), (-1, 3), (7, 2.5)):
        (tmp_path / 'x.npz').write_bytes(po.archive_de_poids({'mu': torch.zeros(2)}, {'etat/mots.weight': forme}))
        assert 'tableau démesuré' in str(pic(lambda: po.lire_poids(str(tmp_path / 'x.npz')))[0])


@pytest.mark.parametrize('quoi', ['date', 'empreinte', 'json', 'npz'])
def test_sens_un_petit_fichier_faux_est_refuse(S, tmp_path, quoi):
    """« pieces » : les petits fichiers que le moteur lit tels quels. Une date, une empreinte ou un contenu impossibles : l'édition est refusée, rien n'est cru."""
    source = os.path.dirname(S.dossiers['édition'][0])
    x = {k: v.to_pylist() if hasattr(v, 'to_pylist') else v.tolist() for k, v in po.Lecteur(source).entiere('pieces').items()}
    nom = {'npz': 'reduction.npz', 'json': 'liens/etat.json'}.get(quoi, 'themes.json')
    i = x['nom'].index(nom)
    a, b = sum(x['octets'][:i]), sum(x['octets'][:i + 1])
    o = b'x' + po.Lecteur(source).entiere('pieces_octets')['octet'][a + 1:b].tobytes()
    if quoi in ('date', 'empreinte'):
        d = trafiquer(source, str(tmp_path / 'f'), 'pieces', quoi, lambda y: y[:i] + [b'hier' if quoi == 'date' else b'0' * 64] + y[i + 1:])
    else:
        d = trafiquer(source, str(tmp_path / 'e'), 'pieces_octets', 'octet', mettre(a, ord('x')))
        d = trafiquer(d, str(tmp_path / 'f'), 'pieces', 'empreinte', lambda y: y[:i] + [hashlib.sha256(o).hexdigest().encode()] + y[i + 1:])
    with pytest.raises(po.LectureImpossible, match='édition refusée : ' + {'date': '« pieces », champ « date »', 'empreinte': 'themes.json n.a pas', 'json': 'liens/etat.json est illisible', 'npz': 'reduction.npz est illisible'}[quoi]):
        po.Sens(d)


def test_sens_les_noms_des_regions_sont_dans_l_edition(S):
    """La liste de la carte telle quelle, sans les codes, et sans adresse mail. Une carte sans cette liste donne une édition juste : le moteur ne la lit pas."""
    d = os.path.dirname(S.dossiers['édition'][0])
    S.demander('édition', commande='centre')
    voulu = [{k: v for k, v in x.items() if k != 'code'} for x in REGIONS]
    voulu[1]['nom'] = 'Réseaux (%s)' % po.RETIREE
    assert lr.lire_json(os.path.join(d, 'moteur', 'etiquettes.json')) == voulu
    assert po.Lecteur(d).entiere('pieces')['nom'].to_pylist()[-1] == 'etiquettes.json'


def test_sens_la_commande_rejouer_dit_l_edition_refusee(S, tmp_path):
    """En vraie ligne de commande : c'est l'édition qui est refusée, pas la demande ; code 2, jamais « différente ». Le petit monde, rangé en 4 096 cases, est refusé tel quel."""
    p = S.demander('édition', commande='voisins', id=W(S, 0), graphe=True, k=3, preuve=True)['preuve']
    (tmp_path / 'preuve.json').write_text(json.dumps(p), encoding='utf-8')
    r = lancer('portable.py', 'rejouer', str(tmp_path / 'preuve.json'), COSMOS_PORTABLE=os.path.dirname(S.dossiers['édition'][0]))
    x = json.loads(r.stdout.decode('utf-8').splitlines()[-1])
    assert (r.returncode, x['verdict'], x['cause']) == (2, 'impossible', 'absente') and x['raison'].startswith('édition refusée : « mots_comptes » a 4 096 cases, il en faut'), r.stderr[-500:]


def test_sens_aucune_publication_assez_citee(S, tmp_path):
    """Des groupes où rien n'est assez cité : « ponts » s'arrêtait sur une exception de Python."""
    X, _ = fausse(S, tmp_path / 'fausse', 'groupes', 'nq', mettre(slice(None), 0))
    assert 'erreur' not in X.demander('édition', commande='ponts', textes=['price'], mecanismes=['wind'], k=3)

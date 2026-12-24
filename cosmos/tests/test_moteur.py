# -*- coding: utf-8 -*-
"""Tests du moteur de requêtes (moteur.py) : comportement actuel, sur un petit monde fabriqué et sur les données d'essai.

Le petit monde (tmp_path, 900 publications, 60 sujets, 40 moissons, codes de 8 octets) a tous les fichiers du vrai moteur :
réduction, couches, index, graphe, fiches, richesse. Chaque réponse est comparée à un calcul de référence écrit ici à part
(numpy, tout le tableau). Les textes ne passent par aucun modèle : « =W123 » vaut le vecteur du point W123, tout autre
texte un vecteur tiré de son empreinte. Rien n'est écrit dans brut/ : les constantes de chemin sont remplacées.
"""
import hashlib
import http.client
import http.server
import itertools
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

for nom in 'torch', 'zstandard':                                 # le moteur et son petit monde en ont besoin : sans eux, sautés avec la raison, pas 180 échecs
    pytest.importorskip(nom)

ICI = os.path.dirname(os.path.abspath(__file__))
TOL = 2e-4                                                      # scores arrondis à 4 décimales des deux côtés
N, D, C, K = 900, 8, 15, 4


# ---------------------------------------------------------------- brancher les modules sur un dossier
CHEMINS_M = {'MOTEUR': '', 'F_RED': 'reduction.npz', 'F_THEMES': 'themes.json'}
CHEMINS_CACHE = {'PLACES': 'places', 'F_CARTE': 'carte.pt', 'F_IDS': 'gardes_ids.npy', 'F_MOISSONS': 'moissons.parquet'}


def brancher(mp, dossier, cache):
    """Remplace dans moteur.py et liens.py tous les chemins de fichiers."""
    import liens
    import moteur
    for nom, f in CHEMINS_M.items():
        mp.setattr(moteur, nom, os.path.join(dossier, f) if f else str(dossier))
    for nom, f in CHEMINS_CACHE.items():
        mp.setattr(moteur, nom, os.path.join(cache, f))
    mp.setattr(moteur, 'EDITION', None)                         # les données complètes du petit monde, même là où une édition est installée
    d = os.path.join(dossier, 'liens')
    mp.setattr(liens, 'DOSSIER', d)
    mp.setattr(liens, 'F_ETAT', os.path.join(d, 'etat.json'))
    mp.setattr(liens, 'F_JOURNAL', os.path.join(dossier, 'liens.log'))
    mp.setattr(liens, 'F_MANIFESTE', os.path.join(d, 'manifeste.json'))
    mp.setattr(liens, 'TEMP', os.path.join(dossier, '_temp'))
    mp.setattr(moteur, 'memoire_gpu', None)                    # jamais la carte graphique
    return moteur, liens


class FauxPlaceur:
    """Place un vecteur sans la carte : distance et direction lues dans ses trois premiers nombres."""

    def placer(self, X):
        X = X.numpy()
        D3 = X[:, :3] / np.linalg.norm(X[:, :3], axis=1, keepdims=True)
        return np.clip(0.5 - X[:, 3], 0, 1), D3, np.full(len(X), 2), np.tile([1, 2, 3], (len(X), 1))


def faux_textes(mp, moteur):
    import torch

    def lire(self, textes):
        if not textes:
            return None
        Z = []
        for x in textes:
            if x[:1] == '=':
                Z.append(self.resoudre_bout(x[1:], None)['z'])
            else:
                z = np.random.default_rng(int(hashlib.md5(x.encode()).hexdigest()[:8], 16)).normal(size=self.red.D)
                Z.append((z / np.linalg.norm(z)).astype(np.float32))
        return torch.from_numpy((np.stack(Z) @ self.red.V.T).astype(np.float32))
    mp.setattr(moteur.Moteur, 'lire_textes', lire)
    mp.setattr(moteur.Moteur, 'prelire', lambda self, textes: None)
    mp.setattr(moteur.Moteur, 'grand', lambda self: None)
    mp.setattr(moteur.Moteur, 'placeur', lambda self: FauxPlaceur())


# ---------------------------------------------------------------- le petit monde
def norme(x):
    return x / np.linalg.norm(x, axis=-1, keepdims=True)


def ecrire_couche(moteur, dossier, nom, col, fichiers, red_date):
    d = os.path.join(dossier, nom)
    os.makedirs(d)
    for c, v in col.items():
        np.save(os.path.join(d, c + '.npy'), v)
    n = sum(f['lignes'] for f in fichiers)
    signature = json.dumps([[f['k'], f['nom'], f['lignes'], f['octets']] for f in fichiers] + [D, True, red_date])
    json.dump({'couche': nom, 'n': n, 'D': D, 'signature': signature, 'fichiers': fichiers, 'faits': [f['k'] for f in fichiers],
               'date': '2026-12-21 12:00:00'}, open(os.path.join(d, 'index.json'), 'w'))
    return signature


CITES_PAUVRES = {94: False, 95: True, 99: True, 100: True, 110: True}   # citations d'un titre pauvre -> gardé par le filtre ?
PAUVRES = np.arange(20, 20 + len(CITES_PAUVRES))                 # leurs lignes dans le petit monde


def fabriquer(moteur, liens, dossier, cache, titres=None):
    """Écrit tous les fichiers du petit monde ; rend les tableaux de référence."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    import torch
    import zstandard
    from outils import cellules
    g = np.random.default_rng(7)
    os.makedirs(os.path.join(dossier, 'liens'))
    os.makedirs(os.path.join(cache, 'places'))
    V = np.linalg.qr(g.normal(size=(16, D)))[0].astype(np.float32)
    ech = (np.linspace(0.8, 1.2, D) / 127).astype(np.float32)
    np.savez(os.path.join(dossier, 'reduction.npz'), V=V, echelle=ech, normaliser=np.array(1), tableau=np.array(json.dumps([{'D': D, 'normaliser': True}])))
    red_date = moteur.date_fichier(os.path.join(dossier, 'reduction.npz'))
    json.dump({'noms': [None] + ['Thème %d' % i for i in range(1, 6)]}, open(os.path.join(dossier, 'themes.json'), 'w'))
    z0 = norme(g.normal(size=D)).astype(np.float32)
    torch.save({'centre': torch.from_numpy(V @ z0)}, os.path.join(cache, 'carte.pt'))
    axes = norme(g.normal(size=(C, D)))

    def couche(n):
        t = g.integers(C, size=n)
        code = np.clip(np.round(norme(axes[t] + 0.35 * g.normal(size=(n, D)) / math.sqrt(D) * 2) / ech), -127, 127).astype(np.int8)
        z = norme(code * ech)
        d = np.clip((1 - z @ z0) / 2, 0, 1)
        dirs = norme(g.normal(size=(n, 3)))
        ann = np.where(g.random(n) < 0.05, 0, g.integers(1960, 2027, size=n))
        return z, {'code': code, 'dir': np.round(dirs * 32767).astype('<i2'), 'd': np.floor(d * 65535).astype('<u2'),
                   'cellule': cellules(dirs, d).astype('<u4'), 'cat': (t % 8).astype('u1'), 'an': moteur.octet_annee(ann),
                   'cites': np.zeros(n, 'u1'), 'theme': (1 + t % 5).astype('<u2'), 'id': np.arange(n).astype('<u8'),
                   'ex': np.ones(n, '<u2')}, ann
    m = {}
    # publications, en deux fichiers d'origine (le n° 1 n'existe pas : numéros troués comme dans la vraie collecte)
    z, col, ann = couche(N)
    cites = np.where(g.random(N) < 0.4, g.integers(0, 5, size=N), np.round(np.exp(g.uniform(1.6, 6, size=N)))).astype(np.int64)
    cites[PAUVRES] = list(CITES_PAUVRES)
    col['cites'] = moteur.octet_cites(cites)
    ids = 1000 + 7 * g.permutation(N)
    col['id'] = ids.astype('<u8')
    richesse = g.integers(8, 120, size=N).astype('u1')           # demi-bits : 4 à 60 bits, seuil par défaut 16 bits = 32
    richesse[PAUVRES] = 16                                       # 8 bits : sous le seuil par défaut
    titres = titres or ['Titre é %d' % i for i in range(N)]
    fichiers, a = [], 0
    for k, lignes in ((0, 500), (2, N - 500)):
        f = os.path.join(cache, 'places', 'oa_%04d.parquet' % k)
        s = slice(a, a + lignes)
        pq.write_table(pa.table({'id': ids[s], 'titre': titres[s], 'cites': cites[s].astype('i4'), 'annee': ann[s].astype('i2'),
                                 'n': np.ones(lignes, 'i4'), 'type': np.zeros(lignes, 'i4')}), f, row_group_size=300)
        fichiers.append({'k': k, 'nom': os.path.basename(f), 'source': 'x', 'lignes': lignes, 'debut': a, 'octets': os.path.getsize(f), 'date': ''})
        a += lignes
    sig = ecrire_couche(moteur, dossier, 'oa', col, fichiers, red_date)
    tri_ids = np.sort(ids)
    np.save(os.path.join(cache, 'gardes_ids.npy'), tri_ids)
    rang_g = np.zeros(N, np.uint32)
    rang_g[np.searchsorted(tri_ids, ids)] = np.arange(N) + 1
    np.save(os.path.join(dossier, 'oa', 'gardes_rang.npy'), rang_g)
    m['oa'] = dict(col, z=z, vrais=cites, annee=ann, richesse=richesse, titres=titres)
    # sujets, moissons
    for nom, n in (('sujets', 60), ('moissons', 40)):
        z, col, ann = couche(n)
        f = os.path.join(cache, 'places', nom + '.parquet')
        pq.write_table(pa.table({'rang': np.arange(n)}), f)
        ecrire_couche(moteur, dossier, nom, col, [{'k': 0, 'nom': nom + '.parquet', 'source': nom, 'lignes': n, 'debut': 0,
                                                   'octets': os.path.getsize(f), 'date': ''}], red_date)
        m[nom] = dict(col, z=z, vrais=np.zeros(n, np.int64), annee=ann, richesse=np.full(n, 255), titres=['%s %d' % (nom, i) for i in range(n)])
    json.dump({'noms': m['sujets']['titres'], 'refs': ['c001-%02d' % i for i in range(60)]}, open(os.path.join(dossier, 'sujets', 'titres.json'), 'w'))
    pq.write_table(pa.table({'titre': m['moissons']['titres'], 'url': ['http://x/%d' % i for i in range(40)], 'type_source': ['these'] * 40}),
                   os.path.join(cache, 'moissons.parquet'))
    # index : groupes = axes, puis dans un groupe les publications citées ≥ 5 d'abord, puis par d croissant
    o, zo = m['oa'], m['oa']['z']
    centres = axes.astype(np.float32)
    grp = (zo @ centres.T).argmax(1)
    ordre = np.lexsort((o['d'], -(o['cites'] >= 31).astype(int), grp))
    rang = np.empty(N, np.int64)
    rang[ordre] = np.arange(N)
    tailles = np.bincount(grp, minlength=C)
    debut = np.concatenate([[0], np.cumsum(tailles)])
    S = centres @ centres.T
    gv = np.argsort(-S, axis=1)[:, :8]
    qual = o['cites'] >= 31
    an_g = [[int(np.quantile(o['an'][(grp == c) & (o['an'] > 0)], q, method='nearest')) for q in (0.25, 0.5, 0.75)] for c in range(C)]
    reps = np.full((C, 5), 0xFFFFFFFF, np.uint32)
    for c in range(C):
        l = np.flatnonzero(grp == c)
        r = l[np.argsort(-o['vrais'][l], kind='stable')[:5]]
        reps[c, :len(r)] = r
    Zt = zo[ordre]
    V_g, gl = np.zeros((N, K), np.int64), np.zeros((C, 8), np.uint32)
    for c in range(C):                                           # graphe : K plus proches parmi les points des 8 groupes voisins
        cand = np.concatenate([np.arange(debut[h], debut[h + 1]) for h in gv[c]])
        lim = np.cumsum(tailles[gv[c]])
        for p in range(debut[c], debut[c + 1]):
            s = Zt[cand] @ Zt[p]
            s[cand == p] = -9
            V_g[p] = np.argsort(-s, kind='stable')[:K]
            gl[c] += np.bincount(np.searchsorted(lim, V_g[p], 'right'), minlength=8).astype(np.uint32)
    larg, octets = liens.encoder(V_g)
    parp = (K * larg.astype(np.int64) + 7) // 8
    blocs = np.concatenate([[0], np.cumsum(np.add.reduceat(parp, np.arange(0, N, liens.BLOC_GRAPHE)))])
    octets.tofile(os.path.join(dossier, 'liens', 'graphe.bin'))
    s0, d0 = zo @ z0, o['d'] / 65535
    q = np.linspace(0, 1, 101)
    np.savez(os.path.join(dossier, 'liens', 'etalon_d.npz'), s=np.quantile(s0, q), d=np.quantile(d0, 1 - q), rho=np.array(-1.0), erreur=np.array(0.0))
    fb, donnees = [0], b''
    for f in fichiers:
        s = slice(f['debut'], f['debut'] + f['lignes'])
        t = [x.encode() for x in titres[s]]
        att = np.zeros(f['lignes'], liens.FICHE_T)
        att['cites'], att['annee'], att['n'], att['long'] = o['vrais'][s], o['annee'][s], 1, [len(x) for x in t]
        donnees += zstandard.ZstdCompressor().compress(att.tobytes() + b''.join(t))
        fb.append(len(donnees))
    open(os.path.join(dossier, 'liens', 'fiches.bin'), 'wb').write(donnees)
    tableaux = {'groupe_debut': debut, 'groupe_nq': np.bincount(grp[qual], minlength=C).astype(np.uint32), 'groupe_centre': centres,
                'groupe_cat': np.stack([np.bincount(o['cat'][grp == c], minlength=8) for c in range(C)]).astype(np.uint32),
                'groupe_cat_q': np.stack([np.bincount(o['cat'][(grp == c) & qual], minlength=8) for c in range(C)]).astype(np.uint32),
                'groupe_an': np.array(an_g, np.uint8), 'groupe_d': np.array([o['d'][grp == c].mean() for c in range(C)]).astype(np.uint16),
                'groupe_theme': (1 + np.arange(C) % 5).astype(np.uint16), 'groupe_theme_part': np.full(C, 255, np.uint8), 'groupe_reps': reps,
                'groupe_voisins': gv.astype(np.int32), 'groupe_sims': np.take_along_axis(S, gv, 1).astype(np.float16), 'groupe_liens': gl,
                'graphe_largeur': larg, 'graphe_blocs': blocs, 'ordre': ordre.astype(np.uint32), 'rang': rang.astype(np.uint32),
                'tri_richesse': richesse[ordre], 'richesse_lignes': richesse, 'fiches_blocs': np.array(fb), 'fiches_fichier_bloc': np.array([0, 1, 2]),
                **{'tri_' + c: o[c][ordre] for c in ('code', 'd', 'cat', 'an', 'cites')}}
    for nom, t in tableaux.items():
        np.save(os.path.join(dossier, 'liens', nom + '.npy'), t)
    signature = hashlib.md5((sig + '|%d' % N).encode()).hexdigest()
    json.dump({'signature': signature, 'n': N, 'D': D, 'C': C, 'K': K, 'sondes': 8, 'seuil_qualite': 31, 'cites_piste': 5,
               'etapes': {x: {'fini': True} for x in ('kmeans', 'ranger', 'graphe')}}, open(os.path.join(dossier, 'liens', 'etat.json'), 'w'))
    json.dump({'signature': signature, 'fini': True}, open(os.path.join(dossier, 'liens', 'etat_fiches.json'), 'w'))
    json.dump({'signature': signature, 'fini': True}, open(os.path.join(dossier, 'liens', 'etat_richesse.json'), 'w'))
    m.update(z0=z0, ordre=ordre, grp=grp, centres=centres, tailles=tailles, V=V, ech=ech)
    return m


class Monde:
    def __init__(self, moteur, liens, m, reference):
        self.M, self.L, self.m, self.ref = moteur, liens, m, reference
        self.verrou = threading.Lock()

    def demander(self, **dem):
        return self.m.repondre(self.M.valider(dem))


@pytest.fixture(scope='module')
def monde(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    d, cache = str(tmp_path_factory.mktemp('moteur')), str(tmp_path_factory.mktemp('cache'))
    moteur, liens = brancher(mp, d, cache)
    faux_textes(mp, moteur)
    ref = fabriquer(moteur, liens, d, cache)
    mo = moteur.Moteur(processeur=True)
    mo.B = 256                                                  # plusieurs blocs par balayage
    mo.PART_BALAYAGE = 9.0                                      # petit monde : sinon l'index se remplace toujours par le balayage
    monde = Monde(moteur, liens, mo, ref)
    monde.mp, monde.dossier, monde.cache = mp, d, cache
    yield monde
    mp.undo()


PREFIXES = {'oa': 'W', 'sujets': 'S', 'moissons': 'M'}


def nom_de(ref, nom, l):
    return PREFIXES[nom] + str(int(ref[nom]['id'][l]))


def permis(moteur, r, nom, f):
    """Masque de référence : les points de la couche qui passent les filtres f (règles écrites dans l'en-tête du moteur)."""
    ok = np.ones(len(r['d']), bool)
    if f.get('d_min') is not None:
        ok &= r['d'] >= f['d_min'] * 65535
    if f.get('d_max') is not None:
        ok &= r['d'] <= f['d_max'] * 65535
    if f.get('cat'):
        ok &= np.isin(r['cat'], [moteur.CLES.index(x) for x in f['cat']])
    if f.get('annee_min') is not None:
        ok &= (r['annee'] >= f['annee_min']) & (r['annee'] > 0)
    if f.get('annee_max') is not None:
        ok &= (r['annee'] <= f['annee_max']) & (r['annee'] > 0)
    if f.get('cites_min') and nom == 'oa':
        ok &= r['vrais'] >= f['cites_min']
    if f.get('richesse_min') and nom == 'oa':
        riche = r['richesse'] >= 2 * f['richesse_min']
        if moteur.RICHESSE_GARDE_CITES:                          # un titre pauvre mais très cité reste (octet des citations)
            riche |= r['cites'] >= int(moteur.octet_cites(moteur.RICHESSE_GARDE_CITES))
        ok &= riche
    return ok


def reference(moteur, ref, z, k, f, couches, soi=None):
    """[(id, score)] des k plus proches de z, calcul direct. Le score du moteur : code × échelle × requête, sans renormer."""
    tous = []
    for nom in couches:
        r = ref[nom]
        s = (r['code'] * ref['ech']).astype(np.float64) @ np.asarray(z, dtype=np.float64)      # en double : en simple, l'arrondi du processeur changeait l'ordre de deux fiches à 0,00000002 près
        ok = permis(moteur, r, nom, f)
        if soi and soi[0] == nom:
            ok[soi[1]] = False
        tous += [(nom_de(ref, nom, int(l)), float(s[l])) for l in np.flatnonzero(ok)]
    return sorted(tous, key=lambda x: -x[1])[:k]


def memes(rendus, attendus):
    """Les mêmes points dans le même ordre ; deux scores à moins de 1e-6 peuvent s'échanger : leur ordre dépend de l'arrondi du processeur (AVX-512, 24/12/2026)."""
    scores = dict(attendus)
    assert len(rendus) == len(attendus) == len({x['id'] for x in rendus})
    assert [(x['id'], i) for x, (i, s) in zip(rendus, attendus) if x['id'] != i and not abs(scores.get(x['id'], 9) - s) < 1e-6] == []
    assert [x['score'] for x in rendus] == pytest.approx([s for _, s in attendus], abs=TOL)


# ---------------------------------------------------------------- petites fonctions
def test_octets_des_annees_et_des_citations(monde):
    M = monde.M
    assert M.octet_annee([0, 1870, 1871, 2026, 2125, 2126, -5]).tolist() == [0, 0, 1, 156, 255, 0, 0]
    assert M.octet_cites([-3, 0, 1, 4, 5, 96, 100, 10 ** 9]).tolist() == [0, 0, 12, 27, 31, 79, 79, 255]


@pytest.mark.parametrize('limite', [1 << 22, 0])                 # 0 : le chemin « trop de candidats » (topk par groupe)
def test_fusionner_garde_les_meilleurs_de_chaque_groupe(monde, limite):
    import torch
    s = torch.full((1, 2, 2), float('-inf'))
    i = torch.full((1, 2, 2), -1, dtype=torch.long)
    monde.M.fusionner(torch, s, i, torch.tensor([[0.1, 0.9, 0.5, float('-inf')]]), 0, torch.tensor([0, 0, 1, 1]), 2, limite)
    assert i.tolist() == [[[1, 0], [2, -1]]]
    monde.M.fusionner(torch, s, i, torch.tensor([[0.5, 0.95, 0.6, 0.4]]), 10, torch.tensor([0, 0, 1, 1]), 2, limite)
    assert i.tolist() == [[[11, 1], [12, 2]]]                   # à égalité avec le k-ième, le premier vu reste
    assert s.flatten().tolist() == pytest.approx([0.95, 0.9, 0.6, 0.5])


# ---------------------------------------------------------------- à score égal, le plus petit numéro W
@pytest.mark.parametrize('B', [64, 333, 4096])
@pytest.mark.parametrize('par_cat', [False, True])
def test_a_score_egal_le_plus_petit_numero(monde, monkeypatch, B, par_cat):
    """900 points qui n'ont que 12 codes : partout des égalités, coupées n'importe où par k. L'ordre des lignes et la taille des blocs n'y changent rien."""
    import torch
    g, M, m = np.random.default_rng(11), monde.M, monde.m
    monkeypatch.setattr(m, 'B', B)
    lignes, t = g.permutation(N), g.integers(12, size=N)
    codes = g.integers(-9, 10, size=(12, D)).astype(np.int8)
    codes[1] = codes[0]
    z = M.Zone('oa', lignes, codes[t])
    z.mm['cat'] = (t % 8).astype('u1')
    z.mm['richesse'], z.mm['cites'] = (g.integers(0, 2, size=N) * 100).astype('u1'), np.zeros(N, 'u1')
    Q = torch.from_numpy((g.integers(-4, 5, size=(3, D)) / 8).astype(np.float32))                    # sommes exactes : les égalités le sont aussi
    QQ = torch.stack([Q, torch.zeros_like(Q)], 1)                # une requête = deux moitiés (Moteur.requetes) ; ici tout est dans la première
    W, vrais = np.asarray(monde.ref['oa']['id']).astype(np.int64)[lignes], codes[t].astype(np.float64) @ Q.numpy().T.astype(np.float64)
    for f in ({}, {'richesse_min': 20.0}):
        riche = z.mm['richesse'] >= 40 if f else np.ones(N, bool)
        for k in (1, 5, 70, 80, 200, 1000):
            s, i, _ = m.balayer(z, QQ, k, par_cat, f)
            assert s.shape == i.shape == (3, 8 if par_cat else 1, k)
            ecartes = np.zeros(3, int)
            for q in range(3):
                for c in range(s.shape[1]):
                    dedans = np.flatnonzero((z.mm['cat'] == c) if par_cat else np.ones(N, bool))
                    ordre = dedans[np.lexsort((W[dedans], -vrais[dedans, q]))]
                    voulu = ordre[riche[ordre]][:k]
                    assert i[q, c, :len(voulu)].tolist() == voulu.tolist() and (i[q, c, len(voulu):] == -1).all()
                    assert s[q, c, :len(voulu)].tolist() == vrais[voulu, q].tolist()
                    seuil = vrais[ordre[:k][-1], q] if len(ordre) else 0
                    ecartes[q] += (~riche[ordre] & (vrais[ordre, q] > seuil)).sum()
            if f:                                                # le compte des écartés porte sur les k points demandés, pas sur ceux lus en plus
                assert (m._ecartes_dernier >= ecartes).all() and (m._ecartes_dernier <= k * s.shape[1]).all()


def test_voisins_du_graphe_a_force_egale(monde, monkeypatch):
    import torch
    ref = monde.ref['oa']
    l = int(np.flatnonzero(ref['id'] == ref['id'].min())[0])
    monkeypatch.setattr(monde.m.index, 'vecteurs_positions', lambda P: torch.ones((len(P), D)))
    W = [int(ref['id'][x]) for _, x in monde.m.index.voisins(l)]
    assert len(W) > 2 and W == sorted(W)
    monkeypatch.setitem(monde.m.index.couches, 'sujets', (np.arange(60 * 16).reshape(60, 16) * 7 % 900, None))
    monkeypatch.setattr(monde.m, 'vecteur_point', lambda nom, l: torch.zeros((1, D)))
    r = monde.demander(commande='voisins', id='S3', graphe=True, k=4)
    W = [int(x['id'][1:]) for x in r['resultats']]
    assert r['source'] == 'graphe' and len(W) > 2 and W == sorted(W)


# ---------------------------------------------------------------- recherche : référence numpy, balayage exact et index
FILTRES = [{}, {'d_min': 0.5}, {'d_max': 0.4}, {'d_min': 0.4, 'd_max': 0.45}, {'cat': ['finance', 'terre']}, {'annee_min': 2020},
           {'annee_max': 1962}, {'annee_min': 2000, 'annee_max': 2000}, {'cites_min': 5}, {'cites_min': 5, 'd_min': 0.5, 'cat': ['vivant']},
           {'richesse_min': 40.0}, {'d_min': 0.6, 'd_max': 0.5}]


@pytest.mark.parametrize('f', FILTRES, ids=lambda f: json.dumps(f) or 'sans')
@pytest.mark.parametrize('exact', [True, False], ids=['balayage', 'index'])
def test_voisins_comme_la_reference(monde, f, exact):
    M, ref = monde.M, monde.ref
    for nom, l, k, couches in (('oa', 3, 1, ['oa']), ('oa', 640, 25, ['oa', 'sujets', 'moissons']), ('sujets', 7, 200, ['oa']), ('moissons', 5, 9, ['sujets'])):
        r = monde.demander(commande='voisins', id=nom_de(ref, nom, l), k=k, couche=couches, exact=exact, **f)
        memes(r['resultats'], reference(M, ref, ref[nom]['z'][l], k, f, couches[:1], (nom, l)))
        assert list(r.get('autres_couches', {})) == couches[1:] and ('autres_couches :' in r['lecture']) == (len(couches) > 1)
        for c in couches[1:]:                                   # chaque autre couche : sa liste, comme si elle était seule
            memes(r['autres_couches'][c], reference(M, ref, ref[nom]['z'][l], min(k, 5), f, [c], (nom, l)))


def test_par_constellation(monde):
    M, ref = monde.M, monde.ref
    for exact in (True, False):
        r = monde.demander(commande='voisins', id='S7', k=4, par='cat', couche=['sujets', 'oa'], exact=exact, d_min=0.4)
        for nom, x in (('oa', r['par_constellation']), ('sujets', r['autres_couches']['sujets'])):   # oa d'abord, quel que soit l'ordre demandé
            assert list(x) == M.CLES
            for c in M.CLES:
                memes(x[c], reference(M, ref, ref['sujets']['z'][7], 4, {'d_min': 0.4, 'cat': [c]}, [nom], ('sujets', 7)))
    r = monde.demander(commande='voisins', id='S7', k=4, par='cat', cat=['terre', 'finance'])['par_constellation']
    assert sorted(r) == ['finance', 'terre']


def test_k_plus_grand_que_le_nombre_de_points(monde):
    r = monde.demander(commande='voisins', id='S7', k=200, couche=['sujets'])['resultats']
    assert len(r) == 59 and 'S7' not in [x['id'] for x in r] and len({x['id'] for x in r}) == 59


def test_plusieurs_textes_a_la_fois_comme_un_par_un(monde):
    textes = ['=W%d' % monde.ref['oa']['id'][j] for j in (1, 2, 3)] + ['un texte quelconque']
    ens = monde.demander(commande='chercher', textes=textes, k=6)['requetes']
    seuls = [monde.demander(commande='chercher', textes=[t], k=6)['requetes'][0] for t in textes]
    assert ens == seuls


# ---------------------------------------------------------------- richesse des titres
def test_filtre_de_richesse_actif_par_defaut_pour_un_texte(monde):
    M, ref = monde.M, monde.ref
    z, t = ref['sujets']['z'][11], '=S11'
    r = monde.demander(commande='chercher', textes=[t], k=30, couche=['oa'])
    memes(r['requetes'][0]['resultats'], reference(M, ref, z, 30, {'richesse_min': 16.0}, ['oa']))
    sans = reference(M, ref, z, 30, {}, ['oa'])
    par_id = {nom_de(ref, 'oa', l): ref['oa']['richesse'][l] / 2 for l in range(N)}
    gardes = permis(M, ref['oa'], 'oa', {'richesse_min': 16.0})
    vides = sum(not gardes[l] for l in range(N) if nom_de(ref, 'oa', l) in dict(sans))
    assert vides > 0
    assert r['filtre_richesse'] == {'actif': True, 'seuil_bits': 16.0, 'gardes_si_cites_au_moins': 100, 'ecartes': vides, 'ecartes_total': vides}
    assert all(x['richesse'] == par_id[x['id']] for x in r['requetes'][0]['resultats'])
    r = monde.demander(commande='chercher', textes=[t], k=30, couche=['oa'], richesse_min=0)
    memes(r['requetes'][0]['resultats'], sans)
    assert r['filtre_richesse'] == {'actif': False, 'seuil_bits': None, 'gardes_si_cites_au_moins': None, 'ecartes': 0, 'ecartes_total': 0}
    assert 'filtre_richesse' not in monde.demander(commande='voisins', id='S11', k=3)


@pytest.mark.parametrize('rang, cites', enumerate(CITES_PAUVRES), ids=lambda x: str(x))
def test_un_titre_pauvre_tres_cite_reste(monde, rang, cites):
    """L'octet des citations est approché : octet_cites(100) = 79 va de 95 à 100 citations, la frontière réelle est donc 95."""
    l = int(PAUVRES[rang])
    ident, garde = nom_de(monde.ref, 'oa', l), CITES_PAUVRES[cites]
    assert monde.demander(commande='point', id=ident)['point']['citations'] == cites
    for dem in ({'commande': 'chercher', 'exact': True}, {'commande': 'chercher'}, {'commande': 'mesurer', 'd_centre': 1}):
        r = monde.demander(textes=['=' + ident], k=5, couche=['oa'], **dem)
        rendus = r['requetes'][0]['resultats'] if 'requetes' in r else r['mesures'][0]['art_anterieur']
        assert (ident in [x['id'] for x in rendus]) == garde, dem
    r = monde.demander(commande='chercher', textes=['=' + ident], k=5, couche=['oa'], richesse_min=0)
    assert r['requetes'][0]['resultats'][0]['id'] == ident


# ---------------------------------------------------------------- points, groupes, centre, région
def test_point(monde):
    ref, l = monde.ref, 612
    o = ref['oa']
    p = monde.demander(commande='point', id=nom_de(ref, 'oa', l))['point']
    assert p['titre'] == 'Titre é 612' and p['citations'] == o['vrais'][l] and p['annee'] == (int(o['annee'][l]) or None)
    assert p['ligne'] == 612 and p['source'] == 'oa_0002.parquet' and p['ligne_source'] == 112 and p['type'] == 'article'
    assert p['d'] == round(int(o['d'][l]) / 65535, 4) and p['groupe'] == 'G%d' % ref['grp'][l] and p['code'] == o['code'][l].tolist()
    assert p['theme'] == 'Thème %d' % o['theme'][l] and p['constellation'] == monde.M.CLES[o['cat'][l]] and p['richesse'] == o['richesse'][l] / 2
    for ecriture in (str(o['id'][l]), 'w%d' % o['id'][l], ' W%d ' % o['id'][l]):
        assert monde.demander(commande='point', id=ecriture)['point'] == p
    s = monde.demander(commande='point', id='S12')['point']
    assert s['titre'] == 'sujets 12' and s['ref'] == 'c001-12' and s['citations'] is None
    m = monde.demander(commande='point', id='M39')['point']
    assert m['titre'] == 'moissons 39' and m['url'] == 'http://x/39' and m['type'] == 'these'


@pytest.mark.parametrize('ident', ['W1', 'W9999999999999999999', 'S60', 'M40', 'S9999999999999999999'])
def test_identifiant_inconnu(monde, ident):
    with pytest.raises(ValueError, match='pas de|pas dans'):
        monde.demander(commande='point', id=ident)


def test_sans_index_les_fiches_viennent_des_parquet(monde):
    ident = nom_de(monde.ref, 'oa', 777)
    avec = monde.demander(commande='point', id=ident)['point']
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(monde.L, 'pret', lambda: (False, 'essai sans index'))
        m2 = monde.M.Moteur(processeur=True)
        sans = m2.repondre(monde.M.valider({'commande': 'point', 'id': ident}))['point']
        r = m2.repondre(monde.M.valider({'commande': 'voisins', 'id': 'S7', 'k': 12, 'd_min': 0.45}))['resultats']
    assert {k: v for k, v in avec.items() if k not in ('groupe', 'richesse')} == sans
    memes(r, reference(monde.M, monde.ref, monde.ref['sujets']['z'][7], 12, {'d_min': 0.45}, ['oa'], ('sujets', 7)))


def test_voisins_par_le_graphe(monde):
    ref, l = monde.ref, 88
    o = ref['oa']
    r = monde.demander(commande='voisins', id=nom_de(ref, 'oa', l), k=K, graphe=True)
    assert r['source'] == 'graphe'
    c = ref['grp'][l]
    voisins_c = np.argsort(-(ref['centres'] @ ref['centres'][c]))[:8]
    s = o['z'] @ o['z'][l]
    s[~np.isin(ref['grp'], voisins_c)] = -9
    s[l] = -9
    att = np.argsort(-s)[:K]
    assert [x['id'] for x in r['resultats']] == [nom_de(ref, 'oa', int(j)) for j in att]
    assert [x['score'] for x in r['resultats']] == pytest.approx(s[att].tolist(), abs=TOL)
    assert monde.demander(commande='voisins', id=nom_de(ref, 'oa', l), k=K + 1, graphe=True)['source'] == 'recherche'
    assert monde.demander(commande='voisins', id=nom_de(ref, 'oa', l), k=2, graphe=True, d_min=0.1)['source'] == 'recherche'


def test_groupe(monde):
    ref = monde.ref
    r = monde.demander(commande='groupe', id='G6', k=3)['groupe']
    dans = np.flatnonzero(ref['grp'] == 6)
    assert r['taille'] == len(dans) and r['qualite'] == (ref['oa']['vrais'][dans] >= 5).sum()
    att = dans[np.argsort(-ref['oa']['vrais'][dans], kind='stable')[:5]]
    assert [x['id'] for x in r['representants']] == [nom_de(ref, 'oa', int(j)) for j in att]
    s = ref['centres'] @ ref['centres'][6]
    s[6] = -9
    assert [v['id'] for v in r['voisins']] == ['G%d' % j for j in np.argsort(-s)[:3]]
    assert [v['ressemblance_centres'] for v in r['voisins']] == pytest.approx(np.sort(s)[::-1][:3].tolist(), abs=1e-3)
    with pytest.raises(ValueError, match='G0 … G14'):
        monde.demander(commande='groupe', id='G15')


def test_centre(monde):
    r = monde.demander(commande='centre')['centre']
    assert r['nom'] == monde.M.REGLAGES['centre']['nom'] and r['vecteur'] == pytest.approx(monde.ref['z0'].tolist(), abs=1e-5)
    r = monde.demander(commande='centre', centre='S3')['centre']
    assert r['nom'] == 'sujets 3' and r['vecteur'] == pytest.approx(monde.ref['sujets']['z'][3].tolist(), abs=1e-5)
    r = monde.demander(commande='centre', centre='G4')['centre']
    assert r['nom'].startswith('groupe G4 : ') and r['vecteur'] == pytest.approx(monde.ref['centres'][4].tolist(), abs=1e-5)


def test_autre_centre_distance_estimee_et_filtre(monde):
    ref = monde.ref
    r = monde.demander(commande='voisins', id='S7', k=200, couche=['oa'], centre='S3', d_max=0.3)['resultats']
    assert 0 < len(r) < 200 and max(x['d_centre'] for x in r) <= 0.3 + 1e-3
    s = ref['oa']['z'] @ ref['sujets']['z'][3]
    z = np.load(os.path.join(monde.dossier, 'liens', 'etalon_d.npz'))
    assert len(r) == pytest.approx((np.interp(s, z['s'], z['d']) <= 0.3).sum(), abs=1)      # un point posé sur la borne


def test_region(monde):
    ref, M = monde.ref, monde.M
    for f in ({}, {'d_min': 0.5}, {'cat': ['finance'], 'annee_min': 1990}):
        u = norme(np.array([1.0, 2.0, -1.0]))
        r = monde.demander(commande='region', direction=[1, 2, -1], angle=35, couche=['oa', 'sujets'], **f)
        cats, ans, n = np.zeros(8, int), {}, 0
        for nom in ('oa', 'sujets'):
            c = ref[nom]
            ok = permis(M, c, nom, f) & (c['dir'] / 32767 @ u >= math.cos(math.radians(35)))
            n += ok.sum()
            cats += np.bincount(c['cat'][ok], minlength=8)
            for a in c['annee'][ok].tolist():
                ans['inconnue' if not a else str(a)] = ans.get('inconnue' if not a else str(a), 0) + 1
        assert r['effectif'] == n > 0 and list(r['par_constellation'].values()) == cats.tolist() and r['par_annee'] == ans
        assert sum(x['n'] for x in r['themes']) == n
        cites = [x['citations'] or 0 for x in r['plus_citees']]
        assert len(cites) == min(10, n) and cites == sorted(cites, reverse=True)
    cel = int(ref['oa']['cellule'][5])
    assert monde.demander(commande='region', cellule=cel, couche=['oa'])['effectif'] == (ref['oa']['cellule'] == cel).sum()
    assert monde.demander(commande='region', cellule=99999)['effectif'] == 0


def test_situer(monde):
    r = monde.demander(commande='situer', textes=['=S9', 'autre'])['requetes']
    x = monde.ref['V'] @ monde.ref['sujets']['z'][9]
    assert r[0]['d'] == pytest.approx(float(np.clip(0.5 - x[3], 0, 1)), abs=TOL)
    assert r[0]['direction'] == pytest.approx(norme(x[:3]).tolist(), abs=TOL) and r[0]['constellation'] == monde.M.CLES[2]
    assert r[0]['themes_proches'] == ['Thème 1', 'Thème 2', 'Thème 3']
    memes(r[0]['sujets_proches'], reference(monde.M, monde.ref, monde.ref['sujets']['z'][9], 5, {}, ['sujets']))


def test_etat(monde):
    r = monde.demander(commande='etat')
    assert {n: c['lignes'] for n, c in r['couches'].items()} == {'oa': 900, 'sujets': 60, 'moissons': 40}
    assert r['couches']['oa']['complet'] and r['couches']['oa']['sources_changees_depuis'] == 0 and r['politique']['appareil'] == 'cpu'
    assert r['index']['groupes'] == 15 and r['index']['graphe'] and r['reduction']['D'] == 8


# ---------------------------------------------------------------- mesurer
def test_mesurer(monde, monkeypatch):
    ref, M = monde.ref, monde.M
    monkeypatch.setattr(M.time, 'localtime', lambda *a: time.struct_time((2026, 12, 21, 0, 0, 0, 0, 355, 0)))
    l = int(np.argsort(ref['oa']['d'])[3])                       # une publication de la zone du centre
    ident, z, zone = nom_de(ref, 'oa', l), ref['oa']['z'][l], {'d_max': 0.35}
    r = monde.demander(commande='mesurer', ids=[ident], textes=['=S2'], k=5, n=50, richesse_min=0)['mesures']
    assert [x['element'] for x in r] == ['=S2', ident]
    p = r[1]
    memes(p['art_anterieur'], reference(M, ref, z, 5, zone, ['oa'], ('oa', l)))
    nb = len([1 for _, s in reference(M, ref, z, 10 ** 6, zone, ['oa'], ('oa', l)) if s > 0.6])
    proches = reference(M, ref, z, 50, {}, ['oa'], ('oa', l))
    assert p['presence'] == {'d_centre': 0.35, 'seuil': 0.6, 'meilleur_centre': p['art_anterieur'][0]['score'], 'au_dessus_du_seuil': nb,
                             'meilleur_toutes_zones': pytest.approx(proches[0][1], abs=TOL)}
    ou = {nom_de(ref, 'oa', j): ('oa', j) for j in range(len(ref['oa']['d']))}
    ans = [int(ref[ou[i][0]]['annee'][ou[i][1]]) for i, _ in proches]
    assert p['actualite']['n'] == 50 and p['actualite']['par_annee']['inconnue'] == ans.count(0)
    assert p['actualite']['par_annee']['avant_2012'] == sum(0 < a < 2012 for a in ans)
    assert p['actualite']['part_recente'] == round(sum(2024 <= a <= 2026 for a in ans) / sum(a > 0 for a in ans), 4)
    assert p['actualite']['annees_recentes'] == '2024 à 2026'
    tous = ref['oa']['annee']
    assert p['actualite']['part_recente_couche'] == round(((tous >= 2024) & (tous <= 2026)).sum() / (tous > 0).sum(), 4)
    cats = [M.CLES[ref[ou[i][0]]['cat'][ou[i][1]]] for i, _ in proches]
    assert p['voisinage']['par_constellation'] == {c: cats.count(c) for c in M.CLES}


def test_des_places_plus_vieilles_que_les_moissons_sont_refusees(tmp_path, monkeypatch):
    """Même nombre de lignes, mais moissons.parquet refait après : les rangs peuvent désigner d'autres fiches."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    M, _ = brancher(monkeypatch, str(tmp_path / 'moteur'), str(tmp_path))
    monkeypatch.setattr(M, 'CACHE', str(tmp_path))
    (tmp_path / 'places').mkdir()
    places = tmp_path / 'places' / 'moissons.parquet'
    pq.write_table(pa.table({'rang': np.arange(3)}), places)
    pq.write_table(pa.table({'date': ['2024-01-01'] * 3}), tmp_path / 'moissons.parquet')
    np.save(tmp_path / 'moissons_vecteurs.npy', np.zeros((3, 4), np.float16))
    os.utime(tmp_path / 'moissons.parquet', (1_000_000, 1_000_000))
    os.utime(places, (999_999, 999_999))
    with pytest.raises(SystemExit, match='refait après les places'):
        M.codes_petite('moissons', None, 'cpu')
    os.utime(places, (1_000_001, 1_000_001))
    with pytest.raises(FileNotFoundError, match='carte.pt'):     # contrôle passé : il va jusqu'à la carte, absente ici
        M.codes_petite('moissons', None, 'cpu')


def marque_de(f):
    return [os.path.getsize(f), os.stat(f).st_mtime_ns]


def test_moissons_refaites_apres_les_codes(tmp_path, monkeypatch):
    """Une moisson est lue par son numéro de ligne : si moissons.parquet est refait, aucun titre d'une autre fiche ne doit sortir.
    Service en marche : titre non lu, et c'est dit. Au chargement suivant : couche écartée, publications toujours là."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    dossier, cache = str(tmp_path / 'moteur'), str(tmp_path / 'cache')
    M, L = brancher(monkeypatch, dossier, cache)
    fabriquer(M, L, dossier, cache)
    f = os.path.join(cache, 'moissons.parquet')
    index = os.path.join(dossier, 'moissons', 'index.json')
    x = json.load(open(index, encoding='utf-8'))
    json.dump(dict(x, source=marque_de(f)), open(index, 'w', encoding='utf-8'))
    m = M.Moteur(processeur=True)
    lire = lambda: m.fiches({('moissons', 7), ('oa', 3)})
    avant = lire()
    assert avant[('moissons', 7)]['titre'] == 'moissons 7' and 'alerte' not in avant[('moissons', 7)]
    t = pq.read_table(f)
    pq.write_table(t.slice(1), f)                                # la première fiche disparaît : toutes les autres changent de ligne
    apres = lire()
    assert not apres[('moissons', 7)].get('titre') and 'refait' in apres[('moissons', 7)]['alerte']
    assert apres[('oa', 3)] == avant[('oa', 3)]
    assert sorted(M.Moteur(processeur=True).couches) == ['oa', 'sujets']
    os.remove(f)                                                 # absent (copie sans les textes) : rien de faux à lire, la couche reste
    assert 'moissons' in M.Moteur(processeur=True).couches


def test_codes_note_les_moissons_lues(tmp_path, monkeypatch):
    """« codes » garde la marque de moissons.parquet prise avant sa lecture : refait pendant le passage, il est vu ensuite."""
    import torch
    dossier, cache = str(tmp_path / 'moteur'), str(tmp_path / 'cache')
    M, L = brancher(monkeypatch, dossier, cache)
    fabriquer(M, L, dossier, cache)
    monkeypatch.setattr(M, 'CACHE', cache)
    import pyarrow as pa
    import pyarrow.parquet as pq
    places, f = os.path.join(cache, 'places', 'moissons.parquet'), os.path.join(cache, 'moissons.parquet')
    z = np.zeros(40, np.float32)
    pq.write_table(pq.read_table(f).append_column('date', pa.array(['2024-01-01'] * 40)), f)
    pq.write_table(pa.table({'rang': np.arange(40), 'x': z, 'y': z, 'z': z + 1, 'd': z, 'cellule': z.astype(np.int32), 'cat': z.astype(np.uint8)}), places)
    np.save(os.path.join(cache, 'moissons_vecteurs.npy'), np.random.default_rng(1).normal(size=(40, 16)).astype(np.float16))
    torch.save({'mu': torch.zeros(16), 'Xt': torch.eye(16)[:3]}, os.path.join(cache, 'carte.pt'))
    lue, red = marque_de(f), M.Reduction()
    vrai = red.coder

    def coder(torch, X):
        os.utime(f)                                              # quelqu'un refait le fichier pendant le passage
        return vrai(torch, X)
    monkeypatch.setattr(red, 'coder', coder)
    M.codes_petite('moissons', red, 'cpu')
    source = json.load(open(os.path.join(dossier, 'moissons', 'index.json'), encoding='utf-8')).get('source')
    assert source == lue != marque_de(f)


def test_une_annee_a_venir_n_est_pas_recente(monde):
    """13 954 fiches moissonnées portent 2027 ou plus (projets à venir, dates fausses) : l'année lue reste, elle ne fait pas l'actualité."""
    h = np.zeros(256, np.int64)
    for an, n in ((0, 7), (2019, 3), (2023, 1), (2024, 2), (2026, 2), (2027, 5), (2125, 3)):
        h[an - 1870 if an else 0] += n
    assert monde.M.Moteur.part_recente(h, 2026) == round(4 / 16, 4)
    assert monde.M.Moteur.part_recente(np.eye(1, 256, 0, np.int64)[0], 2026) is None


def test_mesurer_dit_les_moissons_a_part(monde, monkeypatch):
    """Avec ou sans les moissons, tout ce que mesurer dit des publications est identique ; elles ont leur liste et leurs scores."""
    M, ref = monde.M, monde.ref
    dem = dict(commande='mesurer', textes=['=S2', '=S9'], ids=['M3'], k=4, n=30, d_centre=0.6, richesse_min=0)
    r, seule = monde.demander(**dem), monde.demander(couche=['oa'], **dem)
    assert r['couches'] == ['oa', 'moissons'] and 'autres_couches :' in r['lecture'] and 'autres_couches' not in seule['lecture']
    zs, sois = [ref['sujets']['z'][2], ref['sujets']['z'][9], ref['moissons']['z'][3]], [None, None, ('moissons', 3)]
    for z, soi, a, b in zip(zs, sois, r['mesures'], seule['mesures']):
        x = a.pop('autres_couches')['moissons']
        assert a == b
        zone, tout = (reference(M, ref, z, 4, f, ['moissons'], soi) for f in ({'d_max': 0.6}, {}))
        memes(x['art_anterieur'], zone)
        assert x['presence'] == {'d_centre': 0.6, 'seuil': None, 'au_dessus_du_seuil': None,        # aucun seuil n'a tenu : rien n'est compté
                                 'meilleur_centre': pytest.approx(zone[0][1], abs=TOL), 'meilleur_toutes_zones': pytest.approx(tout[0][1], abs=TOL)}
    monkeypatch.setitem(M.SEUIL_PRESENCE, 'moissons', 0.1)       # un seuil mesuré un jour : pour une idée écrite, pas pour un point
    p = [x['autres_couches']['moissons']['presence'] for x in monde.demander(**dem)['mesures']]
    comptes = [len([1 for _, s in reference(M, ref, z, 40, {'d_max': 0.6}, ['moissons']) if s > 0.1]) for z in zs[:2]]
    assert [(x['seuil'], x['au_dessus_du_seuil']) for x in p] == [(0.1, comptes[0]), (0.1, comptes[1]), (None, None)]


def test_une_moisson_ne_change_pas_l_avis(monde, monkeypatch):
    """Une moisson tout contre l'idée ne fait dire ni « connue » ni l'inverse : l'état ne lit que les publications."""
    M, m = monde.M, monde.m
    monkeypatch.setattr(m, '_mots', MotsFaux({}))
    vrai = m.chercher_centre

    def contre(Z, couches, k, d_centre, seuil=None, centre=None):
        art, nb = vrai(Z, couches, k, d_centre, seuil, centre)
        return ([[(0.999, 'moissons', 0)] + l for l in art], nb) if couches == ['moissons'] else (art, nb)
    avant = monde.demander(commande='mesurer', textes=['=S4'], k=3, n=20)['mesures'][0]
    monkeypatch.setattr(m, 'chercher_centre', contre)
    r = monde.demander(commande='mesurer', textes=['=S4'], k=3, n=20)['mesures'][0]
    assert r['autres_couches']['moissons']['presence']['meilleur_centre'] == 0.999
    assert (r['couverture'], r['presence'], r['art_anterieur']) == (avant['couverture'], avant['presence'], avant['art_anterieur'])


def test_mesurer_les_moissons_seules(monde):
    """--couche moissons : la réponse parle d'elles, sans compte ; un seuil demandé est gardé."""
    demander = lambda **d: monde.demander(commande='mesurer', textes=['=S2'], couche=['moissons'], k=3, n=20, d_centre=0.6, **d)['mesures'][0]['presence']   # noqa: E731
    assert (demander()['seuil'], demander()['au_dessus_du_seuil']) == (None, None)
    z = monde.ref['sujets']['z'][2]
    assert demander(seuil=0.1)['au_dessus_du_seuil'] == len([1 for _, s in reference(monde.M, monde.ref, z, 40, {'d_max': 0.6}, ['moissons']) if s > 0.1])


def test_chercher_ne_melange_pas_les_couches(monde):
    """L'idée est mot pour mot un sujet rédigé (score 1) : il n'entre pas parmi les publications, il est en tête de sa liste."""
    r = monde.demander(commande='chercher', textes=['=S2'], k=8, richesse_min=0)
    q, z = r['requetes'][0], monde.ref['sujets']['z'][2]
    memes(q['resultats'], reference(monde.M, monde.ref, z, 8, {}, ['oa']))
    assert list(q['autres_couches']) == ['sujets', 'moissons'] and q['autres_couches']['sujets'][0]['id'] == 'S2'
    assert q['autres_couches']['sujets'][0]['score'] > q['resultats'][0]['score'] and 'autres_couches :' in r['lecture']


def test_le_langage_ne_met_que_des_publications_dans_ses_ensembles(monde, monkeypatch):
    import langage as LG
    monkeypatch.setitem(sys.modules, 'moteur', monde.M)
    monkeypatch.setattr(monde.M, 'Moteur', lambda **k: monde.m)
    b = LG.Briques(processeur=True)
    assert (b.couches, b.preuve, b.a_part) == (['oa', 'moissons', 'sujets'], ['oa'], ['moissons'])
    z = monde.ref['sujets']['z'][2]
    assert b.ids(b.chercher(z[None], 6, {}, False, 'index')[0][0]) == [i for i, _ in reference(monde.M, monde.ref, z, 6, {}, ['oa'])]
    (nom, cle, s), = b.plus_proche_a_part(z, {'d_max': 0.6, 'cites_min': 5})
    i, x = reference(monde.M, monde.ref, z, 1, {'d_max': 0.6}, ['moissons'])[0]
    assert (nom, b.ids([cle])[0]) == ('moissons', i) and s == pytest.approx(x, abs=TOL)


def test_relire_ne_relit_que_la_premiere_couche(monde, deux_voies, monkeypatch):
    monkeypatch.setattr(monde.m, 'grand', lambda: GrandFaux())
    dem = dict(commande='chercher', textes=['=S2'], k=6, richesse_min=0)
    r = monde.demander(couche=['oa', 'moissons'], relire=40, **dem)['requetes'][0]
    assert r['resultats'] == monde.demander(couche=['oa'], relire=40, **dem)['requetes'][0]['resultats']
    memes(r['autres_couches']['moissons'], reference(monde.M, monde.ref, monde.ref['sujets']['z'][2], 5, {}, ['moissons']))


def test_ponts_et_chemin_ne_melangent_pas_deux_couches(monde, monkeypatch):
    vrai, lues = monde.m.chercher_codes, []
    monkeypatch.setattr(monde.m, 'chercher_codes', lambda Z, couches, *a, **k: lues.append(tuple(couches)) or vrai(Z, couches, *a, **k))
    monde.demander(commande='chemin', depart='M3', arrivee='=S8', cites_min=0, richesse_min=0)
    assert set(lues) == {('oa',)}                               # même au départ d'une moisson
    dem = dict(commande='ponts', textes=['=S5'], k=2, d_min=0.3, cites_min=0, chaines=2, richesse_min=0)
    r = monde.demander(**dem)
    assert r['couches'] == ['oa'] and {x['id'][0] for x in r['requetes'][0]['candidats']} == {'W'}
    etapes = [e['id'] for x in r['requetes'][0]['candidats'] if 'chaine' in x for e in x['chaine']['etapes'] if e['role'] == 'etape']
    assert all(i[0] == 'W' for i in etapes)
    assert {x['id'][0] for x in monde.demander(couche=['moissons'], **dem)['requetes'][0]['candidats']} == {'M'}
    with pytest.raises(ValueError, match='une seule couche'):
        monde.demander(couche=['oa', 'moissons'], **dem)


class MotsFaux:
    """liens.Mots sans la table de 256 Mo : « zz » n'est pas un mot, la couverture d'un titre est donnée."""
    def __init__(self, part):
        self.part = part

    def juger(self, texte):
        return {'porteurs': 0, 'connus': 0.0, 'douteux': 'zz' in texte}

    def couverture(self, idee, titres):
        return None if 'sans mot' in idee else [self.part.get(t, 0.1) for t in titres]


def test_mesurer_dit_quel_titre_porte_les_mots_de_l_idee(monde, monkeypatch):
    sans = monde.demander(commande='mesurer', textes=['=S2'], k=5, n=50, couche=['oa'])['mesures'][0]
    assert 'couverture' not in sans                                 # comptes des mots absents : rien, et rien ne casse
    zone = monde.demander(commande='chercher', textes=['=S2'], k=60, couche=['oa'], d_max=0.35)['requetes'][0]['resultats']
    dedans = zone[8]                                                # plus loin que les k = 5 rendus : lu quand même
    dehors = next(x for x in monde.demander(commande='chercher', textes=['=S2'], k=50, couche=['oa'])['requetes'][0]['resultats'] if x['d'] > 0.36)
    parts = {dedans['titre']: 0.45, dehors['titre']: 0.44}
    monkeypatch.setattr(monde.m, '_mots', MotsFaux(parts))
    dem = dict(commande='mesurer', textes=['=S2', 'une idée sans mot'], ids=['S11'], k=5, n=50, couche=['oa'])
    r = monde.demander(**dem)['mesures']
    c = r[0]['couverture']
    assert (c['id'], c['titre'], c['part'], c['etat']) == (dedans['id'], dedans['titre'], 0.45, 'connue') and 5 < c['titres_lus'] <= 100
    assert (c['voies'], c['seuil_connue']) == ('sens', 0.45) and 'au moins 45 % des mots' in c['lecture']      # pas d'index des mots : le sens seul
    assert not any('couverture' in k for x in r[1:] for k in x) and 'couverture_ailleurs' not in r[0]
    assert {k: v for k, v in r[0].items() if k != 'couverture'} == sans            # le reste de la mesure n'a pas bougé
    parts.update({dedans['titre']: 0.44, dehors['titre']: 0.9})     # un titre d'un autre domaine : dit à part, jamais « connue »
    r = monde.demander(**dem)['mesures'][0]
    assert r['couverture']['etat'] == 'indécis' and 'ne prouve rien' in r['couverture']['lecture']   # requête telle quelle : jamais « neuve »
    assert (r['couverture_ailleurs']['id'], r['couverture_ailleurs']['part']) == (dehors['id'], 0.9)


def test_mesurer_un_titre_d_un_seul_mot_n_est_jamais_un_antecedent(monde, monkeypatch):
    dem = dict(commande='mesurer', textes=['=S2'], k=5, n=50, couche=['oa'])
    base = monde.demander(**dem)
    art = base['mesures'][0]['art_anterieur']
    vrai, faux = monde.m.index.fiches.lire, {}
    monkeypatch.setattr(monde.m.index.fiches, 'lire', lambda L: {l: dict(f, titre=faux.get(l, f['titre'])) for l, f in vrai(L).items()})
    l = monde.m.trouver(art[0]['id'])[1]
    for titre, jete in (('Preface', True), ('<i>Hours.</i>', True), ('', True), ('Energy hours', False), ('緒論', False), ('COVID-19', False)):
        faux[l] = titre
        r = monde.demander(**dem)
        ids = [x['id'] for x in r['mesures'][0]['art_anterieur']]
        assert (art[0]['id'] not in ids and ids[:4] == [x['id'] for x in art[1:]] and len(ids) == 5) if jete else ids == [x['id'] for x in art], titre
        assert r['filtre_richesse']['ecartes'] == base['filtre_richesse']['ecartes'] + jete
    faux[l] = 'Preface'                                             # levé avec le filtre des titres vides ; jamais « connue » par un seul mot
    sans = monde.demander(**dem, richesse_min=0)['mesures'][0]['art_anterieur']
    assert art[0]['id'] in [x['id'] for x in sans]
    monkeypatch.setattr(monde.m, '_mots', MotsFaux({'Preface': 1.0}))
    r = monde.demander(**dem)['mesures'][0]
    assert r['couverture']['titre'] != 'Preface' and 'couverture_ailleurs' not in r


# ---------------------------------------------------------------- deux voies : le sens et les mots du titre
class IndexMotsFaux:
    """liens.IndexMots sans fichiers : la note d'un titre décroît dans un ordre tiré au hasard ; un titre sur six n'a qu'un mot."""
    def __init__(self, n):
        self.ordre = np.random.default_rng(8).permutation(n)
        self.nombre = np.where(np.arange(n) % 6 == 0, 1, 5).astype(np.uint8)

    def chercher(self, texte, k, garde=None):
        if texte == 'rien':
            return []
        L = self.ordre[garde(self.ordre)]
        assert not len(L) or garde(L).all()
        return [(1000.0 - j, round(1 - j / 1000, 3), int(l)) for j, l in enumerate(L[:k])]


@pytest.fixture
def deux_voies(monde, monkeypatch):
    ix = IndexMotsFaux(len(monde.ref['oa']['d']))
    monkeypatch.setattr(monde.m, '_index_mots', ix)
    return ix


@pytest.mark.parametrize('f', FILTRES, ids=lambda f: json.dumps(f) or 'sans')
def test_deux_voies_a_tour_de_role_sous_les_memes_filtres(monde, deux_voies, f):
    M, ref, k = monde.M, monde.ref, 12
    z = ref['sujets']['z'][2]
    dem = dict(commande='chercher', textes=['=S2'], k=k, couche=['oa'], **{'richesse_min': 0, **f})
    sens = reference(M, ref, z, k, f, ['oa'])
    ok = permis(M, ref['oa'], 'oa', f) & ((deux_voies.nombre > 1) | (not f.get('richesse_min')))
    mots = [nom_de(ref, 'oa', int(l)) for l in deux_voies.ordre if ok[l]][:k]
    voulu = list(dict.fromkeys(x for p in itertools.zip_longest([i for i, _ in sens], mots) for x in p if x))[:k]
    r = monde.demander(**dem, mots=True)['requetes'][0]['resultats']
    assert [x['id'] for x in r] == voulu
    scores = dict(reference(M, ref, z, 10 ** 6, {}, ['oa']))
    for x in r:
        a, b = x['id'] in dict(sens), x['id'] in mots
        assert x['voie'] == ('sens et mots' if a and b else 'sens' if a else 'mots') and ('part_mots' in x) == b
        assert x['score'] == pytest.approx(scores[x['id']], abs=TOL)          # la même échelle pour les deux voies
    assert not any('voie' in x for x in monde.demander(**dem)['requetes'][0]['resultats'])   # sans l'option : rien ne change


def test_deux_voies_par_constellation_et_autres_couches(monde, deux_voies):
    r = monde.demander(commande='chercher', textes=['=S2', 'rien'], k=4, par='cat', cat=['terre', 'finance'], mots=True, richesse_min=0)['requetes']
    for c in ('terre', 'finance'):
        assert {x['voie'] for x in r[0]['par_constellation'][c]} >= {'sens', 'mots'} and {x['constellation'] for x in r[0]['par_constellation'][c]} == {c}
        assert {x['voie'] for x in r[1]['par_constellation'][c]} == {'sens'}
    r = monde.demander(commande='chercher', textes=['=S2'], k=5, couche=['sujets'], mots=True)['requetes'][0]['resultats']
    assert len(r) == 5 and not any('voie' in x for x in r)      # les mots ne sont indexés que pour oa


def test_deux_voies_autre_centre(monde, deux_voies):
    dem = dict(commande='chercher', textes=['=S2'], k=20, couche=['oa'], centre='S3', d_max=0.4, richesse_min=0)
    ref = monde.ref
    s = (ref['oa']['code'] * ref['ech']) @ ref['sujets']['z'][3]
    dedans = {nom_de(ref, 'oa', int(l)) for l in np.flatnonzero(s >= monde.m.index.sim_de_d(0.4))}
    r = monde.demander(**dem, mots=True)['requetes'][0]['resultats']
    assert {x['id'] for x in r} <= dedans and {'mots', 'sens'} <= {x['voie'] for x in r} and 20 < len(dedans) < 700


def test_mesurer_deux_voies(monde, deux_voies, monkeypatch):
    ref, dem = monde.ref, dict(commande='mesurer', textes=['=S2'], ids=['S11'], k=6, n=50, couche=['oa'])
    monkeypatch.setattr(monde.m, '_mots', MotsFaux({}))
    base = monde.demander(**dem)['mesures']
    ok = (ref['oa']['d'] <= 0.35 * 65535) & (deux_voies.nombre > 1) & permis(monde.M, ref['oa'], 'oa', {'richesse_min': 16.0})
    zone = [int(l) for l in deux_voies.ordre if ok[l]]
    cible = next(l for l in zone[:50] if nom_de(ref, 'oa', l) not in {x['id'] for x in base[0]['art_anterieur']})
    monkeypatch.setattr(monde.m, '_mots', MotsFaux({ref['oa']['titres'][cible]: 0.8}))
    base = monde.demander(**dem, mots=False)['mesures']
    assert base[0]['couverture']['voies'] == 'sens' and not any('voie' in x for x in base[0]['art_anterieur'])
    r = monde.demander(**dem)['mesures']                        # l'index des mots est là : deux voies sans rien demander
    assert r == monde.demander(**dem, mots=True)['mesures']
    c = r[0]['couverture']
    assert (c['id'], c['part'], c['etat']) == (nom_de(ref, 'oa', cible), 0.8, 'connue') and c['titres_lus'] <= 100
    assert (c['voies'], c['seuil_connue']) == ('sens et mots', 0.6) and 'au moins 60 % des mots' in c['lecture']
    assert [x['voie'] != 'sens' for x in r[0]['art_anterieur']][1] and r[0]['art_anterieur'][0]['id'] == base[0]['art_anterieur'][0]['id']
    assert len(r[0]['art_anterieur']) == 6 and r[0]['presence'] == base[0]['presence'] and r[0]['actualite'] == base[0]['actualite']
    assert r[1] == base[1]                                      # un identifiant n'a pas de mots : mesuré comme avant
    for part, etat in ((0.6, 'connue'), (0.599, 'indécis'), (0.45, 'indécis')):     # entre 45 et 60 % : ni connue, ni neuve
        monkeypatch.setattr(monde.m, '_mots', MotsFaux({ref['oa']['titres'][cible]: part}))
        assert monde.demander(**dem)['mesures'][0]['couverture']['etat'] == etat, part


def test_deux_voies_sans_index_des_mots(monde):
    assert monde.m.index_mots() is None
    with pytest.raises(ValueError, match='--etapes mots'):
        monde.m.par_mots('x', 5, {})
    assert monde.M.demande_depuis(monde.M.analyser(['chercher', 'x', '--mots']))['mots'] is True
    for options, voulu in ((['--mots'], True), (['--sans-mots'], False), ([], None)):
        assert monde.M.demande_depuis(monde.M.analyser(['mesurer', 'x', *options])).get('mots') is voulu


# ---------------------------------------------------------------- chercher --relire : les titres relus avec le modèle entier
class GrandFaux:
    """outils.Modele sans modèle : le vecteur d'un texte vient de son empreinte. Note ce qu'on lui demande."""
    def __init__(self, verrou=None):
        self.lus, self.lots, self.verrou, self.pris = [], [], verrou, []

    @staticmethod
    def vecteur(x):
        return norme(np.random.default_rng(int(hashlib.md5(x.encode()).hexdigest()[:8], 16)).normal(size=16)).astype(np.float16)

    def plonger(self, textes, lot, longueur, bavard):
        self.lus += textes
        self.lots.append(len(textes))
        self.pris.append(self.verrou.locked() if self.verrou else None)
        return np.stack([self.vecteur(x) for x in textes])


@pytest.mark.parametrize('f', [{}, {'cites_min': 3, 'd_max': 0.6}], ids=['sans filtre', 'filtres'])
def test_relire_rend_les_plus_proches_des_titres_lus(monde, deux_voies, monkeypatch, f):
    grand = GrandFaux()
    monkeypatch.setattr(monde.m, 'grand', lambda: grand)
    dem = dict({'commande': 'chercher', 'textes': ['=S2', '=S3'], 'couche': ['oa'], 'richesse_min': 0}, **f)
    sens = [q['resultats'] for q in monde.demander(**dem, k=40)['requetes']]
    assert not grand.lus                                        # sans l'option, le grand modèle ne lit aucun titre
    r = monde.demander(**dem, k=7, relire=80)
    for texte, q, l in zip(dem['textes'], r['requetes'], sens):
        mots = monde.m.fiches({('oa', x[2]) for x in monde.m.par_mots(texte, 40, monde.M.valider(dem))}).values()
        titres = {x['id']: x['titre'] for x in [*l, *mots]}     # les deux moitiés, lues ici à part
        v = GrandFaux.vecteur(texte).astype(np.float32)
        note = {i: float(GrandFaux.vecteur(' '.join(x.split())).astype(np.float32) @ v) for i, x in titres.items()}
        assert q['titres_relus'] == len(titres) and 40 < len(titres) <= 80
        assert [x['id'] for x in q['resultats']] == sorted(note, key=lambda i: -note[i])[:7]
        assert [x['score_relu'] for x in q['resultats']] == pytest.approx(sorted(note.values(), reverse=True)[:7], abs=TOL)
    assert max(grand.lots) <= 32 and sum(grand.lots) == sum(q['titres_relus'] + 1 for q in r['requetes'])
    assert 'score_relu' in r['lecture'] and r['durees']['relire_s'] >= 0


def test_relire_ne_change_que_l_ordre_et_le_nombre(monde, deux_voies, monkeypatch):
    """Rendre tous les titres relus : les mêmes publications, les mêmes fiches que les deux moitiés, dans un autre ordre."""
    monkeypatch.setattr(monde.m, 'grand', lambda: GrandFaux())
    dem = dict(commande='chercher', textes=['=S2'], couche=['oa'], richesse_min=0)
    sens = [x['id'] for x in monde.demander(**dem, k=10)['requetes'][0]['resultats']]
    deux = {x['id']: x for x in monde.demander(**dem, k=20, mots=True)['requetes'][0]['resultats']}
    r = monde.demander(**dem, k=20, relire=20)['requetes'][0]
    ids = [x['id'] for x in r['resultats']]
    assert set(sens) <= set(ids) and len(set(ids)) == len(ids) == r['titres_relus']
    assert sum('mots' in x['voie'] for x in r['resultats']) == 10
    for x in r['resultats']:
        if x['id'] in deux:
            assert {k: v for k, v in x.items() if k not in ('score_relu', 'voie', 'part_mots')} == {k: v for k, v in deux[x['id']].items() if k not in ('voie', 'part_mots')}
    r = monde.demander(**dem, k=3, relire=20, champs=['score'])
    assert [set(x) for x in r['requetes'][0]['resultats']] == [{'id', 'score'}] * 3 and 'lecture' not in r      # le titre a servi, il n'est pas rendu
    assert [x['id'] for x in r['requetes'][0]['resultats']] == ids[:3]


def test_relire_demandes_refusees(monde):
    V = monde.M.valider
    d = dict(commande='chercher', textes=['x'], k=10)
    assert V(dict(d, relire=100)) == dict(V(dict(d, mots=True)), relire=100)
    for faux in (dict(d, relire=9), dict(d, relire=1001), dict(d, relire=2.5), dict(d, relire=True), dict(d, relire=100, par='cat'),
                 dict(d, relire=100, mots=False), dict(d, relire=400, textes=['x'] * 3), dict(commande='mesurer', textes=['x'], relire=100)):
        with pytest.raises(ValueError, match='relire'):
            V(faux)
    assert monde.M.demande_depuis(monde.M.analyser(['chercher', 'x', '--relire', '100']))['relire'] == 100
    assert 'relire' not in monde.M.demande_depuis(monde.M.analyser(['chercher', 'x']))


def test_relire_par_le_service_hors_du_verrou(monde, deux_voies, service, monkeypatch):
    """Sur processeur la relecture dure des secondes : pendant ce temps, les autres demandes doivent passer."""
    grand = GrandFaux(monde.m.verrou)
    monkeypatch.setattr(monde.m, 'grand', lambda: grand)
    dem = dict(commande='chercher', textes=['=S2'], couche=['oa'], k=5, relire=40)
    code, t = poster(service, json.dumps(dem))
    assert code == 200 and grand.pris == [False] * len(grand.pris) and len(grand.pris) == 2
    assert sans_durees(json.loads(t)) == sans_durees(monde.demander(**dem))


def test_texte_fait_de_mots_inconnus_signale(monde, monkeypatch):
    for dem in (dict(commande='chercher', textes=['=S2', '=S3 zz'], k=3), dict(commande='mesurer', textes=['=S3 zz'], k=3)):
        assert 'avertissements' not in monde.demander(**dem)
    monkeypatch.setattr(monde.m, '_mots', MotsFaux({}))
    r = monde.demander(commande='chercher', textes=['=S2', 'zz'], k=3)
    assert list(r['avertissements']) == ['zz'] and '0 % de mots connus' in r['avertissements']['zz']
    assert 'avertissements' in monde.demander(commande='mesurer', textes=['zz'], k=3)
    assert 'avertissements' not in monde.demander(commande='chercher', textes=['=S2'], k=3)
    assert monde.M.Moteur.textes_de({'depart': 'W12', 'arrivee': 'une idée', 'mecanismes': ['m']}) == ['m', 'une idée']


# ---------------------------------------------------------------- chemin, ponts
def meilleure_chaine(W, tol=0.02, h_max=6):
    """Référence écrite autrement que le moteur : (maillons, maillon faible) de la chaîne 0 → n-1 rendue."""
    n = len(W)
    f = [np.where(np.arange(n) == 0, np.inf, -np.inf)]
    for _ in range(h_max):
        f.append(np.array([max(min(f[-1][u], W[u][v]) for u in range(n) if u != v) if v else -np.inf for v in range(n)]))
    bouts = [x[-1] for x in f[1:]]
    h = next(i for i, v in enumerate(bouts) if v >= max(bouts) - tol)
    return h + 1, bouts[h]


def test_chemin(monde):
    ref, M = monde.ref, monde.M
    vus = []
    vrai = monde.m.chercher_codes

    def espion(*a, **k):
        vus.append(vrai(*a, **k))
        return vus[-1]
    monde.m.chercher_codes = espion
    try:
        a, b = nom_de(ref, 'oa', 10), 'S20'
        r = monde.demander(commande='chemin', depart=a, arrivee=b, cites_min=20)
    finally:
        del monde.m.chercher_codes
    ch = r['chemin']
    za, zb = ref['oa']['z'][10], ref['sujets']['z'][20]
    vivier = sorted({(n, l) for x in vus[0] for _, n, l in x[0]} - {('oa', 10)})
    assert ch['vivier'] == len(vivier)
    Z = np.stack([za] + [ref[n]['z'][l] for n, l in vivier] + [zb])
    h, faible = meilleure_chaine(Z @ Z.T)
    assert len(ch['maillons']) == h >= 2 and ch['maillon_faible']['force'] == pytest.approx(faible, abs=TOL)
    assert ch['etapes'][0]['id'] == a and ch['etapes'][-1]['id'] == b
    pts = [za] + [ref['oa']['z'][list(ref['oa']['id']).index(int(e['id'][1:]))] if e['id'][0] == 'W' else ref['moissons']['z'][int(e['id'][1:])]
                  for e in ch['etapes'][1:-1]] + [zb]
    assert [x['force'] for x in ch['maillons']] == pytest.approx([float(p @ q) for p, q in zip(pts, pts[1:])], abs=TOL)
    assert ch['force_directe'] == pytest.approx(float(za @ zb), abs=TOL)
    assert ch['force_ideale'] == pytest.approx(math.cos(math.acos(float(za @ zb)) / h), abs=TOL)
    assert all(e['citations'] is None or e['citations'] >= 20 for e in ch['etapes'][1:-1])
    assert r['parametres'] == {'cites_min': 20, 'etapes_max': 6, 'richesse_min': 16.0}


def test_chemin_vers_soi_est_direct(monde):
    r = monde.demander(commande='chemin', depart='S4', arrivee='S4')['chemin']
    assert len(r['maillons']) == 1 and r['maillons'][0]['force'] == pytest.approx(1, abs=TOL)


def test_ponts_suit_sa_formule(monde):
    ref, M = monde.ref, monde.M
    r = monde.demander(commande='ponts', textes=['=S5'], mecanismes=['=S30', '=S31'], k=2, d_min=0.45, chaines=1)
    req = r['requetes'][0]
    zp, f = ref['sujets']['z'][5], {'d_min': 0.45, 'cites_min': 5, 'richesse_min': 16.0}
    attendus = {}
    for q, s in enumerate((30, 31)):
        for c in M.CLES:
            for i, x in reference(M, ref, ref['sujets']['z'][s], 2, dict(f, cat=[c]), ['oa']):
                if i not in attendus or x > attendus[i][0]:
                    attendus[i] = (x, q)
    assert {x['id']: (x['ressemblance'], x['mecanisme']) for x in req['candidats']} == \
        {i: (pytest.approx(s, abs=TOL), q) for i, (s, q) in attendus.items()}
    ou = {nom_de(ref, 'oa', j): ('oa', j) for j in range(len(ref['oa']['d']))}
    for x in req['candidats']:
        zc = ref[ou[x['id']][0]]['z'][ou[x['id']][1]]
        cos, forces = float(zc @ zp), []
        for n in ('oa',):
            codes = ref[n]['code'] * ref['ech']                  # comme le moteur : le code du point n'est pas renormé
            s = np.minimum(codes @ zc, codes @ zp)
            s[~permis(M, ref[n], n, {'richesse_min': 16.0})] = -9       # cites_min ne vaut que pour les candidats
            if ou[x['id']][0] == n:
                s[ou[x['id']][1]] = -9
            forces.append(s.max())
        ideal = math.sqrt((1 + cos) / 2)
        assert x['ressemblance_probleme'] == pytest.approx(cos, abs=TOL) and x['pont_ideal'] == pytest.approx(ideal, abs=TOL)
        assert x['pont']['force'] == pytest.approx(max(forces), abs=TOL)
        assert x['trou'] == pytest.approx(max(0, 1 - x['pont']['force'] / x['pont_ideal']), abs=TOL)
        assert x['score'] == pytest.approx(x['ressemblance'] * x['trou'], abs=TOL)
    scores = [x['score'] for x in req['candidats']]
    assert scores == sorted(scores, reverse=True)
    assert ['chaine' in x for x in req['candidats']] == [True] + [False] * (len(scores) - 1)
    assert sorted(i for v in req['par_constellation'].values() for i in v) == sorted(attendus)


# ---------------------------------------------------------------- champs, contrôle des demandes
def test_champs(monde):
    r = monde.demander(commande='voisins', id='S7', k=3, champs=['titre', 'score'])
    assert 'lecture' not in r and set(r['point']) == {'id', 'titre', 'score'} and all(set(x) == {'id', 'titre', 'score'} for x in r['resultats'])
    assert 'lecture' in monde.demander(commande='voisins', id='S7', k=3, champs=['titre'], avec_lecture=True)


NAN, INF = float('nan'), float('inf')


@pytest.mark.parametrize('dem, message', [
    ([], 'objet JSON'), ({}, 'commande parmi'), ({'commande': 'supprimer'}, 'commande parmi'), ({'commande': 'etat', 'chemin': 'x'}, 'champs inconnus'),
    ({'commande': 'chercher'}, 'au moins un texte'), ({'commande': 'chercher', 'textes': ['  ']}, 'non vides'), ({'commande': 'chercher', 'textes': []}, 'non vides'),
    ({'commande': 'chercher', 'textes': ['a' * 2001]}, '2000 caractères'), ({'commande': 'chercher', 'textes': ['a'] * 65}, '1 à 64'),
    ({'commande': 'voisins', 'id': 'W1', 'k': 0}, 'entre 1 et 200'), ({'commande': 'voisins', 'id': 'W1', 'k': 201}, 'entre 1 et 200'),
    ({'commande': 'voisins', 'id': 'W1', 'k': 2.5}, 'entier'), ({'commande': 'voisins', 'id': 'W1', 'k': '5'}, 'nombre'),
    ({'commande': 'voisins', 'id': 'W1', 'k': True}, 'nombre'), ({'commande': 'voisins', 'id': 'W1', 'd_min': NAN}, 'd_min'),
    ({'commande': 'voisins', 'id': 'W1', 'd_max': INF}, 'd_max'), ({'commande': 'voisins', 'id': 'W1', 'd_min': -0.1}, 'd_min'),
    ({'commande': 'voisins', 'id': 'G1'}, 'commande « groupe »'), ({'commande': 'groupe', 'id': 'W1'}, 'G123'), ({'commande': 'point', 'id': '../x'}, 'W123'),
    ({'commande': 'voisins', 'id': 'W1', 'cat': []}, 'liste parmi'), ({'commande': 'voisins', 'id': 'W1', 'couche': ['places']}, 'liste parmi'),
    ({'commande': 'voisins', 'id': 'W1', 'champs': ['titr']}, 'liste parmi id, couche, titre'), ({'commande': 'voisins', 'id': 'W1', 'centre': ' '}, 'centre'),
    ({'commande': 'region'}, 'une zone, et une seule'), ({'commande': 'region', 'cellule': 1, 'direction': [1, 0, 0]}, 'une zone, et une seule'),
    ({'commande': 'region', 'direction': [0, 0, 0]}, 'pas tous nuls'), ({'commande': 'region', 'direction': [1, NAN, 0]}, 'trois nombres'),
    ({'commande': 'mesurer'}, '1 à 16'), ({'commande': 'mesurer', 'ids': ['W1'], 'n': 10001}, 'entre 1 et 10000'), ({'commande': 'mesurer', 'ids': ['W1'], 'k': 51}, 'k ≤ 50'),
    ({'commande': 'ponts', 'textes': ['a'], 'k': 65}, '512 candidats'), ({'commande': 'chemin', 'depart': 'W1'}, 'un départ et une arrivée'),
    ({'commande': 'chercher', 'textes': ['a'] * 64, 'k': 20, 'par': 'cat'}, 'trop de résultats')])
def test_demandes_refusees(monde, dem, message):
    with pytest.raises(ValueError, match=message):
        monde.M.valider(dem)


def test_ligne_de_commande_vers_demande(monde):
    M = monde.M
    f = lambda *a: M.valider(M.demande_depuis(M.analyser(list(a))))                           # noqa: E731
    assert f('chercher', 'a', 'b c', '--k', '3', '--par', 'cat', '--cat', 'finance, terre', '--d-min', '0.2', '--champs', 'id,titre') == \
        {'commande': 'chercher', 'textes': ['a', 'b c'], 'k': 3, 'par': 'cat', 'cat': ['finance', 'terre'], 'd_min': 0.2, 'angle': 10.0, 'champs': ['id', 'titre']}
    assert f('mesurer', 'W12', 'une idée', 'S3') == {'commande': 'mesurer', 'textes': ['une idée'], 'ids': ['W12', 'S3'], 'k': 10, 'par': None,
                                                     'angle': 10.0, 'd_centre': 0.35, 'n': 2000}
    assert f('ponts', 'p', '--mecanisme', 'm1', '--mecanisme', 'm2') == {'commande': 'ponts', 'textes': ['p'], 'mecanismes': ['m1', 'm2'], 'k': 10,
                                                                         'par': None, 'angle': 10.0, 'd_min': 0.5, 'd_centre': 0.35}
    assert f('region', '--direction=-1,0.5,2')['direction'] == [-1.0, 0.5, 2.0]
    assert f('voisins', 'W5', '--exact', '--graphe', '--centre', 'G3')['centre'] == 'G3'


# ---------------------------------------------------------------- service HTTP
@pytest.fixture(scope='module')
def service(monde):
    import socket
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    M = monde.M
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(M, 'Moteur', lambda **k: monde.m)
        fil = threading.Thread(target=M.servir, args=(SimpleNamespace(processeur=True, budget_go=None, port_service=port),), daemon=True)
        fil.start()
        for _ in range(100):
            if M.service_ouvert(port):
                break
            time.sleep(0.05)
    yield port


def poster(port, corps, methode='POST', **entetes):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=20)
    c.request(methode, '/', body=corps, headers={'Content-Type': 'application/json', **{k.replace('_', '-'): v for k, v in entetes.items()}})
    r = c.getresponse()
    t = r.read()
    c.close()
    return r.status, t


def sans_durees(r):
    return {k: v for k, v in r.items() if k not in ('durees', 'via', 'dossier')}


@pytest.mark.parametrize('argv', [['voisins', 'S7', '--k', '4', '--d-min', '0.4'], ['chercher', 'un texte', 'deux', '--par', 'cat', '--k', '2'], ['point', 'M3'],
                                  ['region', '--direction', '1,0,0', '--angle', '30'], ['groupe', 'G2'], ['centre', 'S1'], ['chemin', 'S1', 'S2'],
                                  ['situer', 'x'], ['mesurer', 'S1', '--n', '30'], ['ponts', 'p', '--k', '2'], ['voisins', 'W1']])
def test_service_et_ligne_de_commande_rendent_la_meme_chose(monde, service, argv, capsys, monkeypatch):
    monkeypatch.setattr(monde.M, 'Moteur', lambda **k: monde.m)
    code_s = monde.M.principal(argv + ['--port', str(service)])
    par_service = json.loads(capsys.readouterr().out)
    code_l = monde.M.principal(argv + ['--local'])
    sur_place = json.loads(capsys.readouterr().out)
    assert sans_durees(par_service) == sans_durees(sur_place) and code_s == code_l == (1 if argv == ['voisins', 'W1'] else 0)
    if code_s == 0:
        assert par_service['via'] == 'service' and sur_place['via'] == 'local'


def test_service_refuse_ce_qu_une_page_web_peut_envoyer(service):
    corps = json.dumps({'commande': 'point', 'id': 'S1'})
    assert poster(service, corps, Content_Type='text/plain')[0] == 415
    assert poster(service, corps, Content_Type='application/x-www-form-urlencoded')[0] == 415
    assert poster(service, None, 'GET')[0] == 405
    assert poster(service, None, 'OPTIONS')[0] == 501           # donc le navigateur n'obtient pas la permission d'envoyer du JSON
    assert poster(service, corps)[0] == 200


def test_service_corps_faux_ou_trop_gros(monde, service):
    assert poster(service, '{')[0] == 400 and poster(service, b'\xff\xfe')[0] == 400
    assert poster(service, '', Content_Length='0')[0] == 413
    c = http.client.HTTPConnection('127.0.0.1', service, timeout=20)
    c.putrequest('POST', '/')
    c.putheader('Content-Length', str((1 << 18) + 1))
    c.endheaders()
    assert c.getresponse().status == 413                        # refusé sans lire le corps
    c.close()


def test_service_debout_apres_une_erreur_et_des_connexions_muettes(monde, service, monkeypatch):
    import socket
    monkeypatch.setattr(monde.M.Moteur, 'cmd_etat', lambda self, d, t: 1 / 0)
    assert poster(service, '{"commande":"etat"}')[0] == 500
    muettes = [socket.create_connection(('127.0.0.1', service)) for _ in range(5)]
    for s in muettes:
        s.sendall(b'POST / HTTP/1.1\r\nHost: a\r\nContent-Type: application/json\r\nContent-Length: 99\r\n\r\n{')
    assert poster(service, '{"commande":"point","id":"S1"}')[0] == 200
    for s in muettes:
        s.close()


def test_service_demandes_simultanees(service):
    dems = [{'commande': 'voisins', 'id': 'S%d' % i, 'k': 4, **({'centre': 'S9', 'd_max': 0.5} if i % 2 else {})} for i in range(12)]
    lire = lambda d: sans_durees(json.loads(poster(service, json.dumps(d))[1]))              # noqa: E731
    seules, ens = [lire(d) for d in dems], [None] * 12
    fils = [threading.Thread(target=lambda i=i: ens.__setitem__(i, lire(dems[i]))) for i in range(12)]
    [f.start() for f in fils]
    [f.join() for f in fils]
    assert ens == seules


# ---------------------------------------------------------------- étape « codes » : reprise
def fichiers_codes(*lignes):
    f, a = [], 0
    for k, n in enumerate(lignes):
        f.append({'k': k, 'nom': 'oa_%04d.parquet' % k, 'lignes': n, 'octets': 10 * n, 'debut': a})
        a += n
    return f


def test_codes_reprend_apres_une_coupure(monde, tmp_path, monkeypatch):
    M = monde.M
    monkeypatch.setattr(M, 'MOTEUR', str(tmp_path))
    red, f = SimpleNamespace(D=4, normaliser=True, date='2026-01-01 00:00:00'), fichiers_codes(3, 2)
    index, f_index, tab = M.ouvrir_couche('oa', f, red)
    assert index['faits'] == [] and index['n'] == 5
    tab.ecrire(0, {'code': np.full((3, 4), 7, np.int8)})
    index['faits'].append(0)
    M.ecrire_json(f_index, index)                                # premier fichier fait, puis coupure au milieu du second
    tab.ecrire(3, {'code': np.full((1, 4), 9, np.int8)})
    tab.fermer()
    index, _, tab = M.ouvrir_couche('oa', f, red)
    assert index['faits'] == [0] and tab.t['code'][:3].tolist() == [[7] * 4] * 3
    tab.fermer()
    red.date = '2026-01-02 00:00:00'                             # réduction refaite : tout est à refaire
    index, _, tab = M.ouvrir_couche('oa', f, red)
    assert index['faits'] == [] and tab.t['code'][:3].tolist() == [[0] * 4] * 3 and os.path.exists(f_index + '.ancien')
    tab.fermer()


# ---------------------------------------------------------------- données d'essai : valeurs relevées le 21/12/2026
@pytest.fixture(scope='module')
def moteur_ouvert(monde, moteur_essai):
    with pytest.MonkeyPatch.context() as mp:
        moteur, _ = brancher(mp, moteur_essai, os.path.dirname(moteur_essai))
        m = moteur.Moteur(processeur=True)
    m.B = 1 << 15                                               # petits blocs : le test tient dans 700 Mo
    return m


@pytest.fixture
def essai(moteur_ouvert, moteur_essai, monkeypatch):
    """Les chemins ne pointent vers les données d'essai que le temps d'un test (le petit monde les reprend après)."""
    moteur, liens = brancher(monkeypatch, moteur_essai, os.path.dirname(moteur_essai))
    return Monde(moteur, liens, moteur_ouvert, None)


W_ESSAI = 'W939193223'                                          # « Tasa Tobin : la hora de las decisiones », d = 0,1264


def proche(rendus, attendus):
    assert [x['id'] for x in rendus] == [i for i, _ in attendus]
    assert [x['score'] for x in rendus] == pytest.approx([s for _, s in attendus], abs=TOL)


def test_essai_effectifs_et_fiches(essai):
    assert {n: c.n for n, c in essai.m.couches.items()} == {'oa': 1068067, 'sujets': 37984}
    p = essai.demander(commande='point', id='S100')['point']
    assert {k: p[k] for k in ('titre', 'annee', 'd', 'constellation', 'theme', 'ref', 'cellule')} == {
        'titre': 'Décision optimale pour les nouveaux systèmes électriques', 'annee': 2026, 'd': 0.2858, 'constellation': 'energie',
        'theme': 'High-Voltage Power Transmission Systems', 'ref': 'c003-36', 'cellule': 6852}
    p = essai.demander(commande='point', id=W_ESSAI)['point']
    assert (p['titre'], p['annee'], p['d'], p['groupe'], p['source'], p['ligne']) == (
        'Tasa Tobin : la hora de las decisiones', 2001, 0.1264, 'G54', 'oa_0052.parquet', 626471)
    assert essai.demander(commande='centre')['centre']['vecteur'][:4] == pytest.approx([0.10617, -0.24638, 0.2229, -0.00516], abs=1e-4)


def test_essai_voisins(essai):
    proche(essai.demander(commande='voisins', id=W_ESSAI, k=5, couche=['oa'], exact=True)['resultats'],
           [('W41597356', 0.9284), ('W2238478835', 0.9234), ('W1494433762', 0.9179), ('W90034527', 0.9134), ('W2560900670', 0.9077)])
    proche(essai.demander(commande='voisins', id='S100', k=5, d_min=0.6, annee_min=2000, cat=['vivant', 'terre'], cites_min=5, exact=True)['autres_couches']['sujets'],
           [('S21171', 0.4961), ('S16259', 0.4535), ('S28475', 0.4251), ('S23590', 0.4138), ('S22054', 0.4095)])
    r = essai.demander(commande='voisins', id='S100', k=1, par='cat', couche=['oa'], exact=True)['par_constellation']
    assert {c: v[0]['id'] for c, v in r.items()} == {
        'energie': 'W2339036782', 'finance': 'W2521077172', 'formel': 'W1006212758', 'ia': 'W1015325249', 'matiere': 'W1004724353',
        'terre': 'W1011710128', 'vivant': 'W994112734', 'humain': 'W649053764'}
    proche(essai.demander(commande='voisins', id=W_ESSAI, k=5, graphe=True)['resultats'],
           [('W41597356', 0.9305), ('W2238478835', 0.9233), ('W1494433762', 0.9187), ('W90034527', 0.9143), ('W2560900670', 0.9069)])
    r = essai.demander(commande='voisins', id=W_ESSAI, k=3, couche=['oa'], centre='S100', exact=True)['resultats']
    assert [x['d_centre'] for x in r] == pytest.approx([0.5254, 0.5406, 0.5718], abs=1e-3)


def test_essai_region_et_groupe(essai):
    r = essai.demander(commande='region', direction=[0, 0, 1], angle=15, couche=['oa', 'sujets'])
    assert r['effectif'] == 57795 and r['par_constellation'] == {'energie': 70, 'finance': 3872, 'formel': 329, 'ia': 492, 'matiere': 985,
                                                                 'terre': 706, 'vivant': 811, 'humain': 50530}
    assert r['themes'][0] == {'theme': 'Spanish Literature and Culture Studies', 'n': 1734}
    assert [x['id'] for x in r['plus_citees'][:3]] == ['W1485929519', 'W2765783181', 'W624346427']
    g = essai.demander(commande='groupe', id='G54', k=3)['groupe']
    assert (g['taille'], g['qualite'], g['constellation'], g['theme'], g['d_moyen']) == (1692, 53, 'finance', 'European Monetary and Fiscal Policies', 0.377)
    assert g['annees'] == {'q1': 1993, 'mediane': 2006, 'q3': 2013}
    assert [x['id'] for x in g['representants']] == ['W3191020743', 'W2626670658', 'W1717958467', 'W2552851303', 'W598597669']
    assert [(v['id'], v['liens_point_a_point']) for v in g['voisins']] == [('G58', 656), ('G55', 768), ('G195', 587)]


def test_essai_mesurer_et_chemin(essai):
    r = essai.demander(commande='mesurer', ids=[W_ESSAI], k=3, n=500, couche=['oa'], exact=True, richesse_min=0)['mesures'][0]
    proche(r['art_anterieur'], [('W41597356', 0.9284), ('W2238478835', 0.9234), ('W1494433762', 0.9179)])
    assert r['presence']['au_dessus_du_seuil'] == pytest.approx(2721, abs=2)                 # points posés sur le seuil 0,6
    assert r['voisinage']['par_constellation'] == {c: {'finance': 487, 'humain': 13}.get(c, 0) for c in essai.M.CLES}
    c = essai.demander(commande='chemin', depart=W_ESSAI, arrivee='S100', exact=True, richesse_min=0)['chemin']
    assert [e['id'] for e in c['etapes']] == [W_ESSAI, 'W2780050509', 'W2493522837', 'S100'] and c['vivier'] == 134
    assert [m['force'] for m in c['maillons']] == pytest.approx([0.6506, 0.6548, 0.5282], abs=TOL)
    assert c['force_directe'] == pytest.approx(0.2041, abs=TOL) and c['force_ideale'] == pytest.approx(0.8982, abs=TOL)


# ---------------------------------------------------------------- défauts trouvés à la relecture, corrigés dans la version du 21/12 à 22 h 52
def test_index_avec_un_filtre_rend_autant_de_resultats_que_le_balayage(monde, monkeypatch):
    monkeypatch.setattr(monde.L, 'POINTS_SONDES', 60)            # comme 96 000 sur 312 millions : une petite part des groupes
    monkeypatch.setattr(monde.L, 'FACTEUR_K', 1)
    proche = nom_de(monde.ref, 'oa', int(np.argmin(monde.ref['oa']['d'])))
    dem = dict(commande='voisins', id=proche, k=10, couche=['oa'], d_min=0.6)
    assert len(monde.demander(exact=True, **dem)['resultats']) == 10
    assert len(monde.demander(**dem)['resultats']) == 10


def test_ponts_voit_une_publication_peu_citee_qui_fait_le_lien(monde):
    ref = monde.ref
    r = monde.demander(commande='ponts', textes=['=S5'], mecanismes=['=S30'], k=2, d_min=0.45, chaines=0, richesse_min=0)['requetes'][0]
    zp = ref['sujets']['z'][5]
    for x in r['candidats']:
        if x['couche'] == 'oa':
            l = list(ref['oa']['id']).index(int(x['id'][1:]))
            codes = ref['oa']['code'] * ref['ech']
            s = np.minimum(codes @ ref['oa']['z'][l], codes @ zp)
            s[l] = -9
            assert x['pont']['force'] >= s.max() - TOL


# ---------------------------------------------------------------- défauts de la relecture du 21/12/2026, réparés le même jour
# Défaut réparé : la recherche garde k points sur un octet de citations approché, puis en retire : moins de k résultats alors qu'il en reste
def test_citations_minimales_rend_bien_k_resultats(monde):
    ref = monde.ref
    k = int((ref['oa']['vrais'] >= 100).sum())
    r = monde.demander(commande='voisins', id='S7', k=k, couche=['oa'], cites_min=100, exact=True)['resultats']
    memes(r, reference(monde.M, ref, ref['sujets']['z'][7], k, {'cites_min': 100}, ['oa']))


# Défaut réparé : region mesure d_min et d_max depuis le centre de la carte, même avec --centre
def test_region_avec_un_autre_centre(monde):
    ref = monde.ref
    z = np.load(os.path.join(monde.dossier, 'liens', 'etalon_d.npz'))
    att = (np.interp(ref['oa']['z'] @ ref['sujets']['z'][3], z['s'], z['d']) <= 0.3).sum()
    n = sum(monde.demander(commande='region', direction=[0, 0, s], angle=90, couche=['oa'], centre='S3', d_max=0.3)['effectif'] for s in (1, -1))
    assert n == pytest.approx(att, abs=2)


# Défaut réparé : region annonce « filtre_richesse actif » et ne filtre rien
def test_region_filtre_la_richesse_demandee(monde):
    ref = monde.ref['oa']
    r = monde.demander(commande='region', direction=[0, 0, 1], angle=90, couche=['oa'], richesse_min=40)
    assert r['filtre_richesse']['actif']
    assert r['effectif'] == ((ref['dir'][:, 2] >= 0) & permis(monde.M, ref, 'oa', {'richesse_min': 40.0})).sum()


# Défaut réparé : avec --centre, d_min = 0 écarte les points les plus proches du centre choisi (étalon borné à la plus forte ressemblance apprise)
def test_d_min_nul_ne_change_rien_avec_un_autre_centre(monde):
    ref = monde.ref
    x = nom_de(ref, 'oa', 0)
    sans = monde.demander(commande='voisins', id=x, k=200, couche=['oa'], centre=x)['resultats']
    assert monde.demander(commande='voisins', id=x, k=200, couche=['oa'], centre=x, d_min=0)['resultats'] == sans


# Défaut réparé : mesurer --centre : retire le point lui-même du compte alors qu'il n'est pas dans la zone de ce centre (compte de -1)
def test_mesurer_autre_centre_compte_jamais_negatif(monde):
    ref = monde.ref
    l = int(np.argmin(ref['oa']['d']))
    loin = int(np.argmin(ref['sujets']['z'] @ ref['oa']['z'][l]))
    p = monde.demander(commande='mesurer', ids=[nom_de(ref, 'oa', l)], n=5, centre='S%d' % loin,
                       d_centre=float(ref['oa']['d'][l]) / 65535 + 0.001, seuil=0.999)['mesures'][0]['presence']   # dans la zone de la carte, pas dans l'autre
    assert p['au_dessus_du_seuil'] >= 0


# Défaut réparé : ponts accepte d_max par le service et l'ignore sans le dire
def test_ponts_respecte_ou_refuse_d_max(monde):
    try:
        r = monde.demander(commande='ponts', textes=['=S5'], k=2, d_min=0, d_max=0.4, chaines=0)
    except ValueError:
        return
    assert all(x['d'] <= 0.4 for x in r['requetes'][0]['candidats'])


# Défaut réparé : l'en-tête annonce que 0 lève le filtre de richesse de mesurer ; l'option n'existe pas en ligne de commande
def test_mesurer_accepte_richesse_min_en_ligne_de_commande(monde):
    assert monde.M.demande_depuis(monde.M.analyser(['mesurer', 'W1', '--richesse-min', '0']))['richesse_min'] == 0


# Défaut réparé : --direction suivi d'un premier nombre négatif est pris pour une option
def test_direction_negative_en_ligne_de_commande(monde):
    assert monde.M.demande_depuis(monde.M.analyser(['region', '--direction', '-1,0.5,2']))['direction'] == [-1.0, 0.5, 2.0]


# Défaut réparé : une réponse d'erreur du service ne dit pas de quel dossier elle vient : la ligne de commande la croit sur un autre dossier
def test_erreur_du_service_porte_son_dossier(monde, service):
    code, t = poster(service, '{"commande":"point","id":"W1"}')
    assert code == 400 and json.loads(t)['dossier'] == monde.M.MOTEUR


# Défaut réparé : un entier géant fait tomber le contrôle (OverflowError) : connexion coupée sans réponse
def test_service_repond_a_un_entier_geant(service):
    assert poster(service, '{"commande":"voisins","id":"S1","k":1%s}' % ('0' * 400))[0] == 400


# Défaut réparé : l'en-tête Host n'est pas vérifié : une page web dont le nom de domaine est rebranché sur 127.0.0.1 lit les réponses
def test_service_refuse_un_nom_d_hote_etranger(service):
    assert poster(service, '{"commande":"etat"}', Host='mechant.example:8788')[0] in (400, 403, 421)


# Défaut réparé : « base » relancé sans « codes » : les nouveaux axes sont comparés aux anciens codes, sans alerte
def test_reduction_refaite_sans_les_codes_est_refusee(tmp_path, monkeypatch):
    d, cache = str(tmp_path / 'moteur'), str(tmp_path / 'cache')
    moteur, liens = brancher(monkeypatch, d, cache)
    ref = fabriquer(moteur, liens, d, cache)
    f = os.path.join(d, 'reduction.npz')
    empreinte = getattr(moteur.Reduction(), 'empreinte', None)   # ce que « codes » écrit dans l'index de chaque couche
    for nom in ('oa', 'sujets', 'moissons'):
        fi = os.path.join(d, nom, 'index.json')
        x = json.load(open(fi, encoding='utf-8'))
        moteur.ecrire_json(fi, dict(x, reduction_empreinte=empreinte))
    moteur.Moteur(processeur=True)                               # réduction inchangée : accepté
    np.savez(f, V=-ref['V'], echelle=ref['ech'], normaliser=np.array(1), tableau=np.array('[]'))      # même D, axes retournés
    os.utime(f, (time.time() + 3600,) * 2)
    with pytest.raises((SystemExit, ValueError)):
        moteur.Moteur(processeur=True)


# Défaut réparé : « codes --fichiers N » sur un dossier complet efface tous les codes déjà faits
def test_codes_essai_n_efface_pas_un_passage_complet(monde, tmp_path, monkeypatch):
    M = monde.M
    monkeypatch.setattr(M, 'MOTEUR', str(tmp_path))
    red, f = SimpleNamespace(D=4, normaliser=True, date='x'), fichiers_codes(3, 2)
    index, f_index, tab = M.ouvrir_couche('oa', f, red)
    tab.ecrire(0, {'code': np.full((5, 4), 7, np.int8)})
    tab.fermer()
    M.ecrire_json(f_index, dict(index, faits=[0, 1]))
    try:
        M.ouvrir_couche('oa', f[:1], red)[2].fermer()            # ce que fait « codes --fichiers 1 »
    except SystemExit:
        pass
    assert np.load(str(tmp_path / 'oa' / 'code.npy')).tolist() == [[7] * 4] * 5


# Défaut réparé : situer --centre X : la distance du texte reste celle du centre de la carte, sans distance au centre choisi
def test_situer_avec_un_autre_centre(monde):
    r = monde.demander(commande='situer', textes=['=S9'], centre='S3')['requetes'][0]
    assert 'd_centre' in r or 'd_centre_choisi' in r


# ---------------------------------------------------------------- titre exact (commande « titre »)
@pytest.fixture(scope='module')
def titres(monde):
    """La table des titres du petit monde, construite par l'étape titres (« Titre é 0 » … « Titre é 899 »)."""
    L, ix = monde.L, monde.m.index
    L._FICHES.clear()
    L.etape_titres(None, ix.etat, None, None, SimpleNamespace(fils=1))
    ix.titres = L.Titres(L.etat_titres(ix.etat))
    yield ix.titres
    ix.titres = None


def test_titre_exact(monde, titres, monkeypatch):
    def interdit(*a, **k):
        raise AssertionError('« titre » ne doit lire aucun modèle')
    monkeypatch.setattr(monde.M.Moteur, 'lire_textes', interdit)
    r = monde.demander(commande='titre', textes=['Titre é 12', ' TITRE - e, 12. ', 'Titre é 12 bis', '?!'])
    a, b, c, d = r['requetes']
    fiche = {x: v for x, v in monde.demander(commande='point', id=nom_de(monde.ref, 'oa', 12))['point'].items()
             if x not in ('score', 'cellule', 'ligne', 'type', 'source', 'ligne_source', 'code')}
    assert (a['trouve'], a['nombre'], a['resultats']) == (True, 1, [dict(fiche, lettre_a_lettre=True)])
    assert b['resultats'] == [dict(fiche, lettre_a_lettre=False)]
    assert all((x['trouve'], x['nombre'], x['resultats']) == (False, 0, []) for x in (c, d))
    assert 'Rien de trouvé ne prouve pas' in r['lecture'] and 'recherche' not in r
    court = monde.demander(commande='titre', textes=['Titre é 12'], champs=['titre'])
    assert court['requetes'][0]['resultats'] == [{'id': fiche['id'], 'titre': 'Titre é 12'}]


def test_titre_porte_par_plusieurs_publications(monde, titres, monkeypatch):
    """Identique au signe près d'abord, puis les plus citées ; k borne la liste, pas le nombre ; une clé partagée par un
    autre titre (empreinte raccourcie) est écartée à la relecture."""
    vrai = monde.m.index.fiches.lire
    faux = {5: 'Même Titre', 6: 'même titre', 7: 'Un autre titre', 8: 'MEME TITRE'}
    monkeypatch.setattr(monde.m.index.fiches, 'lire', lambda L: {l: dict(x, titre=faux.get(l, x['titre'])) for l, x in vrai(L).items()})
    monkeypatch.setattr(monde.m.index, 'titres', SimpleNamespace(lignes=lambda cle, n: np.array([5, 7, 8, 6])))
    ids = [nom_de(monde.ref, 'oa', l) for l in (6, 5, 8)]
    r = monde.demander(commande='titre', textes=['même titre'])['requetes'][0]
    assert ([x['id'] for x in r['resultats']], r['nombre']) == (ids, 3)
    assert [x['lettre_a_lettre'] for x in r['resultats']] == [True, False, False]
    r = monde.demander(commande='titre', textes=['même titre'], k=1)['requetes'][0]
    assert ([x['id'] for x in r['resultats']], r['nombre']) == (ids[:1], 3)


def test_titre_sans_table_et_avec_filtre(monde, monkeypatch):
    monkeypatch.setattr(monde.m.index, 'titres', None)
    with pytest.raises(ValueError, match='pas de table des titres'):
        monde.demander(commande='titre', textes=['Titre é 12'])
    for filtre in ({'cat': ['energie']}, {'annee_min': 2020}, {'richesse_min': 3}, {'par': 'cat'}):
        with pytest.raises(ValueError, match='sans filtre'):
            monde.M.valider({'commande': 'titre', 'textes': ['x'], **filtre})
    a = monde.M.analyser(['titre', 'Un titre', '--k', '3'])
    assert monde.M.valider(monde.M.demande_depuis(a))['k'] == 3


# ---------------------------------------------------------------- requête adaptée (chercher)
class FauxEleve:
    """L'élève du petit monde : un vecteur tiré du texte."""

    def lire_jetons(self, X, T=None, lot=4096):
        import torch
        assert np.asarray(T).shape == (len(X), 3)
        return torch.from_numpy(np.stack([np.random.default_rng(int(x)).normal(size=4) for x in X]).astype(np.float32))


@pytest.fixture
def adapte(monde, tmp_path, monkeypatch):
    """Pose un adaptateur de matrice W (ou le retire) ; élève et fichiers du petit monde."""
    import torch  # noqa: F401
    import eleve
    M = monde.M
    monkeypatch.setattr(M, 'F_ELEVE_PT', str(tmp_path / 'eleve.pt'))
    monkeypatch.setattr(M, 'F_ADAPT', str(tmp_path / 'adaptateur.npz'))
    open(M.F_ELEVE_PT, 'w').write('poids')
    monkeypatch.setattr(eleve, 'jetons', lambda tok, textes: np.array([sum(map(ord, x)) for x in textes]))
    monkeypatch.setattr(M.Moteur, 'eleve', lambda self: (FauxEleve(), None, np.zeros(6, np.int64)))
    monkeypatch.setattr(monde.m, '_adapt', None)

    def poser(W, **autres):
        np.savez(M.F_ADAPT, W=W.astype(np.float32), **dict({'reduction': monde.m.red.empreinte, 'eleve': M.date_fichier(M.F_ELEVE_PT),
                                                            'carte': M.date_fichier(M.F_CARTE)}, **autres))
        monde.m._adapt = None
    return poser


def oppose(monde):
    """Adaptateur qui rend l'opposé de la requête d'origine : facile à reconnaître dans les résultats."""
    return np.concatenate([-monde.m.red.V, np.zeros((5, D), np.float32)])


def test_requete_adaptee_pour_oa_seulement(monde, adapte):
    adapte(oppose(monde))
    t = 'a sudden shortage'
    z = monde.m.red.reduire(monde.m.torch, monde.m.lire_textes([t])).numpy()[0]
    grand = lambda *c: monde.demander(commande='chercher', textes=[t], k=9, richesse_min=0, couche=list(c), requete='grand')        # noqa: E731
    adaptee = lambda *c: monde.demander(commande='chercher', textes=[t], k=9, richesse_min=0, couche=list(c), requete='adaptee')    # noqa: E731
    memes(grand('oa')['requetes'][0]['resultats'], reference(monde.M, monde.ref, z, 9, {}, ['oa']))
    r = adaptee('oa')
    memes(r['requetes'][0]['resultats'], reference(monde.M, monde.ref, -z, 9, {}, ['oa']))
    assert r['requete']['forme'] == 'adaptee' and grand('oa')['requete']['forme'] == 'grand'
    r = adaptee('sujets', 'moissons')                           # codes du grand modèle : requête telle quelle
    assert r['requetes'] == grand('sujets', 'moissons')['requetes'] and 'requete' not in r
    q = adaptee('moissons', 'sujets', 'oa')['requetes'][0]       # trois couches : trois listes, chacune avec sa version de la requête
    memes(q['resultats'], reference(monde.M, monde.ref, -z, 9, {}, ['oa']))
    assert list(q['autres_couches']) == ['sujets', 'moissons']
    for c, l in q['autres_couches'].items():
        memes(l, reference(monde.M, monde.ref, z, 5, {}, [c]))   # cinq au plus : --couche en rend davantage


def test_adaptateur_absent_ou_fait_pour_autre_chose(monde, adapte):
    t = {'commande': 'chercher', 'textes': ['x'], 'couche': ['oa'], 'requete': 'adaptee'}
    attendu = monde.demander(**dict(t, requete='grand'))['requetes']
    r = monde.demander(**t)
    assert r['requetes'] == attendu and r['requete']['forme'] == 'grand' and 'pas d\'adaptateur' in r['requete']['raison']
    for cle in ('reduction', 'eleve', 'carte'):
        adapte(oppose(monde), **{cle: 'autre'})
        r = monde.demander(**t)
        assert r['requetes'] == attendu and r['requete']['forme'] == 'grand' and cle in r['requete']['raison']
    with pytest.raises(ValueError, match='requete'):
        monde.M.valider(dict(t, requete='autre'))


def test_construire_l_adaptateur(monde, adapte, tmp_path, monkeypatch):
    """Vecteurs de titres = image linéaire du code de la publication (plus un bruit) : l'adaptateur la défait, et chaque titre
    retrouve sa publication ; il ne vaut que pour cette réduction, cet élève et cette carte."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    import torch
    M, ref = monde.M, monde.ref['oa']
    os.makedirs(tmp_path / 'brut' / 'openalex' / 'works')
    pq.write_table(pa.table({'id': ['W%d' % x for x in ref['id']], 'titre': ref['titres']}), tmp_path / 'brut' / 'openalex' / 'works' / 'x')
    g = np.random.default_rng(1)
    melange, rang = g.normal(size=(D, 16)), {t: i for i, t in enumerate(ref['titres'])}
    bruit = 0.02 * g.normal(size=(N, 16))
    lire = lambda self, textes: torch.from_numpy(np.stack([ref['z'][rang[t]] @ melange + bruit[rang[t]] for t in textes]).astype(np.float32))   # noqa: E731
    monkeypatch.setattr(M.Moteur, 'lire_textes', lire)
    monkeypatch.setattr(M, 'RACINE', str(tmp_path))
    monkeypatch.setattr(M, 'MOTEUR', monde.dossier)
    monkeypatch.setattr(M, 'TITRES_ADAPT_MIN', 200)
    monkeypatch.setattr(M, 'note', lambda *x: None)
    M.adaptateur_cmd(SimpleNamespace(n=850, processeur=True))
    monde.m._adapt = None
    assert monde.m.adaptateur()[1] is None
    z = np.load(M.F_ADAPT)
    riches = int((np.asarray(monde.m.index.richesse_lignes) >= 2 * M.RICHESSE_PISTE).sum())     # seuls les titres riches servent
    n = min(850, riches)
    assert z['cos_tenu'] > 0.99 > 0.9 > z['cos_avant'] and int(z['n']) == n - 100 and z['W'].shape == (16 + 4 + 1, D)
    pris = [0, 7, 450, 899]
    r = monde.demander(commande='chercher', textes=[ref['titres'][i] for i in pris], k=5, couche=['oa'], richesse_min=0, requete='adaptee')
    assert all(nom_de(monde.ref, 'oa', i) in [x['id'] for x in q['resultats']] for i, q in zip(pris, r['requetes']))
    assert open(os.path.join(monde.dossier, 'adaptateur.log'), encoding='utf-8').read().count('appris sur %d titres, 100 tenus' % (n - 100)) == 1


@pytest.fixture
def deux_lectures(monde, adapte, monkeypatch):
    """La version oa du texte « S<i> » devient celle de « S<i+1> » : chaque commande doit lire la bonne version par couche."""
    adapte(oppose(monde))
    m = monde.m

    def adaptee(X, textes):
        return m.red.reduire(m.torch, m.lire_textes(['=S%d' % (int(t[2:]) + 1) for t in textes])).float()
    monkeypatch.setattr(m, 'requete_adaptee', adaptee)
    return monde


def test_le_seuil_de_presence_suit_la_lecture(deux_lectures):
    """0,88 pour une idée lue par la requête adaptée (tout le monde y dépasse 0,6), 0,6 sinon ; un seuil demandé est gardé."""
    seuil = lambda **d: deux_lectures.demander(commande='mesurer', textes=['=S4'], k=3, n=20, couche=['oa'], **d)['mesures'][0]['presence']['seuil']   # noqa: E731
    assert (seuil(), seuil(requete='grand'), seuil(seuil=0.3)) == (0.88, 0.6, 0.3)


def test_une_idee_sans_rien_de_proche_est_peut_etre_neuve(deux_lectures, monkeypatch):
    monkeypatch.setattr(deux_lectures.m, '_mots', MotsFaux({}))
    etat = lambda **d: deux_lectures.demander(commande='mesurer', textes=['=S4'], k=3, n=20, couche=['oa'], **d)['mesures'][0]   # noqa: E731
    r = etat()
    meilleur = r['presence']['meilleur_centre']
    for seuil, attendu in ((meilleur + 0.001, 'peut-être neuve'), (meilleur - 0.001, 'indécis')):
        monkeypatch.setitem(deux_lectures.M.SEUIL_PRESENCE, 'adaptee', seuil)
        assert etat()['couverture']['etat'] == attendu
    monkeypatch.setitem(deux_lectures.M.SEUIL_PRESENCE, 'adaptee', 2.0)
    assert etat(requete='grand')['couverture']['etat'] == 'indécis'


def test_peut_etre_neuve_demande_moins_de_45_pour_cent_des_mots(deux_lectures, monkeypatch):
    """Rien de proche par le sens, mais un titre trouvé par les mots en porte 50 % : indécis, ni « connue » (60 %) ni « peut-être neuve »."""
    ref = deux_lectures.ref
    monkeypatch.setattr(deux_lectures.m, '_index_mots', IndexMotsFaux(len(ref['oa']['d'])))
    monkeypatch.setitem(deux_lectures.M.SEUIL_PRESENCE, 'adaptee', 2.0)
    for part, attendu in ((0.44, 'peut-être neuve'), (0.5, 'indécis'), (0.6, 'connue')):
        monkeypatch.setattr(deux_lectures.m, '_mots', MotsFaux(dict.fromkeys(ref['oa']['titres'], part)))
        c = deux_lectures.demander(commande='mesurer', textes=['=S4'], k=3, n=20, couche=['oa'])['mesures'][0]['couverture']
        assert (c['etat'], c['voies']) == (attendu, 'sens et mots')


SANS = {'richesse_min': 0}


def sans_texte(r):
    """Les nombres d'une réponse, sans ce qui dit la forme de la requête ni le texte demandé."""
    if isinstance(r, dict):
        return {k: sans_texte(v) for k, v in r.items() if k not in ('requete', 'lecture', 'durees', 'texte', 'element', 'probleme', 'position')}
    return [sans_texte(x) for x in r] if isinstance(r, list) else r


@pytest.mark.parametrize('dem, cle, texte', [
    ({'commande': 'mesurer', 'k': 5, 'n': 40, 'd_centre': 0.6, 'seuil': 0.6, **SANS}, 'textes', ['=S%d']),
    ({'commande': 'chercher', 'k': 12, **SANS}, 'textes', ['=S%d']),
    ({'commande': 'ponts', 'k': 2, 'd_min': 0.3, 'cites_min': 0, 'chaines': 2, **SANS}, 'textes', ['=S%d'])])
def test_chaque_couche_lit_sa_version(deux_lectures, dem, cle, texte):
    """Une couche à la fois : oa voit la requête adaptée (ici le texte d'après), les moissons la requête telle quelle."""
    def demander(i, couche, **autres):
        d = dict(dem, couche=[couche], **autres)
        d[cle] = [x % i for x in texte]
        r = deux_lectures.demander(**d)
        if dem['commande'] == 'ponts':                          # les chaînes traversent toujours oa : essai suivant
            for c in r['requetes'][0]['candidats']:
                c.pop('chaine', None)
        return r
    for couche, vu in (('oa', 5), ('moissons', 4)):
        a, b = demander(4, couche), demander(vu, couche, requete='grand')
        assert sans_texte(a) == sans_texte(b)
        if couche == 'oa':
            assert a['requete'] == {'forme': 'adaptee'} and b['requete'] == {'forme': 'grand'}
            assert 'requête adaptée' in a['lecture'] and 'requête adaptée' not in b['lecture']
        else:
            assert 'requete' not in a and 'requête adaptée' not in a['lecture']


@pytest.mark.parametrize('depart', ['=S20', 'W', 'M'])
def test_chemin_lit_la_version_de_chaque_etape(deux_lectures, depart):
    monde, ref = deux_lectures, deux_lectures.ref
    a = {'=S20': '=S20', 'W': nom_de(ref, 'oa', 10), 'M': nom_de(ref, 'moissons', 3)}[depart]
    r = monde.demander(commande='chemin', depart=a, arrivee='=S8', cites_min=0, richesse_min=0)
    ch, z = r['chemin'], ref['sujets']['z']
    A = {'=S20': (z[21], z[20]), 'W': (ref['oa']['z'][10],) * 2, 'M': (ref['moissons']['z'][3],) * 2}[depart]     # (pour oa, pour les autres)
    B = (z[9], z[8])
    pts = []
    for e in ch['etapes'][1:-1]:
        nom = {'W': 'oa', 'M': 'moissons'}[e['id'][0]]
        pts.append((nom, ref[nom]['z'][list(ref[nom]['id']).index(int(e['id'][1:]))]))
    assert pts
    v = lambda nom: 0 if nom == 'oa' else 1                      # noqa: E731
    forces = [A[v(pts[0][0])] @ pts[0][1]] + [p @ q for (_, p), (_, q) in zip(pts, pts[1:])] + [pts[-1][1] @ B[v(pts[-1][0])]]
    assert [x['force'] for x in ch['maillons']] == pytest.approx([float(x) for x in forces], abs=TOL)
    direct = 1 if depart == 'M' else 0
    assert ch['force_directe'] == pytest.approx(float(A[direct] @ B[direct]), abs=TOL) and r['requete'] == {'forme': 'adaptee'}


def test_un_centre_choisi_reste_lu_tel_quel(deux_lectures):
    a, b = (deux_lectures.demander(commande='centre', centre='=S4')['centre']['vecteur'] for _ in range(2))
    assert a == b == pytest.approx(deux_lectures.ref['sujets']['z'][4].tolist(), abs=TOL)


def test_une_seule_lecture_pour_le_moteur_et_le_langage(deux_lectures):
    """Parité sans service : langage.Briques sur le même moteur rend les mêmes listes que chercher, mesurer, ponts et chemin."""
    import langage as LG
    monde, m = deux_lectures, deux_lectures.m
    b = LG.Briques.__new__(LG.Briques)
    b.torch, b.M, b.m, b.dev, b.D, b.preuve, b.derniers_ecartes = m.torch, monde.M, m, m.dev, D, ['oa'], 0
    noms = lambda cles: b.ids(np.asarray(cles, np.int64))        # noqa: E731
    t, p = '=S4', '=S12'
    zt, zp = b.lire([t, p])
    assert zt.shape == (2, D)
    r = monde.demander(commande='chercher', textes=[t], k=15, couche=b.preuve, **SANS)['requetes'][0]['resultats']
    cles, sc = b.chercher(b.pile([zt]), 15, {}, False, 'index')[0]
    assert noms(cles) == [x['id'] for x in r] and sc.tolist() == pytest.approx([x['score'] for x in r], abs=TOL)
    assert b.ressemblance(cles, zt).tolist() == pytest.approx(sc.tolist(), abs=0.01)     # rank, why : le code du point y est renormé
    cand = monde.demander(commande='ponts', textes=[p], mecanismes=[t], k=2, d_min=0.3, cites_min=0, chaines=0, couche=b.preuve, **SANS)['requetes'][0]['candidats']
    cles = np.array([b.cle_de_id(x['id']) for x in cand])
    assert b.ressemblance(cles, zp).tolist() == pytest.approx([x['ressemblance_probleme'] for x in cand], abs=TOL)
    for c, x, liste in zip(cles, cand, b.ponts(b.vecteurs(cles), zp)):
        assert [y for y in liste if y[0] != c][0][1] == pytest.approx(x['pont']['force'], abs=TOL)
    ch = monde.demander(commande='chemin', depart=t, arrivee=p, cites_min=0, **SANS)['chemin']
    cles, brut = b.chaine(zt, zp, [], cites_min=0)
    assert noms(cles) == [x['id'] for x in ch['etapes'][1:-1]] and brut['directe'] == pytest.approx(ch['force_directe'], abs=TOL)
    point = b.vecteurs([b.cle_de_id('S7')])[0]                    # un point et un texte dans la même recherche groupée
    res = b.chercher(b.pile([point, zt]), 5, {}, False, 'exact')
    assert noms(res[0][0]) == noms(b.chercher(b.pile([point]), 5, {}, False, 'exact')[0][0])
    assert b.vecteur_centre(zt).tolist() == zt[1].tolist() and b.vecteur_centre(point) is not None


# ---------------------------------------------------------------- rien hors du dossier temporaire
def clone_neuf(tmp_path, *essais):
    """Un clone neuf du dépôt, sans brut/ : les programmes, les réglages et les fichiers d'essais demandés."""
    clone = tmp_path / 'clone'
    (clone / 'cosmos' / 'tests').mkdir(parents=True)
    source = os.path.dirname(ICI)
    for f in os.listdir(source):
        if f.endswith(('.py', '.json')):
            shutil.copy(os.path.join(source, f), str(clone / 'cosmos'))
    for f in essais:
        shutil.copy(os.path.join(ICI, f), str(clone / 'cosmos' / 'tests'))
    return clone


def dans(clone, *mots):
    """Lance python dans le clone ; rend ce qu'il écrit, et échoue s'il échoue."""
    r = subprocess.run([sys.executable, '-B', *mots], cwd=str(clone), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    return r.stdout


def test_les_essais_du_moteur_ne_creent_pas_brut(tmp_path):
    """Défaut réparé (22/12/2026) : dans un clone neuf, lancer les essais créait un dossier vide brut/_cosmos (outils.py le
    créait dès son import). Un clone neuf est refait ici, et ses essais sont chargés dans un autre processus."""
    clone = clone_neuf(tmp_path, 'conftest.py', 'test_moteur.py', 'test_liens.py', 'test_langage.py')
    ecrit = dans(clone, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '--basetemp', str(tmp_path / 'base'), 'cosmos/tests',
                 '-k', 'morceaux or cellules or peut_etre_neuve or format')
    assert ' passed' in ecrit
    assert sorted(x.name for x in clone.iterdir()) == ['cosmos']


def test_importer_un_programme_ne_cree_aucun_dossier(tmp_path):
    """Importer n'écrit rien : le dossier de travail brut/_cosmos n'est créé qu'au premier écrit. Le premier programme qui
    recrée brut/ à son import est nommé."""
    clone = clone_neuf(tmp_path)
    dans(clone, '-c', "import os, sys; sys.path.insert(0, 'cosmos')\n"
                      "for m in 'outils moteur liens langage langage_banc carte eleve tuiles dedoublonner essai_methode ecrivain ecrivain_nuit liens_reels predicteur'.split():\n"
                      "    __import__(m); assert not os.path.exists('brut'), m + ' crée brut/ à son import'")
    assert sorted(x.name for x in clone.iterdir()) == ['cosmos']


def test_le_dossier_de_travail_est_cree_au_premier_ecrit(tmp_path):
    """Dans un clone neuf, les deux chemins qui écrivent d'abord à la racine de brut/_cosmos : base() (dedoublonner.py et
    eleve.py y écrivent ensuite) et les vecteurs des sujets (carte.py)."""
    debut = "import os, sys; sys.path.insert(0, 'cosmos'); import numpy as np, carte, outils\n"
    for k, suite in enumerate(["con = outils.base(); con.sql(\"COPY (SELECT 1 AS a) TO '%s/x.parquet' (FORMAT parquet)\" % outils.CACHE.replace(chr(92), '/'))\n"
                               "assert os.path.getsize('brut/_cosmos/x.parquet')",
                               "class Faux:\n    def plonger(self, textes, lot): return np.ones((len(textes), 1024), dtype=np.float16)\n"
                               "s = [dict(nom='a', texte='b', champ='c', domaine='d')] * 2; carte.texte_sujet = lambda s: s['nom']\n"
                               "assert carte.vecteurs_sujets(s, Faux()).shape == (2, 1024)\n"
                               "assert sorted(os.listdir('brut/_cosmos')) == ['vecteurs.json', 'vecteurs.npy']"]):
        dans(clone_neuf(tmp_path / str(k)), '-c', debut + suite)


def test_le_service_ne_passe_pas_par_un_mandataire(monkeypatch):
    """La demande au service de cette machine va droit à lui : un mandataire réglé sur la machine la lirait, ou ne saurait pas la porter."""
    import moteur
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
        assert moteur.demander({'commande': 'centre'}, service.server_port) == {'de': 'service'}
    finally:
        for s in service, mandataire:
            s.shutdown()
            s.server_close()
    assert recus == {'service': 1, 'mandataire': 0}

# -*- coding: utf-8 -*-
"""Tests de cosmos/liens.py : formats (aller-retour, octets exacts), construction complète sur un petit jeu, reprises,
index et graphe contre un calcul exact, valeurs exactes sur moteur_essai.
« Défaut réparé » : trouvé à la relecture du 21/12/2026, corrigé le même jour ; le test garde le comportement voulu.
Ceux de la deuxième lecture (2c0f2a6), réparés le 22/12/2026, sont à la fin.

La construction demande la carte graphique : ici un faux module torch remplace « cuda » par « cpu » (mêmes calculs, en
demi-précision, sur le processeur). Tout est écrit dans des dossiers temporaires, jamais dans brut/.
"""
import collections
import contextlib
import gc
import itertools
import json
import math
import os
import shutil
import time
import types

import numpy as np
import pytest

torch = pytest.importorskip('torch')
pytest.importorskip('zstandard')
import liens as L  # noqa: E402
import moteur as M  # noqa: E402

pytestmark = pytest.mark.filterwarnings('ignore')
N, D, TAILLE, C_PETIT = 1500, 8, 40, 38
ARGS = types.SimpleNamespace(iterations=6, taille=None, sondes=None, fils=2, limite=None, etapes=None)
RANGES = ['ordre', 'rang', 'tri_code', 'tri_d', 'tri_cat', 'tri_an', 'tri_cites', 'groupe_debut', 'groupe_nq', 'groupe_cat', 'groupe_cat_q',
          'groupe_an', 'groupe_d', 'groupe_theme', 'groupe_theme_part', 'groupe_reps']


# ---------------------------------------------------------------- appui : un petit monde sur le processeur
class FauxTorch:
    """torch, mais device='cuda' devient 'cpu'."""

    def __init__(self):
        self.cuda = types.SimpleNamespace(synchronize=lambda: None, is_available=lambda: True)

    def __getattr__(self, nom):
        v = getattr(torch, nom)
        if nom not in ('empty', 'zeros', 'full', 'arange', 'randint'):
            return v
        return lambda *a, **k: v(*a, **{x: ('cpu' if x == 'device' else y) for x, y in k.items()})


class FauxRed:
    """Une réduction sans échelle : code / 127 ≈ vecteur."""
    D, normaliser = D, True
    echelle = np.ones(D, np.float32)

    def decoder(self, _, codes, exact=False):
        return torch.nn.functional.normalize(codes.float(), dim=-1)

    def requete(self, _, Z):
        return Z


def jeu(n=N, graine=0):
    """Colonnes d'une petite couche oa : douze amas de points, tous les attributs tirés au hasard."""
    r = np.random.default_rng(graine)
    x = r.normal(size=(12, D))[r.integers(0, 12, n)] + 0.45 * r.normal(size=(n, D))
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    return {'code': np.round(x * 127).astype(np.int8), 'd': r.integers(0, 65536, n).astype('<u2'), 'cat': r.integers(0, 8, n).astype('u1'),
            'an': np.where(r.random(n) < .1, 0, r.integers(100, 157, n)).astype('u1'), 'cites': r.integers(0, 60, n).astype('u1'),
            'theme': r.integers(0, 5, n).astype('<u2')}


def pointer(mp, moteur):
    """Toutes les constantes de chemin vers ce dossier de moteur."""
    moteur = str(moteur)
    liens = os.path.join(moteur, 'liens')
    for objet, nom, valeur in ((M, 'MOTEUR', moteur), (M, 'F_RED', os.path.join(moteur, 'reduction.npz')), (M, 'F_THEMES', os.path.join(moteur, 'themes.json')),
                               (M, 'PLACES', os.path.join(moteur, 'places')), (L, 'DOSSIER', liens), (L, 'F_ETAT', os.path.join(liens, 'etat.json')),
                               (L, 'F_MANIFESTE', os.path.join(liens, 'manifeste.json')), (L, 'dire', lambda *x: None), (L, 'note', lambda *x: None),
                               (L, 'TEMP', os.path.join(moteur, '_temporaire')), (L, 'F_JOURNAL', os.path.join(moteur, 'liens.log'))):
        mp.setattr(objet, nom, valeur)
    mp.setattr(torch.Tensor, 'cuda', lambda t, *a, **k: t)


def monde(mp, dossier, cols, signature='essai', taille=TAILLE):
    """Dossier neuf ou déjà rempli, prêt pour une construction de ces colonnes ; rend l'état initial (celui de construire)."""
    pointer(mp, dossier)
    os.makedirs(os.path.join(dossier, 'liens'), exist_ok=True)
    with open(M.F_THEMES, 'w', encoding='utf-8') as f:
        json.dump({'noms': [None, 'a', 'b', 'c', 'd']}, f)
    mp.setattr(L, 'centre_defaut', lambda t, red: np.eye(D, dtype=np.float32)[0])
    mp.setattr(L, 'POINTS_SEAU', 400)
    mp.setattr(L, 'MORCEAU', 500)
    n = len(cols['code'])
    os.makedirs(os.path.join(dossier, 'oa'), exist_ok=True)
    np.save(os.path.join(dossier, 'oa', 'id.npy'), 10 ** 9 - np.arange(n, dtype=np.uint64))             # numéros W : à l'envers des lignes
    etat = {'signature': signature, 'n': n, 'D': D, 'C': max(2, round(n / taille)), 'K': L.K, 'sondes': L.SONDES, 'taille_visee': taille,
            'seuil_qualite': int(M.octet_cites(M.CITES_PISTE)), 'cites_piste': M.CITES_PISTE, 'etapes': {}}
    L.ecrire_etat(etat)
    return etat


def etapes(etat, cols, *noms):
    for nom in noms:
        getattr(L, 'etape_' + nom)(FauxTorch(), etat, FauxRed(), cols, ARGS)


@pytest.fixture(scope='module')
def modele(tmp_path_factory):
    """Un petit index construit une fois (kmeans, ranger, graphe, graphe2, manifeste) : ne pas y écrire, le copier."""
    d = tmp_path_factory.mktemp('moteur')
    cols = jeu()
    with pytest.MonkeyPatch.context() as mp:
        etat = monde(mp, d, cols)
        mp.setattr(L, 'LISTE2', 34)
        mp.setattr(L, 'CHOIX2', 12)
        etapes(etat, cols, 'kmeans', 'ranger', 'graphe', 'graphe2', 'manifeste')
    return d, cols


@pytest.fixture
def petit(modele, monkeypatch):
    pointer(monkeypatch, modele[0])
    return modele[1]


@pytest.fixture
def copie(modele, tmp_path, monkeypatch):
    shutil.copytree(modele[0], tmp_path / 'moteur')
    pointer(monkeypatch, tmp_path / 'moteur')
    return modele[1]


def moteur_faux():
    return types.SimpleNamespace(torch=torch, dev='cpu', cuda=False, red=FauxRed(), service=False)


def vecteurs(codes, echelle=1.0):
    z = np.asarray(codes).astype(np.float32) * echelle
    return z / np.linalg.norm(z, axis=1, keepdims=True)


class Coupure(Exception):
    pass


def couper_puis_reprendre(mp, etat, cols, etape, appel):
    """L'étape est coupée juste avant sa n-ième écriture de l'état (fichiers déjà écrits), puis relancée. Rend vrai si coupée."""
    vrai, fait = L.ecrire_etat, [0]

    def ecrire(e):
        fait[0] += 1
        if fait[0] == appel:
            raise Coupure
        vrai(e)
    mp.setattr(L, 'ecrire_etat', ecrire)
    coupee = False
    try:
        etapes(etat, cols, etape)
    except Coupure:
        coupee = True
    gc.collect()                                                # fichiers mappés de l'étape coupée : rendus à Windows
    mp.setattr(L, 'ecrire_etat', vrai)
    etapes(L.lire_etat(), cols, etape)
    return coupee


# ---------------------------------------------------------------- petites fonctions et codage du graphe
def test_plages():
    assert L.plages([10, 5, 7, 0], [3, 0, 2, 1]).tolist() == [10, 11, 12, 7, 8, 0]
    assert L.plages([], []).tolist() == []
    assert L.plages([3], [0]).tolist() == []
    assert L.plages([2 ** 33], [2]).tolist() == [2 ** 33, 2 ** 33 + 1]


def test_largeur_bits():
    x = [0, 1, 2, 3, 4, 255, 256, 2 ** 31 - 1, 2 ** 31, 2 ** 32 - 1, 2 ** 32]
    assert L.largeur_bits(x).tolist() == [1, 1, 2, 2, 3, 8, 9, 31, 32, 32, 33]


def test_encoder_octets_exacts():
    """Le format écrit sur le disque : valeurs triées, écarts, largeur commune par point, bits de poids fort d'abord."""
    w, o = L.encoder(np.arange(16)[None, ::-1])                 # écarts 0, 1, 1, … : 1 bit chacun
    assert (w.tolist(), o.tolist()) == ([1], [0x7F, 0xFF])
    w, o = L.encoder(np.full((1, 16), 5))                       # 5 puis des écarts nuls : 3 bits, 6 octets
    assert (w.tolist(), o.tolist()) == ([3], [0b10100000, 0, 0, 0, 0, 0])
    w, o = L.encoder(np.array([[2 ** 32 - 1] * 16]))            # la plus grande valeur possible : 32 bits
    assert (w.tolist(), o.tolist()) == ([32], [255] * 4 + [0] * 60)
    w, o = L.encoder(np.array([[0] * 16, [1] + [300] * 15]))    # deux points à la suite : 2 puis 18 octets
    assert w.tolist() == [1, 9] and len(o) == 20 and o[:2].tolist() == [0, 0]
    assert (w.dtype, o.dtype) == (np.uint8, np.uint8)


def test_encoder_decoder_aller_retour():
    r = np.random.default_rng(1)
    for kk in (16, 5):                                          # 5 valeurs : octets pas toujours pleins
        V = np.concatenate([r.integers(0, 2 ** b, (7, kk)) for b in range(1, 33)] + [np.zeros((2, kk), np.int64)])
        V = V[r.permutation(len(V))]
        w, o = L.encoder(V)
        tailles = (kk * w.astype(np.int64) + 7) // 8
        assert len(o) == tailles.sum()
        debuts = np.cumsum(tailles) - tailles
        assert np.array_equal(L.decoder_octets(w, debuts, o, kk), np.sort(V, axis=1))
        assert np.array_equal(L.decoder_octets(w[-1:], debuts[-1:], o, kk), np.sort(V[-1:], axis=1))   # dernier point seul
    assert L.decoder_octets(np.zeros(0, np.uint8), np.zeros(0, np.int64), o, 16).shape == (0, 16)


@pytest.mark.parametrize('n', [1, 63, 64, 65, 128, 200])
def test_debuts_des_blocs(n, tmp_path, monkeypatch):
    """graphe_blocs et octets_graphe : vrais débuts de chaque point, y compris au bord des blocs de 64 et à la fin."""
    pointer(monkeypatch, tmp_path)
    os.makedirs(L.DOSSIER)
    w = np.random.default_rng(n).integers(1, 33, n).astype(np.uint8)
    L.sauver('largeur_essai', w)
    vrais = np.concatenate([[0], np.cumsum((16 * w.astype(np.int64) + 7) // 8)])
    blocs = L.blocs_graphe('largeur_essai', n)
    assert blocs.tolist() == [int(vrais[min(n, j * 64)]) for j in range(-(-n // 64) + 1)]
    assert [L.octets_graphe(blocs, w, p) for p in range(n + 1)] == vrais.tolist()


def test_graphe_ecrit_a_la_main(tmp_path, monkeypatch):
    """Un graphe de 130 points en 5 groupes (deux vides) écrit octet par octet, relu par Graphe : premier et dernier
    point, bord de bloc, ordre quelconque, demande vide."""
    pointer(monkeypatch, tmp_path)
    os.makedirs(L.DOSSIER)
    debut = np.array([0, 50, 50, 129, 129, 130])                # groupes 1 et 3 vides, groupe 4 d'un seul point
    gv = np.array([[c] + [x for x in (4, 0, 2, 1, 3) if x != c] for c in range(5)], np.int32)
    n, tailles = 130, np.diff(debut)
    r = np.random.default_rng(0)
    voisins = np.stack([np.sort(r.choice(np.delete(np.arange(n), p), 16, replace=False)) for p in range(n)])
    V = np.zeros((n, 16), np.int64)
    for p in range(n):
        c = np.searchsorted(debut, p, 'right') - 1
        suite = L.plages(debut[gv[c]], tailles[gv[c]])          # place d'un point dans la suite des groupes candidats de c
        V[p] = [np.flatnonzero(suite == q)[0] for q in voisins[p]]
    w, o = L.encoder(V)
    L.ecrire_etat({'K': 16, 'n': n, 'etapes': {}})
    for nom, x in (('groupe_debut', debut), ('groupe_voisins', gv), ('graphe_largeur', w)):
        L.sauver(nom, x)
    L.sauver('graphe_blocs', L.blocs_graphe('graphe_largeur', n))
    o.tofile(L.fichier('graphe', '.bin'))
    for en_ram in (False, True):
        g = L.Graphe(en_ram=en_ram)
        assert np.array_equal(np.sort(g.voisins(np.arange(n)), axis=1), voisins)
        ordre = np.array([129, 0, 64, 63, 128, 127, 64, 49, 50])
        assert np.array_equal(np.sort(g.voisins(ordre), axis=1), voisins[ordre])
        assert g.voisins(np.zeros(0, np.int64)).shape == (0, 16)
        assert g.groupe(np.array([0, 49, 50, 128, 129])).tolist() == [0, 0, 2, 2, 4]
        del g


# ---------------------------------------------------------------- construction d'un petit index, contre un calcul exact
def test_rangement(petit):
    e = L.lire_etat()
    n, C = e['n'], e['C']
    assert (n, C, e['D'], e['K']) == (N, C_PETIT, D, 16) and len(e['etapes']['kmeans']['seaux']) > 3
    ordre, rang = L.ouvrir('ordre')[:].astype(np.int64), L.ouvrir('rang')[:]
    assert np.array_equal(np.sort(ordre), np.arange(n)) and np.array_equal(rang[ordre], np.arange(n))
    for c in L.TRI:
        assert np.array_equal(L.ouvrir('tri_' + c)[:], petit[c][ordre]), c
    debut = L.ouvrir('groupe_debut')[:]
    d, q = L.ouvrir('tri_d')[:].astype(int), L.ouvrir('tri_cites')[:] >= e['seuil_qualite']
    themes = petit['theme'][ordre]
    Z, centres = vecteurs(L.ouvrir('tri_code')[:]), L.ouvrir('groupe_centre')[:]
    t = {x: L.ouvrir('groupe_' + x)[:] for x in ('nq', 'cat', 'cat_q', 'an', 'd', 'theme', 'theme_part', 'reps')}
    assert np.allclose(np.linalg.norm(centres, axis=1), 1, atol=1e-5)
    for c in range(C):
        a, b = debut[c], debut[c + 1]
        nq = int(q[a:b].sum())
        assert t['nq'][c] == nq and q[a:a + nq].all()           # la qualité d'abord, puis d croissant
        assert (np.diff(d[a:a + nq]) >= 0).all() and (np.diff(d[a + nq:b]) >= 0).all()
        cat = L.ouvrir('tri_cat')[a:b]
        assert t['cat'][c].tolist() == np.bincount(cat, minlength=8).tolist()
        assert t['cat_q'][c].tolist() == np.bincount(cat[:nq], minlength=8).tolist()
        an = np.sort([x for x in L.ouvrir('tri_an')[a:b] if x])
        assert t['an'][c].tolist() == [int(an[int(len(an) * f)]) if len(an) else 0 for f in (.25, .5, .75)]
        if b == a:
            assert (t['reps'][c] == 0xFFFFFFFF).all()
            continue
        assert t['d'][c] == round(float(d[a:b].mean()))
        eff = np.bincount(themes[a:b], minlength=5)
        eff[0] = 0
        assert t['theme'][c] == eff.argmax() and t['theme_part'][c] == round(255 * eff.max() / (b - a))
        reps = [int(x) for x in t['reps'][c] if x != 0xFFFFFFFF]
        assert len(reps) == len(set(reps)) == min(5, b - a) and all(a <= rang[x] < b for x in reps)
        if b - a >= 12:                                         # la plus citée de la moitié la plus proche du centre
            s = Z[a:b] @ centres[c]
            proches = s >= np.sort(s)[(b - a) // 2] - 1e-5
            assert petit['cites'][reps[0]] == L.ouvrir('tri_cites')[a:b][proches].max()


@pytest.mark.parametrize('version', [1, 2])
def test_voisins_du_graphe_exacts(petit, version):
    """Aucun point parmi ses propres voisins, aucun doublon, positions dans les bornes, et exactement les 16 plus proches
    des groupes candidats (à l'arrondi de la demi-précision près)."""
    n = N
    g = L.Graphe(en_ram=False, version=version)
    V = g.voisins(np.arange(n))
    assert V.min() >= 0 and V.max() < n
    assert not (V == np.arange(n)[:, None]).any()
    assert all(len(set(x)) == 16 for x in V.tolist())
    Z = vecteurs(L.ouvrir('tri_code')[:])
    S = Z @ Z.T
    np.fill_diagonal(S, -9)
    groupe = g.groupe(np.arange(n))
    gv = L.ouvrir('groupe_voisins' if version == 1 else 'groupe_voisins2')[:]
    assert np.array_equal(gv[:, 0], np.arange(C_PETIT))         # lui-même en premier, chaque groupe une seule fois
    assert all(len(set(x)) == len(x) for x in gv.tolist())
    if version == 1:
        for c in range(C_PETIT):                                # hors des groupes candidats : pas cherché
            S[np.ix_(groupe == c, ~np.isin(groupe, gv[c]))] = -9
        assert (np.take_along_axis(S, V, 1) > -9).all()
        S16 = np.sort(S, axis=1)[:, -16]
        assert (np.take_along_axis(S, V, 1) >= S16[:, None] - 3e-3).all()
        liens = np.zeros((C_PETIT, C_PETIT), np.int64)          # groupe_liens : décompte des liens par groupe voisin
        np.add.at(liens, (np.repeat(groupe, 16), groupe[V].ravel()), 1)
        assert np.array_equal(np.take_along_axis(liens, gv.astype(np.int64), 1), L.ouvrir('groupe_liens')[:]) and liens.sum() == n * 16
    else:
        S16 = np.sort(S, axis=1)[:, -16]
        assert (np.take_along_axis(S, V, 1) >= S16[:, None] - 3e-3).mean() > 0.99


@pytest.mark.parametrize('appel', [1, 2, 3])
def test_reprise_du_graphe(modele, copie, monkeypatch, appel):
    """Coupé après l'écriture d'un super-groupe mais avant l'état, puis relancé : mêmes octets que d'une traite."""
    e = L.lire_etat()
    attendu = {f: open(os.path.join(modele[0], 'liens', f), 'rb').read() for f in ('graphe.bin', 'graphe_largeur.npy', 'graphe_blocs.npy',
                                                                                    'groupe_liens.npy', 'groupe_voisins.npy')}
    del e['etapes']['graphe']
    L.ecrire_etat(e)
    assert couper_puis_reprendre(monkeypatch, e, copie, 'graphe', appel)
    assert {f: open(os.path.join(L.DOSSIER, f), 'rb').read() for f in attendu} == attendu
    assert L.lire_etat()['etapes']['graphe']['fini']


def test_reprise_du_graphe_version_2(modele, copie, monkeypatch):
    e = L.lire_etat()
    e['etapes']['graphe2'] = {'supers': 0, 'octets': 0, 'liste': 34, 'choix': 12}
    L.ecrire_etat(e)
    assert couper_puis_reprendre(monkeypatch, e, copie, 'graphe2', 3)
    for f in ('graphe2.bin', 'graphe2_largeur.npy', 'graphe2_blocs.npy', 'groupe_voisins2.npy'):
        assert open(os.path.join(L.DOSSIER, f), 'rb').read() == open(os.path.join(modele[0], 'liens', f), 'rb').read(), f


def refaire_rangement(mp, cols):
    """État d'après kmeans seulement (mêmes centres, mêmes seaux) : le rangement est à refaire."""
    e = L.lire_etat()
    e['etapes'] = {'kmeans': e['etapes']['kmeans']}
    L.ecrire_etat(e)
    mp.setattr(L, 'MORCEAU', 500)
    return e


def meme_rangement(modele):
    return [x for x in RANGES if open(L.fichier(x), 'rb').read() != open(os.path.join(modele[0], 'liens', x + '.npy'), 'rb').read()] == []


@pytest.mark.parametrize('appel', [4, 5, 99])
def test_reprise_du_rangement(modele, copie, monkeypatch, appel):
    """Trois morceaux de lignes, puis un tri par seau : coupé pendant les seaux (4, 5) ou pas du tout (99)."""
    e = refaire_rangement(monkeypatch, copie)
    assert couper_puis_reprendre(monkeypatch, e, copie, 'ranger', appel) == (appel != 99)
    assert meme_rangement(modele)
    assert not [f for f in os.listdir(M.MOTEUR) if f.startswith('_temporaire')]   # fichiers temporaires retirés


# Défaut réparé : les effectifs des groupes sont écrits avant etat.json : coupé entre les deux, un morceau est compté deux fois et l'étape
# échoue à chaque reprise
def test_reprise_du_rangement_entre_effectifs_et_etat(modele, copie, monkeypatch):
    e = refaire_rangement(monkeypatch, copie)
    couper_puis_reprendre(monkeypatch, e, copie, 'ranger', 2)
    assert meme_rangement(modele)


# Défaut réparé : moins de 32 groupes : groupe_voisins est complété par des zéros, le groupe 0 est lu plusieurs fois
def test_peu_de_groupes_pas_soi_meme(tmp_path, monkeypatch):
    cols = jeu(300)
    e = monde(monkeypatch, tmp_path, cols, taille=30)
    etapes(e, cols, 'kmeans', 'ranger', 'graphe')
    V = L.Graphe(en_ram=False).voisins(np.arange(300))
    assert not (V == np.arange(300)[:, None]).any()


# Défaut réparé : graphe2 suppose au moins LISTE2 = 512 groupes (614 000 points)
def test_graphe2_peu_de_groupes(copie):
    e = L.lire_etat()
    del e['etapes']['graphe2']
    etapes(e, copie, 'graphe2')


# ---------------------------------------------------------------- étapes et codes qui changent
def test_construire_refuse(petit, monkeypatch):
    """Sans carte graphique, ou étape « richesse » pour d'autres codes : arrêt avec un message, rien n'est écrit."""
    avant = os.path.getmtime(L.F_ETAT)
    monkeypatch.setattr(L, 'signature_oa', lambda: ('autre', N, True))
    with pytest.raises(SystemExit, match='autres codes'):
        L.construire(types.SimpleNamespace(etapes='richesse'))
    if not torch.cuda.is_available():
        with pytest.raises(SystemExit, match='carte graphique'):
            L.construire(types.SimpleNamespace(etapes=None))
    assert os.path.getmtime(L.F_ETAT) == avant


def test_pret(copie, monkeypatch):
    monkeypatch.setattr(L, 'signature_oa', lambda: ('essai', N, True))
    assert L.pret() == (True, '')
    man = json.load(open(L.F_MANIFESTE, encoding='utf-8'))
    M.ecrire_json(L.F_MANIFESTE, dict(man, version=99))
    assert L.pret()[0] is False and 'version 99' in L.pret()[1]
    monkeypatch.setattr(L, 'signature_oa', lambda: ('autre', N, True))
    assert L.pret()[0] is False and 'autres codes' in L.pret()[1]
    L.ecrire_etat(dict(L.lire_etat(), etapes={'kmeans': {'fini': True}}))
    assert L.pret() == (False, 'index en construction (étape ranger)')
    os.remove(L.F_ETAT)
    assert L.pret()[0] is False and 'pas d\'index' in L.pret()[1]


# Défaut réparé : aucune étape ne vérifie que la précédente est faite pour les mêmes codes : « --etapes graphe » lancé juste après
# de nouveaux codes part des anciens groupes, est marqué fini et n'est jamais refait
def test_graphe_avant_ranger(copie, monkeypatch):
    cols = jeu(graine=5)
    e = monde(monkeypatch, M.MOTEUR, cols, signature='autre')
    try:
        etapes(e, cols, 'graphe')
    except SystemExit:
        return                                                  # refus clair : c'est ce qui est attendu
    etapes(e, cols, 'kmeans', 'ranger', 'graphe')
    Z = vecteurs(L.ouvrir('tri_code')[:])
    S = Z @ Z.T
    np.fill_diagonal(S, -9)
    V = np.minimum(L.Graphe(en_ram=False).voisins(np.arange(N)), N - 1)
    assert (np.take_along_axis(S, V, 1) >= np.sort(S, axis=1)[:, -16:-15] - 3e-3).mean() > 0.9


# Défaut réparé : etalon_d.npz n'est jamais refait après de nouveaux codes : les distances à un autre centre restent celles d'avant
def test_etalon_refait_avec_de_nouveaux_codes(tmp_path, monkeypatch):
    for signature, graine, milieu in (('un', 1, 0.5), ('deux', 2, 0.3)):
        cols = jeu(graine=graine)
        cols['d'] = np.round((milieu - milieu * vecteurs(cols['code'])[:, 0]).clip(0, 1) * 65535).astype('<u2')
        e = monde(monkeypatch, tmp_path, cols, signature=signature)
        etapes(e, cols, 'kmeans', 'ranger')
        ix = L.Index(moteur_faux())
        obtenu = float(ix.d_de_sim(0.0))
        del ix
        gc.collect()
        assert obtenu == pytest.approx(milieu, abs=0.02)


# ---------------------------------------------------------------- manifeste
def test_manifeste(petit):
    man = json.load(open(L.F_MANIFESTE, encoding='utf-8'))
    assert {x: man[x] for x in ('format', 'version', 'signature_codes', 'n', 'D', 'groupes', 'K', 'sondes', 'bloc_graphe', 'lignes_bloc_fiches')} == \
        {'format': 'cosmos-liens', 'version': 2, 'signature_codes': 'essai', 'n': N, 'D': D, 'groupes': C_PETIT, 'K': 16, 'sondes': 32,
         'bloc_graphe': 64, 'lignes_bloc_fiches': 1024}
    assert man['parties']['richesse'] is None and man['parties']['graphe2']['fichiers'] == ['graphe2.bin', 'graphe2_largeur.npy', 'graphe2_blocs.npy',
                                                                                             'groupe_voisins2.npy']
    for f, x in man['fichiers'].items():
        assert os.path.getsize(os.path.join(L.DOSSIER, f)) == x['octets']
        if f.endswith('.npy'):
            a = L.ouvrir(f[:-4])
            assert (a.dtype.str, list(a.shape)) == (x['type'], x['forme'])
    mo = man['morceaux']                                        # les morceaux se suivent et couvrent tout
    for cle, fin in (('groupes', C_PETIT), ('positions', N), ('graphe_octets', os.path.getsize(L.fichier('graphe', '.bin'))),
                     ('graphe2_octets', os.path.getsize(L.fichier('graphe2', '.bin')))):
        assert [m[cle][0] for m in mo] == [0] + [m[cle][1] for m in mo[:-1]] and mo[-1][cle][1] == fin
    assert all(L.verifier_morceau(s) for s in range(len(mo)))


def abimer(nom, octet=-1):
    chemin = os.path.join(L.DOSSIER, nom)
    b = bytearray(open(chemin, 'rb').read())
    b[octet] ^= 1
    with open(chemin, 'wb') as f:
        f.write(b)


@pytest.mark.parametrize('nom', ['tri_code.npy', 'ordre.npy', 'graphe.bin', 'graphe2.bin', 'groupe_reps.npy', 'groupe_liens.npy'])
def test_manifeste_voit_un_octet_change(copie, nom):
    der = len(json.load(open(L.F_MANIFESTE, encoding='utf-8'))['morceaux']) - 1
    abimer(nom)                                                 # dernier octet : dernier morceau
    assert not L.verifier_morceau(der) and L.verifier_morceau(0)


# Défaut réparé : sans empreinte dans le manifeste : groupe_debut, super_debut, super_centre, graphe_blocs, rang, fiches*, richesse_*
@pytest.mark.parametrize('nom', ['groupe_debut.npy', 'graphe_blocs.npy', 'rang.npy'])
def test_manifeste_voit_un_index_abime(copie, nom):
    abimer(nom, -8)
    assert not all(L.verifier_morceau(s) for s in range(len(json.load(open(L.F_MANIFESTE, encoding='utf-8'))['morceaux'])))


# ---------------------------------------------------------------- index : sondage, rassemblement, voisins
def test_index(petit):
    ix = L.Index(moteur_faux())
    code = petit['code']
    lignes = np.array([0, 7, N - 1])
    P = ix.position(lignes)
    assert np.array_equal(ix.ordre[P], lignes)
    assert np.array_equal(ix.groupe_de(lignes), np.searchsorted(ix.debut, P, 'right') - 1)
    assert np.allclose(ix.vecteurs_positions(P).numpy(), vecteurs(code[lignes]), atol=1e-6)
    Z = vecteurs(code)
    for l in lignes.tolist():                                   # voisins par le graphe : (force, ligne), du plus fort au plus faible
        v = ix.voisins(l)
        assert len(v) == 16 and l not in [x for _, x in v] and all(a[0] >= b[0] for a, b in zip(v, v[1:]))
        assert np.allclose([s for s, _ in v], [Z[l] @ Z[x] for _, x in v], atol=1e-5)
    with pytest.MonkeyPatch.context() as mp:                    # à force égale, le plus petit numéro W : ici, la plus grande ligne
        mp.setattr(ix, 'vecteurs_positions', lambda P: torch.ones((len(P), D)))
        v = [x for _, x in ix.voisins(7)]
        assert len(v) == 16 and v == sorted(v, reverse=True)
    with pytest.MonkeyPatch.context() as mp:                    # sondage : les groupes les plus proches, jusqu'au compte voulu
        mp.setattr(L, 'POINTS_SONDES', 100)
        mp.setattr(L, 'FACTEUR_K', 1)
        q = torch.from_numpy(Z[:1])
        ordre = np.argsort(-(ix.centres @ Z[0]))
        cum = np.cumsum(ix.tailles[ordre])
        assert ix.sonder(q, 5, None, False).tolist() == sorted(ordre[:np.searchsorted(cum, 100) + 1].tolist())
        cum = np.cumsum(ix.nq[ordre])
        ids = ix.sonder(q, 5, None, True)
        assert ids.tolist() == sorted(ordre[:np.searchsorted(cum, 100) + 1].tolist())
        plus = torch.from_numpy(np.tile(Z[:35], (2, 1)))         # plus de 64 requêtes : même union que par paquets
        assert ix.sonder(plus, 5, None, False).tolist() == ix.sonder(plus[:35], 5, None, False).tolist()
    z = ix.rassembler(ids[::-1], True)                          # segment qualité seulement, dans l'ordre rangé
    assert z.n == ix.nq[ids].sum() and (z.mm['cites'] >= ix.seuil_q).all()
    for c in ('d', 'cat', 'an', 'cites'):
        assert np.array_equal(z.mm[c], petit[c][z.lignes])
    assert np.array_equal(z.mm['code'], code[z.lignes])
    z = ix.rassembler(np.zeros(0, np.int64), False)
    assert z.n == 0
    del ix, z
    gc.collect()


# ---------------------------------------------------------------- chemins (moteur.chaines, sur les codes de l'index)
def moteur_a_vivier(codes):
    """Un Moteur sans données dont toute recherche rend les mêmes publications (le vivier est donc connu)."""
    m = M.Moteur.__new__(M.Moteur)
    m.torch, m.dev, m.red = torch, 'cpu', FauxRed()
    m.couches = {'oa': types.SimpleNamespace(mm={'code': codes, 'id': np.arange(len(codes))})}
    m.chercher_codes = lambda Z, couches, k, par, f: [[[(0.0, 'oa', l) for l in range(len(codes))]] for _ in range(len(Z))]
    return m


@pytest.mark.parametrize('graine', range(6))
def test_chemin_contre_toutes_les_chaines(graine):
    """Vivier de 7 points : la chaîne rendue est comparée à l'énumération de toutes les chaînes sans répétition."""
    r = np.random.default_rng(graine)
    codes = np.round(127 * vecteurs(r.normal(size=(7, D)) + 1.2)).astype(np.int8)
    a, b = vecteurs(r.normal(size=(2, D)) + 1.2)
    exclu = {('oa', 3)}
    ch = moteur_a_vivier(codes).chaines([(a, b, exclu)], None, h_max=4)[0]
    X = np.concatenate([a[None], vecteurs(codes), b[None]])
    W = X @ X.T
    points = [i for i in range(1, 8) if i != 4]                 # rang dans X = ligne + 1 ; la ligne 3 est écartée
    toutes = {1: [(0, 8)]}
    for h in (2, 3, 4):
        toutes[h] = [(0,) + p + (8,) for p in itertools.permutations(points, h - 1)]
    force = lambda c: [float(W[x, y]) for x, y in zip(c, c[1:])]                      # noqa: E731
    meilleurs = [max(min(force(c)) for c in toutes[h]) for h in (1, 2, 3, 4)]
    assert ch['par_longueur'][:2] == pytest.approx(meilleurs[:2], abs=2e-4)
    h = next(i for i, x in enumerate(meilleurs) if x >= max(meilleurs) - 0.02) + 1      # la plus courte à 0,02 près
    chaine = (0,) + tuple(l + 1 for _, l in ch['etapes']) + (8,)
    assert len(chaine) == h + 1 and len(set(chaine)) == h + 1 and 4 not in chaine       # ni cycle, ni point écarté
    assert ch['forces'] == pytest.approx(force(chaine), abs=1e-5)
    tenues = [c for c in toutes[h] if min(force(c)) >= meilleurs[h - 1] - 1e-6]
    assert sum(ch['forces']) == pytest.approx(max(sum(force(c)) for c in tenues), abs=1e-5)
    assert ch['directe'] == pytest.approx(float(W[0, 8]), abs=1e-5)


# Défaut réparé : « meilleur_maillon_faible_par_longueur » : à partir de 3 maillons, la valeur compte des allers-retours
# (x – y – x, ou un passage par l'arrivée)
def test_chemin_maillon_faible_par_longueur():
    x = np.eye(D, dtype=np.float32)
    a, b = x[0], (x[0] + 0.5 * x[1]) / math.sqrt(1.25)          # directe 0,894 ; les deux seules étapes possibles sont loin de A
    codes = np.round(127 * vecteurs([b + 0.3 * x[2], x[3] + 0.2 * x[0]])).astype(np.int8)
    ch = moteur_a_vivier(codes).chaines([(a, b, set())], None, h_max=3)[0]
    X = np.concatenate([a[None], vecteurs(codes), b[None]])
    W = X @ X.T
    assert ch['etapes'] == []                                   # la directe est la meilleure : rendue telle quelle
    assert ch['par_longueur'][2] == pytest.approx(max(min(W[0, i], W[i, j], W[j, 3]) for i, j in ((1, 2), (2, 1))), abs=2e-4)


def test_chemin_cas_limites():
    codes = np.round(127 * np.eye(D)[:3]).astype(np.int8)       # trois sens sans rien de commun
    m = moteur_a_vivier(codes)
    x = np.eye(D, dtype=np.float32)
    ch = m.chaines([(x[5], x[5], set())], None)[0]              # départ = arrivée : un maillon de force 1, aucune étape
    assert (ch['etapes'], ch['forces'], ch['ideale']) == ([], [1.0], 1.0)
    ch = m.chaines([(x[5], x[6], set())], None)[0]              # rien ne relie : chaîne directe de force nulle
    assert ch['etapes'] == [] and ch['forces'] == [0.0]
    ch = m.chaines([(x[0], x[1], {('oa', 0), ('oa', 1), ('oa', 2)})], None)[0]          # vivier vide
    assert (ch['etapes'], ch['vivier'], ch['forces']) == ([], 0, [0.0])


# ---------------------------------------------------------------- fiches et richesse des titres
def test_fiches(tmp_path, monkeypatch):
    """Quatre fichiers de places : 1 ligne, vide, 1 025 lignes (deux blocs), 3 lignes ; titres vides, absents, très longs."""
    pa = pytest.importorskip('pyarrow')
    import pyarrow.parquet as pq
    pointer(monkeypatch, tmp_path)
    for x in ('liens', 'oa', 'places'):
        os.makedirs(tmp_path / x)
    titres = [['Énergie « 1 »'], [], ['titre %d' % i for i in range(1025)], [None, '', 'é' * 40000]]
    fichiers, tout, debut = [], [], 0
    for k, ts in enumerate(titres):
        m = len(ts)
        t = {'titre': pa.array(ts, pa.string()), 'cites': np.arange(m, dtype=np.int32) * 100000, 'annee': np.full(m, 2000 + k, np.int16),
             'n': np.arange(1, m + 1, dtype=np.int32), 'type': np.full(m, k, np.uint8)}
        pq.write_table(pa.table(t), tmp_path / 'places' / ('oa_%04d.parquet' % k))
        fichiers.append({'k': k, 'nom': 'oa_%04d.parquet' % k, 'lignes': m, 'debut': debut})
        tout += [(x, 100000 * i, 2000 + k, i + 1, k, 'oa_%04d.parquet' % k, i) for i, x in enumerate(ts)]
        debut += m
    M.ecrire_json(os.path.join(M.MOTEUR, 'oa', 'index.json'), {'signature': 's', 'n': debut, 'fichiers': fichiers, 'faits': [0, 1, 2, 3]})
    L.etape_fiches(None, {'signature': 'essai'}, None, None, ARGS)
    assert L.ouvrir('fiches_fichier_bloc')[:].tolist() == [0, 1, 1, 3, 4]
    assert L.ouvrir('fiches_blocs')[-1] == os.path.getsize(L.fichier('fiches', '.bin'))
    f = L.Fiches()
    lu = f.lire([debut - 1, 0, 1, 1024, 1025, 1026, 1027])
    for l, x in lu.items():
        titre, cites, annee, nb, type_, source, ligne = tout[l]
        titre = 'é' * 32767 + '\ufffd' if l == debut - 1 else titre or ''    # 65 535 octets au plus, dernier caractère coupé
        assert x == {'titre': titre, 'cites': cites, 'annee': annee, 'n': nb, 'type': type_, 'source': source, 'ligne_source': ligne}
    octets, longs = L.titres_fichier(f, 2)
    assert longs.tolist() == [len(x) for x in titres[2]] and octets.tobytes().decode() == ''.join(titres[2])
    del f
    gc.collect()


@pytest.fixture
def petits_titres(tmp_path, monkeypatch):
    """2 300 titres de mots inventés dans quatre fichiers, 2^16 cases au lieu de 2^26 (des mots partagent donc une case), et l'index des
    mots construit ; rend titres, état, et de quoi reconstruire."""
    pa = pytest.importorskip('pyarrow')
    import pyarrow.parquet as pq
    pointer(monkeypatch, tmp_path)
    for x in ('liens', 'oa', 'places'):
        os.makedirs(tmp_path / x)
    vrai = L.mots_titres
    monkeypatch.setattr(L, 'mots_titres', lambda o, lg: (lambda t, c: (t, c >> 10))(*vrai(o, lg)))
    for nom, x in (('CASES_MOTS', 1 << 16), ('MOTS_VIDES', 3), ('PAQUET_MOTS', 1500), ('TRANCHE_MOTS', 2000), ('PAS_CASES', 1 << 8)):
        monkeypatch.setattr(L, nom, x)
    g = np.random.default_rng(3)
    vocabulaire = np.array([''.join(g.choice(list('bcdfglmnprtvaeiouy'), g.integers(3, 9))) for _ in range(3000)])
    poids = 1 / np.arange(1, 3001)
    titres = [' '.join(g.choice(vocabulaire, g.integers(1, 14), p=poids / poids.sum())) for _ in range(2294)]
    titres[5:25] = ['%ss %s' % (vocabulaire[0], x) for x in vocabulaire[40:60]]   # pluriel d'un mot trop courant pour être indexé
    titres[100:160] = titres[:60]                                # des titres en double : même note, au numéro W de les départager
    titres += ['RISK‐NEUTRAL “Énergie” prices', 'risk 2018 x', '', 'ÉNERGIE price price', 'neutral risks', '緒論']
    fichiers, debut = [], 0
    for k, (i, j) in enumerate(((0, 700), (700, 700), (700, 2000), (2000, 2300))):
        m = j - i
        pq.write_table(pa.table({'titre': pa.array(titres[i:j], pa.string()), 'cites': np.zeros(m, np.int32), 'annee': np.full(m, 2000, np.int16),
                                 'n': np.ones(m, np.int32), 'type': np.zeros(m, np.uint8)}), tmp_path / 'places' / ('oa_%04d.parquet' % k))
        fichiers.append({'k': k, 'nom': 'oa_%04d.parquet' % k, 'lignes': m, 'debut': debut})
        debut += m
    M.ecrire_json(os.path.join(M.MOTEUR, 'oa', 'index.json'), {'signature': 's', 'n': debut, 'fichiers': fichiers, 'faits': [0, 1, 2, 3]})
    np.save(os.path.join(M.MOTEUR, 'oa', 'id.npy'), 1000 + 7 * g.permutation(debut).astype(np.uint64))       # le numéro W ne suit pas les lignes
    etat = {'signature': 'essai', 'n': debut}
    L.etape_fiches(None, etat, None, None, ARGS)
    b = [t.encode('utf-8') for t in titres]
    _, c = L.mots_index(np.frombuffer(b''.join(b), np.uint8), np.array([len(x) for x in b], np.int64))
    L.sauver('richesse_comptes', np.bincount(c, minlength=1 << 16).astype(np.uint32))
    M.ecrire_json(L.fichier('etat_richesse', '.json'), {'signature': 'essai', 'passe1': 4})
    L.etape_mots(None, etat, None, None, ARGS)
    m = types.SimpleNamespace(titres=titres, etat=etat, ix=L.IndexMots(L.Mots(), L.Fiches()))
    yield m
    m.ix = None
    gc.collect()


def octets_mots():
    return {x: open(L.fichier(x, ''), 'rb').read() for x in L.MOTS}


def test_index_des_mots_listes_exactes(petits_titres):
    st = L.etat_mots(petits_titres.etat)
    assert st['fini'] and st['fichiers'] == 4 and len(st['bornes']) > 4 and st['paires'] == st['relues']
    voulu, nombre = {}, []
    for l, t in enumerate(petits_titres.titres):
        b = t.encode('utf-8')
        _, c = L.mots_index(np.frombuffer(b, np.uint8), np.array([len(b)], np.int64))
        nombre.append(len(c))
        for x in set(c.tolist()):
            voulu.setdefault(x, []).append(l)
    comptes = L.ouvrir('richesse_comptes')
    for x in range(1 << 16):
        assert petits_titres.ix.lignes(x).tolist() == (voulu.get(x, []) if comptes[x] < st['vide'] else [])
    assert petits_titres.ix.nombre[:].tolist() == nombre and sum(comptes[:] >= st['vide']) == 3
    assert not [f for f in os.listdir(L.DOSSIER) if f.startswith('_mots_') or '.tmp' in f]


def test_index_des_mots_les_mieux_notes(petits_titres, monkeypatch):
    """Contre un calcul titre par titre : notes, parts, ordre (à égalité, le plus petit numéro W) ; avec et sans filtre ; deux mots dans la même case jamais confondus."""
    ix, g = petits_titres.ix, np.random.default_rng(5)
    numero = np.load(os.path.join(M.MOTEUR, 'oa', 'id.npy'))
    coupes = [ix.decouper(t) for t in petits_titres.titres]

    def naif(texte, k, garde=lambda l: True):
        T = {frozenset(formes): p for p, _, formes in ix.termes(texte).values()}
        r = []
        for l, w in enumerate(coupes):
            p = sum(T[x] for x in T if x & w)
            if p and garde(l):
                r.append((p * 2.2 / (1 + 1.2 * (0.25 + 0.75 * int(ix.nombre[l]) / 11)), p / sum(T.values()), l))
        return sorted(r, key=lambda x: (-x[0], numero[x[2]]))[:k]
    faux = 0
    for q in [5, 6, 7, *g.choice(2294, 40, replace=False)]:
        monkeypatch.setattr(L, 'PREMIERS_MOTS', 2000 if q % 2 else 10, raising=False)        # d'un coup, ou en plusieurs tours
        texte = petits_titres.titres[q] + ' ' + petits_titres.titres[(q * 7) % 2294]
        for k in (1, 5, 60):
            a, b = ix.chercher(texte, k), naif(texte, k)
            assert [x[2] for x in a] == [x[2] for x in b] and np.allclose([x[:2] for x in a], [x[:2] for x in b], rtol=1e-6)
        a, b = ix.chercher(texte, 9, lambda L_: L_ % 3 == 1), naif(texte, 9, lambda l: l % 3 == 1)
        assert [x[2] for x in a] == [x[2] for x in b]
        faux += sum(len(set(ix.lignes(c)) - {l for l, w in enumerate(coupes) if formes & w}) for _, cs, formes in ix.termes(texte).values() for c in cs)
    assert faux > 0                                             # des cases étaient bien partagées
    monkeypatch.setattr(L, 'PREMIERS_MOTS', 10, raising=False)
    courants = [w for w, n in collections.Counter(w for c in coupes for w in c).most_common(60) if ix.termes(w)]
    assert len(courants) > 20
    for w in courants:                                          # un seul mot courant : seule la longueur du titre classe, le meilleur peut être loin
        for k in (1, 3):
            assert [x[2] for x in ix.chercher(w, k)] == [x[2] for x in naif(w, k)]
    v = ix.decouper(petits_titres.titres[5]) - {petits_titres.titres[5].split()[1]}
    assert v and not ix.taille[L.case_mot(min(v)[:-1])] and ix.taille[L.case_mot(min(v))]   # singulier vide, pluriel indexé :
    assert ix.termes(min(v)) == {} and ix.chercher(min(v), 5) == []                         # laissé de côté sous ses deux formes
    assert ix.chercher('', 5) == ix.chercher('zzzzqq', 5) == ix.chercher('2018 x', 5) == []


def test_index_des_mots_ponctuation_accents_pluriel(petits_titres):
    l = {t: i for i, t in enumerate(petits_titres.titres)}
    trouve = lambda x: {i for _, _, i in petits_titres.ix.chercher(x, 50)} & set(range(2294, 2300))      # noqa: E731
    assert trouve('énergie') == {l['RISK‐NEUTRAL “Énergie” prices'], l['ÉNERGIE price price']} == trouve('Prices')
    assert L.singulier('1800s') == '1800s' and petits_titres.ix.chercher('the 1800s 42', 5) == []
    assert trouve('risk neutral') == {l['RISK‐NEUTRAL “Énergie” prices'], l['risk 2018 x'], l['neutral risks']}


@pytest.mark.parametrize('coupe', range(1, 12, 2))
def test_index_des_mots_coupe_puis_repris(petits_titres, monkeypatch, coupe):
    """Coupé après n'importe quelle écriture d'état (et avec des octets en trop dans les fichiers) : mêmes fichiers au bout."""
    voulu, vrai, fait = octets_mots(), M.ecrire_json, [0]
    petits_titres.ix = None
    gc.collect()
    os.remove(L.fichier('etat_mots', '.json'))

    def ecrire(f, x):
        vrai(f, x)
        fait[0] += 1
        if fait[0] == coupe:
            raise Coupure
    monkeypatch.setattr(M, 'ecrire_json', ecrire)
    with contextlib.suppress(Coupure):
        L.etape_mots(None, petits_titres.etat, None, None, ARGS)
    assert fait[0] == coupe and not L.etat_mots(petits_titres.etat).get('fini')
    gc.collect()
    for f in os.listdir(L.DOSSIER):
        if f.startswith('_mots') or f == 'mots_liste.tmp.bin':
            open(os.path.join(L.DOSSIER, f), 'ab').write(b'en trop')
    L.etape_mots(None, petits_titres.etat, None, None, ARGS)
    assert octets_mots() == voulu and L.etat_mots(petits_titres.etat)['fini']


def test_index_des_mots_ecarts_aller_retour():
    c = np.array([3, 3, 3, 9, 12, 12])
    l = np.array([0, 127, 128 + 127, 312_280_205, 0, (1 << 29) - 1])
    o, cs, t = L.coder_ecarts(c, l)
    assert (cs.tolist(), t.tolist()) == ([3, 9, 12], [1 + 1 + 2, 5, 1 + 5]) and o[0] == 128
    assert L.lire_ecarts(o).tolist() == [0, 127, 128, 312_280_205, 0, (1 << 29) - 1]
    assert [len(x) for x in L.coder_ecarts(c[:0], l[:0])] == [0, 0, 0] and not len(L.lire_ecarts(o[:0]))


def test_mots_des_titres():
    titres = ['The Cat sat', '', 'x 42 co2', 'cat', 'Énergie (prix)-CAT']
    b = [t.encode('utf-8') for t in titres]
    t, case = L.mots_titres(np.frombuffer(b''.join(b), np.uint8), np.array([len(x) for x in b], np.int64))
    assert t.tolist() == [0, 0, 0, 2, 3, 4, 4, 4]               # « x » et « 42 » écartés ; le mot ne passe pas d'un titre à l'autre
    assert case[1] == case[4] == case[7] and len(set(case.tolist())) == 6
    assert case.min() >= 0 and case.max() < L.CASES_MOTS
    seul, une = L.mots_titres(np.frombuffer(b'cat', np.uint8), np.array([3]))
    assert (seul.tolist(), une.tolist()) == ([0], [int(case[1])])
    assert [len(x) for x in L.mots_titres(np.zeros(0, np.uint8), np.zeros(0, np.int64))] == [0, 0]


def comptes_de_mots(compte):
    """Table des comptes où chaque mot de {mot: compte} a sa case, comme l'étape richesse l'écrirait."""
    t = np.zeros(1 << 26, np.uint32)
    for mot, n in compte.items():
        b = np.frombuffer(mot.encode('utf-8'), np.uint8)
        t[L.mots_titres(b, np.array([len(b)], np.int64))[1]] = n
    return t


@pytest.fixture(scope='module')
def mots():
    frequents = {'mot%s' % ''.join(chr(97 + int(c)) for c in '%03d' % i): 10 ** 6 + i for i in range(L.MOTS_VIDES - 2)}
    return L.Mots(comptes_de_mots({**frequents, 'the': 9 * 10 ** 6, 'of': 8 * 10 ** 6, 'electricity': 5000, 'price': 4000, 'prices': 4000,
                                   'spikes': 200, 'forecasting': 3000, 'forecast': 3000, 'rare': 99}))


def test_mots_du_texte_connus_ou_douteux(mots):
    assert mots.vide == 10 ** 6
    j = mots.juger('The forecasting of electricity price')
    assert j == {'porteurs': 3, 'connus': 1.0, 'douteux': False}
    assert mots.juger('qzxv blorp trandle fizz')['douteux'] and mots.juger('fldread.F90')['douteux']
    assert mots.juger('the of the of')['douteux']                   # que des mots vides
    assert mots.juger('rare electricity')['connus'] == 0.5 and mots.juger('rare electricity')['douteux']   # 99 occurrences : pas connu
    assert not mots.juger('electricity of the price')['douteux'] and mots.juger('the electricity of the')['douteux']
    assert not mots.juger('electricity')['douteux']                 # un sujet d'un mot est une vraie demande
    assert mots.juger('电价预测模型') is None and mots.juger('')['douteux']


def test_couverture_d_une_idee_par_les_titres(mots):
    c = mots.couverture('forecast electricity prices', ['Forecasting of the electricity price', 'Electricity', 'The of', '', 'Prices, PRICES'])
    assert c[0] == pytest.approx(1.0) and c[2] == c[3] == 0         # mêmes six premières lettres : même mot
    p = {m: mots.bits(m) for m in ('forecast', 'electricity', 'prices')}
    assert c[1] == pytest.approx(p['electricity'] / sum(p.values())) and c[4] == pytest.approx(p['prices'] / sum(p.values()))
    assert mots.bits('rare') > mots.bits('price') > 0 == mots.bits('the')
    assert mots.couverture('the of', ['Electricity']) is None and mots.couverture('电价预测模型', ['Electricity']) is None


def test_richesse(monkeypatch):
    """Bits d'un titre = somme des log2(N / compte) de ses mots, les plus fréquents comptés pour zéro ; octet = 2 × bits."""
    monkeypatch.setattr(L, 'MOTS_VIDES', 1)
    vrai = L.mots_titres                                        # 4 096 cases au lieu de 67 millions : même calcul, table légère
    monkeypatch.setattr(L, 'mots_titres', lambda o, lg: (vrai(o, lg)[0], vrai(o, lg)[1] % 4096))
    case = {m: int(L.mots_titres(np.frombuffer(m.encode(), np.uint8), np.array([len(m)]))[1][0]) for m in ('the', 'war', 'nowcasting')}
    comptes = np.zeros(4096, np.uint32)
    comptes[case['the']], comptes[case['war']], comptes[case['nowcasting']] = 1024 - 33, 32, 1
    r = L.Richesse(comptes)
    assert r.de_textes(['the war', 'Nowcasting the WAR', 'the', '', 'inconnu']).tolist() == [5, 15, 0, 0, 10]
    t = np.array([0, 0, 2])
    assert r.octets(t, np.array([case['war'], case['nowcasting'], case['war']]), 4).tolist() == [30, 0, 10, 0]


# ---------------------------------------------------------------- table des titres exacts
MEMES_TITRES = [('Long\u2010Term Care: A Review', 'long term care \u2013 a review'), ('Émile & Zola', 'EMILE &amp; ZOLA'),
                ('CO<sub>2</sub> <i>in vivo</i>', 'co2 in vivo'), ('Straße nach Łódź', 'STRASSE NACH LODZ'), ('ﬁeld x² ½', 'field x2 1 2'),
                ('<![CDATA[ Maize ]]>', 'maize'), ('Œuvres d\u2019Æneas', "oeuvres d'aeneas"), ('Матриархат «и»', 'МАТРИАРХАТ И')]
AUTRES_TITRES = [('Optimal control', 'Optimal controls'), ('Galaxies at z < 2', 'Galaxies at z < 3'), ('特集 給食', '特集 給食対応'), ('co 2', 'co 3'),
                 ('Grains <180 mev', 'Grains'), ('ab', 'ba')]


@pytest.mark.parametrize('a, b', MEMES_TITRES)
def test_titre_normal_memes(a, b):
    assert L.titre_normal(a) == L.titre_normal(b) != ''
    assert len(set(L.cles_textes([a, b, a.upper() if a.isascii() and '<' not in a else a]).tolist())) == 1


@pytest.mark.parametrize('a, b', AUTRES_TITRES)
def test_titre_normal_differents(a, b):
    assert L.titre_normal(a) != L.titre_normal(b) and len(set(L.cles_textes([a, b]).tolist())) == 2


def titres_varies(n, graine=0):
    """Titres au hasard : ASCII, accents, entités, balises, sans lettre, vides, un très long."""
    r = np.random.default_rng(graine)
    mots = ['Energy', 'prix', 'éolien', 'R&D', '&amp;', '<i>vivo</i>', '--', '42', '電力', 'x', 'Straße', '<', '\u2010', '_', 'of']
    t = [' '.join(r.choice(mots, r.integers(0, 7))) for _ in range(n)]
    t[3], t[4], t[n // 2] = '', '?! ...', 'long titre ' * 5000
    return t


@pytest.mark.parametrize('lot', [1, 64, 1 << 20])
def test_cles_des_titres_comme_la_definition(monkeypatch, lot):
    """Le calcul d'un seul coup (cles_titres) rend les clés de la définition (cles_textes), où que tombent les lots."""
    monkeypatch.setattr(L, 'LOT_TITRES', lot)
    t = titres_varies(400)
    b = [x.encode('utf-8') for x in t]
    h = L.cles_titres(np.frombuffer(b''.join(b), np.uint8), np.array([len(x) for x in b]))
    assert np.array_equal(h, L.cles_textes(t))
    assert [int(x) == 0 for x in h] == [L.titre_normal(x) == '' for x in t] and h[3] == h[4] == 0
    assert len(np.unique(h)) == len({L.titre_normal(x) for x in t})
    assert L.cles_titres(np.zeros(0, np.uint8), np.zeros(0, np.int64)).tolist() == [] == L.cles_textes([]).tolist()


def monde_titres(mp, dossier, par_fichier=(700, 0, 1300), graine=0, signature='essai'):
    """Fiches (titres, citations) de trois fichiers de oa, prêtes pour l'étape titres. Rend (état, titres, octets de citations)."""
    import zstandard
    pointer(mp, dossier)
    for x in ('liens', 'oa'):
        os.makedirs(os.path.join(dossier, x), exist_ok=True)
    n = sum(par_fichier)
    t = titres_varies(n, graine)
    cites = np.random.default_rng(graine).integers(0, 200, n).astype('u1')
    cites[::3] = 7                                               # des égalités
    np.save(os.path.join(dossier, 'oa', 'cites.npy'), cites)
    np.save(os.path.join(dossier, 'oa', 'id.npy'), 9 * np.random.default_rng(graine).permutation(n).astype(np.uint64))       # le numéro W ne suit pas les lignes
    blocs, donnees, fichiers, debut = [0], b'', [], 0
    for k, m in enumerate(par_fichier):
        for b in range(debut, debut + m, L.LIGNES_BLOC_FICHES):
            lot = [x.encode('utf-8') for x in t[b:min(debut + m, b + L.LIGNES_BLOC_FICHES)]]
            att = np.zeros(len(lot), L.FICHE_T)
            att['long'] = [len(x) for x in lot]
            donnees += zstandard.ZstdCompressor().compress(att.tobytes() + b''.join(lot))
            blocs.append(len(donnees))
        fichiers.append({'k': k, 'nom': 'f%d' % k, 'lignes': m, 'debut': debut})
        debut += m
    open(L.fichier('fiches', '.bin'), 'wb').write(donnees)
    L.sauver('fiches_blocs', np.array(blocs))
    L.sauver('fiches_fichier_bloc', np.concatenate([[0], np.cumsum([-(-m // L.LIGNES_BLOC_FICHES) for m in par_fichier])]))
    M.ecrire_json(os.path.join(dossier, 'oa', 'index.json'), {'signature': 's', 'n': n, 'fichiers': fichiers, 'faits': [0, 1, 2]})
    M.ecrire_json(L.fichier('etat_fiches', '.json'), {'signature': signature, 'fini': True})
    L._FICHES.clear()
    return {'signature': signature, 'n': n, 'etapes': {}}, t, cites


UN_SEUL = types.SimpleNamespace(fils=1)


def test_table_des_titres(tmp_path, monkeypatch):
    """Chaque titre rend exactement les lignes qui portent ce titre normalisé, les plus citées d'abord, puis le plus petit numéro W ; les autres, rien."""
    e, t, cites = monde_titres(monkeypatch, tmp_path)
    L.etape_titres(None, e, None, None, UN_SEUL)
    st = L.etat_titres(e)
    normaux = [L.titre_normal(x) for x in t]
    assert st['fini'] and st['entrees'] == sum(x != '' for x in normaux) == e['n'] - st['sans_cle']
    assert not os.path.exists(L.fichier('_titres_cles')) and sorted(L.ouvrir('titres_ligne')[:].tolist()) == [i for i, x in enumerate(normaux) if x]
    table, w = L.Titres(st), L.numeros_w()
    attendu, egaux = {}, 0
    for i, x in enumerate(normaux):
        attendu.setdefault(x, []).append(i)
    for x, lignes in attendu.items():
        juste = sorted(lignes, key=lambda i: (-int(cites[i]), int(w[i]))) if x else []
        egaux += len(juste) - len({int(cites[i]) for i in juste})
        for premieres in (1, 2, 5, len(lignes), 5000):           # seules les premières sont départagées ; toutes sont là
            rendu = table.lignes(L.cles_textes([t[lignes[0]]])[0], premieres).tolist()
            assert rendu[:premieres] == juste[:premieres] and sorted(rendu) == sorted(juste) and [cites[i] for i in rendu] == [cites[i] for i in juste]
    assert egaux > 20
    assert table.lignes(L.cles_textes(['titre que personne ne porte'])[0]).tolist() == []
    avant = {x: os.path.getmtime(L.fichier(x)) for x in L.TITRES}
    L.etape_titres(None, e, None, None, UN_SEUL)                # déjà fini : rien n'est refait
    assert avant == {x: os.path.getmtime(L.fichier(x)) for x in L.TITRES}
    assert L.etat_titres(dict(e, signature='autres codes')) == {}
    del table, w
    gc.collect()


def test_reprise_des_titres(tmp_path, monkeypatch):
    """Coupée entre deux paquets de fichiers, puis relancée : mêmes octets que d'une traite."""
    e, _, _ = monde_titres(monkeypatch, tmp_path / 'a', par_fichier=(5,) * 230 + (3,) * 20)
    L.etape_titres(None, e, None, None, UN_SEUL)
    attendu = L.etat_titres(e)
    e, _, _ = monde_titres(monkeypatch, tmp_path / 'b', par_fichier=(5,) * 230 + (3,) * 20)
    vrai, vus = L._cles_fichier, []

    def coupe(k):
        vus.append(k)
        if len(vus) == 150:
            raise Coupure
        return vrai(k)
    monkeypatch.setattr(L, '_cles_fichier', coupe)
    with pytest.raises(Coupure):
        L.etape_titres(None, e, None, None, UN_SEUL)
    gc.collect()
    assert L.etat_titres(e)['faits'] == 100 and not os.path.exists(L.fichier('titres_ligne'))
    L.etape_titres(None, e, None, None, UN_SEUL)
    assert vus[150] == 100 and L.etat_titres(e) == attendu     # empreintes des trois fichiers comprises


def test_titres_refuses_sans_fiches(tmp_path, monkeypatch):
    e, _, _ = monde_titres(monkeypatch, tmp_path)
    for etat in ({'signature': 'autre', 'fini': True}, {'signature': 'essai', 'fichiers': 1}):
        M.ecrire_json(L.fichier('etat_fiches', '.json'), etat)
        with pytest.raises(SystemExit, match='fiches pas finies'):
            L.etape_titres(None, e, None, None, UN_SEUL)


@pytest.mark.parametrize('nom', ['fiches', 'richesse', 'titres'])
def test_une_etape_ne_tourne_qu_une_fois_a_la_fois(tmp_path, monkeypatch, nom):
    pointer(monkeypatch, tmp_path)
    tenu = L.seul(nom)
    with pytest.raises(SystemExit, match='un autre programme'):
        getattr(L, 'etape_' + nom)(None, {'signature': 'essai', 'n': 0}, None, None, UN_SEUL)
    tenu.close()
    L.seul(nom).close()


# ---------------------------------------------------------------- données d'essai (1 068 067 publications) : lecture seule
@pytest.fixture
def essai(moteur_essai, monkeypatch):
    pointer(monkeypatch, moteur_essai)
    if not os.path.exists(L.F_MANIFESTE):
        pytest.skip('moteur_essai sans index')
    monkeypatch.setattr(L, 'ecrire_etat', None)                 # toute écriture de l'état ferait échouer le test
    monkeypatch.setattr(L, 'sauver', None)
    return moteur_essai


def test_essai_manifeste_et_rangement(essai):
    man, e = json.load(open(L.F_MANIFESTE, encoding='utf-8')), L.lire_etat()
    assert (man['version'], man['n'], man['groupes'], len(man['morceaux'])) == (1, 1068067, 890, 30)
    assert man['morceaux'][0] == {'super': 0, 'groupes': [0, 32], 'positions': [0, 36336], 'graphe_octets': [0, 939854],
                                  'empreinte': '0b9ea7925d8598aaab609c0b3f1e84b5'}
    assert all(L.verifier_morceau(s) for s in (0, 14, 29))
    ordre, rang, debut = (L.ouvrir(x) for x in ('ordre', 'rang', 'groupe_debut'))
    P = np.unique(np.concatenate([[0, man['n'] - 1], np.random.default_rng(2).integers(0, man['n'], 3000)]))
    lignes = np.asarray(ordre[P]).astype(np.int64)
    assert np.array_equal(rang[lignes], P) and debut[-1] == man['n']
    for c in L.TRI:
        assert np.array_equal(L.ouvrir('tri_' + c)[P], np.load(os.path.join(essai, 'oa', c + '.npy'), mmap_mode='r')[lignes]), c
    q = L.ouvrir('tri_cites')[:] >= e['seuil_qualite']
    assert int(q.sum()) == e['etapes']['ranger']['qualite'] == int(L.ouvrir('groupe_nq')[:].sum())


def test_essai_graphe_contre_exact(essai):
    """100 points : les voisins du graphe sont ceux du calcul exact restreint aux groupes candidats (sans marge de hasard) ;
    contre le calcul exact sur toutes les publications, part des voisins aussi proches que le 16e exact.
    Seuil de cette part : 0,955 mesuré sur 1 500 points, écart type 0,130 PAR POINT, donc 0,013 sur la moyenne de 100 points
    (et non 0,005 comme pour 1 600 couples indépendants : les 16 voisins d'un point manquent ensemble, avec leur groupe).
    0,90 = la mesure moins quatre écarts types ; ce tirage-ci, fixe, donne 0,925."""
    g = L.Graphe(en_ram=False)
    n = g.n
    P = np.unique(np.concatenate([[0, 63, 64, n - 1], np.random.default_rng(3).integers(0, n, 96)]))
    V = g.voisins(P)
    assert V.min() >= 0 and V.max() < n and not (V == P[:, None]).any() and all(len(set(x)) == 16 for x in V.tolist())
    echelle = np.load(M.F_RED)['echelle'].astype(np.float32)
    code = L.ouvrir('tri_code')
    Q = vecteurs(code[P], echelle)
    forces = np.einsum('ikd,id->ik', vecteurs(code[V.ravel()], echelle).reshape(len(P), 16, -1), Q)
    groupe = g.groupe(P)
    for c in np.unique(groupe):                                 # exact parmi les groupes candidats
        moi = np.flatnonzero(groupe == c)
        cand = L.plages(g.debut[g.gv[c]], g.tailles[g.gv[c]])
        S = Q[moi] @ vecteurs(code[cand], echelle).T
        S[P[moi][:, None] == cand[None, :]] = -9
        assert (forces[moi] >= np.sort(S, axis=1)[:, -16][:, None] - 3e-3).all()
    meilleurs = torch.full((len(P), 17), -9.0)                  # exact parmi toutes les publications (17 : le point lui-même en est)
    for a in range(0, n, 1 << 13):
        S = torch.from_numpy(Q) @ torch.from_numpy(vecteurs(code[a:a + (1 << 13)], echelle)).T
        meilleurs = torch.cat([meilleurs, S.topk(min(17, S.shape[1]), dim=1).values], 1).topk(17, dim=1).values
    assert float((forces >= meilleurs[:, 16:17].numpy() - 1e-3).mean()) > 0.90


@pytest.fixture
def moteur_reel(essai, monkeypatch):
    """Le vrai Moteur sur moteur_essai, processeur seul ; les modèles de langue ne sont pas chargés."""
    monkeypatch.setattr(L, 'signature_oa', lambda: (L.lire_etat()['signature'], L.lire_etat()['n'], True))
    m = M.Moteur(processeur=True)
    m.B = 1 << 14                                               # petits blocs : moins de mémoire, mêmes résultats
    yield m
    del m.index, m
    gc.collect()


def recherches(m, f, nb=8, k=20):
    lignes = np.sort(np.random.default_rng(6).choice(m.couches['sujets'].n, nb, replace=False))
    Z = m.red.decoder(torch, torch.from_numpy(np.asarray(m.couches['sujets'].mm['code'][lignes])))
    index = [m.chercher_codes(Z[j:j + 1], ['oa'], k, False, dict(f))[0][0] for j in range(nb)]
    exact = [r[0] for r in m.chercher_codes(Z, ['oa'], k, False, dict(f, exact=True))]
    return index, exact


def rappel(index, exact):
    return float(np.mean([len({x[2] for x in a} & {x[2] for x in e}) / len(e) for a, e in zip(index, exact)]))


def test_essai_recherche_par_groupes(moteur_reel, monkeypatch):
    """96 000 points sondés dépassent 5 % des données d'essai : le moteur balaie tout. On force la voie de l'index."""
    monkeypatch.setattr(M.Moteur, 'PART_BALAYAGE', 1.0)
    index, exact = recherches(moteur_reel, {})
    assert moteur_reel._sondes[0] > 0                           # nombre de groupes lus (« balayage complet » sinon)
    assert all(len(x) == 20 and all(a[0] >= b[0] for a, b in zip(x, x[1:])) for x in index + exact)
    assert rappel(index, exact) >= 0.95
    for a, e in zip(index, exact):                              # mêmes forces des deux côtés pour les points communs
        fe = {x[2]: x[0] for x in e}
        assert all(abs(x[0] - fe[x[2]]) < 1e-5 for x in a if x[2] in fe)
    index, exact = recherches(moteur_reel, {'cites_min': 5})    # segment qualité seulement
    assert rappel(index, exact) >= 0.95


# Défaut réparé : les points sondés sont comptés avant les filtres d, année, citations > 5 et richesse : un filtre étroit laisse
# peu ou pas de points éligibles dans les groupes lus, sans repli ni avertissement
def test_essai_recherche_filtre_etroit(moteur_reel, monkeypatch):
    monkeypatch.setattr(M.Moteur, 'PART_BALAYAGE', 1.0)
    monkeypatch.setattr(L, 'POINTS_SONDES', 5000)               # 0,5 % des points (96 000 sur 312 M : 0,03 %)
    index, exact = recherches(moteur_reel, {'d_max': 0.2})
    assert all(len(x) == 20 for x in exact)
    assert rappel(index, exact) >= 0.9


def test_essai_fiches(essai):
    f = L.Fiches()
    n = L.lire_etat()['n']
    ids = np.load(os.path.join(essai, 'oa', 'cites.npy'), mmap_mode='r')
    lignes = np.unique(np.concatenate([[0, 1023, 1024, n - 1], np.random.default_rng(8).integers(0, n, 300)]))
    lu = f.lire(lignes)
    assert list(lu) == lignes.tolist()                          # citations exactes accordées à l'octet de la couche oa
    assert np.array_equal(M.octet_cites([lu[l]['cites'] for l in lignes.tolist()]), ids[lignes])
    an = np.load(os.path.join(essai, 'oa', 'an.npy'), mmap_mode='r')
    assert np.array_equal(M.octet_annee([lu[l]['annee'] for l in lignes.tolist()]), an[lignes])
    del f
    gc.collect()


# ---------------------------------------------------------------- deuxième lecture (2c0f2a6) : défauts des corrections, réparés
def ancien_etat_reel(cols, depuis=3600):
    """Donne à un petit index la forme exacte du vrai au 21/12/2026 : étapes finies, graphe2 en cours avec un rappel partiel, étalon sans
    signature, richesse finie sans « rangement », manifeste version 1, voisins des sujets sans note. Rend l'état."""
    n = len(cols['code'])
    vieux = time.time() - depuis
    q = np.linspace(0, 1, 11)
    np.savez(L.fichier('etalon_d', '.npz'), s=q * 2 - 1, d=1 - q, rho=-0.9, erreur=0.03)
    richesse = np.random.default_rng(4).integers(40, 255, n).astype(np.uint8)
    L.sauver('richesse_lignes', richesse)
    L.sauver('tri_richesse', richesse[L.ouvrir('ordre')[:]])
    L.sauver('richesse_comptes', np.ones(16, np.uint32))
    L.sauver('sujets_voisins', np.zeros((3, 16), np.uint32))
    L.sauver('sujets_groupe', np.zeros(3, np.uint32))
    e = L.lire_etat()
    M.ecrire_json(L.fichier('etat_richesse', '.json'), {'passe1': 9, 'passe2': 9, 'signature': e['signature'], 'mots': 1, 'cases_occupees': 1,
                                                        'fini': True, 'quantiles_bits': {'1': 20.5}})
    e['etapes']['graphe2'] = {'supers': 0, 'octets': 0, 'liste': 34, 'choix': 12}
    L.ecrire_etat(e)
    L.etape_graphe2(FauxTorch(), e, FauxRed(), cols, types.SimpleNamespace(limite=2))
    e = L.lire_etat()
    e['etapes']['graphe2']['rappel_partiel'] = {'points': 1000, 'rappel16_v2': 0.95}
    e['commence_le'] = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(vieux - 60))
    L.ecrire_etat(e)
    man = json.load(open(L.F_MANIFESTE, encoding='utf-8'))
    man = {k: v for k, v in man.items() if k not in ('parties', 'fichiers_par_ligne', 'empreinte_lignes', 'empreintes_fichiers_entiers')}
    man['version'] = 1
    M.ecrire_json(L.F_MANIFESTE, man)
    return e


def octets_du_dossier(sauf=()):
    return {f: open(os.path.join(L.DOSSIER, f), 'rb').read() for f in sorted(os.listdir(L.DOSSIER)) if f not in sauf}


def test_relancer_liens_sur_l_etat_reel_ne_refait_rien(modele, copie, monkeypatch):
    """« moteur.py liens » sur un état de la forme du vrai : ni groupes, ni rangement, ni graphe refaits ou refusés ; seul le manifeste est écrit
    (couches et mesures, toujours refaites, demandent le moteur entier : lues, pas essayées ici)."""
    ancien_etat_reel(copie)
    os.makedirs(os.path.join(M.MOTEUR, 'oa'), exist_ok=True)
    for c in L.TRI + ['theme']:
        np.save(os.path.join(M.MOTEUR, 'oa', c + '.npy'), copie[c])
    monkeypatch.setattr(L, 'signature_oa', lambda: ('essai', N, True))
    monkeypatch.setattr(M, 'Reduction', FauxRed)
    monkeypatch.setattr(M, 'memoire_gpu', lambda t: (0, 0, 0, 0))
    monkeypatch.setattr(torch.cuda, 'is_available', lambda: True)
    assert L.pret() == (True, '')                               # manifeste version 1 : lu
    ix = L.Index(moteur_faux())
    assert ix.graphe.version == 1 and 'richesse' in ix.tri and 'sujets' in ix.couches and ix.etalon()[2] == -0.9     # tout l'ancien est servi
    del ix
    gc.collect()
    avant = octets_du_dossier(sauf=['manifeste.json'])
    L.construire(types.SimpleNamespace(etapes='kmeans,ranger,graphe,manifeste', taille=None, sondes=None))
    assert octets_du_dossier(sauf=['manifeste.json']) == avant
    man = json.load(open(L.F_MANIFESTE, encoding='utf-8'))
    assert man['version'] == 2 and man['parties']['richesse'] and man['parties']['graphe2'] is None and L.pret() == (True, '')
    assert all(L.verifier_morceau(s) for s in range(len(man['morceaux'])))
    e = L.lire_etat()                                           # graphe2 en cours : aucune étape finie n'est refusée
    for nom in ('ranger', 'graphe', 'graphe2', 'mesures', 'mesures2', 'richesse', 'manifeste'):
        L.exiger(e, nom, 'kmeans', 'ranger', 'graphe')


def test_manifeste_sans_carte_graphique(modele, copie, monkeypatch):
    """L'étape « manifeste » seule ne demande pas la carte graphique (elle ne fait que lire et calculer des empreintes) et n'écrit que son fichier."""
    monkeypatch.setattr(L, 'signature_oa', lambda: ('essai', N, True))
    monkeypatch.setattr(torch.cuda, 'is_available', lambda: pytest.fail('la carte graphique est demandée'))
    if os.path.exists(L.F_MANIFESTE):
        os.remove(L.F_MANIFESTE)
    avant = octets_du_dossier(sauf=['manifeste.json'])
    L.construire(types.SimpleNamespace(etapes='manifeste'))
    assert octets_du_dossier(sauf=['manifeste.json']) == avant
    man = json.load(open(L.F_MANIFESTE, encoding='utf-8'))
    assert man['version'] == 2 and man['n'] == N and all(L.verifier_morceau(s) for s in range(len(man['morceaux'])))


def test_les_etapes_qui_lisent_tout_l_index_bornent_leur_memoire(modele, copie, monkeypatch):
    """Le 23/12/2026, « manifeste » et « mesures2 » ont pris toute la mémoire de la machine. La borne est posée avant chacune ; --memoire la remplace."""
    import liens_reels
    suite = []
    monkeypatch.setattr(liens_reels, 'borner_memoire', lambda mo: suite.append(mo))
    monkeypatch.setattr(L, 'signature_oa', lambda: ('essai', N, True))
    for nom in ('manifeste', 'mesures2', 'titres', 'ranger'):
        monkeypatch.setattr(L, 'etape_' + nom, lambda *a, nom=nom: suite.append(nom))
    L.construire(types.SimpleNamespace(etapes='titres,manifeste'))
    assert suite == ['titres', 3000, 'manifeste']
    suite.clear()
    L.construire(types.SimpleNamespace(etapes='titres,manifeste', memoire=1200))
    assert suite == [1200, 'titres', 1200, 'manifeste']
    suite.clear()
    os.makedirs(os.path.join(M.MOTEUR, 'oa'), exist_ok=True)
    for c in L.TRI + ['theme']:
        np.save(os.path.join(M.MOTEUR, 'oa', c + '.npy'), copie[c])
    monkeypatch.setattr(M, 'Reduction', FauxRed)
    monkeypatch.setattr(M, 'memoire_gpu', lambda t: (0, 0, 0, 0))
    monkeypatch.setattr(torch.cuda, 'is_available', lambda: True)
    L.construire(types.SimpleNamespace(etapes='ranger,mesures2,manifeste', taille=None, sondes=None))
    assert suite == ['ranger', 6000, 'mesures2', 3000, 'manifeste']


def test_defaut_richesse_coupee_pendant_le_rangement(copie, monkeypatch):
    ancien_etat_reel(copie)
    vrai = L.creer

    def creer(*a):
        vrai(*a)                                                # le fichier existe, vide ; coupé avant de le remplir
        raise Coupure
    monkeypatch.setattr(L, 'creer', creer)
    with contextlib.suppress(Coupure):
        L.etape_richesse(None, L.lire_etat(), None, None, ARGS)
    gc.collect()
    ix = L.Index(moteur_faux())
    servi = np.array(ix.tri['richesse']) if 'richesse' in ix.tri else None
    juste = L.ouvrir('richesse_lignes')[:][L.ouvrir('ordre')[:]]
    del ix
    gc.collect()
    assert servi is None or np.array_equal(servi, juste)


def test_defaut_anciens_fichiers_sans_signature_apres_de_nouveaux_codes(copie, monkeypatch):
    ancien_etat_reel(copie)
    cols = jeu(graine=2)
    cols['d'] = np.round((0.3 - 0.3 * vecteurs(cols['code'])[:, 0]).clip(0, 1) * 65535).astype('<u2')
    for f in ('etalon_d.npz', 'sujets_voisins.npy', 'sujets_groupe.npy'):                 # écrits une heure avant les nouveaux codes
        os.utime(os.path.join(L.DOSSIER, f), (time.time() - 3600,) * 2)
    e = monde(monkeypatch, M.MOTEUR, cols, signature='autre')
    e['commence_le'] = time.strftime('%Y-%m-%d %H:%M:%S')
    L.ecrire_etat(e)
    os.makedirs(os.path.join(M.MOTEUR, 'oa'), exist_ok=True)
    M.ecrire_json(os.path.join(M.MOTEUR, 'oa', 'index.json'), {'signature': 'autre', 'n': N, 'date': e['commence_le']})
    etapes(e, cols, 'kmeans', 'ranger')
    ix = L.Index(moteur_faux())
    obtenu, couches = float(ix.d_de_sim(0.0)), dict(ix.couches)
    del ix
    gc.collect()
    assert (obtenu, couches) == (pytest.approx(0.3, abs=0.02), {})


def test_defaut_graphe2_lance_deux_fois(modele, copie, monkeypatch):
    e = ancien_etat_reel(copie)                                 # deux super-groupes faits
    vrai, fait, refus = L.ecrire_etat, [0], []
    second = L.lire_etat()                                      # ce que lit un deuxième programme lancé au même moment

    def ecrire(x, *p):
        vrai(x, *p)
        fait[0] += 1
        if fait[0] == 2:                                        # le premier est deux super-groupes plus loin ; le deuxième en fait un, puis s'arrête
            monkeypatch.setattr(L, 'ecrire_etat', vrai)
            try:
                L.etape_graphe2(FauxTorch(), second, FauxRed(), copie, types.SimpleNamespace(limite=1))
            except (SystemExit, OSError) as err:
                refus.append(err)                               # attendu : refusé, un autre programme fait déjà cette étape
    monkeypatch.setattr(L, 'ecrire_etat', ecrire)
    etapes(L.lire_etat(), copie, 'graphe2')
    assert L.lire_etat()['etapes']['graphe2']['fini']
    assert open(L.fichier('graphe2', '.bin'), 'rb').read() == open(os.path.join(modele[0], 'liens', 'graphe2.bin'), 'rb').read()


def test_defaut_verrou_en_cours_d_effacement(copie, monkeypatch):
    e, vrai, essais = L.lire_etat(), os.open, []

    def ouvrir(chemin, *a, **k):
        if str(chemin).endswith('.verrou') and len(essais) < 2:
            essais.append(1)
            raise PermissionError(13, 'Permission denied', chemin)
        return vrai(chemin, *a, **k)
    monkeypatch.setattr(L.os, 'open', ouvrir)
    e['etapes']['graphe2']['supers'] = 7
    L.ecrire_etat(e, 'graphe2')
    assert L.lire_etat()['etapes']['graphe2']['supers'] == 7


def test_defaut_rappel_efface_par_graphe2(copie):
    ancien_etat_reel(copie)
    en_cours, mesure = L.lire_etat(), L.lire_etat()             # graphe2 tourne, mesures2 est lancé à côté
    mesure['etapes']['graphe2']['rappel_partiel'] = {'points': 1000, 'rappel16_v2': 0.99}
    L.partie(('etapes', 'graphe2', 'rappel'), ('etapes', 'graphe2', 'rappel_partiel'))(L.ecrire_etat)(mesure)
    en_cours['etapes']['graphe2']['supers'] += 1
    L.partie('graphe2')(L.ecrire_etat)(en_cours)
    st = L.lire_etat()['etapes']['graphe2']
    assert (st['supers'], st['rappel_partiel']['rappel16_v2']) == (3, 0.99)


def test_defaut_etape_d_anciens_codes_ecrase_la_nouvelle_construction(copie, monkeypatch):
    vieux = L.lire_etat()
    monde(monkeypatch, M.MOTEUR, jeu(graine=3), signature='autre')
    with contextlib.suppress(SystemExit):
        L.partie('graphe2')(L.ecrire_etat)(vieux)
    assert L.lire_etat()['signature'] == 'autre'


def test_defaut_manifeste_pendant_graphe2(copie):
    ancien_etat_reel(copie)
    etapes(L.lire_etat(), copie, 'manifeste')
    man = json.load(open(L.F_MANIFESTE, encoding='utf-8'))
    assert not [f for f in man['fichiers'] if 'graphe2' in f or 'voisins2' in f]


@pytest.mark.parametrize('etape', ['graphe', 'graphe2'])
def test_reprise_coupee_a_la_derniere_ecriture(modele, copie, monkeypatch, etape):
    """Coupé juste avant d'écrire « fini » : la reprise finit, mêmes octets."""
    e = L.lire_etat()
    S = len(L.ouvrir('super_debut')) - 1
    e['etapes'][etape] = {'supers': 0, 'octets': 0, 'liste': 34, 'choix': 12}
    L.ecrire_etat(e)
    assert couper_puis_reprendre(monkeypatch, e, copie, etape, S + 1)
    assert L.lire_etat()['etapes'][etape]['fini']
    assert open(L.fichier(etape, '.bin'), 'rb').read() == open(os.path.join(modele[0], 'liens', etape + '.bin'), 'rb').read()


def test_defaut_ranger_coupe_a_la_derniere_ecriture(modele, copie, monkeypatch):
    e = refaire_rangement(monkeypatch, copie)
    fait, vrai = [0], L.ecrire_etat
    monkeypatch.setattr(L, 'ecrire_etat', lambda x: (fait.__setitem__(0, fait[0] + 1), vrai(x)))
    etapes(e, copie, 'ranger')                                  # nombre d'écritures d'un passage entier
    monkeypatch.setattr(L, 'ecrire_etat', vrai)
    e = refaire_rangement(monkeypatch, copie)
    assert couper_puis_reprendre(monkeypatch, e, copie, 'ranger', fait[0])
    assert L.lire_etat()['etapes']['ranger']['fini'] and meme_rangement(modele)


def test_defaut_un_seul_balayage_complet_par_lot(moteur_reel, monkeypatch):
    """Seuils ramenés à la taille des données d'essai ; filtre que presque aucun point ne passe."""
    monkeypatch.setattr(L, 'POINTS_SONDES', 1200)
    monkeypatch.setattr(M.Moteur, 'POINTS_LOT', 13000)
    passes = []

    def balayer_rangee(Q, k, par_cat, f, A, raison=''):
        passes.append(len(Q))
        moteur_reel._ec_parts.append(None)
        return np.zeros((len(Q), 1, k), np.float32), np.full((len(Q), 1, k), -1, np.int64)
    monkeypatch.setattr(moteur_reel, 'balayer_rangee', balayer_rangee)
    s = moteur_reel.couches['sujets']
    Z = moteur_reel.red.decoder(torch, torch.from_numpy(np.asarray(s.mm['code'][[10, 9000, 20000, 37000]])))
    moteur_reel.chercher_codes(Z, ['oa'], 20, False, {'d_max': 0.01})
    assert passes == [4]


def test_defaut_filtre_presque_vide_n_elargit_pas(moteur_reel, monkeypatch):
    monkeypatch.setattr(M.Moteur, 'PART_BALAYAGE', 99.0)
    monkeypatch.setattr(M.Moteur, 'ELARGIR', (1, 2))            # le deuxième tour suffit à le voir
    ix = moteur_reel.index
    ix.tri['richesse'] = ix.rangee.mm['richesse'] = np.where(np.random.default_rng(1).random(ix.etat['n']) < 0.01, 10, 200).astype(np.uint8)
    monkeypatch.setattr(L, 'POINTS_SONDES', 12000)
    s = moteur_reel.couches['sujets']
    Z = moteur_reel.red.decoder(torch, torch.from_numpy(np.asarray(s.mm['code'][100:32100:4000])))
    moteur_reel.chercher_codes(Z, ['oa'], 20, False, {'richesse_min': 16.0})
    assert [a['sonde_elargie'] for a in moteur_reel._recherche_appels] == [1]

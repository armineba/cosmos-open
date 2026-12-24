# -*- coding: utf-8 -*-
"""titres.rs contre les fonctions Python de liens.py : mêmes octets, sur des titres ordinaires, tordus et invalides. Sauté, avec la raison, sans rustc."""
import os
import shutil
import subprocess
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import liens as L  # noqa: E402
import titres_rust as T  # noqa: E402
from test_liens import ARGS, octets_mots, petits_titres  # noqa: E402, F401


@pytest.fixture(scope='module', autouse=True)
def bibliotheque(tmp_path_factory):
    """titres.rs compilé dans un dossier temporaire : rien n'est lu ni écrit ailleurs."""
    if not shutil.which('rustc'):
        pytest.skip('rustc absent : la version Rust ne peut pas être compilée, liens.py garde la version Python')
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(T, 'DOSSIER', str(tmp_path_factory.mktemp('rust')))
        mp.delenv('COSMOS_SANS_RUST', raising=False)
        T._VU.clear()
        f = T.compiler()
        assert os.listdir(T.DOSSIER) == [os.path.basename(f)]    # un seul fichier, au nom de la source
        yield
        T._VU.clear()


def deux_fois(mp, f):
    """f() en Rust puis en Python."""
    assert T.actif()
    r = f()
    with mp.context() as m:
        m.setenv('COSMOS_SANS_RUST', '1')
        assert not T.actif()
        return r, f()


def pareil(a, b):
    assert type(a) is type(b)
    if isinstance(a, tuple):
        assert len(a) == len(b)
        for x, y in zip(a, b):
            pareil(x, y)
    else:
        assert a.dtype == b.dtype and np.array_equal(a, b)


def comparer(mp, titres, bits=16, ligne=0, part=0.9, graine=0):
    """Toutes les fonctions, à la suite, sur ces titres (octets). Rend le nombre de paires."""
    o, lg = np.frombuffer(b''.join(titres), np.uint8), np.array([len(t) for t in titres], np.int64)
    utile = np.random.default_rng(graine).integers(0, 256, 1 << bits, np.uint8) < 256 * part
    vrai = L.mots_titres                                        # Python range en 2^26 cases ; ici en 2^bits, les mêmes bits du haut
    mp.setattr(L, 'mots_titres', lambda a, b: (lambda t, c: (t, c >> 26 - bits))(*vrai(a, b)))
    (nr, kr), (np_, kp) = deux_fois(mp, lambda: L.paires_titres(o, lg, ligne, utile))
    R = L.Richesse(np.ones(16, np.uint32))
    R.bits = np.random.default_rng(graine).integers(0, 90, 1 << bits, np.uint8) * np.float32(0.25 if graine % 2 else 0.275)   # des quarts : 2 × somme tombe souvent sur ,5
    mp.setattr(L, 'CASES_MOTS', 1 << bits)
    pareil(*deux_fois(mp, lambda: L.compter_titres(o, lg)))
    pareil(*deux_fois(mp, lambda: L.richesse_titres(o, lg, R)))
    mp.setattr(L, 'CASES_MOTS', 1 << 26)
    mp.setattr(L, 'mots_titres', vrai)
    pareil((nr, np.sort(kr)), (np_, np.sort(kp)))
    k = np.sort(kr)
    c, p = deux_fois(mp, lambda: L.coder_paires(k))
    pareil(c, p)
    if len(k):
        x, y = deux_fois(mp, lambda: L.lire_morceau(c[1].astype(np.uint32), c[2].astype(np.uint32), c[0]))
        pareil(x, y)
        assert np.array_equal(x, k)
    return len(k)


TORDUS = ['', 'a', 'ab', '42', '4a', 'x' * 65535, 'é' * 32767, 'mot ' * 300, 'mot%d ' * 1, ' '.join('m%dx' % i for i in range(700)), 'ÀÉÎÕÜ×ÞßŸ', 'RISK‐NEUTRAL “Énergie”',
          'électricité\u00a0: prix', '電力市場 の 価格', 'цена на электроэнергию', 'أسعار الكهرباء', '🙂🙂 énergie', '\0\0ab\0', 'fin\u2009espace', 'ª µ º', 'A' * 3 + '\u200b' + 'B' * 3]


def test_titres_tordus(monkeypatch):
    t = [x.encode('utf-8') for x in TORDUS]
    assert comparer(monkeypatch, t) > 600
    for x in t:
        comparer(monkeypatch, [x], part=1.0)
    comparer(monkeypatch, t[::-1], bits=26, ligne=312_280_205, part=1.0)
    comparer(monkeypatch, t, ligne=(1 << 32) - len(t))
    assert comparer(monkeypatch, []) == comparer(monkeypatch, [b'']) == comparer(monkeypatch, [b'', b'', b'a', b'7 8']) == 0


@pytest.mark.parametrize('graine', range(6))
def test_octets_invalides(monkeypatch, graine):
    """Octets au hasard, surtout ceux que mots_index regarde (C2, C3, E2 80…), dans n'importe quel ordre, à cheval sur deux titres compris."""
    g = np.random.default_rng(graine)
    utiles = np.frombuffer(b'\xc2\xc2\xc3\xc3\xe2\xe2\xe2\x80\x80\x80\x80\x97\x9e\x9f\xa0\xbf\xff\x00  --AZaz0099', np.uint8)
    for _ in range(150):
        nt = int(g.integers(1, 40))
        t = [(g.choice(utiles, n) if g.random() < 0.8 else g.integers(0, 256, n)).astype(np.uint8).tobytes() for n in g.integers(0, [2, 5, 12, 60][g.integers(4)] + 1, nt)]
        comparer(monkeypatch, t, bits=int(g.choice([4, 10, 16])), ligne=int(g.integers(0, 1 << 31)), part=g.random(), graine=graine)


def test_paquets_de_50000(monkeypatch):
    """Un caractère coupé en fin de titre mange le début du suivant, sauf d'un paquet de 50 000 titres à l'autre : pareil des deux côtés."""
    for fin in (b'ab\xc2', b'ab\xe2\x80', b'ab\xc3', b'ab\xe2'):
        t = [b'cd ef'] * 100_002
        for i in (7, 49_999, 99_998, 99_999):
            t[i], t[i + 1] = fin, b'\x80gh ij'
        comparer(monkeypatch, t, part=1.0)


def test_etape_entiere(petits_titres, monkeypatch):             # noqa: F811
    """L'index construit en Rust et en Python : mêmes fichiers, octet pour octet."""
    def refaire():
        petits_titres.ix = None
        os.remove(L.fichier('etat_mots', '.json'))
        L.etape_mots(None, petits_titres.etat, None, None, ARGS)
        return octets_mots()
    journal = []
    monkeypatch.setattr(L, 'dire', journal.append)
    rust, python = deux_fois(monkeypatch, refaire)
    assert rust == python and len(rust['mots_liste.bin']) > 5000
    dit = [x for x in journal if 'découpage en' in x]           # une fois par passage : un temps relu plus tard se rattache à sa version
    assert len(dit) == 2 and dit[0].startswith('mots : découpage en Rust (titres_') and dit[1].startswith('mots : découpage en Python (COSMOS_SANS_RUST')


def test_etape_richesse_entiere(petits_titres, monkeypatch):    # noqa: F811
    """La richesse des titres calculée en Rust et en Python : mêmes fichiers, octet pour octet."""
    n, vrai = petits_titres.etat['n'], L._puissances
    etat = dict(petits_titres.etat, etapes={'kmeans': {'fini': True}, 'ranger': {'fini': True}})
    L.sauver('ordre', np.random.default_rng(1).permutation(n).astype(np.uint32))
    L.sauver('groupe_debut', np.array([0, n]))
    petits_titres.ix, journal = None, []
    monkeypatch.setattr(L, 'dire', journal.append)
    monkeypatch.setattr(L, '_puissances', lambda m: vrai(min(m, 1 << 20)))   # 80 millions sinon : 1,3 Go

    def refaire():
        os.remove(L.fichier('etat_richesse', '.json'))
        L.etape_richesse(None, etat, None, None, ARGS)
        return {x: open(L.fichier(x), 'rb').read() for x in ('richesse_comptes', 'richesse_lignes', 'tri_richesse')}
    rust, python = deux_fois(monkeypatch, refaire)
    assert rust == python and len(set(rust['richesse_lignes'][-n:])) > 50
    assert [x.split(' (')[0] for x in journal if 'découpage en' in x] == ['richesse : découpage en Rust', 'richesse : découpage en Python']


def test_refus_et_repli(monkeypatch):
    o, lg, utile = np.frombuffer(b'abcd', np.uint8), np.array([4], np.int64), np.ones(16, bool)
    for faux in (lambda: T.paires_titres(o, lg + 1, 0, utile), lambda: T.paires_titres(o, np.array([5, -1]), 0, utile), lambda: T.paires_titres(o, lg, 0, utile[:9]),
                 lambda: T.paires_titres(o, lg, 1 << 32, utile), lambda: T.lire_morceau(np.array([1]), np.array([3]), o)):
        with pytest.raises((ValueError, RuntimeError)):
            faux()
    with monkeypatch.context() as m:                            # bibliothèque absente : Python, et c'est dit
        m.setattr(T, 'DOSSIER', os.path.join(T.DOSSIER, 'vide'))
        m.setattr(T, '_VU', {})
        assert T.actif() is None and L.paires_titres(o, lg, 0, np.ones(1 << 26, bool))[0].tolist() == [1]
        assert T.version().startswith('Python (titres.rs pas compilé')


def test_rien_n_est_cree_sans_compiler(tmp_path):
    """Dans un clone neuf, importer liens et demander l'état ne crée aucun dossier pour Rust, ni dans le dépôt ni à côté."""
    clone = tmp_path / 'clone'
    (clone / 'cosmos').mkdir(parents=True)
    for f in os.listdir(T.ICI):
        if f.endswith(('.py', '.json', '.rs')):
            shutil.copy(os.path.join(T.ICI, f), clone / 'cosmos')
    env = {k: v for k, v in os.environ.items() if k not in ('COSMOS_TITRES_RUST', 'COSMOS_SANS_RUST')}
    for commande in (['-c', 'import sys; sys.path.insert(0, "cosmos"); import liens; assert liens.titres_rust.actif() is None'], ['cosmos/titres_rust.py', 'etat']):
        r = subprocess.run([sys.executable, '-B', *commande], cwd=clone, env=env, capture_output=True)
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')
    crees = {os.path.relpath(os.path.join(d, x), clone).replace(os.sep, '/') for d, dossiers, _ in os.walk(clone) for x in dossiers}
    assert crees <= {'cosmos', 'brut', 'brut/_cosmos'}          # brut/_cosmos : outils.py, à l'import


def test_vieille_bibliotheque_jamais_chargee(monkeypatch, tmp_path):
    """titres.rs change après sa compilation : la bibliothèque d'avant reste sur le disque, elle n'est plus lue ; recompiler suffit."""
    assert T.version() == 'Rust (%s)' % os.path.basename(T.chemin())
    neuf = tmp_path / 'titres.rs'
    neuf.write_bytes(open(T.SOURCE, 'rb').read() + b'// autre version\n')
    monkeypatch.setattr(T, 'SOURCE', str(neuf))
    monkeypatch.setattr(T, '_VU', {})
    assert T.actif() is None and T.version().startswith('Python (titres.rs a changé depuis sa compilation')
    T.compiler()
    assert T.actif() and T.version() == 'Rust (%s)' % os.path.basename(T.chemin()) and len(os.listdir(T.DOSSIER)) == 2
    monkeypatch.setenv('COSMOS_SANS_RUST', '1')
    assert T.version() == 'Python (COSMOS_SANS_RUST est posé)'

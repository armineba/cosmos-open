# -*- coding: utf-8 -*-
"""titres.rs vu de Python : les calculs des étapes « mots » et « richesse » de liens.py, compilés. Facultatif : sans bibliothèque compilée, liens.py
fait les mêmes calculs en Python (mêmes octets, plus lentement). Ne sert qu'à construire ces deux étapes, pas à répondre.

    python cosmos/titres_rust.py compiler     (demande rustc ; rien d'autre n'est téléchargé ni installé)
    python cosmos/titres_rust.py etat

La bibliothèque va dans brut/_rust/ (hors de git ; COSMOS_TITRES_RUST le déplace), fichiers de travail de rustc compris. Seul « compiler » crée ce dossier. Son nom
porte l'empreinte de titres.rs : après un changement de la source, l'ancienne n'est jamais chargée, les calculs se font en Python jusqu'à la
prochaine compilation, et le journal de l'étape le dit. COSMOS_SANS_RUST=1 impose Python."""
import ctypes
import glob
import hashlib
import os
import subprocess
import sys

import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(ICI, 'titres.rs')
DOSSIER = os.environ.get('COSMOS_TITRES_RUST') or os.path.join(os.path.dirname(ICI), 'brut', '_rust')
_VU = {}


def chemin():
    with open(SOURCE, 'rb') as f:
        e = hashlib.sha256(f.read().replace(b'\r\n', b'\n')).hexdigest()[:16]
    return os.path.join(DOSSIER, 'titres_%s%s' % (e, '.dll' if os.name == 'nt' else '.so'))


def compiler():
    """Compile titres.rs si ce n'est pas déjà fait. -> chemin de la bibliothèque ; RuntimeError avec le message de rustc sinon."""
    but = chemin()
    if not os.path.exists(but):
        os.makedirs(DOSSIER, exist_ok=True)
        neuf = '%s.%d.neuf' % (but, os.getpid())
        r = subprocess.run(['rustc', '--edition', '2021', '--crate-type', 'cdylib', '--crate-name', 'titres', '-C', 'opt-level=3', '-C', 'strip=symbols', '-o', neuf, SOURCE],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, TMP=DOSSIER, TEMP=DOSSIER, TMPDIR=DOSSIER))
        if r.returncode:
            raise RuntimeError('titres.rs ne compile pas\n' + r.stderr)
        os.replace(neuf, but)
        for f in glob.glob(glob.escape(neuf[:-5]) + '.*'):        # ce que l'éditeur de liens laisse à côté
            os.remove(f)
    _VU.clear()
    return but


def actif():
    """La bibliothèque chargée, ou None : pas compilée, ou COSMOS_SANS_RUST posé."""
    if os.environ.get('COSMOS_SANS_RUST'):
        return None
    if 'b' not in _VU:
        f = chemin()
        _VU['b'] = ctypes.CDLL(f) if os.path.exists(f) else None
    return _VU['b']


def version():
    """Ce qui fera les calculs, et pourquoi si c'est Python : pour le journal des étapes."""
    if actif():
        return 'Rust (%s)' % os.path.basename(chemin())
    if os.environ.get('COSMOS_SANS_RUST'):
        return 'Python (COSMOS_SANS_RUST est posé)'
    vieilles = glob.glob(os.path.join(glob.escape(DOSSIER), 'titres_*' + os.path.splitext(chemin())[1]))
    return 'Python (%s : « python cosmos/titres_rust.py compiler »)' % ('titres.rs a changé depuis sa compilation' if vieilles else 'titres.rs pas compilé')


def _appeler(nom, *args):
    f = getattr(actif(), nom)
    f.restype = ctypes.c_int64
    n = f(*(ctypes.c_void_p(a.ctypes.data) if isinstance(a, np.ndarray) else ctypes.c_uint64(a) for a in args))
    if n < 0:
        raise RuntimeError('titres.rs : %s a refusé ses données' % nom)
    return n


def _tableau(a, dtype):
    """Contigu et du bon type (copié sinon) : le programme lit la mémoire telle quelle."""
    return np.ascontiguousarray(a, dtype=dtype)


def _titres(octets, longs, table, dtype):
    octets, longs, table = _tableau(octets, np.uint8), _tableau(longs, np.int64), _tableau(table, dtype)
    if int(longs.sum()) != len(octets) or not len(table) or len(table) & len(table) - 1:
        raise ValueError('titres : longueurs ou table incohérentes')
    return octets, longs, table, len(table).bit_length() - 1


def paires_titres(octets, longs, ligne, utile):
    octets, longs, utile, bits = _titres(octets, longs, utile, np.bool_)
    if not 0 <= ligne <= (1 << 32) - len(longs):
        raise ValueError('titres : première ligne hors de 32 bits')
    nombre, k = np.zeros(len(longs), np.uint8), np.empty(len(octets) // 2, np.uint64)   # un mot a deux octets au moins
    n = _appeler('paires_titres', octets, len(octets), longs, len(longs), ligne, utile, bits, nombre, k, len(k))
    return nombre, k[:n].copy()


def compter_titres(octets, longs, cases):
    octets, longs, _, _ = _titres(octets, longs, np.zeros(1, np.uint8), np.uint8)
    u, c = np.empty(len(octets) // 2, np.int64), np.empty(len(octets) // 2, np.int64)
    n = _appeler('compter_titres', octets, len(octets), longs, len(longs), int(cases).bit_length() - 1, u, c, len(u))
    return u[:n].copy(), c[:n].copy()


def richesse_titres(octets, longs, table):
    octets, longs, table, bits = _titres(octets, longs, table, np.float32)
    r = np.empty(len(longs), np.uint8)
    _appeler('richesse_titres', octets, len(octets), longs, len(longs), table, bits, r)
    return r


def coder_paires(k):
    k, ecrits = _tableau(k, np.uint64), np.zeros(1, np.uint64)
    o, c, t = np.empty(5 * len(k), np.uint8), np.empty(len(k), np.uint32), np.empty(len(k), np.uint32)
    n = _appeler('coder_paires', k, len(k), o, c, t, ecrits)
    return o[:int(ecrits[0])].copy(), c[:n].astype(np.int64), t[:n].astype(np.int64)


def lire_morceau(c, tc, o):
    c, tc, o = _tableau(c, np.uint32), _tableau(tc, np.uint32), _tableau(o, np.uint8)
    if len(c) != len(tc) or int(tc.sum(dtype=np.int64)) != len(o):
        raise ValueError('titres : octets par case incohérents')
    k = np.empty(int(np.count_nonzero(o >= 128)), np.uint64)
    n = _appeler('lire_morceau', c, tc, len(c), o, len(o), k, len(k))
    return k[:n]


if __name__ == '__main__':
    if sys.argv[1:] == ['compiler']:
        print(compiler())
    elif sys.argv[1:] == ['etat']:
        print('découpage en ' + version())
    else:
        sys.exit(__doc__)

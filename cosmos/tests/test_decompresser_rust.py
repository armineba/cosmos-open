# -*- coding: utf-8 -*-
"""cosmos::decompresser (cosmos/noyau/rust/decompresser.rs) contre zlib : les mêmes octets, et les mêmes flux refusés. zlib fait foi, sauf pour les octets en trop, qu'il ignore et
que nous refusons. Trois sortes de flux : ceux que zlib écrit, les mêmes abîmés, et ceux, écrits ici bit à bit, qu'il n'écrit jamais (codes de 15 bits, bancals, incomplets)."""
import os
import random
import sys
import zlib

import pytest

pytest.importorskip('wasmtime')

ICI = os.path.dirname(os.path.abspath(__file__))
NOYAU = os.path.join(os.path.dirname(ICI), 'noyau')
sys.path[:0] = [os.path.join(NOYAU, 'rust'), NOYAU, ICI]

import rust_noyau as R
from edition_essai import Edition

try:
    R.outils()
    MANQUE = ''
except R.RustAbsent as e:
    MANQUE = str(e)
pytestmark = pytest.mark.skipif(bool(MANQUE), reason=MANQUE or 'prêt')

SOURCE = '''
pub fn un(o: &[u8], n: usize) -> Result<Vec<u8>, String> { cosmos::decompresser(o, n).map_err(String::from) }
pub fn plusieurs(l: Vec<Vec<u8>>, n: Vec<usize>) -> Vec<Result<Vec<u8>, String>> { l.iter().zip(n).map(|(o, n)| un(o, n)).collect() }
'''
FAUTES = 'flux comprimé abîmé', 'flux comprimé coupé', "le flux comprimé rend plus d'octets que prévu", 'des octets en trop après la fin du flux comprimé'


@pytest.fixture(scope='module')
def module():
    return R.compiler(SOURCE, cosmos=True)


def juge(flux, n):
    """Ce que dit zlib : les octets, ou None."""
    d = zlib.decompressobj(-15)
    try:
        o = d.decompress(flux, n + 1)
        if len(o) <= n and not d.eof:
            o += d.decompress(d.unconsumed_tail, n + 1)
    except zlib.error:
        return None
    return o if d.eof and len(o) <= n and not d.unused_data else None


def comparer(module, cas):
    """cas : [(flux, au_plus)]. -> combien sont acceptés"""
    r = module.appeler('plusieurs', [[f for f, _ in cas], [n for _, n in cas]], memoire=1 << 30, hote=Edition())
    assert r.erreur is None, (r.erreur, r.ligne)
    bons = 0
    for (flux, n), (sorte, x) in zip(cas, r.valeur):
        voulu = juge(flux, n)
        assert (bytes(x) if sorte == 'Ok' else None) == voulu and (sorte == 'Ok' or x in FAUTES), (flux.hex()[:400], len(flux), n, sorte, x[:80])
        bons += sorte == 'Ok'
    return bons


def comprimer(o, niveau=9, fenetre=15, memoire=8, facon=0):
    c = zlib.compressobj(niveau, zlib.DEFLATED, -fenetre, memoire, facon)
    return c.compress(o) + c.flush()


# ---- les flux de zlib, justes puis abîmés

def donnees(g):
    n = g.randrange(g.choice((1, 2, 3, 6, 31, 301, 3001, 40001)))
    mots = [g.randbytes(g.randrange(1, 40)) for _ in range(20)]
    return g.choice((
        lambda: g.randbytes(n), lambda: bytes([g.randrange(256)]) * n, lambda: bytes(g.choices(b'abcdefgh \n', k=n)), lambda: b''.join(g.choices(mots, k=n // 20)),
        lambda: (g.randbytes(g.randrange(1, 20)) * (n + 1))[:n], lambda: bytes(min(255, int(g.expovariate(.1))) for _ in range(n)),
        lambda: b''.join(x.to_bytes(4, 'little') for x in sorted(g.randrange(1 << 24) for _ in range(n // 4)))))()


def abimer(g, f):
    f, k = bytearray(f), g.randrange(6)
    if k == 0:
        return bytes(f[:g.randrange(len(f) + 1)])
    if k == 1:
        return bytes(f + g.randbytes(g.randrange(1, 9)))
    if k == 2:
        return g.randbytes(g.randrange(1, 200))
    for _ in range(g.randrange(1, 4)):
        f[g.randrange(min(len(f), g.choice((3, 60, 10 ** 9))))] ^= 1 << g.randrange(8)
    return bytes(f)


def test_flux_de_zlib(module):
    g, bons, abimes = random.Random(11), [], []
    for _ in range(600):
        o = donnees(g)
        f = comprimer(o, g.randrange(10), g.randrange(9, 16), g.randrange(1, 10), g.randrange(5))
        bons.append((f, len(o) + g.choice((0, 0, 1, 1000))))
        abimes.append((abimer(g, f), max(0, len(o) + g.choice((-1, 0, 1000, 300000)))))
    assert comparer(module, bons) == 600
    assert 50 < comparer(module, abimes) < 500


def test_coupe_partout(module):
    """Coupé après chacun de ses octets, un flux est toujours refusé ; avec un octet de plus aussi ; une place de moins aussi."""
    o = b' '.join(b'%d' % (x * x) for x in range(150))
    for f in comprimer(o), comprimer(o, facon=zlib.Z_FIXED), comprimer(o, 0):
        assert comparer(module, [(f[:k], len(o)) for k in range(len(f))] + [(f + b'\0', len(o)), (f, len(o) - 1), (f, 0)]) == 0
        assert comparer(module, [(f, len(o)), (f, len(o) + 1)]) == 2


# ---- les flux que zlib n'écrit pas

class Bits:
    def __init__(self):
        self.v = self.n = 0

    def met(self, x, n):
        self.v |= x << self.n
        self.n += n

    def code(self, c):
        self.met(int(format(c[0], '0%db' % c[1])[::-1], 2), c[1])       # un code s'écrit le bit du haut d'abord


def profondeurs(g, n, plus):
    """n codes qui remplissent tout juste l'arbre, au plus « plus » bits chacun."""
    if n == 1:
        return [1]
    l, creuse = [1, 1], g.random() < .5
    while len(l) < n:
        libres = [k for k, x in enumerate(l) if x < plus]
        if not libres:
            return profondeurs(g, n // 2, plus)
        k = max(libres, key=lambda k: l[k]) if creuse and g.random() < .9 else g.choice(libres)
        l[k] += 1
        l.append(l[k])
    g.shuffle(l)
    return l


def arbre(g, taille, garde=None):
    """Le nombre de bits de chaque symbole ; de temps en temps, un arbre qui ne tient pas debout."""
    l = profondeurs(g, min(taille, g.choice((1, 2, 3, 10, taille, g.randrange(1, taille + 1)))), 15)
    x = g.sample(range(taille), len(l))
    if garde is not None and garde not in x and g.random() < .97:
        x[0] = garde
    r = [0] * taille
    for a, b in zip(x, l):
        r[a] = b
    if g.random() < .04:
        r[g.randrange(taille)] = g.randrange(16)
    return r


def codes(l):
    """{symbole: (code, bits)} (RFC 1951, 3.2.2)"""
    c, r = 0, {}
    for b in range(1, 16):
        for x, y in enumerate(l):
            if y == b:
                r[x] = c & (1 << b) - 1, b
                c += 1
        c <<= 1
    return r


LONGUEUR = {x: (x - 254, 0) if x < 265 else (258, 0) if x == 285 else (((4 + (x - 261) % 4) << (x - 261) // 4) + 3, (x - 261) // 4) for x in range(257, 286)}     # (la plus courte, bits de plus)
DISTANCE = {x: (x + 1, 0) if x < 4 else (((2 + x % 2) << x // 2 - 1) + 1, x // 2 - 1) for x in range(30)}


def ecrire_arbres(g, b, lettres, distances, faux):
    """L'en-tête d'un bloc à codes propres (3.2.7), répétitions comprises."""
    t, suite, k = lettres + distances, [], 0
    while k < len(t):
        r = 1
        while k + r < len(t) and t[k + r] == t[k]:
            r += 1
        if r >= 3 and t[k] == 0 and g.random() < .9:
            r = min(r, 138)
            suite.append((17, r - 3, 3) if r < 11 else (18, r - 11, 7))
        elif r >= 3 and k and t[k] == t[k - 1] and g.random() < .9:
            r = min(r, 6)
            suite.append((16, r - 3, 2))
        else:
            r = 1
            suite.append((t[k], 0, 0))
        k += r
    if faux and g.random() < .2:
        suite.insert(g.choice((0, len(suite), g.randrange(len(suite)))), (g.choice((16, 16, 17, 18)), 0, 2))
    besoin = sorted({x for x, _, _ in suite})
    l = profondeurs(g, max(2, g.randrange(len(besoin), 20)), 7)
    c = [0] * 19
    for x, y in zip(besoin + g.sample([x for x in range(19) if x not in besoin], len(l) - len(besoin)), l):
        c[x] = y
    if faux and g.random() < .05:
        c[g.randrange(19)] = g.randrange(8)
    ordre = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]
    n = max(4, max(k + 1 for k, x in enumerate(ordre) if c[x]))
    for x, y in (len(lettres) - 257, 5), (len(distances) - 1, 5), (n - 4, 4), *((c[x], 3) for x in ordre[:n]):
        b.met(x, y)
    c = codes(c)
    for x, plus, n in suite:
        if x in c:
            b.code(c[x])
            b.met(plus, n)


def flux_bizarre(g):
    """-> (flux, octets qu'il devrait rendre s'il est juste)"""
    b, n, faux = Bits(), 0, g.random() < .3
    for dernier in [0] * g.choice((0, 0, 1, 3)) + [1]:
        sorte = 3 if faux and g.random() < .02 else g.choice((0, 1, 2, 2, 2, 2, 2))
        b.met(dernier | sorte << 1, 3)
        if sorte == 3:
            break
        if sorte == 0:
            o = g.randbytes(g.choice((0, 1, 20, 300)))
            b.n = (b.n + 7) // 8 * 8
            b.met(len(o) | (len(o) ^ 0xffff ^ (faux and g.random() < .2)) << 16, 32)
            b.met(int.from_bytes(o, 'little'), 8 * len(o))
            n += len(o)
            continue
        lettres, distances = [8] * 144 + [9] * 112 + [7] * 24 + [8] * 8, [5] * 32
        if sorte == 2:
            trop = 2 * (faux and g.random() < .05)
            lettres, distances = arbre(g, g.randrange(257, 287 + trop), 256), arbre(g, g.randrange(1, 31 + trop))
            if g.random() < .1:
                distances = [0] * len(distances)
            ecrire_arbres(g, b, lettres, distances, faux)
        cl, cd = codes(lettres), codes(distances)
        sauf_fin = [x for x in cl if x != 256]
        octets = [x for x in sauf_fin if x < 256]
        for _ in range(g.choice((0, 3, 50, 600)) if sauf_fin else 0):
            x = g.choice(octets if octets and n < 3 and g.random() < .95 else sauf_fin)
            if x < 256:
                b.code(cl[x])
                n += 1
                continue
            loin = faux and g.random() < .02                       # une distance fausse, ou un symbole qui n'existe pas
            d = [y for y in cd if loin or y in DISTANCE and DISTANCE[y][0] <= n]
            if x not in LONGUEUR or not d:
                if faux and g.random() < .05:
                    b.code(cl[x])
                continue
            y, (l, plus) = g.choice(d), LONGUEUR[x]
            p = g.randrange(1 << plus)
            b.code(cl[x])
            b.met(p, plus)
            b.code(cd[y])
            if y in DISTANCE:
                r = g.randrange(1 << DISTANCE[y][1])
                b.met(r if loin else min(r, n - DISTANCE[y][0]), DISTANCE[y][1])
            n += l + p
        if 256 in cl:
            b.code(cl[256])
    o = b.v.to_bytes((b.n + 7) // 8, 'little')
    if g.random() < .05:
        o = o[:g.randrange(len(o) + 1)]
    return o + b'\0' * (g.random() < .03), n


def test_flux_que_zlib_n_ecrit_pas(module):
    g, cas = random.Random(12), []
    for _ in range(2500):
        f, n = flux_bizarre(g)
        cas.append((f, max(0, n + g.choice((0, 0, 0, 1, 500, -1)))))
    assert 1000 < comparer(module, cas) < 2300


def test_distance_la_plus_longue(module):
    """32 768 octets en arrière, et 258 d'un coup : les bouts de ce que DEFLATE sait dire."""
    g = random.Random(13)
    o = g.randbytes(32768)
    for t in o + o[:258], o + o[:259] + o[:3], o[:1] * 40000, o[:2] * 20000 + o:
        assert comparer(module, [(comprimer(t), len(t))]) == 1


# ---- ce qui voudrait trop

def test_bombe(module):
    """Dix millions d'octets dans dix mille : refusés dès que la place donnée est pleine, sans calcul ni mémoire en trop."""
    f = comprimer(bytes(10 ** 7))
    r = module.appeler('un', [f, 1000], memoire=16 << 20, hote=Edition())
    assert r.valeur == ('Err', FAUTES[2]) and r.pas < 10 ** 6
    r = module.appeler('un', [f, 10 ** 7], memoire=16 << 20, hote=Edition())
    assert r.erreur is None and r.valeur[0] == 'Err' and 'mémoire' in r.valeur[1]     # Vec, puis Result, puis la réponse : 10 Mo n'y tiennent pas trois fois
    r = module.appeler('un', [f, 10 ** 7], memoire=256 << 20, hote=Edition())
    assert r.valeur[0] == 'Ok' and bytes(r.valeur[1]) == bytes(10 ** 7)
    r = module.appeler('un', [f, 2 ** 64 - 1], hote=Edition())
    assert r.valeur[0] == 'Ok'
    r = module.appeler('un', [f, 10 ** 7], pas=10 ** 5, memoire=256 << 20, hote=Edition())
    assert 'budget de pas' in r.erreur


def test_ce_qu_il_coute(module):
    """Les pas d'un octet rendu : une borne large, pour voir une régression."""
    o = b''.join(x.to_bytes(4, 'little') for x in sorted(random.Random(14).randrange(1 << 24) for _ in range(16000)))
    f = comprimer(o)
    r = module.appeler('un', [f, len(o)], hote=Edition())
    assert bytes(r.valeur[1]) == o and r.pas < 130 * len(o)

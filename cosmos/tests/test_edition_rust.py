# -*- coding: utf-8 -*-
"""cosmos::Edition (cosmos/noyau/rust/edition.rs) : une vraie édition lue table par table, et la demande « lien » entière (donnees/lien.rs) contre un calcul naïf et, quand
cosmos/portable.py est là, contre lui. Les éditions sont faites ici (edition_essai.ranger), pénibles exprès."""
import collections
import json
import os
import random
import re
import struct
import sys

import pytest

pytest.importorskip('wasmtime')

ICI = os.path.dirname(os.path.abspath(__file__))
COSMOS = os.path.dirname(ICI)
NOYAU = os.path.join(COSMOS, 'noyau')
sys.path[:0] = [os.path.join(NOYAU, 'rust'), NOYAU, ICI]

import pont
import portable as P
import rust_noyau as R
from edition_essai import OCTETS, comprimer, court, forme, ranger

try:
    R.outils()
    MANQUE = ''
except R.RustAbsent as e:
    MANQUE = str(e)
pytestmark = pytest.mark.skipif(bool(MANQUE), reason=MANQUE or 'prêt')

LECTEUR = '''
use cosmos::Edition;
pub fn ouvrir() -> (String, Vec<String>) { let e = Edition::ouvrir(); (e.nom().to_string(), e.lots().to_vec()) }
pub fn nombre(table: &str) -> usize { Edition::ouvrir().nombre(table) }
pub fn nombres(quoi: &str) -> Vec<u64> { let e = Edition::ouvrir(); e.lignes(quoi, 0..e.nombre(quoi.split(' ').next().unwrap())) }
pub fn textes(quoi: &str) -> Vec<Option<String>> { let e = Edition::ouvrir(); e.lignes(quoi, 0..e.nombre(quoi.split(' ').next().unwrap())) }
/// Des tranches et des choix, lus dans la même édition, donc avec les blocs déjà vus.
pub fn morceaux(quoi: &str, tranches: Vec<(usize, usize)>, choix: Vec<Vec<usize>>) -> (Vec<Vec<u64>>, Vec<Vec<u64>>, String) {
    let e = Edition::ouvrir();
    (tranches.iter().map(|&(a, b)| e.lignes(quoi, a..b)).collect(), choix.iter().map(|l| e.choisir(quoi, l)).collect(), e.lectures())
}
'''


@pytest.fixture(scope='module')
def lecteur():
    return R.compiler(LECTEUR, cosmos=True)


@pytest.fixture(scope='module')
def lien():
    with open(os.path.join(ICI, 'donnees', 'lien.rs'), encoding='utf-8') as f:
        return R.compiler(f.read(), cosmos=True)


def seule(champs, colonnes, par_bloc=4096, base=0, **k):
    return ranger([('t', base, par_bloc, champs, colonnes)], **k)


def tailles_justes(h):
    """La racine redit la taille de chaque fichier, après une retouche."""
    h.fichiers[0] = re.sub(rb'(?m)^(fichier (\d+) \S+) \d+', lambda m: b'%s %d' % (m[1], len(h.fichiers[int(m[2])])), h.fichiers[0])


def au_hasard(d, type_, n):
    if type_ == 'texte':
        return [d.choice([None, b'', 'été'.encode(), b'abc' * d.randrange(9)]) for _ in range(n)]
    m = 1 << 8 * OCTETS[type_]
    return [d.choice([0, 1, m - 1, d.randrange(m), d.randrange(min(m, 50))]) for _ in range(n)]


# ---- le format

def test_blocs_du_texte(lecteur):
    """Les trois blocs donnés en exemple dans FORMAT.md, § 3."""
    for champs, colonnes, bloc, empreinte in (
            (['voisin:u32:ecarts', 'n:u16'], [[5, 260, 70000], [1, 2, 515]], '63fd9fc3c020c0c0c0c800c44ccc0c0c4c00', '80e705f3967222739fc9b641bfea3e70'),
            (['notion:u32:liste'], [[70000, 5, 70000, 260]], '6366606060fd9fc3c020c0c0c0086433313081280600', '7a2db3262bf88977891d8094117462cb'),
            (['titre:texte'], [['été'.encode(), None, b'']], '636360648081c32b4b0eaf0400', '9324c3e4e3873d0070a755bebd4d9d34')):
        bloc = bytes.fromhex(bloc)
        assert court(bloc).hex() == empreinte
        h = seule(champs, colonnes, bloc=lambda t, b, o: bloc)
        for c, voulu in zip(champs, colonnes):
            r = lecteur.appeler('textes' if 'texte' in c else 'nombres', ['t ' + c.split(':')[0]], hote=h)
            assert r.erreur is None and r.valeur == [x.decode() if isinstance(x, bytes) else x for x in voulu]


def test_toutes_les_formes(lecteur):
    d = random.Random(5)
    for _ in range(60):
        n, par_bloc = d.choice([0, 1, 2, 63, 700]), d.choice([1, 2, 16, 100, 4096])
        champs = ['c%d:%s%s' % (k, t, '' if t == 'texte' else d.choice(['', ':ecarts', ':liste'])) for k, t in enumerate(d.choices([*OCTETS, 'texte'], k=d.randint(1, 5)))]
        colonnes = [au_hasard(d, c.split(':')[1], n) for c in champs]
        base = d.random() < .3
        h = seule(champs, colonnes, par_bloc, int(base), coupes=d.choice([0, 3000, 1 << 30]))
        for c, l in zip(champs, colonnes):
            nom, type_ = c.split(':')[:2]
            r = lecteur.appeler('textes' if type_ == 'texte' else 'nombres', ['t ' + nom], hote=h)
            assert r.erreur is None and list(r.valeur) == [x if x is None or type_ != 'texte' else x.decode() for x in l], (champs, n, par_bloc, r.erreur)
            if n and type_ != 'texte':
                tranches = [sorted((d.randrange(n + 1), d.randrange(n + 1))) for _ in range(4)]
                choix = [[d.randrange(n) for _ in range(d.choice([0, 1, 5, 40]))] for _ in range(4)]
                a, b, lus = lecteur.appeler('morceaux', ['t ' + nom, tranches, choix], hote=h).valeur
                assert [list(x) for x in a] == [l[x:y] for x, y in tranches] and [list(x) for x in b] == [[l[i] for i in x] for x in choix]
                blocs = {i // par_bloc for x, y in tranches for i in range(x, y)} | {i // par_bloc for x in choix for i in x}
                assert lus == liste_attendue(h, [] if base else blocs)


def liste_attendue(h, blocs):
    """La liste des lectures de ces blocs de « t », la première table de h, d'après sa table des blocs."""
    noms = [l.split(' ')[2] for l in h.fichiers[0].decode().split('\n') if l.startswith('fichier ')]
    combien = int(re.search(r'^table t \d \d+ \d+ (\d+) 0 0 ', h.fichiers[0].decode(), re.M)[1])
    out = []
    for b in blocs:
        n, i = min(256, combien - b // 256 * 256), b % 256
        p = h.fichiers[1][b // 256 * 5132:][:12 + 20 * n]
        f, debut = struct.unpack_from('<IQ', p)
        tailles = struct.unpack_from('<%dI' % n, p, 12)
        out.append((f, debut + sum(tailles[:i]), tailles[i], p[12 + 4 * n + 16 * i:][:16].hex()))
    return ''.join('%s %d %d %s\n' % (noms[f - 1], *x) for f, *x in sorted(out))


def test_types_et_lignes():
    """Une ligne se lit dans le type demandé : couples, nombres signés ou à virgule, textes ; un champ ne se range jamais dans plus petit que lui."""
    src = '''use cosmos::Edition;
    pub fn f() -> (Vec<(u32, i16, f32)>, Vec<(Option<String>, usize)>, Vec<String>, Vec<f64>, Vec<u64>) {
        let e = Edition::ouvrir();
        (e.lignes("a x an f", 0..3), e.choisir("a.titre, x", &[2, 0, 2]), e.lignes("a: titre", 0..1), e.choisir("a g", &[1]), e.lignes("seule", 0..2))
    }'''
    flottants = lambda f, l: [int.from_bytes(struct.pack('<' + f, x), 'little') for x in l]
    h = ranger([('a', 0, 2, ['x:u16', 'an:u16:liste', 'f:u32', 'titre:texte', 'g:u64'],
                 [[1, 2, 65535], [x % 65536 for x in (-5, 0, 2026)], flottants('f', [0.5, -2.25, 1e30]), [b'un', None, 'ç'.encode()], flottants('d', [0.1, -1e300, 0])]),
                ('seule', 1, 9, ['n:u64:ecarts'], [[1 << 63, 7]])])
    r = R.compiler(src, cosmos=True).appeler('f', hote=h)
    a, b, c, g, s = r.valeur
    assert [tuple(x) for x in a] == [(1, -5, 0.5), (2, 0, -2.25), (65535, 2026, struct.unpack('<f', struct.pack('<f', 1e30))[0])]
    assert [tuple(x) for x in b] == [('ç', 65535), ('un', 1), ('ç', 65535)] and c == ['un'] and list(g) == [-1e300] and list(s) == [1 << 63, 7]


def test_tous_les_types():
    """Chaque type contre chaque champ : ce qui se lit, et ce qui est refusé."""
    lisent = {'u8': 'u8', 'u16': 'u8 u16', 'u32': 'u8 u16 u32', 'u64': 'u8 u16 u32 u64', 'usize': 'u8 u16 u32 u64', 'i8': 'u8', 'i16': 'u16', 'i32': 'u32', 'i64': 'u64', 'f32': 'u32', 'f64': 'u64',
              'String': 'texte', 'Option<String>': 'texte'}
    m = R.compiler('\n'.join('pub fn f%d(c: &str) -> (usize, usize) { let e = cosmos::Edition::ouvrir(); (e.lignes::<%s>(c, 0..2).len(), e.choisir::<(%s, %s)>(&format!("{c} {}", &c[2..]), &[1]).len()) }' % (
        k, t, t, t) for k, t in enumerate(lisent)), cosmos=True)
    champs = [*OCTETS, 'texte']
    h = seule(['%s:%s' % (c, c) for c in champs], [[b'a', b'b'] if c == 'texte' else [1, 2] for c in champs])
    for k, (t, bons) in enumerate(lisent.items()):
        for c in champs:
            r = m.appeler('f%d' % k, ['t ' + c], hote=h)
            assert (r.valeur == (2, 1) or list(r.valeur or ()) == [2, 1]) if c in bons.split() else '« t %s » est de type %s, et ne se lit pas en ' % (c, c) in r.erreur, (t, c, r.erreur)


@pytest.mark.parametrize('faire, message', [
    ('e.lignes::<(u32, u32)>("a", 0..1).len()', '« a titre » est de type texte, et ne se lit pas en u32'),
    ('e.lignes::<u32>("b x", 0..1).len()', "l'édition n'a pas de table « b » ; elle a : a, notions, notions_nombres, themes, mots_rares, ordres, publications, numeros, titres, par_numero, premiers_numeros, listes, liens, dates, forts, etiquettes, etiquettes_debuts (lots : socle)"),
    ('e.lignes::<u32>("a y", 0..1).len()', "« a » n'a pas de champ « y » ; elle a : x u32, titre texte"),
    ('e.lignes::<u32>("a", 0..1).len()', "« a » donne 2 champs par ligne, le type demandé en a 1 ; champs de « a » : x u32, titre texte"),
    ('e.lignes::<u16>("a x", 0..1).len()', '« a x » est de type u32, et ne se lit pas en u16'),
    ('e.lignes::<i64>("a x", 0..1).len()', '« a x » est de type u32, et ne se lit pas en i64'),
    ('e.lignes::<u32>("a titre", 0..1).len()', '« a titre » est de type texte, et ne se lit pas en u32'),
    ('e.lignes::<(u32, String)>("a", 0..3).len()', "une des lignes lues n'a pas de texte : la lire en Option<String>"),
    ('e.lignes::<u32>("a x", 1..4).len()', 'lignes 1 à 4 de « a », qui en a 3'),
    ('e.lignes::<u32>("a x", std::ops::Range { start: 2, end: 1 }).len()', 'lignes 2 à 1 de « a », qui en a 3'),
    ('e.choisir::<u32>("a x", &[0, 3]).len()', 'ligne 3 de « a », qui en a 3, à partir de 0'),
    ('e.valeur("theme") as usize', "l'édition n'a pas de valeur « theme » ; elle a : notions, publications, seuil, themes, voisins_forts"),
    ('e.de_notion("a", 0).len()', "« a » n'est pas rangée par notion"),
])
def test_demandes_fausses(faire, message):
    h = ranger([('a', 0, 2, ['x:u32', 'titre:texte'], [[1, 2, 3], [b'a', None, b'c']])])
    r = R.compiler('pub fn f() -> usize { let e = cosmos::Edition::ouvrir();\n%s }' % faire, cosmos=True).appeler('f', hote=h)
    assert r.erreur and r.erreur.endswith(message) and r.ligne == 2, (r.erreur, r.ligne)


def test_par_notion():
    src = 'pub fn f(t: &str, x: usize) -> (usize, usize) { let e = cosmos::Edition::ouvrir(); let l = e.de_notion(t, x); (l.start, l.end) }'
    m = R.compiler(src, cosmos=True)
    n = [3, 0, 5, 1]
    h = ranger([('notions_nombres', 1, 3, ['n:u32', 'forts2015:u32'], [n, [0, 2, 0, 0]]), ('listes', 0, 4, ['rang:u32'], [[0] * 9]), ('forts_2015', 0, 4, ['voisin:u32'], [[1, 2]])], [('N2015', 1)])
    assert [tuple(m.appeler('f', ['listes', x], hote=h).valeur) for x in range(4)] == [(0, 3), (3, 3), (3, 8), (8, 9)]
    assert tuple(m.appeler('f', ['forts_2015', 1], hote=h).valeur) == (0, 2)
    assert m.appeler('f', ['listes', 4], hote=h).erreur.endswith("notion 4 : l'édition en a 4, à partir de 0")
    h = ranger([('notions_nombres', 1, 3, ['n:u32'], [n]), ('listes', 0, 4, ['rang:u32'], [[0] * 8])])
    assert m.appeler('f', ['listes', 0], hote=h).erreur.endswith('édition refusée : les lignes de « listes » ne tombent pas juste, notion par notion (9 au lieu de 8)')


def test_sommes_par_notion():
    """« notions_sommes » dit où commence chaque bloc de « notions_nombres » : un seul bloc est lu, les réponses sont les mêmes, et ce qui se contredit est refusé."""
    m = R.compiler('pub fn f(xs: Vec<usize>) -> Vec<(usize, usize)> { let e = cosmos::Edition::ouvrir(); xs.iter().map(|&x| e.de_notion("listes", x)).map(|l| (l.start, l.end)).collect() }', cosmos=True)
    d = random.Random(22)
    n = [d.randrange(1 << 20) * d.randrange(2) for _ in range(50)]
    avant = [sum(n[:k]) for k in range(51)]

    def edition(sommes, listes=avant[50]):
        h = ranger([('notions_nombres', 1, 7, ['n:u32'], [n]), ('listes', 0, 1 << 22, ['rang:u32'], [[0]])] + ([('notions_sommes', 1, 3, ['n:u64'], [sommes])] if sommes else []))
        h.fichiers[0] = re.sub(rb'table listes 0 \d+ 4194304 \d+ ', b'table listes 0 %d 4194304 %d ' % (listes, -(-listes >> 22)), h.fichiers[0])
        return h
    bonnes, tout = avant[:50:7], list(range(50))
    for sommes in None, bonnes:
        for ordre in tout, d.sample(tout, 50), [49], [0], [13, 14], [48, 3, 48]:
            h = edition(sommes)                                   # « listes » n'est jamais lue ici : seule compte la taille que la racine lui donne
            r = m.appeler('f', [ordre], hote=h)
            assert r.erreur is None and [tuple(x) for x in r.valeur] == [(avant[x], avant[x + 1]) for x in ordre], (ordre, r.erreur)
            if len(ordre) == 1:
                lus = sum(x[2] for x in r.lectures if x[0] == 2)  # les octets de notions_nombres
                assert (lus < len(h.fichiers[2]) / 4) == bool(sommes)
    for sommes, x, vu in ([bonnes[0], bonnes[1] + 1, *bonnes[2:]], 3, (avant[7], avant[7] + 1)), ([1, bonnes[1] + 1, *bonnes[2:]], 3, (1, 0)), ([*bonnes[:-1], 0], 49, None), (
            [*bonnes[:3], 1 << 63, *bonnes[4:]], 14, None), ([*bonnes[:3], 1 << 63, *bonnes[4:]], 21, None):
        r = m.appeler('f', [[x]], hote=edition(sommes))
        assert r.erreur and 'édition refusée : les lignes de « listes » ne tombent pas juste' in r.erreur and (vu is None or '(%d au lieu de %d)' % vu in r.erreur), (sommes, r.erreur)
    assert 'ne tombent pas juste' in m.appeler('f', [[49]], hote=edition(bonnes, avant[50] - 1)).erreur
    for sommes in bonnes[:-1], bonnes + [0]:
        assert m.appeler('f', [[3]], hote=edition(sommes)).erreur.endswith("édition refusée : « notions_sommes » n'a pas le nombre de lignes attendu")


def test_lectures_groupees_et_memoire():
    """Les blocs qui se suivent sont lus en une fois ; ceux que la mémoire a dû lâcher sont relus. 60 blocs de 2 Mo dans un programme qui n'a que 128 Mo."""
    src = '''pub fn f(tours: usize) -> u64 {
        let e = cosmos::Edition::ouvrir();
        (0..tours).map(|_| (0..60).map(|b| e.lignes::<u64>("t", b << 18..b + 1 << 18).iter().sum::<u64>()).sum::<u64>()).sum()
    }
    pub fn d_un_coup() -> usize { cosmos::Edition::ouvrir().lignes::<u8>("p", 0..5000).len() }'''
    un = comprimer(bytes([1]) * (1 << 18) + bytes(7 << 18))
    h = ranger([('t', 0, 1 << 18, ['x:u64'], [[0]])])
    page = struct.pack('<IQ', 2, 0) + struct.pack('<60I', *[len(un)] * 60) + court(un) * 60
    racine = h.fichiers[0].decode()
    h.fichiers[0] = racine.replace('table t 0 1 262144 1 0 0 ', 'table t 0 %d 262144 60 %d %d ' % (60 << 18, racine.count('\npage '), len(h.fichiers[1]))).encode() + b'page ' + court(page).hex().encode() + b'\n'
    h.fichiers[1] += page
    h.fichiers[2] = un * 60
    tailles_justes(h)
    m = R.compiler(src, cosmos=True)
    for tours in 1, 2:
        r = m.appeler('f', [tours], hote=h, memoire=128 << 20)
        assert r.erreur is None and r.valeur == tours * (60 << 18) and len(r.lectures) == 2 + 60 * tours
    h = ranger([('p', 0, 10, ['x:u8'], [[k % 256 for k in range(5000)]])])
    r = m.appeler('d_un_coup', hote=h)
    assert r.valeur == 5000 and len(r.lectures) == 4, r.lectures          # la racine, deux pages, et les 500 blocs


def test_suite_dans_un_autre_fichier(lecteur):
    """Deux pages de blocs dans deux fichiers, la seconde commençant à l'octet où finit la première : ce ne sont pas des blocs qui se suivent."""
    l = [k * 7 % 251 for k in range(600)]
    h = seule(['x:u8'], [l], 2, coupes=0)
    assert b' t_01.bin ' in h.fichiers[0] and b' t_02.bin ' not in h.fichiers[0]      # fichiers 2 et 3
    n = len(h.fichiers[2])
    h.fichiers[2] += h.fichiers[2]                                # lue à la place de l'autre, elle rendrait des nombres faux sans rien dire
    h.fichiers[3] = bytes(n) + h.fichiers[3]
    h.fichiers[1] = h.fichiers[1][:5136] + struct.pack('<Q', n) + h.fichiers[1][5144:]
    tailles_justes(h)
    r = lecteur.appeler('nombres', ['t x'], hote=h)
    assert r.erreur is None and r.valeur == l


# ---- une édition abîmée est refusée

RACINE = [
    ('cosmos-edition 2', 'cosmos-edition 3', 'la racine ne commence pas par « cosmos-edition 2 »'), ('page ', 'pages ', 'ligne 7 de la racine : pages '), ('nom essai', 'nom con', 'ligne 2 de la racine : nom con'),
    ('nom essai', 'nom -a', 'ligne 2 de la racine : nom -a'), ('nom essai\n', '', 'la racine est incomplète'), ('lot socle', 'lot sens', 'la racine est incomplète'),
    *[('t_00.bin', x + '.bin', 'ligne 5 de la racine') for x in ('con', 'nul', 'aux', 'prn', 'com1', 'com0', 'lpt1', 'lpt9')], *[('nom essai', 'nom ' + x, 'ligne 2 de la racine : nom ' + x) for x in ('nul', 'aux', 'prn', 'com9', 'lpt1')],
    ('t_00.bin', '../a.bin', 'ligne 5 de la racine'), ('t_00.bin', 'table_socle.bin', 'deux fichiers ont le même nom'),
    ('table t 0 3 2 2 0 0', 'table t 0 3 0 2 0 0', 'ligne 6 de la racine'), ('table t 0 3 2 2 0 0', 'table t 0 3 2 3 0 0', 'ligne 6 de la racine'),
    ('table t 0 3 2 2 0 0', 'table t 0 +3 2 2 0 0', 'ligne 6 de la racine'), ('table t 0 3 2 2 0 0', 'table t 0 3 2 2 99 0', 'table impossible : t'),
    ('table t 0 3 2 2 0 0', 'table t 0 3 2 2 999999999999999999 0', 'table impossible : t'), ('table t 0 3 2 2 0 0', 'table t 2 3 2 2 0 0', 'ligne 6 de la racine'),
    ('table t 0 3 2 2 0 0', 'table t 0 3 9999999999 1 0 0', 'ligne 6 de la racine'), ('x:u32', 'x:u32:rle', 'ligne 6 de la racine'), ('x:u32', 'x:texte:liste', 'ligne 6 de la racine'),
    ('x:u32', 'x:u32 x:u32', 'ligne 6 de la racine'), ('x:u32', 'x:f32', 'ligne 6 de la racine'), (' x:u32', '', 'ligne 6 de la racine'), ('table t', 'table t\n', 'ligne 6 de la racine'),
    # un entier ne s'écrit que d'une façon, un nom n'a que ses signes
    ('table t 0 3 2 2 0 0', 'table t 0 03 2 2 0 0', 'ligne 6 de la racine'), ('table t 0 3 2 2 0 0', 'table t 0 3 2 2 00 0', 'ligne 6 de la racine'), ('table t 0 3 2 2 0 0', 'table t 0 3 2 2 0 1000000000000000000', 'ligne 6 de la racine'),
    ('fichier 1', 'fichier 01', 'ligne 4 de la racine'), ('lot socle', 'lot socle\nvaleur n 1_0', 'ligne 4 de la racine'), ('lot socle', 'lot socle\nvaleur n -1', 'ligne 4 de la racine'),
    ('lot socle', 'lot socle\nvaleur n 1000000000000000000', 'ligne 4 de la racine'), ('lot socle', 'lot socle\nvaleur a-b 1', 'ligne 4 de la racine'), ('lot socle', 'lot socle\nvaleur %s 1' % ('x' * 41), 'ligne 4 de la racine'),
    ('table t', 'table T', 'ligne 6 de la racine'), ('table t', 'table t-t', 'ligne 6 de la racine'), ('table t', 'table ' + 't' * 41, 'ligne 6 de la racine'),
    ('table t 0 3 2 2 0 0 x:u32', 'table t 0 3 65537 1 0 0 x:u32:liste', 'ligne 6 de la racine'),
]


def test_racine_a_la_limite(lecteur):
    """Ce qui est permis de justesse : 18 chiffres, un nom de 40 signes, 65 536 lignes par bloc de liste."""
    h = seule(['x:u32:liste'], [[1, 2, 3]], 65536)
    texte = h.fichiers[0].decode().replace('lot socle\n', 'lot socle\nvaleur %s 999999999999999999\nvaleur N_2 0\n' % ('x' * 40))
    long, vide = 't' * 37, 'v' * 40                               # « ttt…_00 », un nom de fichier, a 40 signes lui aussi
    h.fichiers[0] = texte.replace('table t ', 'table %s 0 0 1 0 0 0 x:u8\ntable %s ' % (vide, long)).replace(' t_00.bin', ' %s_00.bin' % long).encode()
    assert lecteur.appeler('nombres', [long], hote=h).valeur == [1, 2, 3] and lecteur.appeler('nombres', [vide], hote=h).valeur == []



@pytest.mark.parametrize('combien', [100, 101])
def test_cent_lots_au_plus(lecteur, combien):
    """Les deux lecteurs refusent les mêmes éditions : la même racine, lue par portable.py et par celui-ci."""
    h, noms = seule(['x:u32'], [[1, 2, 3]], 2), ['x' + chr(97 + i // 26) + chr(97 + i % 26) for i in range(combien - 1)]
    h.fichiers[0] += ''.join('lot %s\n' % x for x in noms).encode()
    r = lecteur.appeler('ouvrir', hote=h)
    if combien <= P.LOTS_MAX:
        assert list(r.valeur[1]) == ['socle'] + noms == list(P.Racine(bytes(h.fichiers[0])).lots)
    else:
        assert 'édition refusée : ' in r.erreur and 'de la racine : lot ' + noms[-1] in r.erreur
        with pytest.raises(ValueError, match='lot ' + noms[-1]):
            P.Racine(bytes(h.fichiers[0]))


@pytest.mark.parametrize('avant, apres, message', RACINE)
def test_racine_refusee(lecteur, avant, apres, message):
    h = seule(['x:u32'], [[1, 2, 3]], 2)
    r = lecteur.appeler('ouvrir', hote=h)
    assert r.erreur is None and tuple(r.valeur) == ('essai', ['socle'])
    texte = h.fichiers[0].decode()
    assert avant in texte
    h.fichiers[0] = texte.replace(avant, apres, 1).encode()
    r = lecteur.appeler('ouvrir', hote=h)
    assert r.erreur and 'édition refusée : ' in r.erreur and message in r.erreur, r.erreur


def test_racine_coupee(lecteur):
    h = seule(['x:u32'], [[1, 2, 3]], 2)
    o = h.fichiers[0]
    for n in range(len(o)):                                       # coupée n'importe où : il manque une fin de ligne, une table, ou une page
        h.fichiers[0] = o[:n]
        r = lecteur.appeler('ouvrir', hote=h)
        assert 'édition refusée' in (r.erreur or ''), (n, r.erreur)


# ---- FORMAT.md, partie 9 : ce que l'édition contient, et ce que ses valeurs désignent

@pytest.mark.parametrize('avant, apres, message', [
    ('valeur seuil 1\n', '', 'il lui faut la valeur « seuil »'), ('valeur publications 1', 'valeur publications 0', 'il lui faut la valeur « publications »'),
    ('table etiquettes 1', 'table etiquette 1', 'il manque la table « etiquettes »'), ('voisin:u32 n:u32 an1:u8', 'voisin:u32 n:u32 an2:u8', "« liens » n'a pas les champs attendus"),
    ('annee:u16 cites:u32', 'annee:u16 cites:u64', "« publications » n'a pas les champs attendus"), ('annee:u16 cites:u32', 'annee:u16', "« publications » n'a pas les champs attendus"),
    ('annee:u16 cites:u32', 'annee:u16 cites:u32 x:u8', "« publications » n'a pas les champs attendus"), ('annee:u16 cites:u32', 'cites:u32 annee:u16', "« publications » n'a pas les champs attendus"),
    ('valeur notions 1', 'valeur notions 2', "« notions » n'a pas le nombre de lignes attendu"), ('valeur publications 1', 'valeur publications 2', "« publications » n'a pas le nombre de lignes attendu"),
    ('table etiquettes_debuts 1 2 ', 'table etiquettes_debuts 1 1 ', "« etiquettes_debuts » n'a pas le nombre de lignes attendu"),
    ('valeur seuil 1', 'valeur seuil 1\nvaleur N2015 3', "« notions_nombres » n'a pas les champs attendus"), ('valeur themes 1', 'valeur themes 2', 'il lui faut la valeur « themes »'),
])
def test_forme_refusee(lecteur, avant, apres, message):
    h = ranger([])
    assert lecteur.appeler('ouvrir', hote=h).erreur is None
    texte = h.fichiers[0].decode()
    assert avant in texte
    h.fichiers[0] = texte.replace(avant, apres, 1).encode()
    r = lecteur.appeler('ouvrir', hote=h)
    assert r.erreur and r.erreur.endswith('édition refusée : ' + message), r.erreur


@pytest.mark.parametrize('lot, quoi, avant, apres, message', [
    ('citations', 'cite rang', 'table citee_debuts ', 'table citee_debut ', 'il manque la table « citee_debuts »'),
    ('mots', 'mots_listes rang', 'table titres_debuts 1 2 ', 'table titres_debuts 1 1 ', "« titres_debuts » n'a pas le nombre de lignes attendu"),
    ('sens', 'axes prevision', 'table directions 1 3 4095 ', 'table directions 1 3 4096 ', "« directions » n'a pas le nombre de lignes attendu"),      # trois nombres par publication, jamais coupés
    ('sens', 'axes prevision', 'valeur axes 2', 'valeur axes 0', 'il lui faut la valeur « axes »'),
])
def test_forme_d_un_autre_lot(lecteur, lot, quoi, avant, apres, message):
    """Un lot est contrôlé en entier quand on s'en sert, pas avant."""
    h = ranger([], lots=[(lot, [])])
    assert lecteur.appeler('nombres', [quoi], hote=h).erreur is None
    texte = h.fichiers[0].decode()
    assert avant in texte
    h.fichiers[0] = texte.replace(avant, apres, 1).encode()
    assert lecteur.appeler('ouvrir', hote=h).erreur is None
    for r in lecteur.appeler('nombre', [quoi.split(' ')[0]], hote=h), lecteur.appeler('morceaux', [quoi, [(0, 0)], []], hote=h):      # compter les lignes, ou les lire
        assert r.erreur and r.erreur.endswith('édition refusée : ' + message), r.erreur


def test_forme_du_format():
    """Le texte du lecteur Rust est celui de FORMAT.md, dans le même ordre. Il peut connaître en plus des tables facultatives, venues après."""
    with open(os.path.join(COSMOS, 'FORMAT.md'), encoding='utf-8') as f:
        format_ = f.read()
    if 'socle notions_nombres ' not in format_:
        pytest.skip("FORMAT.md n'a pas encore sa partie 9")
    voulues = format_[format_.index('\nsocle notions notions '):].split('\n```')[0].split('\n')[1:]
    ici = [' '.join([lot, table, lignes, *champs]) for lot, table, lignes, champs in forme()]
    assert [l for l in ici if l in voulues] == voulues and all(l.split(' ')[1].endswith('?') for l in ici if l not in voulues)


ANNEES = [('N2015', 1), ('N2018', 1)]
BAISSE, TROP = "la table n'est pas croissante", "ce n'est pas un nombre, ou il est trop grand"
bits = lambda x: struct.unpack('<I', struct.pack('<f', x))[0]
SUJETS = [('sujets', 1, 9, ['d:u16'], [[0] * 3]), ('sujets_codes', 1, 8, ['axe:u8'], [[0] * 6]), ('sujets_directions', 1, 9, ['axe:u16'], [[0] * 9]), ('sujets_cellules', 1, 9, ['rang:u32'], [[0]]),
          ('sujets_textes', 1, 9, ['titre:texte'], [[b'a', b'b', b'c']])]


@pytest.mark.parametrize('quoi, tables, lots, bon', [
    ('listes rang', [('notions_nombres', 1, 9, ['n:u32'], [[3]]), ('listes', 0, 2, ['rang:u32:ecarts'], [[1, 4, 3]])], [], True),
    ('listes rang', [('notions_nombres', 1, 9, ['n:u32'], [[3]]), ('listes', 0, 2, ['rang:u32:ecarts'], [[1, 4, 5]])], [], 'publications'),
    ('notions_nombres dominant', [('notions_nombres', 1, 2, ['dominant:u16'], [[1, 65535, 0]]), ('themes', 1, 9, ['cle:texte'], [[b'a', b'b']])], [], True),
    ('notions_nombres dominant', [('notions_nombres', 1, 2, ['dominant:u16'], [[1, 65535, 2]]), ('themes', 1, 9, ['cle:texte'], [[b'a', b'b']])], [], 'themes'),
    ('notions_nombres dominant', [('notions_nombres', 1, 2, ['dominant:u16'], [[1, 65534, 0]]), ('themes', 1, 9, ['cle:texte'], [[b'a', b'b']])], [], 'themes'),
    ('par_numero bloc', [('par_numero', 0, 9, ['bloc:u32'], [[0, 2, 1, 0, 0]])], [], True),
    ('par_numero bloc', [('par_numero', 0, 9, ['bloc:u32'], [[0, 3, 1, 0, 0]])], [], 'numeros'),
    ('forts_2018 voisin', [('notions_nombres', 1, 9, ['forts2018:u32'], [[1, 1]]), ('forts_2018', 0, 9, ['voisin:u32'], [[1, 0]])], [], True),
    ('forts_2018 voisin', [('notions_nombres', 1, 9, ['forts2018:u32'], [[1, 1]]), ('forts_2018', 0, 9, ['voisin:u32'], [[1, 2]])], [], 'notions'),
    ('cite rang', [], [('citations', [('cite', 0, 3, ['rang:u32'], [[4, 0, 1, 2]])])], True), ('cite rang', [], [('citations', [('cite', 0, 3, ['rang:u32'], [[4, 0, 1, 5]])])], 'publications'),
    *[('cite_debuts debut', [], [('citations', [('cite', 0, 3, ['rang:u32'], [[0] * 7]), ('cite_debuts', 0, 2, ['debut:u64'], [l])])], bon) for l, bon in (
        ([0, 1, 3, 3, 7, 7], True), ([1, 1, 3, 3, 7, 7], 'cite'), ([0, 1, 3, 3, 7, 6], 'cite'), ([0, 3, 3, 2, 7, 7], 'cite'), ([0, 1, 8, 8, 7, 7], 'cite'), ([0, 1, 1, 3, 3, 3], 'cite'))],
    # deux voisins par publication : le premier compté depuis la sienne, modulo 2^32
    *[('proches ecart', [], [('seize_voisins', [('proches', 0, 4, ['ecart:u32'], [l])])], bon) for l, bon in (
        ([1, 3, 2 ** 32 - 1, 1, 0, 2, 1, 0, 2 ** 32 - 4, 1], True), ([1, 4, 0, 1, 0, 2, 1, 0, 0, 0], 'publications'), ([1, 3, 2 ** 32 - 2, 1, 0, 2, 1, 0, 0, 0], 'publications'), ([1, 3, 0, 1, 0, 2, 1, 0, 1, 0], 'publications'))],
    *[('par_numero numero', [('par_numero', 0, par, ['numero:u64'], [l])], [], bon) for par, l, bon in (
        (9, [1, 2, 3, 4, 2 ** 64 - 1], True), (9, [1, 2, 2, 4, 5], BAISSE), (9, [1, 2, 3, 5, 4], BAISSE), (2, [1, 2, 0, 4, 5], True))],     # d'un bloc à l'autre : « verifier »
    *[('zone d', [], [('sens', [('zone', 0, 9, ['d:u16'], [l])])], bon) for l, bon in (([0, 3, 3, 4], True), ([3, 2, 4], BAISSE))],
    *[('reperes cat', [], [('sens', [('reperes', 0, 9, ['cat:u8'], [l])])], bon) for l, bon in (([0, 7, 1, 2, 3], True), ([0, 8, 1, 2, 3], '0 à 7'))],
    *[('forts_2018 n', [('notions_nombres', 1, 9, ['forts2018:u32'], [[1, 1]]), ('forts_2018', 0, 9, ['n:u32'], [l])], [], bon) for l, bon in (([1, 7], True), ([1, 0], 'une valeur nulle'))],
    # des entiers relus comme des nombres à virgule : au plus un million, ou, sur 16 bits, le plus grand qui soit
    *[('eleve_mots valeur', [], [('sens', [('eleve_mots', 0, 9, ['valeur:u32'], [[0, x, 5]])])], bon) for x, bon in (
        (bits(1e6), True), (bits(-1e6), True), (bits(-0.0), True), (bits(1e6) + 1, TROP), (bits(-1e6) + 1, TROP), (bits(float('inf')), TROP), (bits(float('nan')), TROP), (2 ** 32 - 1, TROP))],
    *[('groupes_voisins ressemblance', [], [('sens', [('groupes', 1, 9, ['n:u32'], [[5, 0, 0]]), ('groupes_voisins', 0, 9, ['ressemblance:u16'], [[0, x, 5]])])], bon) for x, bon in (
        (0x7BFF, True), (0xFBFF, True), (0x7C00, TROP), (0xFC00, TROP), (0x7E00, TROP))],
    *[('groupes_vecteurs axe', [], [('sens', [('groupes', 1, 9, ['n:u32'], [[5, 0, 0]]), ('groupes_vecteurs', 0, 8, ['axe:u32'], [[0, 0, 0, x, 0, 0]])])], bon) for x, bon in (
        (bits(-1e6), True), (bits(1e6) + 1, TROP), (bits(float('nan')), TROP))],
    # pour un sujet, le premier voisin est compté depuis 0 : comptés comme ceux d'une publication, les 0 et 4 du deuxième feraient 1 et 5
    *[('sujets_proches ecart', [], [('sens', SUJETS), ('seize_voisins', [('proches', 0, 4, ['ecart:u32'], [[0] * 10]), ('sujets_proches', 0, 4, ['ecart:u32'], [l])])], bon) for l, bon in (
        ([4, 0, 0, 4, 1, 3], True), ([4, 0, 0, 5, 1, 3], 'publications'), ([4, 0, 2 ** 32 - 1, 0, 1, 3], 'publications'))],
    ('sujets_proches ecart', [], ['sens', ('seize_voisins', [('proches', 0, 4, ['ecart:u32'], [[0] * 10]), ('sujets_proches', 0, 4, ['ecart:u32'], [[4, 0, 0, 4, 0, 0]])])], 'sens'),
])
def test_valeur_qui_sort(lecteur, quoi, tables, lots, bon):
    """Cinq publications, rangées par deux. Un bloc intact peut mentir : chaque valeur doit suivre les règles de son champ."""
    h = ranger([*tables, ('numeros', 0, 2, ['numero:u64'], [[9, 8, 7, 6, 5]])], ANNEES, lots)
    r = lecteur.appeler('nombres', [quoi], hote=h)
    table, champ = quoi.split(' ')
    if bon is True:
        assert r.erreur is None and r.valeur, r.erreur
    elif bon == 'sens':                                           # une table qui suppose celles d'un autre lot, absentes ici
        assert r.erreur.endswith('édition refusée : il manque la table « sujets »'), r.erreur
    else:
        assert r.erreur and r.erreur.endswith('édition refusée : « %s », champ « %s » : %s' % (table, champ, bon if bon in (BAISSE, TROP, 'une valeur nulle') else 'une valeur sort de « %s »' % bon)), r.erreur


def test_groupes_comptent_les_publications(lecteur):
    """« nq » ne dépasse pas « n », dans chaque bloc lu ; la somme des « n » fait « publications », et cela se voit quand tous les blocs l'ont été, en une fois ou en plusieurs."""
    def essai(n, nq, morceaux):
        h = ranger([('publications', 0, 9, ['annee:u16'], [[2000] * 5])], lots=[('sens', [('groupes', 1, 2, ['n:u32', 'nq:u32'], [n, nq])])])
        r = lecteur.appeler('morceaux', ['groupes n', morceaux, []], hote=h)
        assert r.erreur is None or r.erreur.endswith("édition refusée : « groupes » ne compte pas les publications qu'elle range"), r.erreur
        return r.erreur is None
    tout, moitie = [(0, 3)], [(0, 2)]
    assert essai([2, 3, 0], [2, 0, 0], tout) and essai([2, 3, 0], [2, 0, 0], [(2, 3), (0, 1), (2, 3)])
    assert not essai([2, 3, 1], [0, 0, 0], tout) and not essai([2, 2, 0], [0, 0, 0], tout) and not essai([2, 3, 1], [0, 0, 0], [(2, 3), (0, 1)])
    assert essai([2, 3, 1], [0, 0, 0], moitie)                     # le bloc qui manque n'a pas été lu
    assert not essai([2, 3, 0], [2, 4, 0], moitie) and not essai([4, 1, 0], [0, 0, 1], [(2, 3)])
    h = ranger([], lots=[('sens', [('groupes', 1, 9, ['n:u32'], [[]])])])
    assert "« groupes » ne compte pas les publications" in lecteur.appeler('nombre', ['groupes'], hote=h).erreur


def test_groupes_relus():
    """Un bloc oublié pour faire de la place, puis relu, ne compte qu'une fois."""
    m = R.compiler("""pub fn f() -> (Vec<u64>, usize, Vec<u64>) {
    let e = cosmos::Edition::ouvrir();
    let a = e.lignes("groupes n", 0..1);
    let gros = (0..3).map(|k| e.lignes::<String>("titres titre", k..k + 1)[0].len()).sum();
    (a, gros, e.lignes("groupes n", 0..1))
}""", cosmos=True)
    h = ranger([('titres', 0, 1, ['titre:texte'], [[b'a' * 30000000] * 3 + [b'b'] * 2])], lots=[('sens', [('groupes', 1, 2, ['n:u32', 'nq:u32'], [[2, 3, 0], [0, 0, 0]])])])
    r = m.appeler('f', hote=h)
    assert r.erreur is None and [list(x) if k != 1 else x for k, x in enumerate(r.valeur)] == [[2], 90000000, [2]], r.erreur


def test_seul_ce_qui_est_lu_est_controle(lecteur):
    """Un mensonge dans un bloc que la demande ne lit pas ne se voit pas : c'est le contrôle entier de l'édition (portable.py verifier) qui le trouve."""
    h = ranger([('numeros', 0, 2, ['numero:u64'], [[9, 8, 7, 6, 5]]), ('notions_nombres', 1, 9, ['n:u32'], [[6]]), ('listes', 0, 3, ['rang:u32'], [[0, 1, 2, 3, 4, 5]])])
    assert [list(x) for x in lecteur.appeler('morceaux', ['listes rang', [(0, 3)], []], hote=h).valeur[0]] == [[0, 1, 2]]
    r = lecteur.appeler('morceaux', ['listes rang', [(3, 4)], []], hote=h)      # le bloc entier est contrôlé, pas la seule ligne voulue
    assert r.erreur.endswith('« listes », champ « rang » : une valeur sort de « publications »')


@pytest.mark.parametrize('champs, faux, message', [
    (['x:u16'], bytes(5), "il manque des octets"), (['x:u16'], bytes(7), 'octets en trop : 1'), (['x:u16'], bytes(11), "le flux comprimé rend plus d'octets que prévu"), (['x:u8', 'l:u8:liste'], bytes(3) + struct.pack('<IB', 1, 7) + bytes(7), 'octets en trop : 1'),
    (['l:u8:liste'], struct.pack('<IB', 1, 7) + bytes([0, 0, 1, 0, 0, 0]), 'une place hors de sa liste'), (['l:u8:liste'], bytes(4) + bytes(6), 'une place hors de sa liste'),
    (['l:u8:liste'], b'\xff' * 13, 'il manque des octets'), (['t:texte'], b'\xff' * 12, 'il manque des octets'), (['t:texte'], bytes([2, 0, 0]) + bytes(9) + b'ab', 'octets en trop : 1'),
])
def test_bloc_mal_forme(lecteur, champs, faux, message):
    colonnes = [[None] * 3 if 'texte' in c else [0] * 3 for c in champs]
    h = seule(champs, colonnes, bloc=lambda t, b, o: comprimer(faux))
    r = lecteur.appeler('textes' if 'texte' in champs[0] else 'nombres', ['t ' + champs[0].split(':')[0]], hote=h)
    assert r.erreur and 'édition refusée : bloc 0 de « t » : ' + message in r.erreur, r.erreur


def test_texte_pas_utf8_et_bombe(lecteur):
    textes = lambda l: lecteur.appeler('textes', ['t t'], hote=seule(['t:texte'], [l]))
    assert textes(['é'.encode(), b'', None, '🙂à'.encode()]).valeur == ['é', '', None, '🙂à']
    for l in [b'ok', b'\xff'], [b'x\xc3', b'\xa9y'], [b'ok', b'\xc3', None, b'', b'\xa9'], [b'\xed\xa0\x80'], [b'ok', b'\xc3']:      # un signe coupé entre deux textes : chacun est faux
        assert textes(l).erreur.endswith("édition refusée : bloc 0 de « t » : un texte n'est pas de l'UTF-8"), l
    gros = comprimer(bytes(200 << 20))
    r = lecteur.appeler('nombres', ['t x'], hote=seule(['x:u8'], [[0] * 3], bloc=lambda t, b, o: gros))
    assert "le flux comprimé rend plus d'octets que prévu" in r.erreur
    r = lecteur.appeler('textes', ['t t'], hote=seule(['t:texte'], [[None] * 3], bloc=lambda t, b, o: gros), memoire=128 << 20)
    assert "le flux comprimé rend plus d'octets que prévu" in r.erreur


def test_page_qui_ment(lecteur):
    """Une page scellée peut mentir : elle ne désigne qu'un fichier de sa table, et rien au-delà de sa fin."""
    def lire(changer, table='a'):
        def page(t, p, o):
            return o if (t, p) != (table, 1) else struct.pack('<IQ44I', *changer(*struct.unpack('<IQ44I', o[:188]))) + o[188:]
        tables = [(table, 0, 1, ['x:u8'], [[k % 251 for k in range(300)]]), ('a_b', 0, 1, ['x:u8'], [[k % 7 for k in range(300)]])]
        return lecteur.appeler('nombres', [table + ' x'], hote=ranger(tables, coupes=1, page=page))     # fichiers : 1 l'index, 2 et 3 la table, 4 et 5 « a_b »
    assert lire(lambda f, d, *l: (f, d, *l)).valeur == [k % 251 for k in range(300)]
    for changer in (lambda f, d, *l: (0, d, *l), lambda f, d, *l: (1, d, *l), lambda f, d, *l: (4, d, *l), lambda f, d, *l: (9999, d, *l), lambda f, d, *l: (2 ** 32 - 1, d, *l),
                    lambda f, d, *l: (f, d + 1, *l), lambda f, d, *l: (f, 2 ** 64 - 1, *l), lambda f, d, *l: (f, d, *l[:-1], l[-1] + 1)):
        assert lire(changer).erreur.endswith("édition refusée : « a » : la table des blocs désigne des octets qui ne sont pas à elle")
    assert 'qui ne sont pas à elle' in lire(lambda f, d, *l: (1, d, *l), 'table').erreur      # le fichier « table_socle.bin » n'est pas à une table nommée « table »


def test_pages_menteuses(lien):
    """Des pages et des blocs changés au hasard, sans que l'hôte le voie : une réponse ou un arrêt qui le dit, jamais un plantage."""
    d, vus = random.Random(8), collections.Counter()
    base = next(h for h, c in iter(lambda: edition_de_liens(d), None) if len(c['ans']) == 700)      # assez grande pour que les fautes tombent dans ce qui est lu
    lus = [int(k) for k, x in re.findall(r'^fichier (\d+) (\w+)_\d\d.bin', base.fichiers[0].decode(), re.M) if x in ('listes', 'notions', 'notions_nombres', 'numeros', 'publications', 'themes', 'titres')]
    for _ in range(300):
        h = ranger([('x', 1, 1, ['x:u8'], [[0]])])
        h.fichiers = {k: bytearray(v) for k, v in base.fichiers.items()}
        for _ in range(d.choice([1, 1, 3])):
            o = h.fichiers[d.choice([1, 1, 1, *lus])]
            k = d.randrange(max(1, len(o) - 8))
            o[k:k + 8] = d.choice([bytes([d.randrange(256)]) + bytes(o[k + 1:k + 8]), b'\xff' * 8, bytes(8), struct.pack('<Q', d.choice([1, 99, (1 << 63) + 1, (1 << 64) - 300]))])[:len(o) - k]
        h.fichiers = {k: bytes(v) for k, v in h.fichiers.items()}
        r = lien.appeler('lien', ['K0', 'nom 1'], hote=h)
        assert r.erreur is None or any(x in r.erreur for x in ('édition refusée', 'lecture hors du fichier', 'lecture de ')), r.erreur
        vus[r.erreur is None] += 1
    assert vus[True] and vus[False] > 60


# ---- la demande « lien » entière

NOMS = ['İstanbul', 'ΣΑΣ Σίσυφος', 'Straße', 'straSSE', 'ÉNERGIE 100%', 'énergie 100%', 'a_b', 'a b', "l'eau", 'dit "oui"', 'retour\\ligne', 'ﬁn', 'x' * 300, '🙂 fin', 'K12', 'T11', 'é', 'e\u0301', 'tab\tdedans']


def edition_de_liens(d):
    """Une petite édition pénible : années absentes, négatives ou avant 1900, citations à égalité, titres absents ou vides, homonymes, notion sans thème. -> (hôte, ses colonnes)"""
    themes, publications = d.randint(1, 5), d.choice([1, 3, 40, 700])
    notions = themes + d.randint(2, 15)
    noms = [d.choice(NOMS) if d.random() < .5 else 'nom %d' % d.randrange(9) for _ in range(notions)]
    listes = [sorted(d.sample(range(publications), d.choice([0, 1, min(publications, 5), publications // 2, publications]))) for _ in noms]
    ans = [d.choice(d.choice([[0, -5, 1850, 1900, 1901, 2015, 2016, 2018, 2021, 2026, 2027], [0, -1], [0, 1700, 1900], [1999, 2020]])) for _ in range(publications)]
    c = {'cles': ['T%d' % x for x in d.sample(range(1, 999), themes)], 'noms': noms, 'listes': listes, 'ans': ans, 'cites': [d.choice([0, 0, 1, 7, 4294967295, d.randrange(50)]) for _ in ans],
         'numeros': d.sample(range(1, 1 << 40), publications), 'titres': [d.choice([None, '', 'été "x" \\ \n \x01 \u2028 🙂', 'mot ' * d.randrange(200), 't%d' % k]) for k in range(publications)],
         'fiches': [[d.choice(NOMS + ['']) for _ in range(themes)] for _ in range(3)], 'dominant': [d.choice([65535, *range(themes)]) for _ in noms], 'deg': [d.randrange(9) * bool(l) for l in listes], 'themes': themes}
    u = lambda l: [None if x is None else x.encode() for x in l]
    p = lambda: d.choice([1, 3, 16, 100, 4096]) if publications < 100 else d.choice([7, 100, 4096])
    code, base = lambda: d.choice(['', ':ecarts', ':liste']), lambda: d.randrange(2)
    par = p()
    h = ranger([
        ('notions', 1, p(), ['nom:texte'], [u(noms)]), ('themes', 1, p(), ['cle:texte', 'nom:texte', 'sous_champ:texte', 'champ:texte', 'domaine:texte'], [u(c['cles']), u(noms[:themes]), *map(u, c['fiches'])]),
        ('notions_nombres', 1, par, ['n:u32', 'deg:u32', 'dominant:u16', 'n2015:u32', 'n2018:u32', 'n2021:u32'], [[len(l) for l in listes], c['deg'], c['dominant'], *[[0] * notions] * 3]),
        *([('notions_sommes', 1, p(), ['n:u64', 'deg:u64'], [[sum(l[:k]) for k in range(0, notions, par)] for l in ([len(l) for l in listes], c['deg'])])] if d.random() < .7 else []),
        ('publications', base(), p(), ['annee:u16', 'cites:u32' + code()], [[a % 65536 for a in ans], c['cites']]), ('numeros', base(), p(), ['numero:u64' + code()], [c['numeros']]),
        ('listes', base(), p(), ['rang:u32' + code()], [sum(listes, [])]), ('titres', base(), p(), ['titre:texte'], [u(c['titres'])])],
        [('publications', publications), ('notions', notions), ('themes', themes), ('voisins_forts', 10), ('seuil', 1), ('N2015', 1), ('N2018', 1), ('N2021', 1)], d.choice([[], ['sens', 'mots', 'citations', 'seize_voisins']]), d.choice([0, 1 << 30]))
    return h, c


def lien_naif(c, a, b):
    """La réponse, sans son texte « lecture » ni « edition » : écrite depuis liens_reels.py, sur les colonnes d'origine."""
    clef = lambda i: c['cles'][i] if i < c['themes'] else 'K%d' % (i - c['themes'])
    cles, avertis, places = [clef(i) for i in range(len(c['noms']))], [], []
    for t in a.strip(), b.strip():
        q = ' '.join(t.lower().split())
        l = [cles.index(t)] if t in cles else [] if t[0] in 'TK' and t[1:].isdigit() else sorted((i for i, x in enumerate(c['noms']) if ''.join('i' if y == 'İ' else y.lower() for y in x) == q), key=lambda i: (-len(c['listes'][i]), i))
        if not l:
            return {'erreur': ('thème inconnu : ' if t[0] == 'T' else 'mot-clé inconnu : ') + t if t[0] in 'TK' and t[1:].isdigit() else "« %s » n'est le nom exact d'aucune notion" % t}
        places.append(l[0])
        if l[1:]:
            dit = lambda i: 'theme' if i < c['themes'] else 'mot'
            avertis.append('« %s » : %s (%s, n = %d) pris ; même nom aussi pour %s' % (
                t, c['noms'][l[0]], cles[l[0]], len(c['listes'][l[0]]), ', '.join('%s (%s, n = %d)' % (dit(i), cles[i], len(c['listes'][i])) for i in l[1:5])))
    fin = {'avertissement': ' ; '.join(avertis)} if avertis else {}
    x, y = places
    if x == y:
        return {'requete': 'lien', 'erreur': 'même nœud : « %s » et « %s » désignent %s' % (a, b, cles[x]), **fin}
    commun = sorted(set(c['listes'][x]) & set(c['listes'][y]))
    an = {r: None if not 0 < c['ans'][r] <= 2026 else max(c['ans'][r], 1900) for r in commun}
    par_an = collections.Counter(v for v in an.values() if v)
    dire = lambda v: '≤1900' if v == 1900 else str(v)
    cites = sorted(commun, key=lambda r: (-c['cites'][r], c['numeros'][r]))[:5]
    vieux = sorted(commun, key=lambda r: (an[r] or 9999, -c['cites'][r], c['numeros'][r]))[:3]
    fiche = lambda i: dict(zip(('sous_champ', 'champ', 'domaine'), ('', '', '') if c['dominant'][i] == 65535 else [f[c['dominant'][i]] for f in c['fiches']]),
                           cle=cles[i], nom=c['noms'][i], n=len(c['listes'][i]), type='theme' if i < c['themes'] else 'mot', liens=c['deg'][i])
    attendu = len(c['listes'][x]) * len(c['listes'][y]) / len(c['ans'])
    premiere, sures = min(par_an, default=None), [v for v in par_an if v > 1900]
    return {'requete': 'lien', 'a': fiche(x), 'b': fiche(y), 'n': len(commun), 'premiere_annee': '≤1900' if premiere == 1900 else premiere, 'premiere_annee_apres_1900': min(sures, default=None),
            'attendu_au_hasard': round(attendu, 3), 'rapport_au_hasard': round(len(commun) / attendu, 3) if attendu else None, 'par_annee': {dire(v): n for v, n in sorted(par_an.items())},
            'jusqua': {str(Y): sum(n for v, n in par_an.items() if v <= Y) for Y in (2015, 2018, 2021)},
            'exemples': [{'id': 'W%d' % c['numeros'][r], 'annee': an[r], 'cites': c['cites'][r], 'titre': c['titres'][r]} for r in cites + [r for r in vieux if r not in cites]], **fin}


def test_lien_contre_un_calcul_naif(lien):
    d, sortes = random.Random(20), collections.Counter()
    for _ in range(25):
        h, c = edition_de_liens(d)
        q = c['cles'] + ['K%d' % k for k in range(len(c['noms']) - c['themes'])]
        q = q * 3 + c['noms'] + ['  ' + x.lower() + '\t' for x in c['noms']] + [x.upper() for x in c['noms']] + ['T1000', 'K99', 'rien de tel']
        for _ in range(25):
            a, b = d.choice(q), d.choice(q)
            r = lien.appeler('lien', [a, b], hote=h)
            assert r.erreur is None, (a, b, r.erreur, r.ligne)
            v = json.loads(r.valeur[0])
            fin = [v.pop(k, None) for k in ('lecture', 'edition')]
            assert v == lien_naif(c, a, b), (a, b)
            sortes['erreur' if 'erreur' in v else 'vide' if not v['n'] else 'lien'] += 1
            if 'erreur' not in v:
                assert ('N = %d publications' % len(c['ans']) in fin[0]) and ('Ici n = 0' in fin[0]) == (not v['n']) and fin[1].startswith('édition portable « essai » : %d notions, ' % len(c['noms']))
                assert fin[1].endswith(' (entière)' if b'\nlot seize_voisins\n' in h.fichiers[0] else ' (pas encore entière : il manque sens, mots, citations, seize voisins)')
    assert min(sortes[k] for k in ('erreur', 'vide', 'lien')) > 40, sortes


def test_lien_sur_une_edition_qui_ment(lien):
    """Un rang hors des publications, ou qui casse l'ordre de sa liste : refusé, avec la table et le champ, jamais une réponse."""
    listes = {'x': [0, 2, 3], 'y': [1, 2, 3]}

    def demander(x, y):
        h = ranger([('publications', 0, 9, ['annee:u16'], [[2000] * 4]), ('notions', 1, 9, ['nom:texte'], [[b'x', b'y']]), ('themes', 1, 9, ['%s:texte' % c for c in ('cle', 'nom', 'sous_champ', 'champ', 'domaine')], [[b'T1']] * 5),
                    ('notions_nombres', 1, 9, ['n:u32'], [[len(x), len(y)]]),
                    ('listes', 0, 2, ['rang:u32'], [x + y])], [('N2015', 1), ('N2018', 1), ('N2021', 1)])
        return lien.appeler('lien', ['x', 'y'], hote=h)
    assert json.loads(demander(**listes).valeur[0])['n'] == 2
    for x, dit in ([0, 2, 4], 'une valeur sort de « publications »'), ([0, 2, 2], "une liste n'est pas croissante"), ([2, 0, 3], "une liste n'est pas croissante"):
        for l in {**listes, 'x': x}, {'x': [1, 2, 3], 'y': x}:
            r = demander(**l)
            assert r.valeur is None and r.erreur.endswith('édition refusée : « listes », champ « rang » : ' + dit), (x, r.erreur)


def test_lien_comme_portable(lien, tmp_path, monkeypatch):
    """Le lecteur de référence, sur les mêmes éditions : même réponse, même ordre des champs, même liste de lectures ; et par sa porte, la même chose."""
    if not os.path.exists(os.path.join(COSMOS, 'portable.py')):
        pytest.skip('cosmos/portable.py absent')
    pytest.importorskip('pyarrow')                                # le lecteur de référence rend ses titres dans une table de pyarrow
    monkeypatch.syspath_prepend(COSMOS)
    monkeypatch.setenv('COSMOS_PORTABLE', str(tmp_path))
    LR, P = pytest.importorskip('liens_reels'), pytest.importorskip('portable')
    d, faites = random.Random(21), 0
    for tour in range(8):
        h, c = edition_de_liens(d)
        dossier = tmp_path / str(tour)
        dossier.mkdir()
        for k, nom in enumerate(['racine.txt'] + [l.split(' ')[2] for l in h.fichiers[0].decode().split('\n') if l.startswith('fichier ')]):
            (dossier / nom).write_bytes(h.fichiers[k])
        G = P.ouvrir(LR, str(dossier))
        cles = c['cles'] + ['K%d' % k for k in range(len(c['noms']) - c['themes'])]
        for _ in range(12):
            a, b = d.choice(cles), d.choice(cles)
            voulu = json.loads(json.dumps(LR.lien(a, b, G=G), default=lambda o: o.item()))
            voulu.pop('preuve')
            if 'lecture' in voulu:
                voulu['lecture'] = voulu['lecture'].replace(' : les plus citées, puis les plus anciennes (', ' : les 5 plus citées, puis les 3 plus anciennes (')   # la phrase d'avant sa livraison 4
            r = lien.appeler('lien', [a, b], hote=h)
            v = json.loads(r.valeur[0])
            assert v == voulu and list(v) == list(voulu) and r.valeur[1].encode() == P.liste_lectures(G.racine, G.lecteur.lectures())
            porte = pont.Porte(P.Porte(str(dossier)))
            par_la_porte = lien.appeler('lien', [a, b], hote=porte)
            assert (par_la_porte.valeur, par_la_porte.pas) == (r.valeur, r.pas) and porte.lectures() == r.valeur[1]
            faites += 1
    assert faites == 96


def test_porte_en_panne(lecteur):
    """La panne de portable.py est un SystemExit : elle doit arriver comme une lecture impossible, pas arrêter Python."""
    h = seule(['x:u8'], [[1, 2, 3]])

    class Porte:                                                  # comme la vraie : un fichier inconnu est une exception
        empreinte, racine, lancements = 'abc', type('Racine', (), {'fichiers': {1: 0, 2: 0}}), 0
        prevoir, taille = (lambda self, l: None), (lambda self, f: len(h.fichiers[f]))

        def recommencer(self):
            Porte.lancements += 1

        def lire(self, fichier, debut, longueur):
            if fichier == 2:
                raise SystemExit('{"erreur": "bloc abîmé"}')
            return h.lire(fichier, debut, longueur)

        def lectures(self):
            return []
    with pytest.raises(pont.LectureImpossible, match='bloc abîmé'):
        lecteur.appeler('nombres', ['t x'], hote=pont.Porte(Porte()))
    annonce = R.compiler('pub fn f() -> u64 { cosmos::prevoir(&[(1, 0, 1)]); 7 }', cosmos=True)
    with pytest.MonkeyPatch.context() as p:                       # la même panne pendant une annonce : un avis, qui ne change rien
        p.setattr(Porte, 'prevoir', lambda self, l: sys.exit('{"erreur": "fichier absent"}'))
        assert annonce.appeler('f', hote=pont.Porte(Porte())).valeur == 7
    r = R.compiler('pub fn f() -> u64 { cosmos::taille(7) }', cosmos=True).appeler('f', hote=pont.Porte(Porte()))
    assert "fichier 7 inconnu de l'édition" in r.erreur and Porte.lancements == 3

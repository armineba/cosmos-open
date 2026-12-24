# -*- coding: utf-8 -*-
"""Le pont (cosmos/noyau/rust/pont.py) : un programme Rust lit une édition du cosmos, et rien d'autre. Les octets et le prix d'une lecture sont les mêmes partout, une demande
impossible est un arrêt net, une panne de l'hôte ne rend ni réponse ni preuve. Fausse édition : edition_essai.py."""
import copy
import ctypes
import gc
import os
import re
import struct
import sys
import threading
import weakref

import pytest

pytest.importorskip('wasmtime')

ICI = os.path.dirname(os.path.abspath(__file__))
NOYAU = os.path.join(os.path.dirname(ICI), 'noyau')
sys.path[:0] = [os.path.join(NOYAU, 'rust'), NOYAU, ICI]

import pont
import rust_noyau as R
from edition_essai import Edition

try:
    R.outils()
    MANQUE = ''
except R.RustAbsent as e:
    MANQUE = str(e)
pytestmark = pytest.mark.skipif(bool(MANQUE), reason=MANQUE or 'prêt')

BRUT = 'extern "C" { fn env_cosmos_lire(f: u64, d: u64, n: u64, ou: *mut u8, l: u64); fn env_cosmos_prevoir(l: *const u8, n: u64, q: u64); }\n'
LIRE = 'pub fn f(fichier: u64, debut: u64, n: usize) -> Vec<u8> { cosmos::lire(fichier, debut, n) }\n'
MODULES = {}


def module(src, **k):
    c = src, repr(k)
    if c not in MODULES:
        MODULES[c] = R.compiler(src, cosmos=True, **k)
    return MODULES[c]


def appel(src, *args, nom='f', hote=None, **k):
    return module(src).appeler(nom, args, hote=hote or Edition(), **k)


# ---- lire

def test_lire_taille_et_trace():
    e = Edition()
    for fichier, debut, n in (1, 0, 8004), (2, 63999, 1), (0, 0, 0), (2, 64000, 0), (2, 17, 4096):
        r = appel(LIRE, fichier, debut, n)
        assert r.erreur is None and bytes(r.valeur) == e.fichiers[fichier][debut:debut + n]
        assert r.lectures == [(fichier, debut, n, pont.empreinte(e.fichiers[fichier][debut:debut + n]))]
    r = appel('pub fn f() -> Vec<u64> { (0..3).map(cosmos::taille).collect() }')
    assert r.valeur == [len(e.fichiers[k]) for k in range(3)] and r.lectures == []


def test_prix_fixe():
    src = BRUT + 'static mut O: [u8; 64000] = [0; 64000];\npub fn f(n: u64) { unsafe { env_cosmos_lire(2, 0, n, &raw mut O as *mut u8, 0) } }'
    pas = {n: appel(src, n).pas for n in (0, 8, 800, 64000)}
    assert pont.FORFAIT < pas[0] < pont.FORFAIT + 1000
    assert {n: p - pas[0] for n, p in pas.items()} == {n: n for n in pas}
    un, deux = (appel('pub fn f(n: u64) -> u64 { (0..n).map(|_| cosmos::taille(1)).sum() }', n).pas for n in (1, 2))
    assert 0 <= deux - un - pont.FORFAIT < 100


PARCOURS = '''
/// Le plus court chemin de a à b dans le graphe de edition_essai.py, en ne lisant que les listes utiles.
fn mots(o: &[u8]) -> Vec<u32> { o.chunks_exact(4).map(|c| u32::from_le_bytes(c.try_into().unwrap())).collect() }
pub fn chemin(a: u32, b: u32) -> Option<Vec<u32>> {
    let points = (cosmos::taille(1) / 4 - 1) as usize;
    let mut avant = vec![u32::MAX; points];
    let mut file = std::collections::VecDeque::from([a]);
    avant[a as usize] = a;
    while let Some(x) = file.pop_front() {
        if x == b {
            let mut l = vec![b];
            while *l.last().unwrap() != a { l.push(avant[*l.last().unwrap() as usize]); }
            l.reverse();
            return Some(l);
        }
        let ou = mots(&cosmos::lire(1, x as u64 * 4, 8));
        for y in mots(&cosmos::lire(2, ou[0] as u64 * 4, (ou[1] - ou[0]) as usize * 4)) {
            if avant[y as usize] == u32::MAX { avant[y as usize] = x; file.push_back(y); }
        }
    }
    None
}
'''


def test_un_vrai_parcours():
    e = Edition()
    ou = struct.unpack('<2001I', e.fichiers[1])
    v = struct.unpack('<16000I', e.fichiers[2])
    r = appel(PARCOURS, 3, 1234, nom='chemin')
    assert r.erreur is None and r.valeur[0] == 3 and r.valeur[-1] == 1234
    assert all(b in v[ou[a]:ou[a + 1]] for a, b in zip(r.valeur, r.valeur[1:]))
    loin, vus, n = {3}, {3}, 0                                     # la même distance, par un parcours en Python
    while 1234 not in vus:
        loin = {y for x in loin for y in v[ou[x]:ou[x + 1]]} - vus
        vus, n = vus | loin, n + 1
    assert len(r.valeur) == n + 1 and len(r.lectures) > 100


# ---- prevoir : un avis

class Bavarde(Edition):
    def __init__(self):
        super().__init__()
        self.vu = []

    def prevoir(self, liste):
        self.vu += liste


class Boudeuse(Edition):
    def prevoir(self, liste):
        raise OSError('réseau')


ANNONCE = '''pub fn f(l: Vec<(u64, u64, usize)>) -> usize { cosmos::prevoir(&l); cosmos::lire(1, 0, 8).len() }'''


def test_prevoir_ne_change_rien():
    b = Bavarde()
    l = [(1, 0, 8), (2, 100, 1000), (7, 0, 1), (2, 64000, 1), (2, 1 << 63, 1 << 62), (1, 0, pont.PLUS_LONGUE + 1)]
    r = [appel(ANNONCE, l, hote=h) for h in (Edition(), b, Boudeuse())]
    assert b.vu == l[:2]                                           # l'hôte ne reçoit que ce qui se lit
    assert len({(x.valeur, x.pas, x.erreur, repr(x.lectures)) for x in r}) == 1 and r[0].preuve == r[1].preuve == r[2].preuve
    assert appel(ANNONCE, []).pas < r[0].pas                       # l'annonce se paie à sa longueur


def test_prevoir_trop():
    b = Bavarde()
    r = appel(ANNONCE, [(2, 0, 64000)] * 20, hote=b, octets_lus=200000)
    assert r.erreur is None and len(b.vu) == 3
    b = Bavarde()
    r = appel(ANNONCE, [(1, 0, 1)] * 50, hote=b, lectures=20)
    assert r.erreur is None and len(b.vu) == 20


# ---- arrêts nets : les mêmes à chaque fois, avec la ligne du programme et une preuve qui se rejoue

@pytest.mark.parametrize('args, dit', [
    ((3, 0, 1), "fichier 3 inconnu de l'édition"),
    ((2 ** 64 - 1, 0, 0), "fichier 18446744073709551615 inconnu de l'édition"),
    ((2, 64000, 1), 'lecture hors du fichier 2 : octets 64000 à 64001, il en a 64000'),
    ((2, 2 ** 64 - 1, 1), 'lecture hors du fichier 2 : octets 18446744073709551615 à 18446744073709551616, il en a 64000'),
    ((2, 0, pont.PLUS_LONGUE), 'lecture hors du fichier 2 : octets 0 à 64000000, il en a 64000'),
    ((2, 0, pont.PLUS_LONGUE + 1), 'lecture de 64000001 octets : au plus 64000000 à la fois'),
    ((2, 0, 2 ** 64 - 1), 'lecture de 18446744073709551615 octets : au plus 64000000 à la fois')])
def test_refus(args, dit):
    src = '\n\n' + LIRE
    r, r2 = appel(src, *args), appel(src, *args)
    assert (r.erreur, r.ligne, r.valeur, r.lectures) == (dit, 3, None, [])
    assert r.pas == r2.pas and r.preuve == r2.preuve and R.rejouer(r.preuve, src, args, Edition()) == []


def test_plafonds():
    src = 'pub fn f(n: usize, fois: usize) -> usize {\n    let mut t = 0;\n    for _ in 0..fois { t += cosmos::lire(2, 0, n).len(); }\n    t\n}'
    assert appel(src, 1000, 10, octets_lus=10000, lectures=10).valeur == 10000
    r = appel(src, 1000, 11, octets_lus=10000)
    assert (r.erreur, r.ligne, len(r.lectures)) == ("trop d'octets lus : au plus 10000 par lancement", 3, 10)
    r = appel(src, 0, 11, lectures=10)
    assert (r.erreur, r.ligne, len(r.lectures)) == ('trop de lectures : au plus 10 par lancement', 3, 10)
    assert R.rejouer(r.preuve, src, (0, 11), Edition()) == []


@pytest.mark.parametrize('corps', ['loop { cosmos::lire(2, 0, 64000); }', 'loop { cosmos::taille(1); }', 'loop { cosmos::prevoir(&[]); }'])
def test_sans_fin(corps):
    r = appel('pub fn f() -> u8 { %s }' % corps, pas=10 ** 7)
    assert r.erreur == 'budget de pas épuisé (10000000)' and r.pas == 10 ** 7 and len(r.lectures) < 100
    assert r.preuve['reponse']['erreur'] == r.erreur


def test_pas_de_quoi_payer():
    """Une lecture qui dépasse le budget n'a pas lieu : l'hôte ne la voit pas."""
    h = Panne(OSError('lue sans être payée'))
    r = appel(LIRE, 2, 0, 64000, pas=pont.FORFAIT + 60000, hote=h)
    assert r.erreur == 'budget de pas épuisé (160000)' and r.lectures == []


ALLOCATEUR = '''use std::alloc::{GlobalAlloc, Layout, System};
struct A;
unsafe impl GlobalAlloc for A {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 { if unsafe { FINI } == QUAND { cosmos::taille(1); } unsafe { System.alloc(l) } }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) { unsafe { System.dealloc(p, l) } }
}
#[global_allocator]
static G: A = A;
static mut FINI: bool = false;
pub fn f(v: Vec<u8>) -> Vec<u8> { unsafe { FINI = true; } v.iter().map(|x| x + 1).collect() }'''


@pytest.mark.parametrize('quand', ['false', 'true'])
def test_hors_du_calcul(quand):
    """L'allocateur du programme sert aussi avant le calcul (recevoir les arguments) et après (rendre la réponse) : là, rien n'est compté, donc rien ne se lit."""
    src = ALLOCATEUR.replace('QUAND', quand)
    r = appel(src, b'abcde')
    assert (r.erreur, r.ligne, r.valeur) == ('lecture du cosmos hors du calcul', 4, None) and R.rejouer(r.preuve, src, [b'abcde'], Edition()) == []


def test_memoire():
    r = appel('pub fn f() -> usize { let mut v = vec![]; loop { v.push(cosmos::lire(2, 0, 64000)); if v.len() > 9999 { return 0; } } }', memoire=16 << 20)
    assert r.erreur == 'mémoire épuisée (budget 16 Mo)'


# ---- l'hôte n'a pas pu : ni réponse ni preuve

class Panne(Edition):
    def __init__(self, rend):
        super().__init__()
        self.rend = rend

    def lire(self, *a):
        if isinstance(self.rend, Exception):
            raise self.rend
        return self.rend


@pytest.mark.parametrize('rend, dit', [(OSError('connexion coupée'), 'connexion coupée'), (KeyError(), 'KeyError'), (b'', '0 octets au lieu de 8'), (b'123456789', '9 octets au lieu de 8'),
                                       (None, 'NoneType au lieu de 8'), ('12345678', 'str au lieu de 8')])
def test_panne(rend, dit):
    with pytest.raises(pont.LectureImpossible, match='^lecture impossible, à refaire : .*' + re.escape(dit)):
        appel(LIRE, 1, 0, 8, hote=Panne(rend))


@pytest.mark.parametrize('taille', [-1, 1 << 63, 3.5, True, 'x'])
def test_taille_folle(taille):
    h = Edition()
    h.taille = lambda k: taille
    with pytest.raises(pont.LectureImpossible):
        appel(LIRE, 1, 0, 8, hote=h)


def test_deux_fils():
    """wasmtime-py ne garde qu'une exception pour tous les fils : chacun doit recevoir la sienne."""
    module(LIRE)
    vu = []

    def tourner(k):
        for _ in range(30):
            try:
                r = appel(LIRE, 1, 0, 8, hote=Panne(OSError('panne %d' % k)) if k % 2 else None)
                vu.append(k % 2 == 0 and r.erreur is None)
            except pont.LectureImpossible as e:
                vu.append(k % 2 == 1 and str(e).endswith('panne %d' % k))
    fils = [threading.Thread(target=tourner, args=(k,)) for k in range(4)]
    [f.start() for f in fils]
    [f.join() for f in fils]
    assert len(vu) == 120 and all(vu)


# ---- ce qu'un programme ne peut pas faire

def test_sans_edition():
    for src in (LIRE, 'use cosmos::lire;\npub fn f() -> usize { lire(1, 0, 1).len() }'):
        with pytest.raises(R.RustRefuse, match='il lit le cosmos .* aucune édition ne lui est donnée') as e:
            R.compiler(src)
        assert 'cosmos=True' in str(e.value) and 'hote=' in str(e.value)      # ce qu'il faut faire, et où le lire
        assert os.path.dirname(NOYAU) not in str(e.value)         # un refus se lit pareil sur toute machine : aucun chemin d'ici
        with open(os.path.join(os.path.dirname(os.path.dirname(NOYAU)), str(e.value).split(' dans ')[-1]), encoding='utf-8') as f:
            assert '## Lire une édition du cosmos' in f.read()
    with pytest.raises(ValueError):
        module(LIRE).appeler('f', [1, 0, 1])
    m = R.compiler('mod cosmos { pub fn lire(a: u64) -> u64 { a + 1 } }\npub fn f(a: u64) -> u64 { cosmos::lire(a) }')         # un module à lui, du même nom
    assert m.appeler('f', [1]).valeur == 2 and b'cosmos' not in m.octets
    with pytest.raises(ValueError):
        m.appeler('f', [1], hote=Edition())



@pytest.mark.parametrize('corps, dit', [
    ('env_cosmos_lire(2, 0, 8, 0xffff_fff0 as *mut u8, 7)', 'adresse hors de la mémoire (unsafe)'),
    ('env_cosmos_lire(2, 0, 8, (1usize << 40) as *mut u8, 7)', 'adresse hors de la mémoire (unsafe)'),
    ('env_cosmos_lire(2, 0, 8, usize::MAX as *mut u8, 7)', 'adresse hors de la mémoire (unsafe)'),
    ('env_cosmos_prevoir(8 as *const u8, 1 << 24, 7)', 'adresse hors de la mémoire (unsafe)'),
    ('env_cosmos_prevoir(8 as *const u8, u64::MAX, 7)', 'budget de pas épuisé (10000000000)')])
def test_unsafe(corps, dit):
    """En direct, sans cosmos.rs : l'hôte n'écrit et ne lit que dans la mémoire du programme."""
    r = appel(BRUT + 'pub fn f() -> u8 { unsafe { %s }; 1 }' % corps)
    assert (r.erreur, r.valeur, r.lectures) == (dit, None, [])


def test_unsafe_chez_lui():
    r = appel(BRUT + 'pub fn f() -> Vec<u8> { let mut v = vec![9u8; 10]; unsafe { env_cosmos_lire(1, 4, 8, v.as_mut_ptr().add(1), 7) }; v }')
    assert bytes(r.valeur) == b'\x09' + Edition().fichiers[1][4:12] + b'\x09'


@pytest.mark.parametrize('src', [
    BRUT + 'pub fn f() -> u8 { unsafe { env_cosmos_lire(1, 0, 8, 8 as *mut u8, 7) }; 1 }',
    '#[link(wasm_import_module = "cosmos")] unsafe extern "C" { fn lire(f: u64) -> u64; }\npub fn f() -> u64 { unsafe { lire(1) } }'])
def test_sans_edition_en_direct(src):
    with pytest.raises(R.RustRefuse):
        R.compiler(src)


def test_entree_a_lui():
    """Une fonction du programme qui porte le nom d'une entrée : refusée avec une édition, ordinaire sans."""
    src = '#[unsafe(no_mangle)] pub extern "C" fn env_cosmos_taille(a: u64, b: u64) -> u64 { a + b }\npub fn f() -> u64 { env_cosmos_taille(1, 2) }'
    assert R.compiler(src).appeler('f').valeur == 3
    with pytest.raises(R.RustRefuse):
        R.compiler(src, cosmos=True)


def test_apres_le_calcul():
    src = 'pub struct X(u8);\nimpl Drop for X { fn drop(&mut self) { cosmos::lire(1, 0, 8); } }\npub fn f() -> &\'static [u8] { Box::leak(Box::new(X(1))); &[1] }\n'
    assert appel(src).valeur == [1]
    src = '''use std::sync::Arc;
pub struct X;
impl Drop for X { fn drop(&mut self) { cosmos::lire(1, 0, 8); } }
thread_local!(static T: std::cell::RefCell<Vec<X>> = const { std::cell::RefCell::new(vec![]) });
pub struct L(Vec<u8>);
pub fn f() -> Vec<(u8, u8)> { T.with(|t| t.borrow_mut().push(X)); vec![(1, 2)] }'''
    r = appel(src)
    assert r.valeur == [(1, 2)] or r.erreur == 'lecture du cosmos hors du calcul'
    assert r.lectures == []


# ---- la preuve

def test_preuve(monkeypatch):
    args = 3, 1234
    r = appel(PARCOURS, *args, nom='chemin')
    p = r.preuve
    assert sorted(p) == sorted(re.findall(r'^(\w+) ', pont.CHAMPS, re.M))
    assert p['lectures'] == {'nombre': len(r.lectures), 'octets': sum(l[2] for l in r.lectures), 'empreinte': pont.empreinte(pont.texte_des_lectures(r.lectures))}
    assert p['edition'] == Edition().empreinte() and p['programme'] == pont.empreinte(PARCOURS) and p['pas'] == r.pas
    assert R.rejouer(p, PARCOURS, args, Edition()) == []
    with monkeypatch.context() as m:                              # la machine n'a pas pu recompiler : ce n'est pas une preuve qui ne se retrouve pas
        vus = []
        m.setattr(R, 'compiler', lambda *a, **k: (vus.append(k), (_ for _ in ()).throw(R.CompilationArretee('trop long'))))
        with pytest.raises(R.RustAbsent, match='ne dit rien du programme'):
            R.rejouer(p, PARCOURS, args, Edition())
        assert vus[0]['juge'] is True                             # et qui rejoue laisse plus de temps que qui a trouvé
    champs = lambda *a, **k: [x.split(' :')[0] for x in R.rejouer(*a, **k)]
    assert champs(p, PARCOURS, (3, 1235), Edition())[0] == 'arguments'
    assert 'programme' in champs(p, PARCOURS + '\n', args, Edition())
    autre = Edition()
    autre.fichiers[2] = autre.fichiers[2][:-4] + b'\0\0\0\0'
    autre.fichiers[0] += b'!'
    assert 'edition' in champs(p, PARCOURS, args, autre)
    for champ, faux in (('pas', p['pas'] - 1), ('module', '0' * 64), ('reponse', dict(p['reponse'], valeur='0' * 64)), ('lectures', dict(p['lectures'], nombre=1))):
        assert champs(dict(p, **{champ: faux}), PARCOURS, args, Edition()) == [champ]


def test_preuve_hostile():
    """Une preuve vient de n'importe qui : elle ne fait ni travailler plus que permis, ni tomber celui qui la contrôle."""
    p = appel(LIRE, 1, 0, 8).preuve
    for chemin, valeur in ((('plafonds', 'pas'), 10 ** 18), (('plafonds', 'memoire'), 1 << 40), (('plafonds', 'lectures'), 10 ** 9), (('plafonds', 'octets_lus'), -1), (('plafonds', 'pas'), 1e9),
                           (('plafonds', 'pas'), True), (('compilation', 'edition_rust'), '--version'), (('compilation', 'optimiser'), '3 -C linker=x'), (('compilation', 'controles'), None),
                           (('fonction',), ['f']), (('fonction',), 'g')):
        q = copy.deepcopy(p)
        ou = q
        for c in chemin[:-1]:
            ou = ou[c]
        ou[chemin[-1]] = valeur
        assert R.rejouer(q, LIRE, (1, 0, 8), Edition()) != [], chemin
    for q in ({}, None, [], 3, {'plafonds': None}, dict(p, plafonds={}), dict(p, compilation=[])):
        assert R.rejouer(q, LIRE, (1, 0, 8), Edition()) != []


def test_essais_avec_une_edition():
    src = LIRE + '#[test] fn juste() { assert_eq!(f(1, 0, 4), [0, 0, 0, 0]); }\n#[test] fn faux() { f(9, 0, 1); }\n#[test] #[should_panic] fn attendu() { f(9, 0, 1); }'
    r = {x.nom: x for x in module(src, essais=True).essayer(hote=Edition())}
    assert r['juste'].erreur is None and len(r['juste'].lectures) == 1
    assert (r['faux'].erreur, r['faux'].ligne) == ("fichier 9 inconnu de l'édition", 1)
    assert r['attendu'].erreur == "fichier 9 inconnu de l'édition"  # un arrêt n'est pas une panique du programme


def test_plus_longue():
    """La même limite des deux côtés, et elle tient dans la mémoire donnée d'habitude."""
    with open(os.path.join(NOYAU, 'rust', 'cosmos.rs'), encoding='utf-8') as f:
        assert eval(re.search(r'PLUS_LONGUE: usize = ([\d_]+);', f.read())[1]) == pont.PLUS_LONGUE
    h = Edition()
    h.fichiers[5] = bytes(pont.PLUS_LONGUE)
    r = appel('pub fn f(n: usize) -> usize { let v = cosmos::lire(5, 0, n); v.iter().filter(|x| **x == 0).count() }', pont.PLUS_LONGUE, hote=h)
    assert r.valeur == pont.PLUS_LONGUE


# ---- un juge enchaîne des milliers de programmes : un refus ne laisse rien derrière lui

def occupe():
    """(Mo engagés par ce processus, poignées ou fichiers ouverts), ou None là où l'on ne sait pas."""
    if os.name == 'nt':
        t, n = (ctypes.c_size_t * 10)(), ctypes.c_ulong()          # la structure de Windows : deux entiers de 32 bits, puis neuf de 64 ; le dernier est la mémoire engagée
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), t, ctypes.sizeof(t))
        ctypes.windll.kernel32.GetProcessHandleCount(ctypes.c_void_p(-1), ctypes.byref(n))
        return t[9] >> 20, n.value
    try:
        with open('/proc/self/statm') as f:
            return int(f.read().split()[5]) * os.sysconf('SC_PAGE_SIZE') >> 20, len(os.listdir('/proc/self/fd'))
    except OSError:
        return None


class EnPanne(Edition):
    def lire(self, fichier, debut, longueur):
        raise OSError('réseau')


@pytest.mark.parametrize('src, hote, suite', [
    ('pub fn f() -> usize { cosmos::lire(9, 0, 1).len() }', Edition, 'refus'), ('pub fn f() -> u64 { cosmos::taille(9) }', Edition, 'refus'),
    ('pub fn f() -> usize { cosmos::lire(1, 0, 100_000_000).len() }', Edition, 'refus'), ('pub fn f() -> usize { (0..).map(|_| cosmos::lire(1, 0, 8).len()).sum() }', Edition, 'refus'),
    ('pub fn f() -> usize { cosmos::lire(1, 0, 8).len() }', EnPanne, 'panne'), ('pub fn f() -> usize { cosmos::lire(1, 0, 8).len() }', Edition, 'réussi')])
def test_un_refus_ne_laisse_rien(src, hote, suite):
    m, vus = module(src), []

    def un():
        h = hote()
        vus.append(weakref.ref(h))
        try:
            r = m.appeler('f', hote=h, pas=10 ** 8)
            assert (r.erreur is None) == (suite == 'réussi')
        except pont.LectureImpossible:
            assert suite == 'panne'
    un()
    gc.collect()
    avant = occupe()
    for _ in range(40):
        un()
    gc.collect()
    assert [x() for x in vus] == [None] * 41                       # l'hôte est rendu, donc l'instance qui le tenait
    if avant:
        assert occupe()[0] - avant[0] < 100 and occupe()[1] - avant[1] < 10, (avant, occupe())      # avant la correction : 8 Mo et une poignée par refus


def test_un_essai_refuse_ne_laisse_rien():
    m, vus = R.compiler('#[test]\nfn t() { cosmos::taille(9); }', essais=True, cosmos=True), []
    for _ in range(3):
        h = Edition()
        vus.append(weakref.ref(h))
        assert "fichier 9 inconnu de l'édition" in m.essayer(hote=h)[0].erreur
        del h
    gc.collect()
    assert [x() for x in vus] == [None] * 3

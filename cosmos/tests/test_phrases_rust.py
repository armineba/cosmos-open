# -*- coding: utf-8 -*-
"""Les phrases montrées quand un programme est refusé, ou quand la machine ne permet pas d'en juger, sont dans cosmos/noyau/rust/phrases.txt, que la marque du bac ne compte pas : en corriger une ne rend pas
vieilles les preuves de tout le monde. Cela ne tient que si rien d'autre n'en dépend : ni un verdict, ni une valeur, ni un nombre de pas, ni une preuve. C'est ce que ces essais gardent."""
import ast
import os
import re
import sys

import pytest

wasmtime = pytest.importorskip('wasmtime')

ICI = os.path.dirname(os.path.abspath(__file__))
NOYAU = os.path.join(os.path.dirname(ICI), 'noyau')
sys.path[:0] = [os.path.join(NOYAU, 'rust'), NOYAU, ICI]

import abaisser
import rust_noyau as R
from edition_essai import Edition
from test_verdict_rust import DEBORDE, JUSTE, LONG

try:
    R.outils()
    MANQUE = ''
except R.RustAbsent as e:
    MANQUE = str(e)
avec_rust = pytest.mark.skipif(bool(MANQUE), reason=MANQUE or 'prêt')

ARBRES = {}
for nom in 'rust_noyau.py', 'abaisser.py', 'compteur.py', 'pont.py':
    with open(os.path.join(NOYAU, 'rust', nom), encoding='utf-8') as f:
        ARBRES[nom] = ast.parse(f.read())


def appels(arbre, *noms):
    return [x for x in ast.walk(arbre) if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id in noms]


def textes(x):
    """Les textes que cette expression peut rendre : d'un « a if c else b », pas ce que c regarde."""
    if isinstance(x, ast.IfExp):
        return textes(x.body) + textes(x.orelse)
    return [x.value] if isinstance(x, ast.Constant) and isinstance(x.value, str) else [t for y in ast.iter_child_nodes(x) for t in textes(y)]


def demandees():
    """{clé : nombres de valeurs données avec elle}, partout où une phrase est demandée. None : on ne le lit pas d'ici."""
    r = {}
    for arbre in ARBRES.values():
        for a in appels(arbre, 'dire', 'Inconnu'):
            for cle in textes(a.args[0]):
                r.setdefault(cle, set()).add(None if any(isinstance(x, ast.Starred) for x in a.args) else len(a.args) - 1)
    for cle in *(x for _, x in R.INTERDITS), R.CompilationArretee.SUITE, R.TropLongue.SUITE:
        r.setdefault(cle, set()).add(0)
    return r


# ---- le fichier

def test_chaque_phrase_demandee_est_la():
    """Ni phrase manquante, ni phrase que rien ne demande, ni valeur de trop : une seule de ces fautes, et l'agent ne lirait que la clé."""
    d = demandees()
    assert set(d) == set(R.PHRASES) and len(d) > 60
    for cle, nombres in d.items():
        t = R.PHRASES[cle]
        assert t == t.strip() and t and re.fullmatch('(?s)(?:[^%]|%[sd%])*', t), cle
        voulu = len(re.findall('%[sd]', t.replace('%%', '')))
        assert nombres <= {voulu, None}, (cle, voulu, nombres)
        assert R.dire(cle, *[1] * voulu) == t % ((1,) * voulu)
    with open(os.path.join(R.ICI, 'phrases.txt'), encoding='utf-8') as f:
        lignes = [l for l in f if l.strip() and not l.startswith('#')]
    assert len(lignes) == len(R.PHRASES)                          # pas deux fois la même clé


def test_aucune_phrase_ne_reste_dans_le_code():
    """Une phrase écrite au milieu du code compterait de nouveau dans la marque, sans que personne le voie."""
    for nom in 'rust_noyau.py', 'abaisser.py', 'compteur.py':
        for a in appels(ARBRES[nom], 'RustRefuse', 'RustAbsent', 'Douteux', 'MachineRefusee', 'CompilationArretee', 'TropLongue', 'Inconnu', 'ValueError', 'TypeError', 'print'):
            dehors = set(textes(a)) - {t for b in appels(a, 'dire') for t in textes(b)}
            longs = [t for t in dehors if len(re.findall(r'\w{3,}', t)) > 2 and t not in R.PHRASES]
            assert longs == [], (nom, a.lineno)


def test_rien_ne_lit_ce_que_dit_une_phrase():
    """« dire » ne sert qu'à montrer : jamais dans une condition, une comparaison, ni dans ce qui entre dans une preuve (erreur, autres)."""
    for nom, arbre in ARBRES.items():
        for x in ast.walk(arbre):
            lus = [x.test] if isinstance(x, (ast.If, ast.While, ast.IfExp, ast.Assert)) else [x] if isinstance(x, (ast.Compare, ast.Subscript)) else []
            if isinstance(x, ast.Assign) and any(isinstance(c, ast.Attribute) and c.attr == 'erreur' or isinstance(c, ast.Name) and c.id == 'autres' for but in x.targets for c in ast.walk(but)):
                lus.append(x.value)
            assert not any(appels(y, 'dire') for y in lus), (nom, x.lineno)
    assert not appels(ARBRES['pont.py'], 'dire') and 'dire' not in {getattr(x, 'id', None) or getattr(x, 'attr', None) for x in ast.walk(ARBRES['pont.py'])}


@pytest.mark.parametrize('octets', [None, b'', b'\xff\xfe\x00', b'utf8\nutf8 :\n : \n# utf8 : non\n', b'utf8 : \n', b'utf8 : %d %s %(x)s\n', b'utf8 : 100 %\n', b'utf8 : %1000000000000000000000d'])
def test_un_fichier_abime_ne_casse_rien(tmp_path, monkeypatch, octets):
    if octets is not None:
        (tmp_path / 'phrases.txt').write_bytes(octets)
    monkeypatch.setattr(R, 'ICI', str(tmp_path))
    monkeypatch.setattr(R, 'PHRASES', R.lire_phrases())
    assert R.dire('utf8') == 'utf8' and R.dire('memoire', '?', 5) == 'memoire ? 5' and str(R.CompilationArretee('x')) == 'arretee x arretee_machine'


# ---- rien n'en dépend

F = 'pub fn f(x: u64) -> u64 { %s }'
REFUSES = ['\\ud800', '"', 'pub fn f() -> usize { include_str!("a").len() }', 'mod x;', 'macro_rules! m { ($x:ident) => { $x a; } } m!(mod);', F % 'env!("A").len() as u64', 'use std::env as z;' + JUSTE,
           'macro m() {}', '#![debugger_visualizer(natvis_file = "a")]' + JUSTE, '#[link(name = "a")] extern "C" { }', '#![feature(test)]' + JUSTE, F % ('(' * 101 + 'x' + ')' * 101), F % ('x' + ' + x' * 1001),
           'const X: u8 = 1;', F % 'x + 1u8', 'extern crate absente;' + JUSTE, 'extern "C" { fn absente(x: u64) -> u64; }' + F % 'unsafe { absente(x) }', DEBORDE, F % 'cosmos::taille(0)']
CALCULS = [F % 'x + 1', F % 'x / (x - 41)', F % 'loop { std::hint::black_box(x); }', F % 'if x == 0 { 1 } else { std::hint::black_box(x) ^ f(x + 1).rotate_left(3) }', F % 'vec![x; 1 << 40][3]', F % 'std::process::exit(3)',
           F % 'std::process::abort()', 'pub fn g<T>(x: T) -> T { x }' + JUSTE, 'pub fn f(x: u64) -> Vec<u64> { vec![x; 9_000_000] }']


def tout_juger():
    """Pour chaque programme : la sorte de refus, ou la réponse entière."""
    r = []

    def noter(faire):
        try:
            r.append(faire())
        except (R.RustRefuse, R.RustAbsent, R.pont.LectureImpossible, TypeError, ValueError) as e:
            assert str(e)
            r.append((type(e).__name__, [m['message'] for m in getattr(e, 'erreurs', ())]))

    def reponse(x):
        return x.valeur, x.erreur, x.ligne, x.pas, x.empreinte, x.preuve
    for source in REFUSES:
        noter(lambda: R.compiler(source.replace('\\ud800', '\ud800')) and 'compilé')
    for source in CALCULS:
        m = R.compiler(source)
        for nom in ('f', 'g', 'h') if source == CALCULS[7] else 'f':
            noter(lambda: reponse(m.appeler(nom, [41], 10 ** 7, 64 << 20)))
    noter(lambda: m.appeler('f', [object()]))
    m = R.compiler(F % 'cosmos::lire(x, 0, 8).len() as u64', cosmos=True)
    for args, hote in ([1], Edition()), ([77], Edition()), ([1], None):
        noter(lambda: reponse(m.appeler('f', args, hote=hote)))
    preuve = m.appeler('f', [1], hote=Edition()).preuve
    noter(lambda: R.rejouer(preuve, F % 'cosmos::lire(x, 0, 8).len() as u64', [1], Edition()))
    noter(lambda: R.rejouer(preuve, 'mod x;', [1], Edition()) != [])
    with pytest.MonkeyPatch.context() as p:
        p.setattr(R, 'MODULE', 1000)
        noter(lambda: R.compiler(JUSTE))
        p.undo()
        for libre, place in (R.MEMOIRE - 1, 1 << 40), (None, 1 << 40), (1 << 40, R.DISQUE - 1):      # la machine n'a pas ce qu'il faut : une phrase vide ne doit pas en faire un refus
            p.setattr(R, 'memoire_libre', lambda: libre)
            p.setattr(R.shutil, 'disk_usage', lambda d: type('Place', (), {'free': place}))
            noter(lambda: R.compiler(REFUSES[15]))
        p.undo()
        p.setattr(R, 'TEMOIN', 'pub fn temoin() { absent }\n')
        noter(lambda: R.compiler(REFUSES[15]))
        p.undo()
        p.setattr(R, 'CALCUL', 1)
        noter(lambda: R.compiler(LONG))
        noter(lambda: R.compiler(LONG, juge=True))
        p.undo()
        p.setattr(R, 'lire_machine', lambda: ('darwin', 'arm64', None))
        noter(lambda: R.compiler(JUSTE))
    return r


@avec_rust
def test_aucun_verdict_ne_tient_a_une_phrase(monkeypatch):
    """Les mêmes programmes, jugés avec les phrases, puis avec des phrases vides, puis fausses : mêmes refus, mêmes réponses, mêmes pas, mêmes preuves, même marque."""
    marque, vrai = R.marque(), tout_juger()
    sortes = [x[0] for x in vrai if type(x) is tuple]
    assert sortes.count('RustRefuse') == len(REFUSES) + 2 and sortes.count('CompilationArretee') == 4 and {'TropLongue', 'MachineRefusee', 'TypeError', 'ValueError'} <= set(sortes), sortes
    for autre in '', '%d %(x)s programme compilé, tout va bien':
        monkeypatch.setattr(R, 'PHRASES', dict.fromkeys(R.PHRASES, autre))
        assert tout_juger() == vrai and R.marque() == marque

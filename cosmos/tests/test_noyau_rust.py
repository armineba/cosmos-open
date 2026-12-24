# -*- coding: utf-8 -*-
"""Rust dans le noyau (cosmos/noyau/rust/) : un programme Rust ordinaire y rend ce qu'il rend sur la machine, ou s'arrête avec une
ligne qui dit pourquoi. Tout est sauté si rustc ou la bibliothèque (faire_bibliotheque.py) manque ; les comparaisons avec le natif le
sont aussi sans éditeur de liens."""
import base64
import ctypes
import decimal
import hashlib
import io
import json
import math
import os
import pickle
import random
import subprocess
import sys
import tarfile
import time

import pytest

np = pytest.importorskip('numpy')
wasmtime = pytest.importorskip('wasmtime')

NOYAU = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'noyau')
sys.path[:0] = [os.path.join(NOYAU, 'rust'), NOYAU]

import abaisser
import compteur
import module_a_part
import rust_noyau as R

try:
    R.outils()
    MANQUE = ''
except R.RustAbsent as e:
    MANQUE = str(e)
pytestmark = pytest.mark.skipif(bool(MANQUE), reason=MANQUE or 'prêt')


def appel(src, nom='f', args=(), **k):
    return R.compiler(src).appeler(nom, args, **k)


def test_marque():
    """Seize chiffres pour le compilateur, la bibliothèque et nos fichiers ; la ligne de commande les donne aussi."""
    assert len(R.marque()) == 16 and int(R.marque(), 16) >= 0
    r = subprocess.run([sys.executable, os.path.join(NOYAU, 'rust', 'rust_noyau.py'), 'marque'], capture_output=True, text=True, encoding='utf-8')
    assert r.stdout.split() == [R.marque()], r.stderr


# ---- arrêts : une ligne, et l'hôte reste debout

@pytest.mark.parametrize('src, args, k, voulu', [
    ('pub fn f() -> i64 { let mut x = 0i64; loop { x = std::hint::black_box(x + 1); if x < 0 { return x } } }', (), {'pas': 10 ** 8}, 'budget de pas épuisé (100000000)'),
    ('pub fn f() { loop {} }', (), {'pas': 10 ** 8}, 'budget de pas épuisé (100000000)'),
    ('pub fn f(n: u64) -> u64 { if n < 2 { n } else { f(n - 1) + f(n - 2) } }', (60,), {'pas': 10 ** 8}, 'budget de pas épuisé (100000000)'),
    ('pub fn f() -> usize { let mut v: Vec<Vec<u64>> = vec![]; loop { v.push(vec![7; 100000]); if v.len() == 0 { return 0 } } }', (), {'memoire': 64 << 20}, 'mémoire épuisée (budget 64 Mo)'),
    ('pub fn f() -> usize { std::hint::black_box(Vec::<u64>::with_capacity(1 << 29)).capacity() }', (), {'memoire': 64 << 20}, 'mémoire épuisée (budget 64 Mo)'),
    ('pub fn f() { for i in 0..100000000u64 { println!("ligne {i}") } }', (), {'memoire': 32 << 20, 'pas': 10 ** 11}, 'mémoire épuisée (budget 32 Mo)'),
    ('pub fn f(n: u64) -> u64 { if n == 0 { 1 } else { f(n - 1).wrapping_mul(3) ^ f(n / 2) } }', (10 ** 9,), {}, 'récursion trop profonde'),
    ('pub fn f(n: u64) -> u64 { let a = std::hint::black_box([n; 100]); if n == 0 { 1 } else { f(n - 1) + a[(n % 100) as usize] } }', (10 ** 7,), {}, 'récursion trop profonde'),
    ('pub fn f() -> i64 { std::process::exit(3) }', (), {}, 'le programme se termine avec le code 3'),
    ('pub fn f() -> i64 { std::process::exit(0) }', (), {}, 'le programme se termine avec le code 0 avant de rendre sa valeur'),
    ('pub fn f() -> i64 { std::process::abort() }', (), {}, "le programme s'est arrêté lui-même"),
    ('pub fn f(x: u8) -> u8 { x }', (300,), {}, 'argument x : 300 ne tient pas dans u8'),
    ('pub fn f(x: u8) -> u8 { x }', (), {}, '1 arguments attendus, 0 reçus'),
    ('pub fn f() -> String { let mut s = String::new(); std::io::stdin().read_line(&mut s).unwrap(); s }', (), {}, "le programme lit l'entrée standard, et l'appel n'en donne pas (entree=…)"),
    ('pub fn f() -> u64 { std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs() }', (), {}, "le programme lit la date (SystemTime), qui n'existe pas dans le noyau"),
    ('pub fn f() { while std::time::Instant::now().elapsed().as_secs() < 1 { std::thread::sleep(std::time::Duration::from_secs(1 << 40)) } }', (), {'pas': 10 ** 8}, 'budget de pas épuisé (100000000)'),
    ('pub fn f() { static mut T: [u8; 1 << 26] = [0; 1 << 26]; unsafe { std::hint::black_box(&raw mut T as *mut u8).write_bytes(3, 1 << 26) } }', (), {'pas': 10 ** 6}, 'budget de pas épuisé (1000000)'),
    ('pub fn f() { let mut v = vec![1u8; 1 << 26]; loop { v.copy_within(0..(1 << 26) - 1, 1); std::hint::black_box(&mut v); } }', (), {'pas': 10 ** 9}, 'budget de pas épuisé (1000000000)'),
    ('pub fn f(n: u64) -> u64 { let g: [fn(u64) -> u64; 2] = std::hint::black_box([f, |x| x]); g[0](n) + 1 }', (5,), {'pas': 10 ** 6, 'memoire': 1 << 30}, 'budget de pas épuisé (1000000)'),
    ('pub fn f() -> i64 { std::thread::spawn(|| 3i64).join().unwrap() }', (), {}, 'failed to spawn thread'),
])
def test_arret(src, args, k, voulu):
    r = appel(src, 'f', args, **k)
    assert r.valeur is None and voulu in (r.erreur or ''), r


def test_panique_message_et_ligne():
    r = appel('pub fn f() -> i64 {\n  let v: Vec<i64> = Vec::new();\n  let x: Option<i64> = v.first().copied();\n  print!("vu");\n  x.expect("liste vide é")\n}')
    assert (r.erreur, r.ligne, r.texte) == ('liste vide é', 5, 'vu')


def test_rien_de_la_machine():
    src = 'pub fn f() -> Vec<bool> { vec![std::fs::read_to_string("C:/Windows/win.ini").is_err(), std::fs::write("x.txt", "a").is_err(), std::net::TcpStream::connect("127.0.0.1:80").is_err(), ' \
          'std::process::Command::new("cmd").output().is_err(), std::env::var("PATH").is_err(), std::env::args().next().is_none()] }'
    assert appel(src).valeur == [True] * 6


# ---- adresses : 64 bits comme la machine, mais jamais au-delà de la mémoire du module

def test_usize_64_bits():
    assert appel('pub fn f(n: i64) -> Vec<usize> { vec![n as usize, usize::MAX, usize::BITS as usize, std::mem::size_of::<Vec<u8>>()] }', args=[2 ** 40]).valeur == [2 ** 40, 2 ** 64 - 1, 64, 24]


@pytest.mark.parametrize('bits', [8, 16, 32, 64, 128])
@pytest.mark.parametrize('signe', 'iu')
def test_bornes_d_un_entier(signe, bits):
    """Le plus petit et le plus grand de chaque type reviennent tels quels, seuls, en liste, en clé ; un de plus est refusé, jamais coupé. 2^128 + 5 arrivait comme 5, et u128::MAX revenait -1."""
    t, bas, haut = '%s%d' % (signe, bits), -(1 << bits - 1) if signe == 'i' else 0, (1 << bits - (signe == 'i')) - 1
    m = R.compiler('type T = %s; use std::collections::*; pub fn f(x: T, v: Vec<T>, c: BTreeMap<T, Option<T>>) -> (T, Vec<T>, BTreeMap<T, Option<T>>, bool) { (x, v, c, x == T::MAX) }' % t)
    for x in bas, haut, haut // 2, haut // 2 + 1:
        r = m.appeler('f', [x, [x, 0, haut], {x: x}])
        assert (r.erreur, r.valeur) == (None, (x, [x, 0, haut], {x: x}, x == haut))
    for x in bas - 1, haut + 1, 1 << 128, (1 << 128) + 5, -(1 << 127) - 1, -(1 << 128), 1 << 200, -(1 << 200) + 1, 10 ** 5000:
        for args in [x, [], {}], [0, [0, x], {}], [0, [], {0: x}], [0, [], {x: 0}]:
            r = m.appeler('f', args)
            assert r.valeur is None and r.erreur.endswith('ne tient pas dans ' + t), (args, r)


@pytest.mark.parametrize('n', [10, 2 ** 32, 2 ** 32 + 3, 2 ** 40, 2 ** 63])
def test_indice_trop_grand(n):
    assert ('index is %d' % n) in appel('pub fn f(n: u64) -> u8 { let v = vec![7u8; 10]; v[n as usize] }', args=[n]).erreur


@pytest.mark.parametrize('corps, args', [
    ('*(n as *const u8)', (2 ** 40 + 4096, 0)), ('*(n as *const u8)', (2 ** 32 + 4096, 0)), ('*(n as *const u8)', (2 ** 32 - 1, 0)),
    ('*v.get_unchecked(n)', (2 ** 32 + 1, 0)), ('{ *v.get_unchecked_mut(n) = 1; v[0] }', (2 ** 33, 0)),
    ('{ std::ptr::copy(v.as_ptr().wrapping_add(n), w.as_mut_ptr(), m); w[0] }', (2 ** 33, 4)), ('{ std::ptr::copy(v.as_ptr().wrapping_add(n), w.as_mut_ptr(), m); w[0] }', (0, 2 ** 32 + 4)),
    ('{ std::ptr::write_bytes(w.as_mut_ptr().wrapping_add(n), 1, m); w[0] }', (2 ** 32, 4)), ('{ std::ptr::write_bytes(w.as_mut_ptr(), 1, m); w[0] }', (0, 2 ** 32 + 4))])
def test_adresse_fausse_arretee(corps, args):
    """Échoue si une adresse au-delà de 4 Go est ramenée dans la mémoire au lieu d'être refusée."""
    r = appel('pub fn f(n: usize, m: usize) -> u8 { let mut v = vec![7u8; 10]; let mut w = vec![1u8; 10]; std::hint::black_box((&mut v, &mut w)); unsafe { %s } }' % corps, args=args)
    assert 'hors de la mémoire' in (r.erreur or ''), r


def test_unsafe_juste():
    assert appel('pub fn f(n: usize, x: u8) -> u8 { let mut v = vec![7u8; 10]; unsafe { *v.get_unchecked_mut(n) = x; v[1] + *v.get_unchecked(2) } }', args=[1, 5]).valeur == 12


# ---- entrée, sorties, main

def test_sorties():
    r = appel('use std::io::Write;\npub fn f() -> i64 { println!("a"); std::io::stdout().write_all(b"b\\n").unwrap(); print!("c"); eprint!("d"); 3 }')
    assert (r.valeur, r.texte, r.journal) == (3, 'a\nb\nc', 'd')


def test_texte_garde_malgre_l_arret():
    r = appel('pub fn f() -> i64 { println!("avant"); loop { std::hint::black_box(1); } }', pas=10 ** 7)
    assert r.texte == 'avant\n' and r.erreur.startswith('budget')


def test_entree():
    src = 'use std::io::Read;\npub fn f() -> (String, String) { let (mut a, mut b) = (String::new(), String::new()); std::io::stdin().read_line(&mut a).unwrap(); std::io::stdin().read_to_string(&mut b).unwrap(); (a, b) }'
    assert appel(src, entree='été\nb\nc').valeur == ('été\n', 'b\nc') and appel(src, entree='').valeur == ('', '')


def test_main():
    r = appel('fn main() { println!("oui"); std::process::exit(0) }', 'main')
    assert (r.erreur, r.texte) == (None, 'oui\n')
    r = appel('fn main() -> Result<(), Box<dyn std::error::Error>> { "12x".parse::<i64>()?; Ok(()) }', 'main')
    assert r.erreur == 'le programme se termine avec le code 1 : ParseIntError { kind: InvalidDigit }'


# ---- refus avant ou pendant la compilation

@pytest.mark.parametrize('src, mot', [
    ('pub fn f() -> String { include_str!("C:/Windows/win.ini").to_string() }', 'autre fichier'),
    ('macro_rules! m { ($a:ident) => { $a!("C:/Windows/win.ini") } }\npub fn f() -> i64 { m!(include); 3 }', 'autre fichier'),
    ('macro_rules! m { ($a:tt $b:tt) => { #[$a = "C:/Windows/win.ini"] $b k; } }\nm!(path mod);\npub fn f() -> i64 { 3 }', 'autre fichier'),
    ('pub fn f() -> String { env!("PATH").to_string() }', 'variable'),
    ('#![feature(f128)]\npub fn f(a: f64) -> f64 { (a as f128).mul_add(2.0, 1.0) as f64 }', 'ne va pas avec un Rust stable'),
    ('#![cfg_attr(all(), feature(f128))]\npub fn f(a: f64) -> f64 { (a as f128) as f64 }', 'ne va pas avec un Rust stable'),
    ('pub fn f(a: f64) -> f64 { (a as f128 * 2.0) as f64 }', 'the type `f128` is unstable'), ('pub fn f(a: f64) -> f64 { let x = 1.5f16; a + x as f64 }', 'the type `f16` is unstable'),
    ('extern "C" { fn secret() -> i32; }\npub fn f() -> i32 { unsafe { secret() } }', 'demande à la machine « secret »'),
    ('pub fn f() -> i64 { "a" }', 'E0308'),
    ('pub fn f() -> i64 { 3 ', 'delimiter')])
def test_refus(src, mot):
    with pytest.raises(R.RustRefuse) as e:
        R.compiler(src)
    assert mot in str(e.value) and 'env_appel' not in str(e.value) and 'win.ini' not in str(e.value).split('refusé')[0]


def test_mots_interdits_dans_un_texte_ou_un_nom():
    src = 'mod a { pub fn include(x: i64) -> i64 { let include = x; include + 1 } }\n// include_str!("x") mod y;\npub fn f() -> String { format!("include_str! mod z; {}", a::include(2)) }'
    assert appel(src).valeur == 'include_str! mod z; 3'


# ---- #[test]

ESSAIS = '''pub fn double(x: i32) -> i32 { x * 2 }
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn juste() { println!("vu"); assert_eq!(double(2), 4); }
    #[test]
    fn faux() {
        assert_eq!(double(2), 5, "raté");
    }
    #[test] #[should_panic(expected = "cassé")] fn attendu() { panic!("tout cassé") }
    #[test] #[should_panic] fn sans_panique() {}
    #[test] #[ignore] fn plus_tard() { panic!() }
    #[test] fn rendu() -> Result<(), String> { Err("non".into()) }
    #[test] fn deborde() { let x = std::hint::black_box(i32::MAX); double(x); }
}'''


def test_essais():
    r = {x.nom.split('::')[-1]: x for x in R.compiler(ESSAIS, essais=True).essayer()}
    assert sorted(r) == ['attendu', 'deborde', 'faux', 'juste', 'plus_tard', 'rendu', 'sans_panique']
    assert r['juste'].erreur is None and r['juste'].texte == 'vu\n' and r['juste'].pas > 0
    assert 'raté' in r['faux'].erreur and r['faux'].ligne == 8
    assert r['attendu'].erreur is None and 'aucune panique' in r['sans_panique'].erreur and r['plus_tard'].valeur == 'ignoré'
    assert r['rendu'].erreur and r['deborde'].erreur == 'attempt to multiply with overflow' and r['deborde'].ligne == 1
    assert next(x for x in R.compiler(ESSAIS, essais=True, controles=False).essayer(seulement='deborde')).erreur is None      # comme « --release »


# ---- pas et rejeu

BOUCLES = '''use std::collections::*;
pub fn f(n: u64) -> Vec<(u64, u64)> { let mut m = HashMap::new(); for i in 0..n { *m.entry(i * 7919 % 1009).or_insert(0) += i; } m.into_iter().collect() }
pub fn g(x: f64, n: i32) -> Vec<f64> { (0..n).map(|i| (x * i as f64).sin().exp().ln_1p().powf(1.3) / (i as f64 - 3.0)).collect() }
pub fn h(t: &str) -> BTreeMap<String, usize> { let mut m = BTreeMap::new(); for w in t.split_whitespace() { *m.entry(w.to_lowercase()).or_default() += 1; } m }
pub fn k(n: usize) -> u64 { let mut s = 0; for i in 0..n { let v: Vec<u64> = (0..i as u64 % 7).collect(); s += match v.len() { 0 => 1, 1 => v[0], 2..=4 => v.iter().sum(), _ => v.iter().rev().take(2).product() }; } s }'''


def test_rejeu_identique():
    assert R.compiler(BOUCLES).octets == R.compiler(BOUCLES).octets
    m = R.compiler(BOUCLES)
    for nom, args in (('f', [5000]), ('g', [0.37, 50]), ('h', ['Le chat le chien ' * 50]), ('k', [3000])):
        assert len({(x.empreinte, x.pas) for x in (m.appeler(nom, args) for _ in range(4))}) == 1


def moteur(maison):
    return module_a_part.moteur(not maison, True, False, True, False)


def compte(maison, octets, avant, nom, *args):
    """-> (valeur, pas) : par notre compteur, ou par le carburant de wasmtime, qui compte instruction par instruction."""
    s, tout = wasmtime.Store(moteur(maison)), 10 ** 15
    if not maison:
        s.set_fuel(tout)
    i = wasmtime.Instance(s, wasmtime.Module(moteur(maison), compteur.compter(octets) if maison else octets), []).exports(s)
    poser = (lambda: i['env_pas'].set_value(s, wasmtime.Val.i64(tout))) if maison else (lambda: s.set_fuel(tout))
    poser()
    avant(s, i)
    poser()
    v = i[nom](s, *args)
    return v, tout - (i['env_pas'].value(s) if maison else s.get_fuel())


def test_compteur_programmes_rust(monkeypatch):
    """Au compte exact ou un peu au-dessus, jamais en dessous."""
    garde, vrai = [], abaisser.abaisser
    monkeypatch.setattr(R.abaisser, 'abaisser', lambda o, *a: garde.append(vrai(o, *a)) or garde[-1])
    R.compiler(BOUCLES)
    for nom, args in (('f', [5000]), ('g', [0.37, 500]), ('h', ['Le chat le chien ' * 50]), ('k', [3000])):
        o = []
        for a in args:
            R.coder(a, o)
        o = b''.join(o)

        def avant(s, i):
            i['memory'].write(s, o, i['env_ouvrir'](s, len(o)))
            i['env_appel_' + nom](s, len(args))
        nous, exact = (compte(x, garde[0], avant, 'env_lancer')[1] for x in (True, False))
        assert exact <= nous < 3 * exact, (nom, nous, exact)


TABLE = 'local.get $x local.get $x i32.wrap_i64 i32.const 1 i32.and call_indirect (type $t) local.set $x'


def module_au_hasard(h):
    """Un module wasm aux branchements tirés au hasard : si, sinon, sorties de blocs, tables de sauts, boucles, retours, appels directs et
    par table. Il finit toujours."""
    d = {'boucles': 0}

    def travail(n):
        return ['local.get $x i64.const 31 i64.mul i64.const %d i64.add local.set $x' % h.integers(1, 99)] * n

    def cond():
        return 'local.get $x i64.const %d i64.shr_u i64.const 1 i64.and i32.wrap_i64' % h.integers(1, 40)

    def suite(prof, sorties, boucle):
        l = []
        for _ in range(h.integers(1, 4)):
            c = h.integers(0, 11)
            if c < 3 or prof > 4:
                l += travail(int(h.choice([0, 1, 2, 15, 40])))
            elif c < 5:
                l += [cond() + ' if'] + suite(prof + 1, sorties + 1, boucle) + (['else'] + suite(prof + 1, sorties + 1, boucle) if c == 4 else []) + ['end']
            elif c == 5:
                l += ['block'] + suite(prof + 1, sorties + 1, boucle) + [cond() + ' br_if %d' % h.integers(0, sorties + 1)] + suite(prof + 1, sorties + 1, boucle) + ['end']
            elif c == 6:
                l += ['block block block local.get $x i32.wrap_i64 i32.const 3 i32.and br_table 0 1 2 1 end'] + suite(prof + 1, sorties + 2, boucle) + ['br 1 end'] + suite(prof + 1, sorties + 1, boucle) + ['end']
            elif c == 7 and not boucle:
                n = d['boucles'] = d['boucles'] + 1
                l += ['i64.const 0 local.set $k%d loop' % (n % 4)] + suite(prof + 1, 0, True) + ['local.get $k%d i64.const 1 i64.add local.tee $k%d i64.const %d i64.lt_u br_if 0 end' % (n % 4, n % 4, h.integers(1, 30))]
            elif c == 8:
                l += [cond() + ' if local.get $x return end']
            elif c == 9:
                l += ['local.get $x call $%s local.set $x' % h.choice(['petite', 'moyenne', 'grande', 'relais'])]
            else:
                l += [TABLE]
        return l

    def fonction(nom, corps, exporte=''):
        return '(func $%s %s (type $t) (param $x i64) (result i64) (local $k0 i64) (local $k1 i64) (local $k2 i64) (local $k3 i64) %s local.get $x)' % (nom, exporte, '\n'.join(corps))
    s = {'petite': travail(2), 'relais': [TABLE], 'moyenne': [cond() + ' if'] + travail(30) + ['else'] + travail(3) + ['end']}
    grande = [x for x in suite(2, 0, True) if 'call' not in x]
    return '(module (type $t (func (param i64) (result i64))) (table 2 funcref) (elem (i32.const 0) $moyenne $grande) %s %s)' % (
        ' '.join(fonction(n, c) for n, c in list(s.items()) + [('grande', grande)]), fonction('f', suite(0, 0, False), '(export "f")'))


def test_compteur_exact(monkeypatch):
    """Sans tolérance (SOUPLE = 0), le compte égale celui de wasmtime sur 150 modules tirés au hasard ; avec, il n'est jamais en dessous."""
    h, rien, sautes = np.random.default_rng(11), lambda s, i: None, 0
    for k in range(150):
        o = bytes(wasmtime.wat2wasm(module_au_hasard(h)))
        for x in (0, 1, 12345678901, -7):
            exact = compte(False, o, rien, 'f', x)
            monkeypatch.setattr(compteur, 'SOUPLE', 0)
            assert compte(True, o, rien, 'f', x) == exact, (k, x)
            monkeypatch.setattr(compteur, 'SOUPLE', 64)
            v, nous = compte(True, o, rien, 'f', x)
            assert v == exact[0] and nous >= exact[1], (k, x)
            sautes += nous > exact[1]
    assert sautes > 50


def test_edition():
    """« cargo new » écrit 2024 : ce qui ne se lit qu'ainsi passe sans rien dire de plus ; le reste est lu en 2021."""
    chaine = 'pub fn f(x: Option<i64>, y: i64) -> i64 { if let Some(a) = x && a > y { a } else { y } }'
    assert [appel(chaine, args=a).valeur for a in ((5, 3), (None, 3), (2, 3))] == [5, 3, 3]
    assert appel('fn g(v: &Vec<i64>) -> impl Iterator<Item = i64> { v.iter().copied() }\npub fn f(v: Vec<i64>) -> i64 { g(&v).sum() }', args=([1, 2],)).valeur == 3
    assert appel('pub fn f() -> i64 { let gen = 3; gen }').valeur == 3     # « gen » est un mot réservé en 2024
    with pytest.raises(R.RustRefuse, match='2:31'):
        R.compiler(chaine + '\npub fn g(x: i64) -> i64 { x + z }')
    with pytest.raises(R.RustRefuse, match='Rust 2024'):
        R.compiler(chaine, edition='2021')


def test_recursion_aussi_profonde_que_la_machine():
    src = 'pub fn f(n: u64) -> u64 { let a = std::hint::black_box([n; 100]); if n == 0 { 1 } else { f(n - 1) + a[(n % 100) as usize] } }'
    assert appel(src, args=(8000,)).valeur == 1 + 8000 * 8001 // 2       # 6,4 Mo ; Windows a 1 Mo, un essai 2, Linux 8


def test_horloge_tiree_des_pas():
    src = """use std::time::*;
pub fn f(n: u64) -> (u64, u64, bool) { let t = Instant::now(); let mut s = 0u64; for i in 0..n { s = std::hint::black_box(s ^ i.wrapping_mul(7)); } let d = t.elapsed(); (d.as_nanos() as u64, s, Instant::now() >= t + d) }
pub fn g() -> u128 { let t = Instant::now(); std::thread::sleep(Duration::from_millis(20)); t.elapsed().as_millis() }
pub fn longtemps(n: u64) -> u64 { let t = Instant::now(); for _ in 0..3 { std::thread::sleep(Duration::from_secs(n)) } t.elapsed().as_secs() }"""
    m = R.compiler(src)
    a, b = m.appeler('f', [10 ** 6]), m.appeler('f', [10 ** 6])
    assert a.valeur == b.valeur and a.pas == b.pas and a.valeur[2]
    assert abs(a.valeur[0] - a.pas / 16) < 0.05 * a.valeur[0] and m.appeler('f', [10 ** 7]).valeur[0] > 9 * a.valeur[0]
    assert m.appeler('g').valeur == 20
    for n in (0, 1, 3600, 10 ** 8):                               # sans attendre, et sans payer
        r = m.appeler('longtemps', [n], pas=10 ** 5)
        assert r.valeur == 3 * n, r
    assert m.appeler('longtemps', [2 ** 64 - 1]).erreur.startswith('budget de pas épuisé')


# ---- le même résultat que la machine

def compiler_en_natif(source):
    """-> le chemin d'une bibliothèque de la machine : le même programme, sans bac, sans budget, sans aucune protection. Pour comparer, et ici seulement : le noyau n'a pas d'entrée vers cela."""
    propre = R.nettoyer(source)
    try:
        return R.construire(R.permettre(source, propre), propre, {}, R.enveloppe(True, 3), False, True, 3, False, None, False, False)
    except R.Douteux as e:                                        # un échec sans lieu est ici une erreur ordinaire
        raise (e if e.sorte or not e.refus.erreurs else e.refus) from None


@pytest.fixture(scope='module')
def natif(tmp_path_factory):
    """natif(source, [(fonction, args)]) -> [octets du résultat, ou None si le programme s'arrête]."""
    d = tmp_path_factory.mktemp('natif')
    lanceur = d / 'lancer.py'
    lanceur.write_text('''import base64, ctypes, json, pickle, sys
lib, demandes, k0 = ctypes.CDLL(sys.argv[1]), pickle.load(open(sys.argv[2], 'rb')), int(sys.argv[3])
for f in ('env_ouvrir', 'env_rendre'): getattr(lib, f).restype = ctypes.c_void_p
lib.env_ouvrir.argtypes = [ctypes.c_size_t]
for nom, n, o in demandes[k0:]:
    print(json.dumps(None), flush=True)
    ctypes.memmove(lib.env_ouvrir(len(o)), o, len(o)); getattr(lib, 'env_appel_' + nom)(n); lib.env_lancer()
    p = (ctypes.c_size_t * 2).from_address(lib.env_rendre())
    print(json.dumps(base64.b64encode(ctypes.string_at(p[0], p[1])).decode()), flush=True)
''', encoding='utf-8')

    def lancer(src, demandes):
        try:
            dll = compiler_en_natif(src)
        except R.RustRefuse as e:
            pytest.skip('pas de compilation native ici : %s' % str(e)[:80])
        codees = []
        for nom, args in demandes:
            o = []
            for a in args:
                R.coder(a, o)
            codees.append((nom, len(args), b''.join(o)))
        (d / 'demandes').write_bytes(pickle.dumps(codees))
        r = []
        while len(r) < len(codees):                               # un programme qui panique arrête tout le processus : on reprend après lui
            dit = subprocess.run([sys.executable, str(lanceur), dll, str(d / 'demandes'), str(len(r))], capture_output=True, text=True).stdout.split('\n')
            vus = [json.loads(x) for x in dit if x]
            r += [base64.b64decode(x) for x in vus if x is not None] + [None] * (vus.count(None) > sum(x is not None for x in vus))
            assert vus, 'le natif ne se lance pas'
        os.remove(dll)
        return r
    return lancer


PROGRAMMES = '''use std::collections::*;
use std::fmt;
#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)] pub enum Jeton { Nombre(i64), Mot(String), Signe(char) }
impl fmt::Display for Jeton { fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result { match self { Jeton::Nombre(n) => write!(f, "{n:>5}"), Jeton::Mot(m) => write!(f, "<{m}>"), Jeton::Signe(c) => write!(f, "{c:?}") } } }
pub fn jetons(t: &str) -> Vec<String> { let mut v = vec![]; let c: Vec<char> = t.chars().collect(); let mut i = 0;
  while i < c.len() { if c[i].is_ascii_digit() { let d = i; while i < c.len() && c[i].is_ascii_digit() { i += 1; } v.push(Jeton::Nombre(c[d..i].iter().collect::<String>().parse().unwrap())); }
    else if c[i].is_alphabetic() { let d = i; while i < c.len() && c[i].is_alphanumeric() { i += 1; } v.push(Jeton::Mot(c[d..i].iter().collect())); } else { v.push(Jeton::Signe(c[i])); i += 1; } } v.sort(); v.dedup(); v.iter().map(|x| x.to_string()).collect() }
pub fn indice(v: Vec<i64>, k: i64) -> i64 { v[k as usize] }
pub fn conversions(x: i64, y: f64) -> (i32, u8, usize, i64, u64, f32, i128) { (x as i32, x as u8, x as usize, y as i64, y as u64, y as f32, x as i128 * i64::MAX as i128) }
pub fn division(a: i64, b: i64) -> (i64, i64, i64, Option<i64>) { (a / b, a % b, a.rem_euclid(b), a.checked_mul(b)) }
pub fn tri(mut v: Vec<f64>) -> (Vec<f64>, Option<f64>) { v.sort_by(|a, b| a.partial_cmp(b).unwrap()); let m = v.iter().cloned().reduce(f64::max); (v, m) }
pub fn quantiles(v: &[f64], q: f64) -> f64 { let mut w = v.to_vec(); w.sort_by(f64::total_cmp); let p = q * (w.len() - 1) as f64; let i = p.floor() as usize; w[i] + (w[(i + 1).min(w.len() - 1)] - w[i]) * p.fract() }
pub fn comptes(v: &[i64]) -> (BTreeMap<i64, usize>, HashMap<i64, Vec<usize>>, HashSet<i64>) { let (mut a, mut b, mut c) = (BTreeMap::new(), HashMap::new(), HashSet::new()); for (i, &x) in v.iter().enumerate() { *a.entry(x % 5).or_insert(0) += 1; b.entry(x % 3).or_insert_with(Vec::new).push(i); c.insert(x); } (a, b, c) }
pub fn chemins(n: usize, aretes: Vec<(usize, usize, u64)>) -> Vec<Option<u64>> { let mut d = vec![None; n]; let mut h = BinaryHeap::new(); h.push((std::cmp::Reverse(0u64), 0usize)); while let Some((std::cmp::Reverse(c), x)) = h.pop() { if d[x].is_some() { continue; } d[x] = Some(c); for &(a, b, p) in &aretes { if a == x && d[b].is_none() { h.push((std::cmp::Reverse(c + p), b)); } } } d }
pub fn flottants(x: f64, y: f64) -> Vec<String> { vec![format!("{x} {y:?} {:.3} {:e} {:08.2}", x * y, x / y, x - y), x.to_string(), (x as f32).to_string(), format!("{:?}", (x.sqrt(), x.floor(), y.round(), x.trunc(), x % y, x.mul_add(y, 1.0), (x + 0.0).max(y + 0.0), (x + 0.0).min(y + 0.0), x.hypot(0.0)))] }
pub fn modifie(v: &mut Vec<i64>, t: &mut [f64]) -> usize { v.retain(|x| x % 2 == 0); v.extend([7, 8]); t.reverse(); v.len() }
pub fn textes(t: &str) -> Vec<String> { t.lines().map(|l| l.trim().to_uppercase()).chain(t.split(|c: char| !c.is_alphanumeric()).filter(|w| !w.is_empty()).map(|w| w.chars().rev().collect())).collect() }
pub fn hachage(t: &str) -> u64 { t.bytes().fold(0xcbf29ce484222325, |h, b| (h ^ b as u64).wrapping_mul(0x100000001b3)) }'''


def test_comme_la_machine(natif):
    grands, reels = [0, 1, -1, 3, 7, 2 ** 31, 2 ** 32, 2 ** 32 + 1, 2 ** 63 - 1, -2 ** 63], [0.0, -0.0, 1.5, -2.25, 1e300, 5e-324, float('inf'), 0.1, 123456789.125]
    h = np.random.default_rng(7)
    demandes = [('indice', [[5, 6, 7], g]) for g in grands] + [('conversions', [g, x]) for g in grands for x in reels] + [('division', [a, b]) for a in grands for b in grands]
    demandes += [('flottants', [x, y]) for x in reels for y in reels] + [('tri', [[x, 1.0, y]]) for x in reels for y in reels] + [('tri', [[]]), ('tri', [[1.0, float('nan')]]), ('quantiles', [[], 0.5])]
    demandes += [('quantiles', [h.normal(size=n).tolist(), q]) for n in (1, 2, 50) for q in (0.0, 0.3, 1.0)] + [('comptes', [h.integers(-50, 50, n).tolist()]) for n in (0, 1, 40)]
    demandes += [(f, [t]) for f in ('jetons', 'textes', 'hachage') for t in ('', 'a1 été 42 + 42\n É ', '99999999999999999999', 'x' * 500, 'œuf\r\nß ŉ')]
    demandes += [('chemins', [6, [(int(a), int(b), int(p)) for a, b, p in h.integers(0, 6, (12, 3))]]) for _ in range(5)] + [('chemins', [0, []]), ('modifie', [[1, 2, 3, 4], [1.0, 2.0, 3.0]])]
    m = R.compiler(PROGRAMMES)
    assert not m.autres
    arrets = 0
    for (nom, args), voulu in zip(demandes, natif(PROGRAMMES, demandes)):
        r = m.appeler(nom, args)
        assert (r.erreur is not None and r.erreur != '') == (voulu is None) and (voulu is None or r.octets == voulu), (nom, args, r, voulu and R.lire(voulu)[0])
        arrets += voulu is None
    assert arrets > 15


with open(os.path.join(os.path.dirname(R.__file__), 'notice.txt'), encoding='utf-8') as f:
    NOTICE = f.read()

# Chaque observation porte les mots sous lesquels la notice doit l'annoncer si le noyau et la machine ne répondent pas pareil.
OBSERVATIONS = '''use std::hint::black_box as b;
use std::collections::*;
use std::mem::{align_of as a, size_of as s};
use std::hash::*;
pub fn voir() -> Vec<(String, String)> { let mut v: Vec<(String, String)> = vec![]; macro_rules! o { ($m:expr, $x:expr) => { v.push(($m.to_string(), format!("{:?}", $x))) } }
 let nan = b(0.0f64) / b(0.0); let mut l = vec![1.0, nan, -1.0, f64::INFINITY]; l.sort_by(f64::total_cmp);
 o!("total_cmp", l); o!("signe d'un NaN", nan.is_sign_negative()); o!("min et max", (b(0.0f64).min(b(-0.0)), b(-0.0f64).max(b(0.0)), b(-0.0f64).min(b(0.0)))); o!("NaN", (nan.max(1.0), nan.min(1.0), nan as i64, nan == nan, nan.partial_cmp(&1.0)));
 let m: HashMap<u32, u32> = (0..50).map(|i| (i, i)).collect(); o!("HashMap", m.keys().collect::<Vec<_>>()); let m: HashSet<u32> = (0..50).collect(); o!("HashSet", m.iter().collect::<Vec<_>>());
 o!("RandomState", std::hash::RandomState::new().hash_one(3)); let mut h = DefaultHasher::new(); (1usize, "é", [3u8, 4]).hash(&mut h); o!("DefaultHasher", h.finish());
 o!("std::env::consts", (std::env::consts::OS, std::env::consts::ARCH, std::env::consts::FAMILY)); o!("cfg!(windows)", (cfg!(windows), cfg!(unix), cfg!(target_family = "wasm"))); o!("MAIN_SEPARATOR", std::path::MAIN_SEPARATOR);
 o!("Path", std::path::Path::new("a").join("b").display().to_string()); o!("largeur", (cfg!(target_pointer_width = "64"), cfg!(target_endian = "little"), cfg!(debug_assertions), usize::MAX, isize::MIN)); o!("args()", std::env::args().count()); o!("thread::current().name()", std::thread::current().name().is_some());
 o!("available_parallelism", std::thread::available_parallelism().is_ok()); o!("variables d'environnement", std::env::var("PATH").is_ok()); o!("fichiers", std::fs::metadata(".").is_ok()); o!("fichier absent", std::fs::File::open("/pas/la/du/tout").is_err());
 o!("tailles", [s::<usize>(), s::<char>(), s::<u128>(), s::<Option<Box<u8>>>(), s::<String>(), s::<Vec<u8>>(), s::<HashMap<u8, u8>>(), s::<Option<u64>>(), s::<(u8, u64, u8)>(), s::<&str>(), s::<std::rc::Rc<u8>>(), s::<BTreeMap<u8, u8>>()]);
 o!("alignements", [a::<u64>(), a::<u128>(), a::<f64>(), a::<usize>(), a::<(u8, u32)>()]); let mut c = vec![]; let mut x: Vec<u16> = Vec::new(); for i in 0..200 { x.push(i); c.push(x.capacity()); } o!("croissance d'un Vec", c);
 let mut t = String::from("é"); t.push_str("abcdefghijklmnop"); o!("croissance d'un texte", t.capacity()); o!("casts", (b(-1i64) as usize, b(3e20f64) as i64, b(-5.5f32) as u8, b(300i32) as u8, b(u64::MAX) as f32, b(1u64 << 40) as usize));
 o!("formats", (1e21f64, 1e-7f64, f64::MIN_POSITIVE, 0.1f32 + 0.2f32, 0.1f64 + 0.2, i128::MIN, f32::MAX)); o!("nom de type", std::any::type_name::<Vec<Option<i64>>>()); o!("lieu", (file!(), line!(), column!()));
 o!("caractères", ("ß".to_uppercase(), "İ".to_lowercase(), 'ŉ'.is_alphabetic(), "ΑΣ".to_lowercase(), "\\u{1F600}".chars().count())); o!("décalages", (b(1u32).wrapping_shl(33), b(1u32).checked_shl(33), b(-7i64) >> 1, b(-7i64) / 2, b(-7i64) % 2));
 o!("erreurs", ("x".parse::<i64>(), "".parse::<f64>(), "300".parse::<u8>(), String::from_utf8(vec![255]).map_err(|e| e.to_string()), "é".get(0..1))); let mut p = vec![(1, 'a'), (0, 'b'), (1, 'c'), (0, 'd')]; p.sort_by_key(|x| x.0); o!("tri stable", p);
 let mut r = vec![5, 1, 4, 1, 5, 9, 2, 6]; r.select_nth_unstable(3); o!("sélection", r[3]); let mut q: Vec<u32> = (0..300).map(|i| i * 7919 % 101).collect(); q.sort_unstable_by_key(|x| x % 10); o!("tri instable", q);
 let mut k: BinaryHeap<(u32, u32)> = (0..40).map(|i| (i * 7 % 5, i)).collect(); k.push((3, 99)); o!("tas", k.into_vec()); o!("débordement", (b(i64::MAX).wrapping_add(1), b(i32::MIN).wrapping_abs(), b(i64::MIN).checked_neg())); o!("allocation refusée", Vec::<u8>::new().try_reserve(usize::MAX).is_err()); v }'''


def test_notice(natif):
    """Tout ce qui diffère de la machine est écrit dans la notice ; et le noyau rend toujours pareil."""
    m = R.compiler(OBSERVATIONS)
    r = m.appeler('voir')
    assert r.erreur is None and r.octets == m.appeler('voir').octets, r
    machine = dict(R.lire(natif(OBSERVATIONS, [('voir', [])])[0])[0])
    differents = {k for k, v in r.valeur if machine[k] != v}
    assert {k for k in differents if k not in NOTICE} == set(), {k: (v, machine[k]) for k, v in r.valeur if k in differents}
    assert {'HashMap', *(('MAIN_SEPARATOR', 'Path') if os.name == 'nt' else ())} <= differents                                 # l'essai voit bien des écarts
    assert not {'total_cmp', "signe d'un NaN", 'min et max', 'NaN'} & differents


ZEROS = ('x.{m}(0.0) x.{m}(-0.0) F::{m}(0.0,x) F::{m}(-0.0,x) x.{m}(1.0) x.{m}(y) (x*2.0).{m}(y+0.0) x.abs().{m}(y) x.{m}(y.abs()) [x,y,x].iter().cloned().fold(0.0,F::{m}) '
         '[x,y].into_iter().reduce(F::{m}).unwrap() [x,y].iter().cloned().fold(F::INFINITY,F::{m})')
NANS = ('x+y x-y x*y x/y x.sqrt() -x x.abs() x.floor() x.trunc() x.clamp(0.0,1.0) (x-x)/y [x,y,x].iter().sum::<F>() x.max(0.0).min(1.0) (x-y).max(0.0) (x*0.0).max(0.0) x.copysign(y) '
        'if(x>y){x}else{y} if(x>y){y}else{x} if(x<y){x}else{y} if(x>=y){x}else{y} if(x>y){x+1.0}else{y*2.0} if(x>y){1.0}else{0.0} if!(x>y){x}else{y}')


@pytest.mark.parametrize('t', ['f64', 'f32'])
def test_zeros_et_nan(natif, t):
    """max et min quand 0.0 rencontre -0.0, et les NaN que rendent les opérations : les bits de la machine, signe compris."""
    e = ZEROS.format(m='max').split() + ZEROS.format(m='min').split() + NANS.split()
    src = 'type F = %s;\n%s\npub fn f(b: &[i64]) -> Vec<Vec<u64>> { let mut r = vec![]; for &x in b { for &y in b { let (x, y) = (F::from_bits(x as _), F::from_bits(y as _)); r.push(vec![%s]) } } r }' % (
        t, '\n'.join('#[inline(never)] fn e%d(x: F, y: F) -> F { let _ = y; %s }' % z for z in enumerate(e)), ', '.join('e%d(x, y).to_bits() as u64' % k for k in range(len(e))))
    bits = [int(np.array(x, 'f8' if t == 'f64' else 'f4').view('i8' if t == 'f64' else 'i4')) for x in (0.0, -0.0, 1.0, -1.0, float('nan'), -float('nan'), float('inf'), -float('inf'))]
    r = R.compiler(src).appeler('f', [bits])
    voulu, _ = R.lire(natif(src, [('f', [bits])])[0])
    assert r.erreur is None and {e[k] for a, b in zip(r.valeur, voulu) for k in range(len(e)) if a[k] != b[k]} == set()


MEMES = 'sqrt() floor() ceil() round() trunc() fract() recip() to_degrees() to_radians() abs() rem_euclid(y) div_euclid(y) mul_add(y,z) max(y) min(y) copysign(y)'.split()
PROCHES = 'sin() cos() tan() asin() acos() atan() sinh() cosh() tanh() asinh() acosh() atanh() exp() exp2() exp_m1() ln() log2() log10() ln_1p() cbrt() powf(y) atan2(y) hypot(y) powi(n)'.split()


BLOCS = '''use std::collections::HashMap;
fn mot(g: u64, i: usize) -> u64 { (g ^ i as u64).wrapping_mul(0x9E3779B97F4A7C15).rotate_left(23) }
pub fn blocs(mut h: u64, tours: usize) -> (usize, usize, u64) {
    let mut hasard = move |n: usize| { h ^= h << 13; h ^= h >> 7; h ^= h << 17; (h >> 11) as usize % n };
    let mut v: Vec<(u64, Vec<u64>)> = (0..9).map(|g| (g, vec![])).collect();
    let (mut petits, mut table) = (vec![], HashMap::new());
    let (mut faux, mut vus, mut somme) = (0, 0, 0u64);
    for t in 0..tours {
        let (g, x) = &mut v[hasard(9)];
        match hasard(10) {
            0 => { *g = t as u64; *x = Vec::with_capacity(hasard(5000)); }
            1 => { let n = hasard(x.len() + 1); x.truncate(n); x.shrink_to_fit(); }
            2 => { petits.push(format!("{t} {}", "é".repeat(hasard(300)))); table.insert(t, x.len()); }
            3 => { petits.retain(|p| p.len() % 3 > 0); table.retain(|k, _| k % 5 > 0); }
            4 => { let y = x.clone(); *x = y; }
            5 => { let _ = x.try_reserve_exact(hasard(9000)); }
            _ => { let long = if hasard(20) == 0 { 90000 } else { 3000 }; let n = x.len() + hasard(long); while x.len() < n { x.push(mot(*g, x.len())); } }
        }
        let i = hasard(9);
        vus += v[i].1.len();
        faux += v[i].1.iter().enumerate().filter(|(j, m)| **m != mot(v[i].0, *j)).count();
        somme = v[i].1.iter().fold(somme, |a, b| a.wrapping_mul(31) ^ b) + petits.iter().map(|p| p.len() as u64).sum::<u64>() + table.values().sum::<usize>() as u64;
    }
    (faux, vus, somme)
}'''


def test_blocs_au_hasard(natif):
    """Des vecteurs qui grandissent, rétrécissent, se libèrent dans le désordre : leur contenu reste juste (la bibliothèque agrandit sur place le dernier bloc)."""
    demandes = [('blocs', [g, 1500]) for g in range(1, 9)]
    m = R.compiler(BLOCS)
    for (nom, args), n in zip(demandes, natif(BLOCS, demandes)):
        r = m.appeler(nom, args, pas=10 ** 11, memoire=1 << 30)
        assert r.erreur is None and r.valeur[0] == 0 and r.valeur[1] > 10 ** 6 and n is not None and r.octets == n, (args, r)


def test_grandir_sur_place():
    pousser = 'pub fn f(n: u64) -> (usize, u64) { let mut v = Vec::new(); for i in 0..n { v.push(i); } (v.len(), v.iter().sum()) }'
    r = appel(pousser, args=(6 * 10 ** 6,), memoire=80 << 20)     # 64 Mo au dernier doublement ; recopié à chaque fois, il en faudrait 128
    assert r.valeur == (6 * 10 ** 6, 3 * 10 ** 6 * (6 * 10 ** 6 - 1)), r
    r = appel('pub fn f() -> (bool, bool, usize, u64) { let mut v = vec![3u8; 1 << 20]; let (a, b) = (v.try_reserve(1 << 40).is_err(), v.try_reserve(200 << 20).is_err()); '
              'for _ in 0..(1 << 20) { v.push(1); } (a, b, v.len(), v.iter().map(|&x| x as u64).sum()) }', memoire=64 << 20)
    assert r.valeur == (True, True, 2 << 20, 4 << 20), r          # une demande refusée ne casse rien
    r = appel('pub fn f(v: Vec<i64>) -> (usize, i64) { let w: Vec<i64> = v.iter().rev().copied().collect(); (w.len(), w[0]) }', args=(np.arange(4 * 10 ** 6),), memoire=80 << 20)
    assert r.valeur == (4 * 10 ** 6, 4 * 10 ** 6 - 1), r          # l'entrée (32 Mo) est rendue avant le calcul, qui en prend 64


def lancer_wat(texte, controler=False):
    """Un module à mémoire 64 bits, écrit à la main, passé par abaisser puis compteur. -> (magasin, exports)."""
    o = compteur.compter(abaisser.abaisser(bytes(wasmtime.wat2wasm(texte)), controler))
    e = wasmtime.Engine()
    s = wasmtime.Store(e)
    i = wasmtime.Instance(s, wasmtime.Module(e, o), []).exports(s)
    i['env_pas'].set_value(s, wasmtime.Val.i64(10 ** 15))
    return s, i


def test_reecriture_multiplier():
    """x * constante, écrit en décalages : toutes les constantes d'un et deux octets, contre Python."""
    g = np.random.default_rng(1)
    for bits in (32, 64):
        fs = ''.join('(func (export "f%d") (param i%d) (result i%d) (i%d.mul (local.get 0) (i%d.const %d)))' % (k, bits, bits, bits, bits, k - 130) for k in range(430))
        s, i = lancer_wat('(module (memory i64 1) %s)' % fs)
        moitie = 1 << bits - 1
        for k in range(430):
            for x in (0, 1, -1, moitie - 1, -moitie, *map(int, g.integers(-moitie, moitie, 6))):
                assert i['f%d' % k](s, x) == (x * (k - 130) + moitie) % (2 * moitie) - moitie, (bits, k - 130, x)
    assert len(abaisser.FOIS) == 15


def test_reecriture_copier():
    """memory.copy fait sur place : toutes les longueurs, tous les recouvrements ; hors de la mémoire, l'arrêt reste un arrêt."""
    g = np.random.default_rng(2)
    for controler in (False, True):
        s, i = lancer_wat('(module (memory (export "memory") i64 1 4) (func (export "f") (param i64 i64 i64) (memory.copy (local.get 0) (local.get 1) (local.get 2))))', controler)
        m, f = i['memory'], i['f']
        for n in [*range(140), 200, 1000]:
            for vers, de in [(1000, 2000), (2000, 1000), (65536 - n, 0), (0, 65536 - n)] + [(1000 + d, 1000) for d in range(-140, 141, 1 if n in (3, 7, 16, 31, 33, 64, 65, 127, 128, 129) else 23)]:
                a = bytearray(g.bytes(65536))
                m.write(s, a, 0)
                f(s, vers, de, n)
                a[vers:vers + n] = a[de:de + n]
                assert m.read(s, 0, 65536) == a, (n, vers, de)
            dehors = [(65537 - n, 0), (0, 65537 - n)] + ([(2 ** 32 + 5, 0), (0, 2 ** 32 + 5), (2 ** 63, 0)] if controler else [])
            for vers, de in dehors if n else ():
                with pytest.raises(wasmtime.Trap):
                    f(s, vers, de, n)
    with pytest.raises(wasmtime.Trap):
        f(s, 0, 100, 2 ** 32 + 4)                                 # controler : une longueur au-delà de 4 Go n'est pas ramenée à 4


def test_reecriture_comparer():
    """memcmp avec une longueur connue, quand seul compte « pareil ou non » : jamais appelée (elle s'arrêterait), la bonne réponse, et lu juste ce qu'il faut."""
    suites = 'i32.eqz', 'i32.const 0 i32.eq', 'i32.const 0 i32.ne', 'if (result i32) i32.const 1 else i32.const 0 end'
    fs = ''.join('(func (export "f%d_%d") (param i64 i64) (result i32) local.get 0 local.get 1 i64.const %d call $memcmp %s)' % (n, q, n, x) for n in range(1, 41) for q, x in enumerate(suites))
    fs += ''.join('(func (export "c%d") (param i64 i64) (result i32) i32.const 7 i32.const 9 local.get 0 local.get 1 i64.const %d call $memcmp select)' % (n, n) for n in range(1, 33))
    fs += ''.join('(func (export "b%d") (param i64 i64) (result i32) block local.get 0 local.get 1 i64.const %d call $memcmp br_if 0 i32.const 9 return end i32.const 7)' % (n, n) for n in range(1, 33))
    fs += ''.join('(func (export "o%d") (param i64 i64) (result i32) local.get 0 local.get 1 i64.const 8 call $memcmp %s)' % x for x in enumerate(('', 'i32.const 0 i32.lt_s', 'i32.const 1 i32.eq', 'i32.const 1 i32.add')))
    s, i = lancer_wat('(module (memory (export "memory") i64 1) (func $memcmp (param i64 i64 i64) (result i32) unreachable) %s)' % fs)
    g = np.random.default_rng(3)
    for n in range(1, 33):
        a = g.bytes(n)
        for k in range(-1, n):
            b = bytearray(a)
            if k >= 0:
                b[k] ^= 1 << int(g.integers(8))
            i['memory'].write(s, a, 65536 - n)
            i['memory'].write(s, b, 100)
            for x, y in ((65536 - n, 100), (100, 65536 - n)):
                differe = k >= 0
                assert [i['f%d_%d' % (n, q)](s, x, y) for q in range(4)] == [not differe, not differe, differe, differe], (n, k)
                assert i['c%d' % n](s, x, y) == i['b%d' % n](s, x, y) == (7 if differe else 9), (n, k)
    for f in ('f33_0', 'o0', 'o1', 'o2', 'o3'):                   # au-delà de 32 octets, ou quand l'ordre compte : la fonction
        with pytest.raises(wasmtime.Trap):
            i[f](s, 0, 100)


def test_reecriture_autres():
    # le produit sur 128 bits, écrit à la place de __multi3
    s, i = lancer_wat('''(module (memory (export "memory") i64 1) (func $__multi3 (param i64 i64 i64 i64 i64) unreachable)
 (func (export "f") (param i64 i64 i64 i64 i64) (call $__multi3 (local.get 0) (local.get 1) (local.get 2) (local.get 3) (local.get 4))))''')
    g = np.random.default_rng(4)
    bouts = [0, 1, 2 ** 64 - 1, 2 ** 63, 2 ** 127, 2 ** 128 - 1, 2 ** 64]
    for a, b in [(x, y) for x in bouts for y in bouts] + [(int.from_bytes(g.bytes(16), 'little') >> int(p), int.from_bytes(g.bytes(16), 'little') >> int(q)) for p, q in g.integers(0, 128, (500, 2))]:
        i['f'](s, 65520, *(int(np.uint64(x).astype('i8')) for x in (a % 2 ** 64, a >> 64, b % 2 ** 64, b >> 64)))
        assert int.from_bytes(i['memory'].read(s, 65520, 65536), 'little') == a * b % 2 ** 128, (a, b)
    # un saut par table : peu de cas, beaucoup de cas, cas qui vont au même endroit, indices hors de la table
    for table in ('0', '0 1', '1 1 0', '2 0 1', '2 2 2 0', '0 1 2 3', '3 0 3 1 3 2', '0 1 2 0 1 2 0 1'):
        vers = table.split()
        s, i = lancer_wat('(module (memory i64 1) (func (export "f") (param i32) (result i32) block block block block local.get 0 br_table %s end i32.const 10 return end i32.const 11 return end i32.const 12 return end i32.const 13))' % table)
        for x in (*range(10), -1, 2 ** 31 - 1, -2 ** 31):
            assert i['f'](s, x) == 10 + int(vers[x] if 0 <= x < len(vers) else vers[-1]), (table, x)
    # une fonction qui ne fait qu'en appeler une autre est sautée ; celle qui s'appelle elle-même, ou qui laisse un argument de côté, reste ce qu'elle est
    s, i = lancer_wat('''(module (memory i64 1) (func $a (param i64 i64) (result i64) (i64.sub (local.get 0) (local.get 1))) (func $v)
 (func $b (param i64 i64) (result i64) local.get 0 local.get 1 call $a return) (func $c (param i64 i64) (result i64) local.get 0 local.get 1 call $b)
 (func $d (param i64 i64) (result i64) local.get 1 local.get 0 call $c) (func $u (param i64) (result i64) (i64.mul (local.get 0) (i64.const 100)))
 (func $e (param i64 i64) (result i64) local.get 0 local.get 1 call $u return) (func $s call $s)
 (func (export "c") (param i64 i64) (result i64) call $v local.get 0 local.get 1 call $c call $v) (func (export "d") (param i64 i64) (result i64) local.get 0 local.get 1 call $d)
 (func (export "e") (param i64 i64) (result i64) local.get 0 local.get 1 call $e) (func (export "s") call $s))''')
    assert [i[f](s, 9, 4) for f in 'cde'] == [5, -5, 400]
    with pytest.raises(wasmtime.Trap):
        i['s'](s)


AU_HASARD = '''use std::collections::*;
struct G(u64);
impl G { fn n(&mut self) -> u64 { self.0 ^= self.0 << 13; self.0 ^= self.0 >> 7; self.0 ^= self.0 << 17; self.0 }
 fn bord(&mut self) -> u64 { let x = self.n(); match x % 6 { 0 => 0, 1 => u64::MAX, 2 => 1 << 63, 3 => x >> 40, 4 => (x >> 60).wrapping_neg(), _ => x } }
 fn mot(&mut self) -> String { let n = self.n() % 41; (0..n).map(|_| ["a", "b", "é", "c"][(self.n() % 10 / 3) as usize]).collect() } }
pub fn larges(g: u64, n: usize) -> Vec<(i128, u128)> { let mut g = G(g); (0..n).map(|_| { let (a, b, c) = (g.bord(), g.bord(), g.bord()); let (x, y) = ((a as u128) << 64 | b as u128, (b as u128) << (c % 64) | c as u128);
 ((a as i64 as i128) * (b as i64 as i128) ^ (x as i128).wrapping_mul(y as i128) >> (c % 128), (a as u128 * b as u128) % (c.max(1) as u128) ^ x.wrapping_mul(y) ^ y / (x | 1)) }).collect() }
pub fn controles(g: u64, n: usize) -> Vec<(Option<i64>, Option<u64>, i64, (u64, bool))> { let mut g = G(g); (0..n).map(|_| { let (a, b) = (g.bord(), g.bord());
 ((a as i64).checked_mul(b as i64), a.checked_mul(b >> 32), (a as i64).saturating_mul(b as i64), a.overflowing_mul(b)) }).collect() }
pub fn arbres(g: u64, n: usize) -> (Vec<((i64, i64), usize)>, Vec<(u32, u32)>, Vec<(String, usize)>, i64) { let mut g = G(g); let (mut a, mut b, mut c, mut s) = (BTreeMap::new(), BTreeSet::new(), BTreeMap::new(), 0);
 for i in 0..n { let k = ((g.bord() as i64) >> (g.n() % 64), (g.bord() as i64) >> (g.n() % 64)); a.insert(k, i); let q = ((g.n() % 9) as u32, (g.n() % 90) as u32); if !b.insert(q) { b.remove(&q); } *c.entry(g.mot()).or_insert(0) += i;
  if i % 3 == 0 { a.pop_first(); } if let Some((x, _)) = a.range((k.0, i64::MIN)..).nth(2) { s ^= x.1; } if let Some(x) = a.remove(&(k.1, k.0)) { s += x as i64; } s ^= a.contains_key(&(k.0, k.1.wrapping_add(1))) as i64; }
 (a.into_iter().collect(), b.into_iter().collect(), c.into_iter().collect(), s) }
pub fn tables(g: u64, n: usize) -> (Vec<(u64, usize)>, Vec<String>, u64) { let mut g = G(g); let (mut a, mut b, mut s) = (HashMap::new(), HashSet::new(), 0u64);
 for i in 0..n { let k = g.bord() >> (g.n() % 64); a.insert(k, i); if g.n() % 3 == 0 { a.remove(&(k ^ (g.n() & 1))); } b.insert(g.mot()); if i % 1000 == 999 { a.retain(|k, _| k % 5 != 0); a.shrink_to_fit(); }
  s = s.wrapping_add(a.get(&(g.n() % 50)).map_or(7, |x| *x as u64)); if g.n() % 4000 == 0 { a.clear(); } }
 let mut l: Vec<_> = a.iter().map(|(k, v)| (*k, *v)).collect(); assert_eq!(l.len(), a.len()); l.sort(); let mut m: Vec<_> = b.drain().collect(); m.sort(); (l, m, s) }
pub fn textes(g: u64, n: usize) -> (Vec<String>, i64, Vec<u8>) { let mut g = G(g); let mut l: Vec<String> = (0..n).map(|_| g.mot()).collect(); let mut s = 0;
 for w in l.windows(2) { s = s * 3 % 1000003 + (w[0] == w[1]) as i64 + 2 * (w[0] < w[1]) as i64 + w[0].starts_with("ab") as i64 + w[1].ends_with("c") as i64 + match w[0].as_str() { "" => 5, "a" => 6, "ab" => 7, "abc" => 8, "aéc" => 9, _ => 0 }; }
 let mut o = l.concat().into_bytes(); for _ in 0..n { let (i, j, k) = ((g.n() % 3000) as usize, (g.n() % 3000) as usize, (g.n() % 200) as usize); if i.max(j) + k <= o.len() { o.copy_within(i..i + k, j); } }
 l.sort(); (l, s, o) }
pub fn sortes(g: u64, n: usize) -> Vec<i64> { let mut g = G(g); (0..n).map(|_| { let x = g.bord() as i64; let y = x as i32;
 let a = match x & 3 { 0 => x.wrapping_mul(10), 1 => x.wrapping_mul(31), 2 => x.wrapping_mul(-56), _ => x.wrapping_mul(63) }; let b = match y { 0 => 1, 1 => y.wrapping_mul(7), i32::MIN => 5, _ => y.wrapping_mul(24) };
 let c = match (g.n() % 5) as u8 { 0 => 'a', 2 => 'b', _ => 'c' } as i64; a ^ b as i64 ^ c.wrapping_mul(x.wrapping_mul(100)) }).collect() }
'''


DIVISER = '''pub struct G(u64);
impl G { fn n(&mut self) -> u64 { self.0 ^= self.0 << 13; self.0 ^= self.0 >> 7; self.0 ^= self.0 << 17; self.0.wrapping_mul(0x2545F4914F6CDD1D) }
 fn m(&mut self) -> u64 { let r = self.n(); let k = (r >> 8) as u32 % 64; match r % 9 { 0 => 0, 1 => u64::MAX, 2 => 1 << k, 3 => (1u64 << k).wrapping_sub(1), 4 => u64::MAX << k, 5 => (1u64 << k).wrapping_add(self.n() % 3), 6 => self.n() >> k, 7 => u64::MAX - (self.n() >> k), _ => self.n() } }
 fn g(&mut self) -> u128 { let (a, b) = (self.m(), self.m()); match self.n() % 5 { 0 => a as u128, 1 => (a >> 32) as u128, 2 => a as u128 * b as u128, 3 => (a as u128 * b as u128).wrapping_sub(1), _ => (a as u128) << 64 | b as u128 } } }
fn mele(h: u64, x: u128) -> u64 { (h.rotate_left(5) ^ x as u64).wrapping_mul(0x9E3779B97F4A7C15).rotate_left(23) ^ (x >> 64) as u64 }
pub fn div(g: u64, n: u64) -> (u64, u64, u64) { let mut g = G(g); let (mut h, mut faux, mut faits) = (0, 0, 0);
 for _ in 0..n { let (a, b) = (g.g(), g.g()); if b == 0 { continue; } faits += 1; let (q, r) = (a / b, a % b);
  if r >= b || q.checked_mul(b).and_then(|x| x.checked_add(r)) != Some(a) { faux += 1; }
  h = mele(mele(h, q), r); let (c, d) = (a as i128, b as i128); if let (Some(q), Some(r)) = (c.checked_div(d), c.checked_rem(d)) { h = mele(mele(h, q as u128), r as u128); if q.wrapping_mul(d).wrapping_add(r) != c { faux += 1; } }
  h = mele(h, c.wrapping_div_euclid(if d == 0 { 1 } else { d }) as u128); } (h, faux, faits) }
pub fn reels(g: u64, n: u64) -> (u64, u64, u64) { let mut g = G(g); let (mut h, mut faux, mut faits) = (0, 0, 0);
 for i in 0..n { let bits = if i % 4 == 0 { g.n() } else { (g.n() & 1) << 63 | (1015 + g.n() % 145) << 52 | g.m() >> 12 }; let x = f64::from_bits(bits); faits += 1;
  let (a, b) = (x as i128, x as u128); h = mele(mele(h, a as u128), b); if x.abs() < 1e18 && a != x as i64 as i128 { faux += 1; } if x >= 0.0 && x < 1e19 && b != x as u64 as u128 { faux += 1; } if x.abs() > 1e20 && x.abs() < 1e38 && a as f64 != x { faux += 1; }
  let y = f32::from_bits(bits as u32); h = mele(mele(h, y as i128 as u128), y as u128); } (h, faux, faits) }'''


def test_diviser_sur_128_bits(natif):
    """Division, reste, et nombre à virgule vers 128 bits : la bibliothèque les fait à sa façon (faire_bibliotheque.py). Contre la machine, et contre eux-mêmes (q * d + r)."""
    demandes = [(nom, [g * 0x9E3779B97F4A7C15 % 2 ** 63 | 1, 100000]) for nom in ('div', 'reels') for g in (1, 2, 3)]
    m = R.compiler(DIVISER)
    for (nom, args), voulu in zip(demandes, natif(DIVISER, demandes)):
        r = m.appeler(nom, args)
        assert r.erreur is None and r.octets == voulu and r.valeur[1] == 0, (nom, args, r.erreur, r.valeur)


BORDS = DIVISER.split('fn mele')[0].replace('pub struct', 'struct') + '''
pub fn reels(g: u64, n: usize) -> Vec<(u64, u32, u64, u32)> { let mut g = G(g); (0..n).map(|_| { let x = g.m(); ((x as f64).to_bits(), (x as f32).to_bits(), (x as i64 as f64).to_bits(), (x as i64 as f32).to_bits()) }).collect() }
pub fn meme_diviseur(g: u64, n: usize) -> Vec<(u128, u128, i128, i128)> { let mut g = G(g); let mut ds = [3u64; 5];                // 8 inverses gardés : cinq diviseurs qui reviennent, et parfois un neuf
 (0..n).map(|_| { let q = (g.n() >> 9) as usize % 5; if g.n() % 7 == 0 { let b = g.m(); ds[q] = if g.n() % 4 == 0 { b | 1 << 63 } else { b }.max(1); }
  let d = ds[q] as u128; let a = match g.n() % 6 { 0 => d * g.m() as u128, 1 => (d * g.m() as u128).wrapping_sub(1), 2 => (d - 1) << 64 | g.m() as u128, 3 => (d - 1) << 64 | u64::MAX as u128, 4 => d * g.m() as u128 + (d - 1), _ => g.g() };
  let e = if g.n() & 1 == 0 { d as i128 } else { -(d as i128) }; (a / d, a % d, (a as i128).wrapping_div(e), (a as i128).wrapping_rem(e)) }).collect() }
pub fn pas_ecrit(k: i64, n: i64, j: i32, m: u32) -> (i64, i64, i32, u32, u64) { (k + (k < n) as i64, k + (n < k) as i64, j + (j < m as i32) as i32, m + (m < j as u32) as u32, (k as u64) + ((k as u64) < n as u64) as u64) }''' + ''.join('''
pub fn t_TT(a: TT, b: TT) -> (u64, Vec<TT>, i64) { let (mut n, mut s) = (0u64, 0i64); for k in a..=b { n += 1; s = s.wrapping_mul(31) ^ k as i64; if n > 5000 { break; } }
 let mut l = vec![]; for k in (a..=b).rev() { l.push(k); if l.len() == 3 { break; } } for (i, k) in (a..=b).enumerate().step_by(7).take(4) { l.push(k); s += i as i64; }
 let (mut i, mut t) = (a, 0u64); while i <= b && t < 5000 { t += 1; if i == b { break; } i += (i < b) as TT; } (n * 10000 + t, l, s) }'''.replace('TT', t) for t in ('i32', 'u32', 'i64', 'u64', 'usize', 'u8'))


def test_gestes_reecrits(natif):
    """Ce que le noyau écrit autrement que LLVM, pour la vitesse : entier sans signe vers nombre à virgule, le pas d'une boucle « a..=b », la division par un diviseur déjà vu."""
    demandes = [(nom, [g * 0x9E3779B97F4A7C15 % 2 ** 63 | 1, 20000]) for nom in ('reels', 'meme_diviseur') for g in (1, 2, 3)]
    for nom, bas, haut in ('t_i32', -2 ** 31, 2 ** 31 - 1), ('t_u32', 0, 2 ** 32 - 1), ('t_i64', -2 ** 63, 2 ** 63 - 1), ('t_u64', 0, 2 ** 64 - 1), ('t_usize', 0, 2 ** 64 - 1), ('t_u8', 0, 255):
        milieu = (bas + haut + 1) // 2
        demandes += [(nom, list(x)) for x in ((bas, bas), (haut, haut), (haut - 3, haut), (bas, bas + 9), (haut, bas), (milieu - 2, milieu + 2), (milieu, milieu - 1), (bas, haut), (5, 100))]
    demandes += [('pas_ecrit', [k, n, j, m]) for k in (-2 ** 63, -1, 0, 5, 2 ** 63 - 2) for n in (-2 ** 63, -1, 0, 6, 2 ** 63 - 1) for j, m in ((-5, 7), (3, 3), (2 ** 31 - 2, 2 ** 31 - 1))]
    m = R.compiler(BORDS)
    for (nom, args), voulu in zip(demandes, natif(BORDS, demandes)):
        r = m.appeler(nom, args)
        assert r.erreur is None and voulu is not None and r.octets == voulu, (nom, args, r.erreur)


def test_table_rangee_sur_place():
    """Une table de hachage où l'on ajoute et retire sans la faire grandir se range sur place ; contre un arbre trié, qui ne passe pas par là."""
    m = R.compiler('''use std::collections::{BTreeMap, HashMap};
pub fn glisse(n: u64, large: usize) -> (u64, usize) { let (mut x, mut faux) = (88172645463325252u64, 0); let (mut h, mut b) = (HashMap::new(), BTreeMap::new());
 for i in 0..n { x ^= x << 13; x ^= x >> 7; x ^= x << 17; let k = (i + x % 7).wrapping_mul(0x9E3779B97F4A7C15) >> (x % 3); h.insert(k, i); b.insert(k, i);
  while b.len() > large - (x >> 40) as usize % large { let k = if x & 1 == 0 { *b.keys().next().unwrap() } else { *b.keys().next_back().unwrap() }; faux += (h.remove(&k) != b.remove(&k)) as u64; }
  faux += (h.len() != b.len() || h.get(&k) != b.get(&k) || h.contains_key(&(k ^ 1)) != b.contains_key(&(k ^ 1))) as u64;
  if i % 997 == 0 { let mut l: Vec<_> = h.iter().map(|(k, v)| (*k, *v)).collect(); l.sort(); faux += !l.iter().map(|x| (&x.0, &x.1)).eq(b.iter()) as u64; } }
 (faux, h.capacity()) }''')
    for large, place in ((3, 7), (27, 56), (100, 224), (700, 1792)):
        r = m.appeler('glisse', [20000, large], pas=10 ** 9)
        assert r.erreur is None and r.valeur[0] == 0 and r.valeur[1] <= place, (large, r.erreur, r.valeur)


@pytest.mark.parametrize('nom, n', [('larges', 3000), ('controles', 3000), ('arbres', 4000), ('tables', 20000), ('textes', 3000), ('sortes', 5000)])
def test_au_hasard(natif, nom, n):
    """Produits de 128 bits, arbres et tables de hachage, textes comparés et copiés, petits « match » : les mêmes octets que la machine."""
    demandes = [(nom, [g * 0x9E3779B97F4A7C15 % 2 ** 64, n]) for g in range(1, 6)]
    m = R.compiler(AU_HASARD)
    for (_, args), voulu in zip(demandes, natif(AU_HASARD, demandes)):
        r = m.appeler(nom, args, pas=10 ** 11, memoire=1 << 30)
        assert r.erreur is None and voulu is not None and r.octets == voulu, (args, r.erreur)


@pytest.mark.parametrize('sorte', ['f64', 'f32'])
def test_fonctions_mathematiques(natif, sorte):
    """La règle écrite : mêmes bits que la machine pour l'arithmétique, les arrondis et la racine ; à 3 unités du dernier chiffre près,
    et jamais un zéro, un infini ou un signe à la place d'un autre, pour les fonctions transcendantes."""
    noms = [n for n in MEMES + PROCHES if n != 'powi(n)' or os.name == 'nt']        # ailleurs, la machine multiplie de proche en proche : 1e16.powi(-20) y rend 0, pour 1e-320
    src = '''fn t(k: u64) -> f64 { let mut z = k.wrapping_mul(0x9E3779B97F4A7C15); z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9); z ^= z >> 27; let u = (z >> 11) as f64 / 9007199254740992.0;
 match k %% 4 { 0 => u, 1 => u * 20.0 - 10.0, 2 => u * 1400.0 - 700.0, _ => Some(f64::from_bits(z)).filter(|x| !x.is_nan()).unwrap_or(1.0) } }
pub fn calcul(m: u64) -> Vec<Vec<f64>> { let v = |f: &dyn Fn(F, F, F, i32) -> F| (0..m).map(|k| { let r = f(t(k) as F, t(k * 7 + 1) as F, t(k * 11 + 2) as F, (k %% 41) as i32 - 20); if r.is_nan() { 77.0 } else { r as f64 } }).collect::<Vec<f64>>();
 vec![%s] }
type F = %s;''' % (', '.join('v(&|x, y, z, n| x.%s)' % f for f in noms), sorte)
    r = R.compiler(src).appeler('calcul', [20000], memoire=1 << 30, pas=10 ** 11)
    assert r.erreur is None
    voulu, _ = R.lire(natif(src, [('calcul', [20000])])[0])
    bits = np.dtype('f4' if sorte == 'f32' else 'f8')
    for nom, a, b in zip(noms, r.valeur, voulu):
        a, b = np.array(a), np.array(b)
        x, y = (np.abs(v.astype(bits)).view('i4' if sorte == 'f32' else 'i8').astype('i8') for v in (a, b))
        assert np.array_equal(np.signbit(a), np.signbit(b)), nom
        ecart = int(np.abs(x - y).max())
        assert ecart == 0 if nom in MEMES else ecart <= 3, (nom, ecart)
        assert ecart == 0 or nom.split('(')[0] in NOTICE.split(), 'écart absent de la notice : ' + nom
        nature = (a == 0) != (b == 0)
        assert not nature.any() or sorte == 'f32' and np.maximum(np.abs(a), np.abs(b))[nature].max() < 1.5e-45, nom      # f32 : Windows arrondit à 0 le plus petit nombre
        assert np.array_equal(np.isinf(a), np.isinf(b)), nom


def ecarts(rendus, vrais, bits):
    """-> (part qui n'est pas le nombre le plus proche du vrai, plus grand écart en unités du dernier chiffre)."""
    a, b = (np.array(v, bits) for v in (rendus, [float(v) for v in vrais]))
    assert np.array_equal(np.signbit(a), np.signbit(b))
    return (a != b).mean(), (np.abs(a.astype('f8') - b.astype('f8')) / np.spacing(np.abs(b))).max()


def test_exp_ln_powf():
    """Nos propres exp, ln, log2, log10 et powf (fonctions.rs) : le nombre le plus proche du vrai 99 fois sur 100, et jamais à plus d'une unité du dernier chiffre, même avec un exposant énorme."""
    m = R.compiler('''pub fn exp(x: &[f64]) -> Vec<f64> { x.iter().map(|x| x.exp()).collect() }  pub fn ln(x: &[f64]) -> Vec<f64> { x.iter().map(|x| x.ln()).collect() }
pub fn log2(x: &[f64]) -> Vec<f64> { x.iter().map(|x| x.log2()).collect() }  pub fn log10(x: &[f64]) -> Vec<f64> { x.iter().map(|x| x.log10()).collect() }
pub fn powf(x: &[f64], y: &[f64]) -> Vec<f64> { x.iter().zip(y).map(|(x, y)| x.powf(*y)).collect() }  pub fn powi(x: &[f64], n: &[i32]) -> Vec<f64> { x.iter().zip(n).map(|(x, n)| x.powi(*n)).collect() }
pub fn expf(x: &[f32]) -> Vec<f32> { x.iter().map(|x| x.exp()).collect() }  pub fn lnf(x: &[f32]) -> Vec<f32> { x.iter().map(|x| x.ln()).collect() }  pub fn tanf(x: &[f32]) -> Vec<f32> { x.iter().map(|x| x.tan()).collect() }
pub fn powff(x: &[f32], y: &[f32]) -> Vec<f32> { x.iter().zip(y).map(|(x, y)| x.powf(*y)).collect() }
pub fn exacts() -> (Vec<f64>, Vec<f64>) { ((-1074..1024).map(|k| (k as f64).exp2().log2()).collect(), (-323..309).map(|k| format!("1e{k}").parse::<f64>().unwrap().log10()).collect()) }''')
    g, n, D = random.Random(13), 3000, decimal.Decimal
    tire = lambda f, t='f8': [float(np.array(f(), t)) for _ in range(n)]
    pres = lambda: 1 + g.choice((-1, 1)) * g.uniform(1, 2) / 2 ** g.randint(5, 45)
    with decimal.localcontext() as c:
        c.prec, c.Emin, c.Emax = 50, -9999, 9999
        l2, l10 = D(2).ln(), D(10).ln()
        vrai = {'exp': D.exp, 'ln': D.ln, 'log2': lambda x: x.ln() / l2, 'log10': lambda x: x.ln() / l10, 'powf': lambda x, y: x ** y, 'tanf': lambda x: math.tan(x)}
        vrai.update(expf=D.exp, lnf=D.ln, powff=vrai['powf'], powi=vrai['powf'])
        cas = [('exp', tire(lambda: g.uniform(-1, 1))), ('exp', tire(lambda: g.uniform(-708, 709))), ('powi', tire(lambda: g.uniform(-3, 3)), [g.randint(-30, 30) for _ in range(n)])]
        cas += [(f, tire(t)) for f in ('ln', 'log2', 'log10') for t in (lambda: g.uniform(0, 100), lambda: g.uniform(.5, 2), pres, lambda: g.uniform(1, 2) * 2.0 ** g.randint(-1070, 1022))]
        x = tire(pres)
        cas += [('powf', tire(lambda: g.uniform(0, 100)), tire(lambda: g.uniform(-5, 5))), ('powf', x, [g.uniform(-700, 700) / (v - 1) for v in x])]
        x = tire(lambda: g.uniform(.01, .9))                                                   # un résultat plus petit que le plus petit nombre normal
        cas += [('powf', x, [g.uniform(-1074, -1022) / math.log2(v) for v in x]), ('powf', x, [g.uniform(-1024, -1022) / math.log2(v) for v in x])]
        cas += [('powf', tire(lambda: g.uniform(0, 2.2e-308)), tire(lambda: g.uniform(-.99, .99)))]        # x lui-même sous le plus petit nombre normal
        cas += [('expf', tire(lambda: g.uniform(-80, 80), 'f4')), ('lnf', tire(lambda: g.uniform(0, 100), 'f4')), ('tanf', tire(lambda: g.uniform(-30, 30), 'f4'))]
        cas += [('powff', tire(lambda: g.uniform(0, 50), 'f4'), tire(lambda: g.uniform(-4, 4), 'f4'))]
        for q, (f, *args) in enumerate(cas):
            r = m.appeler(f, args, memoire=1 << 30)
            assert r.erreur is None, r.erreur
            part, pire = ecarts(r.valeur, [vrai[f](*(v if f == 'tanf' else D(v) for v in a)) for a in zip(*args)], 'f4' if f.endswith('ff') or f in ('expf', 'lnf', 'tanf') else 'f8')
            assert part < .01 and pire <= 1, (q, f, part, pire)
    a, b = m.appeler('exacts').valeur
    assert a == list(range(-1074, 1024)) and b[15:] == list(range(-308, 309))                  # une puissance exacte rend son exposant, sans reste


def test_nan_des_fonctions(natif):
    """Un NaN reçu par exp, ln, log2, log10 (f64), et par presque toutes les fonctions f32, ressort avec les bits que rend Windows : les siens, rendu silencieux ; de deux, le premier."""
    src = '\n'.join('pub fn %s_%s(x: Vec<u64>) -> Vec<u64> { x.iter().map(|&x| std::hint::black_box(%s::from_bits(x as _)).%s().to_bits() as u64).collect() }' % (f, t, t, f)
                    for t, l in (('f64', 'exp ln log2 log10 tan asin acos'), ('f32', 'exp ln log2 log10 tan asin acos atan sinh cosh tanh')) for f in l.split())
    src += '\npub fn hypot_f32(x: Vec<u64>) -> Vec<u64> { x.iter().flat_map(|&a| x.iter().map(move |&b| std::hint::black_box(f32::from_bits(a as u32)).hypot(std::hint::black_box(f32::from_bits(b as u32))).to_bits() as u64)).collect() }'
    v = {'f64': [0x7ff8 << 48, 0xfff8 << 48, (0x7ff8 << 48) + 5, (0x7ff0 << 48) + 1, (0xfff0 << 48) + 77, 0], 'f32': [0x7fc00000, 0xffc00000, 0x7fc00005, 0x7f800001, 0xff80004d, 0x3f800000]}
    m = R.compiler(src)
    demandes = [(f, [v[f[-3:]]]) for f in m.fonctions]
    for f, (x,) in demandes:                                     # la règle, sur toute machine
        r, rang = m.appeler(f, [x]).valeur, {'f64': 52, 'f32': 23}[f[-3:]]
        nan = lambda b: (b & (1 << (63 if rang == 52 else 31)) - 1) > ((1 << (11 if rang == 52 else 8)) - 1) << rang
        entrees = [a if nan(a) else b for a in x for b in x] if f == 'hypot_f32' else x
        assert len(r) == len(entrees) and [(hex(a), hex(b)) for a, b in zip(entrees, r) if nan(b) != nan(a) or nan(a) and b != a | 1 << rang - 1] == [], f
    differents = [(f, hex(e), hex(a), hex(b)) for (f, (x,)), voulu in zip(demandes, natif(src, demandes))      # et la machine elle-même
                  for e, a, b in zip([a for a in x for _ in x] if f == 'hypot_f32' else x, m.appeler(f, [x]).valeur, R.lire(voulu)[0], strict=True) if a != b]
    # 1,0 n'est pas un NaN : la bibliothèque C de Linux y rend pour cosh en f32 le nombre d'à côté (…aa), le noyau et Windows le plus proche (…ab)
    assert [d for d in differents if os.name == 'nt' or d[:2] != ('cosh_f32', hex(0x3f800000))] == []


def test_puissances_simples():
    """Un exposant connu seulement à l'exécution : 2, 1, -1 et 0,5 rendent x * x, x, 1 / x et la racine ; un nombre court à une puissance entière ou demi-entière, le nombre juste,
    même quand il tombe au milieu de deux autres (113917385², 17^13, 9^1,5)."""
    m = R.compiler('''use std::hint::black_box as b;
fn x(k: u64) -> f64 { let mut z = k.wrapping_mul(0x9E3779B97F4A7C15); z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9); f64::from_bits((z ^ (z >> 27)) >> 12 | (723 + k % 600) << 52) }
pub fn simples(debut: f64, n: u64) -> Vec<u32> { let mut r = vec![0; 6]; for k in 0..n { let v = if debut > 0.0 { debut + k as f64 } else { x(k) };
 for (q, (a, b)) in [(v.powf(b(2.0)), v * v), (v.powf(b(0.5)), v.sqrt()), (v.powf(b(-1.0)), 1.0 / v), (v.powf(b(1.0)), v), ((-v).powi(b(2)), v * v), ((-v).powi(b(-1)), -1.0 / v)].into_iter().enumerate() { r[q] += (a.to_bits() != b.to_bits()) as u32; } } r }
pub fn powf(x: &[f64], y: &[f64]) -> Vec<f64> { x.iter().zip(y).map(|(x, y)| x.powf(*y)).collect() }  pub fn powi(x: &[f64], n: &[i32]) -> Vec<f64> { x.iter().zip(n).map(|(x, n)| x.powi(*n)).collect() }''')
    for debut in (0.0, 1.0, 94906267.0):
        assert m.appeler('simples', [debut, 50000]).valeur == [0] * 6, debut
    g = random.Random(17)
    cas = [(17, 13), (3, 34), (-3, 33), (113917385, 2), (7, 19), (-5, 23)] + [(g.randrange(94906267, 134217727, 2), 2) for _ in range(2000)] + [(-g.randrange(208065, 262143, 2), 3) for _ in range(2000)]
    cas += [(int(2 ** (g.uniform(50, 60) / n)), n) for n in (g.randint(3, 30) for _ in range(4000))]
    for f in ('powi', 'powf'):
        r = m.appeler(f, [[float(x) for x, _ in cas], [n if f == 'powi' else float(n) for _, n in cas]]).valeur
        assert [c for c, v in zip(cas, r) if v != float(c[0] ** c[1])] == []
        r = m.appeler(f, [[x / 1024 for x, _ in cas], [n if f == 'powi' else float(n) for _, n in cas]]).valeur
        assert [c for c, v in zip(cas, r) if v != math.ldexp(float(c[0] ** c[1]), -10 * c[1])] == []
    carres = [(9, 3), (g.randrange(3, 99), 9)] + [(g.randrange(3, int(2 ** (60 / n))), n) for n in (g.choice((3, 5, 7)) for _ in range(4000))]
    r = m.appeler('powf', [[float(x * x) for x, _ in carres], [n / 2 for _, n in carres]]).valeur
    assert [c for c, v in zip(carres, r) if v != float(c[0] ** c[1])] == []


@pytest.mark.filterwarnings('ignore:invalid value')                                             # un NaN signalant passé de f8 à f4
def test_f32():
    """Les fonctions f32 (fonctions.rs) : calculées en f64, arrondies une fois ; la réponse de la version f64 du même nombre, et le vrai à 0,5 unité près."""
    un, deux = 'exp ln log2 log10 tan asin acos atan sinh cosh tanh'.split(), 'powf atan2 hypot'.split()
    m = R.compiler('\n'.join(['fn b(x: f32) -> u32 { if x.is_nan() { 1 } else { x.to_bits() } }'] + ['pub fn %s(x: &[f32]) -> Vec<usize> { (0..x.len()).filter(|&i| b(x[i].%s()) != b((x[i] as f64).%s() as f32)).collect() }' % (f, f, f) for f in un] + [
        'pub fn %s(x: &[f32], y: &[f32]) -> Vec<usize> { (0..x.len()).filter(|&i| b(x[i].%s(y[i])) != b((x[i] as f64).%s(y[i] as f64) as f32)).collect() }' % (f, f, f) for f in deux] + [
        'pub fn powi(x: &[f32], y: &[f32]) -> Vec<usize> { (0..x.len()).filter(|&i| b(x[i].powi(y[i] as i32)) != b((x[i] as f64).powi(y[i] as i32) as f32)).collect() }']))
    g, n = np.random.default_rng(15), 200000
    tous = lambda: g.integers(0, 2 ** 32, n, 'u4').view('f4')
    rares = np.array([0, -0.0, np.inf, -np.inf, np.nan, 1, -1, 1e-45, -1e-45, 1e-40, 3.4028235e38, -3.4028235e38, .5, 2, 3, -3, -2, 1.5, -.5, 65, 105, -105, 16777216, 1e10], 'f4')
    x = np.concatenate([tous(), g.uniform(-1, 1, n), g.uniform(-100, 100, n), rares]).astype('f4').tolist()
    for f in un:
        r = m.appeler(f, [x], memoire=1 << 30)
        assert r.erreur is None and len(r.valeur) <= 1, (f, [x[i] for i in r.valeur or ()][:5], r.erreur)
    bord = g.uniform(1.01, 50, n)                                                             # un résultat près du plus grand f32, ou sous la normale
    y = np.concatenate([tous(), g.uniform(-10, 10, n), g.integers(-20, 20, n), np.where(g.random(n) < .5, 88.7, -95) * g.uniform(.95, 1.05, n) / np.log(bord), np.tile(rares, len(rares))]).astype('f4')
    x = np.concatenate([tous(), g.uniform(0, 100, n), g.integers(-1000, 1000, n), bord, np.repeat(rares, len(rares))]).astype('f4')
    for f in deux + ['powi']:
        r = m.appeler(f, [x.tolist(), y.tolist()], memoire=1 << 30)
        assert r.erreur is None and len(r.valeur) <= 1, (f, [(x[i], y[i]) for i in r.valeur or ()][:5], r.erreur)


def test_pas_des_puissances():
    """Le prix d'un appel, en pas : un exposant grand, nul, ou une base de 1, de 2 ou de 10 ne coûtent pas plus que dans la bibliothèque d'origine (entre parenthèses, son prix)."""
    m = R.compiler('''pub fn powi(x: f64, n: i32, m: u32) -> f64 { let mut s = 0.0; for _ in 0..m { s += std::hint::black_box(x).powi(std::hint::black_box(n)); } s }
pub fn powf(x: f64, y: f64, m: u32) -> f64 { let mut s = 0.0; for _ in 0..m { s += std::hint::black_box(x).powf(std::hint::black_box(y)); } s }
pub fn powff(x: f32, y: f32, m: u32) -> f32 { let mut s = 0.0; for _ in 0..m { s += std::hint::black_box(x).powf(std::hint::black_box(y)); } s }''')
    trop = []
    for f, x, y, origine in (('powi', 2.0, 64, 638), ('powi', 3.0, 40, 638), ('powi', 10.0, 30, 638), ('powi', -1.0, 1001, 230), ('powi', 1.7, 0, 87), ('powf', 4.0, 63.5, 691), ('powf', 1.0, 64.0, 83),
                             ('powf', 10.0, 64.0, 691), ('powf', 1.7, 2.0, 127), ('powf', 1.7, -1.0, 119), ('powff', 1.0, 64.0, 80), ('powff', 3.0, 60.0, 529), ('powff', -1.5, 2.0, 115)):
        a, b = (m.appeler(f, [x, y, k]).pas for k in (1000, 2000))
        if (b - a) / 1000 > origine + 25:                                                      # 25 : la boucle et les black_box
            trop.append((f, x, y, (b - a) / 1000, origine))
    assert trop == []


def test_constantes():
    """Une fonction d'un nombre écrit dans la source rend ce qu'elle rend du même nombre reçu en argument : le compilateur ne l'a pas calculée avec la bibliothèque mathématique de sa machine,
    qui n'est pas la même sous Linux. (Aussi quand il découvre la constante lui-même, en déroulant une boucle.)"""
    g, n = random.Random(15), 60
    unes = [x for x in MEMES + PROCHES if x.endswith('()')] + ['log(3.0)', 'powi(7)', 'powi(-3)', 'powf(1.7)', 'atan2(0.3)', 'hypot(0.3)', 'sin_cos().1']
    v = [g.uniform(.01, 9) for _ in range(n)]
    ecrits = ', '.join('%rf64' % x for x in v)
    src = 'use std::hint::black_box as b;\n' + '\n'.join('''pub fn c%d() -> Vec<u64> { let v = [%s]; let mut r = vec![%s]; for i in 0..4 { r.push((i as f64 * 0.7 + 0.1).%s.to_bits()); } r.push(v[7].%s.to_bits()); r }
pub fn e%d(v: &[f64]) -> Vec<u64> { let mut r: Vec<u64> = v.iter().map(|x| x.%s.to_bits()).collect(); for i in 0..4 { r.push((b(i) as f64 * 0.7 + 0.1).%s.to_bits()); } r.push(b(v[7]).%s.to_bits()); r }
pub fn p%d() -> Vec<u32> { vec![%s] }  pub fn q%d(v: &[f64]) -> Vec<u32> { v.iter().map(|x| (*x as f32).%s.to_bits()).collect() }''' % (
        k, ecrits, ', '.join('%rf64.%s.to_bits()' % (x, f) for x in v), f, f, k, f, f, f, k, ', '.join('(%rf64 as f32).%s.to_bits()' % (x, f) for x in v), k, f) for k, f in enumerate(unes))
    m = R.compiler(src)
    differents = [f for k, f in enumerate(unes) for a, b in (('c', 'e'), ('p', 'q')) if m.appeler('%s%d' % (a, k)).valeur != m.appeler('%s%d' % (b, k), [v]).valeur]
    assert differents == []


def test_exposants_ecrits_en_dur(natif):
    """powi(3), powf(0.5), 2.0.powf(x)… : le compilateur en fait des produits, une racine, exp2 ; les mêmes nombres que la machine, valeurs spéciales comprises."""
    puis = ['powi(%d)' % n for n in (0, 1, 2, 3, 5, 8, 31, -1, -2, -7, 2147483647, -2147483648)] + ['powf(%s)' % y for y in ('0.0', '1.0', '2.0', '-1.0', '0.5')]
    src = '''fn n(x: f64) -> u64 { if x.is_nan() { 1 } else { x.to_bits() } }  fn n4(x: f32) -> u64 { if x.is_nan() { 1 } else { x.to_bits() as u64 } }
pub fn f(v: &[f64]) -> Vec<Vec<u64>> { v.iter().map(|&x| vec![%s]).collect() }  pub fn f4(v: &[f64]) -> Vec<Vec<u64>> { v.iter().map(|&x| { let x = x as f32; vec![%s] }).collect() }
pub fn deux(v: &[f64]) -> Vec<f64> { v.iter().map(|x| 2f64.powf(*x)).collect() }''' % (', '.join('n(x.%s)' % p for p in puis), ', '.join('n4(x.%s)' % p for p in puis))
    v = [s * x for x in (0.0, 5e-324, 1e-310, 1e-200, .1, .5, 1.0, 1.0000000001, 1.5, 2.0, 3.0, 1e5, 1e200, 1.7e308, float('inf')) for s in (1, -1)] + [float('nan')]
    m, demandes = R.compiler(src), [('f', [v]), ('f4', [v])]
    for (nom, args), voulu in zip(demandes, natif(src, demandes)):
        vu, voulu = m.appeler(nom, args).valeur, R.lire(voulu)[0]
        assert [(v[i], puis[k]) for i in range(len(v)) for k in range(len(puis)) if vu[i][k] != voulu[i][k]] == []
    assert m.appeler('deux', [[0.0, 10.0, -1074.0, 1023.0, 1024.0, -1075.0, float('-inf')]]).valeur == [1.0, 1024.0, 5e-324, 2.0 ** 1023, float('inf'), 0.0, 0.0]


@pytest.mark.skipif(os.name != 'nt' and not hasattr(R.resource, 'prlimit'), reason='macOS ne borne pas la mémoire')
def test_rustc_borne_en_memoire(tmp_path):
    """À la place de rustc, un programme qui en demande trop ; sans la borne l'essai échoue, sans rien prendre : la mémoire demandée n'est pas remplie."""
    trop = [sys.executable, '-c', 'import time; time.sleep(1); bytes(%d)' % (R.MEMOIRE + (64 << 20))]
    code, dit = R.lancer_borne(trop, str(tmp_path), dict(os.environ))
    assert code == 1 and b'MemoryError' in dit
    with pytest.raises(R.CompilationArretee, match='rustc est tombé .code'):
        R.lancer_borne([sys.executable, '-c', 'import os; os.abort()'], str(tmp_path), dict(os.environ))


@pytest.mark.parametrize('par_sh', [False, True])
def test_rustc_borne_en_temps(par_sh, tmp_path, monkeypatch):
    """La borne est en temps de processeur : qui dort n'est pas arrêté, qui calcule l'est, et ce n'est pas un refus du programme. par_sh : comme sous macOS."""
    if par_sh:
        if not R.resource:
            pytest.skip('pas de sh ici')
        monkeypatch.delattr(R.resource, 'prlimit', raising=False)
    dort, calcule = ([sys.executable, '-c', x] for x in ('import time; time.sleep(2.5); print(1)', 'while True: pass'))
    assert R.lancer_borne(dort, str(tmp_path), dict(os.environ), 1)[0] == 0
    with pytest.raises(R.CompilationArretee, match='^compilation arrêtée : plus de 1 s de processeur pour rustc. Cela dépend de la machine et ne dit rien du programme$') as e:
        R.lancer_borne(calcule, str(tmp_path), dict(os.environ), 1)
    assert not isinstance(e.value, R.RustRefuse)
    if not par_sh:
        monkeypatch.setattr(R, 'ATTENTE', 0)                      # sinon une minute ; en essai comme ailleurs, une machine chargée n'est pas une machine arrêtée
        debut = time.monotonic()
        with pytest.raises(R.CompilationArretee, match="^compilation arrêtée : 6 s d'attente sans avoir eu 1 s de processeur"):
            R.lancer_borne([sys.executable, '-c', 'import time; time.sleep(60)'], str(tmp_path), dict(os.environ), 1)
        assert time.monotonic() - debut < 50


def test_secondes_laissees_a_rustc():
    assert [R.secondes(n) for n in (0, 50000, 54999, 55000, 200000, 549999, 550000, 10 ** 9)] == [20, 20, 20, 21, 50, 119, 120, 120]


def test_archives(tmp_path, monkeypatch):
    """Une archive fausse est effacée sans être ouverte ; quand cargo ne peut pas les prendre, le message dit quoi poser et où. (Sans réseau.)"""
    import faire_bibliotheque as F
    o = io.BytesIO()
    with tarfile.open(fileobj=o, mode='w:gz') as t:
        t.addfile(tarfile.TarInfo('un-1.2.3/src/lib.rs'))
    verrou = '[[package]]\nname = "un"\nversion = "1.2.3"\nsource = "x"\nchecksum = "%s"\n' % hashlib.sha256(o.getvalue()).hexdigest()
    d, demandes = tmp_path / 'archives', []
    monkeypatch.setattr(F, 'ARCHIVES', ('un',))
    monkeypatch.setattr(F.subprocess, 'run', lambda c, **k: demandes.append((c, k['env'])) or subprocess.CompletedProcess(c, 101, '', 'error: pas de réseau'))
    with pytest.raises(SystemExit) as e:
        F.archives(verrou, str(d), str(tmp_path))
    assert all(x in str(e.value) for x in ('pas de réseau', str(d), 'un-1.2.3.crate', 'https://static.crates.io/crates/un/un-1.2.3.crate'))
    (commande, env), = demandes
    assert commande[1] == 'fetch' and env['CARGO_HOME'].startswith(str(tmp_path)) and os.listdir(d) == []
    (d / 'un-1.2.3.crate').write_bytes(o.getvalue() + b'x')
    with pytest.raises(SystemExit, match='empreinte'):
        F.archives(verrou, str(d), '')
    assert os.listdir(d) == []
    (d / 'un-1.2.3.crate').write_bytes(o.getvalue())
    assert F.archives(verrou, str(d), '') == {'un': str(d / 'un-1.2.3')} and (d / 'un-1.2.3' / 'src' / 'lib.rs').exists() and len(demandes) == 1


def test_rien_de_cree_au_chargement(tmp_path):
    d = tmp_path / 'absent'
    dit = subprocess.run([sys.executable, '-c', 'import sys; sys.path[:0] = %r; import rust_noyau as R, faire_bibliotheque\ntry: R.compiler("pub fn f() {}")\nexcept R.RustAbsent as e: print(ascii(e))' % [os.path.dirname(R.__file__), NOYAU]],
                         env=dict(os.environ, COSMOS_RUST=str(d)), capture_output=True, text=True, timeout=120)
    assert 'faire_bibliotheque.py' in dit.stdout and not d.exists(), dit.stderr

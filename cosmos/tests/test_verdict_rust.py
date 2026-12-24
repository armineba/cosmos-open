# -*- coding: utf-8 -*-
"""À qui est la faute quand un programme ne se compile pas ? RustRefuse : à la source. RustAbsent : à la machine, qui ne peut rien en dire. Une source ne doit jamais pouvoir choisir la
seconde, ni une panne donner la première. Et rien de ce qu'une source fait lire, écrire ou déplier à l'hôte n'est sans borne."""
import json
import os
import subprocess
import sys
import sysconfig
import threading

import pytest

wasmtime = pytest.importorskip('wasmtime')

NOYAU = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'noyau')
sys.path[:0] = [os.path.join(NOYAU, 'rust'), NOYAU]

import module_a_part
import ouvrier
import rust_noyau as R

try:
    R.outils()
    MANQUE = ''
except R.RustAbsent as e:
    MANQUE = str(e)
pytestmark = pytest.mark.skipif(bool(MANQUE), reason=MANQUE or 'prêt')

JUSTE = 'pub fn f(x: u64) -> u64 { x + 1 }'
NOYAU_RUST = os.path.join(NOYAU, 'rust', 'rust_noyau.py')


LUES = R.memoire_libre, R.shutil.disk_usage


@pytest.fixture(autouse=True)
def machine_a_l_aise(monkeypatch):
    """Sauf où c'est l'objet de l'essai, la machine a de la place et de la mémoire : ces essais ne dépendent pas de ce qui tourne à côté."""
    monkeypatch.setattr(R, 'memoire_libre', lambda: 1 << 40)
    monkeypatch.setattr(R.shutil, 'disk_usage', lambda d: type('Place', (), {'free': 1 << 40}))


def verdict(source, **k):
    try:
        R.compiler(source, **k)
        return 'compilé'
    except R.RustRefuse:
        return 'refusé'
    except R.TropLongue:
        return 'trop longue'
    except R.RustAbsent as e:
        assert type(e) is R.CompilationArretee, e                 # Douteux ne sort jamais : il est toujours tranché
        return 'pas jugé'


def commande(source, d, milieu=None, options=()):
    """La ligne de commande : (code, ce qu'elle écrit)."""
    f = os.path.join(str(d), 'f.rs')
    with open(f, 'w', encoding='utf-8') as h:
        h.write(source)
    r = subprocess.run([sys.executable, *options, NOYAU_RUST, 'appeler', f, 'f', '[41]'], capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8', **(milieu or {})))
    assert 'Traceback' not in r.stderr, r.stderr
    return r.returncode, r.stdout


# ---- la source ne choisit pas

# 6 000 choses emboîtées : refusées avant rustc (EMBOITES), dont la pile débordait à cette profondeur sous Windows, et pas toujours sous Linux
emboite = lambda a, b, dedans, avant='', apres='': '%s pub fn f(x: u64) -> u64 { %s%s%s%s%s; x + 1 }' % (avant, 'let _y = ', a * 6000, dedans, b * 6000, apres)


@pytest.mark.parametrize('source', [
    '#[link(name = "%s", kind = "static", modifiers = "+whole-archive")] extern "C" {}\n%s' % (nom, JUSTE) for nom in (
        'absente', '(os error 5)', '(os error 28)', 'x: No space left on device (os error 28)', 'linking with `rust-lld` failed: signal: 9 (SIGKILL)', 'memory allocation of 9 bytes failed')] + [
    'compile_error!("linking with `rust-lld` failed: exit code: 0xc0000409 (os error 1455)");\n' + JUSTE, 'extern crate absente;\n' + JUSTE,
    'macro_rules! m { ($($t:tt)*) => { m!($($t)* $($t)*); } }\npub fn f() -> i32 { m!(1 2 3 4); 3 }',
    *[emboite(a, b, '0') for a, b in (('{', '}'), ('(', ')'), ('[', ']'), ('!', ''), ('&', ''), ('-', ''))], emboite('Option<', '>', 'u8', apres=' = None').replace('_y = ', '_y: ')],
    ids=lambda s: s[:40])
def test_la_source_ne_choisit_pas(source):
    """Une source fausse partout est refusée, quoi qu'elle fasse écrire à rustc, et même si elle le fait tomber (sa pile déborde sur trop de choses emboîtées, comme en natif)."""
    assert verdict(source) == 'refusé'


DANS = 'pub fn f(x: i64) -> i64 { %s }'
LETS = DANS % 'let _y = %s; x'
TYPES = DANS % 'let _y: Option<%s> = None; x'
# forme : (cadre, ce qui ouvre, au milieu, ce qui ferme). Chacune répétée autant qu'on veut
FORMES = {
    'parenthèses': (DANS, '(', 'x', ')'), 'blocs': (DANS, '{', 'x', '}'), 'crochets': (LETS, '[', 'x', ']'), 'appels': (DANS, 'f(', 'x', ')'), 'macros': (LETS, 'vec![', '1', ']'), 'textes de macro': (LETS, 'stringify!(', '1', ')'),
    '!': (LETS, '!', 'x', ''), '-': (LETS, '- ', 'x', ''), '&': (LETS, '& ', 'x', ''), '&&': (LETS, '&&', 'x', ''), '&mut': (LETS, '&mut ', 'x', ''), '*&': (LETS, '*&', 'x', ''), '!(': (LETS, '!(', 'x', ')'),
    'return': (DANS, 'return ', 'x', ''), 'if': (DANS, 'if x > 0 { ', 'x', ' } else { 0 }'), 'match': (DANS, 'match x { _ => ', 'x', ' }'), 'loop': (DANS, 'loop { break ', 'x', ' }'), 'unsafe': (DANS, 'unsafe { ', 'x', ' }'),
    'étiquettes': (DANS, "'a: { ", 'x', ' }'), 'async': (LETS, 'async { ', '1', ' }'), 'const': (DANS, 'const { ', '1', ' }'), 'sans nom': (LETS, '|_: i64| ', 'x', ''), 'sans nom, sans argument': (LETS, 'move || ', 'x', ''),
    'Option<>': (TYPES, 'Option<', 'u8', '>'), 'type ( )': (TYPES, '(', 'u8', ',)'), 'type [ ]': (TYPES, '[', 'u8', '; 1]'), 'type &': (TYPES, '& ', 'u8', ''), 'type *const': (TYPES, '*const ', 'u8', ''), 'type ->': (TYPES, 'fn() -> ', 'u8', ''),
    'type dyn': (TYPES, 'Box<dyn Fn() -> ', 'u8', '>'), 'type as': (TYPES, '<', 'u8', ' as Iterator>::Item'), 'motif ( )': (DANS % 'let %s = x; x', '(', '_z', ')'), 'motif &': (DANS % 'let _y = |%s| 0; x', '& ', '_z: _', ''),
    'motif Some': (DANS % 'if let %s = None::<i64> { } x', 'Some(', '_z', ')'), 'mod': (DANS % 'x' + '\n%s', 'pub mod a { ', '', ' }'), 'fn dans fn': (DANS % 'x' + '\n%s', 'fn a() { ', '', ' }'), 'use': ('pub mod a { pub use super::a; pub const Z: u8 = 0; }\nuse a::%s;\n' + DANS % 'x', '{a::', 'Z', '}'),
    'cfg': ('#[cfg(%s)]\nconst Z: u8 = 0;\n' + DANS % 'x', 'all(', '', ')'), 'règle de macro': ('macro_rules! m { () => { %s } }\n' + DANS % 'm!()', '(', '0', ')'),
    # à la suite
    'a + b': (DANS, 'x + ', 'x', ''), 'a || b': (DANS % '(%s) as i64', 'x > 1 || ', 'false', ''), 'x.f()': (DANS, '', 'x', '.abs()'), 'x as T': (DANS, '', 'x', ' as i64'), 'x[0]': (DANS % 'let t = [x]; t%s', '', '', '[0]'), 'x?': (LETS, '', 'Some(1)', '?'),
    'a = b': (DANS % 'let y; let z; %s; x', 'y = ', 'z = ()', ''), 'else if': (DANS, 'if x == 1 { 1 } else ', '{ x }', '')}


def forme(nom, n):
    cadre, a, dedans, b = FORMES[nom]
    return cadre % (a * n + dedans + b * n)


@pytest.mark.parametrize('nom', FORMES)
def test_trop_emboite(monkeypatch, nom):
    """La même phrase, qui dit la borne, sur toutes les machines, et sans lancer rustc : sa pile ne déborde pas à la même profondeur sous Windows et sous Linux."""
    monkeypatch.setattr(R, 'lancer_borne', lambda *a, **k: pytest.fail('rustc a été lancé'))
    dits = set()
    for n in 1001, 6000, 20000:
        with pytest.raises(R.RustRefuse) as e:
            R.compiler(forme(nom, n))
        dits.add(str(e.value))
    assert len(dits) == 1 and any(x in str(e.value) for x in ('plus de 100 choses emboîtées', "plus de 1000 opérations à la suite")), dits


@pytest.mark.parametrize('nom', FORMES)
def test_sous_la_borne_rustc_tient(monkeypatch, nom):
    """Le plus profond que la borne laisse passer, avec la moitié de la pile de rustc (4 Mo au lieu de 8) : il répond, ou refuse avec ses mots, et ne tombe jamais. À jouer sur chaque système."""
    vrai = R.milieu
    monkeypatch.setattr(R, 'milieu', lambda *a: dict(vrai(*a), RUST_MIN_STACK=str(4 << 20)))
    n = max(k for k in range(1001) if not R.trop_emboite(forme(nom, k)))
    assert n >= 30
    try:
        R.compiler(forme(nom, n))
    except R.RustRefuse as e:
        assert 'rustc tombe' not in str(e) and ('error' in str(e) or 'Mo de messages' in str(e)), str(e)[:300]


HONNETES = {
    'table': 'pub const T: [u64; 300] = [%s];' % ', '.join('1<<%d' % (k % 64) for k in range(300)), 'constantes': 'const N: u64 = 1; pub const T: [u64; 300] = [%s];' % ', '.join('N<<%d' % (k % 64) for k in range(300)),
    'signes': 'pub const T: [i64; 300] = [%s];' % ', '.join('-%d' % k for k in range(300)), 'lettres': 'pub fn g(c: char) -> bool { matches!(c, %s) }' % ' | '.join("'\\u{%x}'" % (k + 256) for k in range(300)),
    'somme': 'pub fn g(x: f64) -> f64 { %s }' % ' + '.join('-x * %d.0' % k for k in range(300)), 'mots': 'pub fn g(m: &str) -> bool { %s }' % ' || '.join('m == "m%d"' % k for k in range(300)),
    'à la file': 'pub fn g(x: Option<i64>) -> i64 { let mut s = 0; %s s }' % ' '.join('if let Some(y) = x { s += y + %d }' % k for k in range(400)), 'fonctions': '\n'.join('pub fn g%d(x: &Vec<Vec<u8>>, y: &mut Vec<u8>) -> Option<u8> { y.push(1); x[0].iter().map(|&k| k).max() }' % k for k in range(150)),
    'pointeurs': 'pub struct A { %s }' % ', '.join('pub a%d: fn(&u8, Option<u8>) -> Option<u8>' % k for k in range(200)), 'cas': 'pub fn g(x: u32) -> u32 { match x { %s _ => 0 } }' % ' '.join('%d => { x + 1 }' % k for k in range(400)),
    'comparaisons': 'pub fn g(x: i64) -> [bool; 300] { const A: i64 = 3; [%s] }' % ', '.join('A < x' for k in range(300))}


@pytest.mark.parametrize('nom', HONNETES)
def test_la_borne_ne_gene_pas(nom):
    """Longs, et pas profonds : ce qui se suit entre des virgules ou des points-virgules ne s'emboîte pas."""
    assert R.compiler(HONNETES[nom] + '\n' + JUSTE).appeler('f', [41]).valeur == 42


# 90 parenthèses par tour, 100 tours : la borne ne voit pas ce qu'une macro fabrique, et la pile de rustc déborde
DEBORDE = 'macro_rules! m { ($x:expr;) => { $x }; ($x:expr; $h:tt $($t:tt)*) => { m!(%s$x%s; $($t)*) } }\n' % ('(' * 90, ')' * 90) + DANS % ('m!(x; %s)' % ('a ' * 100))


def test_emboite_par_une_macro():
    """rustc tombe, et c'est un refus."""
    assert verdict(DEBORDE) == 'refusé'


@pytest.mark.parametrize('source, dit', [
    ('', ''), ('pub const X: i32 = 1;', ''), ('pub mod a { pub fn f(x: i64) -> i64 { x } }', ''), ('pub struct A;\nimpl A { pub fn f(x: i64) -> i64 { x } }', ''), ('#[test] fn t() { }', ''),
    ('pub fn f<T>(x: T) -> T { x }', '« f » : fonction générique'), ('pub async fn f() { }', '« f » : fonction async, extern ou unsafe'), ('#[cfg(all())]\npub fn f(x: i64) -> i64 { x }', '« f » : fonction sous « #[cfg(…)] »'),
    ('pub struct A;\npub fn f(x: A) -> A { x }', "« f » : l'un de ses types ne se lit pas de l'extérieur (A)")])
def test_aucune_fonction_a_appeler(tmp_path, source, dit):
    """rustc n'y garde rien, et l'outil tombait sur « KeyError: 1 ». C'est la source qui est en cause : le dire, et dire quoi écrire."""
    with pytest.raises(R.RustRefuse) as e:
        R.compiler(source)
    assert str(e.value).startswith('programme refusé : aucune fonction à appeler' + (' (' if dit else '. ')) and dit in str(e.value) and '« pub fn nom(x: i64) -> i64 { … } »' in str(e.value)
    code, sortie = commande(source, tmp_path)
    assert code == 1 and sortie.startswith('programme refusé : aucune fonction à appeler')


def test_fonction_sous_condition():
    m = R.compiler('#[cfg(all())]\npub fn g(x: i64) -> i64 { x }\n' + JUSTE)
    assert m.appeler('f', [41]).valeur == 42 and 'sous « #[cfg(…)] »' in m.appeler('g', [1]).erreur


def test_refus_en_ligne_de_commande(tmp_path):
    assert commande(emboite('{', '}', '0'), tmp_path)[0] == 1
    assert commande(JUSTE, tmp_path) == (0, commande(JUSTE, tmp_path)[1])


def test_pas_un_texte(tmp_path, capsys):
    """Un demi-signe, que JSON sait écrire ; des octets qui ne sont pas de l'UTF-8 ; un fichier absent."""
    assert verdict(json.loads('"// \\ud800"') + '\n' + JUSTE) == 'refusé'
    f = tmp_path / 'f.rs'
    f.write_bytes(b'// \xff\n' + JUSTE.encode())
    assert [R.principal(['appeler', str(x), 'f', '[1]']) for x in (f, tmp_path / 'absent.rs')] == [1, 2] and "pas un texte UTF-8" in capsys.readouterr().out


@pytest.mark.parametrize('donnes', ['[41', '41', '"41"', '{"x": 41}', 'null', '', "[41]'", pytest.param('[' * 100000, id='profonds')])
def test_arguments_illisibles(tmp_path, capsys, donnes):
    """Le code 2 : c'est la demande qui ne se lit pas, pas le programme qui est refusé (1). '"41"' et '{"x": 41}' étaient pris pour des listes."""
    f = tmp_path / 'f.rs'
    f.write_text(JUSTE)
    assert R.principal(['appeler', str(f), 'f', donnes]) == 2 and "'[41]'" in capsys.readouterr().out
    assert R.principal(['appeler', str(f), 'f', '[41]']) == 0 and capsys.readouterr().out.startswith('f : 42 [')


def test_aucun_essai(tmp_path, capsys):
    """Rien n'a été essayé : une réponse vide se lirait comme une réussite. Le code reste 0, comme « cargo test »."""
    f = tmp_path / 'f.rs'
    f.write_text(JUSTE)
    assert R.principal(['essais', str(f)]) == 0 and 'aucun « #[test] » dans ce fichier' in capsys.readouterr().out
    f.write_text(JUSTE + '\n#[test] fn deux() { assert_eq!(f(1), 2); }')
    assert R.principal(['essais', str(f), 'trois']) == 0 and 'aucun essai dont le nom contient « trois »' in capsys.readouterr().out
    assert R.principal(['essais', str(f), 'deu']) == 0 and capsys.readouterr().out.startswith('deux : ok [')


# ---- une panne ne refuse pas

def test_editeur_de_liens_qui_ne_peut_pas_ecrire(monkeypatch):
    """rust-lld rend 1, comme pour une faute de la source. Le programme témoin tombe aussi : c'est la machine."""
    R.enveloppe(False, 3)
    vrai, faites = R.communs, R.enveloppe(False, 3)
    monkeypatch.setattr(R, 'communs', lambda natif: vrai(natif) + ['-C', 'link-arg=--Map=' + os.path.join(R.RUST, 'n_existe_pas', 'plan')])
    monkeypatch.setattr(R, 'enveloppe', lambda *a: faites)
    with pytest.raises(R.CompilationArretee, match="l'éditeur de liens échoue : .* ; un autre programme, d'une ligne, ne se compile pas non plus. Cela dépend de la machine et ne dit rien du programme$"):
        R.compiler(JUSTE)
    assert verdict('pub fn f() -> u64 { "a" }') == 'refusé'       # une faute montrée dans la source se voit quand même


@pytest.mark.parametrize('quoi', ['rien', 'tmp', 'enveloppes'])
def test_dossier_ou_l_on_ne_peut_pas_ecrire(tmp_path, quoi):
    """Un fichier à la place de « tmp », puis d'« enveloppes » : le code 3, jamais 1, et une phrase."""
    vrai, lien = os.path.join(R.RUST, 'sysroot64'), str(tmp_path / 'sysroot64')
    if os.name == 'nt':
        __import__('_winapi').CreateJunction(vrai, lien)
    else:
        os.symlink(vrai, lien)
    try:
        if quoi != 'rien':
            (tmp_path / quoi).write_text('un fichier, pas un dossier')
        code, dit = commande(JUSTE, tmp_path, {'COSMOS_RUST': str(tmp_path)})
        assert code == 0 if quoi == 'rien' else code == 3 and dit.startswith('compilation arrêtée : '), dit
    finally:                                                      # le lien seulement, jamais ce qu'il montre
        os.rmdir(lien) if os.name == 'nt' else os.remove(lien)


def test_dossier_de_travail_refuse(monkeypatch):
    """L'enveloppe est déjà faite, et c'est le dossier de la compilation qu'on ne peut plus créer : la machine, pas la source."""
    R.compiler(JUSTE)

    def refuser(*a, **k):
        raise PermissionError(13, 'accès refusé')
    monkeypatch.setattr(R.tempfile, 'mkdtemp', refuser)
    with pytest.raises(R.CompilationArretee, match='accès refusé'):
        R.compiler(JUSTE)


def test_sans_wasmtime(tmp_path):
    """Pas installé (python -S ne voit pas les paquets), ou abîmé."""
    code, dit = commande(JUSTE, tmp_path, options=['-S'])
    assert code == 3 and 'il manque « wasmtime » à Python' in dit
    (tmp_path / 'wasmtime.py').write_text('raise OSError("bibliothèque abîmée")', encoding='utf-8')
    code, dit = commande(JUSTE, tmp_path, {'PYTHONPATH': str(tmp_path)})
    assert code == 3 and 'il manque « wasmtime » à Python' in dit


def test_bibliotheque_abimee(tmp_path):
    os.mkdir(str(tmp_path / 'sysroot64'))
    (tmp_path / 'sysroot64' / 'fait.txt').write_text('')
    code, dit = commande(JUSTE, tmp_path, {'COSMOS_RUST': str(tmp_path)})
    assert code == 3 and 'abîmée' in dit and 'faire_bibliotheque.py' in dit


# ---- une machine qui n'est pas prête : la phrase dit quoi taper, dans l'ordre

@pytest.mark.parametrize('tenu, a_part', [(True, False), (True, True), (False, False)])
def test_ou_mettre_wasmtime(monkeypatch, tmp_path, tenu, a_part):
    """Sur Ubuntu et Debian, « pip install » est refusé au Python du système : la phrase donnait une commande qui ne marche pas."""
    if tenu:
        (tmp_path / 'EXTERNALLY-MANAGED').write_text('')
    monkeypatch.setattr(sysconfig, 'get_path', lambda nom: str(tmp_path))
    monkeypatch.setattr(sys, 'prefix', str(tmp_path / 'a_part') if a_part else sys.base_prefix)
    monkeypatch.setattr(R, 'wasmtime', None)
    with pytest.raises(R.RustAbsent, match='il manque « wasmtime » à Python') as e:
        R.compiler(JUSTE)
    dit = str(e.value)
    assert '"%s" -m ' % sys.executable in dit and 'pip install "wasmtime==51.*"' in dit and (' -m venv "%s"' % os.path.join(os.path.dirname(NOYAU), '_venv') in dit) == (tenu and not a_part), dit


def test_python_trop_ancien(monkeypatch):
    """Ubuntu 22.04 vient avec Python 3.10 : une trace de « re », sans un mot sur la version. Aucun Python n'est donné pour bon s'il n'est pas lancé : ici, seul son numéro est faux."""
    monkeypatch.setattr(sys, 'version_info', (3, 10, 12, 'final', 0))
    with pytest.raises(R.RustAbsent, match='il faut Python 3.11 ou plus récent ; .* est un Python 3.10'):
        R.compiler(JUSTE)


PRENDRE, CHOISIR = 'rustup toolchain install 1.93.0 --profile minimal -c rust-src', 'rustup override set 1.93.0'


@pytest.mark.parametrize('programme', ['rust_noyau.py', 'faire_bibliotheque.py'])
def test_sans_rustc(tmp_path, programme):
    """Un PC sans Rust, ou dont la fenêtre ne le voit pas encore : ni trace de Python, ni une phrase qui s'arrête à « rustc ne se lance pas »."""
    f = tmp_path / 'f.rs'
    f.write_text(JUSTE)
    r = subprocess.run([sys.executable, os.path.join(NOYAU, 'rust', programme), *(['appeler', str(f), 'f', '[41]'] if programme == 'rust_noyau.py' else [])], capture_output=True, text=True,
                       encoding='utf-8', env={**{k: v for k, v in os.environ.items() if k != 'RUSTUP_TOOLCHAIN'}, 'PATH': str(tmp_path), 'COSMOS_RUST': str(tmp_path / 'neuf'), 'PYTHONIOENCODING': 'utf-8'})
    dit = r.stdout + r.stderr
    assert 'Traceback' not in dit and r.returncode == (3 if programme == 'rust_noyau.py' else 1), dit
    assert 'rustup.rs' in dit and dit.index(PRENDRE) < dit.index(CHOISIR) < dit.index('faire_bibliotheque.py', dit.index(CHOISIR)) and not (tmp_path / 'neuf').exists(), dit


@pytest.mark.parametrize('version', [None, '1.75.0'])
@pytest.mark.parametrize('rustup', [None, '/x/rustup'])
def test_faut_il_installer_rustup(monkeypatch, version, rustup):
    """Le rustc d'Ubuntu (paquet « rustc ») vient sans rustup : « rustup toolchain install » n'y existe pas. À l'inverse, rustup qui dit pourquoi rustc ne part pas est déjà là."""
    monkeypatch.setattr(R.shutil, 'which', lambda nom: rustup)
    assert ('https://rustup.rs' in R.comment_faire(version)) == (rustup is None)


@pytest.mark.parametrize('version, pour, choisie, refaire', [('1.97.0', '1.93.0', None, False), ('1.97.0', '1.93.0', 'stable', False), ('1.97.0', '1.90.0', None, True), ('1.93.0', '1.90.0', None, True), ('1.97.0', None, None, True)])
def test_autre_version_de_rustc(monkeypatch, tmp_path, version, pour, choisie, refaire):
    """rustup prend la version la plus récente dans toute fenêtre neuve. La bibliothèque, faite pour 1.93.0, est bonne : la refaire avec l'autre version ne marcherait pas, il faut choisir la bonne."""
    vus = []

    def rustc(commande, **k):
        vus.append(k.get('cwd'))
        return subprocess.CompletedProcess(commande, 0, 'host: x\nrelease: %s\n' % version if '-vV' in commande else str(tmp_path), '')
    os.mkdir(str(tmp_path / 'sysroot64'))
    if pour:
        (tmp_path / 'sysroot64' / 'fait.txt').write_text('rustc %s, empreinte' % pour)
    monkeypatch.setattr(R, 'RUST', str(tmp_path))
    monkeypatch.setattr(R.subprocess, 'run', rustc)
    monkeypatch.delattr(R.outils, 'vu')
    monkeypatch.setenv('RUSTUP_TOOLCHAIN', choisie) if choisie else monkeypatch.delenv('RUSTUP_TOOLCHAIN', raising=False)
    with pytest.raises(R.RustAbsent) as e:
        R.outils()
    dit = str(e.value)
    assert (PRENDRE in dit and CHOISIR in dit) == (version != '1.93.0') and ('faire_bibliotheque.py' in dit) == refaire and ('RUSTUP_TOOLCHAIN' in dit) == bool(choisie), dit
    assert vus[0] == R.ICI                                        # « rustup override set » se pose sur un dossier : cherché d'ici, il vaut d'où que l'on soit lancé


def test_bibliotheque_ailleurs_que_sur_un_pc(monkeypatch, tmp_path):
    """Le refus vient avant de travailler une minute pour rien, et rien n'est écrit."""
    import faire_bibliotheque as F
    monkeypatch.setattr(R, 'lire_machine', lambda: ('linux', 'aarch64', ''))
    with pytest.raises(SystemExit) as e:
        F.principal(str(tmp_path / 'neuf'))
    assert 'aarch64' in str(e.value) and 'rustup' not in str(e.value) and not (tmp_path / 'neuf').exists()


def test_retouche_d_une_autre_version():
    """Les retouches de la bibliothèque sont écrites pour une version de Rust : avec une autre, ce n'est pas la retouche qui est à revoir, c'est la version qui est à choisir."""
    import faire_bibliotheque as F
    assert CHOISIR in F.a_change('core/src/x.rs', '1.97.0') and 'rustup' not in F.a_change('core/src/x.rs', '1.93.0')


def test_bibliotheque_interrompue(monkeypatch, tmp_path):
    """Refaire la bibliothèque, et l'arrêter en route (Ctrl+C, plus de place) : elle n'est plus prête, et le noyau le dit. Sinon chaque programme donne 89 Ko d'erreurs de rustc, sans rien à faire."""
    import faire_bibliotheque as F
    prises = os.path.join(R.RUST, 'bibliotheque-' + R.RUSTC, 'archives')
    if not os.path.isdir(prises):
        pytest.skip('les archives de la bibliothèque ne sont pas dans ' + R.RUST)
    R.shutil.copytree(prises, str(tmp_path / ('bibliotheque-' + R.RUSTC) / 'archives'))
    os.mkdir(str(tmp_path / 'sysroot64'))
    (tmp_path / 'sysroot64' / 'fait.txt').write_text('rustc %s, empreinte' % R.RUSTC)

    def arret(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(R, 'RUST', str(tmp_path))
    monkeypatch.delattr(R.outils, 'vu')
    monkeypatch.setattr(F, 'lancer', arret)
    with pytest.raises(KeyboardInterrupt):
        F.principal(str(tmp_path))
    with pytest.raises(R.RustAbsent, match='manque .*La faire'):
        R.outils()


def test_python_a_court(monkeypatch):
    """L'ouvrier de wasmtime qui ne se lance pas, ou Python qui manque de mémoire en relisant le module."""
    def tombe(*a, sorte=OSError):
        raise sorte('plus de place')
    with monkeypatch.context() as p:
        p.setattr(module_a_part.OUVRIER, 'reveiller', tombe)
        assert verdict(JUSTE) == 'compilé'                        # réveillé d'avance pour gagner du temps, rien de plus
        p.setattr(module_a_part.OUVRIER, 'demander', tombe)
        assert verdict(JUSTE) == 'pas jugé'
    monkeypatch.setattr(R.abaisser, 'abaisser', lambda *a: tombe(sorte=MemoryError))
    assert verdict(JUSTE) == 'pas jugé'


def test_erreurs_sans_fin(monkeypatch):
    """À chaque tour, rustc montre une autre faute dans nos lignes : la cinquième fois est la dernière."""
    vrai, tours = R.lancer_rustc, []

    def lancer_rustc(d, texte, options, *a, **k):
        tours.append(texte)
        base = texte[:texte.index('mod env_appels_')].count('\n') + 1
        return False, [{'level': 'error', 'message': 'faute', 'rendered': 'faute', 'code': {'code': 'E0277'}, 'spans': [{'line_start': base + 1, 'is_primary': True, 'file_name': R.NOM}]}]
    R.enveloppe(False, 3)
    monkeypatch.setattr(R, 'lancer_rustc', lancer_rustc)
    assert verdict('\n'.join('pub fn f%d() {}' % k for k in range(9))) == 'refusé' and len(tours) == 5


def test_disque_plein(monkeypatch):
    def lancer_rustc(*a, **k):
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(R, 'lancer_rustc', lancer_rustc)
    with pytest.raises(R.CompilationArretee, match='No space left on device'):
        R.compiler(JUSTE)


def test_nos_fichiers_ne_sont_pas_la_source(monkeypatch):
    """Notre propre bibliothèque qui ne se compile pas n'est pas un refus du programme."""
    def bibliotheque(source, nom, *a):
        raise R.RustRefuse('%s ne compile pas\ndisque plein' % nom)
    monkeypatch.setattr(R, 'bibliotheque', bibliotheque)
    with pytest.raises(R.RustAbsent, match='enveloppe ne compile pas'):
        R.compiler(JUSTE)


FAUTES = {'sans lieu': {'code': None, 'spans': []}, 'bibliothèque illisible': {'code': {'code': 'E0786'}, 'spans': [{'line_start': 1, 'is_primary': True, 'file_name': R.NOM}]},
          'montrée': {'code': {'code': 'E0308'}, 'spans': [{'line_start': 1, 'is_primary': True, 'file_name': R.NOM}]}}


@pytest.mark.parametrize('faute', [*FAUTES, 'tombe', 'pile'])
@pytest.mark.parametrize('pannes', [1, 2, 'toutes'])
def test_trancher(monkeypatch, faute, pannes):
    """rustc échoue une fois, deux fois, ou même sur le témoin. Une panne qui passe ne laisse pas de trace ; deux échecs sur la source seule sont à elle."""
    vrai, vus = R.lancer_borne, []

    def lancer_borne(c, d, *a, **k):
        with open(os.path.join(d, R.NOM), encoding='utf-8') as f:
            source = f.read()
        if 'metadata' in ' '.join(c):                             # la source relue seule, pour mieux dire l'erreur
            return 1, b''
        vus.append('temoin' if 'fn temoin' in source else 'source')
        if pannes != 'toutes' and (vus[-1] == 'temoin' or vus.count('source') > pannes):
            return vrai(c, d, *a, **k)
        if faute in FAUTES:
            suite = [FAUTES['montrée']] if faute == 'bibliothèque illisible' else []      # sans elle, rustc croit voir d'autres erreurs dans la source
            return 1, '\n'.join(json.dumps(dict(x, level='error', message='mot de la source', rendered='mot de la source')) for x in [FAUTES[faute], *suite]).encode()
        raise R.Douteux('rustc est tombé', sorte='pile' if faute == 'pile' else '')
    R.enveloppe(False, 3)
    monkeypatch.setattr(R, 'lancer_borne', lancer_borne)
    vu = verdict(JUSTE)
    if faute == 'montrée':
        assert (vu, vus) == ('refusé', ['source'])                # aucun témoin : l'erreur ordinaire ne coûte rien de plus
    elif pannes == 'toutes':
        assert (vu, vus) == ('pas jugé', ['source', 'temoin'])
    else:
        assert (vu, vus) == ('compilé' if pannes == 1 else 'refusé', ['source', 'temoin', 'source'])


def test_le_temoin_a_les_memes_bibliotheques(tmp_path, monkeypatch):
    """Une bibliothèque donnée qui ne se lit plus : le témoin la charge aussi, donc tombe aussi."""
    aide = R.bibliotheque('pub fn un() -> u64 { 1 }', 'aide')
    assert R.compiler('pub fn f() -> u64 { aide::un() }', {'aide': aide}).appeler('f').valeur == 1
    abimee = str(tmp_path / 'libaide.rlib')
    with open(aide, 'rb') as f, open(abimee, 'wb') as g:
        o = f.read()
        g.write(o[:len(o) // 2])
    assert verdict('pub fn f() -> u64 { aide::un() }', bibliotheques={'aide': abimee}) == 'pas jugé'
    assert verdict('#[test] fn t() { assert_eq!(aide::un(), 1) }', bibliotheques={'aide': aide}, essais=True) == 'compilé'


def test_ce_qui_manque_a_la_machine(monkeypatch):
    """Peu de place ou de mémoire : l'échec n'est pas mis au compte de la source, même si le témoin, tout petit, passe. Une pile qui déborde n'a rien à voir avec la mémoire de la machine."""
    tombe, pile = 'extern crate absente;\n' + JUSTE, DEBORDE
    with monkeypatch.context() as p:
        p.setattr(R.shutil, 'disk_usage', lambda d: type('Place', (), {'free': R.DISQUE - 1}))
        assert verdict(tombe) == verdict(pile) == 'pas jugé' and verdict(JUSTE) == 'compilé'
        p.setattr(R.shutil, 'disk_usage', lambda d: type('Place', (), {'free': R.DISQUE}))
        assert verdict(tombe) == 'refusé'
    for libre, juge, attendu in (R.MEMOIRE - 1, False, 'pas jugé'), (None, False, 'pas jugé'), (R.MEMOIRE, False, 'refusé'), (R.MEMOIRE, True, 'pas jugé'), (2 * R.MEMOIRE, True, 'refusé'):
        monkeypatch.setattr(R, 'memoire_libre', lambda: libre)
        assert verdict(tombe, juge=juge) == attendu and verdict(pile, juge=juge) == 'refusé', (libre, juge)
    assert 1 << 28 < LUES[0]() < 1 << 44 and LUES[1](R.RUST).free > 0      # lues pour de vrai ; des octets, pas des Ko


@pytest.mark.parametrize('rangs, fichiers, attendu', [
    ('0::/a/b', {'a/b': ('memory.max', 1000, 'memory.current', 900, 'active_file 30\ninactive_file 50')}, 180),      # cgroup v2 ; le cache des fichiers se reprend
    ('0::/a/b', {'a/b': ('memory.max', 'max', 'memory.current', 900, 'inactive_file 50'), 'a': ('memory.max', 1000, 'memory.current', 950, 'inactive_file 0')}, 50),      # la borne est au-dessus
    ('0::/a', {'a': ('memory.max', 'max', 'memory.current', 900, 'inactive_file 50')}, None),
    ('0::/', {'': ('memory.max', 700, 'memory.current', 900, 'inactive_file 0')}, 0),                    # dans un conteneur : il se voit à la racine ; déjà au-delà
    ('0::/../..', {'': ('memory.max', 700, 'memory.current', 100, 'inactive_file 0')}, 600),
    ('5:cpu:/a\n4:memory:/docker/x\n0::/', {'memory': ('memory.limit_in_bytes', 1000, 'memory.usage_in_bytes', 600, 'inactive_file 9\ntotal_inactive_file 100')}, 500),      # v1, un chemin de la machine invisible du dedans
    ('4:cpu,memory:/a', {'memory/a': ('memory.limit_in_bytes', 1000, 'memory.usage_in_bytes', 600, 'cache 5')}, 400),
    ('5:cpu:/a', {'memory/a': ('memory.limit_in_bytes', 1000, 'memory.usage_in_bytes', 600, 'cache 5')}, None), (None, {}, None)])
def test_memoire_du_conteneur(monkeypatch, tmp_path, rangs, fichiers, attendu):
    """Un conteneur borné sur une grande machine : /proc/meminfo montre les 16 Go de la machine quand il n'en reste que 200 Mo. rustc, tué faute de mémoire, faisait alors refuser une source juste."""
    for d, (borne, x, pris, y, cache) in fichiers.items():
        os.makedirs(str(tmp_path / 'groupes' / d), exist_ok=True)
        for nom, dit in (borne, x), (pris, y), ('memory.stat', cache):
            (tmp_path / 'groupes' / d / nom).write_text('%s\n' % dit)
    if rangs is not None:
        (tmp_path / 'ou').write_text(rangs + '\n')
    lu = R.memoire_du_conteneur(str(tmp_path / 'groupes'), str(tmp_path / 'ou'))
    assert lu == attendu
    if os.name != 'nt':
        monkeypatch.setattr(R, 'memoire_du_conteneur', lambda: lu)
        assert LUES[0]() > 1 << 28 if attendu is None else LUES[0]() == attendu


# ---- le temps

LONG = '#![allow(long_running_const_eval)]\nconst fn f(n: u64) -> u64 { let (mut a, mut k) = (1u64, 0); while k < n { a = a.wrapping_mul(6364136223846793005).wrapping_add(k); k += 1; } a }\npub const X: u64 = f(1 << 40);\npub fn g() -> u64 { X }'


def test_trop_longue(monkeypatch, tmp_path, capsys):
    """Une source sans fin à compiler. Pour qui l'écrit : ni refus, ni réponse, le code 3, et la phrase dit que c'est elle. Pour qui la juge : un refus."""
    monkeypatch.setattr(R, 'CALCUL', 1)
    faire, faits = R.tempfile.mkdtemp, []
    monkeypatch.setattr(R.tempfile, 'mkdtemp', lambda **k: faits.append(faire(**k)) or faits[-1])
    for essais in False, True:
        with pytest.raises(R.TropLongue, match="^compilation arrêtée : plus de 1 s de processeur pour rustc. La machine compile pourtant un autre programme aussitôt après : c'est la source"):
            R.compiler(LONG, essais=essais)
    assert issubclass(R.TropLongue, R.CompilationArretee) and issubclass(R.CompilationArretee, R.RustAbsent) and not issubclass(R.RustAbsent, R.RustRefuse)
    with pytest.raises(R.RustRefuse, match='trop long à compiler .plus de 3 s de processeur'):
        R.compiler(LONG, juge=True)
    assert len(faits) == 6 and not any(map(os.path.exists, faits))      # rustc arrêté en route n'y laisse rien
    f = tmp_path / 'f.rs'
    f.write_text(LONG, encoding='utf-8')
    assert R.principal(['appeler', str(f), 'g']) == 3 and 'trop longue à compiler' in capsys.readouterr().out

    def lancer_borne(c, d, env, calcul, memoire, **k):
        raise R.trop_long('rustc', calcul)
    monkeypatch.setattr(R, 'lancer_borne', lancer_borne)          # même le témoin n'a pas le temps : c'est la machine
    assert verdict(LONG) == 'pas jugé' and verdict(LONG, juge=True) == 'pas jugé'


@pytest.mark.parametrize('octets, juge, temps, memoire', [(100, False, 20, 2 << 30), (60000, False, 22, 2 << 30), (200000, False, 50, 2 << 30), (60000, True, 66, 4 << 30)])
def test_bornes_donnees_a_rustc(monkeypatch, octets, juge, temps, memoire):
    """La borne de temps suit bien la taille de la source, jusque dans l'appel ; qui juge en laisse trois fois plus, et deux fois plus de mémoire."""
    vus = []

    def lancer_borne(c, d, env, calcul, memoire, **k):
        vus.append((calcul, memoire))
        raise R.RustRefuse('assez vu')
    R.enveloppe(False, 3)
    monkeypatch.setattr(R, 'lancer_borne', lancer_borne)
    with pytest.raises(R.RustRefuse, match='assez vu'):
        R.compiler('//' + 'x' * (octets - 2), juge=juge)
    assert vus == [(temps, memoire)] or octets == 100 and vus[0] == (temps, memoire)


# ---- wasmtime

def test_wasmtime_arrete(monkeypatch):
    """Les mêmes règles pour le module : trop long, tombé, refusé par wasmtime ; une fois sur la source seule, ou sur le témoin aussi."""
    m, vrai = R.compiler(JUSTE), module_a_part.OUVRIER.demander
    with monkeypatch.context() as p:
        p.setattr(module_a_part, 'CALCUL', -1)                    # moins que rien : le vrai ouvrier dépasse à coup sûr, sur le témoin aussi
        assert verdict('pub fn f(x: u64) -> u64 { x + 2 }') == 'pas jugé'

    def casser(faute, pannes, vus):
        def demander(octets, calcul):
            vus.append(calcul)
            if len(vus) in pannes:
                if isinstance(faute, bytes):
                    return 0, faute
                raise faute
            return vrai(octets, calcul)
        monkeypatch.setattr(module_a_part.OUVRIER, 'demander', demander)
    for faute in ouvrier.Tombe(3), ouvrier.Tombe(1), b'WasmtimeError : function too large', b'MemoryError : ':
        for pannes, attendu in ((1,), 'compilé'), ((1, 3), 'refusé'), ((1, 2), 'pas jugé'):
            vus = []
            casser(faute, pannes, vus)
            assert verdict('pub fn f(x: u64) -> u64 { x + 2 }') == attendu and vus == [10, 10, 10][:len(vus)], (faute, pannes)
    for juge, attendu in (False, 'trop longue'), (True, 'refusé'):
        vus = []
        casser(ouvrier.Epuise(), (1,), vus)
        assert verdict('pub fn f(x: u64) -> u64 { x + 2 }', juge=juge) == attendu and vus == [30 if juge else 10] * 2
    for faute in ouvrier.Muet(), ouvrier.Occupe():
        casser(faute, (1,), [])
        assert verdict('pub fn f(x: u64) -> u64 { x + 2 }') == 'pas jugé'
    monkeypatch.setattr(module_a_part.OUVRIER, 'demander', vrai)
    assert R.compiler('pub fn f(x: u64) -> u64 { x + 2 }').appeler('f', [1]).valeur == 3 and m.appeler('f', [1]).valeur == 2


@pytest.mark.parametrize('coeurs', [1, 16, 64, 256])
def test_le_nombre_de_coeurs_ne_decide_pas(tmp_path, coeurs):
    """wasmtime lance un fil par cœur (ici, le réglage qui en donne le nombre), et chaque fil réserve des adresses. Sous Linux, bornées, elles faisaient tomber l'ouvrier : à partir de 32 cœurs, sur tout programme."""
    code, dit = commande('pub static T: [u8; 60 << 20] = [7; 60 << 20]; pub fn f(k: usize) -> u8 { T[k] }', tmp_path, {'RAYON_NUM_THREADS': str(coeurs)})
    assert code == 0 and dit.startswith('f : 7 '), dit


def test_memoire_de_l_ouvrier():
    """La borne tient : ce qui la dépasse est refusé par le système, ce qui reste dessous est donné."""
    code = 'import sys; sys.path[:0] = [%r]; import ouvrier; ouvrier.borner_memoire(256 << 20); n = len(bytes(150 << 20)); print(n >> 20, flush=True); bytes(256 << 20)' % NOYAU
    r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, encoding='utf-8')
    assert r.stdout.split() == ['150'] and r.returncode == 1 and 'MemoryError' in r.stderr, r.stderr


# ---- ce que rustc écrit

def test_rustc_trop_bavard(tmp_path):
    """Chaque avertissement recopie la ligne : 94 Mo pour 23 Ko de source. Au-delà de DIT octets la source est refusée, qu'elle se compile ou non, et rien n'est allé sur le disque."""
    bavarde = 'pub fn f(x: u64) -> u64 { %s x + 1 }' % ' '.join('let x%d = 1;' % k for k in range(1200))
    with pytest.raises(R.RustRefuse, match='rustc écrit plus de 16 Mo de messages sur cette source ; écrire en tête « #!.allow.warnings.. »'):
        R.compiler(bavarde)
    assert R.compiler('#![allow(warnings)]\n' + bavarde).appeler('f', [1]).valeur == 2
    with pytest.raises(R.RustRefuse, match='plus de 16 Mo'):      # sans la borne, 512 Mo
        R.lancer_borne([sys.executable, '-c', 'import sys\nfor _ in range(512): sys.stderr.write("x" * (1 << 20))'], str(tmp_path), dict(os.environ))
    assert os.listdir(str(tmp_path)) == []
    assert R.lancer_borne([sys.executable, '-c', 'import sys; sys.stderr.write("x" * (%d)); sys.exit(1)' % R.DIT], str(tmp_path), dict(os.environ)) == (1, b'x' * R.DIT)


@pytest.mark.parametrize('fin', ['os.abort()', 'sys.exit(1)'])
def test_rien_ne_survit_a_rustc(tmp_path, fin):
    """rustc tombe pendant que l'éditeur de liens qu'il a lancé travaille : celui-ci est arrêté aussi. Sinon il tournerait seul, sans borne de temps, et sa fin serait attendue 5 s."""
    aide = "import time; open('parti', 'w').close(); time.sleep(2.5); open('encore', 'w').close()"
    lui = "import os, subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', %r])\nwhile not os.path.exists('parti'): time.sleep(.02)\n%s" % (aide, fin)
    debut = R.time.monotonic()
    try:
        assert R.lancer_borne([sys.executable, '-c', lui], str(tmp_path), dict(os.environ))[0] == 1 and fin == 'sys.exit(1)'
    except R.Douteux:
        assert fin == 'os.abort()'
    assert R.time.monotonic() - debut < 2.4
    R.time.sleep(3)
    assert os.listdir(str(tmp_path)) == ['parti']


# ---- ce que l'hôte lit de la source, avant rustc

LECTURES = '''
import sys
sys.path[:0] = %r
import rust_noyau as R
n = 40000
R.EMBOITES = R.SUITE = 1 << 60
for t in (') ; fn f<', 'fn f', '"' + '\\\\"' * 4 * n, '#![' * n, '#![allow(' * n, 'forbid(' * n, 'forbid(unsafe_code)' * n, 'mod aaaa' * n, 'include  ' * n, 'fn a(){}' * n, 'fn a(' * n, 'fn a<' * n, '/*' * n,
          'r#' * n, 'r' + '#' * n, "'\\\\" * n, "b'" * n, 'fn a(' + '#[x' * n + ': u8) {}', 'fn a(x: ' + "&'a " * n + 'u8) -> ' + 'where ' * n + ' {}', '$a' * n + ' include',
          'macro_rules! m ' + '{' * n + ' mod a {' * n, 'macro_rules! m { () => {' + '$(' * n, 'macro_rules! ' + 'm! {' * n, 'macro_rules! m ' + '! ' * n, 'macro_rules ' * n, '1e' * n, '\u200e' * n, '#' * n + '"', 'extern ' * n + 'link', 'use ' * n + 'env as' * n, ':: ' * n + 'env ' * n):
    p = R.nettoyer(t)
    assert len(p) == len(t)
    R.fonctions(p)
    assert len(R.permettre(t, p)) == len(t) and not R.trop_emboite(t)
    for motif, _ in R.INTERDITS:
        motif(p) if callable(motif) else R.re.search(motif, p)
print('fini')
'''


def test_lire_la_source_finit(tmp_path):
    """Ces recherches se font dans l'hôte, sans borne : elles ne relisent pas la source autant de fois qu'elle a de signes. (« ) ; fn f< » y tournait sans fin ; 120 Ko de « #![ » prenaient une minute.)"""
    r = subprocess.run([sys.executable, '-c', LECTURES % [os.path.join(NOYAU, 'rust'), NOYAU]], capture_output=True, text=True, encoding='utf-8', timeout=100, cwd=str(tmp_path))
    assert r.stdout.strip() == 'fini', r.stderr


def test_forbid_unsafe_code():
    """« forbid » refuserait les lignes ajoutées après la source : il devient « deny », et lui seul."""
    for t, attendu in (('#![forbid(unsafe_code)]', '#![deny  (unsafe_code)]'), ('#![forbid(clippy::all, unsafe_code)] #![forbid(dead_code)]', '#![deny  (clippy::all, unsafe_code)] #![forbid(dead_code)]'),
                       ('#![forbid(dead_code)] #![deny(unsafe_code)]',) * 2, ('// forbid(unsafe_code)',) * 2, ('#![forbid(unsafe_code)] #![forbid(unsafe_code)]', '#![deny  (unsafe_code)] #![deny  (unsafe_code)]')):
        assert R.permettre(t, R.nettoyer(t)) == attendu
    assert R.compiler('#![forbid(unsafe_code)]\n' + JUSTE).appeler('f', [1]).valeur == 2
    assert verdict('#![forbid(unsafe_code)]\npub fn f(x: &[u8]) -> u8 { unsafe { *x.as_ptr() } }') == 'refusé'


def test_module_trop_gros(monkeypatch):
    with monkeypatch.context() as p:
        p.setattr(R, 'MODULE', 3 << 20)
        assert verdict('pub static T: [u8; 4 << 20] = [7; 4 << 20]; pub fn f(k: usize) -> u8 { T[k] }') == 'refusé'
    assert R.compiler('pub static T: [u8; 4 << 20] = [7; 4 << 20]; pub fn f(k: usize) -> u8 { T[k] }').appeler('f', [9]).valeur == 7


# ---- ce que la réponse prend dans Python

GROSSE = '''use std::collections::*;
pub fn vides(n: usize) -> Vec<Option<BTreeSet<u8>>> { (0..n).map(|_| Some(BTreeSet::new())).collect() }
pub fn riens(n: usize) -> Vec<Option<u8>> { vec![None; n] }
pub fn nombres(n: usize) -> Vec<u64> { (0..n as u64).collect() }
pub fn octets(n: usize) -> Vec<u8> { vec![7; n] }
pub fn change(v: &mut Vec<u64>, n: usize) -> u8 { v.resize(n, 1 << 40); 1 }
pub fn texte(n: usize, fin: &str) -> String { let mut t = String::with_capacity(n + 9); t.extend(std::iter::repeat_n('a', n)); t.push_str(fin); t }
pub fn affiche(n: usize, fin: &str) -> u8 { let t = "a".repeat(100000); (0..n / 100000).for_each(|_| print!("{t}")); println!("{fin}"); 1 }
pub fn panique(n: usize, fin: &str) -> u8 { panic!("{}{}", "a".repeat(n), fin) }
pub fn cles() -> (BTreeSet<BTreeSet<u64>>, BTreeMap<BTreeMap<u8, Vec<u8>>, u8>, BTreeSet<Vec<BTreeSet<u8>>>) { ([[1, 2].into(), [].into()].into(), [([(1, vec![2])].into(), 3)].into(), [vec![[4].into()]].into()) }
'''


def test_message_trop_grand_pour_python(monkeypatch):
    """De même pour le message d'une panique."""
    m = R.compiler(GROSSE)
    assert m.appeler('panique', [50000, '😀']).erreur == 'a' * 50000 + '😀'
    vrai = R.prendre
    monkeypatch.setattr(R, 'prendre', lambda place, octets: vrai(place, octets * 2000))      # comme si le message était deux mille fois plus long
    r = m.appeler('panique', [50000, '😀'])
    assert r.erreur == 'panique, dont le message est trop grand : plus de 256 Mo une fois lu par Python (budget)'


def test_reponse_trop_grande_pour_python():
    """Une réponse rangée en peu d'octets se déplie en beaucoup plus : au-delà du budget de mémoire du programme, un arrêt d'une ligne, avant de la déplier. (Des ensembles vides prenaient quatre fois le budget.)"""
    m, megas = R.compiler(GROSSE), 32 << 20
    for nom, args, bon in (
            ('vides', [110000], True), ('vides', [120000], False), ('nombres', [800000], True), ('nombres', [850000], False), ('octets', [4000000], True), ('octets', [4300000], False),
            ('change', [[], 800000], True), ('change', [[], 850000], False), ('texte', [8000000, ''], True), ('texte', [8000000, 'é'], True), ('texte', [8000000, '😀'], True), ('texte', [8500000, '😀'], False),
            ('affiche', [6000000, '😀'], True), ('affiche', [8500000, '😀'], False)):
        r = m.appeler(nom, args, memoire=megas)
        if bon:
            assert r.erreur is None and r.valeur is not None, (nom, args, r)
        else:
            assert r.erreur == 'résultat trop grand : plus de 32 Mo une fois lu par Python (budget)' and r.valeur is None and r.modifies == [] and r.octets is None, (nom, args, r)
    assert m.appeler('nombres', [850000]).valeur[-1] == 849999    # avec le budget ordinaire


def test_prix_des_valeurs():
    """Le prix compté couvre ce que Python prend vraiment, pour toutes les formes."""
    import tracemalloc
    m = R.compiler(GROSSE + '''
pub fn arbre(n: usize) -> Vec<BTreeMap<u32, (Option<String>, Vec<f64>, Result<i128, bool>)>> { (0..n as u32).map(|k| (0..k % 9).map(|j| (j * 1000 + k, (Some(format!("é{k}")), vec![0.5; j as usize], if j % 2 == 0 { Ok(1 << 100) } else { Err(true) }))).collect()).collect() }
pub fn ensembles(n: usize) -> Vec<HashSet<Vec<u16>>> { (0..n).map(|k| (0..k % 40).map(|j| vec![j as u16; 1 + j % 3]).collect()).collect() }
pub fn table(n: usize) -> HashMap<u64, u64> { (0..n as u64).map(|k| (k << 20, k << 30)).collect() }
pub fn couples(n: usize) -> Vec<(u32, char)> { (0..n as u32).map(|k| (k, 'é')).collect() }''')
    for nom, args in ('vides', [5000]), ('riens', [100000]), ('nombres', [100000]), ('octets', [100000]), ('arbre', [3000]), ('ensembles', [2000]), ('table', [1]), ('table', [22000]), ('table', [100000]), ('couples', [30000]), ('texte', [100000, '漢😀']), ('cles', []):
        o = m.appeler(nom, args).octets
        place = [1 << 40]
        tracemalloc.start()
        v = R.lire(o, 0, place)
        pris, pic = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert pris <= (1 << 40) - place[0] + 2000 and v == R.lire(o), (nom, args, pris, (1 << 40) - place[0])


def test_ensembles_d_ensembles():
    """Une clé qui est elle-même un ensemble ou un dictionnaire : Python n'en veut pas telle quelle."""
    r = R.compiler(GROSSE).appeler('cles')
    assert r.erreur is None and r.valeur == ({frozenset({1, 2}), frozenset()}, {((1, (2,)),): 3}, {(frozenset({4}),)})


def test_essai_qui_affiche_trop():
    m = R.compiler("""fn trop() { let t = "a".repeat(100000); (0..85).for_each(|_| print!("{t}")); println!("😀"); }
#[test] fn a() { trop() }
#[test] #[should_panic] fn b() { trop(); panic!() }
#[test] fn c() {}""", essais=True)
    a, b, c = m.essayer(memoire=64 << 20)
    assert a.erreur is None and b.erreur is None and c.erreur is None
    a, b, c = m.essayer(memoire=32 << 20)
    assert 'trop grand' in a.erreur and b.erreur is None and 'trop grand' in b.journal and c.erreur is None
    assert [r.erreur for r in m.essayer(memoire=8 << 20)] == ['mémoire épuisée (budget 8 Mo)']      # pas de quoi lancer le module


def test_deux_compilations_a_la_fois():
    """Le tuyau de l'une ne retient pas l'autre."""
    r = {}
    fils = [threading.Thread(target=lambda k=k: r.__setitem__(k, R.compiler('pub fn f() -> u64 { %d }' % k).appeler('f').valeur)) for k in range(4)]
    [f.start() for f in fils]
    [f.join() for f in fils]
    assert r == {k: k for k in range(4)}

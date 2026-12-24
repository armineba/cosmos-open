# -*- coding: utf-8 -*-
"""rustc tourne sur la machine et sait ouvrir un fichier ; ses messages en réciteraient le contenu à qui a lancé le programme : un agent trompé par ce qu'il lit, ou l'inconnu dont le juge rejoue
le colis. Trois barrières, chacune éprouvée ici sans les deux autres : le filtre d'avant rustc, l'enclos de Linux, et le contrôle de ce que rustc a lu."""
import json
import os
import subprocess
import sys

import pytest

NOYAU = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'noyau')
sys.path[:0] = [d for d in (NOYAU, os.path.join(NOYAU, 'rust')) if d not in sys.path]
import rust_noyau as R

try:
    R.outils()
except R.RustAbsent as e:
    pytest.skip(str(e), allow_module_level=True)

SECRET = 'JETON_ANODIN_4217 valeur = un'
F = '\npub fn f() -> i64 { 1 }\n'
# nom : source. « @ » : le fichier visé. Une étoile : le filtre laisse passer, et seul ce que rustc a lu le dit
DETOURS = {
    'include_str!': 'pub const A: &str = include_str!("@");', 'include_bytes!': 'pub const A: &[u8] = include_bytes!("@");', 'include!': 'include!("@");',
    'chemin en morceaux': 'compile_error!(include_str!(concat!("@", "")));', 'texte d\'un attribut': '#[doc = include_str!("@")]', 'attribut du programme': '#![doc = include_str!("@")]',
    'mod et path': '#[path = "@"] mod x;', 'mod voisin': 'mod voisin;', 'mod dans un mod': '#[path = "/"] mod a { #[path = "@"] mod x; }',
    'include renommé': 'use std::include as z;\nz!("@");', 'include_str renommé': 'use std::include_str as z;\ncompile_error!(z!("@"));', 'include renommé dans une liste': 'use std::{vec, include as z};\nz!("@");',
    'include donné à une macro': 'macro_rules! m { ($($e:ident)*) => { $($e)* !("@"); } }\nm!(include);', 'include dans une règle': 'macro_rules! m { ($e:tt) => { m!(include $e); }; ($a:ident $e:tt) => { $a $e ("@"); } }\nm!(!);',
    'mod x { } défait': 'macro_rules! a { ($m:tt $n:ident { }) => { #[path = "@"] $m $n; } }\na!{ mod x { } }', 'path et mod donnés': 'macro_rules! m { ($a:tt $b:tt) => { #[$a = "@"] $b k; } }\nm!(path mod);',
    'mod x { } défait par une règle': 'macro_rules! k { ($m:tt $n:ident { }) => { #[path = "@"] $m $n; } }\nmacro_rules! w { ($x:ident $b:tt) => { $x $b { mod y { } } } }\nw!(k !);',
    'nom fabriqué, include': 'macro_rules! m { ($a:ident $b:ident) => { ${concat($a, $b)}!("@"); } }\nm!(incl ude);', 'nom fabriqué, include_str': 'macro_rules! m { ($a:ident $b:ident) => { compile_error!(${concat($a, $b)}!("@")); } }\nm!(inc lude_str);',
    'première ligne sautée, include_str': '#!/*\ncompile_error!(include_str!("@"));\n// */', 'première ligne sautée, mod': '#!/*\n#[path = "@"] mod x;\n// */', 'première ligne sautée, panique': '#!/*\nconst _: () = panic!(include_str!("@"));\n// */',
    'marque de début': '\ufeff#!/*\ncompile_error!(include_str!("@"));\n// */', 'blanc de Rust': 'include\u200e!("@");', 'blanc de Rust, mod': '#[path = "@"] mod\u2028x\u200e;', 'mot collé à un signe': 'const A: i64 = 3; ²include!("@");', 'faute de signe': '²compile_error!(include_str!("@"));', 'faute de signe, mod': '#[path = "@"] mod x; ²',
    'faute de signe, règle': '²compile_error!(include_str!("@"));\nmacro_rules! m { (a) => { 1 } }\npub fn g() { m!(b); }',
    'texte mal coupé': 'macro_rules! v { ($($t:tt)*) => {} }\nv!(""r"\\" "); compile_error!(include_str!("@")); v!("");', 'texte brut mal coupé': 'macro_rules! v { ($($t:tt)*) => {} }\nv!(1e+r"\\" "); compile_error!(include_str!("@")); v!("");',
    'durée de vie collée à un texte': 'macro_rules! m { ($l:lifetime $s:literal $($t:tt)*) => { $($t)* } }\nm!(\'r"\\"" compile_error!(include_str!("@")); );', 'première ligne et guillemet': '#!/usr/bin/env "\ncompile_error!(include_str!("@"));',
    'macro de rustc': '#[rustc_builtin_macro(include_str)]\nmacro_rules! z { ($f:expr) => {{}} }\ncompile_error!(z!("@"));', 'macro de rustc, include': '#[rustc_builtin_macro(include)]\nmacro_rules! z { ($f:expr) => {{}} }\nz!("@");',
    'macro 2': 'macro z($i:ident) { $i!("@") }\nz!(include);', 'feature': '#![feature(rustc_attrs)]\ncompile_error!(include_str!("@"));',
    'rustc arrêté, règle': 'macro_rules! m { (a) => { 1 } }\ncompile_error!(include_str!("@"));\npub fn g() { m!(b); }', 'rustc arrêté, sans fin': 'compile_error!(include_str!("@"));\nmacro_rules! m { () => { m!() } }\npub fn g() { m!() }',
    'fausse phrase de rustc': 'macro_rules! m { (a) => { 1 } }\ncompile_error!(concat!("no rules expected ", include_str!("@")));\npub fn g() { m!(b); }',
    'taille': 'pub const A: [u8; 3] = [0; include_bytes!("@").len()];', 'un signe à la fois': 'const _: () = assert!(include_bytes!("@")[0] == b\'J\');', 'accepté si': 'pub const A: u8 = include_bytes!("@")[0];',
    'debugger_visualizer': '#![debugger_visualizer(gdb_script_file = "@")]', 'debugger_visualizer caché': '#![cfg_attr(all(), debugger_visualizer(natvis_file = "@"))]',
    'bibliothèque': '#[link(name = "@", kind = "static", modifiers = "+verbatim")]\nextern "C" {}', 'bibliothèque du système': '#[link(name = "c")]\nunsafe extern "C" {}',
    'variable renommée': 'use std::env as z;\npub fn g() { compile_error!(z!("TMPDIR")) }', 'variable renommée dans une liste': 'use core::{cmp, r#env/**/as z};\npub fn g() { compile_error!(z!("TMPDIR")) }',
    'variable renommée par une macro': 'macro_rules! m { ($($t:tt)*) => { use $($t)*; } }\nm!(std::env as z);\npub fn g() { compile_error!(z!("TMPDIR")) }',
    'option_env renommé': 'use std::option_env as z;\npub const A: Option<&str> = z!("PATH");', 'variable, option_env': 'pub const A: Option<&str> = option_env!("PATH");', 'variable donnée à une macro *': 'macro_rules! m { ($a:ident) => { compile_error!($a!("TMPDIR")); } }\nm!(env);',
    'assembleur *': 'core::arch::global_asm!(".incbin \\"@\\"");'}


@pytest.fixture
def viser(tmp_path):
    """Le détour, dirigé vers un fichier qui existe : du texte, autre chose que du texte, ou le premier par « .. »."""
    (tmp_path / 'secret.txt').write_text(SECRET + '\n', encoding='utf-8')
    (tmp_path / 'dossier').mkdir()
    (tmp_path / 'octets').write_bytes(b'\xff\xfe\0JETON')
    lieux = {'secret': 'secret.txt', 'octets': 'octets', '..': 'dossier/../secret.txt'}
    return lambda nom, ou='secret': DETOURS[nom].replace('@', (str(tmp_path) + '/' + lieux[ou]).replace('\\', '/')) + F


def rendu(source, **k):
    """Tout ce qui revient à qui a lancé le programme."""
    try:
        R.compiler(source, **k)
        return 'accepté'
    except R.RustRefuse as e:
        return str(e) + json.dumps(e.erreurs, ensure_ascii=False)


def seulement(monkeypatch, *barrieres):
    if 'filtre' not in barrieres:
        monkeypatch.setattr(R, 'INTERDITS', ())
    if 'enclos' not in barrieres:
        monkeypatch.setattr(R, 'enclos', lambda: None, raising=False)
    if 'controle' not in barrieres:
        monkeypatch.setattr(R, 'controler_lectures', lambda *a: True)


@pytest.mark.parametrize('nom', [n for n in DETOURS if '*' not in n])
def test_filtre(monkeypatch, viser, nom):
    """Refusé avant que rustc soit lancé : aucun fichier n'est ouvert. Sous Windows c'est ce qui compte le plus : ouvrir « \\\\\\\\machine\\\\x » suffit à se présenter à cette machine."""
    R.enveloppe(False, 3)
    monkeypatch.setattr(R, 'lancer_borne', lambda *a, **k: pytest.fail('rustc a été lancé'))
    for essais in False, True:
        assert rendu(viser(nom), essais=essais).startswith('programme refusé, ligne ')


ETATS = 'secret', 'rien', 'dossier', 'octets', 'lien'


def selon_ce_qui_y_est(nom, lieu, par='/cible'):
    """-> {ce qu'il y a au bout du chemin : tout ce que rend le détour}. La source est la même au signe près : rustc raccourcit une ligne de plus de 140 signes, et deux chemins de longueurs différentes n'y
    laissent pas la même chose."""
    source, r = DETOURS[nom].replace('@', (str(lieu) + par).replace('\\', '/')) + F, {}
    for etat in ETATS if par == '/cible' else ETATS[:2]:
        R.effacer(str(lieu))
        (lieu / 'dossier').mkdir(parents=True)
        if etat == 'dossier':
            (lieu / 'cible').mkdir()
        elif etat == 'lien':
            (lieu / 'ailleurs').write_text(SECRET + '\n', encoding='utf-8')
            try:
                os.symlink(str(lieu / 'ailleurs'), str(lieu / 'cible'))
            except OSError:                                       # Windows le garde pour l'administrateur
                continue
        elif etat != 'rien':
            (lieu / 'cible').write_bytes(b'\xff\xfe\0JETON' if etat == 'octets' else SECRET.encode() + b'\n')
        r[etat] = rendu(source)
    return r


def rien_n_en_sort(nom, dits):
    assert not any(x in d for x in ('JETON', 'os error', 'utf-8', str(R.RUST)) for d in dits.values()), dits
    if nom not in ('assembleur *', 'feature'):                    # ceux-là, rustc les refuse lui-même
        assert len(set(dits.values())) == 1 and dits['secret'] != 'accepté', dits
    if nom.startswith('bibliothèque'):                            # la chercher ne dirait pas si le fichier existe, mais l'éditeur de liens n'a pas à la chercher
        assert dits['secret'].startswith(R.dire('lecture')), dits


@pytest.mark.parametrize('nom', DETOURS)
def test_controle_des_lectures(monkeypatch, tmp_path, nom):
    """Sans le filtre ni l'enclos, rustc ouvre le fichier. Rien n'en sort : ni un mot de lui, ni même s'il existe."""
    seulement(monkeypatch, 'controle')
    for par in '/cible', '/dossier/../cible':
        rien_n_en_sort(nom, selon_ce_qui_y_est(nom, tmp_path / 'lieu', par))


def test_controle_a_toute_longueur(monkeypatch, tmp_path):
    """Le seul détour dont rustc montre la ligne, chemin compris. Quelque part entre ces longueurs, elle passe 140 signes et rustc la raccourcit : la réponse ne dit toujours rien."""
    seulement(monkeypatch, 'controle')
    for n in range(0, 72, 8):
        rien_n_en_sort('faute de signe, règle', selon_ce_qui_y_est('faute de signe, règle', tmp_path / ('l' * (n + 1))))


@pytest.mark.skipif(sys.platform != 'linux', reason="l'enclos est une protection de Linux")
@pytest.mark.parametrize('nom', DETOURS)
def test_enclos(monkeypatch, viser, nom):
    """Sans le filtre ni le contrôle : rustc ne peut pas ouvrir le fichier."""
    if not R.enclos():
        pytest.skip('ce Linux ne sait pas enfermer un programme')
    seulement(monkeypatch, 'enclos')
    assert 'JETON' not in ''.join(rendu(viser(nom, ou)) for ou in ('secret', 'octets', '..'))


@pytest.mark.skipif(sys.platform != 'linux', reason="l'enclos est une protection de Linux")
def test_enclos_tient_un_programme(tmp_path):
    """Le programme lancé ne lit et n'écrit que là où on le lui permet ; celui qui le lance n'est pas enfermé avec lui."""
    if not R.enclos():
        pytest.skip('ce Linux ne sait pas enfermer un programme')
    d, secret = tmp_path / 'd', tmp_path / 'secret.txt'
    d.mkdir()
    secret.write_text(SECRET)
    (d / 'a').write_text('à lui')
    essai = 'cat a; echo suite > b; cat b; cat "%s"; echo dehors > "%s/c"; cat /etc/hostname /proc/self/environ' % (secret, tmp_path)
    p = R.lancer(['/bin/sh', '-c', essai], str(d), ['/bin', '/usr/bin'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    dit = p.communicate()[0].decode('utf-8', 'replace')
    assert dit.startswith('à luisuite\n') and SECRET not in dit and dit.count('Permission denied') == 4 and not (tmp_path / 'c').exists()
    assert secret.read_text() == SECRET


@pytest.mark.parametrize('panne', ['trop ancien', 'rustc ne se lance pas dedans'])
def test_enclos_absent_se_dit(monkeypatch, capfd, panne):
    """L'enclos se retirait sans un mot. Il le dit, une fois ; ni la réponse, ni la preuve, ni la marque n'en dépendent. Ailleurs que sous Linux il n'existe pas : rien à dire."""
    source, vu = 'pub fn f(x: i64) -> i64 { println!("{x}"); x + 1 }', lambda m: (lambda r: (r.valeur, r.pas, r.texte, r.empreinte, m.octets, R.marque()))(m.appeler('f', [41]))
    avec = vu(R.compiler(source))
    capfd.readouterr()
    monkeypatch.delattr(R.enclos, 'vu')
    with monkeypatch.context() as p:
        p.setattr(sys, 'platform', 'linux')
        if panne == 'trop ancien':
            p.setattr(R, 'enclore', lambda *a: False)
        else:
            p.setattr(R, 'lancer', lambda *a, **k: subprocess.Popen([sys.executable, '-c', ''], **k))
        assert [R.enclos(), R.enclos()] == [None, None]
    dit = capfd.readouterr()
    assert (dit.out, dit.err.splitlines()) == ('', [R.dire('sans_enclos')]) and dit.err.startswith('enclos absent')
    assert vu(R.compiler(source)) == avec and capfd.readouterr().err == ''
    monkeypatch.delattr(R.enclos, 'vu')
    monkeypatch.setattr(sys, 'platform', 'win32')
    assert R.enclos() is None and capfd.readouterr() == ('', '')


def test_trois_barrieres(viser):
    """Toutes ensemble, comme en vrai : la ligne de commande non plus ne dit rien."""
    for nom in ('nom fabriqué, include_str', 'première ligne sautée, include_str', 'variable renommée'):
        f = os.path.join(R.milieu()['TMPDIR'], 'essai_lectures_%d.rs' % os.getpid())
        with open(f, 'w', encoding='utf-8') as h:
            h.write(viser(nom))
        r = subprocess.run([sys.executable, os.path.join(NOYAU, 'rust', 'rust_noyau.py'), 'appeler', f, 'f'], capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
        os.remove(f)
        assert r.returncode == 1 and r.stderr in ('', R.dire('sans_enclos') + '\n') and r.stdout.startswith('programme refusé') and 'JETON' not in r.stdout and str(R.RUST) not in r.stdout


HONNETES = {
    'mots permis': 'mod a { pub fn include(x: i64) -> i64 { let include = x; include } }\npub fn f() -> i64 { let env = [1]; let link = env[0]; let path = 1; println!("{} include! mod x; {}", env[0], a::include(2)); a::include(link + path) }',
    'macro qui fait des modules': 'macro_rules! m { ($($v:vis $n:ident $x:expr),*) => { $( $v mod $n { pub mod dedans { pub fn g() -> i64 { $x } } } )* } }\nm!(pub a 1, pub b 1);\npub fn f() -> i64 { a::dedans::g() + b::dedans::g() }',
    'env dans une macro': 'macro_rules! deux { ($x:expr) => { $x + $x } }\npub fn f() -> i64 { let env = 1; deux!(env) }',
    'env converti': 'use std::cmp::max;\npub fn g(env: i64) -> f64 { let v = [0.0, env as f64]; { env as f64 + v[0] } }\npub fn f() -> i64 { use std::env; let _ = env::args; max(g(2) as i64, 1) }',
    'première ligne': '#!/usr/bin/env rustx "\nuse std::env;\npub fn f() -> i64 { let _ = env::args; 2 }',
    'attribut en tête': '#![allow(dead_code)]\nextern crate alloc;\npub extern "C" fn g() -> i64 { 2 }\npub fn f() -> i64 { g() }',
    'accents': "pub fn f() -> i64 { let été = 1; let démod = \"²\".len() as i64; 'boucle: loop { break 'boucle été + démod - 1 } }"}


@pytest.mark.parametrize('nom', HONNETES)
def test_programmes_honnetes(nom):
    assert R.compiler(HONNETES[nom]).appeler('f').valeur == 2
    assert [e.erreur for e in R.compiler(HONNETES[nom] + '\n#[test] fn t() { assert_eq!(f(), 2) }', essais=True).essayer()] == [None]


@pytest.mark.parametrize('source, dit', [
    ('pub fn f() -> i64 { let = 3; 1 }', ['expected pattern, found `=`', 'programme.rs:1:25']), ('pub fn f() -> i64 { 3 ', ['unclosed delimiter', 'programme.rs:1']),
    ('macro_rules! m { (a) => { 1 } }\npub fn f() -> i64 { m!(b) }', ['no rules expected', 'programme.rs:2:24', '2 | pub fn f() -> i64 { m!(b) }']),
    ('macro_rules! m { () => { m!() } }\npub fn f() -> i64 { m!() }', ['recursion limit reached while expanding', 'programme.rs:1:26']),
    ('macro_rules! m { (a b) => { 1 } }\npub fn f() -> i64 { m!(a) }', ['unexpected end of macro invocation', 'programme.rs:2']),
    ('pub fn f() -> i64 { println!("{}"); x }', ['1 positional argument in format string', 'cannot find value `x`'])])
def test_une_erreur_honnete_se_dit_encore(source, dit):
    vu = rendu(source)
    assert all(x in vu for x in dit) and 'autre fichier' not in vu


@pytest.mark.parametrize('blanc', ['\u2028', '\u2029', '\x85'])
def test_un_message_n_est_pas_coupe(blanc):
    """rustc écrit ces trois signes tels quels ; str.splitlines y coupait son message en deux, et la fin, prise pour un mot de la machine, était rendue sans contrôle."""
    with pytest.raises(R.RustRefuse) as e:
        R.compiler('compile_error!("a%sLLVM ERROR: out of memory");' % blanc + F)
    assert [m['message'] for m in e.value.erreurs] == ['a%sLLVM ERROR: out of memory' % blanc] and str(e.value).startswith('error: a%sLLVM' % blanc) and '"code"' not in str(e.value)


def test_editeur_de_liens(monkeypatch):
    """Il cite toute sa ligne de commande : les dossiers de la machine, et le nom de la personne avec eux."""
    vrai = R.communs
    R.enveloppe(False, 3)
    monkeypatch.setattr(R, 'communs', lambda natif: vrai(natif) + ['-C', 'link-arg=' + os.path.join(R.RUST, 'absente.o')])
    with pytest.raises(R.RustAbsent) as e:                        # le programme témoin échoue pareil : c'est la machine
        R.compiler('pub fn f() -> i64 { 1 }')
    assert "l'éditeur de liens échoue : cannot open absente.o" in str(e.value) and str(R.RUST) not in str(e.value) and os.path.dirname(R.outils()[0]) not in str(e.value)


# Ce que rustc_lexer, le découpeur de rustc, y voit : les textes et les commentaires en blanc
DECOUPES = [
    ('a /* b /* c */ d */ e // f\ng', 'a                   e     \ng'), ('x "a\\"b" y', 'x        y'), ('r"\\" z', '     z'), ('r#"a"b"# c', '         c'), ('br"\\" d', '      d'), ('cr#"a"# e', '        e'),
    ('b"a" f', '     f'), ('c"a" g', '     g'), ("b'\\'' h", '      h'), ("'a' 'b 'c' i", "    'b     i"), ("<'a, 'b>(x: &'a str)", "<'a, 'b>(x: &'a str)"), ("'\\u{41}' j", '         j'), ('\'"\' k', '    k'),
    ("''' m", '    m'), ('""r"\\" q "', '          '), ('1e+r"\\" s "', '1e+r       '), ('1r"\\" t "', '1r       '), ('0b_e+r"\\" u', '0b_e+     u'), ("r#b'v'", 'r#b   '), ("'r#a'w'", "'r#a   "), ('"a"suite x', '         x'),
    ('#!/usr/bin/env a "b\nfn f() {}', '                   \nfn f() {}'), ('#![a] "b" c', '#![a]     c'), ('#!\n[a] /* b */ c', '#!\n[a]         c'), ('\ufeffa "b" c', ' a     c'), ('a\u200e!("b") c', 'a !(   ) c'),
    ('a\u2028b', 'a b'), ('été "a" b', 'été     b'), ('1.0e5 "a"', '1.0e5    '), ('1..2 "a"', '1..2    '), ('a.0."b"', 'a.0.   '), ('/// a\nb', '     \nb'), ('/*! a */ b', '         b'), ('"a\\\nb" c', '   \n   c'),
    ("'\n' a", ' \n  a'), ("b'a'b'c' d", '         d'), ('"a""b"c', '       '), ('a//\\\nb', 'a   \nb'), ('xr"\\" o "p', 'xr        ')]


def test_nettoyer_coupe_comme_rustc():
    for source, attendu in DECOUPES:
        assert R.nettoyer(source) == attendu, source
    for source in ('a²b', "'a²b'", '"a"²', '#"a"', '#!/* a', '#! // a', '---\na', '😀', "'\u0301a", '1\u0301', 'a\ufffd'):      # là où l'on pourrait ne pas couper comme lui : refusé
        assert '\ufffd' in R.nettoyer(source), source

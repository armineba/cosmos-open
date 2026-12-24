# -*- coding: utf-8 -*-
"""Les essais que le projet Rust écrit pour sa propre bibliothèque, passés dans le noyau : un juge que nous n'avons pas écrit.

    python cosmos/noyau/rust/essais_de_rust.py [coretests] [alloctests] [std] [mot=…]          (tout : environ 3 min)

Ils sont lus dans les sources de Rust de la machine (rust-src), copiés pour le temps de la compilation. Un essai qui s'arrête doit porter
l'une des raisons de PERMIS, celles de notice.txt ; tout autre est une faute (code de sortie 1). « rand » est remplacé par le nôtre
(essais_de_rust.rs), et la graine des tris, tirée de la date, est fixée."""
import collections
import os
import re
import shutil
import sys
import time

import rust_noyau as R

ICI = os.path.dirname(os.path.abspath(__file__))
PERMIS = (('panique dans catch_unwind', r'^sort::tests::(un)?stable::(panic_|violate_ord_)', ''), ('fils', '', 'failed to spawn thread'), ('date', '', r'la date \(SystemTime\)'),
          ('banc de mesure', '', r'#\[bench\]'), ('variables et programme de la machine', r'^(test|test_self_exe_path|vars_debug|vars_os_debug|available_parallelism)$', ''),
          ('chemins en « / »', r'^test_(push|set_file_name)$', r'\\\\'), ('nom du programme', r'type_name', 'programme::'),
          ('nombre de 128 bits à virgule, pas encore dans Rust stable', r'^floats::mul_add::test_f128$', ''))
STD = ('floats/lib.rs path.rs time.rs seq-compare.rs num.rs istr.rs env.rs error.rs panic.rs eq-multidispatch.rs builtin-clone.rs volatile-fat-ptr.rs minmax-stability-issue-23687.rs '
       'slice-from-array-issue-113238.rs type-name-unsized.rs log-knows-the-names-of-variants-in-std.rs thread.rs').split()


def lire(*morceaux):
    with open(os.path.join(*morceaux), encoding='utf-8') as f:
        return f.read()


def retoucher(chemin, vieux, neuf):
    texte = lire(chemin)
    assert vieux in texte, (chemin, vieux)
    with open(chemin, 'w', encoding='utf-8', newline='\n') as f:
        f.write(texte.replace(vieux, neuf))


def lots(quoi, sources):
    """(nom, source, dossier à copier à côté d'elle)"""
    if quoi != 'std':
        yield quoi, lire(sources, quoi, 'tests', 'lib.rs'), os.path.join(sources, quoi, 'tests')
        return
    for f in STD:
        yield f, lire(sources, 'std', 'tests', f), os.path.dirname(os.path.join(sources, 'std', 'tests', f))
    for f, tete in (('map', 'hash_map::{self, HashMap}'), ('set', 'hash_set::{self, HashSet}')):
        s = lire(sources, 'std', 'src', 'collections', 'hash', f, 'tests.rs')
        s = s.replace('use crate::test_helpers::test_rng;', 'fn test_rng() -> rand_xorshift::XorShiftRng { rand::SeedableRng::seed_from_u64(7) }').replace('crate::', 'std::').replace('realstd::', 'std::')
        s = re.sub(r'(?m)^use super::(HashMap|HashSet);', '', s).replace('use super::Entry::', 'use std::collections::hash_map::Entry::').replace('super::hash_map', 'std::collections::hash_map')
        yield 'table ' + f, '#![feature(map_try_insert, try_reserve_kind, assert_matches, hashmap_internals, test, exact_size_is_empty)]\nuse std::collections::%s;\n%s' % (tete, s), None


def compiler(source, dossier, libs):
    """R.compiler, avec plusieurs fichiers, « #![feature] » permis, et des bornes plus larges."""
    vrai = R.lancer_rustc

    def lancer(d, texte, options, natif, biblio, optimiser, *_, **__):
        if dossier:
            shutil.copytree(dossier, d, dirs_exist_ok=True)
        if os.path.exists(os.path.join(d, 'sort', 'patterns.rs')):
            shutil.copytree(os.path.join(dossier, '..', 'testing'), os.path.join(d, 'testing_'), dirs_exist_ok=True)
            retoucher(os.path.join(d, 'testing', 'mod.rs'), '../../testing/', '../testing_/')
            retoucher(os.path.join(d, 'sort', 'patterns.rs'), '.unwrap_or_else(rand_root_seed)', '.unwrap_or(20261222)')
        options = [x for x in options if not x.startswith('-Zallow-features')]      # ces essais-là se servent de tout
        return vrai(d, texte, options + ['-A', 'warnings'], natif, biblio, optimiser, True, '2024')
    avant = R.CALCUL, R.MEMOIRE, R.INTERDITS, R.controler_lectures, vrai
    try:
        R.CALCUL, R.MEMOIRE, R.INTERDITS, R.controler_lectures, R.lancer_rustc = 900, 6 << 30, (), lambda *a: True, lancer
        return R.compiler(source, libs, essais=True, edition='2024')
    finally:
        R.CALCUL, R.MEMOIRE, R.INTERDITS, R.controler_lectures, R.lancer_rustc = avant


def principal(args):
    mot = next((a[4:] for a in args if a.startswith('mot=')), None)
    quoi = [a for a in args if not a.startswith('mot=')] or ['coretests', 'alloctests', 'std']
    sources = os.path.join(os.path.dirname(os.path.dirname(R.outils()[0])), 'lib', 'rustlib', 'src', 'rust', 'library')
    rand, xorshift = lire(ICI, 'essais_de_rust.rs').split('// ===\n')
    rand = R.bibliotheque(rand, 'rand')
    communs = R.communs
    R.communs = lambda natif: communs(natif) + ['--extern', 'rand=' + rand, '-L', os.path.dirname(rand)]
    try:
        libs = {'rand': rand, 'rand_xorshift': R.bibliotheque(xorshift, 'rand_xorshift')}
    finally:
        R.communs = communs
    tous, permis, fautes = collections.Counter(), collections.Counter(), 0
    for lot in quoi:
        for nom, source, dossier in lots(lot, sources):
            debut = time.monotonic()
            rs = compiler(source, dossier, libs).essayer(pas=10 ** 11, memoire=1 << 30, seulement=mot)
            n = collections.Counter('ignorés' if r.valeur == 'ignoré' else 'arrêtés' if r.erreur else 'réussis' for r in rs)
            tous.update(n)
            print('%-42s %5d essais : %5d réussis, %3d ignorés par Rust, %3d arrêtés   (%.0f s)' % (nom, len(rs), n['réussis'], n['ignorés'], n['arrêtés'], time.monotonic() - debut), flush=True)
            for r in rs:
                if r.erreur:
                    raison = next((p for p, motif, dit in PERMIS if re.search(motif, r.nom) and re.search(dit, r.erreur)), None)
                    permis[raison] += 1
                    if raison is None:
                        fautes += 1
                        print('   FAUTE %s, ligne %s : %s' % (r.nom, r.ligne, r.erreur[:300]))
    print('%d essais : %d réussis, %d ignorés par Rust, %d arrêtés (%s), %d faute(s)' % (
        sum(tous.values()), tous['réussis'], tous['ignorés'], tous['arrêtés'], ', '.join('%s %d' % x for x in permis.most_common()), fautes))
    return 1 if fautes else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        sys.exit(principal(sys.argv[1:]))
    except R.RustAbsent as e:
        sys.exit(str(e))

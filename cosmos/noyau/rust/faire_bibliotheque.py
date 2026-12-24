# -*- coding: utf-8 -*-
"""Refait la bibliothèque standard de Rust pour le noyau (rust_noyau.py) : wasm à entiers et pointeurs de 64 bits, comme la machine.
Rust n'en publie pas de toute faite pour cette cible. Une seule fois par version de rustc, environ une minute :

    python faire_bibliotheque.py [dossier]                 # par défaut celui de rust_noyau.RUST

Il faut : rustc et ses sources (« rustup component add rust-src »), seulement lus ; cinq petites bibliothèques (0,3 Mo) que
cargo va chercher sur crates.io, aux versions et aux empreintes écrites dans le Cargo.lock de Rust : une empreinte qui diffère arrête tout,
avant d'ouvrir l'archive, et le fichier est effacé. Rien n'est installé ailleurs que dans le dossier. Aucune version « nightly » : RUSTC_BOOTSTRAP=1
suffit, comme pour la bibliothèque officielle.

Les retouches (RETOUCHES). Les premières branchent ce que cette cible jette sans rien dire : l'écriture sur la sortie standard et la sortie
d'erreur, la lecture de l'entrée standard, le code donné à process::exit, l'horloge ; elles passent par des fonctions d'enveloppe.rs,
dans le module lui-même : il n'importe toujours rien. Puis powi : la version d'origine calcule 1 / x^n, qui rend 0
là où la machine (Windows : pow) rend encore un nombre (1e16.powi(-20)) ; on passe par pow, comme elle. Enfin max et min des nombres à virgule : wasm n'a pas
d'instruction pour eux et appelait une fonction ; écrits en toutes lettres, avec la réponse du PC (maxsd) quand l'un est un NaN ou que 0.0
rencontre -0.0. Et exp, ln, log2, log10, powf, comme les fonctions f32 : la réponse de la machine presque à chaque fois, au lieu de 9 fois sur 10 (fonctions.rs).
Pour que la bibliothèque soit la même faite sous Windows ou sous Linux : les chemins des sources y sont écrits d'une seule façon (regles_de_chemins).
Pour la vitesse seulement, sans changer une réponse : trois fonctions toujours intégrées (écriture du hachage, découpe d'un texte, recherche d'un
caractère), car un appel coûte plus cher ici qu'en natif ; les octets comparés par mots de huit ; la recherche dans un arbre trié ;
la division de 128 bits par 64 ; et dans RETOUCHES_ARCHIVES, le dernier bloc de la mémoire agrandi sur place et les tables de hachage lues seize cases à la fois."""
import decimal
import glob
import hashlib
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time

import rust_noyau

ICI = os.path.dirname(os.path.abspath(__file__))
CIBLE = 'wasm64-unknown-unknown'
ARCHIVES = ('cfg-if', 'dlmalloc', 'getopts', 'hashbrown', 'rustc-demangle')
SORTIE = '''use crate::io::{self, BorrowedCursor};

unsafe extern "C" {
    fn env_ecrire(ou: i32, p: *const u8, n: usize);
    fn env_lire_entree(p: *mut u8, n: usize) -> usize;
}

pub struct Stdin;
pub struct Stdout;
pub struct Stderr;

impl Stdin {
    pub const fn new() -> Stdin {
        Stdin
    }
}

impl io::Read for Stdin {
    fn read(&mut self, o: &mut [u8]) -> io::Result<usize> {
        Ok(unsafe { env_lire_entree(o.as_mut_ptr(), o.len()) })
    }
    fn read_buf(&mut self, c: BorrowedCursor<'_>) -> io::Result<()> {
        io::default_read_buf(|o| self.read(o), c)
    }
}

impl Stdout {
    pub const fn new() -> Stdout {
        Stdout
    }
}

impl io::Write for Stdout {
    fn write(&mut self, o: &[u8]) -> io::Result<usize> {
        unsafe { env_ecrire(1, o.as_ptr(), o.len()) }
        Ok(o.len())
    }
    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

impl Stderr {
    pub const fn new() -> Stderr {
        Stderr
    }
}

impl io::Write for Stderr {
    fn write(&mut self, o: &[u8]) -> io::Result<usize> {
        unsafe { env_ecrire(2, o.as_ptr(), o.len()) }
        Ok(o.len())
    }
    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

pub const STDIN_BUF_SIZE: usize = crate::sys::io::DEFAULT_BUF_SIZE;

pub fn is_ebadf(_err: &io::Error) -> bool {
    false
}

pub fn panic_output() -> Option<impl io::Write> {
    Some(Stderr::new())
}
'''
RETOUCHES = (('std/src/sys/stdio/unsupported.rs', None, SORTIE),
             ('std/src/sys/pal/unsupported/os.rs', 'pub fn exit(_code: i32) -> ! {\n',
              'pub fn exit(code: i32) -> ! {\n    unsafe extern "C" {\n        fn env_finir(code: i32);\n    }\n    unsafe { env_finir(code) }\n'),
             ('std/src/sys/pal/unsupported/time.rs', 'pub fn now() -> Instant {\n        panic!("time not implemented on this platform")',
              'pub fn now() -> Instant {\n        unsafe extern "C" {\n            fn env_horloge() -> u64;\n        }\n        Instant(Duration::from_nanos(unsafe { env_horloge() }))'),
             ('std/src/sys/pal/unsupported/time.rs', 'pub fn now() -> SystemTime {\n        panic!("time not implemented on this platform")',
              'pub fn now() -> SystemTime {\n        panic!("le programme lit la date (SystemTime), qui n\'existe pas dans le noyau : la lui passer en argument")'),
             ('std/src/sys/thread/unsupported.rs', 'pub fn sleep(_dur: Duration) {\n    panic!("can\'t sleep");',
              'pub fn sleep(dur: Duration) {\n    unsafe extern "C" {\n        fn env_dormir(n: u64);\n    }\n    unsafe { env_dormir(dur.as_nanos().min(1 << 63) as u64) }'),
             ('compiler-builtins/compiler-builtins/src/float/pow.rs', '-> f32 {\n        pow(a, b)', '-> f32 {\n        crate::math::libm_math::exp::powif(a, b)'),
             ('compiler-builtins/compiler-builtins/src/float/pow.rs', '-> f64 {\n        pow(a, b)', '-> f64 {\n        crate::math::libm_math::exp::powi(a, b)'),
             ('core/src/hash/sip.rs', '    #[inline]\n    fn write(&mut self, msg: &[u8]) {\n        let length', '    #[inline(always)]\n    fn write(&mut self, msg: &[u8]) {\n        let length'),
             ('core/src/str/iter.rs', "    #[inline]\n    fn next(&mut self) -> Option<&'a str> {\n        if self.finished", "    #[inline(always)]\n    fn next(&mut self) -> Option<&'a str> {\n        if self.finished"),
             ('core/src/str/pattern.rs', '    #[inline]\n    fn next_match(&mut self) -> Option<(usize, usize)> {\n        loop {\n            // get the haystack after',
              '    #[inline(always)]\n    fn next_match(&mut self) -> Option<(usize, usize)> {\n        loop {\n            // get the haystack after'),
             *(('core/src/num/%s.rs' % t, 'intrinsics::%snum%s(self, other)' % (m, t),
                'if intrinsics::is_val_statically_known(other) && !other.is_nan() {\n            if %s { self } else { other }\n        } else {\n'
                '            let m = if %s { other } else { self };\n            if self.is_nan() { other } else { m }\n        }' % (a, b))
               for t in ('f32', 'f64') for m, a, b in (('max', 'other < self', 'self < other'), ('min', 'self < other', 'other < self'))))

# La comparaison de deux suites d'octets (« == » et tri des textes) allait octet par octet : par mots de huit, le reste en recouvrant.
RETOUCHES += (('compiler-builtins/compiler-builtins/src/mem/impls.rs', '''    let mut i = 0;
    while i < n {
        let a = *s1.wrapping_add(i);
''', '''    #[inline(always)]
    unsafe fn mot(p: *const u8) -> u64 {
        p.cast::<u64>().read_unaligned()
    }
    #[inline(always)]
    fn ecart(a: u64, b: u64) -> c_int {
        let d = (a ^ b).trailing_zeros() & 56;
        c_int::from((a >> d) as u8) - c_int::from((b >> d) as u8)
    }
    if n >= 8 {
        let mut i = 0;
        loop {
            let (a, b) = (mot(s1.wrapping_add(i)), mot(s2.wrapping_add(i)));
            if a != b {
                return ecart(a, b);
            }
            i += 8;
            if n - i < 8 {
                if i == n {
                    return 0;
                }
                i = n - 8;
            }
        }
    }
    if n >= 4 {
        #[inline(always)]
        unsafe fn bouts(p: *const u8, n: usize) -> u64 {
            u64::from(p.cast::<u32>().read_unaligned()) | u64::from(p.wrapping_add(n - 4).cast::<u32>().read_unaligned()) << 32
        }
        let (a, b) = (bouts(s1, n), bouts(s2, n));
        return if a == b { 0 } else { ecart(a, b) };
    }
    let mut i = 0;
    while i < n {
        let a = *s1.wrapping_add(i);
'''),)

# Diviser 128 bits par 64 : la machine a une instruction, wasm non, et la méthode prévue pour lui coûte trois fois plus. Par deux divisions de 64 bits
# (Knuth, « algorithme D » à deux chiffres de 32 bits) : c'est le « a * b % m » en u128. Un diviseur de plus de 64 bits garde la méthode d'origine ; partout,
# le reste vient du quotient, sans seconde division. Et f64 vers 128 bits sans décaler 128 bits d'un coup, un appel ici.
RETOUCHES += (('compiler-builtins/compiler-builtins/src/int/specialized_div_rem/mod.rs', """fn u64_by_u64_div_rem(duo: u64, div: u64) -> (u64, u64) {
    if let Some(quo) = duo.checked_div(div)
        && let Some(rem) = duo.checked_rem(div)
    {
        return (quo, rem);
    }
""", """fn u64_by_u64_div_rem(duo: u64, div: u64) -> (u64, u64) {
    if let Some(quo) = duo.checked_div(div) {
        return (quo, duo.wrapping_sub(quo.wrapping_mul(div)));
    }
"""),
              ('compiler-builtins/compiler-builtins/src/int/specialized_div_rem/mod.rs', """))]
impl_trifecta!(
    u128_div_rem,
""", """))]
impl_trifecta!(
    u128_par_128,
"""),
              ('compiler-builtins/compiler-builtins/src/int/specialized_div_rem/mod.rs', """/// Divides `duo` by `div` and returns a tuple of the quotient and the remainder.
///
/// # Safety
///
/// If the quotient does not fit in a `u64`,""", """/// Le quotient et le reste ; un diviseur de 64 bits, le cas courant, d'abord.
#[inline(always)]
pub fn u128_div_rem(duo: u128, div: u128) -> (u128, u128) {
    let (haut, bas, d) = ((duo >> 64) as u64, duo as u64, div as u64);
    if div >> 64 != 0 {
        return u128_par_128(duo, div);
    }
    let (qh, haut) = if haut < d { (0, haut) } else { u64_by_u64_div_rem(haut, d) };
    let (qb, r) = u128_par_64(haut, bas, d);
    ((qh as u128) << 64 | qb as u128, r as u128)
}

/// Le quotient et le reste de haut:bas par d, quand haut < d : le quotient tient sur 64 bits.
#[inline(always)]
fn u128_par_64(haut: u64, bas: u64, d: u64) -> (u64, u64) {
    if haut == 0 {
        return u64_by_u64_div_rem(bas, d);
    }
    // SAFETY : un seul fil, et la case n'est que lue.
    let (vu, inverse) = unsafe { (*core::ptr::addr_of!(INVERSES))[(d >> 1 & 7) as usize] };
    if vu != d {
        let q = u128_autre_diviseur(haut, bas, d);
        return (q, bas.wrapping_sub(q.wrapping_mul(d)));
    }
    // Möller et Granlund, « Improved division by invariant integers », 2011 : deux produits, puis deux corrections au plus.
    let s = d.leading_zeros();
    let (cale, h, b) = (d << s, haut << s | bas >> 1 >> (63 - s), bas << s);
    let p = (inverse as u128 * h as u128).wrapping_add((h as u128) << 64 | b as u128);
    let q = ((p >> 64) as u64).wrapping_add(1);
    let r = b.wrapping_sub(q.wrapping_mul(cale));
    let (q, r) = if r > p as u64 { (q.wrapping_sub(1), r.wrapping_add(cale)) } else { (q, r) };
    let (q, r) = if r >= cale { (q.wrapping_add(1), r - cale) } else { (q, r) };
    (q, r >> s)
}

/// Des diviseurs vus au moins deux fois, et leur inverse : calé à gauche, ⌊(2^128 - 1) / d⌋ - 2^64. VUS : le dernier diviseur de chaque case ; pour une seule division,
/// l'inverse coûterait plus qu'il ne rend.
static mut INVERSES: [(u64, u64); 8] = [(0, 0); 8];
static mut VUS: [u64; 8] = [0; 8];

/// Le quotient, par un diviseur dont l'inverse n'est pas là. À part : ce que le chemin ordinaire saute compterait dans ses pas.
#[inline(never)]
fn u128_autre_diviseur(haut: u64, bas: u64, d: u64) -> u64 {
    const BAS: u64 = 0xffff_ffff;
    let s = d.leading_zeros();
    let (cale, k) = (d << s, (d >> 1 & 7) as usize);
    // SAFETY : un seul fil, et aucune référence n'est gardée.
    unsafe {
        if VUS[k] == d {
            INVERSES[k] = (d, u128_calee(!cale, u64::MAX, cale).0);
        }
        VUS[k] = d;
    }
    if d <= BAS {
        let (q1, r) = u64_by_u64_div_rem(haut << 32 | bas >> 32, d);
        return q1 << 32 | u64_by_u64_div_rem(r << 32 | bas & BAS, d).0;
    }
    u128_calee(haut << s | bas >> 1 >> (63 - s), bas << s, cale).0
}

/// Comme u128_par_64, par un diviseur calé à gauche.
#[inline(always)]
fn u128_calee(haut: u64, bas: u64, d: u64) -> (u64, u64) {
    const BAS: u64 = 0xffff_ffff;
    // Un chiffre de 32 bits du quotient, estimé avec le haut du diviseur : trop grand de 2 au plus.
    #[inline(always)]
    fn chiffre(reste: u64, suivant: u64, d: u64) -> (u64, u64) {
        let (mut q, mut r) = u64_by_u64_div_rem(reste, d >> 32);
        while q > BAS || q * (d & BAS) > (r << 32 | suivant) {
            q -= 1;
            r += d >> 32;
            if r > BAS {
                break;
            }
        }
        (q, (reste << 32 | suivant).wrapping_sub(q.wrapping_mul(d)))
    }
    let (q1, r) = chiffre(haut, bas >> 32, d);
    let (q0, r) = chiffre(r, bas & BAS, d);
    (q1 << 32 | q0, r)
}

/// Divides `duo` by `div` and returns a tuple of the quotient and the remainder.
///
/// # Safety
///
/// If the quotient does not fit in a `u64`,"""),
              ('compiler-builtins/compiler-builtins/src/float/conv.rs', """// Conversions from floats to unsigned integers.
intrinsics! {
""", """/// La partie entière de |f|, donnée par ses bits sans le signe ; None si elle dépasse 128 bits ; 0 pour un NaN.
#[inline(always)]
fn entier_128(bits: u64) -> Option<u128> {
    let (e, m) = ((bits >> 52) as u32, bits & ((1 << 52) - 1) | 1 << 52);
    if e < 1023 || bits > 0x7ff << 52 {
        Some(0)
    } else if e <= 1075 {
        Some((m >> (1075 - e)) as u128)
    } else if e < 1023 + 128 {
        let d = e - 1075;
        let (haut, bas) = if d < 64 { (m >> (64 - d), m << d) } else { (m << (d - 64), 0) };
        Some((haut as u128) << 64 | bas as u128)
    } else {
        None
    }
}

// Conversions from floats to unsigned integers.
intrinsics! {
"""),
              ('compiler-builtins/compiler-builtins/src/float/conv.rs', """    pub extern "C" fn __fixunsdfti(f: f64) -> u128 {
        float_to_unsigned_int(f)
""", """    pub extern "C" fn __fixunsdfti(f: f64) -> u128 {
        if f.to_bits() >> 63 == 1 { 0 } else { entier_128(f.to_bits()).unwrap_or(u128::MAX) }
"""),
              ('compiler-builtins/compiler-builtins/src/float/conv.rs', """    pub extern "C" fn __fixdfti(f: f64) -> i128 {
        float_to_signed_int(f)
""", """    pub extern "C" fn __fixdfti(f: f64) -> i128 {
        let n = f.to_bits() >> 63 == 1;
        match entier_128(f.to_bits() & u64::MAX >> 1) {
            Some(x) if x >> 127 == 0 => if n { -(x as i128) } else { x as i128 },
            _ => if n { i128::MIN } else { i128::MAX },
        }
"""),)

def tables():
    """Les constantes et les deux tables de fonctions.rs, calculées avec 60 chiffres."""
    D = decimal.Decimal
    decimal.getcontext().prec = 60
    bits = lambda x: struct.unpack('<Q', struct.pack('<d', float(x)))[0]          # float(D) : le nombre le plus proche
    reel = lambda n: D(struct.unpack('<d', struct.pack('<Q', n))[0])
    fixe = lambda x, n: (x * 2 ** n).to_integral_value(decimal.ROUND_HALF_EVEN) / 2 ** n   # un multiple de 2^-n
    ln2 = D(2).ln()
    pas = fixe(ln2 / 128, 42)
    R = ln2 / 256
    noms = {'N_LN2': 128 / ln2, 'LN2_N': pas, 'LN2_N_RESTE': ln2 / 128 - pas, 'LN2': fixe(ln2, 42), 'LN2_RESTE': ln2 - fixe(ln2, 42),
         'E2': D(1) / 2 - 9 * R ** 4 / 16 / 720, 'E3': D(1) / 6, 'E4': D(1) / 24 + 3 * R ** 2 / 2 / 720, 'E5': D(1) / 120}   # le terme suivant, r^6 / 720, réparti sur les autres
    for b in 2, 10:
        v = 1 / D(b).ln()
        noms['INV_LN%d' % b], noms['INV_LN%d_RESTE' % b] = fixe(v, 25), v - fixe(v, 25)
    e, l = [], []
    for j in range(128):
        v = (ln2 * j / 128).exp()
        h = D(float(v))
        e.append((bits((v - h) / h), (bits(h) - (j << 45)) % 2 ** 64))
        a, b = (reel(0x3fe6955500000000 + (x << 45)) for x in (j, j + 1))
        inv = D(1) if a <= 1 < b else fixe(2 / (a + b), 10)
        g = fixe(-inv.ln(), 42)
        l.append((bits(inv), bits(g), bits(-inv.ln() - g), bits(-inv.ln())))
    def atan(x, n=0):                                             # la moitié de l'angle, quatre fois, puis la série
        return 2 * atan(x / (1 + (1 + x * x).sqrt()), n + 1) if n < 4 else sum((-1) ** i * x ** (2 * i + 1) / (2 * i + 1) for i in range(40))
    un = bits(1)
    c = [D(2) ** (i // 8 - 5) * (1 + (i % 8 + D('0.5')) / 8) for i in range(80)]
    a = [(un, 0, 0), *((un, bits(x), bits(atan(x))) for x in c), (0, un, bits(2 * atan(D(1))))]
    t = ''.join('const %s: f64 = f64::from_bits(0x%x);\n' % (k, bits(v)) for k, v in noms.items())
    grands = [0, 0] + [next(m - 1 for m in range(int(2 ** (64 / n)) - 1, 2 ** 33) if m ** n >= 2 ** 64) for n in range(2, 129)]   # le plus grand m tel que m^n < 2^64
    t += '#[rustfmt::skip]\nstatic PLUS_GRAND: [u64; %d] = %s;\n' % (len(grands), grands)
    for nom, x in (('EXP', e), ('LN', l), ('ATAN', a)):
        t += '#[rustfmt::skip]\nstatic %s: [[u64; %d]; %d] = [\n%s];\n' % (nom, len(x[0]), len(x), ''.join('    [%s],\n' % ', '.join('0x%x' % y for y in z) for z in x))
    return t


# exp, ln, log2, log10 et powf (f64) : les nôtres, fonctions.rs. Celles de cette bibliothèque manquent le nombre le plus proche 3 à 10 fois sur 100, la machine presque jamais.
# Et les fonctions f32, calculées en f64 : un seul arrondi à la fin, donc la réponse de la machine presque à chaque fois (tan : 13 écarts sur 100 avant, 0,02 après).
MATH = 'compiler-builtins/libm/src/math/'
with open(os.path.join(ICI, 'fonctions.rs'), encoding='utf-8') as _f:
    RETOUCHES += ((MATH + 'exp.rs', None, _f.read().replace('\r\n', '\n') + '\n' + tables()),)
RETOUCHES += (*((MATH + '%s.rs' % f, None, 'pub use super::exp::%s;\n' % f) for f in 'log log2 log10 expf logf log2f log10f tanf asinf acosf atanf atan2f sinhf coshf tanhf hypotf'.split()),
              (MATH + 'pow.rs', None, 'pub use super::exp::puissance as pow;\n'), (MATH + 'mod.rs', '\nmod exp;\n', '\npub mod exp;\n'),
              (MATH + 'powf.rs', None, 'pub fn powf(x: f32, y: f32) -> f32 {\n    super::exp::puissance_f32(x, y as f64)\n}\n'),
              (MATH + 'k_expo2.rs', 'use super::exp;\n', 'use super::exp::exp_appelee as exp;\n'), (MATH + 'expo2.rs', 'use super::{combine_words, exp};\n', 'use super::combine_words;\nuse super::exp::exp_appelee as exp;\n'),
              # la racine carrée : l'instruction de wasm, que libm ne prend que pour wasm32 (ailleurs, 300 pas de calcul sur des entiers)
              (MATH + 'sqrt.rs', 'pub fn sqrt(x: f64) -> f64 {\n', 'pub fn sqrt(x: f64) -> f64 {\n    return core::intrinsics::sqrtf64(x);\n    #[allow(unreachable_code)]\n'),
              (MATH + 'sqrt.rs', 'pub fn sqrtf(x: f32) -> f32 {\n', 'pub fn sqrtf(x: f32) -> f32 {\n    return core::intrinsics::sqrtf32(x);\n    #[allow(unreachable_code)]\n'))

# La recherche dans un arbre trié : « plus grand » d'abord, seul, au lieu d'une réponse à trois valeurs que wasm calcule en entier avant de la relire.
RETOUCHES += (('alloc/src/collections/btree/search.rs', '''            match key.cmp(k.borrow()) {
                Ordering::Greater => {}
                Ordering::Equal => return IndexResult::KV(start_index + offset),
                Ordering::Less => return IndexResult::Edge(start_index + offset),
            }
''', '''            let o = key.ordre(k.borrow());
            if o.is_gt() {
                continue;
            }
            return if o.is_eq() { IndexResult::KV(start_index + offset) } else { IndexResult::Edge(start_index + offset) };
'''),
              ('alloc/src/collections/btree/search.rs', 'use SearchResult::*;\n', '''use SearchResult::*;

/// La même réponse que cmp. Pour un couple d'entiers : le second n'est regardé que si les premiers sont égaux.
trait Ordre: Ord {
    fn ordre(&self, autre: &Self) -> Ordering;
}
impl<T: Ord + ?Sized> Ordre for T {
    #[inline(always)]
    default fn ordre(&self, autre: &Self) -> Ordering {
        self.cmp(autre)
    }
}
macro_rules! couples {
    ($($t:ty)*) => {$(
        impl Ordre for ($t, $t) {
            #[inline(always)]
            fn ordre(&self, autre: &Self) -> Ordering {
                if self.0 != autre.0 {
                    return self.0.cmp(&autre.0);
                }
                core::intrinsics::cold_path();
                self.1.cmp(&autre.1)
            }
        }
    )*};
}
couples!(i64 u64 usize i32 u32);
'''),)

# Dans une archive (rouverte à chaque fois, donc toujours depuis l'original) : (archive, fichier, vieux, neuf). Un vecteur qui grandit en bout de mémoire
# était recopié plus loin à chaque doublement ; la mémoire qui le suit lui est maintenant ajoutée, comme le fait la machine.
RETOUCHES_ARCHIVES = (('dlmalloc', 'src/dlmalloc.rs', '''            if oldsize + self.topsize <= nb {
                return ptr::null_mut();
            }
''', '''            if oldsize + self.topsize <= nb {
                let sp: *mut Segment = &mut self.seg;
                if core::arch::wasm64::memory_size(0) * DEFAULT_GRANULARITY != Segment::top(sp) as usize || !Segment::holds(sp, self.top.cast()) {
                    return ptr::null_mut();
                }
                let (tbase, tsize, _) = self.system_allocator.alloc(align_up(
                    nb - oldsize - self.topsize + self.top_foot_size() + self.malloc_alignment(),
                    DEFAULT_GRANULARITY,
                ));
                if tbase.is_null() {
                    return ptr::null_mut();
                }
                self.footprint += tsize;
                self.max_footprint = cmp::max(self.max_footprint, self.footprint);
                (*sp).size += tsize;
                let (ptr, size) = (self.top, self.topsize + tsize);
                self.init_top(ptr, size);
                if oldsize + self.topsize <= nb {
                    return ptr::null_mut();
                }
            }
'''),
                      # Les tables de hachage : seize cases regardées d'un coup, comme sur la machine, au lieu de huit ; le même fichier, ses dix fonctions x86 écrites pour wasm
                      ('hashbrown', 'src/lib.rs', '#![no_std]\n', '#![no_std]\n#![feature(simd_wasm64)]\n'),
                      ('hashbrown', 'src/control/group/mod.rs', '''        mod neon;
''', '''        mod neon;
        use neon as imp;
    } else if #[cfg(all(target_arch = "wasm64", target_feature = "simd128"))] {
        mod sse2;
        use sse2 as imp;
    } else if #[cfg(any())] {
        mod neon;
'''),
                      ('hashbrown', 'src/control/group/sse2.rs', '''#[cfg(target_arch = "x86_64")]
use core::arch::x86_64 as x86;
''', '''#[cfg(target_arch = "x86_64")]
use core::arch::x86_64 as x86;
#[cfg(target_arch = "wasm64")]
#[allow(non_camel_case_types)]
mod x86 {
    use core::arch::wasm64::*;
    pub(super) type __m128i = v128;
    #[inline(always)]
    pub(super) unsafe fn _mm_loadu_si128(p: *const v128) -> v128 {
        v128_load(p)
    }
    #[inline(always)]
    pub(super) unsafe fn _mm_load_si128(p: *const v128) -> v128 {
        v128_load(p)
    }
    #[inline(always)]
    pub(super) unsafe fn _mm_store_si128(p: *mut v128, x: v128) {
        v128_store(p, x)
    }
    #[inline(always)]
    pub(super) unsafe fn _mm_set1_epi8(x: i8) -> v128 {
        i8x16_splat(x)
    }
    #[inline(always)]
    pub(super) unsafe fn _mm_setzero_si128() -> v128 {
        i8x16_splat(0)
    }
    #[inline(always)]
    pub(super) unsafe fn _mm_cmpeq_epi8(a: v128, b: v128) -> v128 {
        i8x16_eq(a, b)
    }
    #[inline(always)]
    pub(super) unsafe fn _mm_cmpgt_epi8(a: v128, b: v128) -> v128 {
        i8x16_gt(a, b)
    }
    #[inline(always)]
    pub(super) unsafe fn _mm_or_si128(a: v128, b: v128) -> v128 {
        v128_or(a, b)
    }
    #[inline(always)]
    pub(super) unsafe fn _mm_movemask_epi8(a: v128) -> i32 {
        i8x16_bitmask(a) as i32
    }
}
'''))


def dire(*x):
    print(*x, flush=True)


def lancer(commande, **k):
    r = subprocess.run(commande, capture_output=True, text=True, encoding='utf-8', **k)
    if r.returncode:
        raise SystemExit('ÉCHEC : %s\n%s' % (' '.join(commande)[:400], (r.stderr or r.stdout)[:6000]))
    return r.stdout


def archives(verrou, d, base):
    """Les cinq archives, demandées à cargo si elles ne sont pas déjà dans d ; empreinte contrôlée avant l'ouverture. -> {nom: dossier de ses sources}."""
    os.makedirs(d, exist_ok=True)
    voulues = {}
    for nom in ARCHIVES:
        version, empreinte = re.search(r'name = "%s"\nversion = "([^"]+)"\nsource = [^\n]*\nchecksum = "([0-9a-f]{64})"' % re.escape(nom), verrou).groups()
        voulues[nom] = version, os.path.join(d, '%s-%s.crate' % (nom, version)), empreinte
    if not all(os.path.exists(f) for _, f, _ in voulues.values()):
        demander(voulues, d, base)
    ou = {}
    for nom, (version, f, empreinte) in voulues.items():
        with open(f, 'rb') as h:
            octets = h.read()
        vue = hashlib.sha256(octets).hexdigest()
        if vue != empreinte:
            os.remove(f)
            raise SystemExit("ARRÊT : %s n'a pas l'empreinte du Cargo.lock de Rust (%s attendu, %s reçu) ; fichier effacé, rien n'a été ouvert" % (f, empreinte, vue))
        dire('%-16s %-8s %7d octets, empreinte juste' % (nom, version, len(octets)))
        with tarfile.open(fileobj=io.BytesIO(octets), mode='r:gz') as t:
            t.extractall(d, filter='data')
        ou[nom] = os.path.join(d, '%s-%s' % (nom, version))
    return ou


def demander(voulues, d, base):
    """« cargo fetch » : le client du registre de Rust, dans un CARGO_HOME à nous. Rien n'est installé ni compilé."""
    dire('téléchargement par cargo, depuis crates.io (0,3 Mo) : %s' % ', '.join('%s %s' % (n, v) for n, (v, _, _) in voulues.items()))
    maison, projet = os.path.join(os.path.dirname(d), 'cargo'), os.path.join(os.path.dirname(d), 'demande')
    os.makedirs(os.path.join(projet, 'src'), exist_ok=True)
    with open(os.path.join(projet, 'src', 'lib.rs'), 'w', encoding='utf-8'):
        pass
    with open(os.path.join(projet, 'Cargo.toml'), 'w', encoding='utf-8') as f:
        f.write('[package]\nname = "demande"\nversion = "0.0.0"\nedition = "2021"\n[workspace]\n[dependencies]\n')
        f.writelines('%s = { version = "=%s", default-features = false }\n' % (n, v) for n, (v, _, _) in voulues.items())
    with open(os.path.join(projet, 'Cargo.lock'), 'w', encoding='utf-8') as f:      # cargo aussi compare à ces empreintes, avant d'ouvrir
        f.write('version = 4\n\n[[package]]\nname = "demande"\nversion = "0.0.0"\ndependencies = [%s]\n' % ', '.join('"%s"' % n for n in voulues))
        f.writelines('\n[[package]]\nname = "%s"\nversion = "%s"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "%s"\n' % (n, v, e) for n, (v, _, e) in voulues.items())
    exe = '.exe' if os.name == 'nt' else ''
    env = dict({k: v for k, v in os.environ.items() if not k.startswith(('CARGO', 'RUST'))}, CARGO_HOME=maison, RUSTC=os.path.join(base, 'bin', 'rustc' + exe), TMP=d, TEMP=d, TMPDIR=d)
    try:                                                          # --target : sans les bibliothèques propres à Windows ou à Linux
        r = subprocess.run([os.path.join(base, 'bin', 'cargo' + exe), 'fetch', '--target', CIBLE], cwd=projet, env=env, capture_output=True, text=True, encoding='utf-8')
        dit = r.stderr if r.returncode else ''
    except OSError as e:
        dit = str(e)
    for _, f, _ in voulues.values():
        for g in glob.glob(os.path.join(glob.escape(maison), 'registry', 'cache', '*', os.path.basename(f))):
            os.replace(g, f)
    manquent = [(n, v, f) for n, (v, f, _) in voulues.items() if not os.path.exists(f)]
    if manquent:
        raise SystemExit("cargo n'a pas pu les prendre%s\nAutre voie, sans réseau : poser ces fichiers dans %s puis relancer (leur empreinte sera contrôlée)\n%s" % (
            ' : ' + dit[max(dit.find('error:'), 0):].strip()[:900] if dit else '', d, '\n'.join('    %s      https://static.crates.io/crates/%s/%s-%s.crate' % (os.path.basename(f), n, n, v) for n, v, f in manquent)))


def regles_de_chemins(racines):
    """Les options qui écrivent chaque chemin comme sous Linux (« /rustc/1.93.0/core/src/num/mod.rs ») quel que soit le système : ces textes restent dans la bibliothèque, puis dans
    les programmes. rustc ne remplace que le début d'un chemin et garde le reste, « \\ » compris sous Windows : d'où une règle par dossier, finie par « / », et le reste n'est qu'un nom de fichier.
    « #[path = "../../x/mod.rs"] » garde ses « .. » dans le chemin : des règles de plus pour ce qu'il atteint. racines : {dossier: nom}."""
    regles = {}

    def poser(vu, nom, vrai):
        for d, _, _ in os.walk(vrai):
            r = os.path.relpath(d, vrai)
            regles[vu if r == '.' else os.path.join(vu, r)] = nom + '/' if r == '.' else '%s/%s/' % (nom, r.replace(os.sep, '/'))
    for racine, nom in racines.items():
        poser(racine, nom, racine)
        for d, _, fichiers in os.walk(racine):
            for x in fichiers:
                if x.endswith('.rs'):
                    with open(os.path.join(d, x), encoding='utf-8') as f:
                        for p in re.findall(r'\bpath = "((?:\.\./)+[^"]*)/[^"/]*"', f.read()):
                            poser(os.path.join(d, *p.split('/')), '%s/%s/%s' % (nom, os.path.relpath(d, racine).replace(os.sep, '/'), p), os.path.normpath(os.path.join(d, p)))
    return [x for vu in sorted(regles, key=len) for x in ('--remap-path-prefix', '%s=%s' % (vu, regles[vu]))]         # la dernière qui convient l'emporte : la plus longue


def a_change(fichier, version):
    """Une source de Rust qui n'est pas celle qu'une retouche attend : d'ordinaire, un autre rustc que celui pour lequel elles sont écrites."""
    return 'ARRÊT : %s a changé, la retouche est à revoir%s' % (fichier, '' if version == rust_noyau.RUSTC else ' : elle est écrite pour rustc %s, cette machine prend %s. %s' % (
        rust_noyau.RUSTC, version, rust_noyau.comment_faire(version)))


def principal(racine):
    debut, racine = time.time(), os.path.realpath(racine)         # l'empreinte ne doit rien garder du dossier, ni de celui d'où l'on est lancé
    try:
        base, rustc, dit = rust_noyau.rustc_de_la_machine()
    except rust_noyau.RustAbsent as e:                            # pas un PC, ou rustc ne se lance pas
        raise SystemExit(str(e)) from None
    version = re.search('release: (.*)', dit)[1]
    officielles = os.path.join(base, 'lib', 'rustlib', 'src', 'rust', 'library')
    if not os.path.exists(officielles):
        raise SystemExit('les sources de Rust %s manquent. %s' % (version, rust_noyau.comment_faire(version) if version != rust_noyau.RUSTC else 'Les prendre, puis relancer : rustup component add rust-src --toolchain ' + version))
    travail = os.path.join(racine, 'bibliotheque-%s' % version)
    src, sysroot = os.path.join(travail, 'sources'), os.path.join(racine, 'sysroot64')
    but = os.path.join(sysroot, 'lib', 'rustlib', CIBLE, 'lib')
    os.makedirs(but, exist_ok=True)
    shutil.copytree(officielles, src, dirs_exist_ok=True)         # à chaque fois : une retouche retirée depuis ne doit pas rester dans le dossier
    with open(os.path.join(src, 'Cargo.lock'), encoding='utf-8') as f:
        ou = archives(f.read().replace('\r\n', '\n'), os.path.join(travail, 'archives'), base)
    for nom, fichier, vieux, neuf in RETOUCHES_ARCHIVES:
        fichier = os.path.join(ou[nom], fichier)
        with open(fichier, encoding='utf-8') as f:
            t = f.read()
        if t.count(vieux) != 1:
            raise SystemExit(a_change(fichier, version))
        with open(fichier, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t.replace(vieux, neuf))
    faits = {}
    for fichier, vieux, neuf in RETOUCHES:                        # toujours depuis l'original : relancer ne retouche pas deux fois
        if fichier not in faits:
            with open(os.path.join(officielles, fichier), encoding='utf-8') as f:
                faits[fichier] = f.read()
        t = faits[fichier]
        if vieux is not None and t.count(vieux) != 1:
            raise SystemExit(a_change(fichier, version))
        faits[fichier] = neuf if vieux is None else t.replace(vieux, neuf)
        with open(os.path.join(src, fichier), 'w', encoding='utf-8', newline='\n') as f:
            f.write(faits[fichier])
    vide = os.path.join(travail, 'libc.rs')                       # « extern crate libc » : rien n'en est employé pour cette cible
    with open(vide, 'w', encoding='utf-8', newline='\n') as f:
        f.write('#![no_std]\n')
    noms = os.path.join(travail, 'chemins.txt')
    with open(noms, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(['--remap-path-prefix', travail + '=/rustc/travail/'] + regles_de_chemins({src: '/rustc/' + version, os.path.join(travail, 'archives'): '/rustc/archives'})))
    tmp = os.path.join(racine, 'tmp')
    os.makedirs(tmp, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(('CARGO', 'RUST'))}
    env.update(RUSTC_BOOTSTRAP='1', TMP=tmp, TEMP=tmp, TMPDIR=tmp, CFG_CARGO_FEATURES='[]', CFG_OPT_LEVEL='3', CFG_TARGET_FEATURES='[]', STD_ENV_ARCH='wasm64',
               CFG_RELEASE=version)
    if os.path.exists(os.path.join(sysroot, 'fait.txt')):         # avant de toucher à la bibliothèque : arrêtée en route, elle doit être dite manquante, pas prête
        os.remove(os.path.join(sysroot, 'fait.txt'))
    for f in os.listdir(but):
        os.remove(os.path.join(but, f))

    def compiler(nom, chemin, edition='2024', cfgs=(), externes=()):
        """externes : « nom » ou (« nom », bibliothèque), comme --extern."""
        t = time.time()
        ext = [x for e in externes for n, l in [e if isinstance(e, tuple) else (e, e)] for x in ('--extern', '%s=%s' % (n, os.path.join(but, 'lib%s.rlib' % l)))]
        lancer([rustc, '--edition', edition, '--crate-name', nom, '--crate-type', 'rlib', '--target', CIBLE, '--sysroot', sysroot, '-C', 'opt-level=3', '-C', 'panic=abort', '-C', 'target-feature=+simd128',
                '-C', 'embed-bitcode=no', '-C', 'codegen-units=1', '-C', 'debuginfo=0', *rust_noyau.SANS_AVANCE, '-C', 'metadata=noyau-' + nom, '-Zforce-unstable-if-unmarked', '--cap-lints', 'allow',
                '@' + noms, *[x for c in cfgs for x in ('--cfg', c)], *ext, '-o', os.path.join(but, 'lib%s.rlib' % nom), chemin], env=env, cwd=travail)
        dire('%-28s %5.1f s' % (nom, time.time() - t))
    s = lambda *x: os.path.join(src, *x)
    dep = ('feature="rustc-dep-of-std"',)
    coeur = ('core', 'rustc_std_workspace_core')                  # les archives demandent « core » et « alloc » sous un autre nom
    alloc = ('alloc', 'rustc_std_workspace_alloc')
    compiler('core', s('core', 'src', 'lib.rs'))
    compiler('compiler_builtins', s('compiler-builtins', 'compiler-builtins', 'src', 'lib.rs'), cfgs=(
        'feature="compiler-builtins"', 'feature="rustc-dep-of-std"', 'feature="mem"', 'feature="unstable-intrinsics"', 'intrinsics_enabled', 'arch_enabled', 'optimizations_enabled', 'f128_enabled'))
    compiler('alloc', s('alloc', 'src', 'lib.rs'))
    compiler('rustc_std_workspace_core', s('rustc-std-workspace-core', 'lib.rs'), externes=['core'])
    compiler('rustc_std_workspace_alloc', s('rustc-std-workspace-alloc', 'lib.rs'), externes=['alloc'])
    compiler('libc', vide)
    a = lambda nom: os.path.join(ou[nom], 'src', 'lib.rs')
    compiler('cfg_if', a('cfg-if'), '2018', dep, [coeur])
    compiler('rustc_demangle', a('rustc-demangle'), '2018', dep, [coeur])
    compiler('hashbrown', a('hashbrown'), '2021', dep + ('feature="nightly"', 'feature="core"', 'feature="alloc"', 'feature="rustc-internal-api"'), [coeur, alloc])
    compiler('dlmalloc', a('dlmalloc'), '2021', dep, [coeur, 'cfg_if'])
    compiler('unwind', s('unwind', 'src', 'lib.rs'), externes=['libc'])
    compiler('panic_abort', s('panic_abort', 'src', 'lib.rs'))
    compiler('std_detect', s('std_detect', 'src', 'lib.rs'))
    compiler('std', s('std', 'src', 'lib.rs'), cfgs=('backtrace_in_libstd',), externes=['core', 'alloc', 'cfg_if', 'rustc_demangle', 'hashbrown', 'dlmalloc', 'unwind', 'panic_abort', 'std_detect', 'libc', 'compiler_builtins'])
    compiler('rustc_std_workspace_std', s('rustc-std-workspace-std', 'lib.rs'), externes=['std'])
    compiler('getopts', a('getopts'), '2021', dep, [coeur, ('std', 'rustc_std_workspace_std')])
    compiler('test', s('test', 'src', 'lib.rs'), externes=['core', 'std', 'getopts', 'libc'])
    h = hashlib.sha256()
    for f in sorted(os.listdir(but)):
        with open(os.path.join(but, f), 'rb') as g:
            h.update(f.encode() + hashlib.sha256(g.read()).digest())
    with open(os.path.join(sysroot, 'fait.txt'), 'w', encoding='utf-8') as f:
        f.write('rustc %s, bibliothèque %s\n' % (version, h.hexdigest()))
    dire('bibliothèque faite en %.0f s dans %s ; empreinte %s' % (time.time() - debut, sysroot, h.hexdigest()))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    principal(sys.argv[1] if len(sys.argv) > 1 else rust_noyau.RUST)

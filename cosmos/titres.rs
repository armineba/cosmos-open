//! Les mots des titres (étapes « mots » et « richesse » de liens.py), en Rust : mêmes octets en sortie que les fonctions de même nom de liens.py,
//! qui restent la référence et le repli. Un seul fil, aucune bibliothèque, aucun fichier lu. Compilé et appelé par titres_rust.py, qui donne des
//! tableaux assez longs ; rend le nombre de valeurs écrites, -1 si quelque chose ne va pas (une longueur fausse, un indice hors d'un tableau).
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::slice::{from_raw_parts, from_raw_parts_mut};

const P: u64 = 0x9E3779B97F4A7C15;

/// Un appel de l'extérieur : une panique (indice hors d'un tableau) devient -1 au lieu d'arrêter Python.
fn garde(f: impl FnOnce() -> usize) -> i64 {
    catch_unwind(AssertUnwindSafe(f)).map_or(-1, |n| n as i64)
}

/// Pour chaque octet : 0 sépare les mots, 1 lettre ou octet hors ASCII, 2 chiffre.
const GENRE: [u8; 256] = {
    let (mut t, mut c) = ([0; 256], 0);
    while c < 256 {
        t[c] = match c as u8 {
            b'0'..=b'9' => 2,
            b'a'..=b'z' | b'A'..=b'Z' | 128..=255 => 1,
            _ => 0,
        };
        c += 1;
    }
    t
};

/// Titres simplifiés ensemble en Python : une paire d'octets à cheval sur deux titres compte à l'intérieur d'un paquet (titre coupé à 65 535
/// octets au milieu d'un caractère), pas d'un paquet à l'autre. Même découpage ici, pour les mêmes octets.
const PAQUET: usize = 50_000;

/// mots_index : majuscules accentuées (C3 80 à C3 9E) en minuscules, signes Unicode (C2 xx, E2 80 xx) en espaces. Un E2 déjà effacé par le C2
/// qui le précède ne compte plus.
fn simplifier(a: &[u8]) -> Vec<u8> {
    let (n, mut b) = (a.len(), a.to_vec());
    for p in 0..n.saturating_sub(1) {
        match a[p] {
            0xC3 if (0x80..=0x9E).contains(&a[p + 1]) && a[p + 1] != 0x97 => b[p + 1] += 32,
            0xC2 => b[p..p + 2].fill(32),
            0xE2 if a[p + 1] == 0x80 && p + 2 < n && (p == 0 || a[p - 1] != 0xC2) => b[p..p + 3].fill(32),
            _ => {}
        }
    }
    b
}

/// Case (sur « bits » bits) de chaque mot retenu d'un titre : deux octets au moins, pas seulement des chiffres.
#[inline]
fn mots(titre: &[u8], bits: u32, mut f: impl FnMut(u64)) {
    let mut i = 0;
    while i < titre.len() {
        let (debut, mut h, mut puissance, mut chiffres) = (i, 0u64, 1u64, 0);
        while i < titre.len() && GENRE[titre[i] as usize] != 0 {
            chiffres += (GENRE[titre[i] as usize] == 2) as usize;
            h = h.wrapping_add((titre[i].to_ascii_lowercase() as u64).wrapping_mul(puissance));
            puissance = puissance.wrapping_mul(P);
            i += 1;
        }
        let n = i - debut;
        if n >= 2 && chiffres < n {
            h = h.wrapping_add(n as u64);
            h = (h ^ h >> 29).wrapping_mul(0xBF58476D1CE4E5B9);
            f((h ^ h >> 32) >> (64 - bits));
        }
        i += 1;
    }
}

/// Les titres l'un après l'autre. Panique si les longueurs ne font pas le compte.
fn titres<'a>(octets: &'a [u8], longs: &'a [i64]) -> impl Iterator<Item = &'a [u8]> {
    let mut reste = octets;
    longs.iter().map(move |&n| {
        let (t, suite) = reste.split_at(usize::try_from(n).unwrap());
        reste = suite;
        t
    })
}

/// paires_titres : nombre de mots de chaque titre (255 au plus), et case << 32 | ligne pour chaque mot utile, une fois par titre.
/// utile a 2^bits cases. Ordre : titre par titre, cases croissantes dans un titre.
#[no_mangle]
pub unsafe extern "C" fn paires_titres(o: *const u8, n: usize, longs: *const i64, nt: usize, ligne: u64, utile: *const u8, bits: u32, nombre: *mut u8, k: *mut u64, place: usize) -> i64 {
    let (o, longs, utile, nombre, k) = (from_raw_parts(o, n), from_raw_parts(longs, nt), from_raw_parts(utile, 1 << bits), from_raw_parts_mut(nombre, nt), from_raw_parts_mut(k, place));
    garde(|| {
        let (mut b, mut du_titre, mut q, mut reste) = (Vec::with_capacity(n), Vec::new(), 0, o);
        for l in longs.chunks(PAQUET) {
            let (paquet, suite) = reste.split_at(usize::try_from(l.iter().sum::<i64>()).unwrap());
            b.extend(simplifier(paquet));
            reste = suite;
        }
        for (j, t) in titres(&b, longs).enumerate() {
            du_titre.clear();
            mots(t, bits, |c| du_titre.push(c << 32 | (ligne + j as u64)));
            nombre[j] = du_titre.len().min(255) as u8;
            du_titre.retain(|x| utile[(x >> 32) as usize] != 0);  // à la suite : les lectures dans la grande table se recouvrent
            du_titre.sort_unstable();
            du_titre.dedup();
            k[q..q + du_titre.len()].copy_from_slice(&du_titre);
            q += du_titre.len();
        }
        q
    })
}

/// coder_paires : (case << 32 | ligne) croissants -> écarts de lignes sur 1 à 5 octets (o, 5 par paire au plus), cases présentes (c) et
/// octets de chacune (t). Rend le nombre de cases ; le nombre d'octets va dans *ecrits.
#[no_mangle]
pub unsafe extern "C" fn coder_paires(k: *const u64, n: usize, o: *mut u8, c: *mut u32, t: *mut u32, ecrits: *mut u64) -> i64 {
    let (k, o, c, t) = (from_raw_parts(k, n), from_raw_parts_mut(o, 5 * n), from_raw_parts_mut(c, n), from_raw_parts_mut(t, n));
    garde(|| {
        let (mut q, mut nc, mut debut, mut avant) = (0, 0, 0, 0);
        for (i, &x) in k.iter().enumerate() {
            let (case, ligne) = ((x >> 32) as u32, x as u32);
            if i == 0 || case != c[nc - 1] {
                if nc > 0 {
                    t[nc - 1] = (q - debut) as u32;
                }
                c[nc] = case;
                (nc, debut, avant) = (nc + 1, q, 0);
            }
            let mut e = ligne - avant;
            while e >= 128 {
                o[q] = (e & 127) as u8;
                e >>= 7;
                q += 1;
            }
            o[q] = e as u8 | 128;
            (q, avant) = (q + 1, ligne);
        }
        if nc > 0 {
            t[nc - 1] = (q - debut) as u32;
        }
        *ecrits = q as u64;
        nc
    })
}

/// lire_morceau, l'inverse : cases, octets de chacune, écarts -> (case << 32 | ligne). « place » = longueur de k.
#[no_mangle]
pub unsafe extern "C" fn lire_morceau(c: *const u32, t: *const u32, nc: usize, o: *const u8, n: usize, k: *mut u64, place: usize) -> i64 {
    let (c, t, o, k) = (from_raw_parts(c, nc), from_raw_parts(t, nc), from_raw_parts(o, n), from_raw_parts_mut(k, place));
    garde(|| {
        let (mut q, mut p) = (0, 0);
        for (&case, &lg) in c.iter().zip(t) {
            let (mut ligne, mut e, mut rang) = (0u64, 0u64, 0);
            for &x in &o[p..p + lg as usize] {
                e |= ((x & 127) as u64) << rang;
                rang += 7;
                if x >= 128 {
                    ligne += e;
                    k[q] = (case as u64) << 32 | ligne;
                    (q, e, rang) = (q + 1, 0, 0);
                }
            }
            p += lg as usize;
        }
        q
    })
}

/// compter_titres : cases des mots de ces titres, croissantes, une fois chacune (u), et leur nombre de mots (c).
#[no_mangle]
pub unsafe extern "C" fn compter_titres(o: *const u8, n: usize, longs: *const i64, nt: usize, bits: u32, u: *mut i64, c: *mut i64, place: usize) -> i64 {
    let (o, longs, u, c) = (from_raw_parts(o, n), from_raw_parts(longs, nt), from_raw_parts_mut(u, place), from_raw_parts_mut(c, place));
    garde(|| {
        let (mut k, mut q) = (Vec::new(), 0);
        titres(o, longs).for_each(|t| mots(t, bits, |x| k.push(x as u32)));
        k.sort_unstable();
        for egaux in k.chunk_by(|a, b| a == b) {
            (u[q], c[q]) = (egaux[0] as i64, egaux.len() as i64);
            q += 1;
        }
        q
    })
}

/// richesse_titres : pour chaque titre, 2 × la somme des bits de ses mots, arrondie comme numpy (au pair), 255 au plus. table a 2^bits cases.
#[no_mangle]
pub unsafe extern "C" fn richesse_titres(o: *const u8, n: usize, longs: *const i64, nt: usize, table: *const f32, bits: u32, r: *mut u8) -> i64 {
    let (o, longs, table, r) = (from_raw_parts(o, n), from_raw_parts(longs, nt), from_raw_parts(table, 1 << bits), from_raw_parts_mut(r, nt));
    garde(|| {
        let mut du_titre = Vec::new();
        for (j, t) in titres(o, longs).enumerate() {
            du_titre.clear();
            mots(t, bits, |x| du_titre.push(x as usize));
            let s = du_titre.iter().fold(0.0, |s, &x| s + table[x] as f64);
            r[j] = (2.0 * s).round_ties_even().min(255.0) as u8;
        }
        nt
    })
}

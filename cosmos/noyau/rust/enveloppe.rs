//! Ce que rust_noyau.py ajoute autour d'un programme Rust ordinaire pour l'appeler depuis l'hôte : lire les arguments, écrire
//! le résultat, garder le message d'une panique et le texte affiché, lancer les essais un par un. Compilé une fois par cible ;
//! le programme n'en voit rien.
//!
//! Format des valeurs (petit-boutiste), une étiquette puis le contenu :
//!   i entier 8 octets · I entier 16 octets · J le même, sans signe, pour un u128 à partir de 2^127 · G entier de plus de 128 bits (longueur 4, octets), que tout type refuse · f flottant · b booléen 1 octet · s texte (longueur 4, UTF-8) · n rien
//!   l liste (nombre 4, valeurs) · t couple, triplet… (idem) · m table (nombre 4, clé et valeur en alternance, rangées par clé)
//!   u ensemble (nombre 4, valeurs rangées) · Q D O : liste d'entiers 8 octets, de flottants, d'octets (nombre 4, contenu brut)
//!   k Ok(valeur) · e Err(valeur). Some(x) s'écrit comme x, None comme n.
#![feature(test, alloc_error_hook, process_exitcode_internals)]
#![allow(static_mut_refs)]
extern crate test;

use std::collections::*;
use std::hash::{BuildHasher, Hash};
use std::rc::Rc;
use std::io::Write;
use std::process::Termination;
use std::sync::Arc;

static mut ENTREE: Vec<u8> = Vec::new();
static mut SORTIE: Vec<u8> = Vec::new();
static mut PANNE: String = String::new();
static mut TEXTE: [Vec<u8>; 2] = [Vec::new(), Vec::new()]; // sortie standard, sortie d'erreur
static mut DONNEES: Option<Vec<u8>> = None; // l'entrée standard, et ce qui en est déjà lu
static mut LU: usize = 0;
static mut A_FAIRE: Option<Box<dyn FnOnce() -> Box<dyn FnOnce()>>> = None;
static mut A_RENDRE: Option<Box<dyn FnOnce()>> = None;
static mut CHOIX: i32 = -1;
static mut MANQUE: u64 = 0;

static mut PLACE: [usize; 2] = [0; 2];

/// Rend à l'hôte l'adresse de (adresse, longueur).
fn place(ptr: *const u8, n: usize) -> *const usize {
    unsafe {
        PLACE = [ptr as usize, n];
        PLACE.as_ptr()
    }
}

/// Appelé en premier, et une seule fois : réserve n octets pour les arguments, et branche panique et affichage.
#[no_mangle]
pub extern "C" fn env_ouvrir(n: usize) -> *mut u8 {
    unsafe {
        ENTREE = vec![0; n];
        SORTIE.clear();
        brancher();
        ENTREE.as_mut_ptr()
    }
}

fn brancher() {
    std::alloc::set_alloc_error_hook(|l| unsafe { MANQUE = l.size() as u64 }); // rien à allouer ici : il n'y a plus de place
    std::panic::set_hook(Box::new(|p| {
        let m = p.payload();
        let m = m.downcast_ref::<&str>().map(|s| s.to_string()).or_else(|| m.downcast_ref::<String>().cloned()).unwrap_or_default();
        unsafe {
            PANNE = match p.location() {
                Some(l) => format!("{}\u{1}{}\u{1}{}\u{1}{}", l.file(), l.line(), l.column(), m),
                None => format!("\u{1}0\u{1}0\u{1}{m}"),
            }
        }
    }));
}

// ---- ce que la bibliothèque standard appelle (voir faire_bibliotheque.py)

/// Une écriture sur la sortie standard (1) ou d'erreur (2).
#[no_mangle]
extern "C" fn env_ecrire(ou: i32, p: *const u8, n: usize) {
    unsafe { TEXTE[(ou - 1) as usize].extend_from_slice(std::slice::from_raw_parts(p, n)) }
}

/// Une lecture de l'entrée standard. Rien n'a été donné : arrêt, plutôt qu'une entrée vide que personne n'a voulue.
#[no_mangle]
extern "C" fn env_lire_entree(p: *mut u8, n: usize) -> usize {
    unsafe {
        let Some(d) = &DONNEES else { arreter("le programme lit l'entrée standard, et l'appel n'en donne pas (entree=…)".to_string()) };
        let n = n.min(d.len() - LU);
        p.copy_from_nonoverlapping(d.as_ptr().add(LU), n);
        LU += n;
        n
    }
}

/// process::exit(code), une fois les textes en attente écrits.
#[no_mangle]
extern "C" fn env_finir(code: i32) {
    unsafe { PANNE = format!("\u{3}{code}") }
}

/// L'horloge (Instant), en nanosecondes : le nombre de pas en tient lieu, pour que le rejeu soit le même ; thread::sleep l'avance.
/// Leur corps est écrit par compteur.py ; celui-ci ne sert jamais.
#[no_mangle]
extern "C" fn env_horloge() -> u64 {
    std::process::abort()
}

#[no_mangle]
extern "C" fn env_dormir(_n: u64) {
    std::process::abort()
}

/// Réserve n octets pour l'entrée standard ; à appeler avant le calcul.
#[no_mangle]
pub extern "C" fn env_entree(n: usize) -> *mut u8 {
    unsafe { DONNEES.insert(vec![0; n]).as_mut_ptr() }
}

/// Écrit la dernière ligne d'un print! sans retour à la ligne. Appelé par l'hôte après le calcul, réussi ou non.
#[no_mangle]
pub extern "C" fn env_vider() {
    let _ = std::io::stdout().flush();
}

/// Le calcul lui-même, et lui seul : c'est ce que l'hôte chronomètre et compte.
#[no_mangle]
pub extern "C" fn env_lancer() {
    unsafe { A_RENDRE = Some(A_FAIRE.take().unwrap()()) }
}

#[no_mangle]
pub extern "C" fn env_rendre() -> *const usize {
    unsafe {
        A_RENDRE.take().unwrap()();
        place(SORTIE.as_ptr(), SORTIE.len())
    }
}

#[no_mangle]
pub extern "C" fn env_panne() -> *const usize {
    unsafe { place(PANNE.as_ptr(), PANNE.len()) }
}

/// Octets demandés par l'allocation refusée, ou 0.
#[no_mangle]
pub extern "C" fn env_manque() -> u64 {
    unsafe { MANQUE }
}

#[no_mangle]
pub extern "C" fn env_texte(ou: u32) -> *const usize {
    unsafe { place(TEXTE[ou as usize].as_ptr(), TEXTE[ou as usize].len()) }
}

// ---- appels

pub fn arguments(attendus: u32, recus: u32) -> Lecteur {
    if attendus != recus {
        arreter(format!("{attendus} arguments attendus, {recus} reçus"))
    }
    unsafe { Lecteur { o: std::mem::take(&mut ENTREE), k: 0, ou: String::new() } }
}

pub fn poser(f: impl FnOnce() -> Box<dyn FnOnce()> + 'static) {
    unsafe { A_FAIRE = Some(Box::new(f)) }
}

pub fn rendre<T: Ecrire + ?Sized>(x: &T) {
    unsafe { x.ecrire(&mut SORTIE) }
}

/// La fin de « main » : comme en natif, une erreur rendue est écrite sur la sortie d'erreur et donne un code.
pub fn terminer(r: impl Termination) {
    let code = r.report().to_i32();
    if code != 0 {
        unsafe { PANNE = format!("\u{3}{code}") }
        std::process::abort()
    }
}

/// Argument n° k, appelé nom. Une faute de type arrête l'appel avant tout calcul.
pub fn argument<T: Lire>(l: &mut Lecteur, nom: &str) -> T {
    l.ou = nom.to_string();
    match T::lire(l) {
        Ok(x) => x,
        Err(m) => arreter(format!("argument {} : {}", l.ou, m)),
    }
}

fn arreter(m: String) -> ! {
    unsafe {
        PANNE = format!("\u{2}{m}");
    }
    std::process::abort()
}

/// Tout argument est recopié : l'entrée est rendue avec le lecteur, avant le calcul, qui en reprend la mémoire.
pub struct Lecteur {
    o: Vec<u8>,
    k: usize,
    ou: String,
}

impl Lecteur {
    fn octets(&mut self, n: usize) -> &[u8] {
        self.k += n;
        &self.o[self.k - n..self.k]
    }
    fn nombre(&mut self) -> usize {
        u32::from_le_bytes(self.octets(4).try_into().unwrap()) as usize
    }
    fn voir(&self) -> u8 {
        self.o[self.k]
    }
    fn etiquette(&mut self) -> u8 {
        self.octets(1)[0]
    }
}

fn sorte(e: u8) -> &'static str {
    match e {
        b'i' | b'I' | b'J' | b'G' => "un entier",
        b'f' => "un flottant",
        b'b' => "un booléen",
        b's' => "un texte",
        b'n' => "None",
        b't' => "un couple",
        b'm' => "un dictionnaire",
        b'u' => "un ensemble",
        b'Q' => "une liste d'entiers",
        b'D' => "une liste de flottants",
        b'O' => "des octets",
        _ => "une liste",
    }
}

fn pas(voulu: &str, e: u8) -> String {
    format!("attendu : {voulu} ; reçu : {}", sorte(e))
}

pub trait Lire: Sized {
    fn lire(l: &mut Lecteur) -> Result<Self, String>;
    /// Une liste rangée d'un bloc (Q, D ou O) dont voici l'étiquette et le nombre.
    fn bloc(e: u8, _n: usize, _l: &mut Lecteur) -> Result<Vec<Self>, String> {
        Err(format!("liste d'un autre type attendue, {} reçue", sorte(e)))
    }
}

pub trait Ecrire {
    fn ecrire(&self, s: &mut Vec<u8>);
    fn liste(v: &[Self], s: &mut Vec<u8>)
    where
        Self: Sized,
    {
        s.push(b'l');
        s.extend((v.len() as u32).to_le_bytes());
        v.iter().for_each(|x| x.ecrire(s));
    }
}

fn en_bloc<const N: usize>(e: u8, v: impl ExactSizeIterator<Item = [u8; N]>, s: &mut Vec<u8>) {
    s.push(e);
    s.extend((v.len() as u32).to_le_bytes());
    v.for_each(|x| s.extend(x));
}

macro_rules! entiers {
    ($($t:ident)*) => {$(
        impl Lire for $t {
            fn lire(l: &mut Lecteur) -> Result<Self, String> {
                let v = match l.etiquette() {
                    b'i' => i64::from_le_bytes(l.octets(8).try_into().unwrap()) as i128,
                    b'I' => i128::from_le_bytes(l.octets(16).try_into().unwrap()),
                    b'J' => { let v = u128::from_le_bytes(l.octets(16).try_into().unwrap()); return v.try_into().map_err(|_| format!("{} ne tient pas dans {}", v, stringify!($t))) }
                    b'G' => return Err(format!("un entier de plus de 128 bits ne tient pas dans {}", stringify!($t))),
                    e => return Err(pas(stringify!($t), e)),
                };
                v.try_into().map_err(|_| format!("{} ne tient pas dans {}", v, stringify!($t)))
            }
            fn bloc(e: u8, n: usize, l: &mut Lecteur) -> Result<Vec<Self>, String> {
                match e {
                    b'Q' => l.octets(n * 8).chunks_exact(8).map(|c| { let v = i64::from_le_bytes(c.try_into().unwrap());
                        v.try_into().map_err(|_| format!("{} ne tient pas dans {}", v, stringify!($t))) }).collect(),
                    b'O' => l.octets(n).iter().map(|&v| v.try_into().map_err(|_| format!("{} ne tient pas dans {}", v, stringify!($t)))).collect(),
                    _ => Err(format!("liste de {} attendue, {} reçue", stringify!($t), sorte(e))),
                }
            }
        }
        impl Ecrire for $t {
            fn ecrire(&self, s: &mut Vec<u8>) {
                match i64::try_from(*self) {
                    Ok(v) => { s.push(b'i'); s.extend(v.to_le_bytes()) }
                    Err(_) => { s.push(if i128::try_from(*self).is_ok() { b'I' } else { b'J' }); s.extend((*self as i128).to_le_bytes()) }
                }
            }
            fn liste(v: &[Self], s: &mut Vec<u8>) {
                if stringify!($t) == "u8" {
                    en_bloc(b'O', v.iter().map(|&x| [x as u8]), s)
                } else if v.iter().all(|&x| i64::try_from(x).is_ok()) {
                    en_bloc(b'Q', v.iter().map(|&x| (x as i64).to_le_bytes()), s)
                } else {
                    s.push(b'l');
                    s.extend((v.len() as u32).to_le_bytes());
                    v.iter().for_each(|x| x.ecrire(s));
                }
            }
        }
    )*};
}
entiers!(i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize);

macro_rules! flottants {
    ($($t:ident)*) => {$(
        impl Lire for $t {
            fn lire(l: &mut Lecteur) -> Result<Self, String> {
                match l.etiquette() {
                    b'f' => Ok(f64::from_le_bytes(l.octets(8).try_into().unwrap()) as $t),
                    b'i' => Ok(i64::from_le_bytes(l.octets(8).try_into().unwrap()) as $t),
                    e => Err(pas(stringify!($t), e)),
                }
            }
            fn bloc(e: u8, n: usize, l: &mut Lecteur) -> Result<Vec<Self>, String> {
                match e {
                    b'D' => Ok(l.octets(n * 8).chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap()) as $t).collect()),
                    b'Q' => Ok(l.octets(n * 8).chunks_exact(8).map(|c| i64::from_le_bytes(c.try_into().unwrap()) as $t).collect()),
                    _ => Err(format!("liste de {} attendue, {} reçue", stringify!($t), sorte(e))),
                }
            }
        }
        impl Ecrire for $t {
            fn ecrire(&self, s: &mut Vec<u8>) {
                s.push(b'f');
                s.extend((*self as f64).to_le_bytes());
            }
            fn liste(v: &[Self], s: &mut Vec<u8>) {
                en_bloc(b'D', v.iter().map(|&x| (x as f64).to_le_bytes()), s)
            }
        }
    )*};
}
flottants!(f32 f64);

impl Lire for bool {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        match l.etiquette() {
            b'b' => Ok(l.octets(1)[0] != 0),
            e => Err(pas("bool", e)),
        }
    }
}
impl Ecrire for bool {
    fn ecrire(&self, s: &mut Vec<u8>) {
        s.extend([b'b', *self as u8]);
    }
}

impl Lire for String {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        match l.etiquette() {
            b's' => {
                let n = l.nombre();
                Ok(std::str::from_utf8(l.octets(n)).unwrap().to_string())
            }
            e => Err(pas("texte", e)),
        }
    }
}
impl Ecrire for str {
    fn ecrire(&self, s: &mut Vec<u8>) {
        s.push(b's');
        s.extend((self.len() as u32).to_le_bytes());
        s.extend(self.as_bytes());
    }
}
impl Ecrire for String {
    fn ecrire(&self, s: &mut Vec<u8>) {
        self.as_str().ecrire(s)
    }
}
impl Lire for char {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        let t = String::lire(l)?;
        let mut c = t.chars();
        match (c.next(), c.next()) {
            (Some(c), None) => Ok(c),
            _ => Err(format!("un seul caractère attendu, « {} » reçu", t.chars().take(40).collect::<String>())),
        }
    }
}
impl Ecrire for char {
    fn ecrire(&self, s: &mut Vec<u8>) {
        self.to_string().ecrire(s)
    }
}

impl<T: Lire> Lire for Vec<T> {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        match l.etiquette() {
            b'l' => {
                let n = l.nombre();
                let mut v = Vec::with_capacity(n);
                for _ in 0..n {
                    v.push(T::lire(l)?);
                }
                Ok(v)
            }
            e @ (b'Q' | b'D' | b'O') => {
                let n = l.nombre();
                T::bloc(e, n, l)
            }
            e => Err(pas("une liste", e)),
        }
    }
}
impl<T: Ecrire> Ecrire for [T] {
    fn ecrire(&self, s: &mut Vec<u8>) {
        T::liste(self, s)
    }
}
impl<T: Ecrire> Ecrire for Vec<T> {
    fn ecrire(&self, s: &mut Vec<u8>) {
        T::liste(self, s)
    }
}
impl<T: Lire, const N: usize> Lire for [T; N] {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        Vec::lire(l)?.try_into().map_err(|v: Vec<T>| format!("{} éléments attendus, {} reçus", N, v.len()))
    }
}
impl<T: Ecrire, const N: usize> Ecrire for [T; N] {
    fn ecrire(&self, s: &mut Vec<u8>) {
        T::liste(self, s)
    }
}
impl<T: Lire> Lire for VecDeque<T> {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        Vec::lire(l).map(Into::into)
    }
}
impl<T: Ecrire> Ecrire for VecDeque<T> {
    fn ecrire(&self, s: &mut Vec<u8>) {
        s.push(b'l');
        s.extend((self.len() as u32).to_le_bytes());
        self.iter().for_each(|x| x.ecrire(s));
    }
}

impl<T: Lire> Lire for Option<T> {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        if l.voir() == b'n' {
            l.k += 1;
            return Ok(None);
        }
        T::lire(l).map(Some)
    }
}
impl<T: Ecrire> Ecrire for Option<T> {
    fn ecrire(&self, s: &mut Vec<u8>) {
        match self {
            Some(x) => x.ecrire(s),
            None => s.push(b'n'),
        }
    }
}
impl<T: Ecrire, E: Ecrire> Ecrire for Result<T, E> {
    fn ecrire(&self, s: &mut Vec<u8>) {
        match self {
            Ok(x) => {
                s.push(b'k');
                x.ecrire(s)
            }
            Err(x) => {
                s.push(b'e');
                x.ecrire(s)
            }
        }
    }
}
impl Ecrire for () {
    fn ecrire(&self, s: &mut Vec<u8>) {
        s.push(b'n')
    }
}

macro_rules! a_travers {
    ($($t:ty),*) => {$(impl<T: Ecrire + ?Sized> Ecrire for $t { fn ecrire(&self, s: &mut Vec<u8>) { (**self).ecrire(s) } })*};
}
a_travers!(&T, &mut T, Box<T>, Rc<T>, Arc<T>);
impl<T: Lire> Lire for Box<T> {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        T::lire(l).map(Box::new)
    }
}
impl<T: Ecrire + ToOwned + ?Sized> Ecrire for std::borrow::Cow<'_, T> {
    fn ecrire(&self, s: &mut Vec<u8>) {
        (**self).ecrire(s)
    }
}

macro_rules! nuplets {
    ($($n:literal: $($t:ident $k:tt)*;)*) => {$(
        impl<$($t: Lire),*> Lire for ($($t,)*) {
            fn lire(l: &mut Lecteur) -> Result<Self, String> {
                match l.etiquette() {
                    e @ (b't' | b'l') => match l.nombre() {
                        $n => Ok(($($t::lire(l)?,)*)),
                        n => Err(format!("{} valeurs attendues, {} reçues ({})", $n, n, sorte(e))),
                    },
                    // un couple de deux entiers ou de deux flottants, rangé d'un bloc
                    e @ (b'Q' | b'D') => {
                        let n = l.nombre();
                        if n != $n { return Err(format!("{} valeurs attendues, {} reçues", $n, n)); }
                        let mut o = Vec::new();
                        for c in l.octets(n * 8).chunks_exact(8) { o.push(if e == b'Q' { b'i' } else { b'f' }); o.extend(c); }
                        let mut m = Lecteur { o, k: 0, ou: String::new() };
                        Ok(($($t::lire(&mut m)?,)*))
                    }
                    e => Err(pas("couple", e)),
                }
            }
        }
        impl<$($t: Ecrire),*> Ecrire for ($($t,)*) {
            fn ecrire(&self, s: &mut Vec<u8>) {
                s.push(b't');
                s.extend(($n as u32).to_le_bytes());
                $(self.$k.ecrire(s);)*
            }
        }
    )*};
}
nuplets!(1: A 0; 2: A 0 B 1; 3: A 0 B 1 C 2; 4: A 0 B 1 C 2 D 3; 5: A 0 B 1 C 2 D 3 E 4; 6: A 0 B 1 C 2 D 3 E 4 F 5;
    7: A 0 B 1 C 2 D 3 E 4 F 5 G 6; 8: A 0 B 1 C 2 D 3 E 4 F 5 G 6 H 7; 9: A 0 B 1 C 2 D 3 E 4 F 5 G 6 H 7 I 8;
    10: A 0 B 1 C 2 D 3 E 4 F 5 G 6 H 7 I 8 J 9; 11: A 0 B 1 C 2 D 3 E 4 F 5 G 6 H 7 I 8 J 9 K 10;
    12: A 0 B 1 C 2 D 3 E 4 F 5 G 6 H 7 I 8 J 9 K 10 L 11;);

/// Tables et ensembles : rangés par les octets de leur clé, pour que le résultat ne dépende pas de l'ordre interne.
fn ranger<'a, K: Ecrire + 'a, V: Ecrire + 'a>(e: u8, it: impl Iterator<Item = (&'a K, Option<&'a V>)>, s: &mut Vec<u8>) {
    let mut v: Vec<(Vec<u8>, Option<&V>)> = it
        .map(|(k, v)| {
            let mut o = Vec::new();
            k.ecrire(&mut o);
            (o, v)
        })
        .collect();
    v.sort_by(|a, b| a.0.cmp(&b.0));
    s.push(e);
    s.extend((v.len() as u32).to_le_bytes());
    for (k, v) in v {
        s.extend(k);
        if let Some(v) = v {
            v.ecrire(s)
        }
    }
}
fn table<K: Lire, V: Lire>(l: &mut Lecteur) -> Result<Vec<(K, V)>, String> {
    match l.etiquette() {
        b'm' => (0..l.nombre()).map(|_| Ok((K::lire(l)?, V::lire(l)?))).collect(),
        e => Err(pas("dictionnaire", e)),
    }
}
fn ensemble<K: Lire>(l: &mut Lecteur) -> Result<Vec<K>, String> {
    if l.voir() != b'u' {
        return Vec::lire(l);
    }
    l.k += 1;
    (0..l.nombre()).map(|_| K::lire(l)).collect()
}
impl<K: Lire + Eq + Hash, V: Lire, S: BuildHasher + Default> Lire for HashMap<K, V, S> {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        table(l).map(|v| v.into_iter().collect())
    }
}
impl<K: Ecrire, V: Ecrire, S> Ecrire for HashMap<K, V, S> {
    fn ecrire(&self, s: &mut Vec<u8>) {
        ranger(b'm', self.iter().map(|(k, v)| (k, Some(v))), s)
    }
}
impl<K: Lire + Ord, V: Lire> Lire for BTreeMap<K, V> {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        table(l).map(|v| v.into_iter().collect())
    }
}
impl<K: Ecrire, V: Ecrire> Ecrire for BTreeMap<K, V> {
    fn ecrire(&self, s: &mut Vec<u8>) {
        ranger(b'm', self.iter().map(|(k, v)| (k, Some(v))), s)
    }
}
impl<K: Lire + Eq + Hash, S: BuildHasher + Default> Lire for HashSet<K, S> {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        ensemble(l).map(|v| v.into_iter().collect())
    }
}
impl<K: Ecrire, S> Ecrire for HashSet<K, S> {
    fn ecrire(&self, s: &mut Vec<u8>) {
        ranger::<K, ()>(b'u', self.iter().map(|k| (k, None)), s)
    }
}
impl<K: Lire + Ord> Lire for BTreeSet<K> {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        ensemble(l).map(|v| v.into_iter().collect())
    }
}
impl<K: Ecrire> Ecrire for BTreeSet<K> {
    fn ecrire(&self, s: &mut Vec<u8>) {
        ranger::<K, ()>(b'u', self.iter().map(|k| (k, None)), s)
    }
}

// ---- essais : « #[test] », un par instance ; CHOIX = -1 rend leur liste

#[no_mangle]
pub extern "C" fn env_choisir(k: i32) {
    unsafe { CHOIX = k }
}

pub fn essais(tous: &[&test::TestDescAndFn]) {
    brancher();
    unsafe {
        if CHOIX < 0 {
            let l: Vec<(String, bool, i64, String)> = tous
                .iter()
                .map(|t| {
                    let (n, m) = match t.desc.should_panic {
                        test::ShouldPanic::No => (0, ""),
                        test::ShouldPanic::Yes => (1, ""),
                        test::ShouldPanic::YesWithMessage(m) => (1, m),
                    };
                    (t.desc.name.to_string(), t.desc.ignore, n, m.to_string())
                })
                .collect();
            l.ecrire(&mut SORTIE);
        } else {
            let r = match tous[CHOIX as usize].testfn {
                test::TestFn::StaticTestFn(f) => f(),
                _ => Err("un banc de mesure (#[bench]) ne se lance pas ici".to_string()),
            };
            r.ecrire(&mut SORTIE);
        }
    }
}

#[no_mangle]
pub extern "C" fn env_sortie() -> *const usize {
    unsafe { place(SORTIE.as_ptr(), SORTIE.len()) }
}

// ---- arguments empruntés : ils vivent jusqu'à la fin de l'instance, qui ne sert qu'à un appel

macro_rules! empruntes {
    ($($t:ty, $de:ty, $f:expr;)*) => {$(
        impl Lire for &'static $t { fn lire(l: &mut Lecteur) -> Result<Self, String> { <$de>::lire(l).map(|x| &*$f(x)) } }
        impl Lire for &'static mut $t { fn lire(l: &mut Lecteur) -> Result<Self, String> { <$de>::lire(l).map($f) } }
    )*};
}
empruntes!(str, String, String::leak;);
impl<T: Lire> Lire for &'static [T] {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        Vec::lire(l).map(|x| &*Vec::leak(x))
    }
}
impl<T: Lire> Lire for &'static mut [T] {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        Vec::lire(l).map(Vec::leak)
    }
}
impl<T: Lire> Lire for &'static T {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        T::lire(l).map(|x| &*Box::leak(Box::new(x)))
    }
}
impl<T: Lire> Lire for &'static mut T {
    fn lire(l: &mut Lecteur) -> Result<Self, String> {
        T::lire(l).map(|x| Box::leak(Box::new(x)))
    }
}

/// Un argument « &mut » : le programme le modifie, puis on le relit. Le résultat du programme peut encore y pointer : rien
/// n'y est plus écrit à ce moment.
pub fn deux<T: ?Sized>(x: &'static mut T) -> (&'static mut T, &'static T) {
    let p: *mut T = x;
    unsafe { (&mut *p, &*p) }
}

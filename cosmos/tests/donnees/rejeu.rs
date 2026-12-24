// Programmes du rejeu entre machines (test_rejeu_rust.py). Une ligne « //// nom : fonction arguments » commence chacun ; les arguments sont en JSON.
// Chacun est compilé seul. Ce qu'il rend et son nombre de pas sont dans rejeu_reference.json ; après une retouche : python cosmos/tests/test_rejeu_rust.py --refaire

//// collatz : f [30000]
pub fn f(n: u64) -> (u64, u32) {
    (1..n).map(|k| { let (mut x, mut t) = (k, 0); while x != 1 { x = if x % 2 == 0 { x / 2 } else { 3 * x + 1 }; t += 1; } (k, t) }).max_by_key(|x| x.1).unwrap()
}

//// crible : f [200000]
pub fn f(n: usize) -> (usize, u64) {
    let mut c = vec![true; n + 1];
    c[0] = false; c[1] = false;
    let mut i = 2;
    while i * i <= n { if c[i] { let mut j = i * i; while j <= n { c[j] = false; j += i; } } i += 1; }
    (c.iter().filter(|x| **x).count(), c.iter().enumerate().filter(|x| *x.1).map(|x| x.0 as u64).sum())
}

//// debordements : f [9223372036854775807, -7]
pub fn f(a: i64, b: i64) -> (i64, Option<i64>, (i64, bool), i64, u8, i32, u32) {
    (a.wrapping_mul(b), a.checked_add(1), a.overflowing_sub(b), a.saturating_add(9), (a as u64).leading_zeros() as u8, (b as i32).rem_euclid(5), (b as u32).rotate_left(9) ^ a.count_ones())
}

//// arrondi_entier : f [[-9, -8, -1, 0, 1, 7, 8, 9]]
pub fn f(v: Vec<i32>) -> Vec<(i32, i32, i32, i32)> {
    v.iter().map(|&x| (x / 4, x % 4, x.div_euclid(4), x >> 2)).collect()
}

//// puissance_modulaire : f [123456789012345678, 98765432109876543, 18446744073709551557]
pub fn f(mut b: u64, mut e: u64, m: u64) -> u64 {
    let mut r = 1u64;
    while e > 0 { if e & 1 == 1 { r = (r as u128 * b as u128 % m as u128) as u64; } b = (b as u128 * b as u128 % m as u128) as u64; e >>= 1; }
    r
}

//// grands_entiers : f [150]
pub fn f(n: u32) -> (String, String, i128) {
    let mut v = vec![1u32];
    for k in 2..=n { let mut r = 0u64; for x in v.iter_mut() { r += *x as u64 * k as u64; *x = (r % 1_000_000_000) as u32; r /= 1_000_000_000; } if r > 0 { v.push(r as u32); } }
    let t = v.iter().rev().enumerate().map(|(i, x)| if i == 0 { x.to_string() } else { format!("{x:09}") }).collect();
    let g = (1..34u128).product::<u128>();
    (t, format!("{:x} {}", g, g / 1_000_003), (g % 1_000_000_007) as i128 * -(n as i128))
}

//// table_parcourue : f [4000]
use std::collections::HashMap;
pub fn f(n: u64) -> (Vec<(u64, u64)>, u64) {
    let mut m: HashMap<u64, u64> = HashMap::new();
    for i in 0..n { *m.entry(i * i % 1009).or_default() += i; }
    m.retain(|k, _| k % 3 != 0);
    let mut h = 0u64;
    for (k, v) in &m { h = h.rotate_left(5) ^ (k * 31 + v); }
    (m.into_iter().take(40).collect(), h)
}

//// mots_comptes : f ["Le chat voit le chien ; le chien voit l'été, l'ÉTÉ ne voit rien. Là-bas, le chat dort"]
use std::collections::HashMap;
pub fn f(t: &str) -> (Vec<(String, usize)>, Vec<(String, usize)>) {
    let mut m = HashMap::new();
    for x in t.split(|c: char| !c.is_alphanumeric()).filter(|x| !x.is_empty()) { *m.entry(x.to_lowercase()).or_insert(0) += 1; }
    let vu: Vec<_> = m.iter().map(|(k, v)| (k.clone(), *v)).collect();
    let mut l: Vec<_> = m.into_iter().collect();
    l.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
    (vu, l)
}

//// ensembles : f [500]
use std::collections::{BTreeSet, HashSet};
pub fn f(n: i32) -> (Vec<i32>, Vec<i32>, usize) {
    let a: HashSet<i32> = (0..n).map(|x| x * 7 % 211).collect();
    let b: HashSet<i32> = (0..n).map(|x| x * 11 % 307).collect();
    (a.intersection(&b).copied().collect(), a.symmetric_difference(&b).copied().collect::<BTreeSet<_>>().into_iter().take(30).collect(), a.union(&b).count())
}

//// arbre_et_tas : f [3000]
use std::cmp::Reverse;
use std::collections::{BTreeMap, BinaryHeap};
pub fn f(n: u32) -> (Vec<(u32, Vec<u32>)>, Vec<u32>, Vec<u32>) {
    let mut a: BTreeMap<u32, Vec<u32>> = BTreeMap::new();
    let mut t = BinaryHeap::new();
    let mut x = 12345u32;
    for i in 0..n { x = x.wrapping_mul(1103515245).wrapping_add(12345); a.entry(x >> 26).or_default().push(i); t.push(Reverse(x >> 8)); if t.len() > 50 { t.pop(); } }
    let debut = a.range(10..14).map(|(k, v)| (*k, v.iter().copied().take(5).collect())).collect();
    (debut, t.clone().into_vec().into_iter().map(|x| x.0).collect(), t.into_sorted_vec().into_iter().map(|x| x.0).collect())
}

//// tris : f [2500]
pub fn f(n: u64) -> (u64, Vec<(u64, u64)>, Vec<f64>, u64) {
    let mut x = 88172645463325252u64;
    let mut h = || { x ^= x << 13; x ^= x >> 7; x ^= x << 17; x };
    let mut v: Vec<(u64, u64)> = (0..n).map(|i| (h() % 100, i)).collect();
    v.sort_by_key(|x| x.0);
    let somme = v.iter().enumerate().map(|(i, x)| i as u64 * x.1 % 977).sum();
    let mut w: Vec<f64> = (0..n).map(|_| (h() % 10007) as f64 / 7.0 - 500.0).collect();
    w.sort_by(f64::total_cmp);
    let mut u: Vec<u64> = (0..n).map(|_| h() % 50).collect();
    u.sort_unstable_by_key(|x| x % 10);
    (somme, v.into_iter().step_by(97).collect(), w.into_iter().step_by(131).collect(), u.iter().fold(7, |a, x| a * 31 % 1_000_000_007 + x))
}

//// textes : f ["Straße, ΑΣ, İstanbul, naïve, 日本語, e\u0301"]
pub fn f(t: &str) -> (String, String, String, usize, Vec<String>, Vec<u8>) {
    let mots = t.split(", ").map(|m| m.chars().rev().collect::<String>()).collect();
    (t.to_uppercase(), t.to_lowercase(), t.replace("a", "<a>"), t.chars().count(), mots, t.bytes().filter(|b| *b > 200).collect())
}

//// nombres_ecrits : f [[0.1, 0.30000000000000004, 1e21, 1e-7, 123456.789, -0.0, 5e-324, 1.7976931348623157e308, 2.5, 3.5]]
pub fn f(v: Vec<f64>) -> Vec<String> {
    v.iter().map(|x| format!("{x} {x:?} {x:.3} {x:e} {:>12.1}|{} {:08.2}", x, *x as f32, x % 1000.0)).collect()
}

//// nombres_lus : f [["3.14159265358979323846", "1e-400", "0x10", "-0", "nan", "2.2250738585072011e-308", " 7", "9007199254740993", "1e23"]]
pub fn f(v: Vec<String>) -> Vec<(Option<f64>, Option<f32>, String)> {
    v.iter().map(|x| (x.parse().ok(), x.parse().ok(), match x.parse::<i64>() { Ok(n) => n.to_string(), Err(e) => e.to_string() })).collect()
}

//// exponentielles : f [4000]
pub fn f(n: u32) -> (Vec<f64>, u64, f64) {
    let v: Vec<f64> = (0..n).map(|i| ((i as f64 * 0.37 - 700.0) * 0.9).exp()).collect();
    let l: Vec<f64> = (1..=n).map(|i| (i as f64 * 0.013).ln() + (i as f64 / 7.0).log2() * (i as f64 + 0.5).log10()).collect();
    (v.iter().step_by(400).copied().collect(), v.iter().chain(&l).fold(0u64, |a, x| a.rotate_left(7) ^ x.to_bits()), l.iter().sum())
}

//// puissances : f [3000]
pub fn f(n: i32) -> (u64, Vec<f64>) {
    let mut h = 0u64;
    let mut v = vec![];
    for i in 1..=n {
        let x = i as f64 * 0.731;
        for y in [x.powf(1.7), x.powf(-0.33), x.powi(i % 23 - 11), x.powi(3), x.powf(2.0), (1.0 + 1.0 / x).powf(x), (-x).powi(i % 7)] { h = h.rotate_left(9) ^ y.to_bits(); if i % 600 == 0 { v.push(y); } }
    }
    (h, v)
}

//// trigonometrie : f [2500]
pub fn f(n: u32) -> (u64, Vec<f64>) {
    let mut h = 0u64;
    let mut v = vec![];
    for i in 0..n {
        let x = i as f64 * 0.0173 - 20.0;
        let (s, c) = x.sin_cos();
        for y in [s, c, x.tan(), (x / 40.0).asin(), (x / 40.0).acos(), x.atan(), x.atan2(3.0), x.sinh(), x.cosh(), (x * 0.1).tanh(), x.hypot(2.5), x.cbrt(), (x * 0.01).exp_m1(), (x * 0.01).ln_1p(), x.exp2(), x.asinh(), (x / 21.0).atanh()] {
            h = h.rotate_left(11) ^ y.to_bits();
            if i % 900 == 0 { v.push(y); }
        }
    }
    (h, v)
}

//// constantes : f [3.0]
// Une fonction d'un nombre écrit dans la source : le compilateur peut la calculer d'avance ; ce ne doit pas être avec la bibliothèque de sa machine.
pub fn f(z: f64) -> (Vec<f64>, Vec<f64>, Vec<f32>) {
    let e = |x: f64| x.exp();
    let a = vec![0.3_f64.exp(), 7.77_f64.exp(), 0.777_f64.sin(), 1.234_f64.cos(), 2.345_f64.tan(), 0.61_f64.sinh(), 1.9_f64.sinh(), 2.71_f64.cosh(), 0.543_f64.tanh(), 0.217_f64.asin(), 0.871_f64.acos(), 3.3_f64.atan(),
                 2.0_f64.ln(), 1.1_f64.log2(), 1.07_f64.log10(), 0.35_f64.ln_1p(), 1.31_f64.powf(1.7), 3.7_f64.powi(7), 1.23_f64.powi(-9), 0.8_f64.atan2(0.3), 1.9_f64.cbrt(), 0.7_f64.hypot(0.33), 0.21_f64.exp_m1(), 4.4_f64.exp2(), e(1.3), e(2.6), e(5.2)];
    let mut b = vec![];
    for i in 0..8 { b.push((i as f64 * 0.7 + 0.1).sinh()); b.push((i as f64 * 0.3 + 0.2).cosh()); b.push((i as f64 + 1.06).log2()); b.push(1.07_f64.powi(i)); }
    b.push(z * 2.0_f64.ln() + 10.0_f64.ln());
    let c = vec![0.3_f32.exp(), 1.7_f32.sin(), 2.2_f32.powf(3.3), 0.9_f32.tan(), 5.5_f32.ln(), 1.21_f32.powi(9)];
    (a, b, c)
}

//// simple_precision : f [3000]
pub fn f(n: u32) -> (u64, Vec<f32>, f32) {
    let v: Vec<f32> = (0..n).map(|i| i as f32 * 0.0137 + 0.01).collect();
    let mut h = 0u64;
    for &x in &v { for y in [x.exp(), x.ln(), x.powf(1.3), x.sin(), x.tan(), x.sqrt(), x.atan2(2.0), x.tanh(), x * 1.1 - 0.7, x.powi(5)] { h = h.rotate_left(3) ^ y.to_bits() as u64; } }
    (h, v.iter().map(|x| x.exp().ln()).step_by(500).collect(), v.iter().sum())
}

//// arrondis : f [[2.5, -2.5, 0.49999999999999994, 1e300, -7.999, 4503599627370497.5]]
pub fn f(v: Vec<f64>) -> Vec<(f64, f64, f64, f64, i32, u8, f64, f64)> {
    v.iter().map(|&x| (x.round(), x.round_ties_even(), x.floor(), x.fract(), x as i32, x as u8, x.rem_euclid(3.0), x.mul_add(1.1, -0.3))).collect()
}

//// produit_scalaire : f [20000]
pub fn f(n: usize) -> (f64, f32, f64, f64) {
    let a: Vec<f64> = (0..n).map(|i| (i as f64 * 0.7).sin()).collect();
    let b: Vec<f64> = (0..n).map(|i| 1.0 / (i as f64 + 1.0)).collect();
    let c: Vec<f32> = a.iter().map(|x| *x as f32).collect();
    let s = a.iter().zip(&b).map(|(x, y)| x * y).sum();
    (s, c.iter().map(|x| x * x).sum(), a.iter().cloned().fold(f64::NEG_INFINITY, f64::max), b.windows(3).map(|w| (w[0] - 2.0 * w[1] + w[2]).abs().sqrt()).sum())
}

//// matrices : f [40]
pub fn f(n: usize) -> (f64, Vec<f64>) {
    let mut a: Vec<Vec<f64>> = (0..n).map(|i| (0..n).map(|j| 1.0 / (i + j + 1) as f64 + if i == j { 1.0 } else { 0.0 }).collect()).collect();
    let mut x: Vec<f64> = (0..n).map(|i| i as f64 % 5.0 - 2.0).collect();
    let mut det = 1.0;
    for k in 0..n {
        let p = (k..n).max_by(|&i, &j| a[i][k].abs().total_cmp(&a[j][k].abs())).unwrap();
        a.swap(k, p); x.swap(k, p);
        det *= a[k][k];
        for i in k + 1..n { let r = a[i][k] / a[k][k]; for j in k..n { let t = a[k][j]; a[i][j] -= r * t; } x[i] -= r * x[k]; }
    }
    for k in (0..n).rev() { let s: f64 = (k + 1..n).map(|j| a[k][j] * x[j]).sum(); x[k] = (x[k] - s) / a[k][k]; }
    (det, x)
}

//// mouvement : f [3000, 0.01]
pub fn f(n: usize, pas: f64) -> (Vec<f64>, f64) {
    let mut c: [[f64; 5]; 3] = [[0.0, 0.0, 0.0, 0.0, 1000.0], [10.0, 0.0, 0.0, 10.0, 1.0], [0.0, 17.0, -7.5, 0.0, 0.5]];
    for _ in 0..n {
        for i in 0..3 {
            let (mut ax, mut ay) = (0.0f64, 0.0f64);
            for j in 0..3 { if i != j { let (dx, dy) = (c[j][0] - c[i][0], c[j][1] - c[i][1]); let d = (dx * dx + dy * dy).sqrt(); ax += c[j][4] * dx / d.powi(3); ay += c[j][4] * dy / d.powi(3); } }
            c[i][2] += ax * pas; c[i][3] += ay * pas;
        }
        for x in c.iter_mut() { x[0] += x[2] * pas; x[1] += x[3] * pas; }
    }
    (c.iter().flatten().copied().collect(), c.iter().map(|x| 0.5 * x[4] * (x[2] * x[2] + x[3] * x[3])).sum())
}

//// hasard_simule : f [20000, 42]
pub fn f(n: u32, graine: u64) -> (f64, f64, f64) {
    let mut e = graine;
    let mut u = || { e = e.wrapping_add(0x9E3779B97F4A7C15); let mut z = e; z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9); z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB); (z ^ (z >> 31)) as f64 / 18446744073709551616.0 };
    let (mut s, mut c, mut dedans) = (0.0, 0.0, 0u32);
    for _ in 0..n { let (a, b) = (u().max(1e-12), u()); let g = (-2.0 * a.ln()).sqrt() * (std::f64::consts::TAU * b).cos(); s += g; c += g * g; if a * a + b * b < 1.0 { dedans += 1; } }
    (s / n as f64, (c / n as f64).sqrt(), 4.0 * dedans as f64 / n as f64)
}

//// recursion : f [18, 9]
pub fn f(n: u32, reines: usize) -> (u64, usize, String) {
    fn fib(n: u32) -> u64 { if n < 2 { n as u64 } else { fib(n - 1) + fib(n - 2) } }
    fn poser(l: usize, n: usize, c: u32, d: u32, g: u32) -> usize {
        if l == n { return 1; }
        (0..n).filter(|&k| (c >> k | d >> (l + k) | g >> (n + l - k)) & 1 == 0).map(|k| poser(l + 1, n, c | 1 << k, d | 1 << (l + k), g | 1 << (n + l - k))).sum()
    }
    fn hanoi(n: u32, a: char, b: char, c: char, t: &mut String) { if n > 0 { hanoi(n - 1, a, c, b, t); t.push(a); t.push(c); hanoi(n - 1, b, a, c, t); } }
    let mut t = String::new();
    hanoi(6, 'a', 'b', 'c', &mut t);
    (fib(n), poser(0, reines, 0, 0, 0), t)
}

//// objets : f [12]
use std::{cell::RefCell, fmt, rc::Rc};
trait Forme { fn aire(&self) -> f64; fn nom(&self) -> String { "forme".into() } }
struct Disque(f64);
#[derive(Debug, Clone, PartialEq)]
struct Rect { a: f64, b: f64 }
impl Forme for Disque { fn aire(&self) -> f64 { std::f64::consts::PI * self.0.powi(2) } }
impl Forme for Rect { fn aire(&self) -> f64 { self.a * self.b } fn nom(&self) -> String { format!("{self:?}") } }
impl fmt::Display for Disque { fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result { write!(f, "disque({:.2})", self.0) } }
struct Noeud { v: u32, fils: Vec<Rc<RefCell<Noeud>>> }
pub fn f(n: u32) -> (Vec<(String, f64)>, u32, String) {
    let l: Vec<Box<dyn Forme>> = (1..n).map(|i| if i % 3 == 0 { Box::new(Disque(i as f64)) as Box<dyn Forme> } else { Box::new(Rect { a: i as f64, b: 0.5 }) }).collect();
    let racine = Rc::new(RefCell::new(Noeud { v: 1, fils: vec![] }));
    for i in 0..n { let x = Rc::new(RefCell::new(Noeud { v: i, fils: vec![] })); racine.borrow_mut().fils.push(x.clone()); x.borrow_mut().v += 1; }
    fn somme(x: &Rc<RefCell<Noeud>>) -> u32 { let x = x.borrow(); x.v + x.fils.iter().map(somme).sum::<u32>() }
    (l.iter().map(|x| (x.nom(), x.aire())).collect(), somme(&racine), Disque(1.005).to_string())
}

//// calculatrice : f ["3 + 4 * (2 - 1.5) ^ 2 / -7 + 2 ^ 3 ^ 0.5"]
struct L<'a> { t: std::iter::Peekable<std::str::Chars<'a>> }
impl L<'_> {
    fn sauter(&mut self) -> Option<char> { while self.t.peek() == Some(&' ') { self.t.next(); } self.t.peek().copied() }
    fn somme(&mut self) -> Result<f64, String> { let mut x = self.produit()?; while let Some(c @ ('+' | '-')) = self.sauter() { self.t.next(); let y = self.produit()?; x = if c == '+' { x + y } else { x - y }; } Ok(x) }
    fn produit(&mut self) -> Result<f64, String> { let mut x = self.puissance()?; while let Some(c @ ('*' | '/')) = self.sauter() { self.t.next(); let y = self.puissance()?; x = if c == '*' { x * y } else { x / y }; } Ok(x) }
    fn puissance(&mut self) -> Result<f64, String> { let x = self.atome()?; if self.sauter() == Some('^') { self.t.next(); return Ok(x.powf(self.puissance()?)); } Ok(x) }
    fn atome(&mut self) -> Result<f64, String> {
        match self.sauter() {
            Some('-') => { self.t.next(); Ok(-self.atome()?) }
            Some('(') => { self.t.next(); let x = self.somme()?; if self.sauter() == Some(')') { self.t.next(); Ok(x) } else { Err("« ) » attendue".into()) } }
            Some(c) if c.is_ascii_digit() => { let mut s = String::new(); while let Some(c) = self.t.peek().filter(|c| c.is_ascii_digit() || **c == '.') { s.push(*c); self.t.next(); } s.parse().map_err(|e| format!("{e}")) }
            x => Err(format!("inattendu : {x:?}")),
        }
    }
}
pub fn f(t: &str) -> Vec<Result<f64, String>> { [t, "2 * (3", "1.2.3", "", "4 ^ -0.5"].iter().map(|t| L { t: t.chars().peekable() }.somme()).collect() }

//// chemins : f [60]
use std::collections::BinaryHeap;
pub fn f(n: usize) -> (Vec<u32>, usize) {
    let bords: Vec<Vec<(usize, u32)>> = (0..n * n).map(|i| { let (x, y) = (i % n, i / n); let mut v = vec![]; if x + 1 < n { v.push((i + 1, (i * 37 % 11) as u32 + 1)); } if y + 1 < n { v.push((i + n, (i * 53 % 13) as u32 + 1)); } if x > 0 { v.push((i - 1, 3)); } v }).collect();
    let (mut d, mut t, mut vus) = (vec![u32::MAX; n * n], BinaryHeap::from([(std::cmp::Reverse(0), 0)]), 0);
    d[0] = 0;
    while let Some((std::cmp::Reverse(c), i)) = t.pop() { if c > d[i] { continue; } vus += 1; for &(j, p) in &bords[i] { if c + p < d[j] { d[j] = c + p; t.push((std::cmp::Reverse(c + p), j)); } } }
    (d.into_iter().step_by(n + 1).collect(), vus)
}

//// distance_de_textes : f ["kitten sitting on the mat", "sitting kitten at the mall"]
pub fn f(a: &str, b: &str) -> (usize, String) {
    let (a, b): (Vec<char>, Vec<char>) = (a.chars().collect(), b.chars().collect());
    let mut d = vec![vec![0usize; b.len() + 1]; a.len() + 1];
    let mut l = d.clone();
    for i in 0..=a.len() { d[i][0] = i; } for j in 0..=b.len() { d[0][j] = j; }
    for i in 1..=a.len() { for j in 1..=b.len() { d[i][j] = (d[i - 1][j] + 1).min(d[i][j - 1] + 1).min(d[i - 1][j - 1] + (a[i - 1] != b[j - 1]) as usize); l[i][j] = if a[i - 1] == b[j - 1] { l[i - 1][j - 1] + 1 } else { l[i - 1][j].max(l[i][j - 1]) }; } }
    let (mut i, mut j, mut s) = (a.len(), b.len(), vec![]);
    while i > 0 && j > 0 { if a[i - 1] == b[j - 1] { s.push(a[i - 1]); i -= 1; j -= 1; } else if l[i - 1][j] >= l[i][j - 1] { i -= 1 } else { j -= 1 } }
    (d[a.len()][b.len()], s.iter().rev().collect())
}

//// empreintes : f ["un texte, puis un autre", 5000]
use std::hash::{DefaultHasher, Hash, Hasher};
pub fn f(t: &str, n: u32) -> (u64, u64, u32) {
    let mut h = DefaultHasher::new();
    (t, n, [1u8, 2, 3], Some('é')).hash(&mut h);
    let fnv = (0..n).flat_map(|i| i.to_le_bytes()).chain(t.bytes()).fold(0xcbf29ce484222325u64, |h, b| (h ^ b as u64).wrapping_mul(0x100000001b3));
    let crc = t.bytes().fold(!0u32, |mut c, b| { c ^= b as u32; for _ in 0..8 { c = if c & 1 == 1 { c >> 1 ^ 0xEDB88320 } else { c >> 1 }; } c });
    (h.finish(), fnv, !crc)
}

//// place_modifiee : f [[5, 3, 9, 1, 7], "abc"]
pub fn f(v: &mut Vec<i64>, t: &mut String) -> usize {
    v.sort(); v.dedup(); v.extend([10, 20]); v.rotate_left(2); v.retain(|x| x % 5 != 0 || *x > 5);
    t.insert(1, 'é'); t.push_str(&v.len().to_string());
    v.capacity().min(1) + t.len()
}

//// ecrits : f [5]
pub fn f(n: i32) {
    for i in 0..n { println!("{i:>3} {:<6}| {:+.2} {:#x}", i * i, i as f64 / 3.0, i * 17); }
    eprintln!("fini");
}

//// horloge : f [100000]
// Instant avance avec le nombre de pas : la même durée partout.
pub fn f(n: u64) -> (u128, u64) {
    let t = std::time::Instant::now();
    let s = (0..n).fold(1u64, |a, x| a.wrapping_mul(6364136223846793005).wrapping_add(x ^ a >> 3));
    (t.elapsed().as_nanos(), s)
}

//// arret_indice : f [[1, 2, 3], 7]
pub fn f(v: Vec<i32>, i: usize) -> i32 {
    println!("avant");
    v[i]
}

//// arret_panique : f ["12a"]
pub fn f(t: &str) -> i32 {
    t.parse::<i32>().expect("un entier était attendu")
}

//// arret_budget : f []
pub fn f() -> u64 {
    let mut x = 1u64;
    loop { x = std::hint::black_box(x.wrapping_mul(3) + 1); if x == 0 { return x; } }
}

//// edition_chemin : chemin [3, 1234]
// Lit la fausse édition de edition_essai.py : le plus court chemin, vague après vague, chaque vague annoncée d'avance.
fn mots(o: &[u8]) -> Vec<u32> { o.chunks_exact(4).map(|c| u32::from_le_bytes(c.try_into().unwrap())).collect() }
pub fn chemin(a: u32, b: u32) -> Option<Vec<u32>> {
    let mut avant = vec![u32::MAX; (cosmos::taille(1) / 4 - 1) as usize];
    avant[a as usize] = a;
    let mut vague = vec![a];
    while avant[b as usize] == u32::MAX && !vague.is_empty() {
        cosmos::prevoir(&vague.iter().map(|&x| (1, x as u64 * 4, 8)).collect::<Vec<_>>());
        let ou: Vec<_> = vague.iter().map(|&x| { let m = mots(&cosmos::lire(1, x as u64 * 4, 8)); (2, m[0] as u64 * 4, (m[1] - m[0]) as usize * 4) }).collect();
        cosmos::prevoir(&ou);
        let mut suite = vec![];
        for (&x, &(f, d, n)) in vague.iter().zip(&ou) {
            for y in mots(&cosmos::lire(f, d, n)) {
                if avant[y as usize] == u32::MAX { avant[y as usize] = x; suite.push(y); }
            }
        }
        vague = suite;
    }
    if avant[b as usize] == u32::MAX { return None; }
    let mut l = vec![b];
    while *l.last().unwrap() != a { l.push(avant[*l.last().unwrap() as usize]); }
    l.reverse();
    Some(l)
}

//// edition_arret : f [2]
// Une lecture qui dépasse la fin du fichier : le même arrêt net partout, après deux lectures bonnes.
pub fn f(fichier: u64) -> usize {
    let n = cosmos::taille(fichier);
    (0..3).map(|k| cosmos::lire(fichier, n - 200 + k * 90, 100).len()).sum()
}

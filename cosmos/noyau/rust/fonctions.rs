//! D'abord exp, ln, log2, log10 et powf en f64, à la place de ceux de la bibliothèque : le nombre le plus proche du vrai presque à chaque fois, comme la machine, et plus vite.
//! La méthode est celle des « optimized routines » d'ARM (Szabolcs Nagy ; © 2018 Arm Limited, licence MIT), récrite sans « fma », que wasm n'a pas : une table, un petit polynôme, et l'arrondi gardé à part.
//! Puis les fonctions f32, calculées en f64 et arrondies une seule fois à la fin : le nombre le plus proche, presque toujours.
//! Les tables et les constantes (EXP, LN, ATAN, E2 à E5, LN2_N…) sont calculées par faire_bibliotheque.py, avec 60 chiffres, et ajoutées à la fin.

const ENTIER: f64 = 6755399441055744.0; // 1.5 * 2^52 : ajouté, il arrondit à l'entier et le range dans les bits du bas
const BASE: u64 = 0x3fe6955500000000; // ln : la mantisse est prise entre 0,706 et 1,41, 1 au milieu d'une case de la table

/// e^(x + reste) = s * (1 + p), avec son signe ; |x| entre 2^-54 et 1024. -> (p, les bits de s, dont l'exposant peut déborder au-delà de 512, ceux de k)
#[inline(always)]
fn exp_de(x: f64, reste: f64, signe: u64) -> (f64, u64, u64) {
    let k = x * N_LN2 + ENTIER;
    let bits = k.to_bits();
    let k = k - ENTIER;
    let r = x - k * LN2_N - k * LN2_N_RESTE + reste;
    let [t, s] = EXP[(bits & 127) as usize];
    let r2 = r * r;
    (f64::from_bits(t) + r + r2 * (E2 + r * E3) + r2 * r2 * (E4 + r * E5), s.wrapping_add((bits << 45).wrapping_add(signe)), bits)
}

/// |x| entre 2^-54 et 512 : exp_de suffit, sans rien craindre
#[inline(always)]
fn ordinaire(x: f64) -> bool {
    ((x.to_bits() >> 52) as u32 & 0x7ff).wrapping_sub(0x3c9) < 0x408 - 0x3c9
}

/// e^(x + reste) pour les autres. Sous le plus petit nombre normal, « une_fois » : arrondi une seule fois (powf) ; sinon deux, comme exp sur la machine.
/// À part : ce que le chemin ordinaire saute compterait dans ses pas.
#[cold]
#[inline(never)]
fn exp_au_bord(x: f64, reste: f64, signe: u64, une_fois: bool) -> f64 {
    let un = f64::from_bits(1f64.to_bits() | signe);
    if x.is_nan() {
        return x + x;
    }
    if x.abs() < 1e-16 {
        return un * (1.0 + x);
    }
    if x > 709.79 {
        return un * f64::INFINITY;
    }
    if x < -745.14 {
        return un * 0.0;
    }
    let (p, s, k) = exp_de(x, reste, signe);
    let d = if k & 0x80000000 == 0 { 1009 } else { -1022i64 };
    let s = f64::from_bits(s.wrapping_sub((d as u64) << 52));
    let mut y = s + s * p;
    if une_fois && d < 0 && y.abs() < 1.0 {
        // Ajouter 1 amène le dernier chiffre à la place de celui du résultat ; ce qui se perd en route est gardé dans « bas ».
        let haut = un + y;
        let bas = un - haut + y + (s - y + s * p);
        y = haut + bas - un;
        if y == 0.0 {
            y = 0.0 * un;
        }
    }
    y * f64::from_bits(((1023 + d) as u64) << 52)
}

/// La même, sans la recopier : sinh et cosh ne s'en servent qu'au-delà de 709 (k_expo2 et expo2)
#[inline(never)]
pub fn exp_appelee(x: f64) -> f64 {
    exp(x)
}

pub fn exp(x: f64) -> f64 {
    if !ordinaire(x) {
        return exp_au_bord(x, 0.0, 0, false);
    }
    let (p, s, _) = exp_de(x, 0.0, 0);
    let s = f64::from_bits(s);
    s + s * p
}

/// x = 2^k * z ; z * inv = 1 + r, avec r = a + b exactement ; puis la case de la table. -> (k, a, b, [inv, -ln(inv), son reste, -ln(inv) en un nombre])
/// « pres » : a est au plus près de r, donc nul quand r l'est presque ; powf en a besoin, qui met a² à part.
#[inline(always)]
fn reduire(bits: u64, pres: bool) -> (f64, f64, f64, [u64; 4]) {
    let t = bits.wrapping_sub(BASE);
    let k = (t as i64 >> 52) as f64;
    let c = LN[(t >> 45 & 127) as usize];
    let z = bits.wrapping_sub(t & 0xfff << 52);
    let (inv, haut) = (f64::from_bits(c[0]), f64::from_bits(if pres { z.wrapping_add(1 << 31) } else { z } & !0xffff_ffff));
    (k, haut * inv - 1.0, (f64::from_bits(z) - haut) * inv, c)
}

/// ln(x) en deux nombres à ajouter, le second bien plus petit ; Err : la réponse, la même pour toutes les bases (0, infini, NaN).
#[inline(always)]
fn ln_en_deux(x: f64) -> Result<(f64, f64), f64> {
    let mut bits = x.to_bits();
    if bits.wrapping_sub(1 << 52) >= (0x7ff << 52) - (1 << 52) {
        if x == 0.0 {
            return Err(f64::NEG_INFINITY);
        }
        if x.is_nan() || x == f64::INFINITY {
            return Err(x + x);
        }
        if x < 0.0 {
            return Err((x - x) / 0.0);
        }
        bits = (x * 4503599627370496.0).to_bits().wrapping_sub(52 << 52);
    }
    let (k, a, b, c) = reduire(bits, false);
    let r = a + b;
    let w = k * LN2 + f64::from_bits(c[1]);
    let hi = w + r;
    let lo = w - hi + r + (k * LN2_RESTE + f64::from_bits(c[2]) + (a - r + b));
    let r2 = r * r;
    let p = r * r2 * (1.0 / 3.0 - r * 0.25 + r2 * (0.2 - r * (1.0 / 6.0) + r2 * (1.0 / 7.0 - r * 0.125)));
    Ok((hi, lo + (r2 * -0.5 + p)))
}

pub fn log(x: f64) -> f64 {
    match ln_en_deux(x) {
        Ok((hi, lo)) => hi + lo,
        Err(y) => y,
    }
}

/// ln(x) / ln(base), l'inverse de ln(base) donné en deux nombres, le premier sur 26 bits : ses produits avec une moitié de ln(x) sont exacts.
#[inline(always)]
fn autre_base(x: f64, inv: f64, inv_reste: f64) -> f64 {
    match ln_en_deux(x) {
        Ok((hi, lo)) => {
            let l = hi + lo;
            let reste = hi - l + lo;
            let haut = f64::from_bits(l.to_bits() & !0x7ff_ffff);
            haut * inv + ((l - haut + reste) * inv + l * inv_reste)
        }
        Err(y) => y,
    }
}

pub fn log2(x: f64) -> f64 {
    autre_base(x, INV_LN2, INV_LN2_RESTE)
}

pub fn log10(x: f64) -> f64 {
    autre_base(x, INV_LN10, INV_LN10_RESTE)
}

/// x^y par un produit d'entiers : x court, y entier ou demi-entier entre 1,5 et 64. Le nombre juste même quand il tombe au milieu de deux autres (17^13, 9^1,5).
/// NaN : le produit passe 64 bits, ou x ne s'y prête pas ; c'est à la méthode générale. (Un appel, pas une copie : ce qui peut être sauté compte dans les pas.)
#[inline(never)]
fn produit(mut x: f64, y: f64) -> f64 {
    let mut n = y as u32;
    if x == -1.0 && n as f64 == y {
        return if n & 1 == 1 { -1.0 } else { 1.0 };
    }
    if n as f64 != y {
        // 9^1,5 = 3^3
        let r = super::sqrt(x);
        n = (y * 2.0) as u32;
        if n as f64 != y * 2.0 || r * r != x {
            return f64::NAN;
        }
        x = r;
    }
    // x = m * 2^e, m impair ; PLUS_GRAND[n] : le plus grand m tel que m^n tienne sur 64 bits
    let bits = x.to_bits();
    let m = bits & ((1 << 52) - 1) | 1 << 52;
    let zeros = m.trailing_zeros();
    let mut m = m >> zeros;
    let e = (((bits >> 52) as i32 & 0x7ff) - 1075 + zeros as i32) * n as i32;
    if n > 128 || m > PLUS_GRAND[n as usize] || !(-1022..960).contains(&e) {
        return f64::NAN;
    }
    let mut p = 1;
    if m > 1 {
        let mut reste = n;
        loop {
            if reste & 1 == 1 {
                p *= m;
            }
            reste >>= 1;
            if reste == 0 {
                break;
            }
            m *= m;
        }
    }
    let r = p as f64 * f64::from_bits(((1023 + e) as u64) << 52);
    if x < 0.0 && n & 1 == 1 { -r } else { r }
}

/// x^y pour x et y ordinaires : ln(x) sur deux nombres (68 bits environ), fois y, puis exp. Le reste (zéros, infinis, NaN, x sous la normale, y démesuré ou infime) : `a_part`.
#[inline(always)]
pub fn puissance(x: f64, y: f64) -> f64 {
    let (bx, by) = (x.to_bits(), y.to_bits());
    let (hx, hy) = ((bx >> 52) as u32 & 0x7ff, (by >> 52) as u32 & 0x7ff);
    if hx.wrapping_sub(1) >= 0x7fe || hy.wrapping_sub(0x3be) >= 0x43e - 0x3be || x == 1.0 {
        return if y == 0.0 || x == 1.0 { 1.0 } else { a_part(x, y) };
    }
    // y n'a que sept chiffres binaires : il y a parfois mieux que la méthode générale
    if by & 0x3fff_ffff_ffff == 0 {
        if y.abs() <= 2.0 {
            if y == -1.0 {
                return 1.0 / x;
            }
            if y == 1.0 {
                return x;
            }
            if y == 2.0 {
                return x * x;
            }
            if y == 0.5 && x > 0.0 {
                return super::sqrt(x);
            }
        }
        return courte(x, y);
    }
    generale(x, y, x.abs().to_bits())
}

/// Ni x = 1 ni y = 0
#[inline(never)]
fn a_part(x: f64, y: f64) -> f64 {
    let (a, b) = (x.abs(), y.abs());
    if x.is_nan() || y.is_nan() {
        return x + y;
    }
    if a == 0.0 || a == f64::INFINITY || b >= 9223372036854775808.0 {
        let r = if a == 1.0 {
            1.0
        } else if (a > 1.0) == (y > 0.0) {
            f64::INFINITY
        } else {
            0.0
        };
        let n = if b < 9007199254740992.0 { y as i64 } else { 0 };
        return if x.is_sign_negative() && n & 1 == 1 && n as f64 == y { -r } else { r };
    }
    if b < 5e-20 {
        // x^y est à moins de 2^-54 de 1
        return if x < 0.0 { (x - x) / (x - x) } else { 1.0 };
    }
    // x est sous la normale : x * 2^52, et 52 de moins à l'exposant de 2
    if y == 1.0 {
        return x;
    }
    generale(x, y, (a * 4503599627370496.0).to_bits().wrapping_sub(52 << 52))
}

/// x = ±2^e : l'exposant suffit. None : x n'en est pas une, ou le résultat est sous la normale.
#[inline(always)]
fn puissance_de_2(x: f64, n: i32) -> Option<f64> {
    let bits = x.to_bits();
    if bits << 12 != 0 {
        return None;
    }
    let hx = (bits >> 52) as i64 & 0x7ff;
    let mut e = (hx - 1023) * n as i64 + 1023;
    if e.wrapping_sub(1) as u64 >= 0x7fe {
        if hx == 0 || hx == 0x7ff || (-52..1).contains(&e) {
            return None;
        }
        e = if e > 0 { 0x7ff } else { 0 };
    }
    Some(f64::from_bits((e as u64) << 52 | bits & (n as u64) << 63))
}

/// powi, f64 et f32 : la réponse de powf, sans passer par ses essais quand n est petit
pub fn powi(x: f64, n: i32) -> f64 {
    match n {
        0 => 1.0,
        1 => x,
        2 => x * x,
        -1 => 1.0 / x,
        _ => match puissance_de_2(x, n) {
            Some(r) => r,
            None if ((x.to_bits() >> 52) as u32 & 0x7ff).wrapping_sub(1) >= 0x7fe => a_part(x, n as f64),
            None => courte(x, n as f64),
        },
    }
}

pub fn powif(x: f32, n: i32) -> f32 {
    match n {
        0 => 1.0,
        1 => if x.is_nan() { x + x } else { x },
        2 => x * x,
        -1 => 1.0 / x,
        _ => match puissance_de_2(x as f64, n) {
            Some(r) => r as f32,
            None => puissance_f32(x, n as f64),
        },
    }
}

/// y court : le produit d'entiers s'il est possible, sinon la méthode générale
#[inline(always)]
fn courte(x: f64, y: f64) -> f64 {
    if x.to_bits() & 0x3ff == 0 && y >= 1.5 && y <= 64.0 {
        let r = produit(x, y);
        if r == r {
            return r;
        }
    }
    generale(x, y, x.abs().to_bits())
}

/// bx : les bits de |x|, ou, sous la normale, ceux de |x| * 2^52 avec 52 de moins à l'exposant. |y| sous 2^63.
#[inline(always)]
fn generale(x: f64, y: f64, bx: u64) -> f64 {
    let by = y.to_bits();
    let mut signe = 0;
    if x < 0.0 {
        let n = y as i64;
        if n as f64 != y {
            return (x - x) / (x - x);
        }
        signe = (n as u64 & 1) << 63;
    }
    let (k, a, b, c) = reduire(bx, true);
    let r = a + b;
    let w = k * LN2 + f64::from_bits(c[1]);
    let w2 = w + r;
    let (d, da) = (-0.5 * r, -0.5 * a);
    let (d2, da2) = (r * d, a * da);
    let hi = w2 + da2;
    // d2 = -r²/2 : les puissances de r suivantes s'écrivent avec lui
    let p = r * d2 * (-2.0 / 3.0 + r * 0.5 + d2 * (0.8 - r * (2.0 / 3.0) + d2 * (-8.0 / 7.0 + r + d2 * (16.0 / 9.0))));
    let lo = k * LN2_RESTE + f64::from_bits(c[2]) + (w - w2 + r) + (a - r + b) + b * (d + da) + (w2 - hi + da2) + p;
    let l = hi + lo;
    let reste = hi - l + lo;
    let (yh, lh) = (f64::from_bits(by & !0x7ff_ffff), f64::from_bits(l.to_bits() & !0x7ff_ffff));
    let (e, reste) = (yh * lh, (y - yh) * lh + y * (l - lh + reste));
    if !ordinaire(e) {
        return exp_au_bord(e, reste, signe, true);
    }
    let (p, s, _) = exp_de(e, reste, signe);
    let s = f64::from_bits(s);
    s + s * p
}

// ---- f32. x n'a que 24 chiffres : presque tout tient exactement dans un f64, sans rien garder à part.

/// e^x = s + s * p, |x| sous 700 ; s est une puissance de 2^(1/128), p est petit et garde tous ses chiffres. Le dernier : ce que l'arrondi de s a perdu.
#[inline(always)]
fn exp_court(x: f64) -> (f64, f64, f64) {
    let k = x * N_LN2 + ENTIER;
    let bits = k.to_bits();
    let k = k - ENTIER;
    let r = x - k * LN2_N - k * LN2_N_RESTE;
    let [t, s] = EXP[(bits & 127) as usize];
    let s = s.wrapping_add(bits << 45);
    let r2 = r * r;
    (f64::from_bits(s), r + r2 * (E2 + r * E3) + r2 * r2 * (E4 + r * E5), f64::from_bits(t))
}

/// e^x - 1, sans perte près de 0
#[inline(always)]
fn exp_moins_1(x: f64) -> f64 {
    let (s, p, t) = exp_court(x);
    s - 1.0 + s * (p + t)
}

pub fn expf(x: f32) -> f32 {
    if !(x.abs() < 104.0) {
        return if x.is_nan() { x + x } else if x < 0.0 { 0.0 } else { f32::INFINITY };
    }
    let (s, p, _) = exp_court(x as f64);
    (s + s * p) as f32
}

pub fn sinhf(x: f32) -> f32 {
    let a = x.abs();
    if !(a < 104.0) {
        return x * f32::INFINITY;
    }
    let m = exp_moins_1(a as f64);
    ((0.5 * (m + m / (m + 1.0))) as f32).copysign(x)
}

pub fn coshf(x: f32) -> f32 {
    let a = x.abs();
    if !(a < 104.0) {
        return x * x * f32::INFINITY;
    }
    let (s, p, _) = exp_court(a as f64);
    let e = s + s * p;
    (0.5 * (e + 1.0 / e)) as f32
}

pub fn tanhf(x: f32) -> f32 {
    let a = x.abs();
    if !(a < 10.0) {
        return if x.is_nan() { x + x } else { 1f32.copysign(x) };
    }
    let m = exp_moins_1(2.0 * a as f64);
    ((m / (m + 2.0)) as f32).copysign(x)
}

/// x = 2^k * z ; z * inv = 1 + r exactement. -> (k, -ln(inv), ln(1 + r))
#[inline(always)]
fn ln_court(x: f32) -> (f64, f64, f64) {
    let bits = (x as f64).to_bits();
    let t = bits.wrapping_sub(BASE);
    let c = LN[(t >> 45 & 127) as usize];
    let r = f64::from_bits(bits.wrapping_sub(t & 0xfff << 52)) * f64::from_bits(c[0]) - 1.0;
    let r2 = r * r;
    ((t as i64 >> 52) as f64, f64::from_bits(c[3]), r + r2 * (r * (1.0 / 3.0) - 0.5 + r2 * (r * 0.2 - 0.25 - r2 * (1.0 / 6.0))))
}

/// 0, négatif, infini ou NaN : la réponse est la même pour toutes les bases
#[inline(always)]
fn ln_a_part(x: f32) -> Option<f32> {
    if x.to_bits().wrapping_sub(1) < 0x7f7f_ffff {
        return None;
    }
    Some(if x == 0.0 { f32::NEG_INFINITY } else if x < 0.0 { (x - x) / 0.0 } else { x + x })
}

pub fn logf(x: f32) -> f32 {
    if let Some(y) = ln_a_part(x) {
        return y;
    }
    let (k, c, p) = ln_court(x);
    (k * core::f64::consts::LN_2 + c + p) as f32
}

pub fn log2f(x: f32) -> f32 {
    if let Some(y) = ln_a_part(x) {
        return y;
    }
    let (k, c, p) = ln_court(x);
    (k + (c + p) * core::f64::consts::LOG2_E) as f32
}

pub fn log10f(x: f32) -> f32 {
    if let Some(y) = ln_a_part(x) {
        return y;
    }
    let (k, c, p) = ln_court(x);
    (k * core::f64::consts::LOG10_2 + (c + p) * core::f64::consts::LOG10_E) as f32
}

/// x^y en f64 court ; si l'arrondi en f32 ne tient qu'à un cheveu (une fois sur 100 000), ou si x ou y est à part : la version f64.
#[inline(always)]
pub fn puissance_f32(x: f32, y: f64) -> f32 {
    if x.to_bits().wrapping_sub(1) >= 0x7f7f_ffff || x == 1.0 {
        return if x == 1.0 || y == 0.0 {
            1.0
        } else if y == 2.0 {
            x * x
        } else {
            puissance_a_part(x, y)
        };
    }
    if y.to_bits() & 0x3fff_ffff_ffff == 0 {
        if y == -1.0 {
            return 1.0 / x;
        }
        if y == 1.0 {
            return x;
        }
        if y == 2.0 {
            return x * x;
        }
        if y == 0.5 {
            return super::sqrtf(x);
        }
        if y == 0.0 {
            return 1.0;
        }
    }
    puissance_positive(x, y)
}

#[inline(always)]
fn puissance_positive(x: f32, y: f64) -> f32 {
    let (k, c, p) = ln_court(x);
    let e = y * (k * core::f64::consts::LN_2 + c + p);
    // e entre -87,3 et 88,7 : le résultat est un f32 normal
    if (e - 0.7).abs() < 88.0 {
        let (s, p, _) = exp_court(e);
        let r = s + s * p;
        // r est juste à 2^-43 près ; le milieu de deux f32 est à 2^28 dans les 29 bits que l'arrondi enlève
        if r.to_bits().wrapping_add((1 << 10) - (1 << 28)) & 0x1fff_ffff >= 1 << 11 {
            return r as f32;
        }
    }
    au_bord_f32(x, y, e)
}

/// Un résultat trop grand, sous la normale, ou au milieu de deux f32
#[inline(never)]
fn au_bord_f32(x: f32, y: f64, e: f64) -> f32 {
    if e > 88.73 {
        return f32::INFINITY;
    }
    if e < -104.0 {
        return 0.0;
    }
    if e != e {
        return (x as f64 + y) as f32;
    }
    if !(-87.3..88.7).contains(&e) {
        let (s, p, _) = exp_court(e);
        let r = s + s * p;
        let marge = r * f64::from_bits(0x3d40000000000000); // 2^-43
        let bas = (r - marge) as f32;
        if bas == (r + marge) as f32 {
            return bas;
        }
    }
    super::pow(x as f64, y) as f32
}

/// x nul, négatif, infini ou NaN, et y pas nul
#[inline(never)]
fn puissance_a_part(x: f32, y: f64) -> f32 {
    if !(x < 0.0 && x.is_finite() && y.abs() < 9223372036854775808.0) {
        return a_part(x as f64, y) as f32;
    }
    let n = y as i64;
    if n as f64 != y {
        return (x - x) / (x - x);
    }
    let r = if x == -1.0 {
        1.0
    } else if n == 1 {
        -x
    } else if n == -1 {
        -1.0 / x
    } else {
        puissance_positive(-x, y)
    };
    if n & 1 == 1 { -r } else { r }
}

const PI_2_1: f64 = f64::from_bits(0x3ff921fb50000000); // pi / 2 en trois morceaux : 25 chiffres,
const PI_2_2: f64 = f64::from_bits(0x3e5110b460000000); // 25 autres,
const PI_2_3: f64 = f64::from_bits(0x3c91a62633145c07); // et le reste

/// tan(x) = x * P(x²) / Q(x²) entre -pi/4 et pi/4, à 2^-54 près
pub fn tanf(x: f32) -> f32 {
    let (mut y, impair) = (x as f64, x.to_bits() & 0x7fff_ffff);
    let n;
    if impair < 0x4dc90fdb {
        // |x| < 2^28 * pi/2
        let k = y * core::f64::consts::FRAC_2_PI + ENTIER;
        n = k.to_bits();
        let k = k - ENTIER;
        y = y - k * PI_2_1 - k * PI_2_2 - k * PI_2_3;
    } else {
        (n, y) = grand_angle(x);
    }
    let z = y * y;
    let p = y * (1.0 + z * -0.1282823491413398 + z * z * (0.00280579332473998 + z * -7.482425926557501e-06));
    let q = 1.0 + z * -0.46161568247467066 + z * z * (0.023344354149567717 + z * -0.00020843011349081395);
    (if n & 1 == 0 { p / q } else { -q / p }) as f32
}

/// |x| au-delà de 4e8 : le reste de la division par pi/2, avec toutes les décimales de pi qu'il faut
#[inline(never)]
fn grand_angle(x: f32) -> (u64, f64) {
    let (n, y, reste) = super::rem_pio2(x as f64);
    (n as u64, y + reste)
}

/// (asin(x) - x) / x, avec z = x² entre 0 et 1/4, à 2^-54 près de asin(x)
#[inline(always)]
fn asin_reste(z: f64) -> f64 {
    let z2 = z * z;
    let p = 0.1666666666666667 + z * -0.29597719551365037 + z2 * (0.15939405971152634 + z * -0.025329360414891273 + z2 * 0.00025705972530008705);
    let q = 1.0 + z * -2.2258631730817378 + z2 * (1.6901456432816107 + z * -0.49862001802324724 + z2 * 0.04472712348452443);
    z * p / q
}

pub fn asinf(x: f32) -> f32 {
    let a = x.abs() as f64;
    if a < 0.5 {
        let x = x as f64;
        return (x + x * asin_reste(x * x)) as f32;
    }
    if !(a <= 1.0) {
        return hors_de_1(x);
    }
    let z = (1.0 - a) * 0.5;
    let s = super::sqrt(z);
    ((core::f64::consts::FRAC_PI_2 - 2.0 * (s + s * asin_reste(z))) as f32).copysign(x)
}

pub fn acosf(x: f32) -> f32 {
    let a = x.abs() as f64;
    if a < 0.5 {
        let x = x as f64;
        return (core::f64::consts::FRAC_PI_2 - (x + x * asin_reste(x * x))) as f32;
    }
    if !(a <= 1.0) {
        return hors_de_1(x);
    }
    let z = (1.0 - a) * 0.5;
    let s = super::sqrt(z);
    let r = 2.0 * (s + s * asin_reste(z));
    (if x < 0.0 { core::f64::consts::PI - r } else { r }) as f32
}

#[cold]
fn hors_de_1(x: f32) -> f32 {
    if x.is_nan() { x + x } else { 0.0 / (x - x) }
}

/// atan(a), a >= 0 : huit cases par puissance de 2, de 1/32 à 32. t = (a p - q) / (p + a q) ne dépasse pas 1/32, et atan(a) = atan(q / p) + atan(t).
#[inline(always)]
fn atan_court(a: f64) -> f64 {
    let i = ((a.to_bits() >> 49) as i32 - 0x1fd0 + 1).clamp(0, 81);
    let [p, q, arc] = ATAN[i as usize];
    let (p, q) = (f64::from_bits(p), f64::from_bits(q));
    let t = (a * p - q) / (p + a * q);
    let z = t * t;
    f64::from_bits(arc) + (t + t * z * (z * 0.2 - 1.0 / 3.0 + z * z * (z * (1.0 / 9.0) - 1.0 / 7.0)))
}

pub fn atanf(x: f32) -> f32 {
    let a = x.abs() as f64;
    let y = if a < 1e300 {
        atan_court(a)
    } else if x.is_nan() {
        return x + x;
    } else {
        core::f64::consts::FRAC_PI_2
    };
    (y as f32).copysign(x)
}

pub fn atan2f(y: f32, x: f32) -> f32 {
    let a = y.abs() as f64 / x.abs() as f64;
    let mut r = if a < 1e300 {
        atan_court(a)
    } else if x.is_nan() || y.is_nan() {
        return y + x;
    } else if a == a {
        core::f64::consts::FRAC_PI_2
    } else if y == 0.0 {
        0.0
    } else {
        core::f64::consts::FRAC_PI_4 // l'infini sur l'infini
    };
    if x.is_sign_negative() {
        r = core::f64::consts::PI - r;
    }
    (r as f32).copysign(y)
}

pub fn hypotf(x: f32, y: f32) -> f32 {
    let (a, b) = (x as f64, y as f64);
    let r = super::sqrt(a * a + b * b);
    if r < f64::INFINITY {
        return r as f32;
    }
    if x.is_infinite() || y.is_infinite() { f32::INFINITY } else { x + y }
}

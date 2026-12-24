// ---- décompresser : DEFLATE (RFC 1951)

/// Les octets que comprime un flux DEFLATE, sans en-tête (zlib : wbits = -15). Err : flux abîmé, coupé, suivi d'autres octets, ou qui rend plus de « au_plus » octets.
/// Donner la longueur exacte quand on la connaît : c'est aussi la mémoire réservée.
pub fn decompresser(flux: &[u8], au_plus: usize) -> Result<Vec<u8>, &'static str> {
    let place = au_plus.min(flux.len().saturating_mul(1032)); // DEFLATE ne grossit pas plus que 1 032 fois
    let mut s = Sortie { v: Vec::new(), au_plus: place, trop: if place < au_plus { ABIME } else { TROP } };
    s.v.try_reserve_exact(place.saturating_add(MARGE)).map_err(|_| "pas assez de mémoire pour décompresser")?;
    let mut b = Bits { o: flux, k: 0, tampon: 0, n: 0 };
    let (mut codes, mut distances) = (Codes { t: [AUTRE; 1 << 11], suites: [AUTRE; 512] }, Distances { t: [AUTRE; 1 << 9], suites: [AUTRE; 128] });
    let mut fixes = false; // les tables sont-elles déjà celles des blocs à codes fixes ?
    loop {
        b.remplir();
        let tete = b.prendre(3)?;
        match tete >> 1 {
            0 => b.recopier(&mut s)?,
            1 => {
                if !fixes {
                    let mut l = [8u8; 288];
                    l[144..256].fill(9);
                    l[256..280].fill(7);
                    codes.faire(&l, &LONGUEURS)?;
                    distances.faire(&[5; 32], &DISTANCES)?;
                    fixes = true;
                }
                bloc(&mut b, &mut s, &codes, &distances)?
            }
            2 => {
                fixes = false;
                lire_tables(&mut b, &mut codes, &mut distances)?;
                bloc(&mut b, &mut s, &codes, &distances)?
            }
            _ => return Err(ABIME),
        }
        if tete & 1 == 1 {
            break;
        }
    }
    if b.k - (b.n / 8) as usize != flux.len() {
        return Err("des octets en trop après la fin du flux comprimé");
    }
    Ok(s.v)
}

const ABIME: &str = "flux comprimé abîmé";
const COUPE: &str = "flux comprimé coupé";
const TROP: &str = "le flux comprimé rend plus d'octets que prévu";
/// Octets réservés au-delà de la sortie : un tour de la boucle rapide écrit au plus trois octets, puis une copie de 258, par paquets de seize.
const MARGE: usize = 3 + 258 + 16;

struct Sortie {
    v: Vec<u8>, // capacité : au_plus + MARGE
    au_plus: usize,
    trop: &'static str,
}

/// Les bits à venir, le premier en bas. n : combien sont bons ; au-dessus, il peut y en avoir d'autres, justes aussi.
struct Bits<'a> {
    o: &'a [u8],
    k: usize,
    tampon: u64,
    n: u32,
}

impl Bits<'_> {
    /// Au moins 56 bits, ou tout ce qui reste.
    #[inline(always)]
    fn remplir(&mut self) {
        if let Some(m) = self.o.get(self.k..self.k + 8) {
            self.tampon |= u64::from_le_bytes(m.try_into().unwrap()) << self.n;
            self.k += (63 - self.n as usize) >> 3;
            self.n |= 56;
        } else {
            self.finir();
        }
    }
    #[cold]
    #[inline(never)]
    fn finir(&mut self) {
        while self.n < 56 && self.k < self.o.len() {
            self.tampon |= (self.o[self.k] as u64) << self.n;
            self.k += 1;
            self.n += 8;
        }
    }
    #[inline(always)]
    fn prendre(&mut self, n: u32) -> Result<u32, &'static str> {
        if n > self.n {
            return Err(COUPE);
        }
        let r = self.tampon & ((1 << n) - 1);
        self.tampon >>= n;
        self.n -= n;
        Ok(r as u32)
    }
    /// Un bloc sans compression : des octets entiers.
    fn recopier(&mut self, s: &mut Sortie) -> Result<(), &'static str> {
        self.k -= (self.n / 8) as usize;
        (self.tampon, self.n) = (0, 0);
        let tete = self.o.get(self.k..self.k + 4).ok_or(COUPE)?;
        let (n, non) = (u16::from_le_bytes([tete[0], tete[1]]), u16::from_le_bytes([tete[2], tete[3]]));
        if n != !non {
            return Err(ABIME);
        }
        let o = self.o.get(self.k + 4..self.k + 4 + n as usize).ok_or(COUPE)?;
        if n as usize > s.au_plus - s.v.len() {
            return Err(s.trop);
        }
        s.v.extend_from_slice(o);
        self.k += 4 + n as usize;
        Ok(())
    }
}

/// Le code qui commence par les bits lus, et ce qu'il veut dire. Une case : bits à passer, ceux du code et ceux de plus (0 à 7) ; bits du code seul (8 à 11) ; sorte (13 à 15, et 31) ;
/// nombre (16 à 30). Une case SUITE renvoie à une seconde table, pour les codes longs : son début, et son nombre de bits (8 à 11).
struct Table<const N: usize, const M: usize> {
    t: [u32; N],
    suites: [u32; M],
}
type Codes = Table<{ 1 << 11 }, 512>;
type Distances = Table<{ 1 << 9 }, 128>;
const OCTET: u32 = 1 << 31;
const AUTRE: u32 = 0x8000; // ni un octet, ni une longueur : la suite, la fin ou une faute
const SUITE: u32 = 0x4000;
const FIN: u32 = 0x2000;

/// Ce que veut dire un symbole : un octet, la fin, ou une longueur à copier et ses bits de plus.
static LONGUEURS: [u32; 288] = {
    let (mut t, mut x) = ([AUTRE; 288], 0);
    while x < 286 {
        let plus = if x < 265 || x == 285 { 0 } else { (x as u32 - 261) / 4 };
        t[x] = match x {
            0..256 => OCTET | (x as u32) << 16,
            256 => AUTRE | FIN,
            257..265 => (x as u32 - 254) << 16,
            285 => 258 << 16,
            _ => ((4 + (x as u32 - 261) % 4 << plus) + 3) << 16 | plus,
        };
        x += 1;
    }
    t
};
static DISTANCES: [u32; 32] = {
    let (mut t, mut x) = ([AUTRE; 32], 0u32);
    while x < 30 {
        let plus = if x < 4 { 0 } else { x / 2 - 1 };
        t[x as usize] = if x < 4 { (x + 1) << 16 } else { ((2 + x % 2 << plus) + 1) << 16 | plus };
        x += 1;
    }
    t
};
/// Pour la table qui code les longueurs des codes : le symbole lui-même.
static RANGS: [u32; 19] = {
    let (mut t, mut x) = ([0; 19], 0);
    while x < 19 {
        t[x] = (x as u32) << 16;
        x += 1;
    }
    t
};

impl<const N: usize, const M: usize> Table<N, M> {
    const BITS: u32 = N.trailing_zeros();

    /// longueurs : le nombre de bits du code de chaque symbole, 0 s'il ne sert pas. sens : ce que veut dire un symbole.
    fn faire(&mut self, longueurs: &[u8], sens: &[u32]) -> Result<(), &'static str> {
        let mut combien = [0usize; 16];
        for &l in longueurs {
            combien[l as usize & 15] += 1;
        }
        combien[0] = 0;
        let (mut rang, mut reste) = ([0usize; 17], 1i32); // rang : les symboles, du code le plus court au plus long
        for l in 1..16 {
            rang[l + 1] = rang[l] + combien[l];
            reste = (reste << 1) - combien[l] as i32;
            if reste < 0 {
                return Err(ABIME); // plus de codes que de places
            }
        }
        if reste > 0 {
            // des places vides : permis seulement s'il n'y a pas de code, ou un seul, d'un bit
            if rang[16] > combien[1] || combien[1] > 1 {
                return Err(ABIME);
            }
            self.t.fill(AUTRE);
            if let Some(x) = longueurs.iter().position(|&l| l == 1) {
                let case = sens[x] + 0x101;
                self.t.iter_mut().step_by(2).for_each(|c| *c = case);
            }
            return Ok(());
        }
        let mut ordre = [0u16; 512];
        for (x, &l) in longueurs.iter().enumerate() {
            if l > 0 {
                let r = &mut rang[l as usize & 15];
                ordre[*r & 511] = x as u16;
                *r += 1;
            }
        }
        let mut suivants = ordre.iter();
        // Les codes courts. La table double à chaque longueur : ce qui y est déjà vaut aussi avec un bit de plus. code : lu à l'envers, le premier bit en bas.
        let mut code = 0usize;
        for l in 1..=Self::BITS {
            let moitie = 1 << (l - 1);
            self.t.copy_within(..moitie, moitie);
            for &x in suivants.by_ref().take(combien[l as usize]) {
                self.t[code & (N - 1)] = sens[x as usize] + l * 0x101;
                code = suivant(code, l);
            }
        }
        // Les longs, par une seconde table pour chaque début commun.
        let (mut libre, mut tete, mut bits) = (0usize, usize::MAX, 0u32);
        for l in Self::BITS + 1..16 {
            for &x in suivants.by_ref().take(combien[l as usize]) {
                if code & (N - 1) != tete {
                    libre += if tete == usize::MAX { 0 } else { 1 << bits };
                    tete = code & (N - 1);
                    bits = l - Self::BITS;
                    let mut places = 1i32 << bits; // assez grande pour tous les codes qui commencent ainsi ; combien : ceux qui restent à placer
                    while bits + Self::BITS < 15 {
                        places -= combien[(bits + Self::BITS) as usize] as i32;
                        if places <= 0 {
                            break;
                        }
                        bits += 1;
                        places <<= 1;
                    }
                    self.t[tete] = (libre as u32) << 16 | AUTRE | SUITE | bits << 8 | Self::BITS;
                }
                let case = sens[x as usize] + (l - Self::BITS) * 0x101;
                self.suites[libre..libre + (1 << bits)][code >> Self::BITS..].iter_mut().step_by(1 << (l - Self::BITS)).for_each(|c| *c = case);
                combien[l as usize] -= 1;
                code = suivant(code, l);
            }
        }
        Ok(())
    }

    /// La case du prochain code. S'il est long, ses premiers bits sont déjà passés.
    #[inline(always)]
    fn voir(&self, b: &mut Bits) -> u32 {
        let c = self.t[b.tampon as usize & (N - 1)];
        if c & SUITE != 0 {
            if b.n < Self::BITS {
                return AUTRE | 63; // plus long que ce qui reste : prendre le dira
            }
            b.tampon >>= Self::BITS;
            b.n -= Self::BITS;
            return self.suite(c, b.tampon);
        }
        c
    }
    #[inline(always)]
    fn suite(&self, c: u32, tampon: u64) -> u32 {
        self.suites[((c >> 16) as usize + (tampon as usize & ((1 << (c >> 8 & 15)) - 1))) & (M - 1)]
    }
}

/// Le code qui suit, de l bits, lu à l'envers : plus un, en partant du bit du haut. Après le dernier : 0.
#[inline(always)]
fn suivant(code: usize, l: u32) -> usize {
    let zeros = code as u32 ^ ((1 << l) - 1); // les bits à 0
    if zeros == 0 {
        return 0;
    }
    let haut = 1 << (31 - zeros.leading_zeros());
    code & (haut - 1) | haut
}

fn lire_tables(b: &mut Bits, codes: &mut Codes, distances: &mut Distances) -> Result<(), &'static str> {
    b.remplir();
    let (n, d, c) = (b.prendre(5)? as usize + 257, b.prendre(5)? as usize + 1, b.prendre(4)? as usize + 4);
    if n > 286 || d > 30 {
        return Err(ABIME);
    }
    let mut l = [0u8; 19];
    for &x in &[16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15][..c] {
        b.remplir();
        l[x] = b.prendre(3)? as u8;
    }
    // un seul code d'un bit est permis pour les deux autres tables, pas pour celle-ci
    if l.iter().map(|&l| if l == 0 { 0 } else { 128 >> l }).sum::<i32>() != 128 {
        return Err(ABIME);
    }
    let mut t = Table { t: [0; 128], suites: [0; 1] };
    t.faire(&l, &RANGS)?;
    let (mut l, mut k) = ([0u8; 286 + 30], 0);
    while k < n + d {
        b.remplir();
        let c = t.t[b.tampon as usize & 127];
        b.prendre(c & 255)?;
        let x = c >> 16;
        if x < 16 {
            l[k] = x as u8;
            k += 1;
            continue;
        }
        let (quoi, fois) = match x {
            16 if k == 0 => return Err(ABIME),
            16 => (l[k - 1], 3 + b.prendre(2)?),
            17 => (0, 3 + b.prendre(3)?),
            _ => (0, 11 + b.prendre(7)?),
        };
        let fois = fois as usize;
        if k + fois > n + d {
            return Err(ABIME);
        }
        l[k..k + fois].fill(quoi);
        k += fois;
    }
    if l[256] == 0 {
        return Err(ABIME); // le bloc ne finirait pas
    }
    codes.faire(&l[..n], &LONGUEURS)?;
    distances.faire(&l[n..n + d], &DISTANCES)
}

/// Le contenu d'un bloc comprimé.
fn bloc(b: &mut Bits, s: &mut Sortie, codes: &Codes, distances: &Distances) -> Result<(), &'static str> {
    loin_du_bord(b, s, codes, distances)?;
    pres_du_bord(b, s, codes, distances)
}

/// Le nombre que porte une case, et ses bits de plus. tampon : avant de les passer.
#[inline(always)]
fn nombre(c: u32, tampon: u64) -> usize {
    (c >> 16) as usize + ((tampon & ((1 << (c & 63)) - 1)) >> (c >> 8 & 15)) as usize
}

/// Tant qu'il reste seize octets à lire, tous les bits d'un tour sont là ; et ce qu'il écrit tient dans la marge. Rien d'autre à contrôler que la distance.
/// S'arrête devant une fin de bloc ou une faute, sans la lire.
fn loin_du_bord(b: &mut Bits, s: &mut Sortie, codes: &Codes, distances: &Distances) -> Result<(), &'static str> {
    let (o, base, au_plus) = (b.o, s.v.as_mut_ptr(), s.au_plus);
    let (mut k, mut tampon, mut n, mut ou) = (b.k, b.tampon, b.n, s.v.len());
    macro_rules! remplir {
        () => {
            // SÛR : k + 16 <= o.len() en tête du tour, qui avance de 7 au plus avant le second appel
            tampon |= unsafe { (o.as_ptr().add(k) as *const u64).read_unaligned() }.to_le() << n;
            k += (63 - n as usize) >> 3;
            n |= 56;
        };
    }
    macro_rules! passer {
        ($c:expr) => {
            tampon >>= $c & 63;
            n -= $c & 63;
        };
    }
    macro_rules! ecrire {
        ($c:expr) => {
            // SÛR : ou <= au_plus en tête du tour, et la marge suffit à tout ce qu'il écrit
            unsafe { *base.add(ou) = ($c >> 16) as u8 };
            ou += 1;
            passer!($c);
        };
    }
    while k + 16 <= o.len() && ou <= au_plus {
        remplir!(); // 56 bits : trois octets (3 x 11), puis une longueur (15 + 5)
        let mut c = codes.t[tampon as usize & 2047];
        if c & OCTET != 0 {
            ecrire!(c);
            c = codes.t[tampon as usize & 2047];
            if c & OCTET != 0 {
                ecrire!(c);
                c = codes.t[tampon as usize & 2047];
                if c & OCTET != 0 {
                    ecrire!(c);
                    continue;
                }
            }
        }
        if c & AUTRE != 0 {
            if c & SUITE == 0 {
                break;
            }
            let long = codes.suite(c, tampon >> 11);
            if long & AUTRE != 0 {
                break;
            }
            passer!(11);
            c = long;
            if c & OCTET != 0 {
                ecrire!(c);
                continue;
            }
        }
        let l = nombre(c, tampon);
        passer!(c);
        remplir!(); // la distance : 15 + 13
        let mut c = distances.t[tampon as usize & 511];
        if c & SUITE != 0 {
            passer!(9);
            c = distances.suite(c, tampon);
        }
        let d = nombre(c, tampon);
        if c & AUTRE != 0 || d > ou {
            return Err(ABIME);
        }
        passer!(c);
        // SÛR : d <= ou, et la marge suffit
        unsafe { copier(base.add(ou), d, l) };
        ou += l;
    }
    if ou > au_plus {
        return Err(s.trop);
    }
    unsafe { s.v.set_len(ou) }; // tout y est écrit, sans trou
    (b.k, b.tampon, b.n) = (k, tampon, n);
    Ok(())
}

/// La même chose, un code à la fois, tout contrôlé.
fn pres_du_bord(b: &mut Bits, s: &mut Sortie, codes: &Codes, distances: &Distances) -> Result<(), &'static str> {
    loop {
        b.remplir();
        let c = codes.voir(b);
        let avant = b.tampon;
        b.prendre(c & 63)?;
        if c & AUTRE != 0 {
            return if c & FIN != 0 { Ok(()) } else { Err(ABIME) };
        }
        if c & OCTET != 0 {
            if s.v.len() >= s.au_plus {
                return Err(s.trop);
            }
            s.v.push((c >> 16) as u8);
            continue;
        }
        let l = nombre(c, avant);
        b.remplir();
        let c = distances.voir(b);
        let d = nombre(c, b.tampon);
        b.prendre(c & 63)?;
        if c & AUTRE != 0 || d > s.v.len() {
            return Err(ABIME);
        }
        if l > s.au_plus - s.v.len() {
            return Err(s.trop);
        }
        for _ in 0..l {
            s.v.push(s.v[s.v.len() - d]);
        }
    }
}

/// Recopie n octets (3 à 258) pris d octets plus tôt, par paquets : peut en écrire quinze de trop. Un motif plus court que la copie se répète.
#[inline(always)]
unsafe fn copier(vers: *mut u8, d: usize, n: usize) {
    unsafe {
        let (mut d, mut k) = (d, 0);
        if d < 16 {
            // d'abord seize octets un par un : le motif est alors aussi à un multiple de d, d'au moins seize
            for k in 0..16 {
                *vers.add(k) = *vers.add(k).sub(d);
            }
            k = 16;
            d *= 16usize.div_ceil(d);
        }
        while k < n {
            std::ptr::copy_nonoverlapping(vers.add(k).sub(d), vers.add(k), 16);
            k += 16;
        }
    }
}

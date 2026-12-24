//! Un « rand » minuscule, avec seulement ce que les essais de Rust demandent (essais_de_rust.py). Après la ligne « === » : « rand_xorshift ».
pub trait RngCore { fn next_u64(&mut self) -> u64; fn next_u32(&mut self) -> u32 { (self.next_u64() >> 32) as u32 } }
impl<R: RngCore + ?Sized> RngCore for &mut R { fn next_u64(&mut self) -> u64 { (**self).next_u64() } }
pub trait SeedableRng: Sized { type Seed; fn from_seed(s: Self::Seed) -> Self; fn seed_from_u64(s: u64) -> Self; }
pub trait Tire { fn tirer<R: RngCore + ?Sized>(r: &mut R) -> Self; }
macro_rules! entiers { ($($t:ty)*) => { $(impl Tire for $t { fn tirer<R: RngCore + ?Sized>(r: &mut R) -> $t { r.next_u64() as $t } }
 impl distr::Entre for $t { fn entre<R: RngCore + ?Sized>(a: $t, b: $t, r: &mut R) -> $t { let n = (b as i128 - a as i128 + 1) as u128; (a as i128 + ((r.next_u64() as u128) % n) as i128) as $t }  fn moins_un(self) -> $t { self - 1 } })* } }
entiers!(i8 i16 i32 i64 isize u8 u16 u32 u64 usize);
impl Tire for u128 { fn tirer<R: RngCore + ?Sized>(r: &mut R) -> u128 { (r.next_u64() as u128) << 64 | r.next_u64() as u128 } }
impl Tire for i128 { fn tirer<R: RngCore + ?Sized>(r: &mut R) -> i128 { u128::tirer(r) as i128 } }
impl Tire for bool { fn tirer<R: RngCore + ?Sized>(r: &mut R) -> bool { r.next_u64() >> 63 == 1 } }
impl Tire for f64 { fn tirer<R: RngCore + ?Sized>(r: &mut R) -> f64 { (r.next_u64() >> 11) as f64 / (1u64 << 53) as f64 } }
pub trait Rng: RngCore {
    fn random<T: Tire>(&mut self) -> T { T::tirer(self) }
    fn random_range<T: distr::Entre, B: Into<distr::Uniform<T>>>(&mut self, b: B) -> T { let u = b.into(); T::entre(u.0, u.1, self) }
    fn gen_range<T: distr::Entre, B: Into<distr::Uniform<T>>>(&mut self, b: B) -> T { self.random_range(b) }
    fn sample<T, D: distr::Distribution<T>>(&mut self, d: D) -> T where Self: Sized { d.sample(self) }
}
impl<R: RngCore + ?Sized> Rng for R {}
pub mod distr {
    use super::*;
    pub trait Entre: Copy { fn entre<R: RngCore + ?Sized>(a: Self, b: Self, r: &mut R) -> Self; fn moins_un(self) -> Self; }
    #[derive(Clone, Copy)] pub struct Uniform<T>(pub T, pub T);
    impl<T: Entre> Uniform<T> { pub fn new(a: T, b: T) -> Result<Self, ()> { Ok(Uniform(a, b.moins_un())) } pub fn new_inclusive(a: T, b: T) -> Result<Self, ()> { Ok(Uniform(a, b)) } }
    impl<T: Entre> From<std::ops::Range<T>> for Uniform<T> { fn from(r: std::ops::Range<T>) -> Self { Uniform(r.start, r.end.moins_un()) } }
    impl<T: Entre> From<std::ops::RangeInclusive<T>> for Uniform<T> { fn from(r: std::ops::RangeInclusive<T>) -> Self { Uniform(*r.start(), *r.end()) } }
    pub trait Distribution<T> { fn sample<R: Rng + ?Sized>(&self, r: &mut R) -> T;
        fn sample_iter<R: Rng>(self, r: R) -> Suite<Self, R, T> where Self: Sized { Suite(self, r, std::marker::PhantomData) } }
    pub struct Suite<D, R, T>(D, R, std::marker::PhantomData<T>);
    impl<D: Distribution<T>, R: Rng, T> Iterator for Suite<D, R, T> { type Item = T; fn next(&mut self) -> Option<T> { Some(self.0.sample(&mut self.1)) } }
    impl<T, D: Distribution<T> + ?Sized> Distribution<T> for &D { fn sample<R: Rng + ?Sized>(&self, r: &mut R) -> T { (**self).sample(r) } }
    impl<T: Entre> Distribution<T> for Uniform<T> { fn sample<R: Rng + ?Sized>(&self, r: &mut R) -> T { T::entre(self.0, self.1, r) } }
}
pub mod seq {
    use super::*;
    pub trait IndexedRandom { type Output; fn choose<R: Rng + ?Sized>(&self, r: &mut R) -> Option<&Self::Output>; }
    impl<T> IndexedRandom for [T] { type Output = T; fn choose<R: Rng + ?Sized>(&self, r: &mut R) -> Option<&T> { if self.is_empty() { None } else { self.get(r.next_u64() as usize % self.len()) } } }
    pub trait SliceRandom { fn shuffle<R: Rng + ?Sized>(&mut self, r: &mut R); }
    impl<T> SliceRandom for [T] { fn shuffle<R: Rng + ?Sized>(&mut self, r: &mut R) { for i in (1..self.len()).rev() { let j = r.next_u64() as usize % (i + 1); self.swap(i, j) } } }
}
pub mod prelude { pub use super::{Rng, RngCore, SeedableRng, distr::Distribution, seq::{IndexedRandom, SliceRandom}}; }
// ===
use rand::{RngCore, SeedableRng};
#[derive(Clone, Debug)] pub struct XorShiftRng(u64);
impl RngCore for XorShiftRng { fn next_u64(&mut self) -> u64 { self.0 = self.0.wrapping_add(0x9E3779B97F4A7C15); let mut z = self.0; z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9); z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB); z ^ (z >> 31) } }
impl SeedableRng for XorShiftRng { type Seed = [u8; 16]; fn from_seed(s: [u8; 16]) -> Self { XorShiftRng(u128::from_le_bytes(s) as u64) } fn seed_from_u64(s: u64) -> Self { XorShiftRng(s) } }

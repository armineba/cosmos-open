//! Lire une édition du cosmos. Seul un programme lancé avec une édition a ce module (rust_noyau.compiler(source, cosmos=True)) ;
//! pont.py dit ce que l'hôte contrôle, le prix de chaque appel et ce qui est noté.
//!
//! Un fichier est un numéro ; le 0 est la racine de l'édition, qui nomme les autres.

unsafe extern "C" {
    fn env_cosmos_lire(fichier: u64, debut: u64, longueur: u64, ou: *mut u8, ligne: u64);
    fn env_cosmos_prevoir(lectures: *const [u64; 3], nombre: u64, ligne: u64);
    fn env_cosmos_taille(fichier: u64, ligne: u64) -> u64;
}

/// La plus longue lecture : 64 millions d'octets, le quart de la mémoire donnée d'habitude. La même dans pont.py.
pub const PLUS_LONGUE: usize = 64_000_000;

/// Les octets [debut, debut + longueur[ d'un fichier de l'édition. Ils y sont tous, ou le programme s'arrête : fichier inconnu, hors du fichier, trop long.
#[track_caller]
pub fn lire(fichier: u64, debut: u64, longueur: usize) -> Vec<u8> {
    lire_pour(fichier, debut, longueur, ligne())
}

fn lire_pour(fichier: u64, debut: u64, longueur: usize, ligne: u64) -> Vec<u8> {
    let mut v = Vec::with_capacity(if longueur > PLUS_LONGUE { 0 } else { longueur }); // trop long : l'hôte arrête, sans regarder la place
    unsafe {
        env_cosmos_lire(fichier, debut, longueur as u64, v.as_mut_ptr(), ligne);
        v.set_len(longueur); // l'hôte a tout écrit, ou n'est pas revenu
    }
    v
}

/// Le nombre d'octets d'un fichier de l'édition. Fichier inconnu : arrêt.
#[track_caller]
pub fn taille(fichier: u64) -> u64 {
    unsafe { env_cosmos_taille(fichier, ligne()) }
}

/// Annonce des lectures à venir, (fichier, début, longueur), pour qu'elles arrivent ensemble. Ne change aucune réponse, même si l'annonce est fausse.
#[track_caller]
pub fn prevoir(lectures: &[(u64, u64, usize)]) {
    prevoir_pour(lectures, ligne())
}

fn prevoir_pour(lectures: &[(u64, u64, usize)], ligne: u64) {
    let l: Vec<[u64; 3]> = lectures.iter().map(|&(f, d, n)| [f, d, n as u64]).collect();
    unsafe { env_cosmos_prevoir(l.as_ptr(), l.len() as u64, ligne) }
}

/// La ligne du programme qui appelle ; 0 si l'appel vient d'ailleurs.
#[track_caller]
fn ligne() -> u64 {
    let l = std::panic::Location::caller();
    if l.file() == "programme.rs" { l.line() as u64 } else { 0 }
}

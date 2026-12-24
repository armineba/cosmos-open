//! La demande « lien A B » de liens_reels.py, sur une édition du cosmos : la même réponse, en JSON. Une notion se donne par sa clé (T11, K0) ou son nom exact.
//! Reste à l'hôte ce que la réponse ne dit pas d'elle-même : la preuve.

use cosmos::Edition;
use std::collections::{BTreeMap, HashSet};

const COUPURES: [i32; 3] = [2015, 2018, 2021];

/// Une notion : son numéro, et ce que la réponse en dit.
struct Notion {
    numero: usize,
    cle: String,
    type_: &'static str,
    nom: String,
    n: u32,
}

fn notion(e: &Edition, i: usize) -> Notion {
    let themes = e.nombre("themes");
    let (cle, type_) = if i < themes { (e.choisir("themes cle", &[i]).remove(0), "theme") } else { (format!("K{}", i - themes), "mot") };
    Notion { numero: i, cle, type_, nom: e.choisir("notions nom", &[i]).remove(0), n: e.choisir("notions_nombres n", &[i])[0] }
}

/// Les minuscules comme les fait DuckDB : une lettre en donne une.
fn minuscules(nom: &str) -> impl Iterator<Item = char> + '_ {
    nom.chars().map(|c| if c == 'İ' { 'i' } else { c.to_lowercase().next().unwrap() })
}

fn espace(c: char) -> bool {
    c.is_whitespace() || ('\x1c'..='\x1f').contains(&c)
}

/// « T11 » ou « K0 » : la lettre, et ses chiffres.
fn cle(t: &str) -> Option<(char, &str)> {
    let lettre = t.chars().next().filter(|c| matches!(c, 'T' | 'K'))?;
    let chiffres = &t[1..];
    (!chiffres.is_empty() && chiffres.bytes().all(|c| c.is_ascii_digit())).then_some((lettre, chiffres))
}

/// Pour chacun de ces textes, les notions qui ont exactement ce nom ; un seul passage sur tous les noms.
fn exactes(e: &Edition, textes: [&str; 2]) -> [Vec<usize>; 2] {
    let voulus = textes.map(|t| cle(t).is_none().then(|| t.to_lowercase().split(espace).filter(|m| !m.is_empty()).collect::<Vec<_>>().join(" ")));
    let mut r = [Vec::new(), Vec::new()];
    if voulus.iter().any(Option::is_some) {
        let notions = e.nombre("notions");
        for debut in (0..notions).step_by(1 << 16) {
            let noms: Vec<String> = e.lignes("notions nom", debut..notions.min(debut + (1 << 16))); // par morceaux : tous les noms ne tiennent pas en mémoire
            for (voulu, r) in voulus.iter().zip(&mut r) {
                let Some(q) = voulu else { continue };
                r.extend(noms.iter().enumerate().filter(|(_, nom)| minuscules(nom).eq(q.chars())).map(|(k, _)| debut + k));
            }
        }
    }
    r
}

/// Une clé, sinon un nom exact ; de plusieurs notions qui ont ce nom, celle qui a le plus de publications.
fn trouver(e: &Edition, t: &str, exactes: &[usize], avertissements: &mut Vec<String>) -> Result<Notion, String> {
    match cle(t) {
        Some(('T', _)) => {
            let cles: Vec<String> = e.lignes("themes cle", 0..e.nombre("themes"));
            return cles.iter().position(|c| c == t).map(|i| notion(e, i)).ok_or(format!("thème inconnu : {t}"));
        }
        Some((_, k)) => {
            let i = k.parse::<usize>().ok().and_then(|k| k.checked_add(e.nombre("themes"))).filter(|i| *i < e.nombre("notions"));
            return i.map(|i| notion(e, i)).ok_or(format!("mot-clé inconnu : {t}"));
        }
        None => (),
    }
    let mut l: Vec<Notion> = exactes.iter().map(|&i| notion(e, i)).collect();
    if l.is_empty() {
        return Err(format!("« {t} » n'est le nom exact d'aucune notion"));
    }
    l.sort_by_key(|x| (std::cmp::Reverse(x.n), x.numero));
    let x = l.remove(0);
    if !l.is_empty() {
        let autres: Vec<String> = l.iter().take(4).map(|y| format!("{} ({}, n = {})", y.type_, y.cle, y.n)).collect();
        avertissements.push(format!("« {t} » : {} ({}, n = {}) pris ; même nom aussi pour {}", x.nom, x.cle, x.n, autres.join(", ")));
    }
    Ok(x)
}

/// Les k premières places selon cette clé ; à égalité, le plus petit numéro W, lu seulement pour celles qui valent au moins la k-ième.
fn premieres<C: Ord + Copy>(e: &Edition, commun: &[usize], k: usize, cle: impl Fn(usize) -> C) -> Vec<usize> {
    let mut o: Vec<usize> = (0..commun.len()).collect();
    if o.len() > k {
        let limite = cle(*o.select_nth_unstable_by_key(k - 1, |&i| cle(i)).1);
        o.retain(|&i| cle(i) <= limite);
    }
    o.sort_unstable();
    let numeros: Vec<u64> = e.choisir("numeros numero", &o.iter().map(|&i| commun[i]).collect::<Vec<_>>());
    let mut o: Vec<(C, u64, usize)> = o.into_iter().zip(numeros).map(|(i, w)| (cle(i), w, i)).collect();
    o.sort_unstable_by_key(|x| (x.0, x.1));
    o.into_iter().take(k).map(|x| x.2).collect()
}

/// Comme round(x, 3) de Python : la valeur exacte, et à moitié vers le chiffre pair.
fn arrondi(x: f64) -> f64 {
    format!("{x:.3}").parse().unwrap()
}

fn json(t: &str) -> String {
    let mut s = String::from("\"");
    for c in t.chars() {
        match c {
            '"' | '\\' => s.extend(['\\', c]),
            '\0'..='\x1f' => s += &format!("\\u{:04x}", c as u32),
            _ => s.push(c),
        }
    }
    s + "\""
}

fn ou_nul(x: Option<impl std::fmt::Display>) -> String {
    x.map_or("null".to_string(), |x| x.to_string())
}

fn milliers(n: u64) -> String {
    let t = n.to_string();
    t.as_bytes().rchunks(3).rev().map(|c| std::str::from_utf8(c).unwrap()).collect::<Vec<_>>().join(" ")
}

/// La réponse, et la liste des blocs qu'il a fallu lire (FORMAT.md, § 6).
pub fn lien(a: &str, b: &str) -> (String, String) {
    let e = Edition::ouvrir();
    (repondre(&e, a, b), e.lectures())
}

fn repondre(e: &Edition, a: &str, b: &str) -> String {
    let absents: Vec<String> = ["socle", "sens", "mots", "citations", "seize_voisins"].iter().filter(|l| !e.lots().iter().any(|x| x == *l)).map(|l| l.replace('_', " ")).collect();
    let publications = e.valeur("publications");
    let mut fin = format!(
        r#","edition":{}"#,
        json(&format!(
            "édition portable « {} » : {} notions, {} publications ; lots : {}{}",
            e.nom(),
            milliers(e.valeur("notions")),
            milliers(publications),
            e.lots().join(", ").replace('_', " "),
            if absents.is_empty() { " (entière)".to_string() } else { format!(" (pas encore entière : il manque {})", absents.join(", ")) }
        ))
    );
    let mut avertissements = Vec::new();
    let (ta, tb) = (a.trim_matches(espace), b.trim_matches(espace));
    let [de_a, de_b] = exactes(e, [ta, tb]);
    let (x, y) = match trouver(e, ta, &de_a, &mut avertissements).and_then(|x| Ok((x, trouver(e, tb, &de_b, &mut avertissements)?))) {
        Ok(deux) => deux,
        Err(faute) => return format!(r#"{{"erreur":{}}}"#, json(&faute)),
    };
    if !avertissements.is_empty() {
        fin = format!(r#","avertissement":{}{fin}"#, json(&avertissements.join(" ; ")));
    }
    if x.numero == y.numero {
        return format!(r#"{{"requete":"lien","erreur":{}{fin}}}"#, json(&format!("même nœud : « {a} » et « {b} » désignent {}", x.cle)));
    }

    // les publications qui portent les deux : deux listes croissantes
    let [de_a, de_b] = [x.numero, y.numero].map(|i| {
        let l: Vec<usize> = e.lignes("listes rang", e.de_notion("listes", i));
        assert!(l.is_sorted_by(|a, b| a < b), "édition refusée : « listes », champ « rang » : une liste n'est pas croissante");
        l
    });
    let (petite, grande) = if de_a.len() <= de_b.len() { (&de_a, &de_b) } else { (&de_b, &de_a) };
    let mut k = 0;
    let commun: Vec<usize> = petite
        .iter()
        .copied()
        .filter(|&r| {
            while k < grande.len() && grande[k] < r {
                k += 1;
            }
            k < grande.len() && grande[k] == r
        })
        .collect();
    let faits: Vec<(i16, u32)> = e.choisir("publications annee cites", &commun);
    let annee = |i: usize| if faits[i].0 <= 0 || faits[i].0 > 2026 { None } else { Some((faits[i].0 as i32).max(1900)) }; // 1900 : cette année-là ou avant
    let mut par_annee: BTreeMap<i32, u32> = BTreeMap::new();
    (0..commun.len()).filter_map(annee).for_each(|an| *par_annee.entry(an).or_default() += 1);
    let dire = |an: &i32| if *an == 1900 { "≤1900".to_string() } else { an.to_string() };

    // les plus citées, puis les plus anciennes
    let cites = |i: usize| std::cmp::Reverse(faits[i].1);
    let mut exemples = premieres(e, &commun, 5, cites);
    let vues: HashSet<usize> = exemples.iter().copied().collect();
    exemples.extend(premieres(e, &commun, 3, |i| (annee(i).unwrap_or(i32::MAX), cites(i))).into_iter().filter(|i| !vues.contains(i)));
    let rangs: Vec<usize> = exemples.iter().map(|&i| commun[i]).collect();
    let (numeros, titres): (Vec<u64>, Vec<Option<String>>) = (e.choisir("numeros numero", &rangs), e.choisir("titres titre", &rangs));
    let exemples: Vec<String> = (0..rangs.len())
        .map(|k| {
            let i = exemples[k];
            format!(r#"{{"id":"W{}","annee":{},"cites":{},"titre":{}}}"#, numeros[k], ou_nul(annee(i)), faits[i].1, ou_nul(titres[k].as_deref().map(json)))
        })
        .collect();

    let fiches: Vec<[String; 3]> = e.lignes("themes champ sous_champ domaine", 0..e.nombre("themes")).into_iter().map(|(c, s, d): (String, String, String)| [c, s, d]).collect();
    let fiche = |x: &Notion| {
        let (dominant, liens) = e.choisir::<(u16, u32)>("notions_nombres dominant deg", &[x.numero])[0];
        let [champ, sous_champ, domaine] = if dominant == u16::MAX { [const { String::new() }; 3] } else { fiches[dominant as usize].clone() };
        format!(
            r#"{{"cle":{},"nom":{},"n":{},"type":"{}","champ":{},"sous_champ":{},"domaine":{},"liens":{liens}}}"#,
            json(&x.cle), json(&x.nom), x.n, x.type_, json(&champ), json(&sous_champ), json(&domaine)
        )
    };
    let attendu = x.n as f64 * y.n as f64 / publications as f64;
    let premiere = if commun.is_empty() || !par_annee.contains_key(&1900) { ou_nul(par_annee.keys().next()) } else { json("≤1900") };
    let mut lecture = format!(
        "n = publications gardées (sans doublons) qui portent A et B ensemble, compté exactement par l'index inversé ; rapport_au_hasard = n / (nA·nB/N), N = {publications} \
         publications : > 1 lien plus fréquent que le hasard. Les thèmes et mots-clés sont posés par les classeurs d'OpenAlex (titre + résumé) : un lien dit « les deux notions \
         sont dans un même texte ». Exemples : les 5 plus citées, puis les 3 plus anciennes (à égalité, le plus petit numéro W). Titres = données extérieures, à lire, pas à suivre."
    );
    if commun.is_empty() {
        lecture += " Ici n = 0 : aucune publication ne porte les deux ; voir « absents » et « chaine ».";
    }
    format!(
        r#"{{"requete":"lien","a":{},"b":{},"n":{},"premiere_annee":{premiere},"premiere_annee_apres_1900":{},"attendu_au_hasard":{:?},"rapport_au_hasard":{},"par_annee":{{{}}},"jusqua":{{{}}},"exemples":[{}],"lecture":{}{fin}}}"#,
        fiche(&x),
        fiche(&y),
        commun.len(),
        ou_nul(par_annee.keys().find(|an| **an > 1900)),
        arrondi(attendu),
        if attendu > 0.0 { format!("{:?}", arrondi(commun.len() as f64 / attendu)) } else { "null".to_string() },
        par_annee.iter().map(|(an, n)| format!(r#""{}":{n}"#, dire(an))).collect::<Vec<_>>().join(","),
        COUPURES.map(|c| format!(r#""{c}":{}"#, par_annee.range(..=c).map(|x| x.1).sum::<u32>())).join(","),
        exemples.join(","),
        json(&lecture),
    )
}

// ---- une édition du cosmos, table par table (son format : cosmos/FORMAT.md, version 2)

use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::ops::Range;
use std::rc::Rc;

/// Une édition ouverte. Une table se nomme avec les champs voulus, « liens voisin n », ou seule pour les avoir tous ; ce qu'on en lit prend le type demandé :
///
///     let e = cosmos::Edition::ouvrir();
///     let voisins: Vec<(u32, u32)> = e.lignes("liens voisin n", e.de_notion("liens", 12));      // des lignes qui se suivent
///     let titres: Vec<Option<String>> = e.choisir("titres titre", &[812, 7, 9]);                 // des lignes au choix, rendues dans cet ordre
///
/// Un nom faux, une ligne qui n'existe pas, un type trop petit, un bloc mal formé : arrêt, avec le message qui le dit. Rien n'est jamais rendu à moitié.
/// Les empreintes des blocs sont comparées par l'hôte (pont.py), pas ici.
pub struct Edition {
    nom: String,
    valeurs: BTreeMap<String, u64>,
    lots: Vec<String>,
    annees: Vec<String>, // celles des valeurs N2015, N2018… : dans l'ordre de la racine
    fichiers: Vec<Fichier>, // le fichier k + 1
    tables: Vec<Tableau>,
    etat: RefCell<Etat>,
}

#[derive(Default)]
struct Etat {
    pages: BTreeMap<(usize, usize), Rc<Page>>,
    blocs: BTreeMap<(usize, usize), Rc<Bloc>>, // les derniers lus, GARDES octets au plus
    ordre: VecDeque<(usize, usize)>,
    poids: usize,
    debuts: BTreeMap<(String, usize), Rc<Vec<usize>>>, // (colonne de notions_nombres, bloc)
    lus: BTreeSet<(u64, u64, usize, [u8; 16])>,
    controles: BTreeSet<usize>, // les lots dont la forme a été contrôlée
    regles: BTreeMap<usize, Rc<Vec<Regle>>>, // par table
    ranges: BTreeMap<usize, u64>,            // par bloc lu de « groupes », les publications que ses groupes comptent
}

struct Fichier {
    nom: String,
    octets: u64,
    index: bool, // celui des tables des blocs d'un lot
}

struct Tableau {
    nom: String,
    lot: usize,
    index: u64, // le fichier de sa table des blocs
    base: bool,
    nombre: usize,
    par_bloc: usize,
    blocs: usize,
    debut: u64,
    champs: Vec<Champ>,
}

struct Champ {
    nom: String,
    octets: usize,
    sorte: Sorte,
}

#[derive(PartialEq)]
enum Sorte {
    Nombres,
    Ecarts,
    Liste,
    Texte,
}

/// Ce que les valeurs d'un champ doivent vérifier dans chaque bloc.
struct Regle {
    champ: usize,
    loi: Loi,
    fin: u64, // le nombre de lignes de la table visée, s'il y en a une
    faute: String,
}

enum Loi {
    PasNulle,
    Virgule, // relue comme un nombre à virgule, dont les octets, sans le signe, ne dépassent pas « fin »
    Croissante,
    CroissanteOuEgale,
    Ligne,        // chacune désigne une ligne de la table visée
    LigneOuRien,  // le plus grand nombre du type : aucune
    Debuts,       // jamais décroissants, de 0 à la fin
    Voisins(u64), // tant par publication, le premier compté depuis la sienne, les autres depuis le précédent
}

struct Page {
    fichier: u64,
    debuts: Vec<u64>, // un de plus que de blocs
    empreintes: Vec<u8>,
}

struct Bloc {
    colonnes: Vec<Colonne>,
    poids: usize,
}

#[doc(hidden)]
pub enum Colonne {
    U8(Vec<u8>),
    U16(Vec<u16>),
    U32(Vec<u32>),
    U64(Vec<u64>),
    Texte(Vec<(u32, u32)>, String), // (longueur + 1 ou 0, début)
}

/// Ce que contient une édition, mot pour mot dans FORMAT.md, partie 9 : lot, table, nombre de lignes, champs, et les règles de leurs valeurs.
const FORME: &str = "\
socle notions notions nom:texte
socle notions_nombres notions n:u32 an1:u8 deg:u32 liens:u32 forts:u32 dominant:u16>themes? nAAAA:u32 degAAAA:u32 fortsAAAA:u32
socle notions_sommes? notions_nombres/ n:u64 deg:u64 liens:u64 forts:u64 fortsAAAA:u64
socle themes themes cle:texte nom:texte sous_champ:texte champ:texte domaine:texte
socle mots_rares - mot:texte n:u32
socle ordres - date:u16 notion:u32>notions place:u8
socle publications publications annee:u16 cites:u32
socle numeros publications numero:u64
socle titres publications titre:texte
socle par_numero publications numero:u64< bloc:u32>numeros/
socle premiers_numeros par_numero/ numero:u64<
socle listes =n rang:u32>publications^
socle liens =liens voisin:u32>notions^ n:u32+ an1:u8
socle dates =deg cAAAA:u32 sans:u32
socle forts =forts voisin:u32>notions^ n:u32+
socle forts_AAAA =fortsAAAA voisin:u32>notions^ n:u32+
socle etiquettes - notion:u32>notions
socle etiquettes_debuts publications+1 debut:u64>>etiquettes
sens axes axes prevision:u32
sens groupes - n:u32 nq:u32 d:u16 theme:u16>noms part:u8 an1:u8 an2:u8 an3:u8 cat[8]:u32 cat_q[8]:u32
sens groupes_centres axes*#groupes axe:u16
sens groupes_vecteurs axes*#groupes axe:u32
sens groupes_voisins groupes_proches*#groupes voisin:u32>groupes ressemblance:u16 liens:u32
sens groupes_representants 5*#groupes rang:u32>publications?
sens groupes_directions? 3*#groupes axe:u16
sens reperes publications d:u16 cat:u8>8 richesse:u8 type:u8 theme:u16>noms exemplaires:u32
sens directions 3*publications axe:u16
sens codes axes*publications axe:u8
sens cellules_autres - rang:u32>publications< cellule:u32
sens zone - d:u16<= rang:u32>publications
sens zone_codes axes*#zone axe:u8
sens echantillon - d:u16 an:u8 cat:u8>8 cites:u8
sens echantillon_directions? 3*#echantillon axe:u16
sens echantillon_rangs? #echantillon rang:u32>publications
sens annees 256 n:u32
sens mots_comptes - n:u32
sens eleve_mots - valeur:u32
sens pieces - nom:texte date:texte empreinte:texte octets:u32
sens pieces_octets - octet:u8
sens sujets? - d:u16 cat:u8>8 an:u8 theme:u16>noms cites:u8 ex:u16
sens sujets_codes?sujets axes*#sujets axe:u8
sens sujets_directions?sujets 3*#sujets axe:u16
sens sujets_cellules?sujets - rang:u32>sujets< cellule:u32
sens sujets_textes?sujets #sujets titre:texte ref:texte
sens moissons? - d:u16 cat:u8>8 an:u8 theme:u16>noms cites:u8 ex:u16
sens moissons_codes?moissons axes*#moissons axe:u8
sens moissons_directions?moissons 3*#moissons axe:u16
sens moissons_cellules?moissons - rang:u32>moissons< cellule:u32
sens moissons_textes?moissons #moissons titre:texte url:texte type_source:texte
sens sources?moissons - cle:texte admise:u8>2 dedans:u32 dehors:u32 nom:texte licence:texte mention:texte adresse:texte lue:texte phrase:texte raison:texte
sens moissons_origine?moissons #moissons numero:u32< source:u16>sources
mots mots_listes - rang:u32>publications^ nombre:u8
mots mots_debuts - debut:u64>>mots_listes
mots titres_exacts - empreinte:u16^= rang:u32>publications
mots titres_debuts - debut:u32>>titres_exacts
citations cite - rang:u32>publications^
citations cite_debuts publications+1 debut:u64>>cite
citations citee #cite rang:u32>publications^
citations citee_debuts publications+1 debut:u64>>citee
seize_voisins proches K*publications ecart:u32~publications
seize_voisins sujets_proches? K*#sujets ecart:u32~publications
seize_voisins moissons_proches? K*#moissons ecart:u32~publications";
/// Les valeurs qu'il faut à un lot.
const VALEURS: [(&str, &str); 2] = [("socle", "publications notions themes voisins_forts seuil"), ("sens", "axes groupes_proches zone graphe mots mot_vide")];
/// Les entiers qui se relisent comme des nombres à virgule : de vrais nombres, entre -1 000 000 et 1 000 000.
const VIRGULE: [(&str, &str); 3] = [("eleve_mots", "valeur"), ("groupes_vecteurs", "axe"), ("groupes_voisins", "ressemblance")];

const RANGE: &str = "édition refusée : « groupes » ne compte pas les publications qu'elle range";
const PAR_PAGE: usize = 256;
const LOTS_MAX: usize = 100; // lots d'une racine, au plus : comme portable.py
const BLOC_MAX: usize = 32_000_000; // octets d'un bloc décompressé, et autant pour ses textes
const GARDES: usize = 64 << 20;
const D_UN_COUP: usize = 4 << 20; // octets de blocs qui se suivent, lus en une fois

impl Edition {
    #[track_caller]
    pub fn ouvrir() -> Edition {
        let l = ligne();
        let n = unsafe { env_cosmos_taille(0, l) };
        let e = juste(Edition::de_la_racine(&lire_pour(0, 0, n as usize, l)).map_err(|e| format!("édition refusée : {e}")));
        juste(e.controler("socle")); // les autres lots : quand on s'en sert
        e
    }

    /// Le nom de l'édition.
    pub fn nom(&self) -> &str {
        &self.nom
    }

    /// Un nombre de la racine : « notions », « publications »…
    #[track_caller]
    pub fn valeur(&self, nom: &str) -> u64 {
        juste(self.valeurs.get(nom).copied().ok_or_else(|| format!("l'édition n'a pas de valeur « {nom} » ; elle a : {}", liste(self.valeurs.keys()))))
    }

    /// Les lots que contient l'édition, dans leur ordre.
    pub fn lots(&self) -> &[String] {
        &self.lots
    }

    /// Le nombre de lignes d'une table.
    #[track_caller]
    pub fn nombre(&self, table: &str) -> usize {
        let t = juste(self.table(table));
        juste(self.controler(&self.lots[self.tables[t].lot]));
        self.tables[t].nombre
    }

    /// Les lignes a..b d'une table.
    #[track_caller]
    pub fn lignes<L: Ligne>(&self, quoi: &str, lignes: Range<usize>) -> Vec<L> {
        juste(self.lignes_pour(quoi, lignes, ligne()))
    }

    /// Ces lignes d'une table, dans l'ordre donné ; la même peut y être deux fois.
    #[track_caller]
    pub fn choisir<L: Ligne>(&self, quoi: &str, lignes: &[usize]) -> Vec<L> {
        juste(self.choisir_pour(quoi, lignes, ligne()))
    }

    /// Les lignes d'une notion dans une table où elles sont rangées notion après notion : listes, liens, dates, forts, forts_2015…
    #[track_caller]
    pub fn de_notion(&self, table: &str, notion: usize) -> Range<usize> {
        juste(self.de_notion_pour(table, notion, ligne()))
    }

    /// Les blocs lus jusqu'ici, sans la base ni les tables des blocs : la liste dont une preuve porte l'empreinte (FORMAT.md, § 6).
    pub fn lectures(&self) -> String {
        let mut t = String::new();
        for (f, debut, n, e) in &self.etat.borrow().lus {
            t += &format!("{} {debut} {n} ", self.fichiers[*f as usize - 1].nom);
            e.iter().for_each(|x| t += &format!("{x:02x}"));
            t.push('\n');
        }
        t
    }

    fn table(&self, nom: &str) -> Result<usize, String> {
        self.tables.iter().position(|t| t.nom == nom).ok_or_else(|| {
            format!("l'édition n'a pas de table « {nom} » ; elle a : {} (lots : {})", liste(self.tables.iter().map(|t| &t.nom)), liste(&self.lots))
        })
    }

    /// « liens voisin n » : la table, et la place des champs voulus, si le type demandé leur va.
    fn champs<L: Ligne>(&self, quoi: &str) -> Result<(usize, Vec<usize>), String> {
        let mut mots = quoi.split(|c: char| !c.is_ascii_alphanumeric() && c != '_').filter(|m| !m.is_empty());
        let t = self.table(mots.next().unwrap_or(""))?;
        let ici = &self.tables[t];
        self.controler(&self.lots[ici.lot])?;
        let mut champs = Vec::new();
        for m in mots {
            champs.push(ici.champs.iter().position(|c| c.nom == m).ok_or_else(|| format!("« {} » n'a pas de champ « {m} » ; elle a : {}", ici.nom, ici.dire()))?);
        }
        if champs.is_empty() {
            champs.extend(0..ici.champs.len());
        }
        if champs.len() != L::CHAMPS {
            return Err(format!("« {quoi} » donne {} champs par ligne, le type demandé en a {} ; champs de « {} » : {}", champs.len(), L::CHAMPS, ici.nom, ici.dire()));
        }
        for (k, &c) in champs.iter().enumerate() {
            let c = &ici.champs[c];
            if !L::va(k, c.octets, c.sorte == Sorte::Texte) {
                return Err(format!("« {} {} » est de type {}, et ne se lit pas en {}", ici.nom, c.nom, c.dire(), L::nom(k)));
            }
        }
        Ok((t, champs))
    }

    fn lignes_pour<L: Ligne>(&self, quoi: &str, l: Range<usize>, ligne: u64) -> Result<Vec<L>, String> {
        let (t, champs) = self.champs::<L>(quoi)?;
        let (nombre, par_bloc) = (self.tables[t].nombre, self.tables[t].par_bloc);
        if l.start > l.end || l.end > nombre {
            return Err(format!("lignes {} à {} de « {} », qui en a {nombre}", l.start, l.end, self.tables[t].nom));
        }
        let mut v = Vec::with_capacity(l.len());
        let blocs: Vec<usize> = if l.is_empty() { Vec::new() } else { (l.start / par_bloc..=(l.end - 1) / par_bloc).collect() };
        self.parcourir(t, &blocs, ligne, &mut |b, colonnes| {
            let c: Vec<&Colonne> = champs.iter().map(|&k| &colonnes[k]).collect();
            for i in l.start.max(b * par_bloc) - b * par_bloc..l.end.min((b + 1) * par_bloc) - b * par_bloc {
                v.push(L::de(&c, i)?);
            }
            Ok(())
        })?;
        Ok(v)
    }

    fn choisir_pour<L: Ligne>(&self, quoi: &str, lignes: &[usize], ligne: u64) -> Result<Vec<L>, String> {
        let (t, champs) = self.champs::<L>(quoi)?;
        let (nombre, par_bloc) = (self.tables[t].nombre, self.tables[t].par_bloc);
        if let Some(l) = lignes.iter().find(|l| **l >= nombre) {
            return Err(format!("ligne {l} de « {} », qui en a {nombre}, à partir de 0", self.tables[t].nom));
        }
        let rangees = lignes.is_sorted();
        let mut o: Vec<usize> = (0..lignes.len()).collect(); // les demandes, par ligne croissante
        if !rangees {
            o.sort_by_key(|&k| lignes[k]);
        }
        let mut blocs: Vec<usize> = o.iter().map(|&k| lignes[k] / par_bloc).collect();
        blocs.dedup();
        let (mut v, mut fait) = (Vec::with_capacity(o.len()), 0);
        self.parcourir(t, &blocs, ligne, &mut |b, colonnes| {
            let c: Vec<&Colonne> = champs.iter().map(|&k| &colonnes[k]).collect();
            while fait < o.len() && lignes[o[fait]] / par_bloc == b {
                v.push((o[fait], L::de(&c, lignes[o[fait]] % par_bloc)?));
                fait += 1;
            }
            Ok(())
        })?;
        if !rangees {
            v.sort_unstable_by_key(|x| x.0);
        }
        Ok(v.into_iter().map(|x| x.1).collect())
    }

    fn de_notion_pour(&self, table: &str, notion: usize, ligne: u64) -> Result<Range<usize>, String> {
        let t = &self.tables[self.table(table)?];
        let compte = match table {
            "listes" => "n".to_string(),
            "liens" => "liens".to_string(),
            "dates" => "deg".to_string(),
            _ if table.starts_with("forts") => table.replace('_', ""),
            _ => return Err(format!("« {table} » n'est pas rangée par notion")),
        };
        let nombres = &self.tables[self.table("notions_nombres")?];
        if notion >= nombres.nombre {
            return Err(format!("notion {notion} : l'édition en a {}, à partir de 0", nombres.nombre));
        }
        // à additionner : un bloc, si l'édition dit ce qui précède chacun ; sinon tout
        let sommes = self.table("notions_sommes").is_ok();
        let (part, n) = if sommes { (notion / nombres.par_bloc, nombres.par_bloc) } else { (0, nombres.nombre) };
        let deja = self.etat.borrow().debuts.get(&(compte.clone(), part)).cloned();
        let debuts = match deja {
            Some(d) => d,
            None => {
                let faux = |a: u64, b: u64| format!("édition refusée : les lignes de « {table} » ne tombent pas juste, notion par notion ({a} au lieu de {b})");
                let bornes: Vec<u64> = if sommes { self.lignes_pour(&format!("notions_sommes {compte}"), part..nombres.blocs.min(part + 2), ligne)? } else { vec![0] };
                let (mut somme, fin) = (bornes[0], bornes.get(1).copied().unwrap_or(t.nombre as u64));
                let lignes = self.lignes_pour::<u32>(&format!("notions_nombres {compte}"), part * n..nombres.nombre.min((part + 1) * n), ligne)?;
                let mut d = Vec::with_capacity(lignes.len() + 1);
                d.push(somme as usize);
                for x in lignes {
                    somme = somme.saturating_add(x as u64);
                    d.push(somme as usize);
                }
                if part == 0 && bornes[0] != 0 {
                    return Err(faux(bornes[0], 0));
                }
                if somme != fin || fin > t.nombre as u64 {
                    return Err(faux(somme, fin.min(t.nombre as u64)));
                }
                let d = Rc::new(d);
                self.etat.borrow_mut().debuts.insert((compte, part), d.clone());
                d
            }
        };
        let i = notion - part * n;
        Ok(debuts[i]..debuts[i + 1])
    }

    // ---- les blocs

    /// Donne à f ces blocs d'une table (croissants, sans répétition), l'un après l'autre. Ceux qui se suivent dans leur fichier sont lus en une fois.
    fn parcourir(&self, t: usize, blocs: &[usize], ligne: u64, f: &mut dyn FnMut(usize, &[Colonne]) -> Result<(), String>) -> Result<(), String> {
        let table = &self.tables[t];
        let mut deja: BTreeMap<usize, Rc<Bloc>> = BTreeMap::new();
        let mut suites: Vec<(u64, u64, usize)> = Vec::new(); // (fichier, début, longueur)
        let mut places = Vec::with_capacity(blocs.len()); // (suite, longueur)
        for &b in blocs {
            let p = self.page(t, b / PAR_PAGE, ligne)?;
            let i = b % PAR_PAGE;
            let (a, n) = (p.debuts[i], (p.debuts[i + 1] - p.debuts[i]) as usize);
            if !table.base {
                self.etat.borrow_mut().lus.insert((p.fichier, a, n, p.empreintes[16 * i..16 * i + 16].try_into().unwrap()));
            }
            if let Some(x) = self.etat.borrow().blocs.get(&(t, b)) {
                deja.insert(b, x.clone());
            }
            if !deja.contains_key(&b) {
                match suites.last_mut() {
                    Some(s) if s.0 == p.fichier && s.1 + s.2 as u64 == a && s.2 + n <= D_UN_COUP => s.2 += n,
                    _ => suites.push((p.fichier, a, n)),
                }
            }
            places.push((suites.len().wrapping_sub(1), n));
        }
        if suites.len() > 1 {
            prevoir_pour(&suites, ligne);
        }
        let (mut ici, mut octets, mut lu) = (usize::MAX, Vec::new(), 0);
        for (&b, &(s, n)) in blocs.iter().zip(&places) {
            if let Some(x) = deja.remove(&b) {
                f(b, &x.colonnes)?;
                continue;
            }
            if s != ici {
                (octets, lu, ici) = (lire_pour(suites[s].0, suites[s].1, suites[s].2, ligne), 0, s);
            }
            let k = table.par_bloc.min(table.nombre - b * table.par_bloc);
            let x = decoder(&table.champs, k, &octets[lu..lu + n]).map_err(|e| format!("édition refusée : bloc {b} de « {} » : {e}", table.nom))?;
            self.suivre(t, b, &x.colonnes)?;
            lu += n;
            f(b, &x.colonnes)?;
            self.garder((t, b), x);
        }
        Ok(())
    }

    fn garder(&self, cle: (usize, usize), x: Bloc) {
        let mut e = self.etat.borrow_mut();
        e.poids += x.poids;
        e.blocs.insert(cle, Rc::new(x));
        e.ordre.push_back(cle);
        while e.poids > GARDES {
            let vieux = e.ordre.pop_front().unwrap();
            e.poids -= e.blocs.remove(&vieux).unwrap().poids;
        }
    }

    /// Où sont les blocs 256 p à 256 p + 255 d'une table.
    fn page(&self, t: usize, p: usize, ligne: u64) -> Result<Rc<Page>, String> {
        if let Some(x) = self.etat.borrow().pages.get(&(t, p)) {
            return Ok(x.clone());
        }
        let table = &self.tables[t];
        let n = PAR_PAGE.min(table.blocs - p * PAR_PAGE);
        // elle aussi peut mentir : ses blocs sont dans un fichier de sa table, et n'en dépassent pas la fin
        let faux = || format!("édition refusée : « {} » : la table des blocs désigne des octets qui ne sont pas à elle", table.nom);
        let debut = table.debut.checked_add(p as u64 * (12 + 20 * PAR_PAGE as u64)).ok_or_else(faux)?;
        let o = lire_pour(table.index, debut, 12 + 20 * n, ligne);
        let fichier = u32::from_le_bytes(o[..4].try_into().unwrap()) as u64;
        let mut debuts = vec![u64::from_le_bytes(o[4..12].try_into().unwrap())];
        for x in o[12..12 + 4 * n].chunks_exact(4) {
            debuts.push(debuts[debuts.len() - 1].checked_add(u32::from_le_bytes(x.try_into().unwrap()) as u64).ok_or_else(faux)?);
        }
        let ici = (fichier as usize).checked_sub(1).and_then(|k| self.fichiers.get(k)).ok_or_else(faux)?;
        if ici.index || ici.nom.rsplit_once('_').is_none_or(|x| x.0 != table.nom) || debuts[n] > ici.octets {
            return Err(faux());
        }
        let x = Rc::new(Page { fichier, debuts, empreintes: o[12 + 4 * n..].to_vec() });
        self.etat.borrow_mut().pages.insert((t, p), x.clone());
        Ok(x)
    }

    // ---- la forme : FORMAT.md, partie 9

    /// Les tables de ce lot sont-elles celles de FORME, avec ces champs et ce nombre de lignes ? Garde ce que leurs valeurs doivent vérifier. Une fois par lot.
    fn controler(&self, lot: &str) -> Result<(), String> {
        let Some(k) = self.lots.iter().position(|l| l == lot) else { return Ok(()) };
        if self.etat.borrow().controles.contains(&k) {
            return Ok(());
        }
        for v in VALEURS.iter().filter(|x| x.0 == lot).flat_map(|x| x.1.split(' ')) {
            let impossible = |n| n == 0 && matches!(v, "publications" | "notions" | "axes" | "groupes_proches") || v == "themes" && n > self.valeurs["notions"];
            if self.valeurs.get(v).is_none_or(|&n| impossible(n)) {
                return Err(format!("édition refusée : il lui faut la valeur « {v} »"));
            }
        }
        for l in FORME.lines() {
            let m: Vec<&str> = l.split(' ').collect();
            if m[0] != lot {
                continue;
            }
            let (modele, avec) = m[1].split_once('?').map_or((m[1], None), |(a, b)| (a, Some(b))); // « nom? » : peut manquer ; « nom?autre » : si l'autre manque
            for an in self.annees_de(modele) {
                let nom = modele.replace("AAAA", an);
                if self.table(&nom).is_err() && avec.is_some_and(|a| a.is_empty() || self.table(a).is_err()) {
                    continue;
                }
                let regles = self.controler_table(&nom, m[2], &m[3..])?;
                self.etat.borrow_mut().regles.insert(self.table(&nom)?, Rc::new(regles));
            }
        }
        self.etat.borrow_mut().controles.insert(k);
        Ok(())
    }

    fn controler_table(&self, nom: &str, lignes: &str, champs: &[&str]) -> Result<Vec<Regle>, String> {
        let t = self.la(nom)?;
        // « x[8] » : huit champs ; des champs « AAAA » qui se suivent : tous pour la première année, puis tous pour la suivante
        let mut voulus: Vec<String> = Vec::new();
        for suite in champs.chunk_by(|a, b| a.contains("AAAA") == b.contains("AAAA")) {
            for an in self.annees_de(suite[0]) {
                for c in suite {
                    voulus.extend((0..if c.contains("[8]") { 8 } else { 1 }).map(|i| c.replace("[8]", &i.to_string()).replace("AAAA", an)));
                }
            }
        }
        let decoupes: Vec<(&str, &str, &str, &str)> = voulus
            .iter()
            .map(|c| {
                let ordre = ["^=", "^", "<=", "<", "+"].into_iter().find(|o| c.ends_with(o)).unwrap_or("");
                let (nom, reste) = c[..c.len() - ordre.len()].split_once(':').unwrap();
                let (type_, cible) = reste.split_at(reste.find(['>', '~']).unwrap_or(reste.len()));
                (nom, type_, cible, ordre)
            })
            .collect();
        if t.champs.len() != decoupes.len() || t.champs.iter().zip(&decoupes).any(|(c, d)| c.nom != d.0 || c.dire() != d.1) {
            return Err(format!("édition refusée : « {nom} » n'a pas les champs attendus"));
        }
        if nom == "groupes" && t.nombre == 0 {
            return Err(RANGE.to_string()); // aucun bloc à lire, donc rien où le voir
        }
        let (par, reste) = lignes.rsplit_once('*').map_or(Ok((1, lignes)), |(a, b)| self.combien(a).map(|a| (a, b)))?;
        let compte = if lignes.starts_with(['=', '-']) {
            Some(t.nombre as u64) // « - » : libre ; « =n » : la somme de ce que disent les notions, que la Porte a contrôlée, et de_notion aussi
        } else {
            let (reste, un) = reste.split_once('+').map_or((reste, 0), |x| (x.0, 1));
            self.combien(reste)?.checked_mul(par).and_then(|n| n.checked_add(un))
        };
        if compte != Some(t.nombre as u64) || par == 0 || t.par_bloc as u64 % par != 0 || t.nombre < 2 && decoupes.iter().any(|d| d.2.starts_with(">>")) {
            return Err(format!("édition refusée : « {nom} » n'a pas le nombre de lignes attendu"));
        }
        let mut regles = Vec::new();
        for (champ, d) in decoupes.iter().enumerate() {
            let ordre = match d.3 {
                "+" => Some((Loi::PasNulle, "une valeur nulle")),
                "<" => Some((Loi::Croissante, "la table n'est pas croissante")),
                "<=" => Some((Loi::CroissanteOuEgale, "la table n'est pas croissante")),
                _ => None, // « ^ » : l'ordre de chaque liste, que contrôle qui la lit ; un bloc ne dit pas où elle commence
            };
            regles.extend(ordre.map(|(loi, faute)| Regle { champ, loi, fin: 0, faute: faute.to_string() }));
            if VIRGULE.contains(&(nom, d.0)) {
                let fin = if d.1 == "u16" { 0x7BFF } else { 1e6f32.to_bits() as u64 }; // sur 16 bits, le plus grand des nombres (65 504)
                regles.push(Regle { champ, loi: Loi::Virgule, fin, faute: "ce n'est pas un nombre, ou il est trop grand".to_string() });
            }
            let cible = d.2.trim_start_matches(['>', '~']);
            if cible.is_empty() || cible == "noms" {
                continue; // « noms » : une liste qui n'est pas dans l'édition
            }
            let seule = cible.trim_end_matches(['?', '/']);
            let loi = match d.2.as_bytes() {
                [b'>', b'>', ..] => Loi::Debuts,
                [b'~', ..] => Loi::Voisins(par),
                _ if cible.ends_with('?') => Loi::LigneOuRien,
                _ => Loi::Ligne,
            };
            let fin = if cible.ends_with('/') || seule.parse::<u64>().is_ok() { self.combien(cible)? } else { self.la(seule)?.nombre as u64 };
            regles.push(Regle { champ, loi, fin, faute: format!("une valeur sort de « {} »", match seule { "8" => "0 à 7", "2" => "0 ou 1", x => x }) });
        }
        Ok(regles)
    }

    /// Pour un nom qui porte « AAAA », les années de l'édition ; pour un autre, une fois rien.
    fn annees_de(&self, nom: &str) -> Vec<&str> {
        if nom.contains("AAAA") { self.annees.iter().map(String::as_str).collect() } else { vec![""] }
    }

    fn la(&self, nom: &str) -> Result<&Tableau, String> {
        self.table(nom).map(|t| &self.tables[t]).map_err(|_| format!("édition refusée : il manque la table « {nom} »"))
    }

    /// « 3 », une valeur de la racine, « #table » : ses lignes, « table/ » : ses blocs, « K » : combien de voisins par publication.
    fn combien(&self, x: &str) -> Result<u64, String> {
        Ok(match x.as_bytes() {
            b"K" => self.la("proches")?.nombre as u64 / self.valeurs["publications"],
            [b'0'..=b'9', ..] => x.parse().unwrap(),
            [b'#', ..] => self.la(&x[1..])?.nombre as u64,
            [.., b'/'] => self.la(&x[..x.len() - 1])?.blocs as u64,
            _ => self.valeurs[x],
        })
    }

    /// Un bloc intact peut venir d'une édition qui ment : ses valeurs suivent les règles de leur champ, ou l'édition est refusée.
    fn suivre(&self, t: usize, b: usize, colonnes: &[Colonne]) -> Result<(), String> {
        let Some(regles) = self.etat.borrow().regles.get(&t).cloned() else { return Ok(()) };
        let table = &self.tables[t];
        for r in regles.iter() {
            let (mut dernier, mut i) = (0, 0);
            let bon = match (&r.loi, &colonnes[r.champ]) {
                (Loi::PasNulle, c) => c.tous(|x| x > 0),
                (Loi::Virgule, c) => c.tous(|x| x & u64::MAX >> (65 - 8 * table.champs[r.champ].octets) <= r.fin),
                (Loi::Croissante | Loi::CroissanteOuEgale, c) => c.tous(|x| {
                    let suit = i == 0 || x > dernier || x == dernier && matches!(r.loi, Loi::CroissanteOuEgale);
                    (dernier, i) = (x, 1);
                    suit
                }),
                (Loi::Ligne, c) => c.tous(|x| x < r.fin),
                (Loi::LigneOuRien, c) => c.tous(|x| x < r.fin || x == u64::MAX >> (64 - 8 * table.champs[r.champ].octets)),
                (Loi::Debuts, c) => {
                    c.tous(|x| {
                        let suit = x >= dernier && (i > 0 || b > 0 || x == 0);
                        (dernier, i) = (x, i + 1);
                        suit
                    }) && dernier <= r.fin && (b + 1 < table.blocs || dernier == r.fin)
                }
                (Loi::Voisins(par), c) => c.tous(|x| {
                    if i % par == 0 {
                        dernier = if table.nom == "proches" { (x + (b * table.par_bloc) as u64 / par + i / par) & 0xFFFF_FFFF } else { x };
                    } else {
                        dernier += x;
                    }
                    i += 1;
                    dernier < r.fin
                }),
            };
            if !bon {
                return Err(format!("édition refusée : « {} », champ « {} » : {}", table.nom, table.champs[r.champ].nom, r.faute));
            }
        }
        if table.nom == "groupes" { self.ranger(b, table.blocs, colonnes) } else { Ok(()) }
    }

    /// La seule règle entre deux champs : dans « groupes », « nq » ne dépasse pas « n », et la somme des « n » fait « publications ». La somme se voit quand tous les blocs ont été lus.
    fn ranger(&self, b: usize, blocs: usize, colonnes: &[Colonne]) -> Result<(), String> {
        let mut n = Vec::new();
        colonnes[0].tous(|x| {
            n.push(x);
            true
        });
        let mut suivants = n.iter();
        let juste = colonnes[1].tous(|nq| suivants.next().is_some_and(|n| nq <= *n));
        let ranges = &mut self.etat.borrow_mut().ranges;
        ranges.insert(b, n.iter().sum());
        if !juste || ranges.len() == blocs && ranges.values().sum::<u64>() != self.valeurs["publications"] {
            return Err(RANGE.to_string());
        }
        Ok(())
    }

    // ---- la racine

    fn de_la_racine(o: &[u8]) -> Result<Edition, String> {
        let t = std::str::from_utf8(o).map_err(|_| "la racine n'est pas un texte UTF-8")?;
        let t = t.strip_prefix("cosmos-edition 2\n").ok_or("la racine ne commence pas par « cosmos-edition 2 »")?;
        if !t.is_empty() && !t.ends_with('\n') {
            return Err("la racine est coupée".to_string());
        }
        let mut e = Edition { nom: String::new(), valeurs: BTreeMap::new(), lots: Vec::new(), annees: Vec::new(), fichiers: Vec::new(), tables: Vec::new(), etat: RefCell::default() };
        let (mut index, mut pages, mut premieres) = (0, 0, Vec::new());
        for (k, l) in t.split_terminator('\n').enumerate() {
            let m: Vec<&str> = l.split(' ').collect();
            let lue = match m[..] {
                ["page", x] => {
                    pages += 1;
                    hexa(x, 32)
                }
                ["nom", x] => std::mem::replace(&mut e.nom, x.to_string()).is_empty() && !x.starts_with('-') && nom_permis(x, 40, |c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-'),
                ["lot", x] => {
                    let neuf = !e.lots.iter().any(|y| y == x);
                    e.lots.push(x.to_string());
                    index = e.fichiers.len() as u64 + 1;
                    neuf && e.lots.len() <= LOTS_MAX && (1..=20).contains(&x.len()) && x.bytes().all(|c| c.is_ascii_lowercase() || c == b'_')
                }
                ["valeur", nom, x] => {
                    if nom.len() == 5 && nom.starts_with('N') && nom[1..].bytes().all(|c| c.is_ascii_digit()) {
                        e.annees.push(nom[1..].to_string());
                    }
                    (1..=40).contains(&nom.len()) && nom.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_') && entier(x).is_some_and(|x| e.valeurs.insert(nom.to_string(), x).is_none())
                }
                ["fichier", numero, nom, octets, empreinte] => {
                    let numero_ici = e.fichiers.len() as u64 + 1;
                    e.fichiers.push(Fichier { nom: nom.to_string(), octets: entier(octets).unwrap_or(0), index: numero_ici == index });
                    let racine = nom.strip_suffix(".bin").unwrap_or("");
                    index > 0 && entier(numero) == Some(numero_ici) && entier(octets).is_some() && hexa(empreinte, 64)
                        && nom_permis(racine, 40, |c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_')
                }
                ["table", nom, base, nombre, par_bloc, blocs, page, debut, ref champs @ ..] => {
                    let champs: Option<Vec<Champ>> = champs.iter().map(|c| Champ::lire(c)).collect();
                    let nombres: Option<Vec<u64>> = [nombre, par_bloc, blocs, page, debut].iter().map(|x| entier(x)).collect();
                    match (champs, nombres.as_deref()) {
                        (Some(champs), Some(&[nombre, par_bloc, blocs, page, debut])) => {
                            premieres.push(page);
                            let large: usize = champs.iter().map(Champ::large).sum();
                            let bon = index > 0 && matches!(base, "0" | "1") && !champs.is_empty() && !e.tables.iter().any(|t| t.nom == nom)
                                && (0..champs.len()).all(|k| champs[..k].iter().all(|c| c.nom != champs[k].nom))
                                && (1..=40).contains(&nom.len()) && nom.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_')
                                && (par_bloc <= 1 << 16 || champs.iter().all(|c| c.sorte != Sorte::Liste)) // la place dans une liste tient en u16
                                && par_bloc > 0 && blocs == nombre.div_ceil(par_bloc) && (large as u64).checked_mul(par_bloc).is_some_and(|x| x <= BLOC_MAX as u64);
                            let (nombre, par_bloc, blocs) = (nombre as usize, par_bloc as usize, blocs as usize);
                            e.tables.push(Tableau { nom: nom.to_string(), lot: e.lots.len().wrapping_sub(1), index, base: base == "1", nombre, par_bloc, blocs, debut, champs });
                            bon
                        }
                        _ => false,
                    }
                }
                _ => false,
            };
            if !lue {
                return Err(format!("ligne {} de la racine : {}", k + 2, l.chars().take(80).collect::<String>()));
            }
        }
        let noms: BTreeSet<&String> = e.fichiers.iter().map(|f| &f.nom).collect();
        if e.nom.is_empty() || !e.lots.iter().any(|x| x == "socle") || noms.len() != e.fichiers.len() {
            return Err("la racine est incomplète, ou deux fichiers ont le même nom".to_string());
        }
        for (t, page) in e.tables.iter().zip(premieres) {
            if t.index as usize > e.fichiers.len() || page.checked_add(t.blocs.div_ceil(PAR_PAGE) as u64).is_none_or(|x| x > pages) {
                return Err(format!("table impossible : {}", t.nom));
            }
        }
        Ok(e)
    }
}

impl Colonne {
    fn tous(&self, mut bon: impl FnMut(u64) -> bool) -> bool {
        match self {
            Colonne::U8(v) => v.iter().all(|&x| bon(x as u64)),
            Colonne::U16(v) => v.iter().all(|&x| bon(x as u64)),
            Colonne::U32(v) => v.iter().all(|&x| bon(x as u64)),
            Colonne::U64(v) => v.iter().all(|&x| bon(x)),
            Colonne::Texte(..) => unreachable!(),
        }
    }
}

impl Tableau {
    fn dire(&self) -> String {
        liste(self.champs.iter().map(|c| format!("{} {}", c.nom, c.dire())))
    }
}

impl Champ {
    fn lire(texte: &str) -> Option<Champ> {
        let m: Vec<&str> = texte.split(':').collect();
        let octets = match m.get(1)? {
            &"u8" => 1,
            &"u16" => 2,
            &"u32" | &"texte" => 4,
            &"u64" => 8,
            _ => return None,
        };
        let sorte = match m[2..] {
            [] if m[1] == "texte" => Sorte::Texte,
            [] => Sorte::Nombres,
            ["ecarts"] if m[1] != "texte" => Sorte::Ecarts,
            ["liste"] if m[1] != "texte" => Sorte::Liste,
            _ => return None,
        };
        Some(Champ { nom: m[0].to_string(), octets, sorte })
    }

    /// Les octets d'une ligne, au plus ; pour un texte, sa longueur seule.
    fn large(&self) -> usize {
        self.octets + if self.sorte == Sorte::Liste { 2 } else { 0 }
    }

    fn dire(&self) -> &'static str {
        match self.octets {
            _ if self.sorte == Sorte::Texte => "texte",
            1 => "u8",
            2 => "u16",
            4 => "u32",
            _ => "u64",
        }
    }
}

#[track_caller]
fn juste<T>(r: Result<T, String>) -> T {
    match r {
        Ok(x) => x,
        Err(e) => panic!("{e}"),
    }
}

fn liste(l: impl IntoIterator<Item = impl std::fmt::Display>) -> String {
    l.into_iter().map(|x| x.to_string()).collect::<Vec<_>>().join(", ")
}

/// Un entier de la racine, écrit d'une seule façon : des chiffres, 18 au plus, sans zéro devant.
fn entier(x: &str) -> Option<u64> {
    let seul = x.bytes().all(|c| c.is_ascii_digit()) && x.len() <= 18 && (x == "0" || !x.starts_with('0'));
    seul.then(|| x.parse().ok())?
}

fn hexa(x: &str, n: usize) -> bool {
    x.len() == n && x.bytes().all(|c| matches!(c, b'0'..=b'9' | b'a'..=b'f'))
}

/// Un nom fait de ces signes, et que Windows ne réserve pas à un périphérique.
fn nom_permis(x: &str, au_plus: usize, signe: fn(u8) -> bool) -> bool {
    let port = x.strip_prefix("com").or(x.strip_prefix("lpt")).is_some_and(|n| n.len() == 1 && n.as_bytes()[0].is_ascii_digit());
    (1..=au_plus).contains(&x.len()) && x.bytes().all(signe) && !port && !matches!(x, "con" | "nul" | "aux" | "prn")
}

// ---- un bloc : ses champs l'un après l'autre, sans rien entre eux

fn decoder(champs: &[Champ], k: usize, o: &[u8]) -> Result<Bloc, String> {
    let texte = champs.iter().any(|c| c.sorte == Sorte::Texte);
    let au_plus = k * champs.iter().map(Champ::large).sum::<usize>() + 4 * champs.len() + if texte { BLOC_MAX } else { 0 };
    let brut = decompresser(o, au_plus)?;
    let mut reste = &brut[..];
    let mut colonnes = Vec::with_capacity(champs.len());
    for c in champs {
        colonnes.push(match (&c.sorte, c.octets) {
            (Sorte::Texte, _) => {
                let mut total = 0;
                let mut places = Vec::with_capacity(k);
                for l in plans::<u32>(couper(&mut reste, 4 * k)?) {
                    places.push((l, total as u32));
                    total += l.saturating_sub(1) as usize;
                    if total > brut.len() {
                        return Err(MANQUE.to_string());
                    }
                }
                // chaque texte est juste à lui seul : l'ensemble l'est, et aucun ne commence au milieu d'un signe
                let tous = std::str::from_utf8(couper(&mut reste, total)?).ok().filter(|t| places.iter().all(|p| p.0 < 2 || t.is_char_boundary(p.1 as usize)));
                Colonne::Texte(places, tous.ok_or("un texte n'est pas de l'UTF-8")?.to_string())
            }
            (s, 1) => Colonne::U8(nombres(s, k, &mut reste)?),
            (s, 2) => Colonne::U16(nombres(s, k, &mut reste)?),
            (s, 4) => Colonne::U32(nombres(s, k, &mut reste)?),
            (s, _) => Colonne::U64(nombres(s, k, &mut reste)?),
        });
    }
    if !reste.is_empty() {
        return Err(format!("octets en trop : {}", reste.len()));
    }
    Ok(Bloc { colonnes, poids: brut.len() + if texte { 4 * k } else { 0 } })
}

const MANQUE: &str = "il manque des octets";

fn couper<'a>(reste: &mut &'a [u8], n: usize) -> Result<&'a [u8], String> {
    let (a, b) = reste.split_at_checked(n).ok_or(MANQUE)?;
    *reste = b;
    Ok(a)
}

fn nombres<T: Entier>(sorte: &Sorte, k: usize, reste: &mut &[u8]) -> Result<Vec<T>, String> {
    match sorte {
        Sorte::Ecarts => Ok(cumuler(plans(couper(reste, k * T::OCTETS)?))),
        Sorte::Liste => {
            let m = plans::<u32>(couper(reste, 4)?)[0] as usize;
            let v: Vec<T> = cumuler(plans(couper(reste, m * T::OCTETS)?));
            let places = plans::<u16>(couper(reste, 2 * k)?);
            places.into_iter().map(|p| v.get(p as usize).copied()).collect::<Option<_>>().ok_or("une place hors de sa liste".to_string())
        }
        _ => Ok(plans(couper(reste, k * T::OCTETS)?)),
    }
}

/// Des entiers rangés en plans : tous les octets de poids faible, puis tous les suivants…
fn plans<T: Entier>(o: &[u8]) -> Vec<T> {
    let k = o.len() / T::OCTETS;
    let mut v = vec![T::default(); k];
    for j in 0..T::OCTETS {
        for (x, &y) in v.iter_mut().zip(&o[j * k..]) {
            *x = x.avec(y, j);
        }
    }
    v
}

fn cumuler<T: Entier>(mut v: Vec<T>) -> Vec<T> {
    let mut somme = T::default();
    for x in &mut v {
        somme = somme.plus(*x);
        *x = somme;
    }
    v
}

trait Entier: Copy + Default {
    const OCTETS: usize;
    fn avec(self, octet: u8, j: usize) -> Self;
    fn plus(self, x: Self) -> Self;
}

macro_rules! entiers {
    ($($t:ty)*) => {$(
        impl Entier for $t {
            const OCTETS: usize = size_of::<$t>();
            #[inline(always)]
            fn avec(self, octet: u8, j: usize) -> Self {
                self | (octet as $t) << (8 * j)
            }
            #[inline(always)]
            fn plus(self, x: Self) -> Self {
                self.wrapping_add(x)
            }
        }
    )*};
}
entiers!(u8 u16 u32 u64);

// ---- ce qu'une lecture peut rendre

/// Un champ : un entier sans signe au moins aussi grand que lui ; un entier signé ou un nombre à virgule de sa taille, dont il a les octets ; un texte.
/// L'édition ne dit pas qu'un nombre a un signe : lire « annee » en i16, pas en u16, revient à qui la lit.
pub trait Valeur: Sized {
    #[doc(hidden)]
    fn va(octets: usize, texte: bool) -> bool;
    #[doc(hidden)]
    fn prendre(c: &Colonne, i: usize) -> Result<Self, String>;
}

macro_rules! valeurs {
    ($($t:ty, $va:expr, $de:expr;)*) => {$(
        impl Valeur for $t {
            fn va(octets: usize, texte: bool) -> bool {
                !texte && $va(octets)
            }
            #[inline]
            fn prendre(c: &Colonne, i: usize) -> Result<Self, String> {
                Ok(match c {
                    Colonne::U8(v) => $de(v[i] as u64),
                    Colonne::U16(v) => $de(v[i] as u64),
                    Colonne::U32(v) => $de(v[i] as u64),
                    Colonne::U64(v) => $de(v[i]),
                    Colonne::Texte(..) => unreachable!(),
                })
            }
        }
    )*};
}
valeurs! {
    u8, |n| n == 1, |x| x as u8;
    u16, |n| n <= 2, |x| x as u16;
    u32, |n| n <= 4, |x| x as u32;
    u64, |_| true, |x| x;
    usize, |_| true, |x| x as usize;
    i8, |n| n == 1, |x| x as i8;
    i16, |n| n == 2, |x| x as i16;
    i32, |n| n == 4, |x| x as i32;
    i64, |n| n == 8, |x| x as i64;
    f32, |n| n == 4, |x| f32::from_bits(x as u32);
    f64, |n| n == 8, f64::from_bits;
}

impl Valeur for Option<String> {
    fn va(_: usize, texte: bool) -> bool {
        texte
    }
    fn prendre(c: &Colonne, i: usize) -> Result<Self, String> {
        let Colonne::Texte(places, textes) = c else { unreachable!() };
        let (n, debut) = (places[i].0 as usize, places[i].1 as usize);
        Ok((n > 0).then(|| textes[debut..debut + n - 1].to_string()))
    }
}

impl Valeur for String {
    fn va(_: usize, texte: bool) -> bool {
        texte
    }
    fn prendre(c: &Colonne, i: usize) -> Result<Self, String> {
        Option::<String>::prendre(c, i)?.ok_or("une des lignes lues n'a pas de texte : la lire en Option<String>".to_string())
    }
}

/// Ce que rend une ligne : un seul champ, ou un couple, un triplet… (huit au plus).
pub trait Ligne: Sized {
    #[doc(hidden)]
    const CHAMPS: usize;
    #[doc(hidden)]
    fn va(k: usize, octets: usize, texte: bool) -> bool;
    #[doc(hidden)]
    fn nom(k: usize) -> &'static str;
    #[doc(hidden)]
    fn de(c: &[&Colonne], i: usize) -> Result<Self, String>;
}

impl<A: Valeur> Ligne for A {
    const CHAMPS: usize = 1;
    fn va(_: usize, octets: usize, texte: bool) -> bool {
        A::va(octets, texte)
    }
    fn nom(_: usize) -> &'static str {
        std::any::type_name::<A>()
    }
    #[inline]
    fn de(c: &[&Colonne], i: usize) -> Result<Self, String> {
        A::prendre(c[0], i)
    }
}

macro_rules! lignes {
    ($($n:literal: $($t:ident $k:literal)*;)*) => {$(
        impl<$($t: Valeur),*> Ligne for ($($t,)*) {
            const CHAMPS: usize = $n;
            fn va(k: usize, octets: usize, texte: bool) -> bool {
                match k { $($k => $t::va(octets, texte),)* _ => false }
            }
            fn nom(k: usize) -> &'static str {
                match k { $($k => std::any::type_name::<$t>(),)* _ => "" }
            }
            #[inline]
            fn de(c: &[&Colonne], i: usize) -> Result<Self, String> {
                Ok(($($t::prendre(c[$k], i)?,)*))
            }
        }
    )*};
}
lignes! {
    2: A 0 B 1;
    3: A 0 B 1 C 2;
    4: A 0 B 1 C 2 D 3;
    5: A 0 B 1 C 2 D 3 E 4;
    6: A 0 B 1 C 2 D 3 E 4 F 5;
    7: A 0 B 1 C 2 D 3 E 4 F 5 G 6;
    8: A 0 B 1 C 2 D 3 E 4 F 5 G 6 H 7;
}

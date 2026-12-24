# Rust dans le noyau

**Vérifié sous Windows et sous Linux** (Ubuntu 24.04), sur un PC (x86-64), avec rustc 1.93.0 et wasmtime 51. **Ailleurs, le noyau refuse de calculer** (`R.MachineRefusee`) : ARM, macOS même sur Intel, un ARM qui imite un PC, une
machine qui ne se lit pas. Il n'y a jamais tourné, et un nombre pourrait y différer sans que rien ne le dise. Aucun réglage ne passe outre.

Un programme Rust ordinaire, sans une ligne changée, compilé en WebAssembly par le rustc de la machine et lancé dans le bac à sable de
wasmtime : budget de pas et de mémoire, une ligne d'erreur à chaque arrêt, le même résultat et le même nombre de pas à chaque fois.
**`notice.txt`** dit tout ce qui diffère de la machine, en vingt lignes. C'est une référence ; dans la consigne d'un agent, ceci suffit : « Rust
ordinaire, essais `#[test]` compris. Pas de fichiers, de réseau, de threads ni de bibliothèque externe. Un résultat différent de la machine :
voir `notice.txt`. »

    python cosmos/noyau/rust/rust_noyau.py essais f.rs [mot]              # comme « cargo test [mot] »
    python cosmos/noyau/rust/rust_noyau.py appeler f.rs fonction '[[1, 2, 3], 0.5]'

```python
import rust_noyau as R
m = R.compiler(source)                      # R.RustRefuse si elle ne compile pas : .erreurs = messages de rustc (JSON) ; R.RustAbsent : rien ne peut en être dit ici
r = m.appeler('f', [[1, 2, 3], 0.5], pas=10**10, memoire=256 << 20, entree=None)
r.valeur, r.erreur, r.ligne, r.pas, r.temps, r.texte, r.journal, r.modifies, r.empreinte
for e in R.compiler(source, essais=True).essayer(): ...        # un résultat par « #[test] », chacun dans une instance neuve
```

**Refusé, ou pas jugé ici.** Ce que rend `R.compiler`, et qui l'appelle (`R.rejouer`, la ligne de commande) :

| Ce qui arrive | En Python | Ligne de commande | Ce que cela dit du programme |
|---|---|---|---|
| la source est fausse, interdite, ou rustc n'en vient pas à bout | `R.RustRefuse(Exception)` | 1 | refusé |
| la machine n'a pas pu : disque plein, dossier où l'on ne peut pas écrire, mémoire courte | `R.CompilationArretee(RustAbsent)` | 3 | rien |
| la source est trop longue à compiler | `R.TropLongue(CompilationArretee)` ; avec `juge=True`, `R.RustRefuse` | 3 ; un refus chez le juge | elle ne passera pas le juge |
| la machine n'est pas un PC sous Windows ou Linux | `R.MachineRefusee(RustAbsent)` | 3 | rien |
| Rust, sa bibliothèque ou wasmtime manque | `R.RustAbsent(Exception)` | 3 | rien |

- **Qui décide à qui est la faute.** Une erreur que rustc montre à un endroit de la source est un refus, tout de suite. Tout autre échec (rustc ou wasmtime tombé, l'éditeur de liens, une erreur sans lieu) peut venir de la
  source comme de la machine, et le texte de l'erreur n'en dit rien : la source y fait écrire ce qu'elle veut. Le noyau compile alors aussitôt un programme témoin d'une ligne, par le même chemin, avec les mêmes
  bibliothèques, et regarde ce que dit le système : 2 Go libres sur le disque, autant de mémoire que rustc peut en prendre. Le témoin tombe, ou il manque quelque chose : c'est la machine. Sinon la source est
  essayée une seconde fois, pour une panne qui passe ; si elle échoue encore, elle est refusée.
- **`RustRefuse` est-il le même partout ?** Oui pour une erreur montrée dans la source, un mot interdit, plus de 16 Mo de messages de rustc, un module de plus de 96 Mo. Oui aussi pour un programme trop emboîté : le noyau le
  refuse avant rustc, à la même borne partout. Quand rustc tombe quand même, oui sauf au ras de ses bornes : la mémoire, et la pile (que n'atteint plus guère qu'un emboîtement fabriqué par une macro), ne se comptent pas tout à fait pareil sous Windows et sous Linux. Une machine qui manque de mémoire deux fois de suite pendant la compilation de la source, et jamais pendant
  ni après le témoin, donnerait un refus à tort : pas vu, pas exclu.
- **`juge=True`**, pour qui refait le travail d'un autre (`R.rejouer` le fait) : trois fois plus de temps et deux fois plus de mémoire que celui qui a trouvé. Dépasser le temps est alors un refus : sinon une source lente à
  compiler choisirait de n'être jamais jugée. Un calcul honnête, compilé une fois avec les bornes ordinaires, n'est refusé pour son temps que par une machine plus de trois fois plus lente.
- `CompilationArretee`, `TropLongue` et `MachineRefusee` dérivent de `RustAbsent`, jamais de `RustRefuse` : qui attrape `RustAbsent` les attrape toutes. L'exception sort de `R.compiler` : ni module, ni `Resultat`, ni
  preuve. `R.rejouer` la laisse passer, au lieu de rendre une différence. Pour une machine refusée, ne pas proposer d'installer Rust : cela n'y changerait rien.
- **Ce que fait l'appelant** d'un `RustAbsent` : ne rien inscrire, ne rien admettre, ne rien refuser, et dire « à rejuger sur une autre machine ». Il n'entre dans aucune preuve et ne contredit celle de personne.
- **Les bornes** : pour rustc, 20 s de processeur jusqu'à 50 Ko de source, 1 s de plus par 5 Ko, 120 s au plus, et 2 Go ; pour wasmtime, 10 s et 512 Mo. L'horloge n'arrête que si la machine n'avance plus.
- **La réponse** est dépliée dans Python avant d'être rendue : si elle y prenait plus que `memoire`, l'appel s'arrête avec « résultat trop grand », sans la déplier. Compter 40 octets par nombre d'un `Vec`, 8 par octet d'un
  `Vec<u8>`, 1 à 4 par signe d'un texte, 280 par ensemble ou dictionnaire même vide. Le même arrêt partout.
- **macOS : refusé.** Le code y poserait la borne de processeur, sans qu'on l'ait essayée ; la mémoire de rustc n'y serait pas bornée.

`m.fonctions` : ce qu'on peut appeler ; `m.autres` : ce qu'on ne peut pas, et pourquoi (type que l'hôte ne sait pas lire, fonction
générique). Édition 2021, ou 2024 si la source ne se lit qu'ainsi
(`edition=` pour choisir). Une bibliothèque de confiance se compile une fois (`R.bibliotheque(texte, 'nom')`) et se donne à `compiler`.

## Préparer la machine (une fois par version de rustc)

    python -m pip install "wasmtime==51.*"  # Python 3.11 ou plus récent ; et, pour les essais : numpy pytest "llvmlite==0.44.*" pyarrow duckdb (Python 3.13 au plus pour llvmlite 0.44)
    rustup toolchain install 1.93.0 --profile minimal -c rust-src
    rustup override set 1.93.0              # depuis la racine du dépôt : ce dépôt prend 1.93.0, d'où qu'on lance le noyau et dans toute fenêtre ; le reste de la machine ne change pas
    python cosmos/noyau/rust/faire_bibliotheque.py

Le Python d'Ubuntu et de Debian refuse `pip install` : en faire un à part (`python3 -m venv cosmos/_venv`, hors de git), et lancer tout le reste avec `cosmos/_venv/bin/python`.
Une variable `RUSTUP_TOOLCHAIN` déjà posée passe avant ce choix : l'ôter, ou lui donner `1.93.0`. S'il manque quelque chose, `rust_noyau.py` et `faire_bibliotheque.py` disent quoi taper.
`rustup` s'installe depuis https://rustup.rs ; aucune cible wasm n'est à ajouter. Les essais qui comparent à la machine demandent en plus un éditeur de liens C (Linux : le paquet `gcc` ;
Windows : les « Build Tools » de Visual Studio). rustc 1.93.0, cargo et les sources de Rust (`rust-src`) sont seulement lus. Environ une minute, 0,3 Mo téléchargés, 110 Mo écrits dans
`brut/_noyau/rust/`, sous la racine du dépôt et hors de git (ou dans le dossier `COSMOS_RUST`), rien ailleurs ; charger `rust_noyau.py` ne crée
rien. Rust ne publie pas de bibliothèque standard pour cette cible ; on la compile depuis ses sources, plus cinq archives aux versions du
`Cargo.lock` de Rust 1.93.0. C'est **cargo**, le client du registre, qui va les chercher (`cargo fetch`, un `CARGO_HOME` à part dans le même
dossier, rien d'installé). Leur empreinte SHA-256 est contrôlée deux fois, par cargo puis par nous ; une archive qui diffère est effacée et
arrête tout, avant l'ouverture. **Sans réseau** : poser ces cinq fichiers dans `brut/_noyau/rust/bibliotheque-1.93.0/archives/`, puis relancer
(adresse : `https://static.crates.io/crates/<nom>/<nom>-<version>.crate`).

    cfg-if          1.0.4   9330f8b2ff13f34540b44e946ef35111825727b38d33286ef986142615121801
    dlmalloc        0.2.11  06cdfe340b16dd990c54cce79743613fa09fbb16774f33a77c9fd196f8f3fa30
    getopts         0.2.24  cfe4fbac503b8d1f88e6676011885f34b7174f46e59956bba534ba83abded4df
    hashbrown       0.16.1  841d1cc9bed7f9236f321df977030373f4a4163ae1a7dbfe1a51a2c1a51d9100
    rustc-demangle  0.1.26  56f7d92ca342cea22a06f2121d944b4fd82af56988c270852495420f961d4ace

Empreinte de la bibliothèque faite avec rustc 1.93.0 (254b59607) sous Windows, la même quel que soit le dossier : `c68de8e0c3c7a60904e337e00cfd07729a1e2aa72844829d4fde6935bc42a938`.
La même sous Linux (Ubuntu 24.04, 23/12/2026, livraison 18) : même empreinte, 38 programmes sur 38 rejoués avec les mêmes valeurs, les mêmes pas et le même module. Refait le 24/12/2026 (Ubuntu 24.04,
Python 3.13) avec le lecteur d'édition (`cosmos::Edition`) : ses essais passent, et les 38 programmes, dont deux lisent une édition, rendent la même chose.

## La règle, et ses limites

Le même résultat que la machine, ou un arrêt qui dit pourquoi. `usize` et les pointeurs font 64 bits, comme sur la machine.

**S'arrêtent avec un message** : la date (`SystemTime`), les fils (`thread::spawn`), lire l'entrée standard sans `entree=`,
une panique dans `catch_unwind` (elle n'est jamais rattrapée), une adresse fausse au-delà de 4 Go en `unsafe`.
**Rendent une erreur au programme** (`Err`), comme un accès refusé : fichiers, réseau, autres programmes, variables de la machine.
**Refusés à la compilation** : ce qui lit un autre fichier que la source (`include!`, `include_str!`, `mod x;`, une bibliothèque du système par `#[link]`), `env!`,
`#![feature]`, une bibliothèque externe non fournie, du code propre à un processeur (`std::arch::x86_64`, `asm!`). Aussi, parce qu'une macro pourrait en faire l'un de
ceux-là : donner le mot `mod` ou `include` à une macro (`m!(mod a { })`). Écrire `mod $nom { … }` dans une règle de `macro_rules!` reste permis.

Refusé aussi, avant rustc : plus de 100 choses emboîtées (parenthèses, blocs, types, signes devant une valeur), ou plus de 1 000 opérations à la suite dans une seule
expression. La pile de rustc finirait par déborder, et pas à la même profondeur sous Windows et sous Linux : la borne rend la même réponse partout. Un programme écrit pour
être lu n'en approche pas (23 et 158 au plus sur 2 003 fichiers). Ce qu'une macro fabrique n'est pas compté.

rustc, lui, sait ouvrir un fichier de la machine, et ses messages en citeraient les lignes. Trois barrières : le refus ci-dessus, avant qu'il soit lancé ; sous Linux (5.13 ou
plus), il est enfermé et ne peut ouvrir que son dossier de travail et ses bibliothèques (un Linux plus ancien le dit, une fois, sur la sortie d'erreur : « enclos absent ») ; et la liste de ce qu'il a lu, qu'il écrit lui-même, est contrôlée avant de rendre
un seul de ses mots, qu'il ait réussi ou non. Sous Windows et sous macOS, la deuxième n'existe pas.

**Ce que Rust lui-même ne garantit pas, et qui peut donc différer de la machine sans arrêt** (chez nous, toujours les mêmes bits) :

- le dernier chiffre de `sin`, `exp`, `ln`, `powf`, `powi`… : au plus 3 unités par appel, donc plus dans un calcul qui les enchaîne ; jamais un zéro, un infini ou un
  signe à la place d'un autre. Trois exceptions : le plus petit nombre `f32`, 1,4e-45, peut répondre au 0 de Windows ; `powi` en `f32` avec un exposant au-delà de
  2^24, que Windows arrondit : jusqu'à 64 unités d'écart, et le signe peut changer (`(-1f32).powi(16777217)` : -1 ici, 1 là-bas ; c'est -1 qui est juste) ; sous Linux,
  `powi` de la machine multiplie de proche en proche, s'écarte donc plus, et rend 0 pour `1e16.powi(-20)`, qui vaut 1e-320. `+ - * /`, `sqrt`, arrondis, `%`,
  `mul_add`, lire et écrire un nombre : mêmes bits que la machine ;
- le signe d'un NaN rendu par `%`, `mul_add`, `atan2`, `hypot` ou `powf`, ou quand deux NaN se rencontrent. Pour `+ - * /`, `sqrt` et les arrondis, c'est
  celui de la machine : un tri par `total_cmp` rend donc le même ordre. (Sur un processeur d'une autre famille il pourrait changer, comme en natif.)
  Un NaN « signalant » (il ne vient que de `from_bits`) : `powf(1.0, lui)`, `powf(lui, 0.0)` et `powi(lui, 0)` rendent 1 ici, un NaN sur la machine ;
- `max` et `min` entre `0.0` et `-0.0` : la réponse d'un PC, constante comprise (`x.max(0.0)`), sauf si l'un des zéros est un calcul que le compilateur devine ;
- l'ordre d'un `HashMap` : au hasard sur la machine, toujours le même ici. Même chose pour qui tire du hasard de `RandomState` ;
- le temps : `Instant` avance avec le nombre de pas, 16 pas pour 1 ns (mesuré : 1 pas dure 0,02 à 0,09 ns), donc pareil à chaque rejeu ;
  `thread::sleep` l'avance sans attendre. Un temps lu dans le programme ne mesure pas la machine : `r.temps` le fait.

**Débordement d'entier** : comme en natif, arrêt dans les essais (`cargo test`), silencieux dans un appel (`--release`) ;
`controles=True` ou `False` pour choisir.
**Mémoire** : `try_reserve` peut rendre `Err` à cause du budget. **Récursion** : au moins aussi profonde qu'en natif.
**Durée** : le budget de pas borne le calcul, pas la durée ; un pas dure 0,05 ns d'habitude, et jusqu'à quelques nanosecondes (division,
mémoire loin du cache).

## Rejouer ailleurs

**Promis, avec le même rustc (1.93.0) et la même version de ces fichiers** : le même programme et les mêmes arguments rendent la même valeur, au bit près, le même texte et le même nombre de pas,
sur un autre dossier, un autre jour, un autre PC, sous Windows comme sous Linux. Rien n'y dépend de la machine : ni l'ordre d'un `HashMap`, ni `Instant`, ni les fonctions mathématiques, même
celle d'un nombre écrit dans la source, que le compilateur calcule d'avance. `cosmos/tests/test_rejeu_rust.py` le contrôle sur des programmes dont la réponse et les pas sont enregistrés.

**Pas promis** : le même nombre de pas, ni toujours le même dernier chiffre, avec un autre rustc ou une autre version de la bibliothèque ; `r.temps` ; l'endroit exact où s'arrête un programme qui
appelle trop profond (« récursion trop profonde ») ; un processeur d'une autre famille (ARM) : le signe d'un NaN calculé y changerait, et le noyau y refuse donc
de répondre.

Pour prouver un résultat, noter donc avec lui : la source, les arguments, l'empreinte du résultat, le nombre de pas et **la marque**.

**La marque** (`R.marque()`, ou `python cosmos/noyau/rust/rust_noyau.py marque`) : seize chiffres faits de la version de rustc, de la bibliothèque et des fichiers qui font et comptent
le programme. Le système n'y entre que par l'empreinte de la bibliothèque, faite pour être la même partout. Même marque : mêmes valeurs et mêmes pas, un écart est une faute à signaler.
Marques différentes : le nombre de pas ne se compare pas, et le dernier chiffre d'une fonction mathématique peut changer ; le reste de la valeur doit être le même.
Les phrases qui disent pourquoi un programme est refusé, ou pourquoi la machine ne permet pas d'en juger, sont dans `phrases.txt`. La marque ne les compte pas : en corriger une ne rend vieille aucune preuve, et rien
d'autre n'en dépend. Celles qui entrent dans une preuve (`r.erreur` : « budget de pas épuisé », « récursion trop profonde »…) restent dans le code, et comptent.

## Lire une édition du cosmos

```python
m = R.compiler(source, cosmos=True)              # sans cosmos=True, un programme qui écrit « cosmos:: » est refusé, avec une phrase qui le dit
r = m.appeler('chemin', [3, 1234], hote=h)       # h : l'objet qui connaît l'édition ; ses quatre méthodes sont dites en tête de pont.py
r.lectures, r.preuve                             # chaque lecture et l'empreinte de ses octets ; tout ce qu'il faut pour refaire le lancement
R.rejouer(r.preuve, source, [3, 1234], h)        # [] : tout se retrouve ; sinon, les champs qui diffèrent
```

Le programme a trois fonctions de plus, et rien d'autre : aucun chemin, aucune adresse, aucun autre fichier. Un fichier est un numéro ; le 0 est la racine de l'édition, qui nomme les autres.

    cosmos::lire(fichier: u64, debut: u64, longueur: usize) -> Vec<u8>      // les octets demandés, tous
    cosmos::taille(fichier: u64) -> u64                                     // en octets
    cosmos::prevoir(&[(fichier, debut, longueur)])                          // un avis, pour que des lectures arrivent ensemble ; ne change aucune réponse
    cosmos::decompresser(&flux, au_plus) -> Result<Vec<u8>, &str>           // un flux DEFLATE sans en-tête (RFC 1951), en Rust, dans le programme : rien n'est demandé à l'hôte

**Une vraie édition** (`cosmos/FORMAT.md`) se lit table par table, sans rien savoir de sa forme rangée :

```rust
let e = cosmos::Edition::ouvrir();
let voisins: Vec<(u32, u32)> = e.lignes("liens voisin n", e.de_notion("liens", 12));   // des lignes qui se suivent ; un type par champ
let titres: Vec<Option<String>> = e.choisir("titres titre", &[812, 7, 9]);              // des lignes au choix, rendues dans cet ordre
```

`e.nombre("liens")`, `e.valeur("publications")`, `e.lots()`, `e.nom()` ; `e.lectures()` : les blocs lus, au format d'une preuve. Un nom ou un type faux arrête avec la liste des bons. Un bloc mal formé, une racine
qui ne suit pas le format : « édition refusée ». L'édition ne dit pas qu'un nombre a un signe : `publications annee` se lit en `i16`. L'hôte est alors `pont.Porte(portable.Porte(dossier))`, qui compare chaque bloc
à son empreinte. **Une `pont.Porte` par lancement**, ou `h.porte.recommencer()` entre deux : `h.lectures()` donne les blocs lus depuis qu'elle est ouverte ; gardée d'un lancement à l'autre, elle les additionne, et ne correspond plus à `e.lectures()`.
(`r.lectures` et `r.preuve`, elles, sont toujours celles du lancement.) `cosmos/tests/donnees/lien.rs` est une demande entière, « lien A B ».

**Une édition peut mentir** : les empreintes disent qu'un bloc est le sien, pas qu'il est honnête. Les règles de `FORMAT.md`, partie 9, sont donc contrôlées, sans rien demander au programme : la base, une fois, par
`portable.Porte` à sa création ; la forme de chaque lot, quand on s'en sert ; les valeurs, les textes (UTF-8 juste) et les adresses, dans chaque bloc lu. Un manquement arrête le programme, avec la table et le champ. **Ne sont pas contrôlés ici** :

- l'ordre dans une liste (la marque `^`) : au programme, s'il compte dessus, `assert!(rangs.is_sorted_by(|a, b| a < b))` ;
- la marque `>noms` (le `theme` de `groupes`, `reperes`, `sujets` et `moissons`) : la liste des noms est dans un petit fichier que le lecteur n'ouvre pas ; un programme qui s'en sert comme d'une place la compare à sa longueur ;
- dans `groupes`, la somme de `n` (elle doit faire `publications`) tant que tous les blocs de la table n'ont pas été lus ; `nq` ne dépasse pas `n` : contrôlé dans chaque bloc lu ;
- un bloc que personne ne lit. `python cosmos/portable.py verifier` les lit tous, et contrôle toutes ces règles.

- **Prix** : 100 000 pas par appel, plus 1 pas par octet. Jamais le cache ni le réseau : le même nombre de pas partout. (Mesuré, édition en mémoire : 25 à 40 µs par appel, 1 µs de plus
  par Ko au-delà de 16 Ko ; soit 0,3 à 1 ns par pas, plus qu'un pas ordinaire, mais les plafonds bornent le total.)
- **Décompresser** : `au_plus` est la longueur exacte si on la connaît, sinon une borne ; un flux abîmé, coupé, suivi d'autres octets ou qui rendrait plus est une `Err`. Mêmes octets et mêmes
  refus que zlib. Environ 80 pas par octet rendu, et 100 000 à 150 000 par bloc du flux pour ses tables : des blocs de 8 Ko au moins. 200 à 450 Mo/s (zlib : 240 à 640, Rust nu : 310 à 680).
- **Plafonds d'un lancement** : 300 Mo lus (`octets_lus=`), 10 000 lectures (`lectures=`), 64 millions d'octets par lecture (fixe, la borne du format).
- **Arrêt net, avec la ligne du programme et une preuve** : fichier inconnu, hors du fichier, plafond atteint. Le même partout.
- **Panne de l'hôte** (réseau, bloc abîmé) : `pont.LectureImpossible`, une exception. Le lancement est à refaire ; il n'a ni réponse ni preuve.
- **La preuve** : ses champs sont dans `pont.CHAMPS`. `rejouer` accepte celle de n'importe qui : elle ne peut pas demander plus de pas ni de mémoire qu'on ne lui en accorde.

## Comment c'est fait

`rust_noyau.py` ajoute quelques lignes après la source (elles appellent `enveloppe.rs`), lance rustc borné en temps et en mémoire, puis :

- `abaisser.py` : garde les entiers de 64 bits, ramène l'adresse de chaque accès à 32 bits. La mémoire reste celle que wasmtime protège par
  ses pages de garde : aucune protection n'est retirée, et le surcoût du 64 bits tombe de 1,42 à 1,01. Il écrit aussi « b < a » pour « a > b » quand un
  choix suit : même réponse, NaN compris, mais wasmtime n'en fait une instruction, au lieu d'un saut mal deviné, que sous cette forme. Et, toujours sans changer
  une réponse, il écrit sur place ce que LLVM laisse à un appel ou à une instruction lente quand il vise wasm : copier 128 octets au plus, comparer un texte
  à un mot connu, multiplier deux entiers de 128 bits ou un entier par 10, 24 ou 31, choisir entre trois cas au plus, avancer d'une condition sur la même variable (`k + (k < n) as usize`, le pas de `for k in 1..=n`), changer un `u64` en
  nombre à virgule ; un appel qui ne mène qu'à un autre est sauté ;
- `compteur.py` : pose le compteur de pas dans le module, au lieu du carburant de wasmtime. Un programme ne le contourne pas : pour durer,
  il faut revenir en tête d'une boucle ou entrer dans une fonction (récursion, appel par table), et le budget est regardé aux deux endroits ;
  la seule instruction longue, la copie ou le remplissage de mémoire, est comptée à sa longueur (1 pas pour 8 octets).

De la source au résultat des essais, machine calme : 0,50 s au premier appel d'un processus neuf (`cargo test` 0,37, `rustc` puis lancer 0,30), 0,33 s aux
suivants (0,38 et 0,33). Pour un agent qui compile souvent, garder le processus ouvert.

`+wide-arithmetic` : ne pas l'ajouter, rustc 1.93 produit avec lui des réponses fausses, sans message (`format!("{:.3}", 1.23456)` rend `0.002`).
`abaisser.py` emploie une seule de ces instructions, le produit de deux entiers de 64 bits, à la place de la fonction `__multi3`.

Mémoire : un vecteur qui grandit en bout de mémoire est agrandi sur place, comme sur la machine (l'allocateur d'origine le recopiait plus loin à chaque
doublement : deux fois la mémoire, et des pages neuves à payer). L'entrée d'un appel est rendue avant le calcul, qui en reprend la mémoire.

Les autres retouches de la bibliothèque (`faire_bibliotheque.py` dit chacune) servent la vitesse, sans changer une réponse : comparer des octets par mots
de huit, regarder seize cases d'une table de hachage à la fois, chercher dans un arbre trié sans passer par une réponse à trois valeurs,
diviser 128 bits par 64 en deux divisions (`a * b % m` en `u128`), et sans division du tout par un diviseur déjà vu deux fois, dont l'inverse est gardé.

`fonctions.rs` remplace `exp`, `ln`, `log2`, `log10`, `powf` et `powi`, et presque toutes les fonctions `f32`. En `f64`, mesuré par plage, sur 1 000 000 de valeurs (contre la
machine) et 200 000 (contre le calcul exact) ; un écart est toujours d'une unité du dernier chiffre :

| | diffère de la machine, un appel sur | n'est pas le nombre le plus proche du vrai, un appel sur | la machine non plus, un sur | la bibliothèque d'origine, un sur |
|---|--:|--:|--:|--:|
| `exp`, -700 à 700 | 212 | 1 042 | 208 | 10 |
| `exp`, -1 à 1 | 203 | 990 | 202 | 10 |
| `ln`, 0,5 à 2 | 429 | 100 000 | 427 | 13 |
| `ln`, 0 à 100 | 5 650 | aucun vu | 6 061 | 29 |
| `log2`, 0,5 à 2 | 132 | 100 000 | 127 | 50 |
| `log2`, 0 à 100 | 1 425 | aucun vu | 1 493 | 432 |
| `log10`, 0,5 à 2 | 379 | aucun vu | 389 | 53 |
| `log10`, 0 à 100 | 4 484 | aucun vu | 5 128 | 395 |
| `powf`, x de 0 à 100, y de -5 à 5 | 1 285 | 1 000 | 1 869 | 10 |
| `powf`, x de 0,99 à 1,01, y de -5000 à 5000 | 1 309 | 1 036 | 2 299 | 10 |
| `powf`, résultat sous 2,2e-308 | 90 909 | 100 000 | 100 000 | 106 |
| `powf`, x sous 2,2e-308 | 1 266 | 926 | 1 818 | 10 |
| `exp`, résultat sous 2,2e-308 | 11 905 | 106 | 106 | 106 |

Les deux pires endroits sont ceux où la machine manque le nombre juste : `exp` pour |x| entre 2^-27 et 2^-26
(un appel sur deux ou trois) et les logarithmes de 1,06 à 1,13 (`log2` un sur 31, `log10` un sur 145, `ln` un sur 165).
`x.powf(y)` et `x.powi(n)` rendent `x * x`, `x` et `1 / x` pour 2, 1 et -1, et la racine pour 0,5. Un entier, ou un entier fois une puissance de 2, à une puissance de 3 à 64 donne le
nombre juste tant que le produit tient sur 64 bits, même quand il tombe au milieu de deux nombres (17^13) ; de même un carré à une puissance demi-entière (9^1,5).
**En `f32`**, chaque fonction est calculée en `f64`, au plus court, puis arrondie. Sur les 4 294 967 296 nombres `f32`, un par un : même réponse que la version `f64` arrondie pour `exp`, `log2`,
`tan`, `asin`, `acos`, `atan`, `cosh` et `tanh` ; `ln`, `sinh` et `log10` en ont deux qui diffèrent. Contre la machine, un appel sur : `exp` 12 000, `powf` 14 000, `tan` 5 000, `ln` 2 900, `log2` 1 850,
`log10` 780 (3 à 14 % à l'origine).
La racine carrée est l'instruction du processeur ; les sources de Rust la calculent sur des entiers pour cette cible, et `asin`, `acos`, `asinh`, `hypot` en étaient ralenties.
Restent comme à l'origine, en `f64` : `sin` et `cos` 2 %, `tan` 4 %, `sinh`, `cosh`, `tanh`, `cbrt`, `exp_m1` et `ln_1p` jusqu'à 36 % (la machine elle-même y manque
souvent le nombre le plus proche).

Une fonction d'un nombre écrit dans la source (`2.0_f64.ln()`) rend le même nombre que si on le lui passait en argument. D'habitude, LLVM la calcule d'avance avec la bibliothèque
mathématique du PC qui compile, donc pas avec le même dernier chiffre d'un système à l'autre ; `-disable-fp-call-folding`, un réglage de LLVM fait pour cela, l'en empêche.

Le nombre de pas dépend du module, donc de la version de rustc et de la bibliothèque : changer l'une ou l'autre change les pas.
Essais : `cosmos/tests/test_noyau_rust.py`, `test_rejeu_rust.py`, et `test_verdict_rust.py` pour les refus et les bornes (4 min et demie ; sautés si rustc ou la bibliothèque manque). `python cosmos/noyau/rust/essais_de_rust.py`
(3 min, et plus de 1 Go de mémoire pour compiler ceux du cœur) passe dans le noyau les essais que le projet Rust écrit pour sa propre bibliothèque : le cœur, les collections, une part de `std`.

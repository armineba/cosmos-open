# -*- coding: utf-8 -*-
"""Le pont entre un programme Rust et une édition du cosmos : les trois seules choses qu'un programme peut demander à l'hôte (cosmos.rs).

    m = R.compiler(source, cosmos=True)                 # le programme écrit cosmos::lire(fichier, debut, longueur), cosmos::taille(fichier), cosmos::prevoir(&[…])
    r = m.appeler('f', args, hote=h)                    # r.lectures : [(fichier, debut, longueur, empreinte des octets)] ; r.preuve : voir CHAMPS
    R.rejouer(preuve, source, args, h2)                 # [] si tout se retrouve, sinon les champs qui diffèrent

h, l'hôte, est un objet Python qui connaît une édition :

    h.empreinte() -> texte                              # celle de l'édition ; elle doit engager tous ses octets
    h.taille(fichier) -> entier, ou None s'il n'existe pas
    h.lire(fichier, debut, longueur) -> octets          # demandés seulement s'ils existent ; à h de les contrôler ; une exception s'il ne les a pas
    h.prevoir([(fichier, debut, longueur)])             # facultatif : un avis, dont il fait ce qu'il veut

Le module n'importe toujours rien. Ces trois fonctions sont vides dans le programme compilé ; compteur.py en écrit le corps, un appel par une table que
l'hôte seul remplit, et que le programme ne peut pas nommer. L'hôte n'écrit que dans la mémoire du programme.

Tout ce que le programme peut voir est fixé par (programme, arguments, édition, plafonds) : les octets, leur absence, et le prix, qui ne dépend que de la longueur
demandée : FORFAIT + 1 pas par octet, jamais du cache ni du réseau. Trois fins possibles pour une lecture :
- les octets, tous ;
- un arrêt net, le même partout, donc enregistrable avec une preuve : fichier inconnu, hors du fichier, trop long, plafond atteint, budget de pas épuisé ;
- LectureImpossible, une exception : le réseau est tombé, un bloc est abîmé. Le lancement est à refaire, il n'a ni réponse ni preuve."""
import hashlib
import importlib.metadata
import json
import platform
import sys

try:
    import wasmtime
except (ImportError, OSError, RuntimeError):                  # rust_noyau le dit
    wasmtime = None

PLUS_LONGUE = 64_000_000                                      # octets d'une lecture (la même dans cosmos.rs)
FORFAIT = 100_000                                             # pas d'un appel à l'hôte, en plus des octets
OCTETS = 300 << 20                                            # lus par lancement
LECTURES = 10_000                                             # par lancement
SOIXANTE_QUATRE = (1 << 64) - 1

# Vides : compteur.py remplace leur corps. Ajoutées à enveloppe.rs, et non à cosmos.rs : LLVM y verrait qu'elles ne reviennent jamais.
VIDES = '''
#[no_mangle]
extern "C" fn env_cosmos_lire(_: u64, _: u64, _: u64, _: *mut u8, _: u64) {
    std::process::abort()
}
#[no_mangle]
extern "C" fn env_cosmos_prevoir(_: *const u8, _: u64, _: u64) {
    std::process::abort()
}
#[no_mangle]
extern "C" fn env_cosmos_taille(_: u64, _: u64) -> u64 {
    std::process::abort()
}
'''
ENTREES = {'env_cosmos_lire': (5, 0), 'env_cosmos_prevoir': (3, 0), 'env_cosmos_taille': (2, 1)}       # {nom: (entiers de 64 bits reçus, rendus)}, dans l'ordre de la table


class LectureImpossible(Exception):
    """L'hôte n'a pas pu donner les octets : le lancement est à refaire."""


class Refus(Exception):
    """Une demande qui arrête le programme, partout de la même façon."""


class Arret(wasmtime.WasmtimeError if wasmtime else Exception):
    """Ce que wasmtime voit d'un refus : la raison est dans Lancement.arret (wasmtime ne garde qu'une exception pour tous les fils)."""


class Porte:
    """L'hôte fait d'une portable.Porte : l'édition installée sur la machine, ou lue de loin. lectures() : les blocs lus depuis qu'elle est ouverte (FORMAT.md, § 6)."""

    def __init__(self, porte):
        porte.recommencer()
        self.porte, self.lire, self.prevoir = porte, porte.lire, porte.prevoir

    def empreinte(self):
        return self.porte.empreinte

    def taille(self, fichier):
        return self.porte.taille(fichier) if fichier == 0 or fichier in self.porte.racine.fichiers else None

    def lectures(self):
        return ''.join('%s %d %d %s\n' % (self.porte.racine.fichiers[f][0], *x) for f, *x in self.porte.lectures())


class Lancement:
    """Les lectures d'un lancement : contrôlées, payées en pas, notées. arret : ce qui l'a arrêté ; ligne : où, dans la source."""

    def __init__(self, hote, octets=OCTETS, lectures=LECTURES):
        self.hote, self.octets, self.nombre = hote, octets, lectures
        self.trace, self.lus, self.annonces, self.annoncees, self.tailles = [], 0, 0, 0, {}
        self.arret, self.ligne, self.ouvert, self.edition = None, None, False, self.demander('empreinte')

    def brancher(self, s, i):
        i64 = wasmtime.ValType.i64
        for k, (nom, (recus, rendus)) in enumerate(ENTREES.items()):
            sorte = wasmtime.FuncType([i64() for _ in range(recus)], [i64() for _ in range(rendus)])
            i['env_hote'].set(s, k, wasmtime.Func(s, sorte, self.garder(getattr(self, nom[len('env_cosmos_'):])), access_caller=True))

    def garder(self, f):
        def entree(programme, *args):
            *args, ligne = (a & SOIXANTE_QUATRE for a in args)
            try:
                if not self.ouvert:                               # par l'allocateur du programme, par exemple : rien n'y est compté
                    raise Refus('lecture du cosmos hors du calcul')
                return f(programme, *args)
            except BaseException as e:                            # sans sa pile d'appels, qui retiendrait l'instance : wasmtime ne la rendrait jamais
                self.arret, self.ligne = e.with_traceback(None) if isinstance(e, Refus) else e, ligne or None
                raise Arret('arrêt demandé par le pont') from None
        return entree

    def payer(self, programme, octets=0):
        reste = programme['env_pas'].value(programme) - FORFAIT - octets
        programme['env_pas'].set_value(programme, wasmtime.Val.i64(max(reste, -1)))
        if reste < 0:
            raise Refus('budget de pas épuisé')                   # rust_noyau le dit lui-même, avec le budget

    def demander(self, quoi, *args):
        try:
            return getattr(self.hote, quoi)(*args)
        except (Exception, SystemExit) as e:                      # SystemExit : la panne de portable.py
            raise LectureImpossible('lecture impossible, à refaire : %s' % (str(e) or type(e).__name__)) from e

    def mesurer(self, fichier):
        if fichier not in self.tailles:
            n = self.demander('taille', fichier)
            if n is not None and not (type(n) is int and 0 <= n < 1 << 63):
                raise LectureImpossible("lecture impossible, à refaire : l'hôte donne au fichier %d la taille %r" % (fichier, n))
            self.tailles[fichier] = n
        return self.tailles[fichier]

    def connu(self, fichier):
        n = self.mesurer(fichier)
        if n is None:
            raise Refus("fichier %d inconnu de l'édition" % fichier)
        return n

    def taille(self, programme, fichier):
        self.payer(programme)
        return self.connu(fichier)

    def lire(self, programme, fichier, debut, longueur, ou):
        if longueur > PLUS_LONGUE:
            raise Refus('lecture de %d octets : au plus %d à la fois' % (longueur, PLUS_LONGUE))
        self.payer(programme, longueur)
        n = self.connu(fichier)
        if debut + longueur > n:
            raise Refus('lecture hors du fichier %d : octets %d à %d, il en a %d' % (fichier, debut, debut + longueur, n))
        if len(self.trace) >= self.nombre:
            raise Refus('trop de lectures : au plus %d par lancement' % self.nombre)
        if self.lus + longueur > self.octets:
            raise Refus("trop d'octets lus : au plus %d par lancement" % self.octets)
        memoire = programme['memory']
        if ou + longueur > memoire.data_len(programme):
            raise Refus('adresse hors de la mémoire (unsafe)')
        o = self.demander('lire', fichier, debut, longueur)
        if not isinstance(o, (bytes, bytearray)) or len(o) != longueur:
            raise LectureImpossible("lecture impossible, à refaire : l'hôte rend %s au lieu de %d octets" % (
                '%d octets' % len(o) if isinstance(o, (bytes, bytearray)) else type(o).__name__, longueur))
        if longueur:
            memoire.write(programme, o, ou)
        self.lus += longueur
        self.trace.append((fichier, debut, longueur, hashlib.sha256(o).hexdigest()))

    def prevoir(self, programme, ou, nombre):
        """Un avis : rien de ce qui se passe chez l'hôte ne se voit dans le programme. Au plus autant d'octets et de lectures que le lancement peut en faire."""
        self.payer(programme, 24 * nombre)
        memoire = programme['memory']
        if ou + 24 * nombre > memoire.data_len(programme):
            raise Refus('adresse hors de la mémoire (unsafe)')
        nombre = min(nombre, self.nombre - self.annoncees)
        if nombre <= 0 or not hasattr(self.hote, 'prevoir'):
            return
        self.annoncees += nombre
        o, liste = bytes(memoire.read(programme, ou, ou + 24 * nombre)), []
        try:
            for k in range(0, len(o), 24):
                f, d, n = (int.from_bytes(o[k + x:k + x + 8], 'little') for x in (0, 8, 16))
                if n <= PLUS_LONGUE and self.annonces + n <= self.octets and d + n <= (self.mesurer(f) or 0):
                    self.annonces += n
                    liste.append((f, d, n))
            if liste:
                self.hote.prevoir(liste)
        except (Exception, SystemExit):                           # SystemExit : comme dans demander
            pass


# ---- la preuve

CHAMPS = '''format           1
edition          h.empreinte()
programme        SHA-256 de la source (UTF-8)
compilation      {edition_rust, optimiser, controles, bibliotheques : {nom: SHA-256}}
rustc            « 1.93.0 (254b59607 2026-01-19) »
bibliotheque     empreinte de notre bibliothèque de Rust (fait.txt)
marque           R.marque() : si elle diffère, le nombre de pas ne se compare pas
module           SHA-256 du module wasm exécuté, compteur compris
fonction         nom
arguments        SHA-256 des arguments codés (format en tête d'enveloppe.rs)
entree           SHA-256 de l'entrée standard, ou null
plafonds         {pas, memoire, octets_lus, lectures}
pas              nombre de pas, prix des lectures compris
lectures         {nombre, octets, empreinte : SHA-256 de texte_des_lectures}
reponse          {valeur : SHA-256 des octets rendus ou null, erreur, ligne, texte et journal : SHA-256}
fait_sur         {systeme, processeur, wasmtime} : pour comprendre un écart ; jamais comparé'''


def empreinte(o):
    return hashlib.sha256(o.encode('utf-8') if isinstance(o, str) else o).hexdigest()


def texte_des_lectures(lectures):
    """Une ligne par lecture, dans l'ordre : fichier, début, longueur, SHA-256 des octets. À garder à côté de la preuve, qui en a l'empreinte."""
    return ''.join('%d %d %d %s\n' % l for l in lectures)


def preuve(m, r, args, entree, pas, memoire, l):
    return dict(m.origine, format=1, edition=l.edition, module=empreinte(m.compte), fonction=r.nom, arguments=empreinte(args), entree=None if entree is None else empreinte(entree),
                plafonds={'pas': pas, 'memoire': memoire, 'octets_lus': l.octets, 'lectures': l.nombre}, pas=r.pas,
                lectures={'nombre': len(l.trace), 'octets': l.lus, 'empreinte': empreinte(texte_des_lectures(l.trace))},
                reponse={'valeur': None if r.octets is None else empreinte(r.octets), 'erreur': r.erreur, 'ligne': r.ligne, 'texte': empreinte(r.texte), 'journal': empreinte(r.journal)},
                fait_sur={'systeme': sys.platform, 'processeur': platform.machine(), 'wasmtime': importlib.metadata.version('wasmtime')})


def differences(voulue, vue):
    """[« champ : voulu, vu »]"""
    court = lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True)[:200]
    return ['%s : %s attendu, %s ici' % (c, court(voulue.get(c)), court(vue.get(c))) for c in sorted((set(voulue) | set(vue)) - {'fait_sur'}) if voulue.get(c) != vue.get(c)]

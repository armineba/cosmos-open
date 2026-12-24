# -*- coding: utf-8 -*-
"""Lire une édition du cosmos avec Python seul, sans rien installer : ce dont le lanceur a besoin pour montrer le ciel.

La racine, les fichiers et la lecture de loin sont ceux de cosmos/portable.py ; seul le décodage des blocs est refait ici,
parce que celui de portable.py demande numpy. Le format est décrit dans cosmos/FORMAT.md, et un essai compare les deux.

Une édition est une donnée venue d'ailleurs. Rien n'est lu avant que son empreinte ait été comparée, et toute faute, prévue
ou non, sort sous une seule forme : Refus(code). Le code dit la panne ; les phrases sont dans page/mots.js.

  Refus                      la seule erreur qui sort d'ici
  charger(origine, …)        met une édition sur le disque (reprend après une coupure), en disant où elle en est
  suivre_origine, ecarter    réparent sans rien effacer : l'adresse d'où elle vient, puis ce qui est faux
  controler(dossier, …)      racine, tailles et empreintes de la petite base ; rend la racine
  Lecteur(dossier, racine)   colonnes(table), bloc(table, b), ligne(table, i), texte(table, i)
"""
import functools
import glob
import inspect
import itertools
import json
import os
import re
import struct
import sys
import threading
import time
import zlib
from array import array

sys.path.insert(1, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import portable as P  # noqa: E402

SIGNES = {1: 'B', 2: 'H', 4: 'I', 8: 'Q'}                      # octets d'un entier -> son type dans « array »
RACINE_MAX = 8_000_000                                         # octets de racine.txt, au plus : celle du cosmos entier en fait un million
GARDE_MAX = 32 << 20                                           # octets de blocs décodés gardés sous la main
TEXTES_MAX, UN_TEXTE = 1 << 18, 56                             # textes dans un bloc, au plus (une vraie édition en met 4 fois moins) ; octets que Python prend pour chacun, même vide
COMPARE = len(inspect.signature(P.Source.prevoir).parameters) > 2      # ce portable.py compare un bloc avant de le mettre dans son cache, si on lui donne l'empreinte ; l'ancien range d'abord
COLONNES_MAX = 96 << 20                                        # octets de colonnes entières qu'une édition peut faire monter en mémoire, en tout : au-delà, elle ment sur sa taille

# Ce que dit portable.py quand une lecture ou un téléchargement échoue -> le code de la panne. Le début de ses phrases seulement : la suite peut recopier un mot venu du site.
PANNES = (('empreinte', r'\S+ : empreinte différente|\S+ n\'a pas la taille'),
          ('attendre', r'le dépôt demande d\'attendre'),
          ('certificat', r'dépôt injoignable \(SSLCertVerificationError'),
          ('relais', r'dépôt injoignable \(OSError : Tunnel connection failed: 407'),
          ('reseau', r'dépôt injoignable'),
          ('depot', r'le dépôt refuse|adresse refusée|trop de renvois|ce dépôt ne sait pas servir'),
          ('incomplete', r'il manque|édition incomplète|\S+ est coupé là|un dossier ne se lit pas de loin'))


class Refus(Exception):
    """Une panne, dite par un code (voir page/mots.js). detail : la phrase technique, montrée repliée ; nombres : de quoi remplir la phrase."""

    def __init__(self, code, detail='', **nombres):
        super().__init__(code, detail)
        self.code, self.detail, self.nombres = code, re.sub(r'[\x00-\x1f\x7f-\x9f]+', ' ', sans_chemin(str(detail)[:4000]))[:400], nombres      # le dépôt a pu y glisser un très long texte, ou des signes de commande


CHEMIN = re.compile(r'''(?:file:/{2,}|\\{2,}\?\\+UNC\\+|(?<![A-Za-z])[A-Za-z]:[\\/]+|(?<![\w:/.…\\])(?:\\\\+|/(?=[\w.~])))(?:(?!' -> '|(?<![A-Za-z])[A-Za-z]:[\\/])[^:*?"<>|\n])*''')
NOM = re.compile(r'[\w.-]*\w\.(?:bin|txt|jsonl?|py|md|sqlite|recue?|verrou|neuf|ecarte|html|js|css|exe|cmd)\b')


def sans_chemin(texte):
    """Le même texte, avec « … » à la place des chemins de la machine, et sans mot de passe dans une adresse : on peut le montrer ou le recopier sans rien dire de soi.
    D'un chemin il ne reste que le nom du fichier, s'il en a la forme ; un dossier porte souvent le nom de quelqu'un."""
    def court(m):
        fin = re.split(r'[\\/]+', m[0])[-1]
        f = NOM.match(fin)
        return '…' + ('/' + fin if f else '')
    return CHEMIN.sub(court, re.sub(r'://[^/\s@]*@', '://', texte))


def refus(erreur):
    """N'importe quelle erreur -> un Refus. Une phrase qui recopie l'édition (cause « édition », ValueError) n'est pas relue : elle choisirait la panne."""
    if isinstance(erreur, Refus):
        return erreur
    texte = str(erreur) or type(erreur).__name__
    if isinstance(erreur, P.InstallationImpossible) and erreur.cause != 'panne':
        if erreur.cause == 'place':
            return Refus('disque', texte, faut=erreur.faut / 1e9, reste=erreur.reste / 1e9)
        nom = re.match(r'une autre édition « ([^\s»]+) »', texte)
        return Refus('deja', texte, nom=nom[1]) if nom else Refus('autre' if texte.startswith('empreinte différente de celle attendue') else 'incomplete' if erreur.cause == 'demande' else 'illisible', texte)
    if isinstance(erreur, (SystemExit, P.InstallationImpossible)):
        jusqua = getattr(erreur, 'jusqua', None)
        try:
            dit = json.loads(texte)                            # portable.py dit ses pannes en JSON
            texte, jusqua = str(dit['erreur']), dit.get('jusqua')
        except (ValueError, TypeError, KeyError, RecursionError):
            pass
        borne = {'jusqua': jusqua} if type(jusqua) in (int, float) and 0 < jusqua < 1e11 else {}      # le dépôt a refusé : rien ne lui est redemandé avant cette heure-là
        return Refus(next((code for code, forme in PANNES if re.match(forme, texte)), 'inconnue'), texte, **borne)
    if isinstance(erreur, OSError):
        code = 'disque' if erreur.errno == 28 else 'tenu' if getattr(erreur, 'winerror', None) in (32, 33) else 'droits' if isinstance(erreur, PermissionError) else 'incomplete' if isinstance(erreur, FileNotFoundError) else 'inconnue'
        return Refus('reseau' if isinstance(erreur, (ConnectionError, TimeoutError)) else code, texte)
    return Refus('illisible' if isinstance(erreur, (ValueError, TypeError, LookupError, ArithmeticError, MemoryError, RecursionError, struct.error, zlib.error)) else 'inconnue',
                 '%s : %s' % (type(erreur).__name__, texte))


def propre(f):
    """portable.py s'arrête par SystemExit, et une édition fausse peut faire échouer n'importe quelle ligne : tout devient un Refus."""
    @functools.wraps(f)
    def g(*a, **k):
        try:
            return f(*a, **k)
        except (Exception, SystemExit) as e:                   # KeyboardInterrupt passe : c'est la personne qui arrête
            raise refus(e) from None
    return g


# ================================================================ mettre une édition sur le disque
@propre
def charger(origine, dossiers, dire=lambda **k: None, arret=None, voulue=None, tout=None):
    """Met l'édition de cette origine (un dossier, ou une adresse https) dans dossiers/<nom>/ et rend ce dossier.
    dire(fait=octets déjà là, total=octets, attente=un autre programme les écrit ?) est appelé à chaque avancée ; arret : un threading.Event, regardé sans cesse.
    Tout le travail est fait par portable.installer : empreinte comparée avant tout, reprise, place sur le disque. On ne fait que l'observer."""
    arret, de_loin, maitre, vu = arret or threading.Event(), '://' in origine, threading.current_thread(), [None, 0, 0]

    def a_cote(f, *a):
        """f(*a) dans un fil à part, et on s'en va dès que l'arrêt est demandé : une réponse lente ne retient personne. Ce qui arrive après est jeté, rien n'est écrit."""
        rendu, fini = [], threading.Event()

        def faire():
            try:
                rendu.append((f(*a), None))
            except BaseException as e:
                rendu.append((None, e))
            fini.set()
        if not arret.is_set():
            threading.Thread(target=faire, daemon=True).start()
            while not fini.wait(0.1) and not arret.is_set():
                pass
        if arret.is_set():
            raise Refus('arret')
        if rendu[0][1]:
            raise rendu[0][1]
        return rendu[0][0]

    def suivi(la, total):
        if arret.is_set():
            raise Refus('arret')
        t = time.monotonic()                                   # le même nombre, coup sur coup : ce fichier est à un autre programme. Toutes les cinq secondes : portable.py relit ce qui est déjà là
        vu[:] = la, 0 if la != vu[0] else vu[1] + (t - vu[2] < 3), t
        dire(fait=la, total=total, attente=vu[1] > 3)
    depot, dossier, ou = P.Depot, P.Dossier, P.EDITIONS
    P.Depot, P.Dossier = (type('Suivi', (x,), {'plages': lambda s, v, x=x: a_cote(x.plages, s, v),
                                               'plage': lambda s, *a, x=x: a_cote(x.plage, s, *a) if threading.current_thread() is maitre else x.plage(s, *a)}) for x in (depot, dossier))
    P.EDITIONS = dossiers
    try:
        os.makedirs(dossiers, exist_ok=True)
        remettre_a_l_heure(dossiers)
        return P.installer(origine, voulue, not de_loin if tout is None else tout, suivi)
    finally:
        P.Depot, P.Dossier, P.EDITIONS = depot, dossier, ou


def remettre_a_l_heure(dossiers):
    """Un verrou daté du futur (l'horloge a reculé) ne vieillirait jamais : daté de maintenant, il tombe au bout de deux minutes comme les autres."""
    for f in glob.glob(os.path.join(glob.escape(dossiers), '*', '*.verrou')):
        try:
            if os.path.getmtime(f) > time.time() + 5:
                os.utime(f)
        except FileNotFoundError:                              # l'autre programme vient de finir
            pass


@propre
def suivre_origine(dossier, origine):
    """origine.json dit où lire ce qui n'est pas sur le disque. Le lanceur le sait mieux que ce fichier : illisible, ou d'un site d'avant, il est refait. Tout ce qui en vient est comparé à son empreinte."""
    f = os.path.join(dossier, 'origine.json')
    if os.path.exists(f) and '://' in (origine or ''):
        try:
            juste = P.lire_json(f) == {'adresse': origine}
        except (ValueError, OSError):
            juste = False
        if not juste:
            P.ecrire(f, P.en_json({'adresse': origine}))


def ecarter(dossier, voulue=None, racine_fausse=False):
    """Met de côté (« .ecarte », jamais effacé) ce qui est faux : la racine d'abord, et rien d'autre alors, car c'est elle qui juge les autres. Rend les noms."""
    def octets(n):
        try:
            with open(os.path.join(dossier, n), 'rb') as f:
                return f.read(RACINE_MAX + 1)
        except OSError:
            return None
    racine = octets('racine.txt')
    try:
        if racine_fausse or racine is None or voulue and P.empreinte(racine) != voulue.lower():
            raise ValueError
        faux = [n for n, _, e in P.Racine(racine).fichiers.values() if os.path.exists(os.path.join(dossier, n)) and P.empreinte_fichier(os.path.join(dossier, n)) != e]
    except ValueError:
        faux = [n for n in ('racine.txt', 'racine.recue') if octets(n) is not None]
    for n in faux:
        f = os.path.join(dossier, n)                           # à côté de ceux déjà mis de côté, jamais dessus
        os.replace(f, next(x for x in itertools.chain([f + '.ecarte'], ('%s.%d.ecarte' % (f, i) for i in itertools.count(2))) if not os.path.lexists(x)))
    return faux


@propre
def controler(dossier, voulue=None, dire=lambda **k: None, arret=None):
    """Relit la petite base en entier et compare tout à la racine. Rend la racine, ou un Refus."""
    f = os.path.join(dossier, 'racine.txt')
    if os.path.getsize(f) > RACINE_MAX:
        raise Refus('illisible', 'racine.txt trop grosse')
    with open(f, 'rb') as x:
        octets = x.read()
    if voulue and P.empreinte(octets) != voulue.lower():       # avant d'en lire un mot
        raise Refus('autre', 'empreinte lue : ' + P.empreinte(octets))
    r = P.Racine(octets)
    t = r.tables.get('publications')
    if t and r.valeurs.get('publications', t.nombre) != t.nombre:
        raise Refus('illisible', 'la racine annonce %d publications, sa table %d' % (r.valeurs['publications'], t.nombre))
    loin, base = os.path.exists(os.path.join(dossier, 'origine.json')), set(r.de_la_base())
    a_lire, fait = [], 0
    for k, (nom, taille, attendue) in r.fichiers.items():
        c = os.path.join(dossier, nom)
        if not os.path.exists(c):
            if k in base or not loin:
                raise Refus('incomplete', 'il manque ' + nom)
        elif os.path.getsize(c) != taille:
            raise Refus('empreinte', nom + ' : taille différente de celle de la racine')
        elif k in base:
            a_lire.append((c, nom, attendue, taille))
    dire(fait=0, total=sum(x[3] for x in a_lire))
    for c, nom, attendue, taille in a_lire:
        if arret and arret.is_set():
            raise Refus('arret')
        if P.empreinte_fichier(c) != attendue:
            raise Refus('empreinte', nom + ' : empreinte différente de celle de la racine')
        fait += taille
        dire(fait=fait)
    return r


# ================================================================ les blocs, sans numpy
def entiers(brut, a, n, o):
    """n entiers de o octets, rangés par plans à partir de l'octet a."""
    if a + n * o > len(brut):
        raise ValueError('bloc mal formé : trop court')
    if o == 1:
        return array('B', brut[a:a + n])
    x = bytearray(n * o)
    for i in range(o):
        x[i::o] = brut[a + i * n:a + (i + 1) * n]
    t = array(SIGNES[o])
    t.frombytes(bytes(x))
    if sys.byteorder == 'big':
        t.byteswap()
    return t


def cumul(x, o):
    """Le premier tel quel, puis chaque écart ajouté au précédent, modulo la taille de l'entier."""
    m = (1 << 8 * o) - 1
    return array(SIGNES[o], itertools.accumulate(x, lambda a, b: a + b & m))


def decoder(champs, n, octets):
    """Les colonnes d'un bloc de n lignes (des « array » ; pour un texte, une liste d'octets, None : rien), et leur poids. Tout doit tomber juste."""
    au_plus, d, nombre = P.plafond(champs, n), zlib.decompressobj(-15), n * sum(c[1] == 'texte' for c in champs)
    if nombre > TEXTES_MAX:
        raise ValueError('bloc mal formé : trop de textes')
    brut = d.decompress(octets, au_plus + 1)
    if len(brut) > au_plus or not d.eof or d.unused_data:
        raise ValueError('bloc mal formé : coupé, trop gros, ou suivi d\'autre chose')
    a, colonnes = 0, []
    for _, type_, *code in champs:
        o = P.TYPES[type_]
        if code == ['liste']:
            m = entiers(brut, a, 1, 4)[0]
            valeurs = cumul(entiers(brut, a + 4, m, o), o)
            place = entiers(brut, a + 4 + m * o, n, 2)
            if not m or max(place) >= m:
                raise ValueError('bloc mal formé : une place hors de sa liste')
            colonnes.append(array(SIGNES[o], (valeurs[p] for p in place)))
            a += 4 + m * o + 2 * n
            continue
        x = entiers(brut, a, n, o)
        a += n * o
        if type_ == 'texte':
            textes = []
            for t in x:
                if a + max(0, t - 1) > len(brut):
                    raise ValueError('bloc mal formé : un texte dépasse')
                textes.append(brut[a:a + t - 1] if t else None)
                (textes[-1] or b'').decode('utf-8')            # chacun, seul : un signe coupé entre deux textes ne passe pas non plus
                a += max(0, t - 1)
            colonnes.append(textes)
        else:
            colonnes.append(cumul(x, o) if code else x)
    if a != len(brut):
        raise ValueError('bloc mal formé : des octets en trop')
    return colonnes, len(brut) + UN_TEXTE * nombre


class Lecteur:
    """Une édition ouverte. Aucun octet n'est rendu sans que sa page et son bloc aient été comparés à leur empreinte."""

    @propre
    def __init__(self, dossier, racine, arret=None):
        self.racine, self.tables, self.verrou, self.arret, self.ferme = racine, racine.tables, threading.RLock(), arret or threading.Event(), False
        self.source, self.pages, self.blocs, self.garde, self.monte = P.Source(dossier, racine.fichiers), {}, {}, 0, 0
        if self.source.depot:
            self.source.cache = self._cache(os.path.join(dossier, 'cache.sqlite'))

    @staticmethod
    def _cache(f):
        """Celui de portable.py, mais ouvert pour plusieurs fils : chaque titre se lit dans le sien, un à la fois (self.verrou)."""
        c = P.Cache(f)
        if c.b:
            import sqlite3
            c.b.close()
            try:
                c.b = sqlite3.connect(f, timeout=30, check_same_thread=False)
            except sqlite3.Error:
                c.b = None
        return c

    def fermer(self):
        """Rend les fichiers : tant qu'ils sont ouverts, Windows refuse de les remplacer. Une lecture demandée après est refusée."""
        with self.verrou:
            vues, self.source.vues, self.ferme, self.blocs, self.garde = [v for v in self.source.vues.values() if v is not None], {}, True, {}, 0
            if self.source.cache and self.source.cache.b:
                self.source.cache.b.close()
                self.source.cache.b = None
            for v in vues:
                fichier = v.obj
                v.release()
                if hasattr(fichier, 'close'):
                    fichier.close()

    def _prevoir(self, lectures):
        """{(fichier, début, longueur): empreinte} : ensemble, et un bloc faux n'entre pas dans le cache."""
        self.source.prevoir(lectures, lectures) if COMPARE else self.source.prevoir(lectures)

    def _juste(self, fichier, debut, longueur, attendue):
        self._prevoir({(fichier, debut, longueur): attendue})
        o = bytes(self.source.lire(fichier, debut, longueur))
        if P.court(o) != attendue and self.source.de_loin(fichier):      # cache abîmé, ou réponse fausse : une seconde chance, pas deux
            self.source.oublier(fichier, debut)
            o = bytes(self.source.lire(fichier, debut, longueur))
        if P.court(o) != attendue:
            self.source.oublier(fichier, debut)
            raise Refus('empreinte', '%s, octets %d à %d' % (self.racine.fichiers[fichier][0], debut, debut + longueur))
        return o

    def _page(self, t, p):
        if (t.nom, p) not in self.pages:
            n = min(P.PAR_PAGE, t.blocs - p * P.PAR_PAGE)
            o = self._juste(t.index, t.debut + p * (12 + 20 * P.PAR_PAGE), 12 + 20 * n, self.racine.pages[t.page + p])
            fichier, debut = int.from_bytes(o[:4], 'little'), int.from_bytes(o[4:12], 'little')
            if fichier not in self.racine.fichiers_de(t.nom):  # une page ne parle que des fichiers de sa table
                raise Refus('illisible', 'table des blocs : ce fichier n\'est pas à « %s »' % t.nom)
            tailles = [int.from_bytes(o[i:i + 4], 'little') for i in range(12, 12 + 4 * n, 4)]
            bornes = list(itertools.accumulate(tailles, initial=debut))
            if bornes[-1] > self.racine.fichiers[fichier][1]:
                raise Refus('illisible', 'table des blocs : un bloc dépasse son fichier')
            if max(tailles) > P.plafond(t.champs, t.par_bloc) * 1.01 + 1000:      # comprimé, un bloc ne grossit que de quelques octets
                raise Refus('illisible', 'table des blocs : un bloc trop gros')
            self.pages[t.nom, p] = fichier, bornes, o[12 + 4 * n:]
        return self.pages[t.nom, p]

    def _ouvert(self):
        if self.ferme:
            raise Refus('ferme')

    @propre
    def annoncer(self, blocs):
        """[(table, b)] : va chercher ensemble ceux qui sont loin, au lieu d'un par un. La limite de lecture de portable.py vaut pour une demande : c'en est une neuve."""
        with self.verrou:
            self._ouvert()
            self.source.lu = 0
            lectures = {}
            for table, b in blocs:
                if (table, b) not in self.blocs:
                    fichier, bornes, e = self._page(self.tables[table], b // P.PAR_PAGE)
                    i = b % P.PAR_PAGE
                    lectures[fichier, bornes[i], bornes[i + 1] - bornes[i]] = e[16 * i:16 * i + 16]
            self._prevoir(lectures)

    @propre
    def bloc(self, table, b):
        """Les colonnes du bloc b, dans l'ordre des champs."""
        return self._bloc(table, b)[0]

    def _bloc(self, table, b):
        with self.verrou:
            self._ouvert()
            if (table, b) not in self.blocs:
                t = self.tables[table]
                if not 0 <= b < t.blocs:
                    raise Refus('illisible', 'bloc hors de sa table')
                fichier, bornes, e = self._page(t, b // P.PAR_PAGE)
                i = b % P.PAR_PAGE
                o = self._juste(fichier, bornes[i], bornes[i + 1] - bornes[i], e[16 * i:16 * i + 16])
                colonnes, poids = neuf = decoder(t.champs, min(t.par_bloc, t.nombre - b * t.par_bloc), o)
                while self.blocs and self.garde + poids > GARDE_MAX:
                    self.garde -= self.blocs.pop(next(iter(self.blocs)))[1]
                self.blocs[table, b], self.garde = neuf, self.garde + poids
            return self.blocs[table, b]

    @propre
    def colonnes(self, table, lignes_max=3_000_000):
        """{champ: toute la colonne} d'une table assez petite."""
        t = self.tables.get(table)
        if t is None:
            raise Refus('sans_table', table)
        if t.nombre > lignes_max:
            raise Refus('trop_grande', '%s : %d lignes' % (table, t.nombre))
        sortie = [[] if c[1] == 'texte' else array(SIGNES[P.TYPES[c[1]]]) for c in t.champs]
        for b in range(t.blocs):
            if self.arret.is_set():
                raise Refus('arret')
            if b % P.PAR_PAGE == 0:
                self.annoncer([(table, x) for x in range(b, min(b + P.PAR_PAGE, t.blocs))])
            colonnes, poids = self._bloc(table, b)
            self.monte += poids
            if self.monte > COLONNES_MAX:
                raise Refus('trop_grande', '%s : plus de %d Mo à garder en mémoire' % (table, COLONNES_MAX >> 20))
            for s, c in zip(sortie, colonnes):
                s.extend(c)
        return {c[0]: s for c, s in zip(t.champs, sortie)}

    @propre
    def ligne(self, table, ligne):
        """{champ: valeur} d'une ligne : un seul bloc est lu."""
        t = self.tables[table]
        return {c[0]: x[ligne % t.par_bloc] for c, x in zip(t.champs, self.bloc(table, ligne // t.par_bloc))}

    @propre
    def texte(self, table, ligne, champ=0):
        """Un texte, ou ''."""
        t = self.tables[table]
        o = self.bloc(table, ligne // t.par_bloc)[champ][ligne % t.par_bloc]
        return (o or b'').decode('utf-8')

# -*- coding: utf-8 -*-
"""Un programme Rust ordinaire dans le noyau : compilé en WebAssembly par rustc, lancé dans le bac à sable de wasmtime, avec un
budget de pas et de mémoire, un message d'une ligne à chaque arrêt, et le même résultat à chaque fois.

    m = compiler(source)                                   # RustRefuse (erreurs de rustc, en JSON) si elle ne compile pas ; RustAbsent si rien ne peut en être dit ici
    r = m.appeler('knn', [[0.0, 1.0], 1, [0.5], 1])        # r.valeur, r.erreur, r.ligne, r.pas, r.temps, r.texte, r.empreinte
    for e in compiler(source, essais=True).essayer(): ...  # un résultat par « #[test] », chacun dans une instance neuve

La source n'est pas modifiée : quelques lignes sont ajoutées après elle (enveloppe.rs dit ce qu'elles emploient). Le module
n'importe rien : ni fichier, ni réseau, ni horloge, ni hasard ; avec cosmos=True il peut lire une édition, et rien d'autre (pont.py). rustc, lui, tourne sur la machine et sait lire un fichier
(include_str!), que ses messages réciteraient à qui a lancé le programme. Trois barrières : ce qui ferait lire est refusé avant lui (INTERDITS) ; sous Linux, il est enfermé (enclore) ; et ce qu'il
a lu est contrôlé avant qu'un seul de ses mots soit rendu, qu'il réussisse ou non (controler_lectures)."""
import array
import ctypes
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import struct
import subprocess
import sys
import sysconfig
import tempfile
import threading
import time

try:
    import resource                                           # Linux et macOS
except ImportError:
    resource = None

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [d for d in (ICI, os.path.dirname(ICI)) if d not in sys.path]

try:
    import wasmtime
except (ImportError, OSError, RuntimeError):                  # pas installé, ou abîmé : compiler le dit
    wasmtime = None

import abaisser
import compteur
import module_a_part
import ouvrier
import pont
from module_a_part import sur_grande_pile

# Ce que faire_bibliotheque.py prépare (sysroot64/), et nos fichiers de travail (tmp/, enveloppes/)
RUST = os.path.abspath(os.environ.get('COSMOS_RUST') or os.path.join(ICI.rsplit(os.sep + 'cosmos' + os.sep, 1)[0], 'brut', '_noyau', 'rust'))
RUSTC = '1.93.0'                                               # la version pour laquelle les retouches de faire_bibliotheque.py sont écrites
PYTHON = 3, 11                                                 # avant, « re » ne sait pas lire les motifs de nettoyer()
CIBLE = 'wasm64-unknown-unknown'                               # des entiers « usize » et des pointeurs de 64 bits, comme la machine
NOM = 'programme.rs'
DIT = 16 << 20                                                # octets que rustc peut écrire sur une source ; une de plus et elle est refusée
CALCUL, MEMOIRE = 20, 2 << 30                                 # secondes de processeur (voir secondes()) et octets laissés à rustc et à l'éditeur de liens
ATTENTE = 60                                                  # secondes d'horloge au moins, et six fois le temps de processeur : au-delà, la machine n'avance plus
MARGE = 3, 2                                                  # qui juge le travail d'un autre lui laisse tant de fois plus de temps, et de mémoire
MODULE = 96 << 20                                             # octets du module que rustc rend (de 70 à 100 Mo, wasmtime tombe avec les 512 qui lui sont laissés)
DISQUE = 2 << 30                                              # octets libres sans lesquels un échec n'est jamais mis au compte de la source
PILE = 8 << 20                                                # récursion : au moins autant qu'en natif (1 Mo sous Windows, 2 dans un essai, 8 sous Linux)
PREPARER = 10 ** 12                                           # pas laissés à la lecture des arguments et à l'écriture du résultat


def lire_phrases():
    try:
        with open(os.path.join(ICI, 'phrases.txt'), encoding='utf-8') as f:
            return dict(l.rstrip('\n').split(' : ', 1) for l in f if ' : ' in l and not l.startswith('#'))
    except (OSError, ValueError):
        return {}


PHRASES = lire_phrases()


def dire(cle, *valeurs):
    """La phrase montrée à qui a lancé le programme, prise dans phrases.txt, que la marque ne compte pas : en corriger une ne change ni la marque, ni rien d'autre. Elle est montrée, jamais lue : aucun verdict,
    aucune valeur, aucune preuve n'en dépend. Absente, vide ou abîmée, il reste sa clé et ses valeurs. Ce qui entre dans une preuve (Resultat.erreur) ne passe donc jamais par ici."""
    try:
        return PHRASES[cle] % valeurs or cle
    except (LookupError, TypeError, ValueError, OverflowError):
        return ' '.join([cle, *map(str, valeurs)])


def attribut(propre):
    """Le premier « #![… feature( », en une lecture : chaque « #![ » est lu jusqu'à son crochet, et on repart de là."""
    return next((m for m in re.finditer(r'#!\s*\[[^\]]*', propre) if re.search(r'\bfeature\s*\(', m[0])), None)


def detour(propre):
    """Le premier « mod » ou « include » qu'une macro pourrait reprendre autrement qu'écrit : en faire « mod x; » d'un « mod x { } », ou un appel d'« include ». Aucun mot de Rust ne se fabrique
    (« ${concat(…)} » est refusé) : il est donc écrit quelque part, et c'est là qu'on le cherche. « mod » reste permis dans une macro là où elle le rend tel quel : au premier niveau d'une règle."""
    if not re.search(r'\bmacro_rules\b', propre):
        return None
    pile, appels, regles, ailleurs = [], 0, 0, 0                  # ce qui est ouvert ; combien d'appels de macro, de définitions, et dans la définition d'endroits où ses mots pourraient être déplacés
    for m in OUVRANTS.finditer(propre):
        if m['include']:
            if appels or regles:
                return m
            continue
        if m['mod'] and (appels or regles and (ailleurs or len(pile) and pile[-1] == 'regle' or not m['corps'])):
            return m
        if m[0] in ')]}':
            if pile:
                x = pile.pop()
                appels, regles, ailleurs = appels - (x == 'appel'), regles - (x == 'regle'), ailleurs - (x == 'ailleurs')
        elif m[0][-1] in '([{':
            dedans = pile and pile[-1] != 'ailleurs' and regles
            x = 'appel' if m['appel'] else 'regle' if m['regles'] else 'sur' if dedans and (m['rendu'] if pile[-1] == 'regle' else m['repete'] or m['mod']) else 'ailleurs' if regles else 'libre'
            pile.append(x)
            appels, regles, ailleurs = appels + (x == 'appel'), regles + (x == 'regle'), ailleurs + (x == 'ailleurs')


OUVRANTS = re.compile(r'(?P<regles>\bmacro_rules\s*!\s*(?:r#)?\w+\s*[(\[{])|(?P<appel>!\s*[(\[{])|(?P<rendu>=>\s*[(\[{])|(?P<repete>\$\s*\()|(?P<include>\binclude\b)|'
                      r'(?P<mod>\bmod\b(?P<corps>\s+(?:r#)?[\w$]+\s*\{)?)|[()\[\]{}]')


def liee(propre):
    """« #[link(…)] extern { } » : l'éditeur de liens ouvrirait une bibliothèque de la machine."""
    return re.search(r'\bextern\b' if re.search(r'\bmacro_rules\b', propre) else r'\bextern\s*\{', propre) and re.search(r'\blink\b', propre)


def renommee(propre):
    """Le premier « env as z » d'un « use », ou au bout d'un chemin (« std::env as z ») : « z! » lirait une variable de la machine. « env as f64 », une valeur convertie, reste permis."""
    dans = False
    for m in re.finditer(r';|\buse\b|(::\s*)?(?:r#)?\benv\s+as\b', propre):
        if m[0] in (';', 'use'):
            dans = m[0] == 'use'
        elif dans or m[1]:
            return m


# Refusé avant de lancer rustc, qui ouvrirait un autre fichier que la source ; sous Windows, ouvrir « \\machine\x » suffit à se présenter à cette machine. Cherché dans la source découpée comme rustc la
# découpe (nettoyer). Ce qui passerait encore ne sort pas : voir controler_lectures.
INTERDITS = (('\ufffd', 'interdit_signe'),
             (r'\binclude(_str|_bytes)\b|\binclude\s*!|\binclude\s+as\b', 'interdit_include'),
             (r'\bmod\b(?!\s+(r#)?[\w$]+\s*\{)', 'interdit_mod'),
             (detour, 'interdit_detour'),
             (r'\b(option_)?env\s*!|\boption_env\b', 'interdit_env'),
             (renommee, 'interdit_env_renomme'),
             (r'\$\s*\{|\bmacro\b|\brustc_builtin_macro\b', 'interdit_macro'),
             (r'\bdebugger_visualizer\b', 'interdit_visualizer'),
             (liee, 'interdit_link'),
             (attribut, 'interdit_feature'))


class RustRefuse(Exception):
    """La source est en cause : elle ne compile pas, ou rustc ne vient pas à bout d'elle alors que la machine va bien (voir trancher). erreurs : les messages de rustc (JSON), sans les
    avertissements."""

    def __init__(self, texte, erreurs=()):
        super().__init__(texte)
        self.erreurs = list(erreurs)


class RustAbsent(Exception):
    """Rien ne peut être dit du programme ici : rustc, ou la bibliothèque que fait faire_bibliotheque.py, manque sur cette machine."""


class CompilationArretee(RustAbsent):
    """La machine n'a pas pu compiler : le disque, la mémoire, un programme tué, une horloge qui n'avance plus. Ce n'est pas un verdict sur le programme, et qui juge le traite comme une
    machine sans Rust. Ni réponse ni preuve."""
    SUITE = 'arretee_machine'

    def __init__(self, raison):
        super().__init__(dire('arretee', raison, dire(self.SUITE)))


class TropLongue(CompilationArretee):
    """Le temps permis est passé sur cette source, et la machine va bien. Une machine plus rapide finirait peut-être : pas un refus pour qui l'écrit ; c'en est un pour qui la juge (juge=True),
    qui laisse MARGE fois plus de temps."""
    SUITE = 'arretee_longue'


class Douteux(CompilationArretee):
    """Un échec que la machine et la source peuvent causer l'une comme l'autre. trancher décide ; refus : ce qui est dit si c'est la source. S'il en sort sans être tranché, il ne juge rien."""

    def __init__(self, raison, refus=None, sorte=''):
        super().__init__(raison)
        self.raison, self.sorte, self.refus = raison, sorte, refus or RustRefuse(dire('deux_fois', raison))


class MachineRefusee(RustAbsent):
    """Le noyau n'a été éprouvé que sur un PC (x86-64), sous Windows et Linux. Ailleurs, un nombre pourrait différer sans que rien ne le dise (sur ARM, le signe d'un NaN calculé) : ni réponse ni preuve."""

    def __init__(self, lue):
        super().__init__(dire('pas_un_pc', lue))


class Resultat:
    """valeur ; erreur (None, ou une ligne) et sa ligne dans la source ; pas ; temps du calcul en secondes ; texte : sortie
    standard ; journal : sortie d'erreur ; modifies : les arguments « &mut » après l'appel ; lectures et preuve : voir pont.py."""
    __slots__ = ('valeur', 'erreur', 'ligne', 'pas', 'temps', 'texte', 'journal', 'octets', 'modifies', 'nom', 'lectures', 'preuve')

    def __init__(self, nom):
        self.nom, self.texte, self.journal, self.modifies = nom, '', '', []
        self.valeur = self.erreur = self.ligne = self.pas = self.temps = self.octets = self.lectures = self.preuve = None

    @property
    def empreinte(self):
        return hashlib.sha256((self.octets or b'') + b'\0' + (self.erreur or '').encode()).hexdigest()[:32]

    def __repr__(self):
        return '%s [%s pas, %.6f s]' % ('erreur, ligne %s : %s' % (self.ligne, self.erreur) if self.erreur else repr(self.valeur), self.pas, self.temps or 0)


# ---- la machine

def lire_machine():
    """-> (système, processeur annoncé, ce que le système en sait : sous Windows le numéro du vrai processeur, ou None ; sous Linux le début de /proc/cpuinfo)."""
    su = None
    if sys.platform == 'win32':
        try:
            k, imite, vrai = ctypes.WinDLL('kernel32'), ctypes.c_ushort(), ctypes.c_ushort()
            k.GetCurrentProcess.restype = ctypes.c_void_p
            if k.IsWow64Process2(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(imite), ctypes.byref(vrai)):
                su = vrai.value
        except (OSError, AttributeError):                     # un Windows trop vieux pour le dire
            pass
    elif sys.platform == 'linux':
        try:
            with open('/proc/cpuinfo', encoding='utf-8', errors='replace') as f:
                su = f.read(4096)
        except OSError:
            su = ''
    return sys.platform, platform.machine(), su


def controler_machine():
    """Lève MachineRefusee ailleurs que sur un PC sous Windows ou Linux, et dans le doute. Un ARM qui imite un PC est un ARM. Aucun réglage ne passe outre."""
    systeme, dit, su = lire_machine()
    if systeme == 'win32':
        if su == 0x8664:
            return
        raise MachineRefusee(dire('machine_illisible', 'Windows') if su is None else dire('machine_imite' if su == 0xAA64 and dit.upper() == 'AMD64' else 'machine_processeur', 'Windows',
                                                                                          {0xAA64: 'ARM64', 0x14C: 'x86 de 32 bits'}.get(su, 'n° %#x' % su)))
    if systeme == 'linux':
        pc = dit in ('x86_64', 'amd64')
        if pc and 'vendor_id' in su and 'VirtualApple' not in su:
            return
        raise MachineRefusee(dire('machine_illisible', 'Linux') if pc and not su else dire('machine_imite_autre', 'Linux') if pc else dire('machine_processeur', 'Linux', dit or 'illisible'))
    raise MachineRefusee(dire('machine_mac', dit or 'illisible') if systeme == 'darwin' else dire('machine_autre', systeme))


# ---- rustc

def comment_faire(version=None, bibliotheque=True):
    """Ce qu'il reste à taper, dans l'ordre, pour une machine dont rustc annonce cette version (None : il ne se lance pas)."""
    commandes, passe_avant = [], os.environ.get('RUSTUP_TOOLCHAIN')
    if version != RUSTC:
        commandes = ['rustup toolchain install %s --profile minimal -c rust-src' % RUSTC, 'rustup override set %s' % RUSTC]
        commandes[0] = dire('rustc_taper' if shutil.which('rustup') else 'rustc_installer', RUSTC, commandes[0])
    if bibliotheque:
        la_faire = ' '.join('"%s"' % x if ' ' in x else x for x in (sys.executable, os.path.join(ICI, 'faire_bibliotheque.py')))
        commandes.append(la_faire if commandes else dire('la_faire', la_faire))
    return dire('oter_variable', ' ; '.join(commandes), passe_avant) if passe_avant and version != RUSTC else ' ; '.join(commandes)


def comment_wasmtime():
    """Ce qu'il reste à taper pour donner wasmtime au Python qui tourne. Celui d'Ubuntu, de Debian ou de Homebrew refuse « pip install » (PEP 668, un fichier le dit) : il faut un Python à part."""
    if sys.prefix == sys.base_prefix and os.path.exists(os.path.join(sysconfig.get_path('stdlib'), 'EXTERNALLY-MANAGED')):
        a_part = os.path.join(ICI.rsplit(os.sep + 'cosmos' + os.sep, 1)[0], 'cosmos', '_venv')
        return dire('wasmtime_a_part', sys.executable, a_part, os.path.join(a_part, 'bin', 'python'))
    return dire('wasmtime_prendre', sys.executable)


def rustc_de_la_machine():
    """-> (son dossier, rustc, ce qu'il dit de lui). Cherché depuis ce dossier : « rustup override set », posé une fois sur le dépôt, vaut alors d'où que l'on soit lancé."""
    controler_machine()
    try:
        base = subprocess.run(['rustc', '--print', 'sysroot'], capture_output=True, text=True, check=True, cwd=ICI).stdout.strip()
        rustc = os.path.join(base, 'bin', 'rustc.exe' if os.name == 'nt' else 'rustc')
        return base, rustc, subprocess.run([rustc, '-vV'], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        dit = (getattr(e, 'stderr', None) or '').strip().split('\n')[0][:200]      # rustup dit pourquoi : aucune version choisie, pas de réseau pour la prendre…
        raise RustAbsent(dire('rustc_absent', ' (%s)' % dit if dit else '', comment_faire())) from None


def outils():
    """(rustc, éditeur de liens, version). Celui de la machine, seulement lu."""
    if not hasattr(outils, 'vu'):
        base, rustc, dit = rustc_de_la_machine()
        hote = re.search('host: (.*)', dit)[1]
        lld = os.path.join(base, 'lib', 'rustlib', hote, 'bin', 'rust-lld' + ('.exe' if os.name == 'nt' else ''))
        version = re.search('release: (.*)', dit)[1]
        try:
            with open(os.path.join(RUST, 'sysroot64', 'fait.txt'), encoding='utf-8') as f:
                fait = f.read()
        except OSError:
            raise RustAbsent(dire('bibliotheque_manque', RUST, comment_faire(version))) from None
        if len(fait.split()) < 2:
            raise RustAbsent(dire('bibliotheque_abimee', RUST, comment_faire(version)))
        pour = fait.split()[1].rstrip(',')
        if pour != version:                                       # le plus souvent, une fenêtre neuve qui prend la version la plus récente : rien n'est à refaire
            raise RustAbsent(dire('bibliotheque_autre', pour, version, comment_faire(version, pour != RUSTC)))
        outils.vu = rustc, lld, dit + fait
    return outils.vu


def marque():
    """Seize chiffres qui nomment ce noyau : le compilateur, la bibliothèque, et les fichiers du noyau qui font la réponse et le nombre de pas. Même marque : même
    réponse et mêmes pas, sous Windows comme sous Linux, pour la même source et les mêmes options de compilation. Autre marque : les pas ne se comparent pas. phrases.txt n'y est pas : voir dire."""
    h = hashlib.sha256('\n'.join(l for l in outils()[2].splitlines() if not l.startswith('host: ')).encode())
    for nom in ('rust_noyau.py', 'abaisser.py', 'compteur.py', 'enveloppe.rs', 'pont.py', 'cosmos.rs', 'decompresser.rs', 'edition.rs', '../module_a_part.py', '../ouvrier.py'):      # les deux derniers règlent wasmtime : la pile d'un
        with open(os.path.join(ICI, nom), encoding='utf-8') as f:     # programme, et ses bornes. La fin des lignes ne compte pas
            h.update(hashlib.sha256(f.read().encode()).digest())
    return h.hexdigest()[:16]


def milieu(bootstrap=False, natif=False):
    """Un environnement réduit : env!() ne voit rien de la machine. natif : tout, pour trouver l'éditeur de liens de Windows."""
    e = dict(os.environ) if natif else {k: os.environ[k] for k in ('SYSTEMROOT',) if k in os.environ}
    tmp = os.path.join(RUST, 'tmp')
    os.makedirs(tmp, exist_ok=True)
    e.update(TMP=tmp, TEMP=tmp, TMPDIR=tmp)
    if bootstrap:
        e['RUSTC_BOOTSTRAP'] = '1'
    return e


# LLVM calcule d'avance la fonction mathématique d'un nombre écrit dans la source (2.0.ln()) avec la bibliothèque du PC qui compile : un autre dernier chiffre sous
# Linux que sous Windows, et que la même fonction du même nombre reçu en argument. Ce réglage de LLVM, fait pour cela, laisse le calcul au programme.
SANS_AVANCE = ['-C', 'llvm-args=-disable-fp-call-folding']


def communs(natif):
    """Pas « +wide-arithmetic » : avec rustc 1.93 il rend des réponses fausses sans rien dire (format!("{:.3}", 1.23456) = 0.002 quand la bibliothèque
    est compilée avec). Les noms des fonctions restent dans le module (strip=debuginfo) : abaisser.py en cherche deux, puis les jette."""
    if natif:
        return ['-C', 'panic=abort']
    return ['--target', CIBLE, '--sysroot', os.path.join(RUST, 'sysroot64'), '-C', 'panic=abort',
            '-C', 'target-feature=+simd128', '-C', 'linker=' + outils()[1], '-C', 'link-arg=-zstack-size=%d' % PILE, '-C', 'strip=debuginfo', *SANS_AVANCE]


def bibliotheque(source, nom, natif=False, optimiser=3, bootstrap=False):
    """Compile une fois pour toutes une bibliothèque de confiance (enveloppe.rs, un « kit »). -> chemin du .rlib, à donner à compiler()."""
    cle = '\0'.join((source, outils()[2], repr((nom, communs(natif), optimiser, bootstrap))))
    d = os.path.join(RUST, 'enveloppes', hashlib.sha256(cle.encode()).hexdigest()[:16])
    but = os.path.join(d, 'lib%s.rlib' % nom)
    if not os.path.exists(but):
        os.makedirs(d, exist_ok=True)
        src, neuf = (os.path.join(d, '%s-%d%s' % (nom, os.getpid(), x)) for x in ('.rs', '.rlib'))
        with open(src, 'w', encoding='utf-8', newline='\n') as f:
            f.write(source)
        r = subprocess.run([outils()[0], '--edition', '2021', *communs(natif), '-C', 'opt-level=%s' % optimiser, '--crate-type', 'rlib', '--crate-name', nom,
                            '--remap-path-prefix', '%s=/noyau' % d, '--remap-path-prefix', '%s=%s.rs' % (src, nom), '-o', neuf, src], capture_output=True, text=True, encoding='utf-8',
                           env=milieu(bootstrap, natif), cwd=d)
        os.remove(src)
        if r.returncode:
            raise RustRefuse('%s ne compile pas\n%s' % (nom, r.stderr))
        os.replace(neuf, but)
    return but


def enveloppe(natif, optimiser, cosmos=False):
    """enveloppe.rs compilée pour cette cible, et cosmos.rs avec decompresser.rs et edition.rs s'il le faut ; refaites si elles, rustc ou la bibliothèque standard ont changé. -> {nom: chemin}"""
    def texte(nom):
        with open(os.path.join(ICI, nom), encoding='utf-8') as f:
            return f.read()
    try:
        r = {'enveloppe': bibliotheque(texte('enveloppe.rs') + (pont.VIDES if cosmos else ''), 'enveloppe', natif, optimiser, True)}
        if cosmos:
            r['cosmos'] = bibliotheque(texte('cosmos.rs') + texte('decompresser.rs') + texte('edition.rs'), 'cosmos', natif, optimiser)
    except RustRefuse as e:                                       # nos fichiers, pas le programme : disque plein, bibliothèque abîmée…
        raise RustAbsent(str(e)) from None
    except OSError as e:                                          # un dossier où l'on ne peut pas écrire
        raise CompilationArretee(e) from None
    return r


# Les blancs de Rust, et ce qui commence ou continue un mot : toute lettre ; hors de l'ASCII, un signe qui n'en est pas une est pris ici pour une lettre, puis marqué
BLANCS, LETTRE = '\t-\r \x85\u200e\u200f\u2028\u2029', 'A-Za-z_\x80-\x84\x86-\u200d\u2010-\u2027\u202a-\U0010ffff'
_L, _M, _EXP = '[%s]' % LETTRE, '[0-9%s]' % LETTRE, '[eE][+-]?[0-9_]*+'
_SIGNE = r"(?:(?:\r\n|[^\\])'|(?:\\(?:\r\n|.)|[^'/\n\\]|\n(?='))*+(?:'|\\?\Z|))"      # la suite de « ' » quand ce n'est pas une durée
JETON = re.compile(''.join((
    r'''(?:[\t-\r (){}\[\];:,.<>=+*&|!?@$%^~\\`-]|\#(?!")|(?![bcr]{1,2}["'#])[A-Za-z_][0-9A-Za-z_]*+(?![\x80-\U0010ffff]))++''',      # le plus courant, d'un coup
    r'|(?P<cache>//[^\n]*|(?:[bc]?"(?:\\.|[^"\\])*+(?:"|\\?\Z)|b\'', _SIGNE, "|'(?!", _M, r")", _SIGNE, r"|'(?:\r\n|[^\\])')(?P<suite>", _L, _M, '*+)?)',
    r'|[bc]?r(?P<brut>\#*+)"|(?P<commentaire>/\*)|(?P<garde>\#")',
    r"|(?P<nombre>(?:0[bo]_*+(?![0-9_])|0x_*+(?![0-9a-fA-F_])|(?:0x[0-9a-fA-F_]*+|(?:0[bo])?[0-9_]++)(?:\.(?!\.|", _L, ')(?:[0-9][0-9_]*+(?:', _EXP, ')?)?|', _EXP, ')?)', _M, '*+)',
    "|(?P<mot>'?r\\#", _L, _M, "*+|'", _M, "++'?|", _M, '++)|.')), re.S)


def nettoyer(src, texte=' '):
    """La source, même longueur et mêmes lignes, commentaires et textes remplacés par des blancs : pour y chercher des mots. Découpée comme rustc le fait : là où nous verrions un texte et lui
    du code, un mot nous échapperait. Un signe dont Rust ne veut pas hors d'un texte y devient « \ufffd ». texte : par quoi remplacer un texte, pour qui a besoin de savoir qu'il y en a un."""
    sortie, code, k = [], 0, 0

    def remplacer(a, b, par=' '):
        nonlocal code
        sortie.extend((src[code:a], re.sub(r'[^\n]', par, src[a:b])))
        code = b
    if src[:1] == '\ufeff':                                        # rustc l'ôte
        remplacer(0, 1)
        k = 1
    if src.startswith('#!', k) and not re.compile('#![%s]*\\[' % BLANCS).match(src, k):      # « #!/usr/bin/env … » : rustc saute la ligne entière, même si un commentaire s'y ouvre
        fin = src.find('\n', k) % (len(src) + 1)
        remplacer(k, fin, '\ufffd' if re.compile('#![%s]*/[/*]' % BLANCS).match(src, k) else ' ')      # un commentaire, puis peut-être « [ » plus loin : il ne la saute pas toujours
        k = fin
    m = re.compile('[%s]*(-{3,})' % BLANCS).match(src, k)          # un en-tête, que Rust ne connaît pas encore
    if m:
        remplacer(*m.span(1), '\ufffd')
        k = m.end()
    while k < len(src):
        m = JETON.match(src, k)
        a, k = k, m.end()
        if m['commentaire']:                                      # les commentaires de Rust s'emboîtent
            n = 1
            while n:
                q = re.compile(r'/\*|\*/').search(src, k)
                if not q:
                    k = len(src)
                    break
                n += 1 if q[0] == '/*' else -1
                k = q.end()
            remplacer(a, k)
        elif m['brut'] is not None:                               # r#"…"#, puis le mot qui y serait collé
            q = src.find('"' + m['brut'], k)
            fin = len(src) if q < 0 else q + 1 + len(m['brut'])
            k = re.compile('(?:%s%s*+)?' % (_L, _M)).match(src, fin).end()
            remplacer(a, k, texte if src[fin:k].isascii() or src[fin:k].isidentifier() else '\ufffd')
        elif m['cache']:
            remplacer(a, k, texte if src[a] != '/' and (not m['suite'] or m['suite'].isascii() or m['suite'].isidentifier()) else '\ufffd' if m['suite'] and not m['suite'].isascii() and not m['suite'].isidentifier() else ' ')
        elif m['garde']:                                          # « #" » : un texte réservé, que Rust 2021 et Rust 2024 ne coupent pas au même endroit
            remplacer(a, k, '\ufffd')
        elif not m[0].isascii():
            if m[0] in '\x85\u200e\u200f\u2028\u2029':
                remplacer(a, k)
            elif m['mot'] is None or not re.sub(r"^'(r#)?|'$", '', m[0]).isidentifier():
                remplacer(a, k, '\ufffd')
    return ''.join(sortie) + src[code:]


def couper(t, sep=','):
    """Coupe t aux virgules qui ne sont dans aucune parenthèse, ni dans < >."""
    morceaux, prof, debut = [], 0, 0
    for k, c in enumerate(t):
        if c in '([{<':
            prof += 1
        elif c in ')]}' or c == '>' and t[k - 1] not in '-=':
            prof -= 1
        elif c == sep and not prof:
            morceaux.append(t[debut:k])
            debut = k + 1
    return [m.strip() for m in morceaux + [t[debut:]] if m.strip()]


def fonctions(propre):
    """{nom: ([(nom d'argument, type)], type rendu)} des fonctions du premier niveau qu'on peut appeler, et {nom: raison} des autres."""
    trouvees, autres = {}, {}
    prof, k, vu = 0, 0, 0
    tete = re.compile(r'[{}]|\bfn\s+((?:r#)?\w+)\s*(<)?')
    for m in iter(lambda: tete.search(propre, k), None):
        k = m.end()
        if m[0] in '{}':
            prof += 1 if m[0] == '{' else -1
            continue
        if prof:
            continue
        avant, vu = propre[max(vu - 1, *(propre.rfind(c, vu, m.start()) for c in ';}')) + 1:m.start()], m.start()      # rien avant la fonction d'avant
        nom, generique = m[1], ''
        if m[2]:
            n, debut = 1, k
            while n and k < len(propre):
                n += (propre[k] == '<') - (propre[k] == '>' and propre[k - 1] != '-')
                k += 1
            generique = propre[debut:k - 1]
        ouvre = propre.find('(', k)
        if ouvre < 0:                                             # sinon k reviendrait en arrière, et la boucle ne finirait pas
            break
        n, k = 1, ouvre + 1
        while n and k < len(propre):
            n += (propre[k] in '([{') - (propre[k] in ')]}')
            k += 1
        params, fin = propre[ouvre + 1:k - 1], re.compile(r'[{;]').search(propre, k)
        if not fin:
            break
        rendu = re.sub(r'\bwhere\b.*', '', propre[k:fin.start()], flags=re.S).strip()
        k = fin.start()
        condition = '#[' in avant and re.search(r'#\[\s*(cfg|test|bench)\b', avant)
        if condition:
            if condition[1] == 'cfg':
                autres[nom] = 'fonction sous « #[cfg(…)] », qui existe ou non selon la machine'
            continue
        if any(not re.match(r"'\w+", g) for g in couper(generique)):
            autres[nom] = 'fonction générique'
        elif re.search(r'\b(async|extern|unsafe)\b', avant):
            autres[nom] = 'fonction async, extern ou unsafe'
        else:
            sans = lambda t: re.sub(r"&\s*'\w+\s*", '&', re.sub(r"<\s*'\w+\s*>", '', t)).strip()
            args = []
            for q, p in enumerate(couper(params)):
                p = re.sub(r'^#\[[^\]]*\]\s*', '', p)
                motif, _, t = p.partition(':')
                motif = re.sub(r'^mut\s+', '', motif.strip())
                args.append((motif if re.fullmatch(r'(r#)?\w+', motif) else 'argument %d' % (q + 1), sans(t)))
            if any(re.search(r'\b(impl|dyn)\b|\bfn\s*\(', t) for _, t in args):
                autres[nom] = 'un argument est une fonction ou « impl »'
            else:
                trouvees[nom] = args, sans(rendu[2:]) if rendu.startswith('->') else '()'
    return trouvees, autres


def suite(fs):
    """Le texte ajouté après la source, et {n° de ligne dans ce texte: fonction}."""
    L, ou = ['', '#[allow(warnings, unsafe_code)] mod env_appels_ { use super::*;'], {}
    for nom, (args, _) in fs.items():
        o = ['#[unsafe(no_mangle)] pub extern "C" fn env_appel_%s(n: u32) { let mut l = ::enveloppe::arguments(%d, n);' % (nom.replace('r#', ''), len(args))]
        passes, relus = [], []
        for k, (a, t) in enumerate(args):
            o.append(' let x%d: %s = ::enveloppe::argument(&mut l, "%s");' % (k, t, a.replace('r#', '')))
            if re.match(r'&\s*mut\b', t):
                o.append(' let (x%d, y%d) = ::enveloppe::deux(x%d);' % (k, k, k))
                relus.append(k)
            passes.append('x%d' % k)
        o.append(' ::enveloppe::poser(move || { let r = super::%s(%s); ::std::boxed::Box::new(move || { ::enveloppe::rendre(&r);%s }) }); }' % (
            nom, ', '.join(passes), ''.join(' ::enveloppe::rendre(y%d);' % k for k in relus)))
        ou[len(L)] = nom
        if nom == 'main' and not args:
            o[-1] = ' ::enveloppe::poser(move || { ::enveloppe::terminer(super::main()); ::std::boxed::Box::new(|| ::enveloppe::rendre(&())) }); }'
        L.append(''.join(o))
    return '\n'.join(L + ['}', '']), ou


class Groupe:
    """rustc et ce qu'il lance, tenus ensemble : mémoire et temps de processeur bornés, tous arrêtés à la fermeture."""

    def __init__(self, p, memoire):
        self.k, self.t = ctypes.WinDLL('kernel32', use_last_error=True), None

        class Base(ctypes.Structure):                         # JOBOBJECT_BASIC_LIMIT_INFORMATION
            _fields_ = [('duree', ctypes.c_int64), ('duree_tous', ctypes.c_int64), ('drapeaux', ctypes.c_uint32), ('min', ctypes.c_size_t), ('max', ctypes.c_size_t),
                        ('actifs', ctypes.c_uint32), ('affinite', ctypes.c_size_t), ('priorite', ctypes.c_uint32), ('ordre', ctypes.c_uint32)]

        class Limites(ctypes.Structure):                      # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
            _fields_ = [('base', Base), ('compteurs', ctypes.c_uint64 * 6), ('processus', ctypes.c_size_t), ('travail', ctypes.c_size_t),
                        ('pic_processus', ctypes.c_size_t), ('pic_travail', ctypes.c_size_t)]
        self.k.CreateJobObjectW.restype = ctypes.c_void_p
        self.k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        self.k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.k.QueryInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
        self.k.CloseHandle.argtypes = [ctypes.c_void_p]
        l = Limites()
        l.base.drapeaux, l.travail = 0x2000 | 0x200, memoire      # tous arrêtés à la fermeture ; mémoire de l'ensemble
        self.g = self.k.CreateJobObjectW(None, None)
        if not (self.g and self.k.SetInformationJobObject(self.g, 9, ctypes.byref(l), ctypes.sizeof(l)) and self.k.AssignProcessToJobObject(self.g, int(p._handle))):
            if p.poll() is None:                                  # déjà fini : rien à borner
                p.kill()
                raise ctypes.WinError(ctypes.get_last_error())

    def processeur(self):
        t = (ctypes.c_int64 * 6)()                                # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION : programme, système, …
        self.k.QueryInformationJobObject(self.g, 1, t, 48, None)
        return (t[0] + t[1]) / 1e7

    def fermer(self):
        self.k.CloseHandle(self.g)


def secondes(octets):
    """Le temps de processeur laissé à rustc pour une source de cette taille : 20 s jusqu'à 50 Ko, 1 s de plus par 5 Ko, 120 s au plus. (Une source ordinaire de
    200 Ko en prend 19 sur un Ryzen 7 5800X, une de 8 Ko moins de 2.)"""
    return min(CALCUL + max(0, octets - 50000) // 5000, 6 * CALCUL)


def limitee(commande, calcul):
    """macOS ne sait pas borner un programme déjà lancé : c'est sh qui pose la borne de processeur, puis devient rustc. Rien n'y borne la mémoire."""
    if not resource or hasattr(resource, 'prlimit'):
        return commande
    return ['/bin/sh', '-c', 'ulimit -S -t %d 2>/dev/null; ulimit -H -t %d 2>/dev/null; exec "$0" "$@"' % (calcul, calcul + 5), *commande]


def borner(p, calcul, memoire):
    """Sous Linux : la mémoire (adresses réservées comprises) et le temps de processeur de rustc, et de chaque programme qu'il lance ensuite."""
    if hasattr(resource, 'prlimit'):
        for quoi, doux, dur in ((resource.RLIMIT_AS, memoire, memoire), (resource.RLIMIT_CPU, calcul, calcul + 5)):      # à calcul : SIGXCPU, qui se reconnaît
            try:
                avant = resource.prlimit(p.pid, quoi)[1]
                dur = dur if avant == resource.RLIM_INFINITY else min(dur, avant)
                resource.prlimit(p.pid, quoi, (min(doux, dur), dur))
            except ProcessLookupError:                            # déjà fini : rien à borner
                return


def enclore(lire, ecrire):
    """Linux : le fil qui l'appelle, et tout programme qu'il lance ensuite, n'ouvrent plus rien hors de ces dossiers (Landlock, depuis Linux 5.13 ; aucun droit à demander). -> False si ce Linux ne
    sait pas le faire."""
    l = ctypes.CDLL(None, use_errno=True)
    version = l.syscall(444, None, ctypes.c_size_t(0), 1)         # landlock_create_ruleset, qui ne rend ici que sa version
    if version < 1:
        return False
    tout = (1 << 12 + min(version, 3)) - 1                        # lire, écrire, lancer, créer, effacer… ; déplacer d'un dossier à l'autre à partir de la version 2, tronquer à partir de la 3
    regles = l.syscall(444, ctypes.byref(ctypes.c_uint64(tout)), ctypes.c_size_t(8), 0)
    try:
        for places, droits in (lire, 1 | 4 | 8), (ecrire, tout):
            for x in filter(os.path.exists, places):
                f = os.open(x, os.O_PATH | os.O_CLOEXEC)
                try:
                    permis = droits if os.path.isdir(x) else droits & (1 | 2 | 4)
                    if l.syscall(445, regles, 1, struct.pack('=Qi', permis, f), 0):
                        return False
                finally:
                    os.close(f)
        return regles >= 0 and l.prctl(38, 1, 0, 0, 0) == 0 and l.syscall(446, regles, 0) == 0
    finally:
        if regles >= 0:
            os.close(regles)


# Où sont les bibliothèques du système, que rustc charge en se lançant
SYSTEME = '/lib', '/lib64', '/usr/lib', '/usr/lib64', '/etc/ld.so.cache', '/nix/store', '/gnu/store'


def lancer(commande, d, lire, **k):
    """subprocess.Popen. lire : les dossiers que le programme peut lire, en plus de d ; None : tout. L'enclos ne se quitte pas : c'est un fil à part qui y entre, lance le programme, et finit."""
    if not lire:
        return subprocess.Popen(commande, cwd=d, **k)
    rendu = []

    def entrer():
        try:
            if not enclore([*lire, *SYSTEME], [d, os.devnull]):
                raise OSError('ce Linux ne sait pas enfermer un programme')
            rendu.append(subprocess.Popen(commande, cwd=d, **k))
        except BaseException as e:
            rendu.append(e)
    fil = threading.Thread(target=entrer)
    fil.start()
    fil.join()
    if isinstance(rendu[0], BaseException):
        raise rendu[0]
    return rendu[0]


def enclos():
    """Les dossiers dont rustc a besoin, si cette machine sait l'y enfermer ; sinon None : Windows, un Linux trop ancien, ou un système rangé autrement, où rustc enfermé ne se lancerait pas. Une fois
    qu'elle a su, il ne tourne plus jamais dehors. Un Linux qui ne sait pas le dit, une fois, sur la sortie d'erreur : la réponse, elle, ne change pas."""
    if not hasattr(enclos, 'vu'):
        vu = None
        if sys.platform == 'linux':
            base = os.path.dirname(os.path.dirname(outils()[0]))
            lire = [os.path.join(base, x) for x in ('bin', 'lib', 'lib64')] + [os.path.join(RUST, 'sysroot64')]
            try:
                p = lancer([outils()[0], '-vV'], milieu()['TMPDIR'], lire, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                vu = lire if RUSTC.encode() in p.communicate()[0] else None
            except OSError:
                pass
            if vu is None and sys.stderr:
                print(dire('sans_enclos'), file=sys.stderr, flush=True)
        enclos.vu = vu
    return enclos.vu


def lancer_borne(commande, d, env, calcul=CALCUL, memoire=MEMOIRE, lire=None):
    """-> (code, ce qui est écrit sur la sortie d'erreur). Lève RustRefuse s'il en est écrit plus de DIT octets, Douteux au-delà de calcul secondes de processeur ou si le programme tombe,
    CompilationArretee si la machine n'avance plus. lire : voir lancer."""
    p = lancer(limitee(commande, calcul), d, lire, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
               start_new_session=os.name != 'nt')
    dit, trop = [], threading.Event()

    def tuer():
        try:
            os.killpg(p.pid, signal.SIGKILL) if resource else p.kill()      # avec ce qu'il a lancé ; sous Windows, c'est la fermeture du groupe qui le fait
        except ProcessLookupError:                                # déjà fini
            pass

    def ecouter():                                                # par un tuyau : rien de ce qu'il écrit ne va sur le disque
        n = 0
        while n <= DIT:
            o = p.stderr.read1(1 << 16)
            if not o:
                return
            n += len(o)
            dit.append(o)
        trop.set()
        tuer()
    g = Groupe(p, memoire) if os.name == 'nt' else None
    fil = threading.Thread(target=ecouter, daemon=True)
    fil.start()
    try:
        borner(p, calcul, memoire)
        attente = max(ATTENTE, 6 * calcul)
        fin = time.monotonic() + attente
        while True:
            try:
                code = p.wait(0.5)
                break
            except subprocess.TimeoutExpired:
                if g and g.processeur() > calcul:
                    raise trop_long('rustc', calcul) from None
                if time.monotonic() > fin:
                    raise CompilationArretee(dire('attente', attente, calcul)) from None
    finally:
        if g:
            g.fermer()
        if resource or p.poll() is None:                          # même fini : rustc tombé, l'éditeur de liens qu'il a lancé tournerait encore, sans borne, et tiendrait le tuyau ouvert
            tuer()
        p.wait()
        fil.join(5)
        if not fil.is_alive():
            p.stderr.close()
    if trop.is_set():
        raise RustRefuse(dire('bavard', DIT >> 20))
    if resource and code == -signal.SIGXCPU:
        raise trop_long('rustc', calcul)
    if code not in (0, 1):                                        # 1 : une erreur, dite ; autre chose : rustc est tombé
        raise Douteux(dire('rustc_tombe', code if code < 0 else hex(code)), RustRefuse(dire('rustc_tombe_deux_fois', memoire >> 20)), 'pile' if code in (0xC00000FD, -11) else '')      # la pile de rustc a débordé : la mémoire de la machine n'y est pour rien
    return code, b''.join(dit)


def trop_long(qui, calcul):
    return Douteux(dire('trop_long', calcul, qui), RustRefuse(dire('trop_long_refuse', calcul, qui)), 'temps')


# Une bibliothèque ne se lit pas, faute de mémoire par exemple : rustc le montre dans la source, et y trouve ensuite d'autres erreurs qui n'y sont pas
CHARGEMENT = {'E0460', 'E0461', 'E0462', 'E0463', 'E0514', 'E0519', 'E0786'}


def montree(fautes):
    """L'une de ces erreurs est-elle montrée à un endroit de la source ? Alors aucune machine ne l'accepterait. Les autres n'ont pas de lieu : un fichier que rustc ne peut pas écrire, l'éditeur
    de liens… Leur texte ne dit pas à qui est la faute : la source peut y faire écrire ce qu'elle veut."""
    return any(m.get('spans') for m in fautes) and not any((m.get('code') or {}).get('code') in CHARGEMENT for m in fautes)


def lancer_rustc(d, texte, options, natif, bibliotheques, optimiser, bootstrap=False, edition='2021', juge=False):
    """-> (réussi ?, [messages JSON]). Lève RustRefuse si rustc a lu, ou voulu lire, autre chose que la source et les bibliothèques données : pas un mot de ce qu'il en dit n'est alors rendu."""
    with open(os.path.join(d, NOM), 'w', encoding='utf-8', newline='\n') as f:
        f.write(texte)
    ext = [x for n, c in bibliotheques.items() for x in ('--extern', '%s=%s' % (n, c))]
    dirs = sorted({os.path.dirname(c) for c in bibliotheques.values()})
    temps, memoire = MARGE if juge else (1, 1)
    lire = None if natif else enclos()

    def rustc(options, bootstrap):
        for x in LUS, LIENS:
            if os.path.exists(os.path.join(d, x)):                # d'un tour d'avant : ce ne serait plus vrai
                os.remove(os.path.join(d, x))
        env = milieu(bootstrap, natif)
        if not natif:
            env.update(TMP=d, TEMP=d, TMPDIR=d)
        code, dit = lancer_borne([outils()[0], NOM, '--edition', edition, *communs(natif), '-C', 'opt-level=%s' % optimiser, '--crate-name', 'programme', '--error-format=json',
                                  *ext, *(x for c in dirs for x in ('-L', c)), *options], d, env, temps * secondes(len(texte.encode('utf-8'))), memoire * MEMOIRE, **({'lire': [*lire, *dirs]} if lire else {}))
        messages = []
        for l in dit.decode('utf-8', 'replace').split('\n'):        # pas splitlines : il coupe aussi à U+2028 ou U+0085, que la source peut faire dire à rustc au milieu d'un message
            try:
                messages.append(json.loads(l) if l.startswith('{') else {'level': 'error', 'message': l.strip(), 'spans': [], 'code': None, 'rendered': l})
            except ValueError:                                    # une ligne coupée
                pass
        return code == 0, [m for m in messages if m['message'] or m.get('spans')]
    bon, messages = rustc([*options, '--emit=dep-info=' + LUS, *([] if natif else ['--print', 'link-args=' + LIENS])], bootstrap)
    if controler_lectures(d, bon, messages, bibliotheques):
        return bon, [sans_chemins(m) for m in messages]
    # rustc s'est arrêté avant d'écrire ce qu'il a lu. Il relit la source seule, sans rien développer : aucun autre fichier n'est ouvert, et ce qu'il en dit là est sûr
    bon, seuls = rustc(['--emit=metadata', '--crate-type', 'lib', '-Zparse-crate-root-only'], True)
    fautes = [] if bon else [m for m in seuls if m['level'].startswith('error')]
    if fautes and not {m['message'] for m in messages if m['level'].startswith('error') and not m['message'].startswith('aborting')} - {m['message'] for m in fautes}:
        return False, seuls                                       # il n'était pas allé plus loin
    return False, fautes + sans_liste(messages, texte, bibliotheques)


def lignes(m):
    return [s['line_start'] for s in m.get('spans', ()) if s.get('is_primary') and s['file_name'] == NOM]


LUS, LIENS = 'programme.d', 'liens.txt'                       # où rustc écrit ce qu'il a lu, et ce qu'il demande à l'éditeur de liens


def lecture_refusee():
    """Une seule phrase, que le fichier existe ou non, et que rustc ait eu ou non le temps d'écrire ce qu'il a lu : la différence dirait déjà quelque chose de la machine."""
    return RustRefuse(dire('lecture'))


def etranger(m, bibliotheques):
    """Ce message montre-t-il un autre endroit que la source, ou que les bibliothèques données et celle de Rust ?"""
    reste = [m]
    while reste:
        x = reste.pop()
        reste += x.get('children') or []
        for s in x.get('spans') or []:
            while s:
                if s['file_name'] not in (NOM, *(n + '.rs' for n in bibliotheques)) and not s['file_name'].startswith(('/rustc/', '<')):
                    return True
                e = s.get('expansion')
                if e and e.get('def_site_span'):
                    reste.append({'spans': [e['def_site_span']]})
                s = e and e.get('span')
    return False


def controler_lectures(d, bon, messages, bibliotheques):
    """rustc a-t-il lu, ou voulu lire, autre chose que la source et les bibliothèques données ? C'est lui qui en écrit la liste, même quand il refuse la source. Lève alors RustRefuse, toujours la même
    phrase : ni ce que le fichier contient, ni même s'il existe. -> False s'il s'est arrêté avant de l'écrire : ses messages peuvent réciter un fichier, et on ne les rend pas tels quels."""
    refus = lecture_refusee()
    try:
        with open(os.path.join(d, LUS), encoding='utf-8') as f:
            t = f.read()
    except FileNotFoundError:
        if bon:
            raise
        return False
    memes = (lambda x: os.path.normpath(x).lower()) if os.name == 'nt' else str
    permis = {NOM} | {memes(c) for c in bibliotheques.values()}
    for l in t.splitlines():
        if l.startswith('# env-dep:'):
            raise RustRefuse(dire('refus', dire('interdit_env')))
        if ':' in l and not l.startswith('#'):
            for x in re.split(r'(?<!\\) ', l.split(': ', 1)[1] if ': ' in l else ''):
                x = x.replace('\\ ', ' ').strip()
                if x and x not in permis and memes(x) not in permis:
                    raise refus
    if any(etranger(m, bibliotheques) or m['message'].startswith(("couldn't read", 'circular modules')) or (m.get('code') or {}).get('code') in ('E0583', 'E0584') for m in messages):
        raise refus
    try:
        with open(os.path.join(d, LIENS), encoding='utf-8') as f:
            if '"-l' in f.read():                                 # une bibliothèque demandée par la source : nous n'en demandons jamais ainsi
                raise refus
    except FileNotFoundError:                                     # il n'y a pas eu de lien à faire
        pass
    return True


# Ce qui arrête rustc au milieu des macros, avant qu'il écrive ce qu'il a lu : {début de sa phrase : ce qu'il ajoute à côté}. compile_error! sait imiter la phrase, pas ce qui est à côté
FATALES = {'no rules expected': 'no rules expected this token', 'unexpected end of macro invocation': 'missing tokens in macro arguments', '`limit` must be a non-negative integer': 'not a valid integer',
           'recursion limit reached while expanding': 'consider increasing the recursion limit'}


def sans_liste(messages, texte, bibliotheques):
    """Les messages d'un rustc arrêté avant d'écrire ce qu'il a lu. La source a pu lui faire réciter un fichier dans n'importe quelle phrase, même montrée à une ligne d'elle : on ne garde que l'endroit et
    le début de la phrase, choisi dans FATALES, et la ligne est reprise de la source. Restent telles quelles les pannes de la machine, qui n'ont pas de lieu."""
    gardes = [m for m in messages if m['level'].startswith('error') and not m['message'].startswith('aborting') and (not m.get('spans') or (m.get('code') or {}).get('code') in CHARGEMENT)
              and not etranger(m, bibliotheques)]
    lues = texte.split('\n')
    for m in messages:
        autour = [s.get('label') or '' for s in m.get('spans') or ()] + [c['message'] for c in m.get('children') or ()]
        dit = next((x for x, y in FATALES.items() if m['message'].startswith(x) and any(a.startswith(y) for a in autour)), None)
        s = next((s for s in m.get('spans') or () if s.get('is_primary') and s['file_name'] == NOM and 0 < s['line_start'] <= len(lues)), None)
        if dit and s:
            n, c = s['line_start'], s.get('column_start', 1)
            gardes.append({'level': 'error', 'code': None, 'message': dit, 'spans': [{'file_name': NOM, 'line_start': n, 'column_start': c, 'is_primary': True}],
                           'rendered': 'error: %s\n --> %s:%d:%d\n  |\n%d | %s\n%s^' % (dit, NOM, n, c, n, lues[n - 1], ' ' * (len(str(n)) + 2 + c))})
    if not gardes and any(m.get('spans') for m in messages):
        raise lecture_refusee()
    return gardes


def sans_chemins(m):
    """L'éditeur de liens cite toute sa ligne de commande, et avec elle les dossiers de la machine : il n'en reste que ce qu'il reproche."""
    if m.get('spans') or not m['message'].startswith('linking with'):
        return m
    dits = re.findall(r'(?m)\b(?:rust-lld|wasm-ld): error: (.*)$', m.get('rendered') or '')
    dit = "l'éditeur de liens échoue" + ' : '.join(['', ' ; '.join(re.sub(r'\S*[\\/]', '', x.replace(RUST, '')) for x in dits[:5])] if dits else '')
    return dict(m, message=dit, rendered=dit, children=[])


def memoire_du_conteneur(racine='/sys/fs/cgroup', ou='/proc/self/cgroup'):
    """Octets que laisse encore prendre le conteneur, ou le groupe de programmes où Linux nous a rangés ; None s'il n'a pas de borne. /proc/meminfo ne le dit pas : il montre la machine entière.
    Les groupes s'emboîtent, le plus serré compte. Le cache des fichiers, que Linux reprend dès qu'il en manque, n'est pas compté comme pris."""
    libres = []
    try:
        with open(ou, encoding='utf-8') as f:
            places = [l.rstrip('\n').split(':', 2) for l in f]
    except (OSError, ValueError):
        return None
    for _, sortes, chemin in places:
        if sortes and 'memory' not in sortes.split(','):
            continue
        base, borne, pris = (racine + '/memory', 'memory.limit_in_bytes', 'memory.usage_in_bytes') if sortes else (racine, 'memory.max', 'memory.current')      # cgroup v1, ou v2
        while True:
            try:
                dit = {}
                for x in borne, pris, 'memory.stat':
                    with open('%s%s/%s' % (base, chemin.rstrip('/'), x), encoding='ascii') as f:
                        dit[x] = f.read()
                cache = dict(l.split() for l in dit['memory.stat'].splitlines())
                libres.append(int(dit[borne]) - int(dit[pris]) + sum(int(cache.get('total_' + x, cache.get(x, 0))) for x in ('active_file', 'inactive_file')))
            except (OSError, ValueError):                         # pas de borne à cet étage (« max ») ; ou un chemin de la machine, que l'on ne voit pas de l'intérieur du conteneur
                pass
            if not chemin.strip('/'):
                break
            chemin = chemin.rpartition('/')[0]
    return max(0, min(libres)) if libres else None


def memoire_libre():
    """Octets que la machine, et le conteneur s'il y en a un, peuvent encore donner à un programme, ou None si elle ne le dit pas."""
    if os.name == 'nt':
        t = (ctypes.c_uint64 * 8)(64)                             # MEMORYSTATUSEX, dont la longueur vient en tête ; [4] : ce qui peut encore être engagé
        return t[4] if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(t)) else None
    try:
        with open('/proc/meminfo', encoding='ascii') as f:
            t = dict(l.split(':') for l in f)
        machine, conteneur = sum(int(t[x].split()[0]) << 10 for x in ('MemAvailable', 'SwapFree')), memoire_du_conteneur()
        return machine if conteneur is None else min(machine, conteneur)
    except (OSError, KeyError, ValueError, IndexError):
        return None


def manque(echec, juge):
    """Ce qui manque à la machine pour que cet échec soit mis au compte de la source, ou None. C'est le système qui le dit, jamais rustc."""
    try:
        place = shutil.disk_usage(RUST).free
    except OSError:
        return dire('disque_muet')
    if place < DISQUE:
        return dire('disque_plein', place >> 20, DISQUE >> 20)
    libre, besoin = memoire_libre(), MEMOIRE * (MARGE[1] if juge else 1)
    if echec.sorte not in ('temps', 'pile') and (libre is None or libre < besoin):
        return dire('memoire', '?' if libre is None else libre >> 20, besoin >> 20)


# Ce qui est compilé juste après un échec douteux, par le même chemin et avec les mêmes bibliothèques : s'il tombe aussi, la source n'y est pour rien
TEMOIN = 'pub fn temoin(x: u64) -> u64 { x + 1 }\n#[test]\nfn essai() {}\n'


def trancher(faire, temoin, juge):
    """faire() ; un échec douteux est à la machine (CompilationArretee) s'il lui manque quelque chose ou si le programme témoin tombe aussi. Sinon la source est essayée une seconde fois, pour une
    panne qui passe ; le second échec est à elle : RustRefuse. Rien n'est décidé d'après ce que rustc écrit, dont la source commande chaque mot."""
    for fois in 1, 2:
        try:
            return faire()
        except Douteux as e:
            echec = e
        raison = manque(echec, juge)
        if not raison and fois == 1:
            try:
                temoin()
            except (RustRefuse, RustAbsent):
                raison = dire('temoin')
        if raison:
            raise CompilationArretee('%s ; %s' % (echec.raison, raison)) from None
        if echec.sorte == 'temps':                                # du temps de processeur : recommencer n'y changerait rien
            raise (echec.refus if juge else TropLongue(echec.raison)) from None
    raise echec.refus from None


# rustc descend dans ce qui est emboîté avec sa pile, et tombe quand elle déborde : pas à la même profondeur sous Windows et sous Linux. Il faut donc une borne à nous, bien avant. Sous Linux, avec sa pile
# de 8 Mo, rien de ce qui est compté ne le fait tomber avant 500 choses emboîtées ou 5 000 à la suite, et 100 passent encore avec 2 Mo. Un vrai programme : 23 et 158 au plus, sur 2 003 fichiers.
EMBOITES, SUITE = 100, 1000
COMPTES = re.compile(r"(?P<ouvre>[(\[{])|(?P<ferme>[)\]}])|(?P<fin>[;,]|=>)|(?P<droite>->|\b(?:return|break|yield)\b)|"
                     r"(?P<neutre>\b(?:move|mut|ref|dyn|const|unsafe|async|if|match|while|loop|in|let|impl|static)\b|::)|(?P<suite>\b(?:as|else)\b|\.(?!\.)|\?)|(?P<mot>[\w'][\w'#]*)|"
                     r"(?P<signe>\.\.[.=]?|&&|[!*&-](?!=))|(?P<barre>\|\|?(?!=))|(?P<angle><<(?!=)|[<>](?!=))|(?P<autre>[^\s:#$@~])")


def trop_emboite(source):
    """-> (où, pourquoi) si la source emboîte trop de choses, sinon None. Emboîtent : parenthèses, crochets, accolades, « Option< », les signes devant une valeur (« !!x », « &&x »), « -> », « return »,
    « |x| ». Se suivent : « a + b + c », « x.f().g() », « as », « else if ». Ce qu'une macro fabriquerait n'est pas vu : rustc borne lui-même leurs tours."""
    pile, dessous, angles, droite, signes, suite, avant, type_, barre = [], 0, 0, 0, 0, 0, '', False, False      # dessous : ce qui est ouvert plus haut ; avant : « val » après une valeur
    for m in COMPTES.finditer(nettoyer(source, '0')):
        sorte, t = m.lastgroup, m[0]
        if avant == '}':                                          # la fin d'une instruction, sauf si la suite s'y accroche
            avant = 'val'
            if t not in ('else', '.', '?'):
                angles, droite, signes, suite, avant = 0, 0, 0, 0, ''
        if sorte == 'ouvre':
            suite += avant == 'val' and t != '{'                  # un appel, un indice
            pile.append((t, dessous, angles, droite, suite))
            dessous, angles, droite, signes, suite, avant, barre = dessous + angles + droite + signes + 1, 0, 0, 0, 0, '', False
        elif sorte == 'ferme':
            _, dessous, angles, droite, suite = pile.pop() if pile else ('', 0, 0, 0, 0)
            signes, avant = 0, '}' if t == '}' and (not pile or pile[-1][0] == '{') else 'val'
        elif sorte == 'fin':
            angles, droite, signes, suite, avant, barre = 0 if t == ';' else angles, 0, 0, 0, '', False
        elif sorte == 'signe':
            signes, suite, avant = signes + (2 if t == '&&' else 1), suite + (avant == 'val'), ''
        elif sorte == 'barre' and (barre or avant != 'val'):      # celles d'une fonction sans nom
            droite, barre, avant = droite + (not barre), not barre and t == '|', ''
        elif sorte == 'angle' and (angles if t == '>' else avant != 'val' or type_):
            angles, signes, avant = angles + (-1 if t == '>' else len(t)), 0, 'val' if t == '>' else ''
        elif sorte == 'mot':
            signes, avant, type_ = 0, 'val', t[0].isupper() and not t.isupper()
        elif sorte == 'droite':
            droite, avant = droite + 1, ''
        elif sorte == 'neutre':
            avant = ''
        else:
            signes, suite, avant = 0, suite + (5 if t == '?' else 1), 'val' if t == '?' else ''      # « x? » se développe en un match
        if dessous + angles + droite + signes > EMBOITES:
            return m.start(), dire('emboite', EMBOITES)
        if suite > SUITE:
            return m.start(), dire('suite', SUITE)
    return None


def permettre(source, propre):
    """« #![forbid(unsafe_code)] » refuserait les lignes ajoutées ; deny refuse pareil dans la source, mais se lève pour elles."""
    morceaux, k, fin, mot = [], 0, 0, 0
    for m in re.finditer(r'\bforbid(?=\s*(\())', propre):
        a = m.start(1)
        if fin <= a:                                              # la parenthèse qui ferme, et le premier unsafe_code : jamais cherchés deux fois au même endroit
            fin = propre.find(')', a) % (len(propre) + 1)
        if mot <= a:
            u = re.compile(r'\bunsafe_code\b').search(propre, a)
            mot = u.start() if u else len(propre) + 1
        if mot < fin:
            morceaux += [source[k:m.start()], 'deny  ']
            k = m.end()
    return ''.join(morceaux) + source[k:]


def compiler(source, bibliotheques=None, essais=False, optimiser=3, controles=None, edition=None, cosmos=False, juge=False):
    """-> Module. Toujours dans le bac : compiler pour la machine même, sans aucune protection, ne se demande pas d'ici (les essais le font, pour comparer : test_noyau_rust.py).
    bibliotheques : {nom: chemin .rlib}, pour la même cible. optimiser : 0 à 3 (3 : comme « rustc -O »). controles : arrêt au débordement d'un entier et
    debug_assert! ; par défaut comme en natif, oui pour les essais (« cargo test »), non pour le reste (« --release »).
    Lève RustRefuse si le programme est refusé, RustAbsent si cette machine ne permet pas d'en juger (Rust manque ; MachineRefusee : pas un PC ; CompilationArretee : elle n'a pas pu ; TropLongue).
    edition : 2021, et 2024 si la source ne se lit qu'ainsi. cosmos : le programme lira une édition du cosmos, à donner à appeler (hote=, voir pont.py).
    juge : pour qui refait le travail d'un autre. Trois fois plus de temps et deux fois plus de mémoire que lui ; les dépasser est alors un refus."""
    controler_machine()
    if sys.version_info < PYTHON:
        raise RustAbsent(dire('python_ancien', *PYTHON, sys.executable, *sys.version_info[:2]))
    if wasmtime is None:
        raise RustAbsent(dire('wasmtime_manque', comment_wasmtime()))
    try:
        module_a_part.OUVRIER.reveiller()                         # 0,3 s au premier appel : pendant que rustc travaille
    except OSError:                                               # Module le redira
        pass
    try:
        source.encode('utf-8')
    except UnicodeEncodeError:                                    # « \ud800 », venu d'un fichier JSON
        raise RustRefuse(dire('utf8')) from None
    propre = nettoyer(source)
    for motif, raison in INTERDITS:
        m = motif(propre) if callable(motif) else re.search(motif, propre)
        if m:
            raise RustRefuse(dire('refus_ligne', propre.count('\n', 0, m.start()) + 1, dire(raison)))
    trop = trop_emboite(source)
    if trop:
        raise RustRefuse(dire('refus_ligne', source.count('\n', 0, trop[0]) + 1, trop[1]))
    source = permettre(source, propre)
    toutes = dict(bibliotheques or {}, **enveloppe(False, optimiser, cosmos))

    def faire(source, propre):
        return construire(source, propre, bibliotheques or {}, toutes, essais, False, optimiser, essais if controles is None else controles, edition, cosmos, juge)
    temoin = TEMOIN + ''.join('extern crate %s as _;\n' % n for n in toutes)
    return trancher(lambda: faire(source, propre), lambda: faire(temoin, temoin), juge)


def effacer(d):
    """Un dossier de travail. Sous Windows, un programme qu'on vient d'arrêter tient encore ses fichiers un instant."""
    for _ in range(40):
        shutil.rmtree(d, ignore_errors=True)
        if not os.path.exists(d):
            return
        time.sleep(0.05)


def construire(source, propre, bibliotheques, toutes, essais, natif, optimiser, controles, edition, cosmos, juge):
    """Une compilation. Lève RustRefuse quand la faute est montrée dans la source, Douteux quand la machine peut l'avoir causée. natif : pour la machine même, sans aucune protection ; aux essais seulement."""
    fs, autres = ({}, {}) if essais else fonctions(propre)
    base, d = source.count('\n') + 1, None
    try:
        os.makedirs(os.path.join(RUST, 'tmp'), exist_ok=True)
        d = tempfile.mkdtemp(prefix='rust_', dir=os.path.join(RUST, 'tmp'))
        sortie = 'programme.dll' if natif else 'programme.wasm'
        for _ in range(5):
            texte, ou = ('', {}) if essais else suite(fs)
            options = ['--emit=link=' + sortie]
            if essais:
                options += ['--test', '-Zallow-features=custom_test_frameworks', '-Zcrate-attr=feature(custom_test_frameworks)', '-Zcrate-attr=test_runner(::enveloppe::essais)']
            else:
                options += ['--crate-type', 'cdylib']
            if controles:
                options += ['-C', 'overflow-checks=on', '-C', 'debug-assertions=on']
            bon, messages = lancer_rustc(d, source + texte, options, natif, toutes, optimiser, essais, edition or '2021', juge)
            fautes = [m for m in messages if m['level'].startswith('error')]
            if bon:
                break
            if edition is None and any('Rust 2024' in m['message'] or (m.get('code') or {}).get('code') == 'E0700' for m in fautes):
                edition = '2024'                                  # ce que « cargo new » écrit aujourd'hui
                continue
            ajoutees = {ou[n - base] for m in fautes for n in lignes(m) if n - base in ou}
            if any(lignes(m) and min(lignes(m)) < base for m in fautes) or not ajoutees:
                if any(n >= base for m in fautes for n in lignes(m)) or not any(lignes(m) for m in fautes):
                    # une accolade oubliée se voit dans nos lignes : l'erreur de la source seule est la bonne
                    seul, m2 = lancer_rustc(d, source, ['--emit=metadata', '--crate-type', 'lib'], natif, bibliotheques, optimiser, edition=edition or '2021', juge=juge)
                    fautes = [m for m in m2 if m['level'].startswith('error')] or fautes
                fautes = [m for m in fautes if m.get('spans') or not m['message'].startswith('aborting')]
                if not cosmos and any((m.get('code') or {}).get('code') in ('E0432', 'E0433') and '`cosmos`' in m['message'] for m in fautes):
                    raise RustRefuse(dire('sans_edition'), fautes)
                refus = RustRefuse('\n'.join((m.get('rendered') or m['message']).rstrip() for m in fautes) or dire('sans_raison'), fautes)
                if montree(fautes):
                    raise refus
                raise Douteux(fautes[0]['message'].splitlines()[0][:300] if fautes else dire('erreur_muette'), refus)
            for n in ajoutees:                                    # un type que l'enveloppe ne sait pas lire ou écrire
                autres[n] = "l'un de ses types ne se lit pas de l'extérieur (%s)" % ', '.join(sorted({t for _, t in fs[n][0]} | {fs[n][1]}))
                del fs[n]
        else:
            raise RustRefuse(dire('sans_fin'), fautes)
        avis = [m for m in messages if m['level'] == 'warning' and lignes(m) and min(lignes(m)) < base]
        if natif:
            but = os.path.join(RUST, 'tmp', 'natif_%s.dll' % os.path.basename(d))
            shutil.copyfile(os.path.join(d, sortie), but)
            return but
        if not fs and not essais:                                 # et rustc n'a rien gardé : le module est vide
            raise RustRefuse(dire('sans_fonction', ' (%s)' % ' ; '.join('« %s » : %s' % x for x in list(autres.items())[:5]) if autres else ''))
        taille = os.path.getsize(os.path.join(d, sortie))
        if taille > MODULE:
            raise RustRefuse(dire('trop_gros', taille >> 20, MODULE >> 20))
        with open(os.path.join(d, sortie), 'rb') as f:
            octets = f.read()
        m = Module(octets, fs, autres, avis, bool(re.search(r'\bunsafe\b', propre)), cosmos, juge)
        if cosmos:
            m.origine = origine(source, edition or '2021', optimiser, bool(controles), bibliotheques)
        return m
    except OSError as e:                                          # disque plein, dossier où l'on ne peut pas écrire, rustc qui ne se lance pas…
        raise Douteux(str(e)) from None
    except MemoryError:
        raise Douteux(dire('python_memoire')) from None
    finally:
        if d:
            effacer(d)


def origine(source, edition, optimiser, controles, bibliotheques):
    """D'où vient un module : la part de la preuve qui est connue dès la compilation (pont.CHAMPS)."""
    dit = outils()[2]
    empreintes = {}
    for nom, chemin in bibliotheques.items():
        with open(chemin, 'rb') as f:
            empreintes[nom] = pont.empreinte(f.read())
    return {'programme': pont.empreinte(source), 'compilation': {'edition_rust': edition, 'optimiser': optimiser, 'controles': controles, 'bibliotheques': empreintes},
            'rustc': re.search('^rustc (.*)$', dit, re.M)[1], 'bibliotheque': dit.split()[-1], 'marque': marque()}


# ---- valeurs

def coder(v, s):
    """Valeur Python -> octets (format en tête d'enveloppe.rs), ajoutés à la liste s."""
    t = type(v)
    if t is bool:
        s.append(b'b\1' if v else b'b\0')
    elif t is int:
        if -2 ** 63 <= v < 2 ** 63:
            s.append(struct.pack('<cq', b'i', v))
        elif -2 ** 127 <= v < 2 ** 128:
            s.append((b'I' if v < 2 ** 127 else b'J') + (v & (2 ** 128 - 1)).to_bytes(16, 'little'))
        else:                                                     # aucun type de Rust ne le prend : l'enveloppe le dit
            n = v.bit_length() // 8 + 1
            s.append(b'G' + struct.pack('<I', n) + v.to_bytes(n, 'little', signed=True))
    elif t is float:
        s.append(struct.pack('<cd', b'f', v))
    elif t is str:
        o = v.encode('utf-8')
        s.append(b's' + struct.pack('<I', len(o)) + o)
    elif v is None:
        s.append(b'n')
    elif t is bytes or t is bytearray:
        s.append(b'O' + struct.pack('<I', len(v)) + v)
    elif t is tuple or t is list:
        n, sortes = struct.pack('<I', len(v)), set(map(type, v))
        if t is list and sortes == {int} and -2 ** 63 <= min(v) and max(v) < 2 ** 63:
            s.append(b'Q' + n + array.array('q', v).tobytes())
        elif t is list and sortes and sortes <= {float, int} and float in sortes:
            s.append(b'D' + n + array.array('d', v).tobytes())
        else:
            s.append((b't' if t is tuple else b'l') + n)
            for x in v:
                coder(x, s)
    elif t is dict:
        s.append(b'm' + struct.pack('<I', len(v)))
        for k, x in v.items():
            coder(k, s)
            coder(x, s)
    elif t is set or t is frozenset:
        s.append(b'u' + struct.pack('<I', len(v)))
        for x in v:
            coder(x, s)
    elif t.__module__ == 'numpy':                                 # sans l'importer : 0,15 s
        if getattr(v, 'ndim', 1) != 1:
            coder(v.tolist(), s)
        elif v.dtype == 'uint8':
            coder(v.tobytes(), s)
        elif v.dtype.kind == 'f':
            s.append(b'D' + struct.pack('<I', len(v)) + v.astype('<f8').tobytes())
        elif v.dtype.kind in 'iu' and v.dtype != 'uint64':
            s.append(b'Q' + struct.pack('<I', len(v)) + v.astype('<i8').tobytes())
        else:
            coder(v.tolist(), s)
    else:
        raise TypeError(dire('argument_inconnu', t.__name__))


class TropGrand(ValueError):
    """Dépliée dans Python, la réponse prendrait plus que la mémoire accordée au programme."""


def prendre(place, octets):
    if place:
        place[0] -= octets
        if place[0] < 0:
            raise TropGrand


def lire(o, k=0, place=None):
    """-> (valeur Python, position suivante). place : [octets que Python peut encore y mettre], comptés avant chaque création à des prix fixes, qui couvrent ce que Python 3.12 prend : le même refus
    sur toute machine."""
    e, k = o[k], k + 1
    if e == 105:                                                  # i
        prendre(place, 32)
        return int.from_bytes(o[k:k + 8], 'little', signed=True), k + 8
    if e == 102:                                                  # f
        prendre(place, 32)
        return struct.unpack_from('<d', o, k)[0], k + 8
    if e == 98:                                                   # b
        return o[k] != 0, k + 1
    if e == 110:                                                  # n
        return None, k
    if e in b'IJ':                                                # J : sans signe
        prendre(place, 48)
        return int.from_bytes(o[k:k + 16], 'little', signed=e == 73), k + 16
    if e in b'ke':
        prendre(place, 72)
        v, k = lire(o, k, place)
        return ('Ok' if e == 107 else 'Err', v), k
    n = int.from_bytes(o[k:k + 4], 'little')
    k += 4
    if e == 115:                                                  # s
        return dechiffrer(o[k:k + n], place), k + n
    if n * (8 if e in b'QD' else 1) > len(o) - k:                 # une valeur prend un octet au moins
        raise ValueError
    if e in b'QD':
        prendre(place, 72 + 40 * n)
        return array.array('q' if e == 81 else 'd', o[k:k + 8 * n]).tolist(), k + 8 * n
    if e == 79:                                                   # O : les entiers jusqu'à 256 sont déjà là
        prendre(place, 72 + 8 * n)
        return list(o[k:k + n]), k + n
    if e == 109:                                                  # m
        prendre(place, 280 + 60 * n)
        v = {}
        for _ in range(n):
            cle, k = lire(o, k, place)
            v[figer(cle)], k = lire(o, k, place)
        return v, k
    if e == 117:                                                  # u
        prendre(place, 280 + n * (104 if n <= 50000 else 56))
        v = set()
        for _ in range(n):
            x, k = lire(o, k, place)
            v.add(figer(x))
        return v, k
    prendre(place, 120 + 9 * n)
    v = []
    for _ in range(n):
        x, k = lire(o, k, place)
        v.append(x)
    return (tuple(v) if e == 116 else v), k


def dechiffrer(o, place, erreurs='strict'):
    """Un texte. Python en garde tous les signes à la largeur du plus grand : un seul emoji, et chacun prend quatre octets."""
    prendre(place, 80 + len(o) * (1 if o.isascii() else 4 if re.search(b'[\xf0-\xff]', o) else 2 if re.search(b'[\xc4-\xff]', o) or erreurs != 'strict' else 1))
    return o.decode('utf-8', erreurs)


def figer(x):
    """Une clé de dictionnaire, ou un élément d'ensemble : ce qui peut changer devient ce qui ne change pas, liste en tuple, ensemble en frozenset, dictionnaire en tuple de couples."""
    if isinstance(x, (list, tuple)):
        return tuple(map(figer, x))
    if isinstance(x, set):
        return frozenset(x)
    return tuple((k, figer(v)) for k, v in x.items()) if isinstance(x, dict) else x


# ---- exécution

class Module:
    """Un programme compilé. fonctions : {nom: (arguments, type rendu)} ; autres : {nom: pourquoi on ne peut pas l'appeler}."""

    def __init__(self, octets, fonctions, autres, avis, brut=False, cosmos=False, juge=False):
        self.octets, self.fonctions, self.autres, self.avis, self.brut, self.cosmos = octets, fonctions, autres, avis, brut, cosmos
        # carburant, NaN remis au propre, horloge, grande pile, un seul fil. Les NaN restent ceux du processeur, comme en natif : les remettre
        # au propre change leur signe (un tri par total_cmp ne rend plus l'ordre de la machine) et coûte un test par opération.
        self.reglages = (False, False, False, True, False)
        try:
            octets = compteur.compter(abaisser.abaisser(octets, brut), pont.ENTREES if cosmos else {})
        except abaisser.Inconnu as e:
            raise RustRefuse(dire('refus', dire(*e.args))) from None
        calcul = module_a_part.CALCUL * (MARGE[0] if juge else 1)
        try:
            bon, r = module_a_part.OUVRIER.demander(bytes(self.reglages) + octets, calcul)
        except ouvrier.Epuise:
            raise trop_long('wasmtime', calcul) from None
        except ouvrier.Tombe:
            raise Douteux(dire('wasmtime_tombe', len(octets) // 1000), RustRefuse(dire('wasmtime_tombe_deux_fois', module_a_part.MEMOIRE >> 20))) from None
        except (ouvrier.Muet, ouvrier.Occupe):
            raise CompilationArretee(dire('wasmtime_muet')) from None
        if not bon:
            dit = r.decode('utf-8', 'replace')[:300]
            raise Douteux('wasmtime : ' + dit, RustRefuse(dire('wasmtime_refuse', dit)))
        try:
            self.moteur = module_a_part.moteur(*self.reglages)
            self.module, self.compte = wasmtime.Module.deserialize(self.moteur, r), octets if cosmos else None
        except wasmtime.WasmtimeError as e:                       # un module que notre ouvrier vient de faire : la mémoire, sans doute
            raise Douteux('wasmtime : ' + str(e)[:300]) from None

    def instance(self, memoire, lancement=None):
        s = wasmtime.Store(self.moteur)
        s.set_limits(memory_size=min(memoire, (4 << 30) - 65536), table_elements=20000, tables=1 + self.cosmos, memories=1, instances=1)
        try:
            i = wasmtime.Instance(s, self.module, []).exports(s)
        except wasmtime.WasmtimeError as e:
            if 'memory' in str(e):
                return s, None
            raise
        i = {x: i[x] for x in i}
        if lancement:
            lancement.brancher(s, i)
        self.budget(s, i, PREPARER)
        return s, i

    @staticmethod
    def budget(s, i, pas):
        i['env_pas'].set_value(s, wasmtime.Val.i64(pas))

    @staticmethod
    def bout(s, i, nom, *args):
        p = i[nom](s, *args) & 0xffffffff
        ou, n = struct.unpack('<QQ', i['memory'].read(s, p, p + 16))
        return bytes(i['memory'].read(s, ou, ou + n)) if n else b''

    def textes(self, s, i, r, place=None):
        """Ce que le programme a affiché. Lève TropGrand comme lire."""
        try:
            i['env_vider'](s)
        except (wasmtime.Trap, wasmtime.WasmtimeError):
            pass                                                  # arrêté au milieu d'un print! : le reste de la ligne est perdu
        r.texte, r.journal = (dechiffrer(self.bout(s, i, 'env_texte', k), place, 'replace') for k in (0, 1))

    def arret(self, s, i, r, e, pas, memoire, lancement=None):
        """Remplit r d'après la trappe e : une ligne, et la ligne de la source."""
        reste = i['env_pas'].value(s)
        r.pas = min(pas, pas - reste)
        self.budget(s, i, 10 ** 9)                                # de quoi lire le message
        try:
            self.textes(s, i, r, [memoire])
        except TropGrand:
            r.texte, r.journal = '', 'texte affiché trop grand pour être rendu : %s' % self.trop_grand(memoire)
        code = getattr(e, 'trap_code', None)
        if reste < 0:
            r.erreur = 'budget de pas épuisé (%d)' % pas
        elif lancement and lancement.arret:
            r.erreur, r.ligne = str(lancement.arret), lancement.ligne
        elif code == wasmtime.TrapCode.STACK_OVERFLOW or code == wasmtime.TrapCode.MEMORY_OUT_OF_BOUNDS:
            r.erreur = 'adresse hors de la mémoire (unsafe), ou récursion trop profonde' if self.brut and code == wasmtime.TrapCode.MEMORY_OUT_OF_BOUNDS else 'récursion trop profonde'
        elif i['env_manque'](s):
            r.erreur = 'mémoire épuisée (budget %d Mo)' % (memoire >> 20)
        else:
            try:
                t = dechiffrer(self.bout(s, i, 'env_panne'), [memoire], 'replace')
            except TropGrand:
                t = '\2panique, dont le message est trop grand : %s' % self.trop_grand(memoire)
            if t.startswith('\2'):
                r.erreur = t[1:]
            elif t.startswith('\3'):
                self.sortie(r, int(t[1:]))
            elif '\1' in t:
                fichier, ligne, _, m = t.split('\1', 3)
                r.erreur, r.ligne = m or 'panique', int(ligne) if fichier.endswith(NOM) else None
            elif code == wasmtime.TrapCode.UNREACHABLE:
                r.erreur = "le programme s'est arrêté lui-même (abort, ou panique dont il a changé le traitement)"
            else:
                r.erreur = 'arrêt : %s' % str(e).strip().split('\n')[-1][:200]

    def sortie(self, r, code):
        """Fin par process::exit(code), ou par un « main » qui rend une erreur."""
        if code == 0 and self.fonctions.get(r.nom, (0, 0))[1] == '()':
            r.octets = b'n'                                       # comme en natif : une fin normale
        else:
            dit = re.findall(r'^Error: .*', r.journal, re.M) if code == 1 else []
            r.erreur = 'le programme se termine avec le code %d%s' % (code, ' : ' + dit[-1][7:] if dit else '' if code else ' avant de rendre sa valeur')

    @staticmethod
    def trop_grand(memoire):
        return 'plus de %d Mo une fois lu par Python (budget)' % (memoire >> 20)

    def calculer(self, s, i, r, nom, args, pas, memoire, lancement=None):
        self.budget(s, i, pas)
        if lancement:
            lancement.ouvert, r.lectures = True, lancement.trace

        def tourner():
            debut = time.perf_counter()
            try:
                i[nom](s, *args)
            except (wasmtime.Trap, wasmtime.WasmtimeError) as e:
                return time.perf_counter() - debut, e
            return time.perf_counter() - debut, None
        r.temps, e = sur_grande_pile(tourner)
        if lancement:
            lancement.ouvert = False
            if lancement.arret and not isinstance(lancement.arret, pont.Refus):       # l'hôte n'a pas pu : ni réponse, ni preuve
                arret, lancement.arret = lancement.arret, None    # avec sa pile d'appels, pour qui répare l'hôte ; mais voir pont.py, garder
                raise arret
        if e is not None:
            self.arret(s, i, r, e, pas, memoire, lancement)
            return False
        reste = i['env_pas'].value(s)
        if reste < 0:                                             # dépassé depuis le dernier tour de boucle
            self.arret(s, i, r, None, pas, memoire)
            return False
        self.budget(s, i, PREPARER)
        r.pas = pas - reste
        return True

    def lancement(self, hote, octets_lus, lectures):
        if self.cosmos != (hote is not None):
            raise ValueError(dire('edition_a_donner'))
        return pont.Lancement(hote, octets_lus, lectures) if self.cosmos else None

    def appeler(self, nom, args=(), pas=10 ** 10, memoire=256 << 20, entree=None, hote=None, octets_lus=pont.OCTETS, lectures=pont.LECTURES):
        """entree : ce que le programme lira sur l'entrée standard (texte ou octets). hote : l'édition du cosmos qu'il peut lire, et ses deux plafonds (pont.py)."""
        lancement, r = self.lancement(hote, octets_lus, lectures), Resultat(nom)
        if nom not in self.fonctions:
            r.erreur = 'pas de fonction « %s » à appeler%s' % (nom, ' : ' + self.autres[nom] if nom in self.autres else ' (il y a : %s)' % ', '.join(self.fonctions))
            return r
        morceaux = []
        for a in args:
            coder(a, morceaux)
        o = b''.join(morceaux)
        entree = entree.encode('utf-8') if isinstance(entree, str) else entree
        self.jouer(r, o, len(args), pas, memoire, entree, lancement)
        if lancement:
            r.preuve = pont.preuve(self, r, o, entree, pas, memoire, lancement)
        return r

    def jouer(self, r, o, nombre, pas, memoire, entree, lancement):
        """Remplit r : un appel dans une instance neuve ; o : les arguments codés."""
        nom = r.nom
        s, i = self.instance(memoire, lancement)
        try:
            if i is None:
                r.erreur = 'mémoire épuisée (budget %d Mo)' % (memoire >> 20)
                return r
            p = i['env_ouvrir'](s, len(o)) & 0xffffffff
            i['memory'].write(s, o, p)
            self.donner(s, i, entree)
            i['env_appel_' + nom.replace('r#', '')](s, nombre)
        except (wasmtime.Trap, wasmtime.WasmtimeError) as e:
            self.arret(s, i, r, e, PREPARER, memoire, lancement)
            r.pas = 0
            return r
        if not self.calculer(s, i, r, 'env_lancer', (), pas, memoire, lancement):
            return r
        try:
            r.octets = self.bout(s, i, 'env_rendre')
        except (wasmtime.Trap, wasmtime.WasmtimeError) as e:
            compte = r.pas
            self.arret(s, i, r, e, PREPARER, memoire, lancement)
            r.pas, r.erreur = compte, r.erreur if lancement and lancement.arret else 'résultat trop grand : ' + r.erreur
            return r
        place = [memoire]
        try:
            self.textes(s, i, r, place)
            r.valeur, k = lire(r.octets, 0, place)
            while k < len(r.octets):                              # les arguments « &mut », tels que le programme les laisse
                v, k = lire(r.octets, k, place)
                r.modifies.append(v)
        except TropGrand:
            r.valeur, r.octets, r.modifies, r.erreur = None, None, [], 'résultat trop grand : ' + self.trop_grand(memoire)
        except (ValueError, IndexError, struct.error, RecursionError, wasmtime.WasmtimeError, wasmtime.Trap):
            r.valeur, r.octets, r.erreur = None, None, 'résultat illisible : le programme a écrit hors de ses données (unsafe)'
        return r

    @staticmethod
    def donner(s, i, entree):
        if entree is not None:
            o = entree.encode('utf-8') if isinstance(entree, str) else bytes(entree)
            i['memory'].write(s, o, i['env_entree'](s, len(o)) & 0xffffffff)

    def essayer(self, pas=10 ** 10, memoire=256 << 20, seulement=None, entree=None, hote=None, octets_lus=pont.OCTETS, lectures=pont.LECTURES):
        """Lance chaque « #[test] » dans une instance neuve. -> [Resultat] ; erreur None = réussi, valeur 'ignoré' s'il porte #[ignore]."""
        self.lancement(hote, octets_lus, lectures)
        s, i = self.instance(memoire)
        if i is None:
            r = Resultat('les essais')
            r.erreur = 'mémoire épuisée (budget %d Mo)' % (memoire >> 20)
            return [r]
        i['main'](s, 0, 0)
        tous, sortie = lire(self.bout(s, i, 'env_sortie'))[0], []
        for k, (nom, ignore, panique, message) in enumerate(tous):
            if seulement and seulement not in nom:
                continue
            r = Resultat(nom)
            r.pas, r.temps = 0, 0.0
            sortie.append(r)
            if ignore:
                r.valeur = 'ignoré'
                continue
            lancement = self.lancement(hote, octets_lus, lectures)
            s, i = self.instance(memoire, lancement)
            i['env_choisir'](s, k)
            self.donner(s, i, entree)
            fini = self.calculer(s, i, r, 'main', (0, 0), pas, memoire, lancement)
            if fini:
                place = [memoire]
                try:
                    self.textes(s, i, r, place)
                    etat, v = lire(self.bout(s, i, 'env_sortie'), 0, place)[0]
                except TropGrand:
                    etat, v, panique = 'Err', 'résultat trop grand : ' + self.trop_grand(memoire), None
                r.erreur = v if etat == 'Err' else 'aucune panique, alors que #[should_panic] en attend une' if panique else None
            elif panique and self.bout(s, i, 'env_panne'):
                if message in r.erreur:
                    r.erreur = r.ligne = None
                else:
                    r.erreur = 'panique « %s », alors que #[should_panic] attend « %s »' % (r.erreur, message)
        return sortie


def rejouer(preuve, source, args, hote, entree=None, bibliotheques=None, pas=10 ** 10, memoire=256 << 20):
    """Refait un lancement d'après sa preuve. -> [] si tout se retrouve, sinon les champs qui diffèrent. La preuve peut venir de n'importe qui : elle ne peut pas demander plus
    que pas et memoire ; une preuve qui ne se lit pas ne se retrouve pas. Lève RustAbsent (dont MachineRefusee et CompilationArretee, mais jamais TropLongue) ou pont.LectureImpossible si rien ne peut en être dit ici."""
    try:
        p, c = preuve['plafonds'], preuve['compilation']
        if not all(type(p[x]) is int and 0 <= p[x] <= y for x, y in (('pas', pas), ('memoire', memoire), ('octets_lus', pont.OCTETS), ('lectures', pont.LECTURES))):
            return ['plafonds : plus que ce qui est accordé ici']
        if c['edition_rust'] not in ('2021', '2024') or type(c['optimiser']) is not int or not 0 <= c['optimiser'] <= 3 or type(c['controles']) is not bool or type(preuve['fonction']) is not str:
            return ['compilation : illisible']
        m = compiler(source, bibliotheques, optimiser=c['optimiser'], controles=c['controles'], edition=c['edition_rust'], cosmos=True, juge=True)
        r = m.appeler(preuve['fonction'], args, p['pas'], p['memoire'], entree, hote, p['octets_lus'], p['lectures'])
    except (KeyError, TypeError) as e:
        return ['preuve illisible : %r' % e]
    except RustRefuse as e:
        return [str(e)]
    return pont.differences(preuve, r.preuve) if r.preuve else [r.erreur]


def principal(args):
    """rust_noyau.py essais f.rs [mot du nom]      ·      rust_noyau.py appeler f.rs fonction '[arguments en JSON]'      ·      rust_noyau.py marque
Rend 0 si tout va bien, 1 si le programme est refusé ou s'arrête, 2 si la demande ne se lit pas, 3 si cette machine ne permet pas d'en juger."""
    if args == ['marque']:
        try:
            print(marque())
        except RustAbsent as e:
            print(e)
            return 3
        return 0
    if len(args) < 2 or args[0] not in ('essais', 'appeler') or args[0] == 'appeler' and len(args) < 3:
        print(principal.__doc__)
        return 2
    try:
        with open(args[1], encoding='utf-8') as f:
            source = f.read()
    except OSError as e:
        print(e)
        return 2
    except UnicodeDecodeError:
        print(dire('utf8'))
        return 1
    donnes, dit = [], ''
    if args[0] == 'appeler' and len(args) > 3:                    # avant de compiler : une faute de frappe se dit tout de suite, et n'est pas la faute du programme
        try:
            donnes = json.loads(args[3])
        except (ValueError, RecursionError) as e:
            donnes, dit = None, ' (%s)' % str(e)[:200]
    if type(donnes) is not list:
        print(dire('arguments', dit))
        return 2
    try:
        m = compiler(source, essais=args[0] == 'essais')
    except (RustRefuse, RustAbsent) as e:
        print(e)
        return 3 if isinstance(e, RustAbsent) else 1
    if args[0] == 'essais':
        rs = m.essayer(seulement=args[2] if len(args) > 2 else None)
        if not rs:                                                # comme « cargo test » : ce n'est pas un échec, mais il faut le dire
            print(dire('aucun_essai_de_ce_nom', args[2]) if len(args) > 2 else dire('aucun_essai'))
    else:
        rs = [m.appeler(args[2], donnes, entree=sys.stdin.read() if 'stdin' in source and not sys.stdin.isatty() else None)]
    for r in rs:
        dit = r.valeur if args[0] == 'appeler' or r.valeur else 'ok'
        print('%s : %s [%.3f s, %d pas]' % (r.nom, '%s%s' % ('ligne %d : ' % r.ligne if r.ligne else '', r.erreur) if r.erreur else dit, r.temps or 0, r.pas or 0))
        for t in (r.texte, r.journal):
            if t:
                print('  | ' + t.rstrip('\n').replace('\n', '\n  | '))
    return 1 if any(r.erreur for r in rs) else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(principal(sys.argv[1:]))

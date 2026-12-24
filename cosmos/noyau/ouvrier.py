# -*- coding: utf-8 -*-
"""Un travail risqué (LLVM, compilation d'un module inconnu) dans un processus à part, jamais dans celui qui nous appelle :
s'il plante, calcule trop longtemps ou prend trop de mémoire, lui seul meurt.

La borne de calcul se compte en temps de processeur de l'ouvrier, pas à l'horloge : sur une machine chargée, le même travail
prend le même temps de processeur mais dix fois plus d'horloge, et un refus ne doit pas dépendre de l'heure. L'horloge ne
sert que de seconde barrière, large ; la franchir n'est pas un verdict sur le travail (Muet), pas plus qu'attendre (Occupe).

Un ouvrier est lancé au premier besoin puis gardé. Une demande = des octets, une réponse = (réussi ?, des octets) ; une
seule à la fois. Aucun fichier, aucun port : deux tuyaux. Côté ouvrier, le script appelle servir(f)."""
import atexit
import ctypes
import faulthandler
import os
import queue
import struct
import subprocess
import sys
import threading
import time


class Occupe(Exception):
    """L'ouvrier travaille pour un autre, et l'attente permise est passée."""


class Muet(Exception):
    """Pas de réponse avant la barrière d'horloge, sans avoir trop calculé : ouvrier tué, travail non jugé."""


class Epuise(Exception):
    """Trop de temps de processeur : ouvrier tué."""


class Tombe(Exception):
    """L'ouvrier est mort en route. dehors : il a été tué par un autre, ou n'a pas pu se lancer ; le travail n'y est pour rien."""
    def __init__(self, code):
        super().__init__('code %s' % code)
        self.dehors = code in (1, -9, -15)                        # une allocation refusée ou un plantage rendent d'autres codes


class Ouvrier:
    def __init__(self, script, calcul, horloge, attente):
        """calcul : secondes de processeur par demande ; horloge : secondes d'horloge par demande ; attente : derrière d'autres."""
        self.script, self.calcul, self.horloge, self.attente = os.path.abspath(script), calcul, horloge, attente
        self.depense = 0.0                                        # processeur pris par la dernière demande
        self.verrou, self.p, self.reponses = threading.Lock(), None, None
        self.morts = 0                                            # pour les essais : combien de fois il est tombé
        atexit.register(self.arreter)

    def lancer(self):
        python, milieu = sys.executable, None
        if os.name == 'nt' and sys._base_executable != python:    # le python.exe d'un venv n'est qu'un lanceur : mesurer et tuer le vrai
            python, milieu = sys._base_executable, dict(os.environ, __PYVENV_LAUNCHER__=python)
        self.p = subprocess.Popen([python, self.script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=milieu,
                                  stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.reponses = queue.Queue()
        threading.Thread(target=self.ecouter, args=(self.p.stdout, self.reponses), daemon=True).start()

    @staticmethod
    def ecouter(tuyau, reponses):
        try:
            while True:
                bon, n = struct.unpack('<BI', lire(tuyau, 5))
                reponses.put((bon, lire(tuyau, n)))
        except (EOFError, OSError, ValueError):
            reponses.put(None)

    def arreter(self):
        if self.p is not None:
            self.p.kill()
            self.p.wait()
            try:
                self.p.stdin.close()
            except OSError:                                       # reste d'une demande jamais lue
                pass
            self.p = None

    def reveiller(self):
        """Le lance s'il ne tourne pas, sans attendre : il sera prêt plus tôt pour la demande qui vient."""
        if self.verrou.acquire(blocking=False):
            try:
                if self.p is None or self.p.poll() is not None:
                    self.arreter()
                    self.lancer()
            finally:
                self.verrou.release()

    def demander(self, octets, calcul=None):
        """-> (1 si réussi, réponse). Lève Occupe, Muet, Epuise ou Tombe ; sauf Occupe, l'ouvrier suivant repart à neuf. calcul : pour cette demande seulement."""
        calcul = self.calcul if calcul is None else calcul
        if not self.verrou.acquire(timeout=self.attente):
            raise Occupe
        try:
            if self.p is None or self.p.poll() is not None:
                self.arreter()
                self.lancer()
            avant, fin = temps_processeur(self.p), time.monotonic() + self.horloge
            try:
                self.p.stdin.write(struct.pack('<I', len(octets)) + octets)
                self.p.stdin.flush()
                r = self.attendre(avant, fin, calcul)
            except OSError:                                       # tuyau fermé : mort avant d'avoir tout lu
                r = None
            self.depense = temps_processeur(self.p) - avant
            if isinstance(r, tuple) and self.depense <= calcul:
                return r
            if isinstance(r, tuple):                              # fini de justesse, mais trop tard : même refus à chaque fois
                r = Epuise()
            elif r is None:
                self.p.wait()
                r = Tombe(self.p.returncode)
            self.morts += 1
            self.arreter()
            raise r
        finally:
            self.verrou.release()

    def attendre(self, avant, fin, calcul):
        """-> la réponse, None si l'ouvrier est mort, ou la borne franchie (Epuise, Muet)."""
        while True:
            try:
                return self.reponses.get(timeout=0.05)
            except queue.Empty:
                if temps_processeur(self.p) - avant > calcul:
                    return Epuise()
                if time.monotonic() > fin:
                    return Muet()


def temps_processeur(p):
    """Secondes de processeur déjà prises par un processus lancé d'ici (programme et système), même mort."""
    if os.name != 'nt':
        try:
            with open('/proc/%d/stat' % p.pid) as f:
                c = f.read().rsplit(')', 1)[1].split()
            return (int(c[11]) + int(c[12])) / os.sysconf('SC_CLK_TCK')
        except (OSError, IndexError):
            return 0.0
    t = [ctypes.c_uint64() for _ in range(4)]                     # naissance, mort, système, programme ; en 100 ns
    if not ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(int(p._handle)), *map(ctypes.byref, t)):
        raise ctypes.WinError()
    return (t[2].value + t[3].value) / 1e7


def lire(tuyau, n):
    morceaux = []
    while n:
        m = tuyau.read(n)
        if not m:
            raise EOFError
        morceaux.append(m)
        n -= len(m)
    return b''.join(morceaux)


def servir(f, memoire=None, horloge=None):
    """Boucle de l'ouvrier, jusqu'à la fermeture du tuyau d'entrée. f(octets) -> octets. memoire : octets que ce processus
    peut engager au plus ; au-delà, l'allocation échoue et il meurt. horloge : secondes par demande ; l'appelant tue l'ouvrier
    à ce moment (ou avant, au temps de processeur), et s'il n'est plus là, l'ouvrier se tue seul 5 s plus tard."""
    entree, sortie = sys.stdin.buffer, sys.stdout.buffer
    if memoire:
        borner_memoire(memoire)
    while True:
        try:
            n, = struct.unpack('<I', lire(entree, 4))
            demande = lire(entree, n)
        except EOFError:
            return
        if horloge:
            faulthandler.dump_traceback_later(horloge + 5, exit=True)
        try:
            bon, r = 1, bytes(f(demande))
        except Exception as e:
            bon, r = 0, ('%s : %s' % (type(e).__name__, str(e)[:300])).encode('utf-8')
        faulthandler.cancel_dump_traceback_later()
        sortie.write(struct.pack('<BI', bon, len(r)) + r)
        sortie.flush()


def borner_memoire(octets):
    """Plafonne la mémoire engagée par CE processus. Lève OSError si le système refuse : un ouvrier sans plafond ne sert pas."""
    if os.name != 'nt':
        import resource
        if sys.platform == 'linux':                               # ce qui est engagé, comme sous Windows. Les adresses n'en disent rien : chaque fil en réserve 64 Mo sans s'en servir,
            resource.setrlimit(resource.RLIMIT_DATA, (octets, octets))      # et l'ouvrier tombait selon le nombre de cœurs. Elles restent bornées au double : la barrière d'un noyau
            octets *= 2                                           # Linux d'avant 4.7, qui ne compte pas tout ce qui est engagé
        resource.setrlimit(resource.RLIMIT_AS, (octets, octets))
        return

    class Base(ctypes.Structure):                                 # JOBOBJECT_BASIC_LIMIT_INFORMATION
        _fields_ = [('duree', ctypes.c_int64), ('duree_tous', ctypes.c_int64), ('drapeaux', ctypes.c_uint32), ('min', ctypes.c_size_t),
                    ('max', ctypes.c_size_t), ('actifs', ctypes.c_uint32), ('affinite', ctypes.c_size_t), ('priorite', ctypes.c_uint32), ('ordre', ctypes.c_uint32)]

    class Limites(ctypes.Structure):                              # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [('base', Base), ('compteurs', ctypes.c_uint64 * 6), ('processus', ctypes.c_size_t), ('travail', ctypes.c_size_t),
                    ('pic_processus', ctypes.c_size_t), ('pic_travail', ctypes.c_size_t)]
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    groupe, l = k.CreateJobObjectW(None, None), Limites()
    l.base.drapeaux, l.base.actifs, l.processus = 0x100 | 0x8, 1, octets      # mémoire du processus ; un seul processus
    if not (groupe and k.SetInformationJobObject(groupe, 9, ctypes.byref(l), ctypes.sizeof(l)) and k.AssignProcessToJobObject(groupe, k.GetCurrentProcess())):
        raise ctypes.WinError(ctypes.get_last_error())

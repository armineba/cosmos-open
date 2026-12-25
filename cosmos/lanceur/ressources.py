# -*- coding: utf-8 -*-
"""Combien d'agents cet ordinateur peut faire travailler en même temps, maintenant.

  juste(v)              ce réglage a-t-il une des trois formes permises ?
  Machine().mesurer()   ce que l'ordinateur a, et ce qui est libre à l'instant
  Machine().permis(…)   (combien d'agents, ce qui limite) : relu avant chaque tâche, et toutes les RELIRE secondes
  nvidia(), carte(…)    la carte graphique, si le système a déjà son programme : pour la montrer, jamais pour décider

Trois réglages, rangés dans « reglages.puissance » :
  {'mode': 'un'}                      un agent à la fois
  {'mode': 'part', 'part': 0.8}       jusqu'à cette part de la mémoire et des cœurs, de 0.1 à 1.0, et jamais plus que ce qui est libre
  {'mode': 'adaptatif'}               ce qui est libre, en laissant un dixième de la mémoire et du processeur aux autres usages

Rien d'ici ne coupe un agent : la place manque, le suivant ne part pas ; elle revient, il part. Personne ne travaille : il en part toujours un, même sur un petit ordinateur, même occupé.
On ne sait pas mesurer cette machine : un agent à la fois, et on le dit.
"""
import ctypes
import os
import re
import subprocess
import sys
import threading
import time

import agents

MODES = ('un', 'part', 'adaptatif')
RESERVE = 0.10                                                 # la part laissée aux autres usages, en « adaptatif »
RELIRE = 15                                                    # secondes entre deux regards, au plus, quand rien ne bouge
JEUNE = 120                                                    # secondes : un agent plus jeune n'a pas encore pris sa mémoire : elle est toujours dans ce qui est libre, et ne se compte pas en plus
ECHANTILLON, PERIME = 0.5, 30                                  # secondes : la durée la plus courte où le travail du processeur se mesure ; au-delà, la mesure d'avant ne dit plus rien de maintenant
GO = 2 ** 30
# Ce que prend un agent, ses programmes compris : (Go de mémoire, cœurs). Mesuré le 25/12/2026 sur un PC de 16 cœurs et 32 Go, sous Windows :
#   - un Claude Code ouvert : de 0,02 à 0,4 Go de mémoire à lui, et presque pas de processeur : il réfléchit chez son éditeur ;
#   - « wiki.py » (taches, trouver, verifier) : 0,04 Go, et un cœur entier pendant 0,6 seconde ; « nouveaute.py » sans rien chercher : 0,03 Go.
# Pas mesurés, donc estimés : « nouveaute.py » avec ses réponses en main, 0,2 Go ; Codex, comme Claude Code. Cela fait 0,65 Go ; 1 Go laisse de la marge. Un cœur : l'agent lance un programme à la fois.
# La commande d'une personne (« autre ») peut être n'importe quoi : le double.
COUTS = {'claude': (1.0, 1), 'codex': (1.0, 1), 'autre': (2.0, 1)}
# Ce qu'un agent installé a déjà pris, en Go, au plus : la mesure ci-dessus, pas ce qu'on lui compte. Le reste, il le prendra peut-être encore : ce n'est offert à personne. Codex : pas mesuré, comme Claude Code.
# La commande d'une personne : rien de mesuré, donc rien. Des cœurs, un agent ne prend presque rien en moyenne : rien non plus.
PRIS = {'claude': 0.4, 'codex': 0.4}
CGROUP = '/sys/fs/cgroup/'                                     # Linux : ce qu'un conteneur a le droit de prendre
NVIDIA = '/usr/bin/nvidia-smi'                                 # ailleurs que sous Windows
CARTE_DUREE, CARTE_OCTETS = 2, 4096                            # ce qu'on laisse à ce programme pour répondre : secondes, octets. Sa réponse tient en une ligne
# Les seules variables qu'il reçoit : de quoi démarrer. Une liste de ce qui est permis, pas de ce qui est interdit : une clé peut porter n'importe quel nom.
CARTE_VARIABLES = {'SYSTEMROOT', 'SYSTEMDRIVE', 'WINDIR', 'COMSPEC', 'PATHEXT', 'PROGRAMDATA', 'PROGRAMFILES', 'PROGRAMW6432', 'TEMP', 'TMP', 'TMPDIR', 'LANG', 'LC_ALL', 'NODEFAULTCURRENTDIRECTORYINEXEPATH'}
PLAFOND = 20                                                   # agents au plus, même sur une machine énorme : autant qu'un essaim (wiki.py, ESSAIM_AGENTS). Tous attendent leur tour devant les mêmes sites, un à la fois : au-delà, ils font surtout la queue


def juste(v):
    """Exactement une des trois formes, et rien de plus : ce réglage vient de la page, ou d'un fichier que n'importe quoi a pu retoucher."""
    if not isinstance(v, dict) or v.get('mode') not in MODES:
        return False
    if v['mode'] != 'part':
        return set(v) == {'mode'}
    return set(v) == {'mode', 'part'} and type(v['part']) in (int, float) and 0.1 <= v['part'] <= 1      # ni vrai, ni « pas un nombre » : les deux se compareraient


def un_seul(agent):
    """Pourquoi cet agent-là reste seul, quel que soit le réglage, ou None. Un modèle local : c'est son serveur qui décide de la carte graphique, pas nous ; un second agent attendrait
    son tour, ou la ferait déborder. La commande d'une personne : on ne sait pas si deux peuvent vivre côte à côte ; « "plusieurs": true » dans son fichier le dit.
    Il ne vaut que pour ce qui ne coûte rien (« "payant": false ») : elle se compte en minutes, et chaque agent les prend toutes. À huit, la personne paierait huit fois ce qu'elle a accepté."""
    famille, sur = agent.get('famille'), agent.get('plusieurs') is True and agent.get('payant') is False
    return 'modele_local' if famille == 'local' else 'agent' if famille == 'autre' and not sur else None


# ================================================================ ce que dit le système
class _Memoire(ctypes.Structure):                              # MEMORYSTATUSEX
    _fields_ = [('taille', ctypes.c_uint32), ('charge', ctypes.c_uint32)] + [(x, ctypes.c_uint64) for x in ('total', 'libre', 'promis', 'promettable', 'adresses', 'adresses_libres', 'etendu')]


def _windows():
    """(mémoire, libre), en octets. Windows refuse d'ouvrir un programme quand il ne peut plus promettre de mémoire, même s'il en reste : le plus petit des deux compte."""
    m = _Memoire(taille=ctypes.sizeof(_Memoire))
    if not ctypes.WinDLL('kernel32').GlobalMemoryStatusEx(ctypes.byref(m)):
        raise OSError('GlobalMemoryStatusEx')
    return m.total, min(m.libre, m.promettable)


def _temps_windows():
    """(temps où rien ne tournait, temps en tout), tous cœurs ensemble. Le temps « noyau » compte déjà celui où rien ne tournait."""
    rien, noyau, programmes = (ctypes.c_uint64() for _ in range(3))
    if not ctypes.WinDLL('kernel32').GetSystemTimes(*map(ctypes.byref, (rien, noyau, programmes))):
        raise OSError('GetSystemTimes')
    return rien.value, noyau.value + programmes.value


def _lire(chemin):
    with open(chemin, encoding='ascii', errors='replace') as f:
        return f.read(1 << 16)


def _linux(lire=_lire):
    """« MemAvailable » : ce qu'un programme neuf peut prendre sans que rien ne soit repoussé sur le disque. Un noyau trop vieux ne le dit pas : on ne devine pas."""
    v = {m[1]: int(m[2]) * 1024 for m in re.finditer(r'(?m)^(\w+):\s+(\d+) kB$', lire('/proc/meminfo'))}
    limite, reste = _conteneur(lire)
    return min(v['MemTotal'], limite), min(v['MemAvailable'], reste)


def _nombre(lire, fichier, avant=''):
    """Le nombre que dit ce fichier, seul ou après un mot ; None s'il n'en dit pas : absent, fermé, ou « max », qui veut dire sans limite."""
    try:
        return int(re.search(r'(?m)^%s(-?\d+)\b' % avant, lire(CGROUP + fichier))[1])
    except Exception:                                          # rien de ce que répond ce dossier ne doit faire perdre la mesure de la machine
        return None


def _conteneur(lire=_lire):
    """(mémoire permise, ce qu'il en reste) en octets ; sans fin si rien ne limite. /proc montre la machine entière, même dans un conteneur qui n'en a qu'un morceau. Version 2, puis 1.
    Ce que le système garde là de fichiers relus se rend à qui en demande, comme dans « MemAvailable »."""
    for d, limite, pris, relus in (('', 'memory.max', 'memory.current', 'inactive_file '), ('memory/', 'memory.limit_in_bytes', 'memory.usage_in_bytes', 'total_inactive_file ')):
        n = _nombre(lire, d + limite)
        if n and n > 0:
            la = (_nombre(lire, d + pris) or 0) - (_nombre(lire, d + 'memory.stat', relus) or 0)
            return n, max(0, n - max(0, la))
    return float('inf'), float('inf')


def _coeurs_conteneur(lire=_lire):
    """Les cœurs permis au conteneur ; sans fin si rien ne limite. « cpu.max » dit « temps permis, sur ce temps » : 150000 100000, un cœur et demi. Version 2, puis 1."""
    for temps, sur in ((_nombre(lire, 'cpu.max'), _nombre(lire, 'cpu.max', r'-?\d+ +')), (_nombre(lire, 'cpu/cpu.cfs_quota_us'), _nombre(lire, 'cpu/cpu.cfs_period_us'))):
        if temps and sur and temps > 0 and sur > 0:
            return temps / sur
    return float('inf')


def _temps_linux(lire=_lire):
    v = [int(x) for x in re.match(r'cpu +([\d ]+)', lire('/proc/stat'))[1].split()][:8]      # au-delà : du temps d'invités, déjà compté
    return v[3] + v[4], sum(v)                                 # rien à faire, ou le disque à attendre


def _mac(dit=None):
    """« vm_stat » compte en pages. Ce qui est « inactif » ou « purgeable » se rend à qui en demande."""
    t = dit if dit is not None else subprocess.run(['/usr/bin/vm_stat'], stdin=subprocess.DEVNULL, capture_output=True, timeout=5).stdout.decode('ascii', 'replace')
    page = int(re.search(r'page size of (\d+) bytes', t)[1])
    v = {m[1]: int(m[2]) for m in re.finditer(r'(?m)^Pages ([a-z ]+):\s+(\d+)\.', t)}
    return os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE'), page * (v['free'] + v['inactive'] + v.get('speculative', 0) + v.get('purgeable', 0))


def coeurs(lire=_lire):
    """Ceux que ce programme a le droit d'utiliser. Un morceau de cœur ne fait pas un cœur ; il en reste toujours un."""
    if not hasattr(os, 'sched_getaffinity'):                   # Windows, macOS
        return os.cpu_count()
    return max(1, int(min(len(os.sched_getaffinity(0)), _coeurs_conteneur(lire))))


class Machine:
    """Les mesures d'un ordinateur. Une seule par lanceur : le travail du processeur se mesure entre deux regards."""

    def __init__(self, systeme=None):
        self.systeme, self.verrou, self.avant, self.part = systeme or sys.platform, threading.Lock(), None, None
        self.vide = None                                       # la mémoire libre la dernière fois qu'aucun agent de la session ne travaillait

    def _temps(self):
        return _temps_windows() if self.systeme == 'win32' else _temps_linux()

    def oisif(self):
        """La part du processeur qui ne fait rien, de 0 à 1."""
        if self.systeme == 'darwin':                           # macOS ne le donne pas sans outil : la file des programmes en route en dit presque autant
            return max(0.0, 1 - os.getloadavg()[0] / coeurs())
        with self.verrou:
            if self.avant is None or time.monotonic() - self.avant[0] > PERIME:
                self.avant, self.part = (time.monotonic(), *self._temps()), None
            if self.part is None:
                time.sleep(ECHANTILLON)
            if self.part is None or time.monotonic() - self.avant[0] >= ECHANTILLON:
                quand, (rien, tout) = time.monotonic(), self._temps()
                if tout > self.avant[2]:
                    self.part = min(1.0, max(0.0, (rien - self.avant[1]) / (tout - self.avant[2])))
                    self.avant = quand, rien, tout
            return self.part

    def mesurer(self):
        """{coeurs, memoire, libre (octets), oisif (0 à 1)}, ou None : ce système ne se laisse pas mesurer. Jamais d'erreur, quoi qu'il réponde : elle arrêterait la session, et les agents au
        travail avec elle."""
        try:
            total, libre = {'win32': _windows, 'darwin': _mac}.get(self.systeme, _linux)()
            n = coeurs()
            oisif = min(1.0, self.oisif() * max(n, os.cpu_count()) / n)      # la part libre de la machine entière, ramenée à nos cœurs : 32 libres sur 64, c'est bien assez pour les 2 d'un conteneur
            return {'coeurs': n, 'memoire': total, 'libre': min(libre, total), 'oisif': oisif} if 0 < total < 2 ** 60 and libre >= 0 else None      # 2 ** 60 : au-delà, ce n'est pas une mémoire, et le calcul déborderait
        except Exception:
            return None

    def permis(self, reglage, ages=(), agent=None):
        """(combien d'agents peuvent travailler maintenant, ce qui limite). ages : depuis combien de secondes travaille chacun de ceux qui sont là."""
        agent = agent or {}
        m = None if reglage['mode'] == 'un' or un_seul(agent) else self.mesurer()
        if not ages:
            self.vide = m and m['libre']
        return combien(reglage, m, ages, agent, self.vide)


def combien(reglage, m, ages=(), agent=None, vide=None):
    """Le calcul, sans rien mesurer. Ce qui limite : 'reglage', 'memoire', 'coeurs', 'plafond', 'modele_local', 'agent' ou 'mesure'. Jamais moins d'un : l'attente ne vaut que pour le deuxième et les suivants.
    vide : la mémoire libre quand personne ne travaillait, ou None. Le nombre ne monte pas parce que le temps passe : un agent installé ne rend que ce qu'il a déjà pris (PRIS), et jamais au-delà de « vide »,
    sauf s'il y a maintenant plus de libre que ça, parce qu'un autre programme en a rendu."""
    agent = agent or {}
    if reglage['mode'] == 'un':
        return 1, 'reglage'
    if un_seul(agent) or not m:
        return 1, un_seul(agent) or 'mesure'
    go, coeur = COUTS.get(agent.get('cle'), COUTS['autre'] if agent.get('famille') == 'autre' else COUTS['claude'])
    voulu, garde = (reglage['part'], 0) if reglage['mode'] == 'part' else (1 - RESERVE, RESERVE)
    n = lambda x: max(0, int(x + 1e-9))                        # 0.29 × 100 fait 28,999… pour un ordinateur
    libre = m['libre']
    libre = min(libre + PRIS.get(agent.get('cle'), 0) * GO * sum(a >= JEUNE for a in ages), max(libre, vide or 0))
    dit = lambda quoi: 'reglage' if reglage['mode'] == 'part' and voulu < 1 else quoi      # la personne a choisi moins que la machine : c'est elle qui limite
    bornes = [(max(1, n(voulu * m['memoire'] / GO / go)), dit('memoire')), (max(1, n(voulu * m['coeurs'] / coeur)), dit('coeurs')),      # la plus petite part laisse quand même travailler un agent
              (n((libre - garde * m['memoire']) / GO / go), 'memoire'), (n((m['oisif'] - garde) * m['coeurs'] / coeur), 'coeurs'), (PLAFOND, 'plafond')]
    nombre, quoi = min(bornes, key=lambda b: b[0])
    return max(1, nombre), quoi


def nvidia():
    """[le « nvidia-smi » du système], ou []. Jamais celui du chemin de la personne : il part à l'ouverture, sans un clic, et un dossier du chemin peut être ouvert à tous. COSMOS_LOCAUX posée
    (un essai) : rien de cette machine, comme dans agents.completer."""
    if 'COSMOS_LOCAUX' in os.environ:
        return []
    c = agents.du_systeme('nvidia-smi.exe') if sys.platform == 'win32' else NVIDIA
    return [c] if os.path.isfile(c) else []


def demander_la_carte(commande, dossier):
    """De quoi lancer ce programme : peu de temps, peu d'octets, aucune clé."""
    return agents.demander(commande, dossier, CARTE_DUREE, {k: v for k, v in os.environ.items() if k.upper() in CARTE_VARIABLES}, au_plus=CARTE_OCTETS)


def carte(programmes, demander):
    """{nom, memoire, libre} (Go) de la carte graphique, ou None. programmes : ce que rend nvidia() ; demander : de quoi en lancer un. Un agent en ligne ne s'en sert pas : elle ne compte dans aucun calcul."""
    for c in programmes[:1]:
        _, texte = demander([c, '--query-gpu=name,memory.total,memory.free', '--format=csv,noheader,nounits'])
        m = re.match(r'\s*([^,\r\n]{1,60}), *(\d{1,8}), *(\d{1,8})\s*(?:\n|$)', texte)
        if m:
            return {'nom': m[1].strip(), 'memoire': round(int(m[2]) / 1024, 1), 'libre': round(int(m[3]) / 1024, 1)}

# -*- coding: utf-8 -*-
"""Garde du réseau des essais Python : rien ne sort de cette machine. conftest.py le pose avant tout essai.

Le fichier s'appelle sitecustomize.py parce que c'est le seul nom que Python charge de lui-même au démarrage, sans rien
installer : il suffit que ce dossier soit dans PYTHONPATH, et les programmes Python lancés par un essai sont gardés aussi.

- Une connexion ou un envoi vers autre chose que cette machine (127.0.0.0/8, ::1, localhost) est refusé, sans sortir.
- Une recherche de nom autre que localhost est refusée aussi : elle partirait vers un serveur de noms. Le nom que porte
  l'ordinateur est refusé comme les autres.
- Une connexion vers cette machine passe, sauf vers un port qui n'est pas aux essais : une machine a souvent un mandataire local
  (« proxy » : 127.0.0.1:8080, par exemple) qui porte dehors tout ce qu'on lui demande. Sont fermés les ports où un autre
  programme écoutait déjà au départ de pytest, et ceux que nomment les réglages de mandataire. conftest.py en fait la liste et
  l'écrit dans le fichier GARDE_RESEAU_PORTS, que les programmes lancés lisent. Peu importe donc où un programme a trouvé
  l'adresse du mandataire. Un port ouvert depuis par un essai est à lui : il le dit en se mettant à l'écoute, si personne n'y
  écoute déjà à une autre adresse ; en UDP, il ne lui est rendu que pour l'UDP.
- urllib ne lit plus les réglages de mandataire de la machine (Windows, macOS) ni le relais du garde (voir conftest.py) : le code
  essayé se conduit partout comme sur une machine sans mandataire. Celui qu'un essai pose lui-même dans HTTPS_PROXY sert.
- Chaque refus est compté dans TENTATIVES. Un programme lancé par un essai l'écrit dans le fichier GARDE_RESEAU_JOURNAL, que
  conftest.py lit. Si RESEAU_JOURNAL est donnée, tout programme y écrit aussi une ligne par refus.

Deux étages. Les fonctions de « socket » et d'asyncio sont remplacées par des versions qui regardent l'adresse d'abord. Dessous,
une oreille sur les événements de Python (sys.addaudithook) refuse ce qui les contourne : le module « _socket » employé
directement, une fonction gardée de côté avant la pose, sendmsg, la recherche d'un nom à partir d'une adresse.

Un autre sitecustomize.py présent plus loin dans le chemin de Python est lancé avant la pose : les deux servent. S'il est
DEVANT ce dossier, Python ne charge que lui : c'est le cas des essais des moissons, dont le garde (reseau_ferme.py) refuse
sans compter.

Ce que ce garde ne voit pas :
- une bibliothèque compilée qui ouvre ses propres connexions (DuckDB, pyarrow…), ou ctypes ;
- un Python lancé avec -I, -E ou -S, ou sans le PYTHONPATH de l'essai ;
- les autres programmes (git, curl, cargo, un navigateur). Node a son garde : sources_monde/garde_essais.js.
  Ceux-là, s'ils obéissent à HTTPS_PROXY, tombent sur le relais de conftest.py, qui les compte et raccroche ;
- un mandataire qui s'ouvre après le départ de pytest, sur un port qu'aucun réglage ne nommait, ou qui n'écoute que sur un
  fichier (prise Unix, canal nommé de Windows)."""
import errno
import functools
import ipaddress
import os
import socket
import sys

TENTATIVES = []         # les refus de ce programme, depuis le dernier « vider »
MAITRE = None           # le numéro du programme pytest, donné par conftest.py, qui lit TENTATIVES lui-même
FERMES = None           # les ports de cette machine qui ne sont pas aux essais ; None : pas encore lus
SANS_RELAIS = '127.0.0.1,localhost,::1'                # le NO_PROXY qui va avec le relais de conftest.py
_ouvrir = open          # un essai peut remplacer « open »


def _numero(hote):
    try:
        n = ipaddress.ip_address(hote)
    except ValueError:
        return None
    return getattr(n, 'ipv4_mapped', None) or n


def _texte(hote):
    return hote.decode('ascii', 'replace') if isinstance(hote, (bytes, bytearray)) else str(hote)


def ici(hote):
    """Cet hôte est-il la machine elle-même ? Rien (None, '', 0.0.0.0, ::) ne mène jamais ailleurs."""
    if hote is None or _texte(hote).lower() in ('', 'localhost'):
        return True
    n = _numero(_texte(hote))
    return n is not None and (n.is_loopback or n.is_unspecified)


# ---------------------------------------------------------------- compter
def vider():
    """Les refus depuis le dernier appel, sous la forme « connexion 192.0.2.1 »."""
    vues = TENTATIVES[:]
    del TENTATIVES[:len(vues)]
    return vues


def ecrire(variable, *morceaux):
    """Une ligne dans le fichier que nomme cette variable d'environnement."""
    chemin = os.environ.get(variable)
    if not chemin:
        return
    try:
        with _ouvrir(chemin, 'a', encoding='utf-8', errors='replace') as f:
            f.write('\t'.join(' '.join(m.split()) for m in morceaux) + '\n')
    except Exception as e:
        sys.__stderr__ and print('garde du réseau : journal %s impossible à écrire (%s)' % (chemin, e), file=sys.__stderr__)


def _compter(quoi, hote, pourquoi='n\'est pas cette machine'):
    hote, programme = _texte(hote), ' '.join(sys.argv[:3])[:160]
    TENTATIVES.append('%s %s' % (quoi, hote))
    if os.getpid() != MAITRE:
        ecrire('GARDE_RESEAU_JOURNAL', os.environ.get('PYTEST_CURRENT_TEST', '').rsplit(' (', 1)[0], '%s %s' % (quoi, hote), programme)
    ecrire('RESEAU_JOURNAL', 'python %s REFUSÉE %s (pid %d : %s)' % (quoi.upper(), hote, os.getpid(), programme))
    return 'garde du réseau : %s refusée, %s %s' % (quoi, hote, pourquoi)


# ---------------------------------------------------------------- les ports de cette machine qui ne sont pas aux essais
def lire_table(texte):
    """Les ports à l'écoute dans /proc/net/tcp (Linux) ou dans la réponse de « netstat -an » (Windows, macOS), dans toutes les
    langues : une prise à l'écoute est celle dont l'autre bout n'a pas de port."""
    ports = set()
    for m in map(str.split, texte.splitlines()):
        if len(m) > 3 and m[0].endswith(':') and m[3] == '0A':
            ports.add(int(m[1].rsplit(':', 1)[1], 16))
        elif len(m) > 2 and m[0].lower().startswith('tcp'):
            ici_, la = (m[1], m[2]) if ':' in m[1] else (m[3], m[4]) if len(m) > 4 else ('', '')
            port = ici_.replace(':', '.').rsplit('.', 1)[-1]
            if port.isdigit() and la.replace(':', '.').rsplit('.', 1)[-1] in ('0', '*'):
                ports.add(int(port))
    return ports


def a_l_ecoute():
    """Les ports où un programme de cette machine écoute en ce moment. None : la machine ne le dit pas."""
    if sys.platform.startswith('linux'):
        try:
            with _ouvrir('/proc/net/tcp') as f:
                ports = lire_table(f.read())
        except OSError:
            return None
        try:
            with _ouvrir('/proc/net/tcp6') as f:
                return ports | lire_table(f.read())
        except OSError:
            return ports                               # pas d'IPv6 sur cette machine
    import subprocess
    nt = os.name == 'nt'
    commande = os.path.join(os.environ.get('SYSTEMROOT', 'C:\\Windows'), 'System32', 'netstat.exe') if nt else '/usr/sbin/netstat'
    try:
        r = subprocess.Popen([commande, '-an'] + ([] if nt else ['-p', 'tcp']), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             creationflags=0x08000000 if nt else 0)            # sans ouvrir de fenêtre
        return lire_table(r.communicate(timeout=60)[0].decode('ascii', 'replace')) or None
    except (OSError, subprocess.SubprocessError):
        return None


def nommes():
    """Les ports de cette machine que nomment les réglages de mandataire : variables d'environnement, Windows, macOS."""
    import urllib.request
    from urllib.parse import urlsplit
    ports = set()
    adresses = [v for k, v in os.environ.items() if k.lower().endswith('proxy') and not k.lower().endswith(('no_proxy', 'noproxy'))]
    adresses += [v for k, v in getattr(urllib.request, 'getproxies_de_la_machine', urllib.request.getproxies)().items() if k != 'no']
    for v in adresses:
        try:
            u = urlsplit(v if '://' in v else '//' + v)
            if u.hostname and ici(u.hostname):
                ports.add(u.port or (443 if u.scheme == 'https' else 80))
        except ValueError:                             # autre chose qu'une adresse
            pass
    return ports


def _fichier_ports():
    """Là où conftest.py a écrit la liste. Un essai qui nettoie l'environnement ne garde parfois que le journal : elle est à côté."""
    journal = os.environ.get('GARDE_RESEAU_JOURNAL')
    return os.environ.get('GARDE_RESEAU_PORTS') or (os.path.join(os.path.dirname(journal), 'ports.txt') if journal else '')


def _lire_ports(udp=False):
    """La liste : un port par ligne ; « +8080 » plus loin rend aux essais le port qu'ils ont ouvert depuis, « +8080u » en UDP seulement.
    None : pas de liste."""
    try:
        with _ouvrir(_fichier_ports(), encoding='utf-8') as f:
            mots = f.read().split()
    except OSError:
        return None
    rendus = [m[1:-1] if udp and m[-1] == 'u' else m[1:] for m in mots if m[0] == '+']
    return {int(m) for m in mots if m.isdigit()} - {int(m) for m in rendus if m.isdigit()}


def _fermes():
    global FERMES
    if FERMES is None:                                 # sans pytest devant : seulement les mandataires que la machine nomme
        FERMES = _lire_ports()
        FERMES = nommes() if FERMES is None else FERMES
    return FERMES


def ferme(port, udp=False):
    """Ce port de cette machine mène-t-il à un programme qui n'est pas aux essais ?"""
    if port not in _fermes():
        return False
    liste = _lire_ports(udp)                           # relue : un autre programme de l'essai a pu prendre ce port depuis
    if liste is not None and port not in liste:
        return False
    vus = a_l_ecoute()
    return vus is None or port in vus                  # personne n'y écoute : la connexion échoue d'elle-même, rien ne sort


def _a_nous(prise):
    """Cette prise d'un essai écoute sur un port de la liste, que l'autre programme a rendu depuis : il n'est plus fermé."""
    adresse, udp = prise.getsockname(), prise.type == socket.SOCK_DGRAM
    if isinstance(adresse, tuple) and len(adresse) > 1 and adresse[1] in _fermes():
        udp or FERMES.discard(adresse[1])
        try:
            with _ouvrir(_fichier_ports(), 'a', encoding='utf-8') as f:
                f.write('+%d%s\n' % (adresse[1], 'u' * udp))
        except OSError:
            pass


def _tenu(prise):
    """Avant de se mettre à l'écoute : un autre programme écoute-t-il déjà sur ce port, à une autre adresse (127.0.0.1 et 127.0.0.2) ?"""
    try:
        adresse = prise.getsockname()
    except OSError:                                    # Windows : cette prise n'a pas encore d'adresse
        return False
    return isinstance(adresse, tuple) and len(adresse) > 1 and ferme(adresse[1])


# ---------------------------------------------------------------- les deux règles
def _connexion(adresse, prise=None):
    if not isinstance(adresse, tuple) or not adresse:
        return
    if not ici(adresse[0]):
        raise ConnectionRefusedError(errno.ECONNREFUSED, _compter('connexion', adresse[0]))
    if len(adresse) > 1 and ferme(adresse[1], getattr(prise, 'type', None) == socket.SOCK_DGRAM):
        raise ConnectionRefusedError(errno.ECONNREFUSED, _compter('connexion', '%s:%s' % (_texte(adresse[0]) or 'localhost', adresse[1]),
                                                                  'est un autre programme de cette machine, qui peut porter la demande dehors'))


def _nom(hote, inverse=False):
    """Une adresse écrite en chiffres ne se cherche pas ; retrouver son nom (« inverse ») demande un serveur."""
    if not ici(hote) and (inverse or _numero(_texte(hote)) is None):
        raise socket.gaierror(socket.EAI_NONAME, _compter('recherche de nom', hote))


# ---------------------------------------------------------------- premier étage : les fonctions de Python
def _devant(ou, nom, regle):
    vraie = getattr(ou, nom)

    @functools.wraps(vraie)
    def gardee(*a, **k):
        regle(*a, **k)
        return vraie(*a, **k)
    gardee.garde_reseau = True
    setattr(ou, nom, gardee)


_vrai_connect_ex = socket.socket.connect_ex


def _connect_ex(self, adresse):
    """connect_ex rend un code au lieu de lever une erreur : le refus aussi."""
    try:
        _connexion(adresse, self)
    except ConnectionRefusedError as e:
        return e.errno
    return _vrai_connect_ex(self, adresse)


def _asyncio():
    """Sous Windows, la boucle « proactor » d'asyncio parle au système sans passer par socket.connect ni sendto."""
    p = getattr(sys.modules.get('asyncio.windows_events'), 'IocpProactor', None)
    if p and not hasattr(p.connect, 'garde_reseau'):
        _devant(p, 'connect', lambda soi, prise, adresse: _connexion(adresse, prise))
        _devant(p, 'sendto', lambda soi, prise, octets, flags=0, addr=None: _connexion(addr, prise))


def _ouvert_ici(nom, quand):
    vraie = getattr(socket.socket, nom)

    @functools.wraps(vraie)
    def gardee(soi, *a):
        tenu = nom == 'listen' and _tenu(soi)
        rendu = vraie(soi, *a)
        if quand(soi) and not tenu:
            _a_nous(soi)
        return rendu
    setattr(socket.socket, nom, gardee)


# ---------------------------------------------------------------- urllib : ni le mandataire de la machine, ni le relais du garde
def _urllib(m):
    vraie = m.getproxies_environment

    def getproxies_environment():
        return {k: v for k, v in vraie().items() if v not in (os.environ.get('GARDE_RESEAU_RELAIS'), SANS_RELAIS)}
    m.getproxies_de_la_machine = m.getproxies
    m.getproxies = m.getproxies_environment = getproxies_environment
    m.proxy_bypass = m.proxy_bypass_environment


class _ApresUrllib:
    """urllib.request est long à charger : retouché quand un programme le charge, pas au démarrage de tous."""
    def find_spec(self, nom, chemin=None, cible=None):
        if nom != 'urllib.request' or self not in sys.meta_path:
            return None
        import importlib.util
        sys.meta_path.remove(self)
        spec = importlib.util.find_spec(nom)
        charger = spec.loader.exec_module

        def exec_module(module):
            charger(module)
            _urllib(module)
        spec.loader.exec_module = exec_module
        return spec


# ---------------------------------------------------------------- second étage : les événements de Python
def _oreille(evenement, a):
    if not evenement.startswith('socket.'):
        return
    if evenement == 'socket.__new__':                  # une boucle asyncio crée ses prises avant toute connexion : asyncio est
        _asyncio()                                     # donc chargé, et on ne le charge pas dans les programmes qui s'en passent
    elif evenement in ('socket.connect', 'socket.sendto', 'socket.sendmsg'):
        _connexion(a[1], a[0])
    elif evenement in ('socket.getaddrinfo', 'socket.gethostbyname'):
        _nom(a[0])
    elif evenement == 'socket.gethostbyaddr':
        _nom(a[0], inverse=True)
    elif evenement == 'socket.getnameinfo':
        _nom(a[0][0], inverse=True)


def _suivant():
    """Lance le sitecustomize.py que celui-ci cache, s'il y en a un. Le dossier de ce garde (toutes copies du dépôt) est passé."""
    import importlib.machinery
    import importlib.util
    ici_meme = os.path.basename(os.path.dirname(os.path.abspath(__file__)))
    chemins = [p for p in sys.path if os.path.basename(os.path.abspath(p)) != ici_meme]
    spec = importlib.machinery.PathFinder.find_spec('sitecustomize', chemins)
    if spec and spec.loader:
        spec.loader.exec_module(importlib.util.module_from_spec(spec))


try:
    if __name__ == 'sitecustomize':
        _suivant()
finally:                                               # s'il est abîmé, Python le dit et continue : le garde est posé quand même
    _devant(socket.socket, 'connect', lambda soi, adresse: _connexion(adresse, soi))
    _devant(socket.socket, 'sendto', lambda soi, octets, *a: _connexion(a[-1] if a else None, soi))
    socket.socket.connect_ex = _connect_ex
    _devant(socket, 'getaddrinfo', lambda host, *a, **k: _nom(host))
    _devant(socket, 'gethostbyname', _nom)
    _devant(socket, 'gethostbyname_ex', _nom)
    _ouvert_ici('listen', lambda prise: True)
    _ouvert_ici('bind', lambda prise: prise.type == socket.SOCK_DGRAM)
    if 'urllib.request' in sys.modules:
        _urllib(sys.modules['urllib.request'])
    else:
        sys.meta_path.insert(0, _ApresUrllib())
    sys.addaudithook(_oreille)

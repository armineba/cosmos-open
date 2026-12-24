# -*- coding: utf-8 -*-
"""Le garde du réseau (garde_reseau/sitecustomize.py, posé par conftest.py) : ce qu'il refuse, ce qu'il laisse passer, ce qu'il compte.

Les adresses visées ne mènent nulle part : 192.0.2.1 et 2001:db8::1 sont réservées aux documentations, « .test » n'existe pas.
Un essai qui tente une sortie reprend son compte avec garde.vider() ; ce qui reste compté le fait échouer.
Le mandataire (« proxy ») de la machine est joué par un petit serveur d'ici, qui note ce qu'on lui demande et ne transmet rien."""
import _socket
import asyncio
import errno
import io
import json
import os
import random
import re
import shutil
import socket
import socketserver
import subprocess
import sys
import threading

import pytest

TESTS = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(os.path.dirname(TESTS))
V4, V6, NOM = ('192.0.2.1', 80), ('2001:db8::1', 80), 'essai-garde.test'


@pytest.fixture(autouse=True)
def journal(monkeypatch, tmp_path):
    """Les sorties tentées exprès ici ne vont pas dans le journal de la personne."""
    monkeypatch.setenv('RESEAU_JOURNAL', str(tmp_path / 'journal.txt'))
    return tmp_path / 'journal.txt'


def prise(genre=socket.SOCK_STREAM, famille=socket.AF_INET):
    try:
        return socket.socket(famille, genre)
    except OSError as e:
        if famille != socket.AF_INET6:
            raise
        pytest.skip('pas d\'IPv6 sur cette machine : aucune prise à refuser (%s)' % e)


def port_libre():
    """Un port de cette machine où personne n'écoute, hors de ceux que le système donne à qui demande « 0 » : personne ne le prend par hasard."""
    while True:
        port = random.randrange(20000, 30000)
        with socket.socket() as s:
            try:
                s.bind(('127.0.0.1', port))
                return port
            except OSError:
                pass


# ---------------------------------------------------------------- ce qui est refusé, et compté une seule fois
@pytest.mark.parametrize('sortir, compte', [
    (lambda: prise().connect(V4), 'connexion 192.0.2.1'),
    (lambda: prise(famille=socket.AF_INET6).connect(V6), 'connexion 2001:db8::1'),
    (lambda: prise().connect((NOM, 80)), 'connexion ' + NOM),
    (lambda: prise(socket.SOCK_DGRAM).connect(V4), 'connexion 192.0.2.1'),
    (lambda: socket.create_connection(V4, 2), 'connexion 192.0.2.1'),
    (lambda: socket.create_connection((NOM, 80), 2), 'recherche de nom ' + NOM),
    (lambda: prise(socket.SOCK_DGRAM).sendto(b'x', V4), 'connexion 192.0.2.1'),
    (lambda: prise(socket.SOCK_DGRAM).sendto(b'x', 0, V4), 'connexion 192.0.2.1'),
    (lambda: prise(socket.SOCK_DGRAM, socket.AF_INET6).sendto(b'x', V6), 'connexion 2001:db8::1'),
    (lambda: socket.getaddrinfo(NOM, 80), 'recherche de nom ' + NOM),
    (lambda: socket.getaddrinfo(host=NOM.encode(), port=80), 'recherche de nom ' + NOM),
    (lambda: socket.gethostbyname(NOM), 'recherche de nom ' + NOM),
    (lambda: socket.gethostbyname_ex(NOM), 'recherche de nom ' + NOM),
    (lambda: socket.gethostbyaddr('192.0.2.1'), 'recherche de nom 192.0.2.1'),
    (lambda: socket.getnameinfo(V4, 0), 'recherche de nom 192.0.2.1'),
    (lambda: _socket.socket().connect(V4), 'connexion 192.0.2.1'),                         # sans passer par le module « socket »
    (lambda: _socket.socket(type=socket.SOCK_DGRAM).sendto(b'x', V4), 'connexion 192.0.2.1'),
    (lambda: sys.audit('socket.sendmsg', None, V4), 'connexion 192.0.2.1'),                  # sendmsg n'existe pas sous Windows : l'événement seul
    (lambda: sys.audit('socket.connect', None, (*V6, 0, 0)), 'connexion 2001:db8::1'),       # l'adresse entière, comme asyncio la donne ; sans IPv6 aussi
    (lambda: _socket.getaddrinfo(NOM, 80), 'recherche de nom ' + NOM),
    (lambda: _socket.gethostbyname(NOM), 'recherche de nom ' + NOM),
], ids=['connect', 'connect-v6', 'connect-nom', 'connect-udp', 'create_connection', 'create_connection-nom', 'sendto', 'sendto-drapeaux', 'sendto-v6',
        'getaddrinfo', 'getaddrinfo-octets', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr', 'getnameinfo',
        '_connect', '_sendto', '_sendmsg', '_connect-v6', '_getaddrinfo', '_gethostbyname'])
def test_une_sortie_est_refusee_et_comptee(garde, journal, sortir, compte):
    with pytest.raises(OSError, match='garde du réseau') as e:
        sortir()
    assert garde.vider() == [compte] and garde.vider() == []
    assert isinstance(e.value, socket.gaierror if compte.startswith('recherche') else ConnectionRefusedError)
    lignes = journal.read_text(encoding='utf-8').splitlines()
    assert len(lignes) == 1 and compte.split()[-1] in lignes[0] and 'pid %d' % os.getpid() in lignes[0]


FAMILLES = pytest.mark.parametrize('famille, adresse', [(socket.AF_INET, V4), (socket.AF_INET6, V6)], ids=['v4', 'v6'])      # sans IPv6, v6 est sauté et le dit


@FAMILLES
def test_connect_ex_rend_un_code(garde, famille, adresse):
    assert prise(famille=famille).connect_ex(adresse) == errno.ECONNREFUSED
    assert garde.vider() == ['connexion ' + adresse[0]]


# ---------------------------------------------------------------- asyncio : sous Windows, une boucle sur deux ne passe pas par socket.connect
BOUCLES = [getattr(asyncio, n) for n in ('ProactorEventLoop', 'SelectorEventLoop') if hasattr(asyncio, n)]


@pytest.fixture(params=BOUCLES, ids=lambda b: b.__name__)
def boucle(request):
    b = request.param()
    yield b
    b.close()


async def paquet(adresse, relie):
    """Un envoi UDP → les erreurs dites au protocole."""
    erreurs = []

    class Protocole(asyncio.DatagramProtocol):
        def error_received(self, e):
            erreurs.append(e)
    ou = {'remote_addr': adresse} if relie else {'local_addr': ('::' if ':' in adresse[0] else '127.0.0.1', 0)}
    t, _ = await asyncio.get_running_loop().create_datagram_endpoint(Protocole, **ou)
    t.sendto(b'x', None if relie else adresse)
    await asyncio.sleep(0.05)
    t.close()
    return erreurs


@FAMILLES
def test_asyncio_ne_sort_pas(garde, boucle, famille, adresse):
    with prise(famille=famille) as p:
        with pytest.raises(OSError):
            boucle.run_until_complete(asyncio.open_connection(*adresse))
        assert garde.vider() == ['connexion ' + adresse[0]]
        p.setblocking(False)
        with pytest.raises(ConnectionRefusedError, match='garde du réseau'):
            boucle.run_until_complete(boucle.sock_connect(p, adresse))
    assert garde.vider() == ['connexion ' + adresse[0]]


def test_asyncio_ne_cherche_pas_de_nom(garde, boucle):
    with pytest.raises(socket.gaierror):
        boucle.run_until_complete(asyncio.open_connection(NOM, 80))
    assert garde.vider() == ['recherche de nom ' + NOM]


@FAMILLES
def test_asyncio_udp_ne_sort_pas(garde, boucle, famille, adresse):
    prise(socket.SOCK_DGRAM, famille).close()
    with pytest.raises(ConnectionRefusedError, match='garde du réseau'):
        boucle.run_until_complete(paquet(adresse, relie=True))
    assert garde.vider() == ['connexion ' + adresse[0]]
    boucle.run_until_complete(paquet(adresse, relie=False))                                 # asyncio avale l'erreur : le compte, lui, reste
    assert garde.vider() == ['connexion ' + adresse[0]]


# ---------------------------------------------------------------- la machine elle-même passe
@pytest.fixture
def serveur():
    """Un petit serveur qui répond « oui » à chaque connexion."""
    s = socket.create_server(('127.0.0.1', 0))

    def servir():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            with c:
                c.sendall(b'oui')
    threading.Thread(target=servir, daemon=True).start()
    yield s.getsockname()
    s.close()


def test_la_machine_passe(garde, serveur):
    for hote in ('127.0.0.1', 'localhost'):
        with socket.create_connection((hote, serveur[1]), 5) as c:
            assert c.recv(3) == b'oui'
    with prise() as c:
        assert c.connect_ex(serveur) == 0 and c.recv(3) == b'oui'
    with prise(socket.SOCK_DGRAM) as a, prise(socket.SOCK_DGRAM) as b:
        a.bind(('127.0.0.1', 0))
        a.settimeout(5)
        b.sendto(b'bonjour', a.getsockname())
        assert a.recv(10) == b'bonjour'
    assert socket.gethostbyname('localhost') == '127.0.0.1' and socket.getaddrinfo('localhost', 80) and socket.getaddrinfo(None, 80)
    assert socket.getaddrinfo('192.0.2.1', 80)                                               # déjà un numéro : rien à chercher, rien ne part
    assert garde.vider() == []


def test_asyncio_joint_la_machine(garde, serveur, boucle):
    async def lire():
        r, w = await asyncio.open_connection(*serveur)
        recu = await r.read(3)
        w.close()
        return recu
    assert boucle.run_until_complete(lire()) == b'oui'
    with prise(socket.SOCK_DGRAM) as a:
        a.bind(('127.0.0.1', 0))
        a.settimeout(5)
        assert boucle.run_until_complete(paquet(a.getsockname(), relie=False)) == [] and a.recv(3) == b'x'
        assert boucle.run_until_complete(paquet(a.getsockname(), relie=True)) == [] and a.recv(3) == b'x'
    assert garde.vider() == []


ICI_MEME = ('127.0.0.1', '127.255.3.4', '::1', 'localhost', 'LocalHost', '0.0.0.0', '::')
AILLEURS = ('192.0.2.1', '10.0.0.1', '172.16.0.1', '192.168.0.1', '169.254.0.1', '100.64.0.1', '126.255.255.255', '128.0.0.1', '224.0.0.1', '255.255.255.255', '0.0.0.1', '1.127.0.0',
            '2001:db8::1', '2001:DB8:0:0::1', '::2', '::1:1', 'fe80::1', 'fd00::1', 'ff02::1', '::ffff:192.0.2.1', '::ffff:c000:201', '::127.0.0.1', '64:ff9b::7f00:1', '127.0.0.1.exemple.test',
            'localhost.exemple.test', 'mon-localhost', 'un.localhost', 'localhost.', '127.0.0.1.', '3221225985')


def test_ce_qui_est_la_machine(garde):
    for h in (*ICI_MEME, b'127.0.0.1', '::ffff:127.0.0.1', '0:0:0:0:0:0:0:1', '', None):
        assert garde.ici(h), h
    for h in (*AILLEURS, '[::1]', b'192.0.2.1', *{socket.gethostname()} - {'localhost'}):                     # une machine peut s'appeler ainsi
        assert not garde.ici(h), h


def test_ce_qui_est_la_machine_pour_node(tmp_path):
    """Par dns.lookup : une adresse en chiffres ne s'y cherche pas, donc rien ne part même si le garde se trompe."""
    code = """Promise.all(process.argv.slice(1).map((h) => require('dns').promises.lookup(h).then(() => 'passe', (e) => e.code === 'GARDE_ESSAIS' ? 'refuse' : 'passe'))).then((l) => console.log(l.join(' ')))"""
    dit, _, notes = lancer([shutil.which('node') or pytest.skip('node absent'), '-e', code, *ICI_MEME, *AILLEURS], tmp_path)
    assert dict(zip(ICI_MEME + AILLEURS, dit.split())) == {**dict.fromkeys(ICI_MEME, 'passe'), **dict.fromkeys(AILLEURS, 'refuse')} and notes == list(AILLEURS)


# ---------------------------------------------------------------- les programmes lancés
def lancer(commande, tmp_path, **env):
    """Un programme lancé comme le fait un essai → (sortie, ce qu'il a noté pour Python, pour node). Le journal de la session reste vide."""
    notes = [tmp_path / 'python.txt', tmp_path / 'node.txt']
    for n in notes:
        n.write_text('', encoding='utf-8')
    r = subprocess.run(commande, capture_output=True, text=True, encoding='utf-8', timeout=120,
                       env=dict(os.environ, PYTHONIOENCODING='utf-8', GARDE_RESEAU_JOURNAL=str(notes[0]), GARDE_ESSAIS=str(notes[1]), **env))
    assert r.returncode == 0, r.stderr[-2000:]
    return r.stdout, *(n.read_text(encoding='utf-8').splitlines() for n in notes)


AVALE = '''import socket, subprocess, sys
for f in (lambda: socket.create_connection(('192.0.2.1', 80), 2), lambda: socket.gethostbyname('essai-garde.test')):
    try:
        f()
        print('SORTI')
    except OSError as e:
        print(e)
'''


def test_un_python_enfant_est_garde(tmp_path, journal):
    petit_enfant = 'import subprocess, sys\nsys.exit(subprocess.run([sys.executable, "-c", sys.argv[1]]).returncode)'
    for commande in ([sys.executable, '-c', AVALE], [sys.executable, '-c', petit_enfant, AVALE]):
        journal.write_text('', encoding='utf-8')
        sortie, notes, _ = lancer(commande, tmp_path)
        assert sortie.count('garde du réseau') == 2 and 'SORTI' not in sortie, sortie
        ici, quoi, _ = zip(*(n.split('\t') for n in notes))
        assert quoi == ('connexion 192.0.2.1', 'recherche de nom essai-garde.test')
        assert set(ici) == {os.environ['PYTEST_CURRENT_TEST'].rsplit(' (', 1)[0]}             # l'essai qui l'a lancé
        assert len(journal.read_text(encoding='utf-8').splitlines()) == 2
    _, notes, _ = lancer([sys.executable, '-c', AVALE], tmp_path, PYTHONPATH=os.pathsep.join(sys.path))    # comme le fait test_ecrivain_nuit.py
    assert len(notes) == 2


def test_un_autre_sitecustomize_sert_aussi(tmp_path):
    """Un garde venu d'ailleurs, déjà dans PYTHONPATH, refuse sans compter : il est lancé, et le nôtre compte quand même, avant lui."""
    ailleurs = tmp_path / 'ailleurs'
    ailleurs.mkdir()
    (ailleurs / 'sitecustomize.py').write_text('''import socket
def non(*a, **k):
    raise OSError("refus d'ailleurs")
for f in ('connect', 'connect_ex', 'sendto'):
    setattr(socket.socket, f, non)
for f in ('getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
    setattr(socket, f, non)
socket.AILLEURS = True
''', encoding='utf-8')
    code = '''import socket
assert socket.AILLEURS
s, a = socket.socket(), ('192.0.2.1', 80)
for f in (lambda: s.connect(a), lambda: s.connect_ex(a), lambda: s.sendto(b'x', a), lambda: s.sendto(b'x', 0, a), lambda: socket.getaddrinfo('un.test', 1), lambda: socket.gethostbyname('deux.test'), lambda: socket.gethostbyname_ex('trois.test')):
    try:
        f()
    except OSError as e:
        assert 'garde du réseau' in str(e), e
'''
    chemins = [p for p in os.environ['PYTHONPATH'].split(os.pathsep) if p]
    _, notes, _ = lancer([sys.executable, '-c', code], tmp_path, PYTHONPATH=os.pathsep.join([chemins[0], str(ailleurs), *chemins[1:]]))
    assert [n.split('\t')[1] for n in notes] == ['connexion 192.0.2.1'] * 4 + ['recherche de nom %s.test' % n for n in ('un', 'deux', 'trois')]
    (ailleurs / 'sitecustomize.py').write_text('raise ValueError("abîmé")', encoding='utf-8')
    sortie, notes, _ = lancer([sys.executable, '-c', AVALE], tmp_path, PYTHONPATH=os.pathsep.join([chemins[0], str(ailleurs)]))
    assert 'SORTI' not in sortie and len(notes) == 2                                          # abîmé, il n'empêche pas la pose


def test_un_node_enfant_est_garde(node, tmp_path):
    code = '''const essais = [fetch('http://192.0.2.1/'), fetch('https://essai-garde.test/'), require('dns').promises.lookup('nom-garde.test')];
Promise.allSettled(essais).then((l) => console.log(l.map((r) => r.status === 'fulfilled' ? 'SORTI' : (r.reason.cause || r.reason).code).join(' ')));'''
    sortie, _, notes = lancer(['node', '-e', code], tmp_path)
    assert sortie.split() == ['GARDE_ESSAIS'] * 3 and sorted(notes) == ['192.0.2.1', 'essai-garde.test', 'nom-garde.test']


def test_node_ne_sort_par_aucun_chemin(tmp_path):
    """Chaque façon de donner l'adresse à net et à dgram, et toutes les fonctions de dns, à rappel et à promesse."""
    code = """const net = require('net'), dns = require('dns'), dgram = require('dgram'), H = '192.0.2.1', dit = [];
const suite = (nom, ok) => (e) => { dit.push(nom + ':' + (e && e.code || 'SORTI')); ok(); };
const prise = (nom, ...a) => [nom, (ok) => { const f = suite(nom, ok), s = net.connect(...a, () => f()); s.on('error', f); }];
const essais = [prise('port', 80, H), prise('port en texte', '80', H), prise('objet', { port: 80, host: H }), prise('objet en texte', { port: '80', host: H }), prise('path vide', { port: 80, host: H, path: undefined }),
  prise('v4 dans v6', 80, '::ffff:192.0.2.1'), prise('v6', { port: 80, host: '2001:db8::1' }),
  ...[80, '80'].map((port) => ['Socket ' + typeof port, (ok) => { const f = suite('Socket ' + typeof port, ok), s = new net.Socket(); s.on('error', f); s.connect(port, H, () => f()); }]),
  ['tls', (ok) => { const f = suite('tls', ok); require('tls').connect(443, H, () => f()).on('error', f); }], ['http2', (ok) => { const f = suite('http2', ok); require('http2').connect('http://' + H).on('error', f); }]];
for (const n of Object.keys(dns).filter((n) => /^(lookup|resolve|reverse)/.test(n))) {
  const a = n === 'reverse' ? [H] : n === 'lookupService' ? [H, 80] : ['noms.test'];
  essais.push([n, (ok) => dns[n](...a, suite(n, ok))], ['promise ' + n, (ok) => { const f = suite('promise ' + n, ok); dns.promises[n](...a).then(() => f(), f); }]);
}
(async () => { for (const [, f] of essais) await new Promise(f); console.log(JSON.stringify(dit)); process.exit(); })();"""
    dit, _, notes = lancer([shutil.which('node') or pytest.skip('node absent'), '-e', code], tmp_path)
    vus = json.loads(dit)
    assert len(vus) > 30 and [v for v in vus if not v.endswith(':GARDE_ESSAIS')] == [] and len(notes) == len(vus), vus
    assert set(notes) == {'192.0.2.1', '::ffff:192.0.2.1', '2001:db8::1', 'noms.test'}         # refusés pour ce qu'ils sont, pas pour un port fermé d'ici


# ---------------------------------------------------------------- pytest lui-même, comme le lance celui qui vient de cloner le dépôt
@pytest.fixture(scope='module')
def clone(tmp_path_factory):
    """Un dépôt réduit au garde, dans un dossier au nom difficile. clone(essais) → (code de fin, sortie, journal de la personne)."""
    d = tmp_path_factory.mktemp('clone') / 'le dépôt cloné'
    shutil.copytree(os.path.join(TESTS, 'garde_reseau'), str(d / 'cosmos' / 'tests' / 'garde_reseau'), ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy(os.path.join(TESTS, 'conftest.py'), str(d / 'cosmos' / 'tests'))
    (d / 'sources_monde').mkdir()
    shutil.copy(os.path.join(RACINE, 'sources_monde', 'garde_essais.js'), str(d / 'sources_monde'))

    def lancer_pytest(essais, numero=iter(range(100)), **plus):
        n = next(numero)
        (d / 'cosmos' / 'tests' / 'test_x.py').write_text('import os, socket, subprocess, sys\nimport pytest\n' + essais, encoding='utf-8')
        env = {k: v for k, v in os.environ.items() if k not in ('GARDE_RESEAU_JOURNAL', 'GARDE_RESEAU_PORTS', 'GARDE_ESSAIS', 'PYTEST_ADDOPTS', 'PYTEST_CURRENT_TEST')}
        env['PYTHONPATH'] = os.pathsep.join([p for p in env['PYTHONPATH'].split(os.pathsep) if os.path.basename(p) != 'garde_reseau'] + ['a_moi'])
        env['NODE_OPTIONS'] = '--no-deprecation ' + re.sub(r'--require ("[^"]*|\S*)/garde_essais\.js"?', '', env['NODE_OPTIONS'])
        env.update(RESEAU_JOURNAL=str(d / ('journal%d.txt' % n)), PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1', PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', **plus)
        r = subprocess.run([sys.executable, '-m', 'pytest', 'cosmos/tests', '-q', '-rA', '-p', 'no:cacheprovider', '--basetemp', str(d / ('tmp%d' % n))], cwd=str(d),
                           env=env, capture_output=True, text=True, encoding='utf-8', timeout=120)
        j = d / ('journal%d.txt' % n)
        return r.returncode, r.stdout + r.stderr, j.read_text(encoding='utf-8').splitlines() if j.exists() else []
    return lancer_pytest


SORT = '''
def sort(nom='192.0.2.1'):
    try:
        socket.create_connection((nom, 80), 2)
    except OSError:
        pass
'''


def test_un_essai_qui_avale_l_erreur_echoue_quand_meme(clone):
    code, dit, journal = clone(SORT + '''
def test_avale(): sort()
def test_avale_puis_saute():
    sort()
    pytest.skip('absent')
@pytest.mark.xfail(reason='défaut connu')
def test_avale_puis_xfail():
    sort()
    assert False
def test_fil():
    import threading
    t = threading.Thread(target=sort)
    t.start(); t.join()
@pytest.fixture
def finit_mal():
    yield
    sort()
def test_a_la_fin(finit_mal): pass
@pytest.fixture
def commence_mal(): sort()
def test_au_debut(commence_mal): pass
def test_sage(): pass
def test_rate():
    sort()
    assert 1 == 2
''')
    assert code == 1, dit
    assert sorted(re.findall(r'^(FAILED|ERROR|PASSED) \S+::(\w+)', dit, re.M)) == sorted([
        ('FAILED', 'test_avale'), ('FAILED', 'test_avale_puis_saute'), ('FAILED', 'test_avale_puis_xfail'), ('FAILED', 'test_fil'), ('FAILED', 'test_rate'),
        ('ERROR', 'test_a_la_fin'), ('PASSED', 'test_a_la_fin'), ('ERROR', 'test_au_debut'), ('PASSED', 'test_sage')]), dit
    assert 'cet essai a voulu sortir de cette machine (connexion 192.0.2.1)' in dit and 'assert 1 == 2' in dit
    assert len(journal) == 7 and 'programme lancé' not in dit
    code, dit, _ = clone(SORT + '@pytest.mark.xfail(reason="défaut connu")\ndef test_xfail():\n    sort()\n    assert False\n')
    assert code == 1 and '1 failed' in dit, dit                                              # seul, il suffit à faire finir pytest en échec


def test_un_enfant_qui_avale_l_erreur_fait_finir_pytest_en_echec(clone):
    code, dit, journal = clone('''
def test_python():
    chemins = os.environ['PYTHONPATH'].split(os.pathsep)
    assert os.path.basename(chemins[0]) == 'garde_reseau' and chemins[-1] == 'a_moi'      # devant, sans perdre le réglage de la personne
    subprocess.run([sys.executable, '-c', "import socket; socket.socket().connect_ex(('192.0.2.1', 80))"], check=True)
''')
    assert code == 1 and '1 passed' in dit, dit
    assert re.search(r'programme lancé par un essai : \S+::test_python : connexion 192\.0\.2\.1', dit) and len(journal) == 1, dit


def test_un_node_enfant_fait_finir_pytest_en_echec(clone, node):
    code, dit, journal = clone('''
def test_node(node):
    assert '--no-deprecation' in os.environ['NODE_OPTIONS']
    node("fetch('http://192.0.2.1/').catch(() => 0)")
''')
    assert code == 1 and '1 passed' in dit, dit
    assert re.search(r'programme lancé par un essai : \S+::test_node : .*192\.0\.2\.1 \(node\)', dit) and len(journal) == 1, dit


def test_une_sortie_hors_de_tout_essai_fait_finir_pytest_en_echec(clone):
    code, dit, _ = clone(SORT + 'sort()\ndef test_sage(): pass\n')                            # à la lecture du fichier d'essais
    assert code == 1 and '1 passed' in dit and 'hors de tout essai : connexion 192.0.2.1' in dit, dit
    code, dit, _ = clone('''subprocess.run([sys.executable, '-c', "import socket; socket.socket().connect_ex(('192.0.2.1', 80))"], check=True)\n''')
    assert code == 1 and 'programme lancé par un essai : hors de tout essai : connexion 192.0.2.1' in dit, dit      # aucun essai, un enfant


def test_une_sortie_sans_aucun_essai_fait_finir_pytest_en_echec(clone):
    code, dit, _ = clone(SORT + 'sort()\n')
    assert code == 1 and 'hors de tout essai : connexion 192.0.2.1' in dit, dit


def test_sans_le_garde_de_node_rien_ne_part(tmp_path):
    shutil.copytree(os.path.join(TESTS, 'garde_reseau'), str(tmp_path / 'cosmos' / 'tests' / 'garde_reseau'), ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy(os.path.join(TESTS, 'conftest.py'), str(tmp_path / 'cosmos' / 'tests'))
    seul, garde_ailleurs = (subprocess.run([sys.executable, '-c', 'import conftest'], cwd=str(tmp_path / 'cosmos' / 'tests'), env=dict(os.environ, NODE_OPTIONS=options),
                                           capture_output=True, text=True, encoding='utf-8', timeout=60) for options in ('', os.environ['NODE_OPTIONS']))
    assert seul.returncode and 'garde_essais.js manque' in seul.stderr, seul.stderr
    assert garde_ailleurs.returncode == 0, garde_ailleurs.stderr                             # petit clone fait par un essai : node est déjà gardé


def test_sans_sortie_pytest_finit_bien(clone):
    code, dit, journal = clone('''
def test_sage(node):
    subprocess.run([sys.executable, '-c', "import socket; s = socket.create_server(('127.0.0.1', 0)); socket.create_connection(s.getsockname())"], check=True)
    assert node("console.log(1)").strip() == '1'
''' if shutil.which('node') else 'def test_sage(): pass\n')
    assert code == 0 and '1 passed' in dit and 'garde du réseau' not in dit and journal == [], dit


# ---------------------------------------------------------------- un mandataire de cette machine : 127.0.0.1, mais il porte dehors
class Mandataire(socketserver.ThreadingTCPServer):
    """Il note la première ligne de ce qu'on lui demande, répond 502, et ne transmet rien."""
    daemon_threads = True

    class Note(socketserver.StreamRequestHandler):
        timeout = 10

        def handle(self):
            self.server.demandes.append(self.rfile.readline(999).decode('latin-1').strip())
            self.wfile.write(b'HTTP/1.1 502 rien\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')

    def __init__(self):
        super().__init__(('127.0.0.1', 0), self.Note)
        self.demandes, self.port = [], self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()


DEBUT = '''import asyncio, socketserver, threading, urllib.request
NOMME, CACHE, MORT = map(int, open(os.environ['REGLAGE']).read().split())   # un réglage lu ailleurs que dans les variables

def avale(f, *a, **k):
    try:
        f(*a, **k)
    except Exception as e:
        print(type(e), e)
    else:
        print('SORTI')

def dit(commande, **env):
    r = subprocess.run(commande, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=100, env=dict(os.environ, PYTHONIOENCODING='utf-8', **env))
    print(r.stdout, r.stderr)
    return r

def programme(nom):
    import shutil
    return shutil.which(nom) or pytest.skip('%s absent : %s' % (nom, os.environ['PYTEST_CURRENT_TEST']))

def bibliotheque(nom):
    import importlib.util
    return importlib.import_module(nom) if importlib.util.find_spec(nom) else pytest.skip('%s absent : %s' % (nom, os.environ['PYTEST_CURRENT_TEST']))

class Bon(socketserver.StreamRequestHandler):
    def handle(self):
        self.server.vue = self.rfile.readline(999).decode('latin-1')
        self.wfile.write(b'HTTP/1.1 200 OK\\r\\nContent-Length: 3\\r\\nConnection: close\\r\\n\\r\\nbon')

@pytest.fixture
def a_moi():
    s = socketserver.TCPServer(('127.0.0.1', 0), Bon)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()

AVALE = "import socket, sys, urllib.request\\ntry:\\n    %s\\n    print('SORTI')\\nexcept OSError as e:\\n    print(e)\\n"
LIRE = AVALE % "urllib.request.urlopen('https://enfant.test/', timeout=20)"
JOINDRE = AVALE % "socket.create_connection(('127.0.0.1', int(sys.argv[1])), 5)"
'''
# nom → (l'essai, ce que le garde doit avoir compté) ; NOMME est dans HTTPS_PROXY au départ, CACHE dans aucune variable. D'abord ce qui fait échouer l'essai…
DANS_L_ESSAI = {
    'urllib': ("avale(urllib.request.urlopen, 'https://un.test/', timeout=20)", ['recherche de nom un.test']),
    'nomme': ("avale(socket.create_connection, ('127.0.0.1', NOMME), 5)", ['connexion 127.0.0.1:NOMME']),
    'cache': ("avale(socket.create_connection, ('127.0.0.1', CACHE), 5)", ['connexion 127.0.0.1:CACHE']),
    'cache_par_son_nom': ("avale(socket.socket().connect, ('localhost', CACHE))", ['connexion localhost:CACHE']),
    'cache_connect_ex': ("assert socket.socket().connect_ex(('127.0.0.1', CACHE))", ['connexion 127.0.0.1:CACHE']),
    'cache_udp': ("avale(socket.socket(type=socket.SOCK_DGRAM).sendto, b'x', ('127.0.0.1', CACHE))", ['connexion 127.0.0.1:CACHE']),
    'cache_asyncio': ("avale(asyncio.run, asyncio.wait_for(asyncio.open_connection('127.0.0.1', CACHE), 5))", ['connexion 127.0.0.1:CACHE']),
    'urllib_regle_dans_le_code': ("avale(urllib.request.build_opener(urllib.request.ProxyHandler({'https': 'http://127.0.0.1:%d' % CACHE})).open, 'https://deux.test/', timeout=20)",
                                  ['connexion 127.0.0.1:CACHE']),
    # Les programmes que le garde ne peut pas habiter trouvent son relais à la place du mandataire.
    'curl': ("dit([programme('curl'), '-sk', '-m', '20', 'https://curl.test/'])", ['connexion curl.test']),
    'curl_regle_ailleurs': ("(tmp_path / '.curlrc').write_text('proxy = 127.0.0.1:%d' % CACHE); dit([programme('curl'), '-s', '-m', '20', 'http://curl.test/'], HOME=str(tmp_path))",
                            ['connexion curl.test']),
    'python_isole': ("dit([sys.executable, '-I', '-c', LIRE])", ['connexion enfant.test']),
    'duckdb': ("duckdb = bibliotheque('duckdb'); avale(duckdb.connect(config={'extension_directory': str(tmp_path)}).execute, \"INSTALL httpfs FROM 'http://duckdb.test'\")",
               ['connexion duckdb.test']),
}
# … puis ce que pytest ne peut que lister à la fin : l'essai reste vert, pytest finit en échec.
DANS_UN_PROGRAMME = {
    'python': ("dit([sys.executable, '-c', LIRE])", ['recherche de nom enfant.test']),
    'python_cache': ("dit([sys.executable, '-c', JOINDRE, str(CACHE)])", ['connexion 127.0.0.1:CACHE']),
    'python_variables_remises': ("dit([sys.executable, '-c', LIRE], HTTPS_PROXY='http://127.0.0.1:%d' % NOMME, https_proxy='http://127.0.0.1:%d' % NOMME)", ['connexion 127.0.0.1:NOMME']),
    'python_environnement_nettoye': ("""env = {k: os.environ[k] for k in ('SYSTEMROOT', 'PATH', 'PYTHONPATH', 'GARDE_RESEAU_JOURNAL') if k in os.environ}
    print(subprocess.run([sys.executable, '-c', JOINDRE, str(CACHE)], env=env, capture_output=True, timeout=100).stdout)""", ['connexion 127.0.0.1:CACHE']),
    'node': ("""dit([programme('node'), '-e', "const h = require('http'), p = +process.argv[1]; h.get({ host: 'localhost', port: p, path: 'http://a.test/' }, () => console.log('SORTI')).on('error', () => require('net').connect(p, () => console.log('SORTI')).on('error', () => 0))", str(CACHE)])""",
             ['localhost:CACHE', 'localhost:CACHE']),
}
# Rien ici ne sort : rien ne doit être compté.
SAGES = {
    'serveur_de_l_essai': """assert urllib.request.urlopen('http://127.0.0.1:%d/' % a_moi.server_address[1], timeout=20).read() == b'bon'
    assert 'SORTI' in dit([sys.executable, '-c', JOINDRE, str(a_moi.server_address[1])]).stdout""",
    'serveur_de_l_essai_node': """assert dit([programme('node'), '-e', "fetch('http://localhost:' + process.argv[1]).then((r) => r.text()).then(console.log)", str(a_moi.server_address[1])]).stdout.split() == ['bon']""",
    'mandataire_de_l_essai': """monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:%d' % a_moi.server_address[1])
    assert urllib.request.build_opener().open('http://base.test/x', timeout=20).read() == b'bon' and a_moi.vue.startswith('GET http://base.test/x ')""",
    'port_nomme_ou_personne_n_ecoute': """assert str(MORT) in open(os.environ['GARDE_RESEAU_PORTS']).read().split()      # il peut s'ouvrir plus tard
    assert socket.socket().connect_ex(('127.0.0.1', MORT))
    assert 'SORTI' not in dit([sys.executable, '-c', JOINDRE, str(MORT)]).stdout""",
    'comme_sans_mandataire': """assert urllib.request.getproxies() == {} and not urllib.request.proxy_bypass('un.test')
    assert {k.upper() for k in os.environ if k.lower().endswith('proxy')} == {'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY'}
    assert os.environ['HTTPS_PROXY'] not in ('http://127.0.0.1:%d' % p for p in (NOMME, CACHE))""",
    'git_ne_demande_rien': """r = dit([programme('git'), '-c', 'http.proxy=http://127.0.0.1:%d' % CACHE, 'ls-remote', 'https://git.test/x.git'])
    assert r.returncode and 'git.test' not in r.stdout and 'https' in r.stderr""",
    'git_ici': """for a in (['init', '-q', '--bare', 'a.git'], ['clone', '-q', str(tmp_path / 'a.git'), 'b']): subprocess.run([programme('git'), *a], cwd=str(tmp_path), check=True, capture_output=True)""",
}


@pytest.fixture(scope='module')
def machine(clone, tmp_path_factory):
    """Un pytest lancé sur une machine qui a deux mandataires, un que nomment les variables et un qu'aucune ne nomme → (code, sortie, ports, demandes reçues)"""
    nomme, cache = Mandataire(), Mandataire()
    mort = port_libre()
    reglage = tmp_path_factory.mktemp('reglage') / 'ports.txt'
    reglage.write_text('%d %d %d' % (nomme.port, cache.port, mort), encoding='utf-8')
    par = 'http://127.0.0.1:%d' % nomme.port
    essais = {**{n: e for n, (e, _) in {**DANS_L_ESSAI, **DANS_UN_PROGRAMME}.items()}, **SAGES}
    code, dit, _ = clone(DEBUT + ''.join('\ndef test_%s(tmp_path, monkeypatch, a_moi):\n    %s\n' % c for c in essais.items()), REGLAGE=str(reglage), HTTP_PROXY=par, HTTPS_PROXY=par, http_proxy=par,
                         https_proxy=par, ALL_PROXY='socks5h://127.0.0.1:%d' % mort, all_proxy='socks5h://127.0.0.1:%d' % mort, NO_PROXY='exemple.test', no_proxy='exemple.test')
    yield code, dit, {'NOMME': nomme.port, 'CACHE': cache.port}, nomme.demandes + cache.demandes
    nomme.server_close()
    cache.server_close()


def fin(machine, nom):
    """Comment cet essai a fini, et ce qu'il a affiché ; sauté ici s'il l'a été là-bas (programme absent)."""
    saute = re.search(r'^SKIPPED .* (\S+ absent) : \S+::test_%s ' % nom, machine[1], re.M)
    if saute:
        pytest.skip(saute[1])
    m = re.search(r'^(PASSED|FAILED|ERROR) \S+::test_%s\b' % nom, machine[1], re.M)
    assert m, machine[1][-3000:]
    affiche = re.search(r'^_+ test_%s _+\n(.*?)(?=^_+ test_|^=+ )' % nom, machine[1], re.M | re.S)
    return m[1], affiche[1] if affiche else ''


def attendu(machine, comptes):
    for nom, port in machine[2].items():
        comptes = [c.replace(nom, str(port)) for c in comptes]
    return comptes


def test_le_mandataire_de_la_machine_ne_recoit_rien(machine):
    assert machine[0] == 1 and machine[3] == [], machine[3]


@pytest.mark.parametrize('nom', DANS_L_ESSAI)
def test_un_essai_qui_passe_par_le_mandataire_echoue(machine, nom):
    comment, affiche = fin(machine, nom)
    assert comment == 'FAILED' and 'SORTI' not in affiche, affiche
    vus = re.search(r'cet essai a voulu sortir de cette machine \((.*)\)', affiche)
    assert vus and sorted(set(vus[1].split(' ; '))) == attendu(machine, DANS_L_ESSAI[nom][1]), affiche


@pytest.mark.parametrize('nom', DANS_UN_PROGRAMME)
def test_un_programme_qui_passe_par_le_mandataire_est_liste(machine, nom):
    comment, affiche = fin(machine, nom)
    vus = re.findall(r'^programme lancé par un essai : \S+::test_%s : (?:connexion ou recherche de nom )?(.*?) \((?:python|node)' % nom, machine[1], re.M)
    assert comment == 'PASSED' and 'SORTI' not in affiche and vus == attendu(machine, DANS_UN_PROGRAMME[nom][1]), machine[1][-3000:]


@pytest.mark.parametrize('nom', SAGES)
def test_ce_qui_reste_sur_la_machine_passe(machine, nom):
    assert fin(machine, nom)[0] == 'PASSED' and '::test_%s : ' % nom not in machine[1], machine[1][-3000:]


def test_un_port_rendu_est_a_l_essai_qui_l_ouvre(garde, node, monkeypatch, tmp_path):
    """Un port de la liste, rendu par l'autre programme, peut échoir au faux serveur d'un essai : lui, et les programmes lancés, le joignent."""
    liste, port = tmp_path / 'ports.txt', port_libre()
    liste.write_text('%d\n' % port, encoding='utf-8')
    monkeypatch.setenv('GARDE_RESEAU_PORTS', str(liste))
    monkeypatch.setattr(garde, 'FERMES', {port})
    autre = _socket.socket()                                                                 # sans passer par le garde : comme un autre programme
    autre.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) if os.name != 'nt' else None
    autre.bind(('127.0.0.1', port))
    autre.listen()
    joindre = 'import socket; socket.create_connection(("127.0.0.1", %d), 5)' % port
    with pytest.raises(ConnectionRefusedError, match='autre programme de cette machine'):
        socket.create_connection(('127.0.0.1', port), 5)
    assert garde.vider() == ['connexion 127.0.0.1:%d' % port]
    autre.close()
    with socket.create_server(('127.0.0.1', port)):
        assert liste.read_text(encoding='utf-8').split() == [str(port), '+%d' % port]
        socket.create_connection(('127.0.0.1', port), 5).close()
        subprocess.run([sys.executable, '-c', joindre], check=True, timeout=60)
        node("require('net').connect(+process.argv[1], '127.0.0.1', () => process.exit(0)).on('error', () => process.exit(1))", str(port))
    liste.write_text('%d\n' % port, encoding='utf-8')                                         # et quand c'est un programme lancé qui l'ouvre
    monkeypatch.setattr(garde, 'FERMES', {port})
    p = subprocess.Popen([sys.executable, '-c', 'import socket, sys; s = socket.create_server(("127.0.0.1", %d)); print(1, flush=True); sys.stdin.read()' % port],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        assert p.stdout.readline().strip() == b'1'
        socket.create_connection(('127.0.0.1', port), 5).close()
    finally:
        p.communicate()
    assert garde.vider() == []


@pytest.fixture
def cache(garde, monkeypatch, tmp_path):
    """Un mandataire de la machine, ouvert avant les essais : son port est dans la liste."""
    m = Mandataire()
    (tmp_path / 'ports.txt').write_text('%d\n' % m.port, encoding='utf-8')
    monkeypatch.setenv('GARDE_RESEAU_PORTS', str(tmp_path / 'ports.txt'))
    monkeypatch.setattr(garde, 'FERMES', {m.port})
    yield m
    m.shutdown()
    m.server_close()


def prise_liee(hote, port, genre=socket.SOCK_STREAM):
    p = socket.socket(type=genre)
    try:
        p.bind((hote, port))
    except OSError as e:
        p.close()
        pytest.skip('%s:%d ne se prend pas sur cette machine (%s)' % (hote, port, e))
    return p


def test_ecouter_a_cote_du_mandataire_ne_l_ouvre_pas(garde, cache):
    """Un essai qui prend le même numéro de port en UDP, ou à une autre adresse de la machine, ne rend pas celui du mandataire."""
    def refuse():
        with pytest.raises(ConnectionRefusedError, match='autre programme de cette machine'):
            socket.create_connection(('127.0.0.1', cache.port), 5)
        assert garde.vider() == ['connexion 127.0.0.1:%d' % cache.port]
    with prise_liee('127.0.0.1', cache.port, socket.SOCK_DGRAM) as a, prise(socket.SOCK_DGRAM) as b:
        a.settimeout(5)
        b.sendto(b'un', a.getsockname())                                                     # en UDP, ce port est bien à l'essai…
        b.connect(a.getsockname())
        b.send(b'deux')
        assert (a.recv(9), a.recv(9), garde.vider()) == (b'un', b'deux', [])
        refuse()                                                                             # … en TCP, il est toujours au mandataire
    with prise_liee('127.0.0.2', cache.port) as s:
        s.listen()
        refuse()
    assert cache.demandes == []


@pytest.mark.parametrize('ecouter', ["require('dgram').createSocket('udp4').bind(P, '127.0.0.1', demande)", "net.createServer().listen(P, '127.0.0.2', demande).on('error', () => console.log('PRIS'))",
                                     "net.createServer().listen({ port: P, host: '127.0.0.2' }, demande).on('error', () => console.log('PRIS'))"], ids=['udp', 'autre-adresse', 'autre-adresse-objet'])
def test_ecouter_a_cote_du_mandataire_ne_l_ouvre_pas_dans_node(cache, tmp_path, ecouter):
    code = """const net = require('net'), P = +process.argv[1], fin = (x) => { console.log(x); process.exit(); };
const demande = () => net.connect(P, '127.0.0.1', () => fin('SORTI')).on('error', (e) => fin(e.code));
""" + ecouter
    dit, _, notes = lancer([shutil.which('node') or pytest.skip('node absent'), '-e', code, str(cache.port)], tmp_path)
    if dit.strip() == 'PRIS':
        pytest.skip('127.0.0.2 ne se prend pas sur cette machine')
    assert dit.strip() == 'GARDE_ESSAIS' and notes == ['127.0.0.1:%d' % cache.port] and cache.demandes == []


def test_node_regarde_l_adresse_trouvee_et_ne_demande_rien_pour_localhost(tmp_path):
    """« localhost » que l'appelant traduit lui-même, et les fonctions de dns qui demandent toujours à un serveur."""
    code = """const dns = require('dns'), la = [{ address: '192.0.2.1', family: 4 }], dit = [];
const lookup = (nom, o, suite) => o.all ? suite(null, la) : suite(null, la[0].address, 4), note = (ok) => (e) => { dit.push(e && e.code || 'SORTI'); ok(); };
(async () => {
  for (const autoSelectFamily of [true, false]) await new Promise((ok) => require('net').connect({ host: 'localhost', port: 81, lookup, autoSelectFamily }, note(ok)).on('error', note(ok)));
  await new Promise((ok) => dns.resolve4('localhost', note(ok))); await new Promise((ok) => dns.reverse('127.0.0.9', note(ok))); await new Promise((ok) => dns.lookupService('127.0.0.9', 80, note(ok)));
  console.log(dit.join(' '));
})();"""
    dit, _, notes = lancer([shutil.which('node') or pytest.skip('node absent'), '-e', code], tmp_path)
    assert dit.split() == ['GARDE_ESSAIS'] * 5 and notes == ['192.0.2.1', '192.0.2.1', 'localhost', '127.0.0.9', '127.0.0.9']


TABLES = {
    'linux': ("""  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0100007F:1F90 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 24816 1 0000000000000000 100 0 0 10 0
   1: 0100007F:C350 0100007F:1F90 01 00000000:00000000 00:00000000 00000000     0        0 24817 1 0000000000000000 20 4 30 10 -1
  sl  local_address                         remote_address                        st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000000000000000000001000000:0277 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 24818 1
""", {8080, 631}),
    'windows': ("""
Connexions actives

  Proto  Adresse locale         Adresse distante       État
  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING
  TCP    127.0.0.1:8080         0.0.0.0:0              À L'ÉCOUTE
  TCP    127.0.0.1:50000        127.0.0.1:8080         ESTABLISHED
  TCP    [::1]:631              [::]:0                 ABHÖREN
  UDP    0.0.0.0:5353           *:*
""", {135, 8080, 631}),
    'macos': ("""Active Internet connections (including servers)
Proto Recv-Q Send-Q  Local Address          Foreign Address        (state)
tcp4       0      0  127.0.0.1.8080         *.*                    LISTEN
tcp46      0      0  *.5000                 *.*                    LISTEN
tcp4       0      0  127.0.0.1.50000        127.0.0.1.8080         ESTABLISHED
tcp4       0      0  *.*                    *.*                    CLOSED
tcp6       0      0  ::1.631                *.*                    LISTEN
""", {8080, 5000, 631}),
}


@pytest.mark.parametrize('systeme', TABLES)
def test_les_ports_a_l_ecoute(garde, node, systeme):
    texte, ports = TABLES[systeme]
    assert garde.lire_table(texte) == ports
    dit = node("console.log(JSON.stringify([...require('./sources_monde/garde_essais.js').lisTable(process.argv[1])]))", texte)
    assert set(json.loads(dit)) == ports


TCP, TCP6 = TABLES['linux'][0].split('  sl  local_address                         remote_address')


def test_un_mandataire_ouvert_a_tous_ne_se_voit_que_dans_la_table_ipv6(garde, node, monkeypatch, tmp_path):
    """Un programme qui écoute en « :: » répond aussi à 127.0.0.1, et Linux ne le dit que dans /proc/net/tcp6 (ici, une table écrite à la main)."""
    tables = {'/proc/net/tcp': TCP, '/proc/net/tcp6': TCP6}

    def lire(chemin, *a, **k):
        if chemin not in tables:
            raise FileNotFoundError(chemin)
        return io.StringIO(tables[chemin])
    with monkeypatch.context() as m:
        m.setattr(garde, '_ouvrir', lire)
        m.setattr(sys, 'platform', 'linux')
        assert garde.a_l_ecoute() == {8080, 631}
        del tables['/proc/net/tcp6']
        assert garde.a_l_ecoute() == {8080}                                                  # une machine sans IPv6
        del tables['/proc/net/tcp']
        assert garde.a_l_ecoute() is None
    code = """const fs = require('fs'), vrai = fs.readFileSync, [, tcp, tcp6, garde] = process.argv; Object.defineProperty(process, 'platform', { value: 'linux' });
for (const k of Object.keys(process.env)) if (/^GARDE_|proxy$/i.test(k)) delete process.env[k];
process.env.ESSAIS = process.argv[4]; fs.readFileSync = (f, ...a) => f === '/proc/net/tcp' ? tcp : f === '/proc/net/tcp6' ? tcp6 : vrai(f, ...a);
require(garde); console.log(vrai(process.env.GARDE_RESEAU_PORTS, 'utf8').split('\\n').join(' '));"""
    r = subprocess.run(['node', '-e', code, '--', TCP, TCP6, os.path.join(RACINE, 'sources_monde', 'garde_essais.js'), str(tmp_path)], env={k: v for k, v in os.environ.items() if k != 'NODE_OPTIONS'},
                       capture_output=True, text=True, encoding='utf-8', timeout=60)
    assert sorted(r.stdout.split()) == ['631', '8080'], r.stdout + r.stderr


def test_une_machine_qui_ne_dit_pas_ses_ports_les_garde_fermes(garde, node, monkeypatch, tmp_path):
    cache = Mandataire()
    (tmp_path / 'ports.txt').write_text('%d\n' % cache.port, encoding='utf-8')
    monkeypatch.setenv('GARDE_RESEAU_PORTS', str(tmp_path / 'ports.txt'))
    monkeypatch.setattr(garde, 'FERMES', {cache.port})
    monkeypatch.setattr(garde, 'a_l_ecoute', lambda: None)
    for adresse in (('127.0.0.1', cache.port), ('::1', cache.port, 0, 0)):                     # la seconde : l'adresse entière, sans qu'il faille IPv6
        with pytest.raises(ConnectionRefusedError, match='autre programme de cette machine'):
            sys.audit('socket.connect', None, adresse)
    assert garde.vider() == ['connexion 127.0.0.1:%d' % cache.port, 'connexion ::1:%d' % cache.port]
    code = """const fs = require('fs'), vrai = fs.readFileSync; Object.defineProperty(process, 'platform', { value: 'linux' });
fs.readFileSync = (f, ...a) => { if (/^.proc.net/.test(f)) throw new Error('rien'); return vrai(f, ...a); };
require('net').connect(+process.argv[1], '127.0.0.1', () => console.log('SORTI')).on('error', (e) => console.log(e.code));"""
    dit, _, notes = lancer(['node', '-e', code, str(cache.port)], tmp_path)
    assert dit.strip() == 'GARDE_ESSAIS' and notes == ['127.0.0.1:%d' % cache.port] and cache.demandes == []


def test_sans_pytest_les_mandataires_nommes_sont_fermes(tmp_path):
    """Le garde chargé seul, sans la liste que conftest.py écrit : il ferme les ports que nomment les variables."""
    nomme = Mandataire()
    env = {k: v for k, v in os.environ.items() if not k.startswith('GARDE_') and not k.lower().endswith('proxy')}
    env.update(HTTPS_PROXY='http://127.0.0.1:%d' % nomme.port, PYTHONIOENCODING='utf-8')
    r = subprocess.run([sys.executable, '-c', "import urllib.request; urllib.request.urlopen('https://seul.test/', timeout=20)"], env=env, capture_output=True, text=True, encoding='utf-8', timeout=60)
    assert 'garde du réseau : connexion refusée, 127.0.0.1:%d' % nomme.port in r.stderr and nomme.demandes == [], r.stderr[-2000:]


def test_la_machine_dit_ses_ports(garde):
    port = port_libre()
    with socket.create_server(('127.0.0.1', port)):
        assert port in garde.a_l_ecoute()
    assert port not in garde.a_l_ecoute()


def test_les_mandataires_nommes(garde, monkeypatch):
    for k in [k for k in os.environ if k.lower().endswith('proxy')]:
        monkeypatch.delenv(k)
    for i, (k, v) in enumerate({'HTTPS_PROXY': 'http://127.0.0.1:1001', 'all_proxy': 'socks5h://moi:secret@localhost:1002', 'npm_config_https_proxy': '127.0.0.1:1003/', 'FTP_PROXY': 'http://[::1]:1004',
                                'HTTP_PROXY': 'http://localhost', 'AUTRE_PROXY': 'http://192.0.2.1:1005', 'NO_PROXY': 'localhost:1006', 'npm_config_noproxy': '127.0.0.1', 'USE_PROXY': '1',
                                'FAUX_PROXY': 'http://127.0.0.1:pas-un-port'}.items()):
        monkeypatch.setenv(k, v)
    assert garde.nommes() == {1001, 1002, 1003, 1004, 80}


def test_un_essai_node_lance_seul(node, tmp_path):
    """« node essais_….js », sans pytest : le garde de node dresse sa liste lui-même."""
    nomme, cache, mort = Mandataire(), Mandataire(), port_libre()
    code = """require(process.argv[2]); // le garde d'abord
const net = require('net'), http = require('http'), dns = require('dns'), dgram = require('dgram'), [NOMME, CACHE] = process.argv.slice(3).map(Number), dit = [];
const attend = (nom, f) => new Promise((ok) => f((e) => { dit.push(nom + ':' + (e ? e.code : 'SORTI')); ok(); }));
const r = new dns.Resolver(), rp = new dns.promises.Resolver(), udp = () => dgram.createSocket('udp4'); r.setServers(['127.0.0.1']); rp.setServers(['127.0.0.1']);
(async () => {
  for (const p of [NOMME, CACHE]) await attend('net', (f) => net.connect(p, '127.0.0.1', () => f()).on('error', f));
  await attend('http', (f) => http.get({ host: 'localhost', port: CACHE, path: 'http://un.test/' }, () => f()).on('error', f));
  await attend('resolver', (f) => r.resolve4('deux.test', f)); await attend('resolver', (f) => rp.resolveMx('trois.test').then(() => f(), f));
  await attend('udp', (f) => { const u = udp(); u.send('x', 53, '192.0.2.1', (e) => { u.close(); f(e); }); });
  await attend('udp', (f) => { const u = udp(); u.on('error', (e) => { u.close(); f(e); }); u.connect(53, '192.0.2.1'); });
  await attend('udp', (f) => { const u = udp(); u.on('error', (e) => { u.close(); f(e); }); u.connect(CACHE, '127.0.0.1', (e) => { u.close(); f(e); }); });
  await attend('udp', (f) => { const u = udp(); u.send(Buffer.from('xy'), 0, 2, CACHE, (e) => { u.close(); f(e); }); });
  const s = http.createServer((q, k) => k.end('bon')).listen(0, '127.0.0.1', async () => {
    dit.push(await (await fetch(`http://127.0.0.1:${s.address().port}/`)).text()); s.close();
    const b = udp().bind(0, '127.0.0.1', () => { const u = udp(); u.send('salut', b.address().port, '127.0.0.1', () => u.close()); });
    b.on('message', (m) => { dit.push(String(m)); b.close(); dit.push(Object.keys(process.env).filter((k) => /proxy$/i.test(k)).map((k) => process.env[k]).join()); console.log(dit.join(' '));
      const enfant = require('child_process').spawnSync('node', ['-e', "require('net').connect(80, '192.0.2.1', () => console.log('SORTI')).on('error', (e) => console.log(e.code))"], { encoding: 'utf8' });
      console.log(enfant.stdout.trim(), process.env.GIT_ALLOW_PROTOCOL, require('fs').readFileSync(process.env.GARDE_RESEAU_PORTS, 'utf8').split('\\n').includes(process.argv[5])); });
  });
})();"""
    (tmp_path / 'essai.js').write_text(code, encoding='utf-8')
    par, garde_node = 'http://127.0.0.1:%d' % nomme.port, os.path.join(RACINE, 'sources_monde', 'garde_essais.js')
    env = {k: v for k, v in os.environ.items() if not k.startswith('GARDE_') and k not in ('NODE_OPTIONS', 'GIT_ALLOW_PROTOCOL')}
    env.update(ESSAIS=str(tmp_path / 'temporaire'), HTTPS_PROXY=par, https_proxy=par, NODE_USE_ENV_PROXY='1', autre_proxy='127.0.0.1:%d' % mort)
    q = subprocess.run(['node', str(tmp_path / 'essai.js'), garde_node, str(nomme.port), str(cache.port), str(mort)], env=env, capture_output=True, text=True, encoding='utf-8', timeout=60)
    assert nomme.demandes == cache.demandes == [], q.stdout
    refuse = ' '.join('%s:GARDE_ESSAIS' % n for n in ('net', 'net', 'http', 'resolver', 'resolver', 'udp', 'udp', 'udp', 'udp'))
    assert q.stdout.splitlines()[0] == refuse + ' bon salut ' + ','.join(['http://127.0.0.1:9'] * 3 + ['127.0.0.1,localhost,::1']), q.stdout + q.stderr
    assert q.stdout.splitlines()[1] == 'GARDE_ESSAIS file true', q.stdout + q.stderr           # un Node lancé d'ici, git, un mandataire nommé qui s'ouvrirait plus tard
    assert q.returncode == 1 and 'MAUVAIS' in q.stdout and '127.0.0.1:%d, 127.0.0.1:%d, localhost:%d' % (nomme.port, cache.port, cache.port) in q.stdout, q.stdout
    assert os.listdir(tmp_path / 'temporaire') == []

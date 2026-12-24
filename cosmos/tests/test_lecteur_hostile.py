# -*- coding: utf-8 -*-
"""Le dépôt d'où vient une édition n'est à personne de confiance : il peut mentir, faire traîner, tomber en panne, renvoyer vers la machine de celui qui lit, ou refuser.
Trouvé par une relecture du 24/12/2026 : chacun de ces essais échouait sur le code d'avant.

L'édition est la petite de test_lanceur.py, écrite en Python seul ; le dépôt, celui de miroir_hostile.py, sur 127.0.0.1. Le garde de conftest.py fait échouer tout essai qui a voulu sortir."""
import email.utils
import json
import os
import shutil
import socket
import sqlite3
import ssl
import subprocess
import sys
import threading
import time
import traceback
import types

import pytest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [ICI, os.path.join(os.path.dirname(ICI), 'lanceur'), os.path.dirname(ICI)]
from miroir_hostile import MAL, Miroir, blocs, refuse, vers  # noqa: E402
import portable as po  # noqa: E402
from test_lanceur import fabriquer, monde  # noqa: E402

PANNES = (po.LectureImpossible, po.InstallationImpossible)
GRAND = monde(n=3000)


@pytest.fixture(scope='module')
def juste(tmp_path_factory):
    return fabriquer(tmp_path_factory.mktemp('e') / 'juste', GRAND)


@pytest.fixture(scope='module')
def fausse(tmp_path_factory):
    """Le même nom, les mêmes tables, des empreintes en règle : une autre édition."""
    return fabriquer(tmp_path_factory.mktemp('e') / 'fausse', monde(n=3000, graine=2))


@pytest.fixture
def m(juste, tmp_path, monkeypatch):
    monkeypatch.setattr(po, 'EDITIONS', str(tmp_path / 'installees'))
    monkeypatch.setattr(po, 'DUREE', 1)
    with Miroir(juste) as x:
        yield x


def cle(d):
    return po.empreinte_fichier(os.path.join(d, 'racine.txt'))[:32]


def ici(*f):
    return os.path.join(po.EDITIONS, 'petite', *f)


def dit(f, *a):
    """La phrase d'une panne ; toute autre erreur serait une trace de Python à l'écran, donc un échec."""
    with pytest.raises(PANNES) as e:
        f(*a)
    return str(e.value)


def phrase(texte):
    return json.loads(texte)['erreur'] if texte.startswith('{') else texte


def en(secondes, f, *a, **k):
    """f(*a) dans un fil à part ; échec s'il n'a pas fini à temps."""
    rendu = []

    def faire():
        try:
            rendu.append((f(*a, **k), None))
        except BaseException as e:
            rendu.append((None, e))
    x = threading.Thread(target=faire, daemon=True)
    x.start()
    x.join(secondes)
    assert rendu, 'pas fini en %s s' % secondes
    if rendu[0][1]:
        raise rendu[0][1]
    return rendu[0][0]


def octets(*f):
    with open(os.path.join(*f), 'rb') as x:
        return x.read()


def bons():
    """Chaque fichier présent a l'empreinte que dit la racine, et rien n'est resté en route."""
    r = po.lire_racine(ici())
    return all(po.empreinte_fichier(ici(f)) == e for f, _, e in r.fichiers.values() if os.path.exists(ici(f))) and not [x for x in os.listdir(ici()) if x.endswith(('.tmp', '.verrou', '.recu', '.recue'))]


# ---------------------------------------------------------------- où il renvoie
@pytest.mark.parametrize('ou', ['192.168.1.1', '10.0.0.1', '169.254.169.254', '100.64.0.1', '[::1]:9', '[::ffff:127.0.0.2]:9', '[::1]', '[fe80::1]', '[fd12::9]', 'nas.local', 'localhost:9', 'localhost.:9', 'x.localhost', 'box', '127.0.0.2:9', '2130706434:9', '127.1', '0x7f.1'])
def test_un_renvoi_ne_va_pas_au_reseau_local(m, ou):
    m.mal = vers('https://%s/admin?efface=1' % ou)
    x = dit(po.Depot(m.adresse).plage, 'titres_00.bin', 0, 10)
    assert 'réseau local' in x or 'ne se lit pas' in x and ou in ('2130706434:9', '127.1', '0x7f.1'), x


def test_ni_par_un_relais(m, monkeypatch):
    recu = []
    with socket.create_server(('127.0.0.1', 0)) as s:
        def relais():
            while True:
                try:
                    c = s.accept()[0]
                except OSError:
                    return
                recu.append(c.recv(200))
                c.close()
        threading.Thread(target=relais, daemon=True).start()
        monkeypatch.setenv('HTTPS_PROXY', 'http://127.0.0.1:%d' % s.getsockname()[1])
        for v in ('NO_PROXY', 'no_proxy'):
            monkeypatch.delenv(v, raising=False)
        for ou in ('192.168.1.1', '2130706433', 'localhost', '[::1]', 'box', 'nas.local', 'x.internal'):
            m.mal = vers('https://%s/admin' % ou)
            dit(po.Depot(m.adresse).plage, 'titres_00.bin', 0, 10)
        assert not recu
        m.mal = vers('https://ailleurs.example.org/x')           # lui passe par le relais, qui raccroche
        assert 'dépôt injoignable' in dit(po.Depot(m.adresse).plage, 'titres_00.bin', 0, 10) and recu and all(x.startswith(b'CONNECT ailleurs.example.org:443') for x in recu)


def test_un_nom_qui_mene_au_reseau_local(m, monkeypatch):
    """Un nom d'apparence publique dont l'adresse est celle d'une machine de la maison ; et l'adresse contrôlée est celle où l'on va, pas une seconde recherche."""
    allees = []
    monkeypatch.setattr(socket, 'getaddrinfo', lambda hote, port, *a, **k: [(2, 1, 6, '', (x, port)) for x in noms[hote]])
    monkeypatch.setattr(socket, 'create_connection', lambda a, *b, **k: allees.append(a) or (_ for _ in ()).throw(ConnectionRefusedError('fermé')))
    noms, D = {'a.example.org': ['192.168.1.7'], 'b.example.org': ['93.184.215.14'], 'c.example.org': ['198.18.0.9'], 'd.example.org': ['93.184.215.14', 'fe80::1%4'], 'e.example.org': ['fd12::9'], 'f.example.org': ['::ffff:10.0.0.1']}, po.Depot('https://depot.example.org/x')
    for hote in 'adef':
        with pytest.raises(po.LectureImpossible, match='réseau local'):
            D._joindre((hote + '.example.org', 443))
    for hote in ('b.example.org', 'c.example.org'):
        with pytest.raises(ConnectionRefusedError):
            D._joindre((hote, 443))
    assert allees == [('93.184.215.14', 443), ('198.18.0.9', 443)]


@pytest.mark.parametrize('ou, bon', [('93.184.215.14', True), ('198.18.0.9', True), ('64:ff9b::5db8:d70e', True), ('2606:2800:21f:cb07::1', True), ('a.example.org', True), ('192.168.1.1', False),
                                     ('64:ff9b::c0a8:101', False), ('2002:c0a8:101::1', False), ('::7f00:1', False), ('::ffff:0:7f00:1', False), ('fec0::1', False), ('ff0e::1', False), ('fe80::1%4', False),
                                     ('2001:db8::1', False), ('224.0.0.1', False), ('239.1.1.1', False), ('0.0.0.0', False)])
def test_une_adresse_de_la_maison_sous_un_autre_habit(ou, bon):
    assert po.Depot._est_publique(ou) == bon


def test_un_appareil_de_la_maison_en_ipv6(monkeypatch):
    """Ses adresses IPv6 sont publiques, et le dépôt en voit le début dans celle de la personne : le même réseau est refusé aussi."""
    class Prise:
        def __init__(self, *a):
            assert a == (socket.AF_INET6, socket.SOCK_DGRAM)     # celle qui n'envoie rien en se reliant

        __enter__, __exit__, connect = lambda s: s, lambda s, *a: None, lambda s, a: None

        def getsockname(self):
            return '2a01:e0a:1:2::5', 1, 0, 0
    monkeypatch.setattr(socket, 'socket', Prise)
    D = po.Depot('https://depot.example.org/x')
    assert D._chez_elle('2a01:e0a:1:2:aaaa::1') and not D._chez_elle('2a01:e0a:1:3::1') and not D._chez_elle('93.184.215.14')
    with pytest.raises(po.LectureImpossible, match='réseau local'):
        D._publique('2a01:e0a:1:2:aaaa::1')


def test_le_nom_du_depot_ne_quitte_pas_internet(monkeypatch):
    """Son nom est à lui : relié une fois à une adresse publique, il ne peut plus mener à la maison. Un dépôt que la personne a pris chez elle y reste."""
    adresse = ['93.184.215.14']
    monkeypatch.setattr(socket, 'getaddrinfo', lambda hote, port, *a, **k: [(2, 1, 6, '', (x, port)) for x in adresse])
    monkeypatch.setattr(socket, 'create_connection', lambda a, *b, **k: types.SimpleNamespace(ou=a[0], settimeout=lambda s: None))
    for premiere, refuse_ in (('93.184.215.14', True), ('192.168.1.5', False)):
        D, adresse[:] = po.Depot('https://depot.example.org/x'), [premiere]
        assert D._joindre(('depot.example.org', 443), 60, renvoi=False).ou == premiere
        adresse[:] = ['192.168.1.1']
        if refuse_:
            with pytest.raises(po.LectureImpossible, match='réseau local'):
                D._joindre(('depot.example.org', 443), 60, renvoi=False)
        else:
            assert D._joindre(('depot.example.org', 443), 60, renvoi=False).ou == '192.168.1.1'


def test_un_depot_chez_soi_en_ipv6_se_lit_jusqu_au_bout(monkeypatch):
    """Son adresse a l'air publique. La première liaison passait ; la deuxième était refusée. Un renvoi, lui, n'y va toujours pas."""
    monkeypatch.setattr(po.Depot, '_chez_elle', staticmethod(lambda a: a.startswith('2a01:e0a:1:2:')))
    monkeypatch.setattr(socket, 'getaddrinfo', lambda hote, port, *a, **k: [(23, 1, 6, '', ('2a01:e0a:1:2:aaaa::1', port, 0, 0))])
    monkeypatch.setattr(socket, 'create_connection', lambda a, *b, **k: types.SimpleNamespace(ou=a[0], settimeout=lambda s: None))
    D = po.Depot('https://nas.example.org/x')
    for _ in range(3):
        assert D._joindre(('nas.example.org', 443), 60, renvoi=False).ou == '2a01:e0a:1:2:aaaa::1'
    with pytest.raises(po.LectureImpossible, match='réseau local'):
        D._joindre(('ailleurs.example.org', 443), 60)


def test_huit_adresses_au_plus(monkeypatch):
    """Un nom peut en avoir des centaines ; chacune ferait attendre."""
    vues = []
    monkeypatch.setattr(socket, 'getaddrinfo', lambda hote, port, *a, **k: [(2, 1, 6, '', ('93.184.215.%d' % x, port)) for x in range(1, 200)])
    monkeypatch.setattr(socket, 'create_connection', lambda a, delai, *b: vues.append(delai) or (_ for _ in ()).throw(TimeoutError('muet')))
    for renvoi in (True, False):
        vues.clear()
        with pytest.raises(TimeoutError):
            po.Depot('https://depot.example.org/x')._joindre(('b.example.org', 443), 60, renvoi=renvoi)
        assert vues == [20] * 8


def test_l_adresse_de_la_personne_peut_etre_chez_elle(monkeypatch):
    """Un dépôt sur son propre réseau, choisi par elle : permis ; seuls les renvois ne le sont pas."""
    D = po.Depot('https://192.168.1.5/edition')
    for v in ('HTTPS_PROXY', 'https_proxy'):
        monkeypatch.delenv(v, raising=False)
    ici_, cle_ = D._liaison(D._permise('https://192.168.1.5/edition/racine.txt'))
    la, cle2 = D._liaison(D._permise('https://ailleurs.example.org/x'))
    assert ici_[cle_]._create_connection != D._joindre and la[cle2]._create_connection == D._joindre


# ---------------------------------------------------------------- le compte-gouttes
@pytest.mark.parametrize('faute', ['compte-gouttes : le corps', 'compte-gouttes : un en-tête', 'compte-gouttes : le corps, liaison à fermer ensuite'])
def test_une_reponse_au_compte_gouttes_finit(m, faute):
    m.mal = MAL[faute]
    assert 'dépôt injoignable (trop lent' in en(8, dit, po.Depot(m.adresse).plage, 'titres_00.bin', 0, 100)


@pytest.mark.parametrize('lire_', [lambda D: D.plage('titres_00.bin', 0, 100), lambda D: D.plages([('titres_00.bin', i, i + 9) for i in range(8)])], ids=['une demande', 'huit demandes'])
def test_au_compte_gouttes_une_phrase_par_minute(m, monkeypatch, capsys, lire_):
    """Entre la demande et l'arrêt, jamais une minute sans un mot ; ni un mot par demande en vol. La minute dure ici une demi-seconde, l'arrêt vient après cinq."""
    monkeypatch.setattr(po, 'MUET', 0.5)
    monkeypatch.setattr(po, 'DUREE', 2.6)
    m.mal = MAL['compte-gouttes : le corps']
    capsys.readouterr()
    assert 'trop lent' in en(12, dit, lire_, po.Depot(m.adresse))
    dites = [x for x in capsys.readouterr().err.splitlines() if "j'attends encore" in x]
    assert 4 <= len(dites) <= 9, dites


def test_les_renvois_ne_rallongent_pas_le_temps(m):
    """Huit renvois, chacun un peu lent : le temps est celui de la demande entière."""
    m.mal = blocs(lambda x, d: x.fini.wait(0.7) or x.reponse(d, 302, Location='/signe/0/' + d.nom))
    assert 'trop lent' in en(5, dit, po.Depot(m.adresse).plage, 'titres_00.bin', 0, 100)


def test_le_programme_finit_quand_une_demande_echoue(m):
    """Une demande échoue tout de suite, seize autres tiendraient une minute : elles sont coupées, sinon Python les attendrait avant de sortir."""
    m.mal = lambda x, d: x.reponse(d, 404) if d.nom == 'titres_00.bin' else MAL['compte-gouttes : le corps'](x, d)
    t = time.monotonic()
    p = subprocess.run([sys.executable, '-c', "import sys, time; sys.path.insert(0, sys.argv[1]); import portable as po; po.DUREE, po.EDITIONS = 60, sys.argv[3]; D = po.Depot(sys.argv[2])\n"
                                              "try: D.plages([('publications_00.bin', i, i + 9) for i in range(4)] + [('liens_00.bin', i, i + 9) for i in range(4)] + [('titres_00.bin', 0, 9)])\n"
                                              "except SystemExit as e: print('404' in str(e))", os.path.dirname(po.__file__), m.adresse, po.EDITIONS], capture_output=True, timeout=40)
    assert p.stdout.strip() == b'True' and time.monotonic() - t < 15, p.stderr[-500:]


def test_un_depot_muet_n_est_pas_attendu_seize_fois(m, monkeypatch):
    """Seize demandes pour le même fichier, dont l'adresse n'est pas connue : quand l'une se casse les dents, c'est pour toutes."""
    n = []

    def muet(*a):
        n.append(1)
        time.sleep(0.3)
        raise TimeoutError('timed out')
    monkeypatch.setattr(po.Depot, '_tours', muet)
    assert 'dépôt injoignable (TimeoutError' in en(8, dit, po.Depot(m.adresse).plages, [('titres_00.bin', i, i + 9) for i in range(16)])
    assert 3 <= len(n) <= 5


@pytest.mark.parametrize('pas, au_plus', [(0, 4), (70, 1)], ids=['vive', 'lente'])
def test_une_petite_liaison_prend_un_morceau_a_la_fois(m, juste, monkeypatch, pas, au_plus):
    """Quatre morceaux de 8 Mo ensemble, sur une petite liaison : aucun ne finirait dans son temps, et l'installation n'avancerait jamais."""
    vues, vrai, t = [], po.Depot.plages, [0.0]

    class Horloge:
        def monotonic(self):
            t[0] += pas
            return t[0]

        def __getattr__(self, nom):
            return getattr(time, nom)
    monkeypatch.setattr(po, 'PLAGE_MAX', 500)
    monkeypatch.setattr(po.Depot, 'plages', lambda s, v: vues.append(len(v)) or vrai(s, v))
    monkeypatch.setattr(po, 'time', Horloge())
    po.installer(m.adresse, cle(juste))
    assert vues[0] == 1 and max(vues) == au_plus


@pytest.mark.parametrize('faute', ['100 Continue sans fin', 'fin de réponse sans fin (chunked)'])
def test_une_reponse_sans_fin_finit(m, faute):
    """Des versions de Python les bornent elles-mêmes ; rien ne dit que toutes le font."""
    m.mal = MAL[faute]
    en(12, dit, po.Depot(m.adresse).plage, 'titres_00.bin', 0, 100)


def test_une_poignee_de_main_au_compte_gouttes_finit(monkeypatch):
    """Avant même la première réponse : un site en https qui dit son nom un octet à la fois."""
    monkeypatch.setattr(po, 'DUREE', 1)
    fini = threading.Event()
    with socket.create_server(('127.0.0.1', 0)) as s:
        def servir():
            c = s.accept()[0]
            c.sendall(b'\x16\x03\x03\x40\x00')
            while not fini.wait(0.3):
                try:
                    c.sendall(b'\x02')
                except OSError:
                    break
            c.close()
        threading.Thread(target=servir, daemon=True).start()
        assert 'trop lent' in en(8, dit, po.Depot('https://127.0.0.1:%d/x' % s.getsockname()[1]).plage, 'titres_00.bin', 0, 100)
        fini.set()


def test_une_liaison_lente_mais_vivante_n_est_pas_coupee(m, monkeypatch, capsys):
    """Elle avance : on attend, et la personne le sait, sans une phrase par demande en vol."""
    monkeypatch.setattr(po, 'DUREE', 30)
    t = [0.0]

    class Horloge:
        def monotonic(self):
            t[0] += 7                                            # chaque regard : sept secondes de plus
            return t[0]

        def __getattr__(self, nom):
            return getattr(time, nom)
    m.mal = blocs(lambda x, d: x.fini.wait(2.5) and None)
    attendu = octets(m.dossier, 'publications_00.bin')
    D = po.Depot(m.adresse)
    monkeypatch.setattr(po, 'time', Horloge())
    assert D.plages([('publications_00.bin', i, i + 50) for i in range(0, 400, 50)]) == [attendu[i:i + 50] for i in range(0, 400, 50)]
    dites = [x for x in capsys.readouterr().err.splitlines() if 'le dépôt est lent : ' in x]
    assert dites and len(dites) <= 4, dites


def test_un_refus_arrete_les_demandes_pas_encore_parties(m, monkeypatch):
    monkeypatch.setattr(po, 'EN_VOL', 2)
    m.mal = refuse(403)
    for en_vol in (2, 16):
        monkeypatch.setattr(po, 'EN_VOL', en_vol)
        monkeypatch.setattr(po, 'EDITIONS', po.EDITIONS + '_')
        m.journal.clear()
        assert 'le dépôt refuse' in dit(po.Depot(m.adresse).plages, [('publications_00.bin', i, i + 9) for i in range(100)])
        time.sleep(0.3)
        assert len(m.journal) == 1                               # la première a dit non : aucune autre ne part


def test_une_attente_qui_ne_sert_plus_s_arrete(m):
    """Le dépôt demande trente secondes ; pendant ce temps, une autre demande de la même vague échoue. Le programme sort tout de suite, pas dans trente secondes."""
    m.mal = lambda x, d: x.reponse(d, 429, Retry_After='30') if d.nom == 'titres_00.bin' else (x.fini.wait(0.7) and None) or x.reponse(d, 404)
    D = po.Depot(m.adresse)
    assert 'il manque un fichier' in dit(D.plages, [('titres_00.bin', 0, 9), ('publications_00.bin', 0, 9)])
    en(5, D.fils.shutdown)


def test_une_adresse_obtenue_passe_avant_l_echec_d_une_autre(m):
    """Trois demandes du même fichier : une échoue à trouver son adresse, une autre la trouve ; la troisième s'en sert."""
    D, nom, tours, rendu = po.Depot(m.adresse), 'titres_00.bin', [], []
    D._retenu, D._demander = lambda: tours.append(1), lambda nom, a, b, connue, arret: connue and b'bon'
    with D.verrous[nom]:
        t = threading.Thread(target=lambda: rendu.append(D.plage(nom, 0, 9)))
        t.start()
        time.sleep(0.3)
        D.rates[nom], D.vers[nom] = OSError('muet'), (m.adresse + '/signe/' + nom, time.monotonic())
    t.join(10)
    assert rendu == [b'bon'] and len(tours) == 1


def test_jamais_plus_de_seize_a_la_fois():
    for voulu, eu in (('400', 16), ('0', 1), ('3', 3)):
        r = subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import portable; print(portable.EN_VOL)', os.path.dirname(po.__file__)], env={**os.environ, 'COSMOS_EN_VOL': voulu}, capture_output=True, timeout=60)
        assert int(r.stdout) == eu


# ---------------------------------------------------------------- https, le vrai chemin
@pytest.fixture(scope='module')
def certificat(tmp_path_factory):
    """Une autorité d'essai et un certificat pour 127.0.0.1, faits à l'instant : aucune clé n'est rangée dans le dépôt."""
    if not shutil.which('openssl'):
        pytest.skip('openssl absent')
    d = tmp_path_factory.mktemp('tls')
    faire = lambda *a: subprocess.run(['openssl', *a], check=True, capture_output=True, cwd=d, timeout=60)      # noqa: E731
    (d / 'ca.cnf').write_text('[req]\ndistinguished_name=n\nx509_extensions=e\nprompt=no\n[n]\nCN=essai\n[e]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign\nsubjectKeyIdentifier=hash\n')
    (d / 'site.cnf').write_text('[req]\ndistinguished_name=n\nprompt=no\n[n]\nCN=essai.site\n')
    (d / 'site.ext').write_text('subjectAltName=IP:127.0.0.1\nauthorityKeyIdentifier=keyid\n')
    faire('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', 'ca.cle', '-out', 'ca.pem', '-days', '2', '-config', 'ca.cnf')
    faire('req', '-newkey', 'rsa:2048', '-nodes', '-keyout', 'site.cle', '-out', 'site.csr', '-config', 'site.cnf')
    faire('x509', '-req', '-in', 'site.csr', '-CA', 'ca.pem', '-CAkey', 'ca.cle', '-CAcreateserial', '-days', '2', '-extfile', 'site.ext', '-out', 'site.pem')
    return str(d / 'ca.pem'), (str(d / 'site.pem'), str(d / 'site.cle'))


def test_en_https_le_certificat_est_controle(juste, certificat, tmp_path, monkeypatch):
    """Le bon : lu, sur la même liaison d'une demande à l'autre. Le même que personne n'a signé, ou un autre nom : refusés, rien n'est lu."""
    monkeypatch.setattr(po, 'EDITIONS', str(tmp_path))
    with Miroir(juste, certificat[1]) as x:
        adresse, o = 'https://127.0.0.1:%d/depot' % x.port, octets(juste, 'titres_00.bin')
        assert 'dépôt injoignable (SSLCertVerificationError' in dit(po.Depot(adresse).plage, 'titres_00.bin', 0, 9) and not x.journal
        monkeypatch.setenv('SSL_CERT_FILE', certificat[0])
        D = po.Depot(adresse)
        assert D.plage('titres_00.bin', 0, 99) == o[:99] and D.plage('titres_00.bin', 50, 99) == o[50:99] and len(D.fil.liaisons) == 1
        prise = next(iter(D.fil.liaisons.values())).sock
        assert isinstance(prise, ssl.SSLSocket) and prise.context.check_hostname and prise.context.verify_mode == ssl.CERT_REQUIRED
        monkeypatch.setattr(po.Depot, 'ICI', ())
        monkeypatch.setattr(socket, 'getaddrinfo', (lambda vrai: lambda h, *a, **k: vrai('127.0.0.1' if h == 'autre.example.org' else h, *a, **k))(socket.getaddrinfo))
        assert 'SSLCertVerificationError' in dit(po.Depot(adresse.replace('127.0.0.1', 'autre.example.org')).plage, 'titres_00.bin', 0, 9)


# ---------------------------------------------------------------- ce que lit la personne, ou son agent
@pytest.mark.parametrize('faute', ['renvoi avec des signes de contrôle', 'première ligne avec des signes de contrôle', '429 Retry-After, un texte', '429 Retry-After, un long texte'])
def test_le_miroir_n_ecrit_pas_dans_nos_phrases(m, faute):
    m.mal = MAL[faute]
    x = phrase(dit(po.Depot(m.adresse).plage, 'titres_00.bin', 0, 10))
    assert x.isprintable() and 'curl' not in x and 'CONSIGNE' not in x and len(x) < 250, x


@pytest.mark.parametrize('ligne', ['nom @fini', 'valeur a @9', 'table a 0 1 1 1 1 1 @:x', 'table a 0 1 1 1 1 1 @:u8 @:u8', 'table a 0 1 99999999999 1 1 1 @:u8', 'table a 0 1 70000 1 1 1 @:u8:liste'])
def test_ni_par_sa_racine(m, tmp_path, ligne):
    """Sans empreinte, une ligne de la racine est recopiée : sans signe de contrôle, quelle que soit la faute."""
    d = tmp_path / 'fausse'
    d.mkdir()
    (d / 'racine.txt').write_text('cosmos-edition 2\nnom x\nlot socle\n%s\n' % ligne.replace('@', '\x1b[2J\x1b[H'), encoding='utf-8', newline='\n')
    m.remettre(None, d)
    x = dit(po.installer, m.adresse)
    assert x.isprintable() and '[2J' in x


@pytest.mark.parametrize('faute', [x for x in MAL if x.startswith('renvoi mal formé')] + ['429 Retry-After « ² »', '429 Retry-After de 5 000 chiffres', 'racine : total de 5 000 chiffres'])
def test_une_reponse_mal_ecrite_donne_une_phrase(m, faute):
    m.mal = MAL[faute]
    D = po.Depot(m.adresse)
    dit(D.taille, 'racine.txt') if 'racine' in faute else dit(D.plage, 'titres_00.bin', 0, 10)


@pytest.mark.parametrize('faute, mot', [('Content-Range décalé', 'il en envoie un autre'), ('Content-Range absent', 'il en envoie un autre'), ('fichier plus court que promis', 'il manque la fin de titres_00.bin'), ('416 partout', 'il manque la fin de')])
def test_un_autre_morceau_n_est_pas_un_refus(m, juste, faute, mot):
    m.mal, n = MAL[faute], os.path.getsize(os.path.join(juste, 'titres_00.bin'))
    assert mot in dit(po.Depot(m.adresse).plage, 'titres_00.bin', n - 10, n)


@pytest.mark.parametrize('errno_, mot', [(28, 'plus de place'), (13, 'le disque refuse')])
def test_une_erreur_du_disque_est_une_phrase(m, monkeypatch, juste, errno_, mot):
    monkeypatch.setattr(po, 'telecharger', lambda *a: (_ for _ in ()).throw(OSError(errno_, 'No space left on device')))
    with pytest.raises(SystemExit, match=mot + '.*la même commande reprendra'):
        po.principal(['installer', m.adresse, '--empreinte', cle(juste)])


def test_toutes_les_fautes_la_vraie_reponse_ou_une_phrase(m, juste, monkeypatch):
    """Chaque faute du miroir, sur une lecture par blocs : jamais un octet faux rendu, jamais une trace."""
    monkeypatch.setattr(po, 'ATTENTE', 0)
    po.installer(m.adresse, cle(juste))
    vrais = lire(m, juste, True)[1]
    for faute in MAL:
        if faute == 'muet' or 'racine' in faute:                 # muet : une minute par essai ; la racine n'est plus lue
            continue
        for f in (ici('cache.sqlite'), os.path.join(po.EDITIONS, 'refus.json')):
            po.retirer(f)
        m.remettre(MAL[faute])
        try:
            assert en(30, lire, m, juste, True)[1] == vrais, faute
        except PANNES as e:
            assert phrase(str(e)).isprintable(), faute
        m.remettre(None)


# ---------------------------------------------------------------- un fichier abîmé de la même taille
def test_installer_repare_ce_que_verifier_voit(m, juste):
    po.installer(m.adresse, cle(juste))
    f = ici('publications_00.bin')
    o = octets(f)
    with open(f, 'wb') as x:
        x.write(o[:50] + bytes([o[50] ^ 1]) + o[51:])
    assert not bons()
    m.remettre(None)
    po.installer(m.adresse, cle(juste))
    assert octets(f) == o and bons() and {x[1].split('/')[-1] for x in m.journal} == {'racine.txt', 'publications_00.bin'}


def test_installer_une_edition_sur_elle_meme_ne_l_efface_pas(m, juste):
    """« installer LE_DOSSIER_INSTALLÉ --tout » : un fichier abîmé y reste, il n'y a pas d'autre source."""
    d = po.installer(juste, cle(juste), True)
    f = ici('publications_00.bin')
    with open(f, 'r+b') as x:
        x.write(b'\x00\x01')
    abime = octets(f)
    assert po.installer(d, None, True) == d and octets(f) == abime


# ---------------------------------------------------------------- le cache
def lire(m, juste, entier=False):
    """Tous les titres, par un programme neuf : combien de vagues ; entier : les titres aussi."""
    L = po.Lecteur(ici())
    n = L.tables['titres'].blocs
    out = L.lire([('titres', range(n))])
    if L.source.cache and L.source.cache.b:
        L.source.cache.b.close()
    if L.source.depot and L.source.depot.fils:
        L.source.depot.fils.shutdown(cancel_futures=True)
    return (L.source.compte['vagues'], [x.tolist() if hasattr(x, 'tolist') else bytes(x) for b in range(n) for c in out[0][b] for x in c]) if entier else L.source.compte['vagues']


def test_un_bloc_faux_n_entre_pas_dans_le_cache(m, juste, monkeypatch):
    monkeypatch.setattr(po, 'ECART', -1)                         # chaque bloc dans sa demande, comme dans une grande édition
    po.installer(m.adresse, cle(juste))
    m.mal = MAL['bloc : un octet changé']
    dit(lire, m, juste)
    b = sqlite3.connect(ici('cache.sqlite'))
    for f, a, o in b.execute('SELECT fichier, debut, octets FROM blocs'):
        assert octets(juste, po.lire_racine(ici()).fichiers[f][0])[a:a + len(o)] == o
    b.close()
    m.remettre(None)
    assert lire(m, juste) <= 2


@pytest.mark.parametrize('contenu', [b'\x00' * 5000, b'pas une base' * 500, None])
def test_un_cache_illisible_est_refait(m, juste, contenu):
    po.installer(m.adresse, cle(juste))
    lire(m, juste)
    with open(ici('cache.sqlite'), 'r+b') as f:
        if contenu is None:                                      # une vraie base, abîmée au milieu
            f.seek(4096)
            f.write(b'\xff' * 20_000)
        else:
            f.truncate(0)
            f.write(contenu)
    lire(m, juste), lire(m, juste)
    m.remettre(None)
    assert lire(m, juste) == 0 and not m.journal


# ---------------------------------------------------------------- plusieurs programmes, un programme mort
def test_plusieurs_installent_ensemble(m, juste):
    for tour in range(6):
        po.EDITIONS, fautes = os.path.join(os.path.dirname(ici()), str(tour)), []

        def un():
            try:
                po.installer(m.adresse, cle(juste))
            except BaseException as e:
                fautes.append(repr(e) + ''.join(traceback.format_tb(e.__traceback__)[-3:]))
        fils = [threading.Thread(target=un) for _ in range(4)]
        [x.start() for x in fils], [x.join() for x in fils]
        assert not fautes and bons()


def test_un_programme_lent_garde_son_verrou(m, juste, monkeypatch):
    """Plus de deux minutes pour quatre morceaux de 8 Mo : une petite liaison. Il n'est pas mort."""
    monkeypatch.setattr(po, 'PLAGE_MAX', 1000)
    monkeypatch.setattr(po, 'DUREE', 30)
    m.mal = blocs(lambda x, d: x.fini.wait(0.4) and None)
    fautes = []

    def un():
        try:
            po.installer(m.adresse, cle(juste))
        except BaseException as e:
            fautes.append(repr(e) + ''.join(traceback.format_tb(e.__traceback__)[-3:]))
    premier, second = threading.Thread(target=un), threading.Thread(target=un)
    premier.start()
    while not [x for x in (os.listdir(ici()) if os.path.isdir(ici()) else []) if x.endswith('.verrou')]:
        time.sleep(0.01)
    vieux = threading.Event()

    def vieillir():                                              # chaque verrou, dès qu'il paraît, a l'air daté d'il y a deux minutes
        while not vieux.wait(0.01):
            for x in os.listdir(ici()):
                if x.endswith('.verrou'):
                    try:
                        os.utime(ici(x), (time.time() - 121,) * 2)
                    except OSError:
                        pass
    t = threading.Thread(target=vieillir, daemon=True)
    t.start()
    second.start()
    premier.join(), second.join()
    vieux.set(), t.join()
    morceaux = [(x[1], x[2]) for x in m.journal if '/signe/' in x[1] and 'racine' not in x[1]]
    assert not fautes and len(morceaux) == len(set(morceaux))


def test_un_verrou_d_un_programme_mort_ne_fait_pas_attendre(m, juste):
    os.makedirs(ici())
    for x in po.Racine(octets(juste, 'racine.txt')).fichiers.values():
        open(ici(x[0] + '.verrou'), 'wb').close()
    en(8, po.installer, m.adresse, cle(juste))


def test_le_verrou_est_rendu_par_un_programme_tue(tmp_path):
    """Un vrai programme, tué net : le système rend son verrou, sans rien attendre."""
    f = str(tmp_path / 'x.verrou')
    p = subprocess.Popen([sys.executable, '-c', 'import sys, time; sys.path.insert(0, sys.argv[1]); import portable; v = portable.Verrou(sys.argv[2]); print(v.prendre(), flush=True); time.sleep(100)',
                          os.path.dirname(po.__file__), f], stdout=subprocess.PIPE)
    try:
        assert p.stdout.readline().strip() == b'True'
        moi, autre = po.Verrou(f), po.Verrou(f)
        assert not moi.prendre() and not moi.prendre()
    finally:
        p.kill()
        p.communicate()
    fin = time.monotonic() + 5
    while not moi.prendre():
        assert time.monotonic() < fin
        time.sleep(0.01)
    assert not autre.prendre()                                   # et il tient entre deux fils du même programme
    moi.rendre()
    assert not os.path.exists(f) and autre.prendre()
    autre.rendre()


def test_un_verrou_qui_ne_peut_pas_exister_se_dit(m, juste, monkeypatch):
    """Un dossier où l'on n'écrit pas : l'erreur du disque, pas « un autre programme le télécharge » sans fin. (Un dossier à la place du fichier donne la même erreur.)"""
    monkeypatch.setattr(po, 'time', types.SimpleNamespace(**{**vars(time), 'sleep': lambda s: None}))
    os.makedirs(ici('publications_00.bin.verrou'))
    with pytest.raises(OSError):
        en(8, po.installer, m.adresse, cle(juste))
    with pytest.raises(OSError):
        po.Verrou(os.path.join(po.EDITIONS, 'nulle part', 'x.verrou')).prendre()


def test_une_demande_la_ou_l_on_n_ecrit_pas(m, juste, monkeypatch):
    """Une demande qui doit mettre un fichier sur le disque : une phrase."""
    po.installer(m.adresse, cle(juste))
    x, loin = po.Source(ici(), po.Racine(octets(juste, 'racine.txt')).fichiers), None
    loin = next(k for k in x.fichiers if x.de_loin(k))
    monkeypatch.setattr(po, 'telecharger', lambda *a: (_ for _ in ()).throw(PermissionError(13, 'interdit', '/chez/jeanne/x.verrou')))
    p = dit(x.prendre, [loin])
    assert 'le disque refuse (interdit : x.verrou)' in p and 'jeanne' not in p


def test_un_verrou_pris_et_rendu_par_beaucoup(tmp_path):
    """Jamais deux à la fois, même quand le fichier disparaît et revient sans cesse."""
    f, dedans, vus, fautes = str(tmp_path / 'x.verrou'), [], [], []

    def un():
        try:
            for _ in range(40):
                v = po.Verrou(f)
                while not v.prendre():
                    time.sleep(0.001)
                dedans.append(1)
                vus.append(len(dedans))
                time.sleep(0.0005)
                dedans.pop()
                v.rendre()
        except BaseException as e:
            fautes.append(repr(e) + ''.join(traceback.format_tb(e.__traceback__)[-3:]))
    fils = [threading.Thread(target=un) for _ in range(8)]
    [x.start() for x in fils], [x.join() for x in fils]
    assert not fautes and vus == [1] * 320


# ---------------------------------------------------------------- ce qu'un menteur laisse derrière lui
def test_un_essai_manque_n_empeche_pas_la_bonne(m, juste, fausse):
    m.remettre(MAL['bloc : un octet changé'], fausse)
    dit(po.installer, m.adresse)
    m.remettre(None, juste)
    po.installer(m.adresse, cle(juste))
    assert bons()


def test_un_fichier_fini_d_un_autre_depot_est_recompare(m, juste, fausse):
    """La fausse a fini un fichier de la même taille avant d'être coupée."""
    m.remettre(None, fausse)
    po.installer(m.adresse)
    os.remove(ici('racine.txt'))
    shutil.copy(os.path.join(fausse, 'racine.txt'), ici('racine.recue'))
    m.remettre(None, juste)
    po.installer(m.adresse, cle(juste))
    assert bons()


def test_une_relecture_coupee_recommence(m, juste, fausse, monkeypatch):
    """La bonne commande est coupée pendant qu'elle compare ce qu'un menteur avait laissé : la fois d'après, elle compare encore."""
    m.remettre(None, fausse)
    po.installer(m.adresse)
    os.remove(ici('racine.txt'))
    m.remettre(None, juste)
    vrai, n = po.empreinte_fichier, []
    with monkeypatch.context() as mp:
        mp.setattr(po, 'empreinte_fichier', lambda f: vrai(f) if n.append(1) or len(n) < 2 else (_ for _ in ()).throw(KeyboardInterrupt()))
        with pytest.raises(KeyboardInterrupt):
            po.installer(m.adresse, cle(juste))
    assert n
    po.installer(m.adresse, cle(juste))
    assert bons()


def test_installer_repare_aussi_ce_qu_une_demande_a_mis_la(m, juste):
    """Un fichier hors de la petite base, mis sur le disque par une demande, puis abîmé : « installer » est ce que toutes les phrases conseillent."""
    po.installer(m.adresse, cle(juste))
    r = po.Racine(octets(juste, 'racine.txt'))
    nom = next(r.fichiers[k][0] for k in r.fichiers if k not in r.de_la_base())
    with open(ici(nom), 'wb') as f:
        f.write(b'\0' * r.fichiers[next(k for k in r.fichiers if r.fichiers[k][0] == nom)][1])
    assert not bons()
    po.installer(m.adresse, cle(juste))
    assert bons() and os.path.exists(ici(nom)) and os.path.exists(ici('origine.json'))


def test_plusieurs_reparent_ensemble(m, juste):
    po.installer(m.adresse, cle(juste))
    noms = [x for x in os.listdir(ici()) if x.endswith('.bin')]
    for tour in range(6):
        for x in noms:
            o = bytearray(octets(ici(x)))
            o[len(o) // 2] ^= 1
            with open(ici(x), 'wb') as f:
                f.write(o)
        fautes = []

        def un():
            try:
                po.installer(m.adresse, cle(juste))
            except BaseException as e:
                fautes.append(repr(e) + ''.join(traceback.format_tb(e.__traceback__)[-3:]))
        fils = [threading.Thread(target=un) for _ in range(4)]
        [x.start() for x in fils], [x.join() for x in fils]
        assert not fautes and bons()


def test_qui_attend_un_fichier_ne_le_relit_pas(m, juste, monkeypatch):
    """Windows ne remplace pas un fichier qu'un autre programme tient ouvert : seul celui qui a le verrou relit. Et un fichier neuf, comparé avant de recevoir son nom, ne
    l'est pas une seconde fois : l'édition entière, c'est 82 Go."""
    prendre, rendre, vraie, a_qui, relus, sans, fautes = po.Verrou.prendre, po.Verrou.rendre, po.empreinte_fichier, {}, [], [], []

    def pris(v):
        x = prendre(v)
        if x:
            a_qui[v.chemin] = threading.get_ident()
        return x

    def rendu(v):
        a_qui.pop(v.chemin, None)
        rendre(v)

    def relire(f):
        if f.endswith('.bin'):
            relus.append(f)
            if a_qui.get(f + '.verrou') != threading.get_ident():
                sans.append(f)
        return vraie(f)

    def un():
        try:
            po.installer(m.adresse, cle(juste), tout=True)
        except BaseException as e:
            fautes.append(repr(e) + ''.join(traceback.format_tb(e.__traceback__)[-3:]))
    monkeypatch.setattr(po.Verrou, 'prendre', pris)
    monkeypatch.setattr(po.Verrou, 'rendre', rendu)
    monkeypatch.setattr(po, 'empreinte_fichier', relire)
    un()
    assert not fautes and not relus and bons()
    relus.clear(), sans.clear()                                  # « bons » relit aussi
    for x in os.listdir(ici()):
        if x.endswith('.bin'):
            o = bytearray(octets(ici(x)))
            o[len(o) // 2] ^= 1
            with open(ici(x), 'wb') as f:
                f.write(o)
    m.mal = blocs(lambda x, d: x.fini.wait(0.1) and None)
    monkeypatch.setattr(po, 'DUREE', 30)
    fils = [threading.Thread(target=un) for _ in range(3)]
    [x.start() for x in fils], [x.join() for x in fils]
    assert not fautes and relus and not sans and bons()


@pytest.mark.parametrize('raison', ['un antivirus le tient', 'un autre programme le compare'])
def test_un_fichier_pas_compare_le_sera_la_fois_d_apres(m, juste, monkeypatch, raison):
    """Un menteur a laissé un fichier de la bonne taille. La bonne commande n'a pu ni l'ôter ni le comparer, puis elle est coupée : la suivante ne le croit pas."""
    os.makedirs(ici())
    with open(ici('publications_00.bin'), 'wb') as f:
        f.write(bytes(os.path.getsize(os.path.join(juste, 'publications_00.bin'))))
    v, vrai = po.Verrou(ici('publications_00.bin.verrou')), po.retirer
    with monkeypatch.context() as mp:
        mp.setattr(po, 'telecharger', lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
        if raison == 'un antivirus le tient':
            mp.setattr(po, 'retirer', lambda f: None if f.endswith('publications_00.bin') else vrai(f))
        else:
            assert v.prendre()
        with pytest.raises(KeyboardInterrupt):
            po.installer(m.adresse, cle(juste))
    if v.f:
        v.rendre()
    assert os.path.exists(ici('publications_00.bin'))
    po.installer(m.adresse, cle(juste))
    assert bons()


@pytest.mark.parametrize('deja', [False, True], ids=['pendant', 'avant'])
def test_ce_qu_un_autre_programme_a_mis_la_est_compare(m, juste, deja):
    """Il téléchargeait une autre édition du même nom : la même taille, d'autres octets. Posé avant ou pendant cette installation-ci, il est comparé dès que l'autre a fini."""
    os.makedirs(ici())
    v, taille = po.Verrou(ici('publications_00.bin.verrou')), os.path.getsize(os.path.join(juste, 'publications_00.bin'))
    assert v.prendre()
    t = threading.Thread(target=po.installer, args=(m.adresse, cle(juste)), daemon=True)
    for x in (deja, not deja):
        if x:
            with open(ici('publications_00.bin'), 'wb') as f:
                f.write(bytes(taille))
        else:
            t.start()
            time.sleep(1)
    v.rendre()
    t.join(20)
    assert not t.is_alive() and bons()


def test_une_table_des_sources_sans_ses_champs():
    with pytest.raises(po.LectureImpossible, match='sources'):
        po.controler_sources(types.SimpleNamespace(valeurs={}, tables={}), {})


def test_un_debut_faux_ne_coute_qu_une_commande(m, juste):
    os.makedirs(ici())
    with open(ici('publications_00.bin.recu'), 'wb') as f:
        f.write(bytes(500))
    po.installer(m.adresse, cle(juste))
    assert bons()


# ---------------------------------------------------------------- un refus retenu
JOUR = 86_400


@pytest.mark.parametrize('faute, duree', [('403 partout', JOUR), ('401 partout', JOUR), ('403 Retry-After 60', 60), ('401 Retry-After 100000', JOUR), ('403 Retry-After, un texte', JOUR), ('429 Retry-After 3600', 3600), ('429 sans Retry-After', 3600), ('503 sans Retry-After', 3600), ('en date', 7200),
                                          ('429 Retry-After 100000', JOUR), ('429 Retry-After, un texte', 3600)])
def test_un_refus_est_retenu_d_un_programme_a_l_autre(m, juste, faute, duree):
    """Le temps que le dépôt demande, un jour au plus ; une heure s'il n'en dit rien ; un jour pour un refus net qui ne dit pas combien. Un succès efface tout."""
    fautes = {**MAL, 'en date': refuse(429, Retry_After=email.utils.formatdate(time.time() + 7200, usegmt=True)), '429 Retry-After 100000': refuse(429, Retry_After='100000'),
              '403 Retry-After 60': refuse(403, Retry_After='60'), '401 Retry-After 100000': refuse(401, Retry_After='100000'), '403 Retry-After, un texte': refuse(403, Retry_After='60 s')}
    carnet = os.path.join(po.EDITIONS, 'refus.json')

    def note():
        with open(carnet, encoding='utf-8') as f:
            x = json.load(f)
        assert list(x) == [m.adresse + '/']
        return x[m.adresse + '/']
    po.installer(m.adresse, cle(juste))
    m.remettre(fautes[faute])
    premier = json.loads(dit(lire, m, juste))
    n = len(m.journal)
    assert n == len({x[1] for x in m.journal}) > 0               # chaque fichier demandé une fois au plus
    assert abs(note()['jusqua'] - time.time() - duree) < 5 and abs(premier['jusqua'] - note()['jusqua']) <= 1 and 'Rien ne lui est redemandé avant le ' in premier['erreur']
    for _ in range(3):
        assert json.loads(dit(lire, m, juste)) == premier
    with pytest.raises(po.InstallationImpossible) as e:          # l'installation, un autre programme : elle ne demande rien non plus, et porte la même heure
        po.installer(m.adresse, cle(juste), True)
    assert len(m.journal) == n and e.value.jusqua == premier['jusqua'] and str(e.value) == premier['erreur']
    x = note()                                                   # l'heure passe, il refuse encore : une heure au moins
    po.ecrire(carnet, po.en_json({m.adresse + '/': {**x, 'jusqua': time.time() - 1}}))
    dit(lire, m, juste)
    assert len(m.journal) > n and abs(note()['jusqua'] - time.time() - max(duree, 3600)) < 5
    po.ecrire(carnet, po.en_json({m.adresse + '/': {**x, 'jusqua': time.time() - 1}, 'https://ailleurs.example.org/': {'jusqua': time.time() + 50, 'texte': 'x'}}))
    m.remettre(None)                                             # l'heure passe, il répond : oublié ; le refus d'un autre dépôt, non
    lire(m, juste)
    with open(carnet, encoding='utf-8') as f:
        assert list(json.load(f)) == ['https://ailleurs.example.org/']


def passer(dans=-1):
    """L'heure du refus est passée."""
    f = os.path.join(po.EDITIONS, 'refus.json')
    with open(f, encoding='utf-8') as x:
        c = json.load(x)
    po.ecrire(f, po.en_json({k: {**v, 'jusqua': time.time() + dans} for k, v in c.items()}))


def sans_cache():
    """Vidé, sans quoi la lecture d'après ne demanderait plus rien au dépôt."""
    b = sqlite3.connect(ici('cache.sqlite'))
    with b:
        b.execute('DELETE FROM blocs')
    b.close()


def reste():
    with open(os.path.join(po.EDITIONS, 'refus.json'), encoding='utf-8') as f:
        x, = json.load(f).values()
    return round(x['jusqua'] - time.time(), -1)


@pytest.mark.parametrize('code', [401, 403, 429, 503])
def test_l_echelle_des_refus(m, juste, code, monkeypatch):
    """Trop vite : le temps demandé ; deux fois de suite, une heure ; trois fois, un jour. Une lecture réussie entre deux, et l'on repart du début. Chaque lecture est ici un autre programme."""
    monkeypatch.setattr(po, 'ATTENTE', 0)                        # l'attente sur place a son essai, plus bas
    po.installer(m.adresse, cle(juste))
    non = refuse(code, Retry_After='60')
    for duree in (60, 3600, JOUR, JOUR):
        m.remettre(non)
        dit(lire, m, juste)
        assert reste() == duree and 0 < len(m.journal) == len({x[1] for x in m.journal})
        passer()
    m.remettre(None)
    lire(m, juste)
    sans_cache()
    assert not os.path.exists(os.path.join(po.EDITIONS, 'refus.json'))
    for duree in (60, 60):
        m.remettre(non)
        dit(lire, m, juste)
        assert reste() == duree
        passer()
        m.remettre(None)
        lire(m, juste)
        sans_cache()
    m.remettre(refuse(code, Retry_After='7200'))                 # il demande plus d'une heure : c'est lui qui a raison
    for duree in (7200, 7200, JOUR):
        dit(lire, m, juste)
        assert reste() == duree
        passer()


def test_une_attente_sur_place_compte(m, juste):
    """Une seconde demandée, attendue, et il redit non : c'est la deuxième fois de suite. Au programme suivant, la troisième, sans attendre sur place."""
    po.installer(m.adresse, cle(juste))
    m.remettre(refuse(429, Retry_After='1'))
    dit(lire, m, juste)
    assert reste() == 3600
    passer()
    n = len(m.journal)
    dit(lire, m, juste)
    assert reste() == JOUR and len(m.journal) - n == len({x[1] for x in m.journal[n:]})


def test_des_refus_partis_ensemble_n_en_font_qu_un(m, monkeypatch):
    """Une seconde demandée ; les réponses des demandes déjà parties arrivent après. Ce n'est pas un refus qui revient."""
    monkeypatch.setattr(po, 'DUREE', 30)
    h = {'titres_00.bin': 0, 'liens_00.bin': 1.6, 'publications_00.bin': 2.4}

    def non(x, d):
        while len(x.journal) < 3:                                # la première ne reçoit son refus qu'une fois les trois parties
            x.fini.wait(0.01)
        return x.fini.wait(h[d.nom]) or x.reponse(d, 403, Retry_After='1')
    m.mal = non
    D = po.Depot(m.adresse)
    fils = [threading.Thread(target=dit, args=(D.plage, x, 0, 9)) for x in h]
    [x.start() for x in fils], [x.join() for x in fils]
    assert len(m.journal) == 3 and D._refus()[D.adresse]['fois'] == 1 and reste() == 0


def test_deux_programmes_ecrivent_le_carnet(m, monkeypatch):
    """Huit dépôts refusent au même instant : aucun refus n'est perdu."""
    vrai = po.lire_json
    monkeypatch.setattr(po, 'lire_json', lambda *a: (vrai(*a), time.sleep(0.02))[0])
    fils = [threading.Thread(target=dit, args=(po.Depot('https://d%d.example.org/x' % i)._refuser, 'non', 60, time.time())) for i in range(8)]
    [x.start() for x in fils], [x.join() for x in fils]
    assert len(vrai(po.EDITIONS, 'refus.json')) == 8 and os.listdir(po.EDITIONS) == ['refus.json']


def test_un_refus_en_train_de_s_ecrire_n_est_pas_oublie(m, monkeypatch):
    """Une autre demande regarde le carnet juste avant que le refus y soit : elle attend, puis le voit."""
    D, vrai, commence = po.Depot(m.adresse), po.ecrire, threading.Event()
    monkeypatch.setattr(po, 'ecrire', lambda *a: (commence.set(), time.sleep(0.5), vrai(*a)))
    t = threading.Thread(target=dit, args=(D._refuser, 'non', 60, time.time()))
    t.start()
    assert commence.wait(10)
    assert 'non. Rien ne lui est redemandé' in dit(D._retenu)
    t.join()
    assert D._tient(D.refuse)


def test_le_compte_des_refus_a_plusieurs_programmes(m):
    """Un autre programme a réussi une lecture et remis le compte à zéro : le refus d'après est le premier. Et une lecture partie avant un refus ne l'efface pas."""
    D, avant = po.Depot(m.adresse), time.time()
    D.refuse = {'jusqua': avant - 1, 'texte': 'non', 'fois': 2}
    dit(D._refuser, 'non', 60, avant)
    assert D._refus()[D.adresse]['fois'] == 1 and reste() == 60
    passer()
    E = po.Depot(m.adresse)
    E._retenu()
    E._accepte(avant - 5)
    assert E._refus()[E.adresse]['fois'] == 1
    E._accepte(time.time())
    assert not os.path.exists(E.carnet)


def test_un_refus_des_la_racine_est_retenu(m, juste):
    m.mal = lambda x, d: x.reponse(d, 403)
    premier = dit(po.installer, m.adresse, cle(juste))
    n = len(m.journal)
    assert n == 1 and dit(po.installer, m.adresse, cle(juste)) == premier and len(m.journal) == n


@pytest.mark.parametrize('contenu', [b'', b'[]', b'{"ADR": 3}', b'{"ADR": {"jusqua": "demain", "texte": 1}}', b'{"ADR": {"jusqua": 9e99, "texte": "x"}}', b'{"ADR": {"jusqua": NaN, "texte": "x"}}', b'\xff'])
def test_un_carnet_illisible_ne_bloque_personne(m, juste, contenu):
    po.ecrire(os.path.join(po.EDITIONS, 'refus.json'), contenu.replace(b'ADR', m.adresse.encode() + b'/'))
    po.installer(m.adresse, cle(juste))
    assert bons()


def test_une_attente_courte_est_respectee_une_fois(m, juste):
    """Deux secondes demandées : attendues, puis il répond, et rien n'est retenu."""
    po.installer(m.adresse, cle(juste))
    non, oui, t0 = [], [], time.monotonic()

    def deux_secondes(x, d):
        t = time.monotonic() - t0
        if d.signe:
            (non if t < 1.5 else oui).append(t)
        return d.signe and t < 1.5 and x.reponse(d, 429, Retry_After='2')
    m.remettre(deux_secondes)
    lire(m, juste)
    assert non and oui and min(oui) >= min(non) + 1.9 and not os.path.exists(os.path.join(po.EDITIONS, 'refus.json'))      # personne ne repart avant l'heure


# ---------------------------------------------------------------- l'empreinte, la racine
@pytest.mark.parametrize('empreinte', ['', 'abc', '0' * 31, '0' * 33, 'g' * 32, '0' * 64])
def test_une_empreinte_mal_ecrite_n_est_pas_sans_empreinte(m, empreinte):
    with pytest.raises(SystemExit):
        po.principal(['installer', m.adresse, '--empreinte', empreinte])
    assert not m.journal


def test_sans_empreinte_il_faut_l_ecrire_et_c_est_dit_avant(m, juste, capsys, monkeypatch):
    for args in ([], ['--sans-empreinte', '--empreinte', cle(juste)]):
        with pytest.raises(SystemExit) as e:
            po.principal(['installer', m.adresse, *args])
        assert e.value.code == 2 and '--sans-empreinte' in capsys.readouterr().err
    vus = []
    monkeypatch.setattr(po, 'installer', lambda *a: vus.append(''.join(capsys.readouterr())) or sys.exit('arrêt'))
    with pytest.raises(SystemExit, match='arrêt'):
        po.principal(['installer', m.adresse, '--sans-empreinte'])
    assert vus[0].startswith('Rien ne garantit cette édition') and not m.journal
    vus.clear()
    with pytest.raises(SystemExit, match='arrêt'):
        po.principal(['installer', m.adresse, '--empreinte', ' %s ' % cle(juste).upper()])
    assert vus == ['']


def test_une_racine_demesuree_ou_vide_est_refusee(m, juste, tmp_path):
    d = tmp_path / 'grosse'
    d.mkdir()
    (d / 'racine.txt').write_bytes(octets(juste, 'racine.txt') + b'page ' + b'0' * 32 + b'\n' + b'page %s\n' % (b'1' * 32) * 300_000)
    m.remettre(None, d)
    assert 'trop grosse' in dit(po.installer, m.adresse)
    m.remettre(MAL['racine : total annoncé nul'], juste)
    assert 'vide' in dit(po.installer, m.adresse)


def test_un_refus_est_retenu_meme_la_ou_l_on_n_ecrit_pas(m, juste, monkeypatch):
    po.installer(m.adresse, cle(juste))
    m.remettre(refuse(403))
    D = po.Depot(m.adresse)
    monkeypatch.setattr(po, 'ecrire', lambda *a: (_ for _ in ()).throw(PermissionError(13, 'non')))
    premier = dit(D.plage, 'titres_00.bin', 0, 9)
    assert dit(D.plage, 'titres_00.bin', 0, 9) == premier and len(m.journal) == 1

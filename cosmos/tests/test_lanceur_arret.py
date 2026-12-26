# -*- coding: utf-8 -*-
"""Un signal (Ctrl-C, terminal fermé, ordinateur qui s'éteint) tombe n'importe quand. Quel que soit l'instant : l'agent s'arrête avec tout ce qu'il a ouvert, le lanceur s'en va en un temps
borné, et rien ne reste écrit à moitié dans le dossier de la personne.

Aucun hasard ici : le signal est posé à un instant nommé, dans le vrai programme (POSE), un faux agent au travail (faux.py). Avant le 24/12/2026, le gestionnaire levait une exception là où le
programme en était : dans « fini.wait », elle laissait un verrou pris pour toujours ; dans un « __del__ », elle disparaissait. Le lanceur restait alors sourd, et l'agent au travail."""
import http.client
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_arrets import signaux_ordinaires, vivants  # noqa: F401
from test_lanceur_session import FAUX, LIMITES, depot, donner, morts, poser, pret, recu  # noqa: F401
import agents
import local
import locaux
import session

BORNE = 40                                                     # secondes : ce que le lanceur promet, dans tous les cas (principal, dans lanceur.py)

# Ouvre le vrai lanceur, comme « python lanceur.py », et fait tomber Ctrl-C dans le fil principal à l'instant voulu : quand telle fonction, de tel fichier, appelée depuis telle autre, commence
# (« call ») ou finit (« return »). « fil » : d'un autre fil, sans rien suivre ; « sourd » : pareil, et l'arrêt lui-même se bloque ; « clavier » : rien n'est posé, Ctrl-C viendra du dehors ; « encore » : comme « fil », puis un second quand « principal » a fini. Pas avant que le fichier « arme » existe. Un signal posé ainsi s'exécute là où l'interprète les regarde pour de bon : à l'entrée
# d'une fonction de Python, ou juste après l'appel d'une fonction écrite en C.
POSE = r'''import os, runpy, signal, sys, threading, time, webbrowser
quoi, arme, depot, lanceur = sys.argv[1:5]
sys.argv[:] = [lanceur, *sys.argv[5:]]
quand, nom, fichier, depuis = {'verrou_pris': ('return', '__enter__', 'threading.py', 'veiller'), 'verrou_rendu': ('return', '_release_save', 'threading.py', 'veiller'),
    'avale': ('call', '__del__', 'subprocess.py', 'veiller'), 'cle_a_moitie': ('call', 'dump', '__init__.py', 'principal'), 'encore': ('return', 'principal', 'lanceur.py', '<module>')}.get(quoi, ('', '', '', ''))
retenu = quoi == 'retenu'

def ouvrir(adresse):
    print(adresse, flush=True)
    while retenu:                                              # un navigateur qui garde la main tant qu'il est ouvert (la variable BROWSER, un navigateur de terminal)
        time.sleep(1000)
    return True
webbrowser.open = ouvrir

def depuis_la(cadre):
    while cadre and cadre.f_code.co_name != depuis and quoi != 'cle_a_moitie':      # celle-là, directement : Lanceur() écrit aussi
        cadre = cadre.f_back
    return cadre and cadre.f_code.co_name == depuis

def suivre(cadre, evenement, _):
    c = cadre.f_code
    if evenement == 'call' and c.co_name == 'principal' and c.co_filename == lanceur:
        if quoi == 'sourd':
            sys.modules['agents'].couper_courtes, cadre.f_globals['AU_PLUS'] = lambda: time.sleep(1000), 3
        cadre.f_globals.update(DEPOT=depot, navigateur=lambda: None if retenu else sys.executable)      # ce « navigateur » s'arrête aussitôt
    if evenement == quand and c.co_name == nom and os.path.basename(c.co_filename) == fichier and depuis_la(cadre.f_back) and os.path.exists(arme):
        sys.settrace(None)
        print('ENCORE' if quoi == 'encore' else 'SIGNAL', file=sys.stderr, flush=True)
        signal.raise_signal(signal.SIGINT)
    return suivre

def d_un_autre_fil():
    while not os.path.exists(arme):
        time.sleep(0.02)
    print('SIGNAL', file=sys.stderr, flush=True)
    os.kill(os.getpid(), signal.SIGINT) if os.name == 'posix' else signal.raise_signal(signal.SIGINT)
if quoi == 'clavier' and os.name == 'nt':
    import ctypes
    ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)      # lancés d'un script qui ignore Ctrl-C, nous l'ignorerions aussi
elif not nom or quoi == 'encore':
    threading.Thread(target=d_un_autre_fil, daemon=True).start()
sys.settrace(suivre)
runpy.run_path(lanceur, run_name='__main__')
'''


class Ouvert:
    """Le vrai lanceur, dans son propre programme, avec un signal posé."""

    def __init__(self, tmp_path, depot, quoi, *options, **k):
        self.arme, self.moi = tmp_path / 'arme', tmp_path / 'donnees' / 'lanceur'
        (tmp_path / 'pose.py').write_text(POSE, encoding='utf-8')
        os.makedirs(self.moi)
        (self.moi / 'reglages.json').write_text('{"averti": ["claude"]}')
        chemin = os.environ['PATH'] + (os.pathsep + os.environ['SystemRoot'] + r'\System32' if sys.platform == 'win32' else '')
        self.p = subprocess.Popen([sys.executable, '-B', str(tmp_path / 'pose.py'), quoi, str(self.arme), str(depot), os.path.abspath(la.__file__), '--donnees', str(tmp_path / 'donnees'), '--edition', str(tmp_path / 'aucune'), *options],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', env=dict(os.environ, PATH=chemin), **k)

    def demander(self, methode, chemin, corps=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        c.request(methode, chemin, json.dumps(corps) if corps is not None else None, {'Content-Type': 'application/json', 'X-Cosmos-Jeton': self.jeton, 'Origin': 'http://127.0.0.1:%d' % self.port})
        return json.loads(c.getresponse().read() or b'{}')

    def travailler(self, tmp_path):
        """La personne entre et lance un agent ; on rend la main quand il travaille."""
        adresse, self.jeton = self.p.stdout.readline().strip(), ''
        self.port, fin = int(re.search(r':(\d+)/', adresse)[1]), time.time() + 60
        self.jeton = self.demander('POST', '/api/entrer', {'billet': adresse.split('billet=')[1]})['jeton']
        while self.demander('GET', '/api/etat?vu=0')['limites']['phase'] != 'lu' and time.time() < fin:
            time.sleep(0.1)
        self.demander('POST', '/api/agir', {'action': 'partir', 'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}})
        while not (tmp_path / 'faux' / 'agents.txt').exists() and time.time() < fin:
            time.sleep(0.1)
        assert (tmp_path / 'faux' / 'agents.txt').exists()

    def coupe(self, borne=BORNE):
        """Pose le signal, puis attend la fin. (code de sortie ou « bloqué », secondes, ce que le programme a écrit dans ses erreurs)."""
        t = time.monotonic()
        self.arme.write_text('')
        try:
            code = self.p.wait(borne)
        except subprocess.TimeoutExpired:
            code = 'bloqué'
        duree = time.monotonic() - t
        self.p.kill()                                          # bloqué : le gardien (ou Windows) emmène l'agent, et l'essai ne laisse rien derrière lui
        dit = self.p.communicate(timeout=20)[1]
        assert dit.count('SIGNAL') == 1                        # tombé, et là où on le voulait
        return code, duree, dit


# ================================================================ un agent travaille, le signal tombe au pire instant
AVEC_ENFANT = r'''import os, runpy, subprocess, sys
if '--input-format' in sys.argv:                               # l'agent au travail, pas une question courte
    e = subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(1000)'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(%r, 'a') as f: f.write('enfant %%d\n' %% e.pid)
sys.argv[0] = %r
runpy.run_path(sys.argv[0], run_name='__main__')
'''


def donner_un_enfant(tmp_path):
    """Le faux agent ouvre un programme et ne l'attend jamais. rend le journal de ses numéros."""
    f, j = tmp_path / 'faux' / ('claude.cmd' if sys.platform == 'win32' else 'claude'), tmp_path / 'enfants.txt'
    (tmp_path / 'avec_enfant.py').write_text(AVEC_ENFANT % (str(j), FAUX), encoding='utf-8')
    avant = f.read_text()
    f.write_text(avant.replace(FAUX, str(tmp_path / 'avec_enfant.py')))
    assert f.read_text() != avant
    return j


@pytest.mark.parametrize('quoi', ['verrou_pris', 'verrou_rendu', 'retenu'])
def test_un_signal_arrete_l_agent_ou_qu_il_tombe(tmp_path, depot, quoi):
    """verrou_pris : le fil principal vient de prendre le verrou de « fini » ; son fil d'arrêt l'attendait pour toujours. verrou_rendu : il vient de le rendre pour dormir ; l'exception devenait une
    panne, et le reçu était perdu. retenu : le fil principal n'est pas dans sa boucle, un navigateur garde la main (bon aussi avant la correction, qui ne devait pas le perdre) ; et l'agent n'entend rien : il faut douze secondes pour le couper, et le reçu s'écrit quand même."""
    poser(tmp_path, claude={'limites': LIMITES, 'seance': {'tours': 100000, 'pause': 0.05, 'sourd': quoi == 'retenu'}})
    enfants = donner_un_enfant(tmp_path)
    o = Ouvert(tmp_path, depot, quoi, *([] if quoi == 'retenu' else ['--sans-fenetre']))
    try:
        o.travailler(tmp_path)
        assert len(vivants(enfants, 1)) == 1
    except BaseException:
        o.p.kill()
        raise
    code, duree, dit = o.coupe()
    assert (code, 'Traceback' in dit) == (0, False), (code, dit[-1500:])
    assert duree < BORNE and morts(tmp_path) and not vivants(enfants) and recu(tmp_path)['raison'] == 'fermee'


CTRL_C = '''import ctypes, sys, time
k = ctypes.WinDLL('kernel32')
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])): sys.exit('pas de console')
k.SetConsoleCtrlHandler(None, True)
if not k.GenerateConsoleCtrlEvent(0, 0): sys.exit('pas parti')
time.sleep(1)
'''


@pytest.mark.skipif(sys.platform != 'win32', reason='la console de Windows ; ailleurs, les essais du dessus passent par os.kill')
def test_le_vrai_ctrl_c_de_windows(tmp_path, depot):
    """La touche elle-même, dans la console du lanceur, pas « raise_signal ». L'agent a la sienne : elle ne lui arrive pas, c'est le lanceur qui l'arrête."""
    poser(tmp_path, claude={'limites': LIMITES, 'seance': {'tours': 100000, 'pause': 0.05}})
    enfants, cachee = donner_un_enfant(tmp_path), subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0)
    o = Ouvert(tmp_path, depot, 'clavier', '--sans-fenetre', creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=cachee)
    try:
        o.travailler(tmp_path)
        r = subprocess.run([sys.executable, '-c', CTRL_C, str(o.p.pid)], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=20)
        assert r.returncode == 0, r.stderr
        code = o.p.wait(BORNE)
    finally:
        o.p.kill()
        dit = o.p.communicate(timeout=20)[1]
    assert code == 0 and 'Traceback' not in dit and morts(tmp_path) and not vivants(enfants) and recu(tmp_path)['raison'] == 'fermee', (code, dit[-1500:])


# ================================================================ sans agent au travail
def test_quarante_secondes_quoi_qu_il_arrive(tmp_path):
    """L'arrêt lui-même ne finit jamais, dans le fil d'arrêt comme dans le fil principal : le programme s'en va quand même (ici au bout de 3 secondes, pour ne pas attendre)."""
    o = Ouvert(tmp_path, tmp_path, 'sourd', '--sans-fenetre')
    o.p.stdout.readline()                                      # ouvert : il a donné son adresse
    code, duree, dit = o.coupe(25)
    assert la.AU_PLUS == BORNE and code == 0 and 2 < duree < 25, (code, duree, dit[-1500:])


def test_un_signal_ne_se_perd_pas(tmp_path):
    """La fenêtre s'est fermée sans rien ouvrir, le fil principal lâche ce programme, et Python appelle son « __del__ ». Une exception levée là disparaît : le lanceur restait ouvert, et ignorait tous
    les Ctrl-C suivants."""
    o = Ouvert(tmp_path, tmp_path, 'avale')
    code, duree, dit = o.coupe(25)
    assert code == 0 and duree < 25 and 'Exception ignored' not in dit, (code, dit[-1500:])


def test_un_signal_de_plus_a_la_toute_fin(tmp_path):
    """Tout est rangé, le programme va sortir : un second Ctrl-C n'y lève rien."""
    o = Ouvert(tmp_path, tmp_path, 'encore', '--sans-fenetre')
    o.p.stdout.readline()
    code, _, dit = o.coupe(25)
    assert code == 0 and 'ENCORE' in dit and 'Traceback' not in dit, (code, dit[-1500:])


def test_rien_ne_reste_a_moitie(tmp_path):
    """Le signal tombe pendant que s'écrit le fichier qui porte la clé du lanceur. Son brouillon restait là, à moitié écrit, pour toujours."""
    o = Ouvert(tmp_path, tmp_path, 'cle_a_moitie', '--sans-fenetre')
    code, _, dit = o.coupe(25)
    assert code == 0 and sorted(os.listdir(o.moi)) == ['agents', 'reglages.json', 'vide'], dit[-1500:]


def test_le_signal_ne_leve_rien(monkeypatch):
    """Le fil principal continue là où il en était, même au milieu du module « threading », dont il tient alors un verrou ; l'arrêt se fait ailleurs, une fois."""
    vus, fait = [], threading.Event()
    avant = la.une_seule_fin(lambda: (vus.append(threading.get_ident()), fait.set()))
    try:
        with threading._active_limbo_lock:
            signal.raise_signal(signal.SIGINT)
            assert fait.wait(10)
        signal.raise_signal(signal.SIGINT)
        signal.raise_signal(signal.SIGTERM)
        time.sleep(0.2)
    finally:
        for signe, faire in avant.items():
            signal.signal(signe, faire)
    assert len(vus) == 1 and vus[0] != threading.get_ident()


@pytest.fixture
def ouvert_ensuite():
    """« principal » ferme la porte aux demandes courtes : elle se rouvre pour les essais qui suivent."""
    yield
    agents.FERME.clear()


def test_une_panne_du_lanceur_arrete_aussi_l_agent(tmp_path, monkeypatch, ouvert_ensuite):
    """Sous Windows, la boîte qui dit la panne attend un clic : l'agent continuait derrière."""
    arrets = []
    monkeypatch.setattr(la.Lanceur, 'arreter', lambda L: arrets.append(1))
    monkeypatch.setattr(la.Serveur, 'veiller', lambda s: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        la.principal(['--sans-fenetre', '--donnees', str(tmp_path / 'donnees')])
    assert arrets and not (tmp_path / 'donnees' / 'lanceur' / 'ouvert.json').exists()


# ================================================================ autour de la session
@pytest.mark.parametrize('ou', ['prochaine', 'ordre'])
def test_l_agent_ne_part_pas_apres_l_arret(tmp_path, depot, monkeypatch, ou):
    """L'arrêt tombe pendant le choix de la tâche, ou pendant que son ordre s'écrit. L'agent s'ouvrait quand même, et dépensait jusqu'à ce qu'on le coupe."""
    vrai = getattr(session.Session, ou)

    def puis_l_arret(self, *a):
        r = vrai(self, *a)
        L.arreter()
        return r
    monkeypatch.setattr(session.Session, ou, puis_l_arret)
    L = pret(tmp_path, seance={'tours': 100000, 'pause': 0.05})
    donner(L, 'part', 5)
    r = recu(tmp_path)
    assert not (tmp_path / 'faux' / 'agents.txt').exists() and (r['raison'], r['jetons'], r['faites']) == ('fermee', 0, [])


def test_la_session_finit_au_meme_instant(tmp_path, monkeypatch):
    """Elle est là quand l'arrêt la cherche, et plus là quand il lui parle : l'arrêt va au bout quand même."""
    L, arrets = la.Lanceur(str(tmp_path / 'donnees')), []

    class Session:
        arreter = staticmethod(arrets.append)
    la_encore = [Session]
    monkeypatch.setattr(la.Lanceur, 'session', property(lambda self: la_encore.pop() if la_encore else None), raising=False)
    L.arreter()
    assert arrets == ['fermee'] and L.fini.is_set()


def test_un_examen_coupe_n_emporte_pas_les_autres(tmp_path, monkeypatch):
    """L'examen d'un modèle local s'écrit dans un fil que personne n'attend à la fermeture. Coupé au milieu, il laissait un fichier à moitié : tous les examens étaient à repasser."""
    L, f, a, b = la.Lanceur(str(tmp_path / 'donnees')), tmp_path / 'donnees' / 'lanceur' / 'essais.json', 'a' * 64, 'b' * 64
    f.write_text(json.dumps({a: {'version': 0}}))
    L.essais = {a: {'version': 0}}
    L.etat['agent'] = {'phase': 'trouve', 'cle': 'local', 'famille': 'local', 'modele': '1/x'}
    monkeypatch.setattr(locaux, 'empreinte', lambda m: b)
    monkeypatch.setattr(local, 'epreuve', lambda *x: {'version': 0})
    vrai, au_milieu = json.dump, []

    def lentement(o, x, **k):
        x.write('{"')
        x.flush()
        au_milieu.append(f.read_text())                        # ce qui resterait si le programme s'arrêtait là
        x.seek(0)
        vrai(o, x, **k)
    monkeypatch.setattr(la.json, 'dump', lentement)
    L.essayer()
    assert list(map(json.loads, au_milieu)) == [{a: {'version': 0}}] and set(json.loads(f.read_text())) == {a, b}


# ================================================================ les demandes courtes à l'agent : son abonnement, son pourcentage
LENT = '''import os, sys, time
with open(%r, 'a') as f: f.write('%%s %%d\\n' %% (sys.argv[1].strip('-'), os.getpid()))
if sys.argv[1:] == ['--version']: print('2.0.0')
elif sys.argv[1:2] == ['auth']: print('{"loggedIn": true, "authMethod": "claude.ai"}')
else: time.sleep(100)
'''


@pytest.fixture
def lent(tmp_path):
    """Un « claude » qui ne répond jamais à « /usage ». rend le journal de ses numéros."""
    d, j = tmp_path / 'faux', tmp_path / 'numeros.txt'
    d.mkdir()
    (d / 'lent.py').write_text(LENT % str(j), encoding='utf-8')
    if sys.platform == 'win32':
        (d / 'claude.cmd').write_text('@"%s" -B "%s" %%*\n' % (sys.executable, d / 'lent.py'))
    else:
        (d / 'claude').write_text('#!/bin/sh\nexec "%s" -B "%s" "$@"\n' % (sys.executable, d / 'lent.py'))
        (d / 'claude').chmod(0o700)
    return j


def test_une_question_a_l_agent_ne_survit_pas(tmp_path, lent):
    """Le lanceur demande son pourcentage à l'outil de la personne : vingt-cinq secondes, coupé au premier signe de dépense. Fermé pendant ce temps, il laissait l'outil seul, sans garde."""
    o, fin = Ouvert(tmp_path, tmp_path, 'fil', '--sans-fenetre'), time.time() + 60
    while not (lent.exists() and 'p ' in lent.read_text()) and time.time() < fin:
        time.sleep(0.05)
    code, _, dit = o.coupe(25)
    assert code == 0 and 'p ' in lent.read_text() and not vivants(lent), dit[-1500:]


def test_aucune_question_apres_la_fermeture(tmp_path, lent, ouvert_ensuite):
    """Un fil passe d'une question à la suivante juste après que tout a été coupé : celle-là ne part pas, ni même un envoi."""
    agents.couper_courtes()
    for k in ({}, {'jusqu_au_bout': True}):
        assert agents.demander([*agents.places('claude'), '-p'], str(tmp_path), 5, **k) == (None, '') and not lent.exists()
    la.Lanceur(str(tmp_path / 'donnees'))
    code, dit = agents.demander([*agents.places('claude'), '--version'], str(tmp_path), 60)
    assert (code, dit.strip()) == (0, '2.0.0') and not agents.COURTES      # un lanceur neuf rouvre la porte. strip : sous Windows, la fin de ligne d'un programme a deux signes


@pytest.mark.parametrize('envoi', [False, True])
def test_la_fermeture_tombe_pendant_l_ouverture(tmp_path, lent, monkeypatch, ouvert_ensuite, envoi):
    """Le programme existe, et n'est pas encore noté parmi les demandes courtes. La question est coupée quand même (sous Windows elle dort encore : elle n'a rien demandé) ; un envoi parti va au bout."""
    nom = '_lier' if sys.platform == 'win32' else '_Groupe'
    vrai, debut = getattr(agents, nom), time.monotonic()
    monkeypatch.setattr(agents, nom, lambda *a: (vrai(*a), agents.couper_courtes())[0])
    code, dit = agents.demander([*agents.places('claude'), '--version' if envoi else '-p'], str(tmp_path), 60, jusqu_au_bout=envoi)
    assert (code, dit.strip()) == ((0, '2.0.0') if envoi else (None, '')) and not agents.COURTES and time.monotonic() - debut < 30
    assert envoi or not (lent.exists() and (sys.platform == 'win32' or vivants(lent)))


LECTURES = '''import os, sys, time
adresse = next(x for x in sys.argv if x.startswith('repos/'))
with open(%r, 'a') as f: f.write('%%s %%d\\n' %% (adresse, os.getpid()))
if adresse.endswith(%r): time.sleep(100)
print(0)
'''


@pytest.mark.parametrize('muette, parties', [('/issues', 1), ('/issues/comments', 2)])
def test_les_lectures_de_la_communaute_ne_survivent_pas(tmp_path, ouvert_ensuite, muette, parties):
    """Combien de personnes travaillent : la page le demande à « gh », en deux lectures, l'une après l'autre. Celle qui attend est coupée, l'autre ne part pas, et plus aucune ensuite."""
    d, j = tmp_path / 'faux', tmp_path / 'numeros.txt'
    d.mkdir()
    (d / 'gh.py').write_text(LECTURES % (str(j), muette), encoding='utf-8')
    if sys.platform == 'win32':
        (d / 'gh.cmd').write_text('@"%s" -B "%s" %%*\n' % (sys.executable, d / 'gh.py'))
    else:
        (d / 'gh').write_text('#!/bin/sh\nexec "%s" -B "%s" "$@"\n' % (sys.executable, d / 'gh.py'))
        (d / 'gh').chmod(0o700)
    L, fin = la.Lanceur(str(tmp_path / 'donnees')), time.time() + 30
    L.source, L.etat['github'] = 'une-equipe/cosmos', {'phase': 'relie', 'compte': 'Une-Personne'}
    lues = lambda: [l.split()[0] for l in j.read_text().splitlines()] if j.exists() else []
    t = threading.Thread(target=L.regarder_actifs, daemon=True)
    t.start()
    while len(lues()) < parties and t.is_alive() and time.time() < fin:
        time.sleep(0.02)
    assert len(vivants(j, 1)) == 1
    agents.couper_courtes()
    t.join(10)
    assert not t.is_alive() and not vivants(j) and not agents.COURTES
    L.memoire.tout = {}                                        # même si l'heure de repos ne la retenait pas
    L.regarder_actifs()
    assert lues() == ['repos/une-equipe/cosmos/issues', 'repos/une-equipe/cosmos/issues/comments'][:parties] and L.etat['actifs'].get('nombre') is None


def test_l_agent_n_est_pas_une_question_courte(tmp_path, ouvert_ensuite):
    """La fermeture lui demande de finir et attend son compte (session) ; coupé net avec les questions courtes, il le perdrait."""
    ps = [agents.ouvrir([sys.executable, '-c', 'import time; time.sleep(100)'], str(tmp_path), avec_nous=True)]
    try:
        agents.couper_courtes()
        ps.append(agents.ouvrir([sys.executable, '-c', 'import time; time.sleep(100)'], str(tmp_path), avec_nous=True))
        assert [p.poll() for p in ps] == [None, None]
    finally:
        for p in ps:
            agents.fermer(p)


def test_ce_qu_une_question_finie_a_laisse_continue(tmp_path, ouvert_ensuite):
    """L'outil de la personne a répondu, et sa mise à jour tourne derrière lui : la fermeture n'y touche pas."""
    j = tmp_path / 'enfants.txt'
    p = agents.ouvrir([sys.executable, '-c', "import subprocess, sys; e = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(100)'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL); open(sys.argv[1], 'w').write('enfant %d' % e.pid)", str(j)], str(tmp_path))
    try:
        p.wait(30)
        assert p in agents.COURTES
        agents.couper_courtes()
        time.sleep(0.5)
        assert len(vivants(j, 1)) == 1
    finally:
        agents.arreter(p)
        agents.fermer(p)
    assert not vivants(j)


@pytest.mark.skipif(sys.platform != 'win32', reason='un programme créé endormi, puis réveillé : seulement sous Windows')
def test_une_question_qui_ne_se_reveille_pas(tmp_path, monkeypatch):
    """Elle ne part pas, et ne reste pas dans la liste de celles à couper."""
    monkeypatch.setattr(agents, '_reveiller', lambda p: 1)
    assert agents.demander([sys.executable, '-c', 'pass'], str(tmp_path), 5) == (None, '') and not agents.COURTES


def test_un_envoi_parti_va_au_bout(tmp_path, lent, ouvert_ensuite):
    """Un ticket à moitié déposé serait pire : la fermeture ne coupe pas « gh »."""
    rendu, fin = [], time.time() + 30
    t = threading.Thread(target=lambda: rendu.append(agents.demander([*agents.places('claude'), '-p'], str(tmp_path), 3, jusqu_au_bout=True)), daemon=True)
    t.start()
    while not (lent.exists() and 'p ' in lent.read_text()) and t.is_alive() and time.time() < fin:
        time.sleep(0.02)
    agents.couper_courtes()
    assert lent.exists() and len(vivants(lent, 1)) == 1
    t.join(20)
    assert rendu == [(None, '')] and not vivants(lent)


def test_seul_un_envoi_va_au_bout():
    """Rien d'autre que ce qui s'écrit chez GitHub ne continue après la fermeture : les deux textes d'un ticket, et la fin d'une réservation (coupée, elle resterait ouverte et dirait qu'on travaille encore)."""
    d = os.path.dirname(os.path.abspath(la.__file__))
    l = [x for f in sorted(os.listdir(d)) if f.endswith('.py') for x in open(os.path.join(d, f), encoding='utf-8') if re.search(r'jusqu_au_bout\s*=\s*True', x)]
    assert [re.search(r"'issue', '(\w+)'", x)[1] for x in l] == ['create', 'comment', 'close']

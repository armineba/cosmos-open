# -*- coding: utf-8 -*-
"""Réglages communs des tests : processeur seul, sans réseau, et rien n'est jamais écrit dans brut/.

Données d'essai (lecture seule) : brut/_cosmos/moteur_essai à côté du dépôt, ou le dossier donné par la variable
d'environnement COSMOS_BRUT. Un test qui en a besoin prend la fixture « moteur_essai » : il est sauté, avec la raison,
si elles n'existent pas sur cette machine.

Défauts connus : un test « test_defaut_… » marqué xfail décrit le comportement CORRECT d'un défaut trouvé à la relecture, avec
sa raison. Il compte « xfailed » tant que le défaut est là, « xpassed » une fois réparé : enlever alors sa marque, pour que
le défaut ne puisse plus revenir. Les voir : pytest -rxX ; les juger comme des tests ordinaires : pytest --runxfail.

Réseau : garde_reseau/sitecustomize.py refuse et compte tout ce qui veut sortir de cette machine, ici et dans les programmes
Python lancés par les essais ; sources_monde/garde_essais.js fait de même pour node. Un essai qui a voulu sortir échoue, même
si le code essayé avale l'erreur ; un programme lancé par un essai qui a voulu sortir fait finir pytest en échec, avec la liste.

Mandataire (« proxy ») de cette machine : il porterait dehors ce qu'on lui demande, sur 127.0.0.1. Trois barrages :
- les ports où un autre programme écoute déjà au départ de pytest, et ceux que nomment les réglages de mandataire, sont fermés
  à Python et à node, où qu'ils aient trouvé l'adresse ;
- les variables de mandataire de la machine sont retirées ;
- à leur place, HTTP_PROXY, HTTPS_PROXY et ALL_PROXY mènent au relais du garde, ici même : il compte l'hôte demandé et
  raccroche. C'est ce qui arrête les programmes qui ne sont ni Python ni node (DuckDB, curl…). git, qui peut avoir son propre
  réglage, n'a droit qu'aux dépôts de cette machine : il refuse le reste avec une phrase, sans que ce soit compté.
Un essai peut poser HTTPS_PROXY lui-même, vers un faux mandataire à lui : il sert, comme avant.
"""
import importlib.util
import json
import os
import shutil
import socketserver
import subprocess
import sys
import threading
from urllib.parse import urlsplit

import pytest

for nom, valeur in {'CUDA_VISIBLE_DEVICES': '-1', 'HF_HUB_OFFLINE': '1', 'OMP_NUM_THREADS': '2', 'OPENBLAS_NUM_THREADS': '2',
                    'MKL_NUM_THREADS': '2', 'PYTHONIOENCODING': 'utf-8'}.items():
    os.environ[nom] = valeur                                   # avant tout import de numpy ou de torch

TESTS = os.path.dirname(os.path.abspath(__file__))
COSMOS = os.path.dirname(TESTS)
RACINE = os.path.dirname(COSMOS)
sys.path.insert(0, COSMOS)
sys.path.insert(1, RACINE)


# ---------------------------------------------------------------- rien ne sort de cette machine
GARDE = os.path.join(TESTS, 'garde_reseau')
GARDE_NODE = os.path.join(RACINE, 'sources_monde', 'garde_essais.js')
HORS_ESSAI, ENFANTS = [], []                                   # les refus : entre deux essais ; dans les programmes lancés par un essai
JOURNAUX = {}                                                  # fichier où ces programmes écrivent -> nombre de lignes déjà lues


def ouvrir_relais(g):
    """Le relais du garde → son adresse. Il compte avant de raccrocher : quand l'appelant voit l'erreur, le compte est fait."""
    class Refus(socketserver.StreamRequestHandler):
        timeout = 10

        def handle(self):
            try:
                cible = self.rfile.readline(9999).decode('latin-1').split()[1]           # « GET http://hôte/… » ou « CONNECT hôte:443 »
                hote = urlsplit(cible if '://' in cible else '//' + cible).hostname
            except (IndexError, ValueError, OSError):
                hote = 'demande illisible au relais'
            if not g.ici(hote):
                g._compter('connexion', hote)

    class Relais(socketserver.ThreadingTCPServer):
        daemon_threads, request_queue_size = True, 128
    s = Relais(('127.0.0.1', 0), Refus)
    threading.Thread(target=s.serve_forever, daemon=True, name='relais du garde').start()
    return 'http://127.0.0.1:%d' % s.server_address[1]


def poser_garde():
    """Le garde, posé dans ce programme et transmis par l'environnement à ceux qu'il lance."""
    g = sys.modules.get('sitecustomize')                       # déjà chargé au démarrage quand pytest est lui-même lancé par un essai
    if not hasattr(g, 'TENTATIVES'):
        spec = importlib.util.spec_from_file_location('garde_reseau', os.path.join(GARDE, 'sitecustomize.py'))
        g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(g)
    g.MAITRE = os.getpid()
    g.FERMES = g._lire_ports()                                 # la liste de celui qui nous lance, quand pytest est lui-même lancé par un essai
    if g.FERMES is None:
        vus = g.a_l_ecoute()
        if vus is None:
            print('garde du réseau : cette machine ne dit pas quels ports écoutent ; seuls sont fermés ceux que nomment les réglages de mandataire', file=sys.stderr)
        g.FERMES = g.nommes() | (vus or set())
    for k in [k for k in os.environ if k.lower().endswith('proxy')]:
        del os.environ[k]
    relais = ouvrir_relais(g)
    os.environ.update(HTTP_PROXY=relais, HTTPS_PROXY=relais, ALL_PROXY=relais, NO_PROXY=g.SANS_RELAIS, GARDE_RESEAU_RELAIS=relais, GIT_ALLOW_PROTOCOL='file')
    avant = os.environ.get('PYTHONPATH')
    os.environ['PYTHONPATH'] = os.pathsep.join([GARDE] + [p for p in (avant.split(os.pathsep) if avant else []) if p != GARDE])
    sys.path.insert(2, GARDE)                                  # pour l'essai qui donne sys.path à un programme
    if 'garde_essais.js' not in os.environ.get('NODE_OPTIONS', ''):         # déjà là dans le pytest qu'un essai lance sur un petit clone
        if not os.path.isfile(GARDE_NODE):
            raise RuntimeError('%s manque : les programmes node lancés par les essais ne seraient pas gardés' % GARDE_NODE)
        charge = '--require ' + json.dumps(GARDE_NODE.replace('\\', '/'), ensure_ascii=False)
        os.environ['NODE_OPTIONS'] = (os.environ.get('NODE_OPTIONS', '') + ' ' + charge).strip()
    return g


G = poser_garde()


@pytest.hookimpl(trylast=True)                                 # après pytest, qui prépare là son dossier temporaire
def pytest_configure(config):
    d = config._tmp_path_factory.mktemp('garde_reseau')
    for variable, nom in (('GARDE_RESEAU_JOURNAL', 'python.txt'), ('GARDE_ESSAIS', 'node.txt')):
        (d / nom).write_text('', encoding='utf-8')
        os.environ[variable] = str(d / nom)
        JOURNAUX[str(d / nom)] = 0
    (d / 'ports.txt').write_text(''.join('%d\n' % p for p in sorted(G.FERMES)), encoding='utf-8')
    (d / '.curlrc').write_text('proxy = "%s"\nnoproxy = "%s"\n' % (os.environ['GARDE_RESEAU_RELAIS'], G.SANS_RELAIS), encoding='utf-8')
    os.environ.update(GARDE_RESEAU_PORTS=str(d / 'ports.txt'), CURL_HOME=str(d))              # le .curlrc de la personne peut nommer un mandataire


def relever_enfants(essai):
    """Ce que les programmes lancés ont écrit depuis le dernier relevé. Python dit pendant quel essai ; node, non : c'est celui qui finit."""
    for f in JOURNAUX:
        with open(f, encoding='utf-8', errors='replace') as h:
            lignes = h.read().splitlines()
        for ligne in lignes[JOURNAUX[f]:]:
            if f.endswith('python.txt'):
                pendant, quoi, programme = (ligne.split('\t') + ['', ''])[:3]
                ENFANTS.append('%s : %s (python %s)' % (pendant or essai, quoi, programme))
            else:
                ENFANTS.append('%s : connexion ou recherche de nom %s (node)' % (essai, ligne))
                G.ecrire('RESEAU_JOURNAL', 'node CONNEXION OU RECHERCHE DE NOM REFUSÉE %s (essai : %s)' % (ligne, essai))
        JOURNAUX[f] = len(lignes)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_protocol(item):
    HORS_ESSAI.extend(G.vider())                               # avant le premier essai : la lecture des fichiers d'essais
    relever_enfants('hors de tout essai')
    yield


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    """Un essai qui a voulu sortir échoue : réussi, sauté ou « xfail », rien ne l'excuse."""
    r = (yield).get_result()
    vues = G.vider()
    if vues:
        texte = 'garde du réseau : cet essai a voulu sortir de cette machine (%s)' % ' ; '.join(vues)
        if r.outcome == 'failed' and not hasattr(r, 'wasxfail'):
            r.sections.append(('garde du réseau', texte))
        else:
            r.outcome, r.longrepr = 'failed', texte
            r.__dict__.pop('wasxfail', None)
    if call.when == 'teardown':
        relever_enfants(item.nodeid)


@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish(session):
    HORS_ESSAI.extend(G.vider())
    relever_enfants('hors de tout essai')
    if (HORS_ESSAI or ENFANTS) and session.exitstatus in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED):
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter):
    if HORS_ESSAI or ENFANTS:
        terminalreporter.section('garde du réseau : pytest finit en échec', red=True, bold=True)
        for quoi in HORS_ESSAI:
            terminalreporter.line('hors de tout essai : ' + quoi)
        for quoi in ENFANTS:
            terminalreporter.line('programme lancé par un essai : ' + quoi)


@pytest.fixture
def garde():
    """Le garde posé dans ce programme. Un essai qui tente une sortie exprès reprend son compte avec garde.vider()."""
    return G


def dossier_brut():
    """Le dossier brut/ qui contient les données d'essai, ou None."""
    for d in (os.environ.get('COSMOS_BRUT'), os.path.join(RACINE, 'brut')):
        if d and os.path.isdir(os.path.join(d, '_cosmos', 'moteur_essai')):
            return os.path.abspath(d)
    return None


@pytest.fixture(scope='session')
def racine():
    return RACINE


@pytest.fixture(scope='session')
def moteur_essai():
    """Chemin de brut/_cosmos/moteur_essai (lecture seule)."""
    b = dossier_brut()
    if not b:
        pytest.skip('données d\'essai absentes (brut/_cosmos/moteur_essai)')
    return os.path.join(b, '_cosmos', 'moteur_essai')


@pytest.fixture
def node():
    """Lance un petit programme node : node(source, *arguments, dossier=None, env=None, duree=30) -> texte écrit sur la sortie."""
    if not shutil.which('node'):
        pytest.skip('node absent')

    def lancer(source, *arguments, dossier=None, env=None, duree=30):
        r = subprocess.run(['node', '-e', source, '--', *arguments], cwd=dossier or RACINE, env=dict(os.environ, **(env or {})),
                           capture_output=True, text=True, encoding='utf-8', timeout=duree)
        assert r.returncode == 0, r.stderr[-2000:]
        return r.stdout
    return lancer


class Chantier:
    """Une copie de travail du cosmos dans un dossier temporaire : les scripts calculent leurs chemins depuis leur propre
    dossier, donc tout ce qu'ils lisent et écrivent (data/, brut/…) reste dans cette copie."""

    def __init__(self, racine):
        self.racine = str(racine)
        self.cosmos = os.path.join(self.racine, 'cosmos')
        self.brut = os.path.join(self.racine, 'brut')
        self.cache = os.path.join(self.brut, '_cosmos')
        os.makedirs(self.cosmos)
        os.makedirs(self.cache)
        for f in os.listdir(COSMOS):
            if f.endswith(('.py', '.json')):
                shutil.copy(os.path.join(COSMOS, f), self.cosmos)

    def chemin(self, *morceaux):
        c = os.path.join(self.racine, *morceaux)
        os.makedirs(os.path.dirname(c), exist_ok=True)
        return c

    def importer(self, nom):
        """Le module de la copie (un module du même nom, pris ailleurs, est écarté)."""
        import importlib
        for m in list(sys.modules):
            f = getattr(sys.modules[m], '__file__', None) or ''
            if os.path.dirname(os.path.abspath(f)) == COSMOS and m != 'conftest':
                del sys.modules[m]
        sys.path.insert(0, self.cosmos)
        return importlib.import_module(nom)


@pytest.fixture(scope='module')
def chantier(tmp_path_factory):
    """Un Chantier partagé par les tests d'un fichier ; à la fin, l'état de Python est remis comme avant."""
    chemins, dossier, modules = list(sys.path), os.getcwd(), dict(sys.modules)
    c = Chantier(tmp_path_factory.mktemp('chantier'))
    yield c
    os.chdir(dossier)
    sys.path[:] = chemins
    for m in list(sys.modules):
        if (getattr(sys.modules[m], '__file__', None) or '').startswith(c.cosmos):
            del sys.modules[m]
    for m, module in modules.items():                          # ceux qu'« importer » a écartés : sinon un « import liens » plus
        sys.modules.setdefault(m, module)                      # tard en recharge un autre exemplaire que celui des tests

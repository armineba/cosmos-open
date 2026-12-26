# -*- coding: utf-8 -*-
"""Le bouton « METTRE À JOUR » : savoir qu'une version plus récente existe sans rien changer, et ne la prendre qu'après un clic, jamais pendant qu'un agent travaille.

Chaque essai porte la lettre de ce qu'il tient :
  [A] sans clic, aucun fichier de la copie ne change ;           [B] pendant une session, rien ne part ; demandée, elle part une seule fois, après ;
  [C] la question ne va qu'au dépôt d'edition.json, bien gardée ;  [D] pas de réponse, un refus, n'importe quoi : silence, et on attend le rendez-vous suivant ;
  [E] le bouton n'est là que s'il y a du nouveau ;               [F] ce que la page envoie est contrôlé ici ;          [R] le lanceur se rouvre, jamais deux à la fois.
Le « GitHub » de ces essais est un dépôt nu sur le disque, ou un petit site de cette machine : aucune demande ne sort."""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from test_lanceur import Fenetre, au_repos, la, sans_agent  # noqa: F401
from test_lanceur_communaute import horloge  # noqa: F401
from test_lanceur_maj import NODE, VERS, copie, g, la_bas, ouvert, reglages  # noqa: F401
from test_lanceur_relecture_2 import attendre_que
from test_lanceur_session import GIT, clone, depot, poser, pret  # noqa: F401
import maj

PAGE = os.path.join(os.path.dirname(os.path.abspath(la.__file__)), 'page')
RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(la.__file__))))
SEANCE = {'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}, 'agent': 'claude'}
WINDOWS = pytest.mark.skipif(sys.platform != 'win32', reason='le lanceur ne se rouvre seul que sous Windows')


def photo(dossier):
    """Chaque fichier, .git compris : sa date et ses octets."""
    r = {}
    for d, _, l in os.walk(dossier):
        for f in l:
            c = os.path.join(d, f)
            with open(c, 'rb') as x:
                r[os.path.relpath(c, dossier)] = os.stat(c).st_mtime_ns, hashlib.sha256(x.read()).hexdigest()
    return r


@pytest.fixture
def questions(monkeypatch):
    """Les questions posées en ligne : (la commande, son environnement)."""
    vues, vrai = [], maj.agents.demander

    def demander(c, dossier, duree, env=None, **k):
        if 'ls-remote' in c:
            vues.append((c, env))
        return vrai(c, dossier, duree, env, **k)
    monkeypatch.setattr(maj.agents, 'demander', demander)
    return vues


def au_travail(L, monkeypatch, recevoir=None):
    """Une session en cours, qu'on finit quand on veut ; et la liste des mises à jour parties, avec l'état de la session à cet instant."""
    fin, parties = threading.Event(), []

    def donner(*a):
        L.poser('session', phase='travaille', debut=time.time())
        assert fin.wait(20)
        L.poser('session', phase='finie', raison='fini', deposes=[{'genre': 'prob', 'titre': 'x'}])
    monkeypatch.setattr(L, 'donner', donner)
    monkeypatch.setattr(maj, 'recevoir', recevoir or (lambda *a: parties.append(L.etat['session']['phase']) or {'fichiers': 1, 'outils': False}))
    L.agir('partir', dict(SEANCE))
    assert attendre_que(lambda: L.etat['session']['phase'] == 'travaille')
    return fin, parties


# ================================================================ [A] une question, et rien d'autre
@pytest.mark.parametrize('prise', ['entière', 'à moitié'])
def test_la_question_ne_change_aucun_fichier(tmp_path, copie, prise):  # noqa: F811
    """[A] Le numéro là-bas n'est pas ici : on le sait, et la copie reste la même à l'octet et à la date près. Prise à moitié (« --filter »), git irait de lui-même chercher ce qui manque."""
    la_bas(copie, **{'README.md': 'neuf\n'})
    loin = g(copie.parent / 'quelqu_un', 'rev-parse', 'HEAD')
    if prise == 'à moitié':
        g(copie.parent / 'monde' / 'une-personne' / 'cosmos.git', 'config', 'uploadpack.allowAnySHA1InWant', 'true')
        g(copie.parent / 'monde' / 'une-personne' / 'cosmos.git', 'config', 'uploadpack.allowFilter', 'true')
        for cle, valeur in (('core.repositoryFormatVersion', '1'), ('extensions.partialClone', 'origin'), ('remote.origin.promisor', 'true'), ('remote.origin.partialCloneFilter', 'blob:none')):
            g(copie, 'config', cle, valeur)
    L, avant = ouvert(tmp_path), photo(copie)
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is True and photo(copie) == avant
    assert loin not in subprocess.run([GIT, 'cat-file', '--batch-all-objects', '--batch-check'], cwd=copie, capture_output=True, text=True).stdout


def test_sans_clic_rien_ne_part(tmp_path, copie, monkeypatch, questions):  # noqa: F811
    """[A] L'ouverture, plusieurs rendez-vous, une session entière, et personne n'a cliqué : la version nouvelle attend."""
    la_bas(copie, **{'README.md': 'neuf\n', 'cosmos|nouveaute.py': '# neuf\n'})
    monkeypatch.setattr(la, 'TROIS_HEURES', 0.3)
    L = pret(tmp_path)
    L.source, vrai = VERS, maj.recevoir
    fin, parties = au_travail(L, monkeypatch, lambda *a: parties.append(1) or vrai(*a))
    avant = photo(copie)
    for autre in ('preparer', 'regarder_agents', 'regarder_github', 'regarder_sites'):
        monkeypatch.setattr(L, autre, lambda *a: None)
    L.demarrer()
    try:
        assert attendre_que(lambda: len(questions) >= 3 and L.etat['neuf']['la'])
        fin.set()
        L.fil.join(20)
        n = len(questions)
        assert attendre_que(lambda: len(questions) >= n + 2)
    finally:
        L.arreter()
    assert parties == [] and photo(copie) == avant and L.etat['maj']['phase'] == 'prete' and not (copie / 'README.md').exists() and not (copie / 'cosmos' / 'nouveaute.py').exists()


# ================================================================ [B] jamais pendant qu'un agent travaille
def test_demandee_pendant_une_session_elle_part_une_fois_apres(tmp_path, depot, monkeypatch):  # noqa: F811
    """[B] Deux clics de suite n'en font pas deux ; et la session d'après n'en fait pas une troisième."""
    L = pret(tmp_path)
    L.poser('maj', phase='prete')
    L.poser('neuf', la=True)
    fin, parties = au_travail(L, monkeypatch)
    with pytest.raises(ValueError):
        L.agir('maj', {})
    L.agir('armer', {'oui': True})
    L.agir('armer', {'oui': True})
    assert L.etat['neuf']['armee'] is True
    time.sleep(0.5)
    assert parties == [] and L.etat['maj']['phase'] == 'prete' and L.etat['session']['phase'] == 'travaille'
    fin.set()
    L.fil.join(20)
    assert parties == ['finie'] and L.etat['maj']['phase'] == 'faite' and L.etat['neuf'] == {'la': False, 'armee': False, 'retour': None}
    L.poser('neuf', la=True)
    fin, parties = au_travail(L, monkeypatch)
    fin.set()
    L.fil.join(20)
    assert parties == [] and L.etat['session']['phase'] == 'finie'


@pytest.mark.parametrize('comment', ['un second clic', 'la fenêtre fermée', 'une autre session'])
def test_annulee_elle_ne_part_pas(tmp_path, depot, monkeypatch, comment):  # noqa: F811
    """[B] Le second clic, ou la fermeture : l'accord ne tient plus. Il ne vaut pas non plus pour la session suivante."""
    L = pret(tmp_path)
    L.poser('maj', phase='prete')
    L.poser('neuf', la=True)
    fin, parties = au_travail(L, monkeypatch)
    L.agir('armer', {'oui': True})
    if comment == 'la fenêtre fermée':
        L.arreter()
    else:
        L.agir('armer', {'oui': False})
    fin.set()
    L.fil.join(20)
    if comment == 'une autre session':
        fin, plus = au_travail(L, monkeypatch)
        fin.set()
        L.fil.join(20)
        parties += plus
    assert parties == [] and L.etat['maj']['phase'] == 'prete' and L.etat['neuf']['armee'] is False


@pytest.mark.parametrize('comment, reste', [('refusée', {'phase': 'refus', 'code': 'plein'}), ('en panne', {'phase': 'refus', 'code': 'inconnue'}), ('nos outils en panne', {'phase': 'finie', 'raison': 'erreur'})])
def test_une_session_ratee_ne_met_rien_a_jour(tmp_path, depot, monkeypatch, comment, reste):  # noqa: F811
    """[B] La session n'a pas pu partir, ou s'est cassée : le lanceur ne se rouvre pas, l'écran qui dit pourquoi reste, et le bouton redevient METTRE À JOUR. Un clic, et elle part."""
    L = pret(tmp_path)
    L.relance = True                                           # comme le vrai programme sous Windows : une mise à jour des outils le ferait partir, et cet écran avec lui
    L.poser('maj', phase='prete')
    L.poser('neuf', la=True)
    fin, parties = threading.Event(), []

    def donner(*a):
        L.poser('session', phase='travaille')
        assert fin.wait(20)
        if comment == 'refusée':
            raise la.edition.Refus('plein', '')
        if comment == 'en panne':
            raise RuntimeError('le disque est plein')
        L.poser('session', phase='finie', raison='erreur', deposes=[])
    monkeypatch.setattr(L, 'donner', donner)
    monkeypatch.setattr(maj, 'recevoir', lambda *a: parties.append(1) or {'fichiers': 0, 'outils': len(parties) == 0})
    monkeypatch.setattr(L, 'chercher_du_neuf', lambda *a: None)   # posée après une session finie, la question n'est pas le sujet ici
    monkeypatch.setattr(L, 'essaye', 'un modèle')              # quelque chose se sert des outils : inutile de l'attendre, rien ne partira
    L.agir('partir', dict(SEANCE))
    L.agir('armer', {'oui': True})
    fin.set()
    L.fil.join(5)
    assert not L.fil.is_alive() and parties == [] and {k: L.etat['session'][k] for k in reste} == reste
    assert L.etat['maj']['phase'] == 'prete' and {k: L.etat['neuf'][k] for k in ('la', 'armee')} == {'la': True, 'armee': False} and not L.fini.is_set() and L.suite is None
    L.essaye = None
    L.agir('maj', {})
    L.fil.join(20)
    assert parties == [1] and L.etat['maj']['phase'] == 'faite'


def test_un_vrai_agent_qui_plante_ne_met_rien_a_jour(tmp_path, copie):  # noqa: F811
    """[B] D'un bout à l'autre, avec un (faux) agent qui s'arrête tout seul : c'est « finie », et la raison est « panne ». Aucun fichier ne change, et la raison reste à l'écran."""
    la_bas(copie, **{'README.md': 'neuf\n'})
    L = pret(tmp_path, seance={'plante': True})
    L.source = VERS
    L.regarder_maj()
    L.chercher_du_neuf()
    L.agir('partir', dict(SEANCE))
    L.agir('armer', {'oui': True})
    L.fil.join(60)
    assert (L.etat['session']['phase'], L.etat['session']['raison']) == ('finie', 'panne') and L.etat['session']['panne']
    assert not (copie / 'README.md').exists() and L.etat['maj']['phase'] == 'prete' and L.etat['neuf'] == {'la': True, 'armee': False, 'retour': None}


@pytest.mark.parametrize('quoi', ['un envoi', 'un examen'])
def test_elle_attend_aussi_ce_qui_se_sert_des_outils(tmp_path, depot, monkeypatch, quoi):  # noqa: F811
    """[B] La session est finie, mais un envoi se prépare, ou un modèle passe son examen : les outils ne changent pas sous eux. Et aucune session ne s'ouvre en attendant."""
    L = pret(tmp_path)
    L.poser('maj', phase='prete')
    L.poser('neuf', la=True)
    fin, parties = au_travail(L, monkeypatch)
    L.agir('armer', {'oui': True})
    if quoi == 'un envoi':
        L.poser('envoi', phase='envoie')
    else:
        L.essaye = '11434/un-modele'
    fin.set()
    assert attendre_que(lambda: L.etat['session']['phase'] == 'finie')
    time.sleep(0.8)
    fil = L.fil
    L.agir('partir', dict(SEANCE))
    assert parties == [] and L.fil is fil and L.etat['session']['phase'] == 'finie' and L.etat['neuf']['armee'] is True
    L.essaye = None
    L.poser('envoi', phase='pret')
    L.fil.join(20)
    assert parties == ['finie']


def test_une_vraie_session_puis_la_mise_a_jour(tmp_path, copie):  # noqa: F811
    """[B] D'un bout à l'autre, avec un (faux) agent et un vrai git : le travail de l'agent est gardé, la version nouvelle arrive après lui, et le bouton s'en va."""
    la_bas(copie, **{'README.md': 'neuf\n'})
    L = pret(tmp_path, seance={'depose': 1})
    L.source = VERS
    L.regarder_maj()
    L.chercher_du_neuf()
    L.agir('partir', dict(SEANCE))
    L.agir('armer', {'oui': True})
    assert attendre_que(lambda: L.etat['session'].get('deposes'), 60)
    assert not (copie / 'README.md').exists() and L.etat['maj']['phase'] == 'prete'
    L.agir('arreter', {})
    L.fil.join(60)
    ecrits = [f for d, _, l in os.walk(copie / 'wiki' / 'brouillon') for f in l] + g(copie, 'status', '--porcelain').splitlines()
    assert L.etat['maj']['phase'] == 'faite' and (copie / 'README.md').read_text(encoding='utf-8') == 'neuf\n' and L.etat['neuf']['la'] is False and L.etat['session']['phase'] == 'finie' and ecrits, L.etat['maj']


# ================================================================ [C] un seul dépôt, un seul chemin
@pytest.mark.parametrize('cas', ['autre', 'remplacée', 'groupe', 'proposition', 'ZIP', 'sans dépôt', 'sans git', 'nulle part', 'sans contrôle'])
def test_une_copie_qui_ne_suit_pas_ce_depot_ne_demande_rien(tmp_path, copie, reglages, monkeypatch, questions, cas):  # noqa: F811
    """[C] Les refus de la mise à jour valent pour la question, et avant elle : rien n'est demandé, à personne, et le bouton d'avant s'en va."""
    ailleurs, L = copie.parent / 'ailleurs.git', ouvert(tmp_path)
    la_bas(copie, **{'README.md': 'neuf\n'})
    shutil.copytree(copie.parent / 'monde' / 'une-personne' / 'cosmos.git', ailleurs)
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is True and len(questions) == 1
    if cas == 'autre':
        g(copie, 'remote', 'set-url', 'origin', ailleurs.as_posix())
    elif cas == 'remplacée':
        g(copie, 'config', 'url.%s.insteadOf' % ailleurs.as_posix(), (copie.parent / 'monde' / 'une-personne' / 'cosmos.git').as_posix())
    elif cas == 'groupe':
        g(copie, 'config', 'remotes.origin', 'autre')
    elif cas == 'proposition':
        g(copie, 'config', 'remote.origin.fetch', '+refs/pull/7/head:refs/remotes/origin/main')
    elif cas == 'ZIP':
        os.rename(copie / '.git', tmp_path / 'git-parti')
    elif cas == 'sans dépôt':
        L.source = None
    elif cas == 'sans git':
        monkeypatch.setattr(maj.agents, 'places', lambda *a: [])
    elif cas == 'nulle part':
        g(copie, 'checkout', '--detach')
    else:                                                      # un git d'avant 2.31, qui n'écoute pas ce qu'on lui impose, et que la personne a réglé pour ne rien vérifier
        vrai = maj._env
        reglages.write_text('[http]\n\tsslVerify = false\n', encoding='utf-8')
        monkeypatch.setattr(maj, 'ADRESSE', 'https://exemple.invalid/%s')
        g(copie, 'remote', 'set-url', 'origin', 'https://exemple.invalid/une-personne/cosmos')      # une adresse qui n'existe nulle part, et git n'a droit ici qu'aux dossiers
        monkeypatch.setattr(maj, '_env', lambda url='': {k: v for k, v in vrai(url).items() if not k.startswith('GIT_CONFIG_') or k == 'GIT_CONFIG_GLOBAL'})
    L.chercher_du_neuf()
    assert len(questions) == 1 and L.etat['neuf']['la'] is False


def test_les_gardes_de_la_question(tmp_path, copie, reglages, monkeypatch, questions):  # noqa: F811
    """[C] Le programme lancé, tel quel : https seul, certificat vérifié même si la personne l'a éteint, aucun mot de passe, et le nom de la branche, rien d'autre."""
    url = 'https://github.com/une-personne/cosmos'
    reglages.write_text('[http]\n\tsslVerify = false\n[http "%s"]\n\tsslVerify = false\n' % url, encoding='utf-8')
    for k, v in {'GIT_SSL_NO_VERIFY': 'true', 'GIT_ALLOW_PROTOCOL': 'ext:file:ssh', 'GIT_ASKPASS': 'une-fenetre'}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(maj, 'ADRESSE', 'https://github.com/%s')
    monkeypatch.setattr(maj, 'CHEMIN', 'https')
    g(copie, 'remote', 'set-url', 'origin', url)
    monkeypatch.setattr(maj.agents, 'ouvrir', lambda *a, **k: (_ for _ in ()).throw(OSError('cet essai ne sort pas')))      # la commande est faite, et ne part pas
    for k, v in {'GIT_SSL_CERT': 'le-mien.pem', 'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.extraHeader', 'GIT_CONFIG_VALUE_0': 'X: SECRET', 'GIT_SSL_CAINFO': 'autorites.pem'}.items():
        monkeypatch.setenv(k, v)
    g(copie, 'config', 'http.cookieFile', 'SECRET')
    vide = tmp_path / 'vide'
    vide.mkdir()
    assert maj.du_neuf(str(copie), VERS, str(vide)) == ('muet', None)
    (c, env), = questions
    assert c[1:] == ['-c', 'credential.helper=', '-c', 'http.extraHeader=', '-c', 'http.%s.extraHeader=' % url, 'ls-remote', '--heads', '--', url, 'refs/heads/main']
    assert {env[k] for k in ('HOME', 'USERPROFILE', 'XDG_CONFIG_HOME', 'GIT_DIR')} == {str(vide)} and env['GIT_CONFIG_GLOBAL'] == os.devnull and not {'HOMEDRIVE', 'HOMEPATH', 'GIT_SSL_CERT'} & {*env} and env['GIT_SSL_CAINFO'] == 'autorites.pem'
    lus = subprocess.run([GIT, 'config', '--list', '--show-origin'], cwd=vide, env=env, capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(lus) == 4 and all(x.startswith('command line:') for x in lus) and 'SECRET' not in str(lus)      # ce que nous lui imposons, et rien d'autre (« clone » a retiré ceux de la machine)
    assert (env['GIT_ALLOW_PROTOCOL'], env['GIT_TERMINAL_PROMPT'], env['GIT_ASKPASS'], env['GCM_INTERACTIVE'], env['LC_ALL']) == ('https', '0', '', 'never', 'C') and 'GIT_SSL_NO_VERIFY' not in env
    assert subprocess.run([GIT, 'config', '--bool', '--get-urlmatch', 'http.sslVerify', url], cwd=copie, env=env, capture_output=True, text=True).stdout == 'true\n'
    with open(maj.__file__, encoding='utf-8') as f:
        assert "\nADRESSE, CHEMIN = 'https://github.com/%s', 'https' " in f.read()      # ce que les essais remplacent


def test_un_autre_chemin_que_https_est_refuse(tmp_path, copie, monkeypatch, questions):  # noqa: F811
    """[C] La bonne adresse, mais pas en https : git ne la suit pas, et la version nouvelle, pourtant là, ne se voit pas."""
    la_bas(copie, **{'README.md': 'neuf\n'})
    L = ouvert(tmp_path)
    monkeypatch.setattr(maj, 'CHEMIN', 'https')
    L.chercher_du_neuf()
    assert len(questions) == 1 and L.etat['neuf']['la'] is False
    monkeypatch.setattr(maj, 'CHEMIN', 'file')
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is True


class Site:
    """Un « GitHub » de cette machine, en http, qui répond ce que l'essai veut. vus : ce qu'on lui a demandé, avec les en-têtes."""

    def __init__(self, copie, monkeypatch):  # noqa: F811
        self.vus, self.dit, site = [], None, self

        class Reponse(BaseHTTPRequestHandler):
            def do_GET(self):
                site.vus.append((self.path, dict(self.headers)))
                site.dit(self)
                self.close_connection = True

            do_POST = do_GET

            def log_message(self, *a):
                pass

        class Serveur(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *a):                        # git a raccroché
                pass
        self.s = Serveur(('127.0.0.1', 0), Reponse)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.adresse = 'http://127.0.0.1:%d/une-personne/cosmos' % self.s.server_address[1]
        monkeypatch.setattr(maj, 'ADRESSE', 'http://127.0.0.1:%d/%%s' % self.s.server_address[1])
        monkeypatch.setattr(maj, 'CHEMIN', 'http')
        g(copie, 'remote', 'set-url', 'origin', self.adresse)

    @staticmethod
    def rendre(r, corps, code=200, type_='application/x-git-upload-pack-advertisement', **entetes):
        r.send_response(code)
        for k, v in dict({'Content-Type': type_, 'Content-Length': str(len(corps))}, **{k.replace('_', '-'): v for k, v in entetes.items()}).items():
            r.send_header(k, v)
        r.end_headers()
        r.wfile.write(corps)

    def numero(self, n, branche='refs/heads/main'):
        """Ce qu'un vrai site répond : la branche en est là."""
        paquet = lambda x: b'%04x%s' % (len(x) + 4, x)
        self.dit = lambda r: self.rendre(r, paquet(b'# service=git-upload-pack\n') + b'0000' + paquet(('%s %s\0agent=essai\n' % (n, branche)).encode()) + b'0000')


@pytest.fixture
def site(copie, monkeypatch):  # noqa: F811
    s = Site(copie, monkeypatch)
    yield s
    s.s.shutdown()
    s.s.server_close()


SECRETS = {                                                   # où git garde de quoi se faire reconnaître, et ce que le site en voit : dès sa première demande, ou au premier « qui es-tu ? »
    'en-tête': ('gitconfig', '[http]\n\textraHeader = X-Un: SECRET\n[http "%(adresse)s"]\n\textraHeader = X-Deux: SECRET\n', 200),
    'mot de passe gardé': ('gitconfig', '[credential]\n\thelper = "!f() { echo username=moi; echo password=SECRET; }; f"\n', 401),
    'insteadOf': ('gitconfig', '[url "http://moi:SECRET@%(hote)s/"]\n\tinsteadOf = http://%(hote)s/\n', 401),
    '.netrc': ('.netrc', 'machine 127.0.0.1 login moi password SECRET\n', 401),
    '_netrc': ('_netrc', 'machine 127.0.0.1 login moi password SECRET\n', 401),
    'sa variable': (None, 'X-Un: SECRET', 200),
    'cette copie': ('.git/config', '[http]\n\textraHeader = X-Un: SECRET\n', 200)}


PLACES = [(ou, p) for ou, (f, _, _) in SECRETS.items() if f != '_netrc' or sys.platform == 'win32' for p in (('le fichier nommé', 'son dossier', 'XDG') if f == 'gitconfig' else ('',))]


@pytest.mark.parametrize('ou, range_', PLACES, ids=[' '.join(x).strip() for x in PLACES])
def test_rien_de_la_personne_ne_part(tmp_path, copie, monkeypatch, site, ou, range_):  # noqa: F811
    """[C] Partout où un jeton peut être écrit : rien n'en part avec une question que personne n'a posée, que le site réponde ou qu'il demande « qui es-tu ? ». Le témoin d'abord : une question ordinaire, elle, le donne."""
    fichier, texte, quand = SECRETS[ou]
    maison, hote = tmp_path / 'maison', site.adresse.split('/')[2]
    (maison / 'git').mkdir(parents=True)
    for k in ('HOME', 'USERPROFILE', 'XDG_CONFIG_HOME'):
        monkeypatch.setenv(k, str(maison))
    if range_ != 'le fichier nommé':
        monkeypatch.delenv('GIT_CONFIG_GLOBAL')                # git cherche alors chez la personne : ce dossier-ci
    texte = texte % {'adresse': site.adresse, 'hote': hote} if fichier == 'gitconfig' else texte
    if fichier is None:
        for k, v in {'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.%s.extraHeader' % site.adresse, 'GIT_CONFIG_VALUE_0': texte}.items():
            monkeypatch.setenv(k, v)
    else:
        f = copie / '.git' / 'config' if fichier == '.git/config' else maison / fichier if fichier != 'gitconfig' else {'le fichier nommé': tmp_path / 'gitconfig', 'son dossier': maison / '.gitconfig', 'XDG': maison / 'git' / 'config'}[range_]
        with open(f, 'a', encoding='utf-8') as x:
            x.write(texte)
        if range_ == 'le fichier nommé':
            monkeypatch.setenv('GIT_CONFIG_GLOBAL', str(f))
    L = ouvert(tmp_path)

    def repondre(code):
        site.vus.clear()
        if code == 200:
            site.numero('a' * 40)
        else:
            site.dit = lambda r: site.rendre(r, b'qui es-tu ?', 401, WWW_Authenticate='Basic realm="x"')
    dits = lambda: str(site.vus) + ''.join(base64.b64decode(v.split()[1]).decode() for _, e in site.vus for k, v in e.items() if k.lower() == 'authorization')
    repondre(quand)
    subprocess.run([GIT, 'ls-remote', 'origin'], cwd=copie, env=dict(os.environ, GIT_ALLOW_PROTOCOL='http', GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never'), stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    assert 'SECRET' in dits()
    for code in (200, 401):
        repondre(code)
        L.refusee = False
        L.chercher_du_neuf()
        assert [v[0] for v in site.vus] == ['/une-personne/cosmos/info/refs?service=git-upload-pack'] and L.etat['neuf']['la'] is True and L.refusee is (code == 401)
        assert 'SECRET' not in dits() and not any(k.lower() in ('authorization', 'cookie') for _, e in site.vus for k in e)


# ================================================================ [D] pas de réponse, ou n'importe laquelle
def _sans_fin(r):
    r.send_response(200)
    r.send_header('Content-Type', 'application/x-git-upload-pack-advertisement')
    r.end_headers()
    r.wfile.write(b'001e# service=git-upload-pack\n0000')
    ligne = b'%s refs/heads/%s\n' % (b'b' * 40, b'x' * 900)
    while True:
        r.wfile.write((b'%04x' % (len(ligne) + 4) + ligne) * 50)
        time.sleep(0.01)


ABIMEES = {'une panne': lambda r: Site.rendre(r, b'x', 500), 'absent': lambda r: Site.rendre(r, b'x', 404), 'une page du wifi': lambda r: Site.rendre(r, b'<html>Connectez-vous</html>', type_='text/html'),
           'vide': lambda r: Site.rendre(r, b''), 'coupée': lambda r: Site.rendre(r, b'001e# service=git-upload-pack\n0000003fabc'), 'pas un numéro': lambda r: Site.rendre(r, b'001e# service=git-upload-pack\n00000024zzzz refs/heads/main\0agent=x\n0000'),
           'raccroche': lambda r: r.connection.close(), 'muet': lambda r: time.sleep(60), 'énorme': _sans_fin}


@pytest.mark.parametrize('quoi', list(ABIMEES))
def test_une_reponse_abimee_se_tait(tmp_path, copie, monkeypatch, questions, site, quoi):  # noqa: F811
    """[D] Rien à l'écran, une seule question, dans un temps borné (devant une page qui n'est pas de git, git essaie de lui-même une seconde adresse). Le rendez-vous d'après redemande, et comprend."""
    monkeypatch.setattr(maj, 'QUESTION', 4)
    L, t = ouvert(tmp_path), time.monotonic()
    avant, site.dit = dict(L.etat), ABIMEES[quoi]
    L.chercher_du_neuf()
    assert L.etat == avant and len(questions) == 1 and len(site.vus) == 1 + (quoi == 'une page du wifi') and L.refusee is False and time.monotonic() - t < 25
    site.numero('a' * 40)
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is True


def test_sans_reseau(tmp_path, copie, monkeypatch, site):  # noqa: F811
    """[D] Personne au bout. Ce qu'on savait déjà reste vrai : le bouton d'avant ne s'en va pas, et une mise à jour demandée tient."""
    L = ouvert(tmp_path)
    L.poser('neuf', la=True, armee=True)
    avant = dict(L.etat)
    site.s.shutdown()
    site.s.server_close()
    L.chercher_du_neuf()
    assert L.etat == avant


@pytest.mark.parametrize('code', [401, 403, 429])
def test_un_refus_et_plus_rien_avant_la_prochaine_ouverture(tmp_path, copie, site, horloge, code):  # noqa: F811
    """[D] GitHub ne veut pas : on ne redemande ni aux rendez-vous, ni après une session. Rouvert, le lanceur se tait encore une heure au moins, puis redemande une fois."""
    L = ouvert(tmp_path)
    site.dit = lambda r: site.rendre(r, b'non', code)
    for _ in range(4):
        L.chercher_du_neuf()
    assert len(site.vus) == 1 and L.etat['neuf']['la'] is False and L.etat['maj']['phase'] == 'prete'
    M = ouvert(tmp_path)
    site.numero('a' * 40)
    M.chercher_du_neuf()
    assert len(site.vus) == 1
    horloge[0] = 3700
    L.chercher_du_neuf()                                       # resté ouvert, il se tait encore
    assert len(site.vus) == 1
    M.chercher_du_neuf()
    assert len(site.vus) == 2 and M.etat['neuf']['la'] is True


@pytest.mark.parametrize('code', [401, 403, 429, 500])
@pytest.mark.parametrize('geste', ['mettre_a_jour', 'preparer_envoi'])
def test_un_refus_a_un_clic_fait_taire_la_question(tmp_path, copie, monkeypatch, site, horloge, geste, code):  # noqa: F811
    """[D] La personne met à jour, ou prépare un envoi, et GitHub refuse : la question sans clic ne part plus avant la prochaine ouverture. Un clic, lui, redemande. Une simple panne (500) ne fait rien taire."""
    L, refus = ouvert(tmp_path), code != 500
    for k, v in {'GIT_ALLOW_PROTOCOL': 'http', 'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'never'}.items():      # l'envoi prend git tel qu'il est ici, et l'essai ne lui laisse que « file » : ce site-ci est sur cette machine
        monkeypatch.setenv(k, v)
    site.dit = lambda r: site.rendre(r, b'non', code)
    getattr(L, geste)()
    vus = len(site.vus)
    assert vus and L.etat['maj' if geste == 'mettre_a_jour' else 'envoi']['phase'] == 'refus' and L.refusee is refus
    getattr(L, geste)()
    assert len(site.vus) == 2 * vus and L.refusee is refus
    site.numero('a' * 40)
    L.chercher_du_neuf()
    assert len(site.vus) == 2 * vus + (not refus) and L.etat['neuf']['la'] is not refus
    M = ouvert(tmp_path)
    M.chercher_du_neuf()
    assert M.etat['neuf']['la'] is not refus                   # rouvert : une heure au moins, si c'était un refus
    horloge[0] = 3700
    M.chercher_du_neuf()
    assert M.etat['neuf']['la'] is True


@pytest.mark.parametrize('geste', ['mettre_a_jour', 'preparer_envoi'])
def test_jamais_deux_demandes_a_la_fois(tmp_path, copie, monkeypatch, geste):  # noqa: F811
    """[C] La question sans clic est en route : le clic attend qu'elle finisse, puis part. Le clic est en route : la question passe son tour, sans attendre."""
    L, ordre, partie, finir = ouvert(tmp_path), [], threading.Event(), threading.Event()
    question = lambda: threading.Thread(target=L.chercher_du_neuf, daemon=True)

    def clic(*a):
        ordre.append('clic')
        q = question()
        q.start()
        q.join(10)
        ordre.append('elle attend' if q.is_alive() else 'clic fini')
        return {'fichiers': 0, 'outils': False} if geste == 'mettre_a_jour' else ([], [])
    monkeypatch.setattr(maj, 'du_neuf', lambda *a: (ordre.append('question'), partie.set(), finir.wait(20), ordre.append('question finie'), ('muet', None))[-1])
    monkeypatch.setattr(maj, 'recevoir', clic)
    monkeypatch.setattr(la.envoi, 'preparer', clic)
    q, c = question(), threading.Thread(target=getattr(L, geste), daemon=True)
    q.start()
    assert partie.wait(10)
    c.start()
    time.sleep(0.5)
    assert ordre == ['question']
    finir.set()
    q.join(20)
    c.join(20)
    assert ordre == ['question', 'question finie', 'clic', 'clic fini'] and not c.is_alive()


def _envoi_en_route(L, monkeypatch):
    """Une session vient de finir, et un envoi tient git. Rend ce qui s'est passé, dans l'ordre, et de quoi finir l'envoi : bien, ou par cette erreur."""
    ordre, partie, finir, faute = [], threading.Event(), threading.Event(), []

    def preparer(*a):
        ordre.append('envoi')
        partie.set()
        assert finir.wait(30)
        ordre.append('envoi fini')
        if faute:
            raise la.envoi.Envoi(faute[0])
        return [], []
    monkeypatch.setattr(la.envoi, 'preparer', preparer)
    monkeypatch.setattr(maj, 'du_neuf', lambda *a: ordre.append('question') or ('muet', None))
    L.poser('session', True, phase='finie', raison='fini', deposes=[])
    L.lancer(L.preparer_envoi)
    assert partie.wait(10)
    return ordre, lambda x=None: (faute.extend([x] if x else []), finir.set())


def test_a_la_fin_d_une_session_la_question_attend_l_envoi(tmp_path, copie, monkeypatch):  # noqa: F811
    """[D] L'envoi de fin de session et la question partent au même moment. Elle passait son tour à chaque fois : elle part maintenant, une fois, après lui et jamais pendant."""
    L = ouvert(tmp_path)
    ordre, finir = _envoi_en_route(L, monkeypatch)
    L.apres_la_session()                                       # ce fil-ci n'attend pas : la session est finie, LANCER est libre
    time.sleep(0.5)
    assert ordre == ['envoi']
    finir()
    au_repos()
    assert ordre == ['envoi', 'envoi fini', 'question']


@pytest.mark.parametrize('quoi', ['GitHub refuse', 'le lanceur se ferme'])
def test_ce_qui_arrive_pendant_l_attente_arrete_la_question(tmp_path, copie, monkeypatch, quoi):  # noqa: F811
    """[D] Elle attend l'envoi, et pendant ce temps il est refusé, ou la personne ferme la fenêtre : son tour vient, elle ne demande rien."""
    L = ouvert(tmp_path)
    ordre, finir = _envoi_en_route(L, monkeypatch)
    L.apres_la_session()
    time.sleep(0.5)
    if quoi == 'le lanceur se ferme':
        L.fini.set()
    finir('rien n\'est prêt : le dépôt « origin » ne répond pas (git fetch : fatal: The requested URL returned error: 429)' if quoi == 'GitHub refuse' else None)
    au_repos()
    assert ordre == ['envoi', 'envoi fini'] and L.refusee is (quoi == 'GitHub refuse')


@pytest.mark.parametrize('quand', ['l\'ouverture', 'les trois heures'])
def test_les_autres_rendez_vous_passent_leur_tour(tmp_path, copie, monkeypatch, quand):  # noqa: F811
    """[D] Git est en ligne pour un envoi : à l'ouverture et toutes les trois heures, la question n'attend pas, et ne part pas non plus après."""
    L = ouvert(tmp_path)
    ordre, finir = _envoi_en_route(L, monkeypatch)
    for autre in ('preparer', 'regarder_agents', 'regarder_github', 'regarder_sites', 'regarder_maj', 'suivre_la_machine'):
        monkeypatch.setattr(L, autre, lambda *a: None)
    coups = []
    if quand == 'les trois heures':                            # une horloge à nous : le premier rendez-vous est là, le second ferme
        monkeypatch.setattr(L, 'fini', types.SimpleNamespace(is_set=lambda: False, wait=lambda s: coups.append(s) or len(coups) > 1))
    f = threading.Thread(target=L.demarrer if quand == 'l\'ouverture' else L.guetter, daemon=True)
    f.start()
    f.join(5)
    time.sleep(0.5)
    assert not f.is_alive() and ordre == ['envoi'] and coups == ([] if quand == 'l\'ouverture' else [la.TROIS_HEURES] * 2)
    finir()
    au_repos()
    assert ordre == ['envoi', 'envoi fini']
    L.arreter() if quand == 'l\'ouverture' else None


def test_une_panne_d_ici_se_tait(tmp_path, copie, monkeypatch):  # noqa: F811
    """[D] Personne n'a rien demandé : une erreur de notre programme ne s'affiche pas, et n'empêche pas la question suivante."""
    L = ouvert(tmp_path)
    avant, vrai = dict(L.etat), maj.du_neuf
    monkeypatch.setattr(maj, 'du_neuf', lambda *a: 1 / 0)
    L._proteger(L.chercher_du_neuf)
    assert L.etat == avant
    la_bas(copie, **{'README.md': 'neuf\n'})
    monkeypatch.setattr(maj, 'du_neuf', vrai)
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is True


def test_les_rendez_vous(tmp_path, depot, monkeypatch):  # noqa: F811
    """[D] À l'ouverture, à la fin d'une session, et toutes les trois heures : rien d'autre ne fait poser la question, ni la page qui regarde, ni un clic. Deux à la fois n'en font qu'une."""
    assert la.TROIS_HEURES == 3 * 3600
    L, vues, attendu, fini = pret(tmp_path), [], [], threading.Event()
    monkeypatch.setattr(maj, 'du_neuf', lambda *a: (vues.append(1), time.sleep(0.2), ('muet', None))[2])
    L.fini = types.SimpleNamespace(is_set=lambda: False, wait=lambda s: attendu.append(s) or len(attendu) > 3)      # une horloge à nous
    L.guetter()
    assert attendu == [3 * 3600] * 4 and len(vues) == 3
    L.fini = fini
    vues.clear()
    for autre in ('preparer', 'regarder_agents', 'regarder_github', 'regarder_sites', 'regarder_communaute', 'regarder_actifs'):
        monkeypatch.setattr(L, autre, lambda *a, **k: None)
    L.demarrer()
    try:
        assert attendre_que(lambda: vues == [1])
        time.sleep(0.5)                                        # la première question est finie : une autre pourrait partir
        for action in ('agent', 'github', 'communaute', 'actifs'):
            L.agir(action, {})
            L.attendre(0)
            time.sleep(0.4)
            assert vues == [1], action
        fin, _ = au_travail(L, monkeypatch)
        assert vues == [1]
        fin.set()
        L.fil.join(20)
        assert attendre_que(lambda: vues == [1, 1])
        time.sleep(0.5)
        fils = [threading.Thread(target=L.chercher_du_neuf) for _ in range(5)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        assert vues == [1, 1, 1]
    finally:
        L.arreter()


# ================================================================ [E] du nouveau, ou pas de bouton
def test_le_bouton_seulement_s_il_y_a_du_nouveau(tmp_path, copie, questions):  # noqa: F811
    """[E] À jour, en avance, en retard, puis mise à jour : le bouton n'est là que dans le troisième cas, et s'en va au dernier."""
    L = ouvert(tmp_path)
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is False and len(questions) == 1
    (copie / 'a_moi.txt').write_text('ici', encoding='utf-8')
    g(copie, 'add', '-A')
    g(copie, 'commit', '-m', 'à moi')
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is False                       # ce qui est là-bas est déjà ici
    g(copie, 'reset', '--hard', 'HEAD~1')
    la_bas(copie, **{'README.md': 'neuf\n'})
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is True
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and L.etat['neuf']['la'] is False
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is False


def test_deja_prise_mais_pas_posee(tmp_path, copie):  # noqa: F811
    """[E] Un « git fetch » l'a déjà apportée, ou une mise à jour s'est arrêtée en route : elle est sur ce disque, pas dans cette copie. Refusée, le bouton reste."""
    la_bas(copie, **{'cosmos|nouveaute.py': '# neuf\n'})
    g(copie, 'fetch', 'origin')
    L = ouvert(tmp_path)
    L.chercher_du_neuf()
    assert L.etat['neuf']['la'] is True
    (copie / 'cosmos').mkdir(exist_ok=True)
    (copie / 'cosmos' / 'nouveaute.py').write_text('# ici\n', encoding='utf-8')
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'refus' and L.etat['neuf']['la'] is True


def test_la_branche_que_suit_la_copie(tmp_path, copie, questions):  # noqa: F811
    """[E] Celle-là, et pas une autre dont le nom finit pareil."""
    d = la_bas(copie, **{'README.md': 'neuf\n'})
    g(d, 'push', 'origin', 'HEAD:refs/heads/registre', 'HEAD~1:refs/heads/a/refs/heads/registre')
    g(copie, 'switch', '-c', 'registre')
    L = ouvert(tmp_path)
    L.chercher_du_neuf()
    assert questions[0][0][-1] == 'refs/heads/registre' and L.etat['neuf']['la'] is True
    g(copie, 'switch', '-c', 'a-moi')                          # là-bas, elle n'existe pas : on ne sait pas
    M = ouvert(tmp_path)
    M.chercher_du_neuf()
    assert M.etat['neuf']['la'] is False


def test_la_reponse_arrive_apres_la_mise_a_jour(tmp_path, copie, monkeypatch):  # noqa: F811
    """[E] La question part, la mise à jour finit avant qu'on ait comparé : comparer à la copie d'avant ferait revenir le bouton."""
    la_bas(copie, **{'README.md': 'neuf\n'})
    L, vrai, faites = ouvert(tmp_path), maj.deja_la, []

    def deja_la(*a):
        r = vrai(*a)
        if not faites:
            faites.append(r)
            L.mettre_a_jour()
        return r
    monkeypatch.setattr(maj, 'deja_la', deja_la)
    L.chercher_du_neuf()
    assert faites == [False] and L.etat['maj']['phase'] == 'faite' and L.etat['neuf']['la'] is False


ECRAN = r"""const lire = require('fs').readFileSync, [mots, page, cas] = process.argv.slice(1), { E, langue, gestes } = JSON.parse(cas), vus = [], ids = {}, window = { navigator: { language: langue } }, garde = {};
class Elt { constructor(nom, classe) { this.nom = nom; this.className = classe || ''; this.l = []; const s = this.classes = new Set(); this.classList = { toggle: (c, v) => (v ? s.add(c) : s.delete(c)) }; }
  set id(v) { this._id = v; ids[v] = this; } get id() { return this._id; } append(...x) { this.l.push(...x); } replaceChildren(...x) { this.l = x.filter((y) => y !== ''); }
  get textContent() { return this.l.map((x) => (typeof x === 'string' ? x : x.textContent)).join(''); } set textContent(x) { this.l = [x]; } }
for (const x of ['puces', 'lignes']) new Elt('div').id = x;
new Function('window', lire(mots, 'utf8'))(window);
const M = window.Lanceur.mots, t = lire(page, 'utf8'), a = t.indexOf('  // ---------------------------------------------------------------- une version plus récente'), $ = (id) => ids[id];
const el = (nom, classe, ...d) => { const e = new Elt(nom, classe); e.append(...d.filter((x) => x !== '')); return e; }, bouton = (texte, faire, classe = 'petit') => Object.assign(el('button', classe, texte), { onclick: faire });
const enCours = () => ['prepare', 'travaille', 'arrete'].includes(E.session.phase), reponses = gestes || [];
const fetch = async (ou, o) => { vus.push([ou, JSON.parse(o.body)]); const r = reponses.shift(); if (!r) throw new Error('coupé'); if (r[2]) { if (o.signal < r[2]) throw new Error('abandonnée en route'); horloge += r[2]; } return { ok: r[0] === 200, json: async () => r[1] }; };
let horloge = 1000; const Horloge = { now: () => horloge };
const T = new Function('M', '$', 'el', 'bouton', 'agir', 'enCours', 'mettreAJour', 'reglages', 'voirEnvoi', 'E', 'coupe', 'fetch', 'setTimeout', 'Date', 'sessionStorage', 'location', 'AbortSignal', t.slice(a, t.indexOf('  // ----------------------------------------------------------------', a + 10)) + 'return { peindreNeuf, reprendre };')(
  M, $, el, bouton, (...x) => vus.push(['agir', ...x]), enCours, () => vus.push(['mettreAJour']), () => vus.push(['reglages']), () => bouton('voir', () => vus.push(['envoi'])), E, (x, bien) => vus.push(['coupe', x, bien]), fetch, (f, ms) => { horloge += ms; setImmediate(f); }, Horloge,
  { setItem: (...x) => vus.push(['garde', ...x]) }, { reload: () => vus.push(['recharge']) }, { timeout: (ms) => ms });      // r[2] : la réponse n'arrive qu'après tant de temps
(async () => {
  if (E.maj.suite) await T.reprendre(E.maj);
  else { T.peindreNeuf(); const b = $('maj-neuf'), l = $('ligne-neuf'); if (!b.hidden && !b.disabled) b.onclick(); for (const x of l.l) if (x.nom === 'button') x.onclick();
    return console.log(JSON.stringify({ cache: b.hidden, texte: b.textContent, eteint: !!b.disabled, armee: b.classes.has('armee'), bulle: b.title, dit: $('dit-neuf').textContent, ligne: l.hidden ? null : l.textContent, vus })); }
  console.log(JSON.stringify(vus));
})().catch((e) => { console.error(e); process.exit(1); });"""


def ecran(langue='fr-FR', session='aucune', phase='prete', envoi='aucun', essai=None, gestes=None, plus=None, **neuf):
    if not NODE:
        pytest.skip('node absent')
    E = {'neuf': dict({'la': True, 'armee': False, 'retour': None}, **neuf), 'maj': dict({'phase': phase}, **(plus or {})), 'session': {'phase': session}, 'envoi': {'phase': envoi}, 'agent': {'essai': essai}}
    r = subprocess.run([NODE, '-e', ECRAN, '--', os.path.join(PAGE, 'mots.js'), os.path.join(PAGE, 'lanceur.js'), json.dumps({'E': E, 'langue': langue, 'gestes': gestes})], capture_output=True, encoding='utf-8', timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.parametrize('langue, mettre, armee, cours', [('fr-FR', 'METTRE À JOUR', 'MISE À JOUR À LA FIN · ANNULER', 'MISE À JOUR…'), ('en-US', 'UPDATE', 'UPDATE WHEN DONE · CANCEL', 'UPDATING…')])
def test_ce_que_dit_le_bouton(langue, mettre, armee, cours):
    """[E] [B] Rien de nouveau, pas de bouton. À l'accueil, un clic met à jour ; pendant une session, il la demande pour la fin, et le suivant l'annule. Pendant qu'elle se fait, il ne se clique pas."""
    assert ecran(langue, la=False)['cache'] and ecran(langue, phase='zip')['cache'] and ecran(langue, phase='sans')['cache']
    x = ecran(langue)
    assert not x['cache'] and x['texte'] == mettre and x['vus'] == [['mettreAJour']] and x['ligne'] is None and x['dit']
    for session in ('prepare', 'travaille', 'arrete'):
        x = ecran(langue, session)
        assert x['texte'] == mettre and x['vus'] == [['agir', 'armer', {'oui': True}]] and not x['armee']
        x = ecran(langue, session, armee=True)
        assert x['texte'] == armee and x['vus'] == [['agir', 'armer', {'oui': False}]] and x['armee'] and x['dit'] == x['bulle'] != ''
    x = ecran(langue, 'finie', 'cours')
    assert x['texte'] == cours and x['eteint'] and x['vus'] == []
    assert ecran(langue, 'finie')['vus'] == [['mettreAJour']] and ecran(langue, envoi='envoie')['eteint'] and ecran(langue, essai={'phase': 'cours'})['eteint'] and not ecran(langue, 'travaille', essai={'phase': 'cours'})['eteint']


def test_apres_une_session_ratee_le_bouton_revient():
    """[E] La session est refusée : le bouton propose à nouveau, et un clic met à jour tout de suite. La ligne du bouton ne dit rien : l'écran de la session dit déjà pourquoi."""
    x = ecran(session='refus')
    assert x['texte'] == 'METTRE À JOUR' and not x['armee'] and not x['eteint'] and x['vus'] == [['mettreAJour']] and x['ligne'] is None and x['dit'] == 'Une version plus récente du cosmos est là.'


def test_refusee_apres_la_session_l_ecran_le_dit():
    """[E] Personne n'avait les yeux dessus : la phrase reste, avec de quoi savoir pourquoi, et le bouton permet de réessayer. À jour, il n'y a rien à dire."""
    x = ecran(session='finie', phase='refus', plus={'code': 'reseau'})
    assert x['ligne'].startswith('Je n\'arrive pas à joindre GitHub') and x['vus'] == [['mettreAJour'], ['reglages']] and x['texte'] == 'METTRE À JOUR'
    assert ecran(session='finie', phase='faite', la=False)['ligne'] is None


@pytest.mark.parametrize('langue, dits', [('fr-FR', ['Le cosmos est à jour.', 'rien de déposé', '1 travail déposé', '3 travaux déposés']), ('en-US', ['The cosmos is up to date.', 'nothing submitted', '1 piece of work submitted', '3 pieces of work submitted'])])
def test_rouvert_l_ecran_dit_ce_que_la_session_a_laisse(langue, dits):
    """[R] L'écran de fin de session est parti avec l'ancien lanceur : le nouveau dit combien de travaux attendent, et mène à l'envoi."""
    vus = [ecran(langue, la=False, retour={'session': n}) for n in (None, 0, 1, 3)]
    assert all(d in x['ligne'] for d, x in zip(dits, vus)) and vus[0]['ligne'] == dits[0] and [x['vus'] for x in vus] == [[], [], [['envoi']], [['envoi']]]
    assert ecran(langue, 'prepare', la=False, retour={'session': 1})['ligne'] is None


# ================================================================ [F] ce que la page envoie
def test_la_page_ne_peut_rien_demander_d_autre(tmp_path, depot, monkeypatch):  # noqa: F811
    """[F] Le geste passe par la même porte que les autres (jeton, origine), et n'est accepté que tel quel, au moment où l'écran le propose."""
    L = pret(tmp_path)
    L.poser('maj', phase='prete')
    L.poser('neuf', la=True)
    parties = []
    monkeypatch.setattr(maj, 'recevoir', lambda *a: parties.append(1) or {'fichiers': 0, 'outils': False})
    with Fenetre(L) as x:
        armer = lambda oui=True, **k: x.agir({'action': 'armer', 'oui': oui}, **k)[0]
        assert armer() == 400                                  # aucune session : c'est « maj » qu'il faut
        attend = threading.Event()
        monkeypatch.setattr(L, 'donner', lambda *a: attend.wait(20))
        L.agir('partir', dict(SEANCE))
        assert armer(X_Cosmos_Jeton='faux') == 401 and armer(Origin='http://exemple.org') == 403 and armer(Sec_Fetch_Site='cross-site') == 403
        assert [armer(o) for o in ('true', 1, None, [], {}, 'non')] == [400] * 6 and x.agir({'action': 'armer'})[0] == 400 and L.etat['neuf']['armee'] is False
        L.poser('neuf', la=False)
        assert armer() == 400                                  # rien de nouveau
        L.poser('neuf', la=True)
        for phase in ('sans', 'zip', 'cours'):
            L.poser('maj', phase=phase)
            assert armer() == 400, phase
        L.poser('maj', phase='prete')
        assert x.agir({'action': 'maj'})[0] == 400 and armer() == 200 and L.etat['neuf']['armee'] is True
        assert armer(False) == 200 and L.etat['neuf']['armee'] is False and parties == []
        attend.set()
        L.fil.join(20)


# ================================================================ [R] les outils ont changé : le lanceur se rouvre
def test_la_page_ne_suit_que_le_nouveau_lanceur():
    """[R] Un autre programme a pris la place de l'ancien et répond « entre » : il ne connaît pas le mot, la page ne lui donne rien et ne se recharge pas. Personne ne vient ? Elle dit de fermer et de rouvrir."""
    m = {'outils': True, 'neufs': 0, 'suite': {'billet': 'B', 'mot': 'M'}}
    vus = ecran(phase='faite', plus=m, gestes=[[401, {}], None, [200, {'jeton': 'faux'}], [200, {'jeton': 'faux', 'mot': 'autre'}], [200, {'jeton': 'vrai', 'mot': 'M'}]])
    assert vus == [['coupe', 'Mis à jour. Le lanceur se rouvre tout seul…', True], *[['/api/entrer', {'billet': 'B'}]] * 5, ['garde', 'jeton', 'vrai'], ['recharge']]
    vus = ecran(phase='faite', plus=m, gestes=[[200, {'jeton': 'vrai', 'mot': 'M'}, 30000]])      # un ordinateur lent : le nouveau trouve sa demande à la porte. Abandonnée, elle aurait usé le billet pour rien
    assert vus[-2:] == [['garde', 'jeton', 'vrai'], ['recharge']] and len(vus) == 4
    vus = ecran(phase='faite', plus=m)
    assert vus[-1][0] == 'coupe' and 'Ferme cette fenêtre, puis rouvre-le.' in vus[-1][1] and not any(x[0] in ('garde', 'recharge') for x in vus) and 60 < len(vus) < 120


def test_la_commande_est_celle_du_raccourci(monkeypatch):
    """[R] Rien de la page ni du réseau n'entre dans la ligne de commande, ni dans l'environnement ; les mots sont ceux que la personne a donnés, et le reste passe par le tuyau."""
    vus, ecrits = [], []
    tuyau = types.SimpleNamespace(write=ecrits.append, flush=lambda: None)
    monkeypatch.setattr(la.subprocess, 'Popen', lambda c, **k: vus.append((c, k)) or types.SimpleNamespace(stdin=tuyau))
    monkeypatch.setattr(sys, 'argv', ['lanceur.py', '--donnees', 'mes données'])
    suite = {'billet': 'B' * 43, 'mot': 'M' * 43, 'prise': None, 'fenetre': 89, 'session': 2}
    assert la.laisser_la_place(suite)
    (c, k), = vus
    assert c == [sys.executable, '-E', '-s', '-B', os.path.join(os.path.dirname(os.path.abspath(la.__file__)), 'lanceur.py'), '--donnees', 'mes données'] and json.loads(ecrits[0]) == suite
    assert k['env'] == dict(os.environ, COSMOS_SUITE='1') and not k.get('shell') and 'cwd' not in k and 'startupinfo' not in k
    with open(os.path.join(os.path.dirname(os.path.abspath(la.__file__)), 'demarrer.ps1'), encoding='utf-8-sig') as f:
        assert '"-E -s -B $lanceur"' in f.read()
    monkeypatch.setattr(la.subprocess, 'Popen', lambda *a, **k: (_ for _ in ()).throw(OSError('antivirus')))
    assert la.laisser_la_place(suite) is None


def test_seul_le_programme_se_rouvre(tmp_path, copie, monkeypatch):  # noqa: F811
    """[R] De quoi reprendre la page n'est donné que par un lanceur qui sait se rouvrir, et seulement si du code est venu. La personne ferme pendant ce temps : il ne rouvre rien."""
    monkeypatch.setattr(maj, 'recevoir', lambda *a: {'fichiers': 1, 'outils': outils})
    for relance, outils, attendu in ((False, True, False), (True, False, False), (True, True, True)):
        L = ouvert(tmp_path)
        L.relance = relance
        L.mettre_a_jour()
        assert bool(L.suite) == ('suite' in L.etat['maj']) == attendu and L.fini.is_set() == outils
    assert {k: L.suite[k] for k in ('billet', 'mot')} == L.etat['maj']['suite'] and L.suite['session'] is None and len({*L.etat['maj']['suite'].values()}) == 2
    L = ouvert(tmp_path)
    L.relance = True
    threading.Timer(0.5, L.arreter).start()
    L.mettre_a_jour()
    assert L.etat['maj']['suite'] and L.suite is None


def test_deux_departs_au_meme_instant(tmp_path):
    """[R] Un double-clic pendant que le lanceur se rouvre : le second attend, voit le premier, et s'en va. Un lanceur bloqué, qui ne répond jamais, n'empêche pas d'ouvrir."""
    f = str(tmp_path / 'ouvert.json')
    premier = la.prendre_place(f)
    assert premier and os.path.exists(f + '.verrou')
    t = time.monotonic()
    bloque = la.prendre_place(f, 0.5)
    assert bloque and bloque.name == os.devnull and time.monotonic() - t < 5
    la.rendre_place(bloque)
    assert os.path.exists(f + '.verrou')
    L = la.Lanceur(str(tmp_path / 'donnees'))
    with Fenetre(L) as x:
        recu = []
        second = threading.Thread(target=lambda: recu.append(la.prendre_place(f)))
        second.start()
        time.sleep(0.5)
        assert recu == []
        x.s.ouvrir = lambda: None
        with open(f + '.neuf', 'w') as h:
            json.dump({'port': x.port, 'cle': L.cle_ici}, h)
        os.replace(f + '.neuf', f)
        second.join(10)
        assert recu == [None]
    la.rendre_place(premier)
    assert not os.path.exists(f + '.verrou')


@WINDOWS
def test_la_fenetre_d_avant_se_surveille(tmp_path):
    """[R] « Quand la fenêtre se ferme, tout s'arrête » : le nouveau n'a pas ouvert cette fenêtre, il la voit se fermer quand même. Fermée avant que la page revienne : il s'arrête, sans en ouvrir une autre."""
    p = subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(60)'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **la.agents._SANS_FENETRE)
    try:
        L = la.Lanceur(str(tmp_path / 'donnees'))
        s = la.Serveur(L, False, socket.create_server(('127.0.0.1', 0)))
        suite = {'billet': 'B' * 43, 'mot': 'M' * 43, 'fenetre': p.pid, 'session': 2}
        threading.Timer(0.5, lambda: L.entrer('B' * 43)).start()
        assert s.reprendre(suite, 10) and not L.fini.is_set() and s.programme.poll() is None and L.etat['neuf']['retour'] == {'session': 2} and not L.billets
        L.entre = False
        assert not s.reprendre(suite, 0.3) and not L.billets   # une page qui ne revient pas : à lui d'ouvrir une fenêtre
        threading.Timer(0.5, p.kill).start()
        assert s.reprendre(suite, 20) and L.fini.is_set() and s.programme.poll() == 0
        s.server_close()
    finally:
        p.kill()
        p.wait()


def _suite(monkeypatch, **plus):
    """Ce que lit le nouveau lanceur."""
    monkeypatch.setenv('COSMOS_SUITE', '1')
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(buffer=io.BytesIO(json.dumps(dict({'billet': 'B' * 43, 'mot': 'M' * 43, 'prise': None, 'fenetre': None, 'session': 2}, **plus)).encode())))
    return la.prendre_la_suite()


def _tenue_ailleurs(prise):
    """Un programme ouvert maintenant, qui reçoit tout ce qui se donne, garde-t-il cette adresse quand nous la rendons ?"""
    adresse = prise.getsockname()
    p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], close_fds=False, **la.agents._SANS_FENETRE)
    try:
        prise.close()
        with socket.socket() as x:
            try:
                x.bind(adresse)
                return False
            except OSError:
                return True
    finally:
        p.kill()
        p.wait()


@WINDOWS
def test_la_prise_ne_passe_qu_au_nouveau(monkeypatch):
    """[R] Donnée à un seul programme, le temps de l'ouvrir. L'agent, git, le navigateur ouverts ensuite, d'un côté comme de l'autre, ne l'ont pas : ils garderaient l'adresse, et la page leur parlerait."""
    vus, ecrits = [], []
    monkeypatch.setattr(sys, 'argv', ['lanceur.py'])
    with monkeypatch.context() as m:
        def ouvrir(c, **k):
            vus.append((k['startupinfo'].lpAttributeList['handle_list'], [os.get_handle_inheritable(n) for n in k['startupinfo'].lpAttributeList['handle_list']]))
            return types.SimpleNamespace(stdin=types.SimpleNamespace(write=ecrits.append, flush=lambda: None))
        m.setattr(la.subprocess, 'Popen', ouvrir)
        ancienne = socket.create_server(('127.0.0.1', 0))
        assert la.laisser_la_place({'billet': 'B' * 43, 'mot': 'M' * 43, 'prise': ancienne.fileno(), 'fenetre': None, 'session': None})
    assert vus == [([ancienne.fileno()], [True])] and json.loads(ecrits[0])['prise'] == ancienne.fileno() and not ancienne.get_inheritable()
    assert not _tenue_ailleurs(ancienne)
    temoin = socket.create_server(('127.0.0.1', 0))
    temoin.set_inheritable(True)
    assert _tenue_ailleurs(temoin)                             # cet essai voit bien une prise qui fuit
    donnee = socket.create_server(('127.0.0.1', 0))
    adresse, n = donnee.getsockname(), donnee.detach()
    os.set_handle_inheritable(n, True)                         # comme elle arrive chez le nouveau
    s = la.Serveur(la.Lanceur.__new__(la.Lanceur), False, _suite(monkeypatch, prise=n)['prise'])
    assert s.server_address == adresse and s.server_port == adresse[1] and s.heritee and not s.socket.get_inheritable() and not _tenue_ailleurs(s.socket)


@WINDOWS
def test_sans_la_prise_aucun_billet_ne_vaut(tmp_path, monkeypatch):
    """[R] La prise ne peut pas se donner, ou n'arrive pas : l'adresse a été libre, et la page a pu donner le billet à un autre programme. Le nouveau ouvre une fenêtre neuve, à une autre adresse, et ce billet n'ouvre rien."""
    ouvertures, ecrits = [], []

    def ouvrir(c, **k):
        ouvertures.append('startupinfo' in k)
        if 'startupinfo' in k:
            raise OSError(87, 'refusé')
        return types.SimpleNamespace(stdin=types.SimpleNamespace(write=ecrits.append, flush=lambda: None))
    prise = socket.create_server(('127.0.0.1', 0))
    suite = {'billet': 'B' * 43, 'mot': 'M' * 43, 'prise': prise.fileno(), 'fenetre': None, 'session': 2}
    for impossible in ('Windows refuse de la donner', 'elle ne se prête pas'):
        with monkeypatch.context() as m:
            m.setattr(la.subprocess, 'Popen', ouvrir)
            if impossible == 'elle ne se prête pas':
                m.setattr(la.os, 'set_handle_inheritable', lambda *a: (_ for _ in ()).throw(OSError(6, 'pas une prise de Windows')))
            assert la.laisser_la_place(suite)
    prise.close()
    assert ouvertures == [True, False, False] and [json.loads(x)['prise'] for x in ecrits] == [None, None]
    muette = socket.socket()                                   # une prise, mais où personne n'écoute
    muette.bind(('127.0.0.1', 0))
    fermee = socket.create_server(('127.0.0.1', 0))
    with open(tmp_path / 'un fichier', 'w') as f:
        import msvcrt
        faux = [None, muette.detach(), msvcrt.get_osfhandle(f.fileno()), fermee.fileno(), 'x', -1, 1 << 80, [1]]
        fermee.close()
        for n in faux:
            r = _suite(monkeypatch, prise=n)
            assert r['prise'] is None and r['session'] == 2, n
    L = la.Lanceur(str(tmp_path / 'donnees'))
    s = la.Serveur(L, False, r['prise'])
    threading.Thread(target=s.serve_forever, daemon=True).start()
    t = time.monotonic()
    assert s.reprendre(r, 20) is False and time.monotonic() - t < 5      # il n'attend pas une page qui ne peut pas venir : une fenêtre neuve s'ouvre
    c = la.http.client.HTTPConnection('127.0.0.1', s.server_address[1], timeout=10)
    c.request('POST', '/api/entrer', json.dumps({'billet': 'B' * 43}), {'Content-Type': 'application/json'})
    assert c.getresponse().status == 401 and not L.billets and L.mot is None and not L.entre and L.etat['neuf']['retour'] == {'session': 2}
    c.close()
    s.shutdown()
    s.server_close()


GUET = ("        epingle = lire_json(EPINGLE, {})\n", """        if not os.environ.get('ESSAI_ANCIEN'):                 # le nouveau : l'ancien n'existe plus, et celui-ci n'a encore rien dit. L'essai le garde là
            with open(%(la)r + '.neuf', 'w') as f:
                f.write(str(os.getpid()))
            os.replace(%(la)r + '.neuf', %(la)r)
            while not os.path.exists(%(va)r):
                time.sleep(0.02)
        epingle = lire_json(EPINGLE, {})
""")
DEPART = ("            self.lancer(t)\n        threading.Thread(target=self.guetter, daemon=True).start()\n", """            pass
        if os.environ.pop('ESSAI_ANCIEN', None):               # une mise à jour vient d'arriver ; ni git, ni agent, ni édition dans cet essai
            self.lancer(self.mise_a_jour, {'fichiers': 1, 'outils': True}, set())
""")


@WINDOWS
def test_l_adresse_n_est_jamais_libre(tmp_path):
    """[R] Le vrai programme se rouvre pendant qu'un autre guette son adresse sans arrêt. Le moment qui compte, l'ancien mort et le nouveau encore muet, est tenu par l'essai : il ne dépend pas de la chance. L'adresse est
    prise, la page qui frappe attend à la porte, et c'est le nouveau lanceur qui lui répond, à elle seule."""
    d, la_, va = tmp_path / 'cosmos', str(tmp_path / 'le nouveau est là'), str(tmp_path / 'va')
    shutil.copytree(os.path.join(RACINE, 'cosmos', 'lanceur'), d / 'lanceur', ignore=shutil.ignore_patterns('__pycache__', 'essais'))
    for x in ('portable.py', 'index.html', 'reglages.json'):
        shutil.copy(os.path.join(RACINE, 'cosmos', x), d)
    (d / 'lanceur' / 'edition.json').write_text('{}', encoding='utf-8')
    source = (d / 'lanceur' / 'lanceur.py').read_text(encoding='utf-8')
    for a, b in ((GUET[0], GUET[1] % {'la': la_, 'va': va}), DEPART):
        assert source.count(a) == 1
        source = source.replace(a, b)
    (d / 'lanceur' / 'lanceur.py').write_text(source, encoding='utf-8', newline='\n')
    p = subprocess.Popen([sys.executable, '-B', str(d / 'lanceur' / 'lanceur.py'), '--sans-fenetre', '--donnees', str(tmp_path / 'donnees')], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         env=dict(os.environ, ESSAI_ANCIEN='1'), **la.agents._SANS_FENETRE)
    voles, fini, coups, neuf, jeton = [], threading.Event(), [0], None, ['']

    def demander(methode, chemin, corps=None, patience=30):
        c = la.http.client.HTTPConnection('127.0.0.1', port, timeout=patience)
        try:
            c.request(methode, chemin, json.dumps(corps) if corps is not None else None, {'Content-Type': 'application/json', 'X-Cosmos-Jeton': jeton[0]})
            r = c.getresponse()
            return r.status, json.loads(r.read() or b'{}')
        except OSError as e:
            return type(e).__name__, {}
        finally:
            c.close()

    def prendre(reutiliser=False):
        """L'autre programme : il s'assoit à cette adresse s'il le peut, et lit ce que la page lui dit."""
        with socket.socket() as x:
            if reutiliser:
                x.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                x.bind(('127.0.0.1', port))
            except OSError:
                return False
            x.listen(5)
            x.settimeout(3)
            voles.append('assis')
            try:
                with x.accept()[0] as y:
                    y.settimeout(1)
                    voles.append(y.recv(4096) + y.recv(4096))
            except OSError:
                pass
            return True

    def guetter():
        while not fini.is_set():
            coups[0] += 1
            prendre(coups[0] % 2 == 0)
            time.sleep(0.001)
    try:
        adresse = p.stdout.readline().strip()
        port = int(re.search(r':(\d+)/', adresse)[1])
        jeton[0] = demander('POST', '/api/entrer', {'billet': adresse.split('billet=')[1]})[1]['jeton']
        assert attendre_que(lambda: demander('GET', '/api/etat?vu=0')[1]['maj'].get('suite'))
        suite = demander('GET', '/api/etat?vu=0')[1]['maj']['suite']
        threading.Thread(target=guetter, daemon=True).start()
        assert attendre_que(lambda: os.path.exists(la_), 15) and p.wait(10) == 0
        with open(la_) as f:
            neuf = la.DejaLa(int(f.read()))
        assert not prendre() and not prendre(True) and voles == []      # l'instant qui compte
        page = []
        fil = threading.Thread(target=lambda: page.append(demander('POST', '/api/entrer', {'billet': suite['billet']})))
        fil.start()
        fil.join(1)
        assert page == [] and voles == []                      # ni refusée, ni entendue par un autre : elle attend
        open(va, 'w').close()
        fil.join(20)
        t = time.monotonic()
        while page[-1][0] == 401 and time.monotonic() - t < 20:      # arrivée avant qu'il ait posé le billet : la page recommence
            page.append(demander('POST', '/api/entrer', {'billet': suite['billet']}))
        assert page[-1][0] == 200 and page[-1][1]['mot'] == suite['mot'], page
        jeton[0] = page[-1][1]['jeton']
        assert demander('GET', '/api/etat?vu=0')[0] == 200 and voles == [] and coups[0] > 100
    finally:
        fini.set()
        demander('POST', '/api/agir', {'action': 'quitter'}, patience=5)
        fin = attendre_que(lambda: neuf is None or neuf.poll() is not None, 20)
        if not fin:                                            # raté : rien ne reste ouvert derrière cet essai
            os.kill(neuf.pid, 9)
        p.kill()
        p.stdout.close()
    assert fin


TRACE = "ICI = os.path.dirname(os.path.abspath(__file__))\n"
TRACEUR = TRACE + """
def _trace(quoi):
    with open(%(trace)r, 'a+', encoding='utf-8') as f:
        f.seek(0)
        avant = [json.loads(x) for x in f]
        f.write(json.dumps({'version': %(version)d, 'quoi': quoi, 'pid': os.getpid(), 'mots': sys.argv[1:], 'drapeaux': [sys.flags.ignore_environment, sys.flags.no_user_site, sys.flags.dont_write_bytecode],
                            'encore': [x['pid'] for x in avant if x['pid'] != os.getpid() and DejaLa(x['pid']).poll() is None]}) + '\\n')
"""


@WINDOWS
def test_le_lanceur_se_rouvre_dans_sa_nouvelle_version(tmp_path, copie):  # noqa: F811
    """[R] Le vrai programme, d'un bout à l'autre : il voit la version nouvelle, le clic la prend, il s'en va, et le nouveau répond à la même adresse au billet laissé à la page, une seule fois. Jamais deux à la fois sur ce
    dossier : quand le second commence à y écrire, le premier n'existe plus."""
    trace, d = tmp_path / 'trace.txt', copie / 'cosmos'
    shutil.copytree(os.path.join(RACINE, 'cosmos', 'lanceur'), d / 'lanceur', ignore=shutil.ignore_patterns('__pycache__', 'essais'))
    for x in ('portable.py', 'index.html', 'reglages.json'):
        shutil.copy(os.path.join(RACINE, 'cosmos', x), d)
    f, vrai = d / 'lanceur' / 'maj.py', "ADRESSE, CHEMIN = 'https://github.com/%s', 'https'"
    assert vrai in f.read_text(encoding='utf-8')               # ce faux GitHub est un dossier : la seule chose changée dans le programme essayé, avec la trace
    f.write_text(f.read_text(encoding='utf-8').replace(vrai, 'ADRESSE, CHEMIN = %r, %r' % (maj.ADRESSE, 'file')), encoding='utf-8', newline='\n')
    (d / 'lanceur' / 'edition.json').write_text(json.dumps({'depot': VERS}), encoding='utf-8')
    source = (d / 'lanceur' / 'lanceur.py').read_text(encoding='utf-8')
    assert source.count(TRACE) == 1 and source.count("        epingle = lire_json(EPINGLE, {})\n") == 1
    version = lambda n: source.replace(TRACE, TRACEUR % {'trace': str(trace), 'version': n}).replace("        epingle = lire_json(EPINGLE, {})\n", "        _trace('ouvre')\n        epingle = lire_json(EPINGLE, {})\n")
    (d / 'lanceur' / 'lanceur.py').write_text(version(1), encoding='utf-8', newline='\n')
    g(copie, 'add', '-A')
    g(copie, 'commit', '-m', 'le lanceur')
    g(copie, 'push', 'origin', 'main')
    la_bas(copie, **{'cosmos|lanceur|lanceur.py': version(2)})
    mots = ['--sans-fenetre', '--donnees', str(tmp_path / 'mes données')]
    p = subprocess.Popen([sys.executable, '-B', str(d / 'lanceur' / 'lanceur.py'), *mots], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=dict(os.environ, PATH=os.environ['PATH'] + os.pathsep + os.path.join(os.environ['SystemRoot'], 'System32')))
    garde, jeton = [], ['']

    def demander(methode, chemin, corps=None):
        c = la.http.client.HTTPConnection('127.0.0.1', port, timeout=30)
        try:
            c.request(methode, chemin, json.dumps(corps) if corps is not None else None, {'Content-Type': 'application/json', 'X-Cosmos-Jeton': jeton[0]})
            r = c.getresponse()
            return r.status, json.loads(r.read() or b'{}')
        except OSError:
            return None, {}
        finally:
            c.close()
    etat = lambda: demander('GET', '/api/etat?vu=0')[1]
    try:
        adresse = p.stdout.readline().strip()
        port = int(re.search(r':(\d+)/', adresse)[1])
        jeton[0] = demander('POST', '/api/entrer', {'billet': adresse.split('billet=')[1]})[1]['jeton']
        garde.append(la.DejaLa(json.loads(trace.read_text(encoding='utf-8').splitlines()[0])['pid']))
        assert attendre_que(lambda: (lambda e: e['neuf']['la'] and e['maj']['phase'] == 'prete')(etat()), 30), etat()
        assert demander('POST', '/api/agir', {'action': 'maj'})[0] == 200
        assert attendre_que(lambda: etat()['maj']['phase'] != 'cours', 60)
        m = etat()['maj']
        assert m['phase'] == 'faite' and m['outils'], m
        ancien, vu, t = jeton[0], (None, {}), time.monotonic()
        while vu[0] != 200 and time.monotonic() - t < 40:      # comme la page : le billet ne sert qu'une fois, on s'arrête au premier oui
            vu = demander('POST', '/api/entrer', {'billet': m['suite']['billet']})
            time.sleep(0.2)
        assert vu[0] == 200, vu
        lignes = [json.loads(x) for x in trace.read_text(encoding='utf-8').splitlines()]
        garde.append(la.DejaLa(lignes[-1]['pid']))
        assert vu[1]['mot'] == m['suite']['mot'] and vu[1]['jeton'] != ancien and demander('GET', '/api/etat?vu=0')[0] == 401      # l'ancien jeton ne vaut plus rien
        assert demander('POST', '/api/entrer', {'billet': m['suite']['billet']})[0] == 401
        assert [(x['version'], x['mots'], x['encore']) for x in lignes] == [(1, mots, []), (2, mots, [])] and lignes[1]['drapeaux'] == [1, 1, 1] and garde[0].poll() == 0
        jeton[0] = vu[1]['jeton']
        assert etat()['neuf']['retour'] == {'session': None} and json.loads((tmp_path / 'mes données' / 'lanceur' / 'ouvert.json').read_text())['port'] == port
        assert attendre_que(lambda: etat()['maj']['phase'] == 'prete') and etat()['neuf']['la'] is False
    finally:
        demander('POST', '/api/agir', {'action': 'quitter'})
        ouverts = lambda: [n for n in ([json.loads(x)['pid'] for x in trace.read_text(encoding='utf-8').splitlines()] if trace.exists() else []) if la.DejaLa(n).poll() is None]
        fini = attendre_que(lambda: not ouverts(), 20)
        for n in ouverts():                                    # raté : rien ne reste ouvert derrière cet essai
            os.kill(n, 9)
        p.kill()
        p.stdout.close()
        p.stderr.close()
    assert fini and p.wait(10) == 0 and sorted(os.listdir(tmp_path / 'mes données' / 'lanceur')) == ['agents', 'maj.verrou', 'vide']


# ================================================================ ce qui est promis par écrit
def test_les_promesses_ecrites():
    """[A] Le tableau du réseau dit la question, dans les deux langues, à côté de ce qui reste vrai."""
    with open(os.path.join(RACINE, 'README.md'), encoding='utf-8') as f:
        lisez = f.read()
    fr, en = re.split(r'\n(?:## In English|# The cosmos)\n', lisez)   # le titre qui sépare les deux langues, selon le dépôt
    assert 'Aucune mise à jour ne se fait seule.' in fr and 'Nothing updates by itself.' in en
    ligne = lambda texte, *mots: [l for l in texte.split('\n') if l.startswith('| ') and all(m in l for m in mots)]
    assert len(ligne(fr, 'toutes les trois heures', 'à la fin de chaque session', 'sans clic', 'un seul numéro', 'METTRE À JOUR', '`cosmos/lanceur/edition.json`')) == 1
    assert len(ligne(en, 'every three hours', 'at the end of each session', 'without a click', 'a single number', 'UPDATE', '`cosmos/lanceur/edition.json`')) == 1
    assert 'un clic de la personne, à chaque fois' in maj.__doc__ and 'Aucun fichier ne change avant ce clic' in maj.__doc__

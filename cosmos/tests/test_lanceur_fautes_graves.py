# -*- coding: utf-8 -*-
"""Les gardes du lanceur qu'aucun essai ne voyait tomber (24/12/2026) : une faute glissée dans chacune passait tous les essais.

Chaque essai joue ce que fait un inconnu (un site menteur, un texte piégé, un programme posé à côté, un autre compte de l'ordinateur) et regarde ce qui est lancé, montré, écrit ou refusé.
Entre crochets, à la fin de la première ligne : la faute de rapports_cloud/mutations_lanceur_5/fautes.md que l'essai voit. Rien ne sort de la machine : les sites sont des dossiers, les agents sont faux."""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import threading
import tracemalloc
import types
import zipfile

import pytest

import test_lanceur as base
from test_lanceur import Fenetre, ciel, ed, f, fabriquer, faux, juste, la, monde, ouvrir, sans_agent  # noqa: F401
from test_lanceur_depart import dossier, ouvrir as double_clic, windows  # noqa: F401
from test_lanceur_droits import B, POSH, cite, ici, juge  # noqa: F401
from test_lanceur_maj import SUJET, VERS, copie, etat, g, index, la_bas, ouvert  # noqa: F401
from test_lanceur_relecture import CLAUDE
from test_lanceur_relecture_2 import attendre_que
from test_lanceur_session import GIT, clone, depot  # noqa: F401
import maj

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NODE = shutil.which('node')                                    # avant qu'un essai change le chemin
UNIX = pytest.mark.skipif(os.name != 'posix', reason='Windows n\'a pas ces droits par compte (0700)')
SHELL = pytest.mark.skipif(sys.platform == 'win32', reason='cosmos.sh est pour Linux et macOS ; Windows a Cosmos.cmd')
TRICHE = '#!/bin/sh\necho "$0" >> "%s"\nexit 1\n'


def poser_un_faux(ou, *noms, trace):
    """Des programmes qui portent le nom des vrais et notent qu'on les a lancés."""
    ou.mkdir(parents=True, exist_ok=True)
    for n in noms:
        if sys.platform == 'win32':                            # un vrai programme de Windows, sous un faux nom : il échoue aussitôt, sans rien faire
            shutil.copy(os.path.join(os.environ['SystemRoot'], 'System32', 'whoami.exe'), ou / (n + '.exe'))
        else:
            (ou / n).write_text(TRICHE % trace, encoding='utf-8')
            (ou / n).chmod(0o755)


def sans_partir(monkeypatch):
    """La mise à jour s'arrête au moment de demander le code. Rend ce qui aurait été lancé : [commande, …]. Tout le reste est vrai."""
    demandes, vrai = [], maj._lancer
    monkeypatch.setattr(maj, '_lancer', lambda c, *a, **k: (demandes.append(c), (1, 'mise à jour impossible (git fetch : essai)\n'))[1] if 'recevoir' in c else vrai(c, *a, **k))
    return demandes


# ================================================================ mettre à jour : un seul dépôt, et nos propres programmes
@pytest.mark.parametrize('adresse', [
    'https://github.com/une-personne/cosmos-faux.git', 'https://github.com/une-personne/cosmos/faux', 'https://github.com/une-personne/cosmos.git-faux', 'https://github.com/une-personne/cosmos.git/../../inconnu/cosmos',
    'https://ailleurs.example/github.com/une-personne/cosmos.git', 'https://ailleurs.example/https://github.com/une-personne/cosmos', 'https://github.com.ailleurs.example/une-personne/cosmos.git',
    'https://github.com@ailleurs.example/une-personne/cosmos.git', 'https://github.com/inconnu/cosmos.git', 'http://github.com/une-personne/cosmos.git'])
def test_une_adresse_qui_ressemble_a_la_bonne_n_est_pas_suivie(tmp_path, copie, monkeypatch, adresse):  # noqa: F811
    """Le code d'un inconnu ne vient pas d'une adresse qui commence, finit ou s'écrit presque comme celle du dépôt [M18, M19, M21]."""
    monkeypatch.setattr(maj, 'ADRESSE', 'https://github.com/%s')
    g(copie, 'remote', 'set-url', 'origin', adresse)
    demandes, L, avant = sans_partir(monkeypatch), ouvert(tmp_path), etat(copie)
    L.mettre_a_jour()
    assert (L.etat['maj']['phase'], L.etat['maj']['code']) == ('refus', 'autre') and demandes == [] and etat(copie) == avant


@pytest.mark.parametrize('adresse', ['https://github.com/une-personne/cosmos', 'https://github.com/une-personne/cosmos.git', 'https://github.com/une-personne/cosmos/', 'https://github.com/Une-Personne/Cosmos.git'])
def test_la_bonne_adresse_est_suivie_sous_ses_formes_ordinaires(tmp_path, copie, monkeypatch, adresse):  # noqa: F811
    """Le contraire de l'essai d'avant : « .git », une barre ou une majuscule de plus, et la personne garde sa mise à jour [M23]."""
    monkeypatch.setattr(maj, 'ADRESSE', 'https://github.com/%s')
    g(copie, 'remote', 'set-url', 'origin', adresse)
    demandes, L = sans_partir(monkeypatch), ouvert(tmp_path)
    L.mettre_a_jour()
    assert len(demandes) == 1 and L.etat['maj']['code'] == 'reseau'


def test_la_mise_a_jour_ne_prend_pas_un_python_pose_dans_le_chemin(tmp_path, copie, monkeypatch):  # noqa: F811
    """Un « python3 » posé dans un dossier du chemin n'est pas lancé pendant la mise à jour : c'est le Python du lanceur qui sert, deux fois [M25]."""
    trace, vus, vrai = tmp_path / 'joue', [], maj._lancer
    monkeypatch.setattr(maj, '_lancer', lambda c, *a, **k: (vus.append(c), vrai(c, *a, **k))[1])
    poser_un_faux(tmp_path / 'pose', 'python3', 'python', trace=trace)
    monkeypatch.setenv('PATH', str(tmp_path / 'pose') + os.pathsep + os.environ['PATH'])
    la_bas(copie, **{'README.md': 'neuf\n'})
    L = ouvert(tmp_path)
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and (copie / 'README.md').read_text(encoding='utf-8') == 'neuf\n' and not trace.exists()
    lancee, = [c for c in vus if 'recevoir' in c]
    assert [x for x in lancee if 'python' in os.path.basename(x).lower() and not os.path.isabs(x)] == []


def test_la_mise_a_jour_ne_prend_pas_un_git_pose_dans_la_copie(tmp_path, copie, monkeypatch):  # noqa: F811
    """Un « git » arrivé avec la copie n'est pas lancé, même quand le chemin de la personne contient « . » [M26]."""
    trace, vus = tmp_path / 'joue', []
    poser_un_faux(copie, 'git', trace=trace)
    g(copie, 'config', 'core.excludesFile', str(tmp_path / 'ignores'))
    (tmp_path / 'ignores').write_text('/git\n/git.exe\n', encoding='utf-8')
    monkeypatch.chdir(copie)
    monkeypatch.setenv('PATH', '.' + os.pathsep + os.environ['PATH'])
    demandes, vrai = sans_partir(monkeypatch), maj._lancer
    monkeypatch.setattr(maj, '_lancer', lambda c, *a, **k: (vus.append(c[0]), vrai(c, *a, **k))[1])
    L = ouvert(tmp_path)
    assert L.etat['maj']['du'] and not trace.exists()          # lire la date de la copie, à l'ouverture
    L.mettre_a_jour()                                          # puis tout ce qui se demande à git avant de partir
    assert len(demandes) == 1 and not trace.exists() and all(map(os.path.isabs, vus))


def test_le_depot_des_reglages_ne_donne_pas_le_code(tmp_path, copie):  # noqa: F811
    """RÉGLAGES dit où partent les envois. Un inconnu qui y fait écrire son dépôt ne fait pas venir son code pour autant [G03]."""
    L, bon, sien = ouvert(tmp_path), copie.parent / 'monde' / 'une-personne' / 'cosmos.git', copie.parent / 'monde' / 'quelqu-un' / 'd-autre.git'
    la_bas(copie, **{'README.md': 'neuf\n'})
    shutil.copytree(bon, sien)
    L.regler('depot', 'quelqu-un/d-autre')
    assert L.etat['reglages']['depot'] == 'quelqu-un/d-autre'
    g(copie, 'remote', 'set-url', 'origin', sien.as_posix())
    avant = etat(copie), g(copie, 'for-each-ref')
    L.mettre_a_jour()
    assert L.etat['maj']['code'] == 'autre' and (etat(copie), g(copie, 'for-each-ref')) == avant
    g(copie, 'remote', 'set-url', 'origin', bon.as_posix())    # et la bonne copie se met à jour, quoi que disent les réglages
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and (copie / 'README.md').read_text(encoding='utf-8') == 'neuf\n'


# ================================================================ un lien écrit par un inconnu
@pytest.mark.parametrize('adresse', [
    'file://exemple.org/x', 'ms-word://exemple.org/x', 'search-ms://exemple.org/x', 'ftp://exemple.org/x', 'smb://exemple.org/x',
    'http://exemple.org.127.0.0.1/', 'https://exemple.org.1/', 'http://nas.box.lan/', 'http://a.routeur.local/reglages', 'http://x.y.internal:8080/', 'http://a.b.localhost/', 'http://a.b.home.arpa/'])
def test_un_lien_n_ouvre_ni_un_programme_ni_la_maison(f, monkeypatch, adresse):  # noqa: F811
    """Un lien du wiki n'ouvre que le web : ni un programme (« ms-word:// »), ni une machine de la maison cachée derrière un début de nom ordinaire [L01, L06]."""
    ouvertes = []
    monkeypatch.setattr(la.webbrowser, 'open', lambda a: ouvertes.append(a) or True)
    assert f.carte('dehors', adresse.encode())[0] == 400 and f.agir({'action': 'dehors', 'adresse': adresse})[0] == 400 and ouvertes == []


CLIC = r"""const lire = require('fs').readFileSync, [carte, page] = process.argv.slice(1, 3).map((f) => lire(f, 'utf8'));
for (const [texte, debut] of [[carte, '  if (/^\\/carte'], [page, "  for (const genre of ['click'"]]) {
  const suite = [], poser = (genre, faire) => suite.push([genre, faire]), dehors = [], i = texte.indexOf(debut), bloc = texte.slice(i, texte.indexOf('\n  });\n', i) + 6);
  new Function('location', 'document', 'addEventListener', 'fetch', 'agir', bloc)(new URL('http://127.0.0.1:5/carte/cle/'), { addEventListener: poser }, poser, (u, o) => { dehors.push(o.body); return Promise.resolve({ ok: true }); }, (x, o) => dehors.push(o.adresse));
  const restent = process.argv.slice(3).filter((u) => { let tenu = false; const { origin, href } = new URL(u); for (const [g, f] of suite) if (g === 'click') f({ button: 0, target: { closest: () => ({ origin, href }) }, preventDefault: () => { tenu = true; } }); return !tenu; });
  console.log(JSON.stringify({ restent, dehors }));
}"""


@pytest.mark.skipif(not NODE, reason='node absent : c\'est lui qui joue le clic')
def test_un_lien_qui_commence_comme_notre_adresse_sort_de_la_fenetre():
    """« http://127.0.0.1:5@ailleurs.example » commence comme le lanceur et mène chez un inconnu : un clic ne l'ouvre pas dans notre fenêtre, qui ne prévient pas des faux sites [J02, J08]."""
    chez_nous, dehors = ['http://127.0.0.1:5/carte/cle/#vers=1,2,3,4'], ['http://127.0.0.1:5@ailleurs.example/x', 'http://127.0.0.1:50/x', 'http://127.0.0.1:5.ailleurs.example@a.org/']
    r = subprocess.run([NODE, '-e', CLIC, os.path.join(RACINE, 'cosmos', 'interface.js'), os.path.join(RACINE, 'cosmos', 'lanceur', 'page', 'lanceur.js'), *chez_nous, *dehors], capture_output=True, encoding='utf-8')
    assert [json.loads(x) for x in r.stdout.splitlines()] == [{'restent': chez_nous, 'dehors': dehors}] * 2, r.stderr      # la carte, puis l'écran du lanceur


# ================================================================ un texte écrit par un inconnu
@pytest.mark.parametrize('signe', [*range(0x202a, 0x202f), *range(0x2066, 0x206a)], ids='U+{:04X}'.format)
def test_aucun_signe_ne_fait_lire_l_ecran_a_l_envers(f, signe):  # noqa: F811
    """Neuf signes changent le sens de lecture : « gro.elpmexe » se lirait « exemple.org ». L'écran n'en reçoit aucun [L13]."""
    f.L.poser('sites', liste=[{'site': 'a.org', 'raison': 'x%cgro.b' % signe}])
    code, corps, _ = f.demander('GET', '/api/etat?vu=0', X_Cosmos_Jeton=f.jeton)
    assert code == 200 and json.loads(corps)['sites']['liste'][0]['raison'] == 'x\ufffdgro.b'


def test_un_titre_de_la_carte_ne_se_lit_pas_a_l_envers(tmp_path):
    """Un titre vient d'un inconnu : la carte le reçoit sans les deux signes qui forcent le sens de lecture [Y02]."""
    t = monde()
    t['titres'][3][0][:] = ['Prix \u202dgro.elpmexe\u202c du vent'.encode(), 'Prix \u202egro.elpmexe\u202c du vent'.encode()] + [b'Sage'] * 298
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', t))) as x:
        lus = [x.carte('tuiles/oa/textes.bin', Range='bytes=%d-%d' % (k * ciel.FENTE, (k + 1) * ciel.FENTE - 1))[1].decode('utf-8').split('\t')[0] for k in range(x.L.ciel.n)]
    pieges = [t for t in lus if t != 'Sage']
    assert len(lus) == 300 and len(pieges) == 2 and all(t.startswith('Prix gro.elpmexe') and '\u202d' not in t and '\u202e' not in t for t in pieges)


def test_la_carte_ne_lit_aucun_brouillon_par_un_detour(f, tmp_path, monkeypatch):  # noqa: F811
    """Une question que la personne garde pour elle ne se lit pas depuis la carte, même en remontant par « .. » ou, sous Windows, par « \\ » [C02, C03, C05]."""
    wiki, detour = tmp_path / 'depot' / 'wiki', 'problematiques/..\\brouillon\\sujets\\p2.md'
    pages = {'index.json': 'x', 'problematiques/p1.md': 'x', 'brouillon/sujets/p2.md': 'A MOI', 'brouillon/p3.md': 'A MOI'}
    for nom, texte in dict(pages, **({} if sys.platform == 'win32' else {detour: 'A MOI'})).items():      # ailleurs que sous Windows, ce détour est un nom de fichier : il existe, pour que l'essai juge le nom demandé
        (wiki / nom).parent.mkdir(parents=True, exist_ok=True)
        (wiki / nom).write_text(texte)
    monkeypatch.setattr(la, 'DEPOT', str(tmp_path / 'depot'))
    assert [f.carte('wiki/' + x)[0] for x in ('index.json', 'problematiques/p1.md')] == [200, 200]
    for x in ('brouillon/p3.md', 'index.json/../brouillon/sujets/p2.md', 'problematiques/p1.md/../../brouillon/sujets/p2.md', 'problematiques/../brouillon/sujets/p2.md', 'problematiques/../brouillon/p3.md', 'problematiques/./../brouillon/p3.md',
              'suivi/../brouillon/p3.md', 'problematiques/%2e%2e/brouillon/p3.md', 'problematiques/..%2fbrouillon/p3.md', detour, detour.replace('\\', '%5c')):
        code, corps, _ = f.carte('wiki/' + x)
        assert code == 404 and b'A MOI' not in corps, x


def test_la_carte_ne_lit_aucun_brouillon_par_un_lien(f, tmp_path, monkeypatch):  # noqa: F811
    """Un lien rangé parmi les pages du wiki mène aux brouillons : la carte ne le suit pas. Un lien vers une autre page du wiki, si."""
    wiki = tmp_path / 'depot' / 'wiki'
    for nom, texte in {'problematiques/p1.md': 'x', 'brouillon/sujets/p2.md': 'A MOI', 'suivi/prob-1/p3.md': 'y'}.items():
        (wiki / nom).parent.mkdir(parents=True, exist_ok=True)
        (wiki / nom).write_text(texte)
    base.lier(wiki / 'problematiques' / 'lien', wiki / 'brouillon' / 'sujets')
    base.lier(wiki / 'problematiques' / 'autre', wiki / 'suivi' / 'prob-1')
    monkeypatch.setattr(la, 'DEPOT', str(tmp_path / 'depot'))
    code, corps, _ = f.carte('wiki/problematiques/lien/p2.md')
    assert code == 404 and b'A MOI' not in corps
    assert [f.carte('wiki/' + x)[0] for x in ('problematiques/p1.md', 'problematiques/autre/p3.md')] == [200, 200]


# ================================================================ un autre compte du même ordinateur
class Systeme:
    """La liste des liaisons que tient le système (/proc/net/tcp et tcp6), telle que l'essai la dit. Le lanceur est au compte 1000."""
    TETE = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n'

    def __init__(self, fenetre, dossier, monkeypatch):  # noqa: F811
        self.f, self.v4, self.v6 = fenetre, dossier / 'tcp', dossier / 'tcp6'
        monkeypatch.setattr(os, 'getuid', lambda: 1000, raising=False)
        monkeypatch.setattr(sys, 'byteorder', 'little')
        monkeypatch.setattr(la, 'open', lambda f, *a, **k: open({'/proc/net/tcp': self.v4, '/proc/net/tcp6': self.v6}.get(f, f), *a, **k), raising=False)

    def entrer(self, billet, v4=(), v6=()):
        """Une demande d'entrée part ; juste avant, le système dit ces lignes : [(port d'arrivée ou None pour le nôtre, compte, état)]. Rend le code de la réponse."""
        with base.socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            lui = s.getsockname()[1]
            for fichier, avant, lignes in ((self.v4, '', v4), (self.v6, '0000000000000000FFFF0000', v6)):
                fichier.write_text(self.TETE + ''.join('   0: %s0100007F:%04X %s0100007F:%04X %s 00000000:00000000 00:00000000 00000000 %5d        0 1 1 0 20 4 30 10 -1\n'
                                                       % (avant, lui, avant, vers or self.f.port, dans, compte) for vers, compte, dans in lignes), encoding='ascii')
            s.connect(('127.0.0.1', self.f.port))
            corps = json.dumps({'billet': billet}).encode()
            s.sendall(b'POST /api/entrer HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n' % (self.f.port, len(corps)) + corps)
            return int(s.recv(4096).split()[1])


@pytest.fixture
def systeme(f, tmp_path, monkeypatch):  # noqa: F811
    return Systeme(f, tmp_path, monkeypatch)


def test_un_autre_compte_n_entre_pas_par_l_autre_liste(f, systeme):  # noqa: F811
    """Un autre compte qui passe par une adresse IPv6 (« ::ffff:127.0.0.1 ») n'est noté que dans la seconde liste du système : il n'entre pas non plus, et le billet reste bon pour la personne [A03]."""
    billet = f.L.billet()
    assert systeme.entrer(billet, v6=[(None, 1001, '01')]) == 403
    assert systeme.entrer(billet, v6=[(None, 1000, '01')]) == 200


def test_seule_la_liaison_qui_vient_ici_compte(f, systeme):  # noqa: F811
    """Du même port, une autre liaison peut partir ailleurs : celle de la personne ne cache pas un voleur, et celle d'un autre n'empêche pas la personne d'ouvrir sa fenêtre [A04]."""
    billet = f.L.billet()
    assert systeme.entrer(billet, v4=[(443, 1000, '01'), (None, 1001, '01')]) == 403
    assert systeme.entrer(billet, v4=[(443, 0, '06'), (8080, 1001, '01'), (None, 1000, '01')]) == 200


@UNIX
def test_le_dossier_prive_nait_ferme(tmp_path, monkeypatch):
    """Réglages, reçus et clé : aucun autre compte n'entre dans leur dossier, pas même entre sa création et le moment où ses droits sont repris [D01]."""
    monkeypatch.setattr(la.os, 'chmod', lambda *a, **k: None)  # ce moment-là n'arrive jamais : ne reste que ce que la création a donné
    masque = os.umask(0)
    try:
        L = la.Lanceur(str(tmp_path / 'donnees'))
    finally:
        os.umask(masque)
    assert os.stat(L.a_moi).st_mode & 0o777 == 0o700


@UNIX
def test_un_dossier_prive_deja_la_est_referme(tmp_path):
    """Fait par une version d'avant ou par un autre programme, il était lisible par les autres comptes : le lanceur le ferme en s'ouvrant [D02]."""
    d = tmp_path / 'donnees' / 'lanceur'
    d.mkdir(parents=True)
    d.chmod(0o755)
    la.Lanceur(str(tmp_path / 'donnees'))
    assert os.stat(d).st_mode & 0o777 == 0o700


# ================================================================ partir : l'agent du oui, une seule fois
class Guichet:
    """Le verrou du lanceur. Un autre fil ne peut rien changer tant qu'il est tenu ; dès qu'il est rendu par le fil de l'essai, « ensuite » passe : c'est le premier instant possible."""

    def __init__(self, vrai, ensuite):
        self.vrai, self.ensuite, self.fil, self.tenu = vrai, ensuite, threading.current_thread(), 0

    def __enter__(self):
        self.vrai.__enter__()
        self.tenu += 1

    def __exit__(self, *a):
        self.tenu -= 1
        libre = not self.tenu
        self.vrai.__exit__(*a)
        if libre and threading.current_thread() is self.fil:
            self.ensuite()

    def __getattr__(self, nom):
        return getattr(self.vrai, nom)


@pytest.fixture
def deux_agents(tmp_path):
    """(le lanceur, prêt avec claude, avertissement lu ; l'état de codex, qui se paie à la clé, tel qu'un clic le poserait)."""
    faux.poser(str(tmp_path / 'faux'), {'claude': CLAUDE, 'codex': {'compte': 'apiKey', 'semaine': [10, None]}})
    L = ouvrir(tmp_path, jusque=None)
    etats = {}
    for cle in ('codex', 'claude'):                            # pas « regler » : il relirait l'agent dans un autre fil, qui pourrait finir après nous
        L.reglages = L.etat['reglages'] = dict(L.reglages, agent=cle)
        L.regarder_agents()
        etats[cle] = L.choisi, L.etat['agent'], L.etat['limites']
    L.agir('averti', {'agent': 'claude'})
    assert [etats[c][0]['cle'] for c in etats] == ['codex', 'claude'] and etats['codex'][1]['mode'] == 'cle' and L.etat['agent']['argent'] == 'non'
    return L, etats['codex']


DEMANDE = {'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}, 'agent': 'claude'}


@pytest.mark.parametrize('quand', ['depart', 'ouverture'])
def test_seul_l_agent_du_oui_travaille(deux_agents, monkeypatch, quand):
    """La personne dit oui pour un agent, puis un clic en choisit un autre, payé à la clé : la session ouvre celui du oui, jamais l'autre [P02, P03]."""
    (L, autre), ouverts, donner = deux_agents, [], deux_agents[0].donner

    def clic():
        L.choisi, L.etat['agent'], L.etat['limites'] = autre

    def ouvre(depot, a_moi, agent, *a, **k):  # noqa: F811
        ouverts.append(agent['cle'])
        raise ed.Refus('essai', '')                            # la suite ne regarde plus cet essai
    monkeypatch.setattr(la.session, 'Session', ouvre)
    if quand == 'depart':                                      # dès que la demande est jugée
        monkeypatch.setattr(L, 'cond', Guichet(L.cond, clic))
    else:                                                      # le fil de la session est parti, il n'a encore rien lu
        monkeypatch.setattr(L, 'donner', lambda *a: (clic(), donner(*a)))
    L.partir(dict(DEMANDE))
    L.fil.join(30)
    assert L.choisi['cle'] == 'codex' and ouverts == ['claude']


def test_deux_clics_au_meme_instant_n_ouvrent_qu_une_session(deux_agents, monkeypatch):
    """Le second clic arrive au premier instant où il peut passer : le don n'est pas dépensé deux fois [P09]."""
    L, partis, attend, clics = deux_agents[0], [], threading.Event(), []

    def second():
        if L.etat['session']['phase'] == 'prepare' and not clics:
            clics.append(1)
            L.partir(dict(DEMANDE))
    monkeypatch.setattr(L, 'donner', lambda *a: (partis.append(1), attend.wait(30)))
    monkeypatch.setattr(L, 'cond', Guichet(L.cond, second))
    try:
        L.partir(dict(DEMANDE))
    finally:
        attend.set()
    L.fil.join(30)
    base.au_repos()
    assert clics == [1] and partis == [1]


# ================================================================ une édition venue de loin
@pytest.mark.parametrize('mots', [['HTTPS://127.0.0.1:9/x/'], ['Https://127.0.0.1:9/x/'], ['http://127.0.0.1:9/x/'], ['ftp://127.0.0.1:9/x/'], ['HTTPS://127.0.0.1:9/x/', '--empreinte', '']], ids=lambda m: ' '.join(m).split(':')[0] + (' vide' if len(m) > 1 else ''))
def test_une_edition_lointaine_sans_empreinte_n_est_jamais_prise(tmp_path, capsys, monkeypatch, mots):
    """Sans empreinte, n'importe quel site pourrait donner une fausse édition. « HTTPS:// » en majuscules est loin aussi : rien ne s'ouvre, rien n'est écrit [E04]."""
    def s_ouvre(*a):
        raise AssertionError('le lanceur s\'est ouvert sur une édition que rien ne vérifie')
    monkeypatch.setattr(la, 'Lanceur', s_ouvre)
    with pytest.raises(SystemExit) as e:
        la.principal(['--sans-fenetre', '--donnees', str(tmp_path / 'd'), '--edition', *mots])
    assert e.value.code == 2 and 'empreinte' in capsys.readouterr().err and not (tmp_path / 'd').exists()


# ================================================================ ce qu'un agent trompé fait lancer
@pytest.mark.parametrize('option', ['-A', '-B', '-C', '-m'])
def test_rg_ne_fouille_pas_les_brouillons_par_une_option_mal_lue(option, ici):  # noqa: F811
    """« rg -B 5 consignes » cherche « consignes » partout, brouillons compris. Le lieu manque : c'est refusé, pour chacune des options qui attendent un nombre [N04]."""
    for c in ('rg %s 5 consignes', 'rg %s +5 consignes', 'rg -i %s 5 consignes', 'rg %s 5 consignes -n'):
        c = c % option
        assert not juge(c, ici) and not juge(POSH + cite(c), ici) and not juge('bash -lc ' + cite(c), ici), c
    assert juge('rg %s 5 verdict consignes' % option, ici)     # avec son lieu, la même recherche passe


LIT = " -lc '%s'" % 'python outils/wiki.py verifier'


@pytest.mark.parametrize('debut', ['/usr/../proc/self/cwd/', '/bin/../../proc/self/cwd/', '/proc/self/cwd/', '//proc/self/cwd/', '/dev/../proc/self/cwd/'])
def test_un_bash_de_l_agent_n_est_pas_lance_par_un_detour(ici, debut):  # noqa: F811
    """L'agent a écrit un « bash » à lui dans son dossier. Un chemin qui y revient par « .. » ne le fait pas lancer à la place du vrai [B04]."""
    assert juge('/bin/bash' + LIT, ici) and not juge('"%s%s/bash"' % (debut, B) + LIT, ici)


def test_un_bash_de_l_agent_n_est_pas_lance_quand_cosmos_est_ouvert_par_un_lien(ici, tmp_path):  # noqa: F811
    """Cosmos est ouvert par un lien : le même « bash » de l'agent a alors deux adresses. Ni l'une ni l'autre ne le fait lancer [B06]."""
    base.lier(tmp_path / 'par_un_lien', os.path.dirname(ici))
    lien, vrai = str(tmp_path / 'par_un_lien' / 'wiki'), os.path.realpath(ici)
    assert juge('/bin/bash' + LIT, lien)
    for x in (vrai, lien):
        assert not juge('"%s/%s/bash"' % (x.replace(os.sep, '/'), B) + LIT, lien), x


def test_un_bash_de_l_agent_n_est_pas_lance_par_un_raccourci_pose_dehors(ici, tmp_path):  # noqa: F811
    """Un raccourci, hors de Cosmos, mène droit au dossier où l'agent écrit : le « bash » qui s'y trouve reste celui de l'agent, et n'est pas lancé [B06, sous sa forme d'aujourd'hui]."""
    chez_lui = os.path.join(ici, *B.split('/'))
    open(os.path.join(chez_lui, 'bash'), 'w').close()
    base.lier(tmp_path / 'raccourci', chez_lui)
    (tmp_path / 'ordinaire').mkdir()
    lieu = str(tmp_path).replace(os.sep, '/')
    assert juge('"%s/ordinaire/bash"' % lieu + LIT, ici) and not juge('"%s/raccourci/bash"' % lieu + LIT, ici)


# ================================================================ un programme posé à côté de cosmos.sh
TEMOIN = """import json, os, sys
print(json.dumps([sys.executable, os.environ['PATH'].split(':'), sys.argv[1:]]))"""


@SHELL
@pytest.mark.parametrize('avant', ['', '.:', ':', 'cosmos:', './cosmos:', '..:', '::.:cosmos/../cosmos:'], ids=['ordinaire', 'point', 'vide', 'dossier', 'point-dossier', 'parent', 'melange'])
@pytest.mark.parametrize('apres', ['', ':', ':.'], ids=['', 'fin-vide', 'fin-point'])
def test_cosmos_sh_ne_lance_aucun_programme_pose_a_cote(tmp_path, avant, apres):
    """Un « python3 » ou un « dirname » téléchargé dans le dossier où l'on est n'est jamais lancé, et le lanceur ne reçoit que des dossiers entiers dans son chemin [H01, H02, H03, H06]."""
    d, trace = tmp_path / 'le cosmos', tmp_path / 'joue'
    (d / 'cosmos' / 'lanceur').mkdir(parents=True)
    shutil.copy(os.path.join(RACINE, 'cosmos.sh'), d)
    (d / 'cosmos' / 'lanceur' / 'lanceur.py').write_text(TEMOIN)      # il dit comment on l'a lancé, à la place du vrai
    for ou in (d, d / 'cosmos', tmp_path):
        poser_un_faux(ou, 'python3', 'python', 'python3.13', 'dirname', 'uname', 'git', trace=trace)
    r = subprocess.run(['/bin/sh', 'cosmos.sh', '--un', 'deux mots'], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                       env={'PATH': avant + os.path.dirname(sys.executable) + ':/usr/bin:/bin' + apres, 'HOME': str(tmp_path), 'LANG': 'C.UTF-8'})
    assert r.returncode == 0 and not trace.exists(), (r.stderr, trace.exists() and trace.read_text())
    python, chemin, mots = json.loads(r.stdout)
    assert os.path.isabs(python) and str(tmp_path) not in python and all(map(os.path.isabs, chemin)) and mots == ['--un', 'deux mots']


@SHELL
@pytest.mark.parametrize('maison', [None, ''], ids=['absent', 'vide'])
def test_sans_dossier_personnel_le_chemin_reste_entier(tmp_path, monkeypatch, maison):
    """HOME manque : un « git » posé dans « .local/bin », là où l'on est, n'entre pas pour autant dans le chemin des programmes [K05]."""
    trace = tmp_path / 'joue'
    poser_un_faux(tmp_path / '.local' / 'bin', 'git', trace=trace)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv('COSMOS_LOCAUX')
    monkeypatch.setenv('PATH', '/nulle/part')
    monkeypatch.delenv('HOME', raising=False) if maison is None else monkeypatch.setenv('HOME', maison)
    la.agents.completer()
    assert all(map(os.path.isabs, os.environ['PATH'].split(':')))
    subprocess.run(['/bin/sh', '-c', 'git --version'], capture_output=True)      # comme l'outil du wiki, qui l'appelle par son nom
    assert not trace.exists()


# ================================================================ le premier démarrage sous Windows
@windows
def test_un_faux_python_qui_s_ouvre_bien_n_est_ni_range_ni_lance(dossier, tmp_path):  # noqa: F811
    """Un site menteur donne un Python à lui, bien fait mais d'une autre empreinte : rien n'est sorti du paquet, rien n'est rangé, et la fenêtre le dit [V04]."""
    with zipfile.ZipFile(tmp_path / 'python.zip', 'w') as z:
        for n in ('pythonw.exe', 'python.exe', 'python3.dll', 'python314.zip', 'python314._pth'):
            z.writestr(n, b'pas un vrai programme')
    code, dit = double_clic(dossier, tmp_path / 'python.zip')
    assert code == 1 and b'attendu' in dit and sorted(os.listdir(dossier)) == ['Cosmos.cmd', 'cosmos']


# ################################################################ les fautes moins graves : la personne est mal servie, aucun inconnu n'y gagne
# ================================================================ mettre à jour : dire ce qui est venu, et ne jamais rester bloqué
@pytest.mark.parametrize('venus', [{'NOTE.md.py': 'x\n'}, {'wiki|problematiques|q.md': 'une page\n', 'cosmos|neuf.py': 'x\n'}, 'deplace'], ids=['deux-noms', 'avec-des-sujets', 'deplace'])
def test_du_code_venu_ne_passe_pas_pour_du_texte(tmp_path, copie, venus):  # noqa: F811
    """Un programme au nom de texte, du code arrivé avec des sujets, une consigne changée en page : le lanceur sait qu'il doit être relancé [M05, M30, M31]."""
    L = ouvert(tmp_path)
    if venus == 'deplace':
        d = la_bas(copie, **{'wiki|note.md': 'x\n'})
        g(copie, 'pull', '--ff-only', 'origin', 'main')
        g(d, 'mv', 'wiki/consignes/plan.md', 'wiki/problematiques/plan.md')
        venus = {}
    la_bas(copie, **(venus or {'wiki|note.md': 'y\n'}))
    assert maj.recevoir(str(copie), VERS, L.verrou_maj)['outils'] is True


@pytest.mark.parametrize('muette, attendu', [('diff', 'outils'), ('HEAD', 'refus')])
def test_git_qui_ne_repond_plus_ne_fait_pas_dire_tout_va_bien(tmp_path, copie, monkeypatch, muette, attendu):  # noqa: F811
    """Git ne dit pas ce qui a changé : on fait comme si du code était venu. Il ne dit pas où en est la copie : elle n'est pas « à jour » [M28, M29]."""
    vrai, L = maj._lancer, ouvert(tmp_path)
    la_bas(copie, **{'README.md': 'neuf\n'})
    monkeypatch.setattr(maj, '_lancer', lambda c, *a, **k: (128, '') if muette in c else vrai(c, *a, **k))
    if attendu == 'outils':
        assert maj.recevoir(str(copie), VERS, L.verrou_maj)['outils'] is True
    else:
        L.mettre_a_jour()
        assert L.etat['maj']['phase'] == 'refus' and L.etat['maj']['code'] == 'inconnue'


@pytest.mark.skipif(not GIT, reason='git absent')
def test_une_copie_sans_etat_n_a_pas_de_tete(tmp_path, monkeypatch):
    """« git rev-parse HEAD » échoue mais répète « HEAD » : une question ratée n'a pas de réponse [M14]."""
    g(tmp_path, 'init', '-q')
    monkeypatch.setenv('PATH', os.path.dirname(GIT))
    assert maj.tete(str(tmp_path)) is None


def test_une_copie_de_travail_n_est_pas_un_zip(tmp_path, copie):  # noqa: F811
    """« git worktree » : « .git » y est un fichier, et la copie se met à jour comme une autre [M15]."""
    g(copie, 'worktree', 'add', '-q', str(tmp_path / 'autre'), '-b', 'autre')
    assert (tmp_path / 'autre' / '.git').is_file() and maj.regarder(str(tmp_path / 'autre'), VERS)['phase'] == 'prete'


def test_seuls_les_fichiers_qui_genent_sont_nommes(tmp_path, copie):  # noqa: F811
    """La personne a touché à un programme et à un texte. L'écran nomme le programme, qui empêche la mise à jour, pas le texte [M33]."""
    L = ouvert(tmp_path)
    la_bas(copie, **{'cosmos|nouveaute.py': '# avant\n', 'A_LIRE.md': 'avant\n'})
    g(copie, 'pull', '--ff-only', 'origin', 'main')
    la_bas(copie, **{'cosmos|nouveaute.py': '# là-bas\n'})
    for nom in ('cosmos/nouveaute.py', 'A_LIRE.md'):
        (copie / nom).write_text('# ici\n', encoding='utf-8')
    L.mettre_a_jour()
    assert L.etat['maj']['code'] == 'a_toi' and L.etat['maj']['a_toi'] == ['cosmos/nouveaute.py']


def test_une_longue_mise_a_jour_n_est_pas_coupee(tmp_path, copie, monkeypatch):  # noqa: F811
    """Une première mise à jour sur un réseau lent dure longtemps : le lanceur ne l'arrête pas au milieu [M27]."""
    delais, vrai = [], subprocess.run
    monkeypatch.setattr(maj.subprocess, 'run', lambda c, *a, **k: (delais.append(k.get('timeout')) if 'recevoir' in c else None, vrai(c, *a, **k))[1])
    L = ouvert(tmp_path)
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and len(delais) == 1 and (delais[0] is None or delais[0] >= 1800)


def test_un_git_qui_ne_rend_pas_la_main_est_abandonne(tmp_path):
    """Une question à git qui dure trop reste sans réponse, et ne casse rien [M13]."""
    assert maj._lancer([sys.executable, '-c', 'import time; time.sleep(60)'], str(tmp_path), 0.5) == (None, '')


def test_git_n_attend_rien_du_terminal(tmp_path):
    """Ce que la personne tape dans son terminal n'est ni lu ni attendu par ce que la mise à jour lance [M12]."""
    lit = 'import sys; sys.stdout.write(repr(sys.stdin.read()))'
    seul = 'import sys; sys.path.insert(0, sys.argv[1]); import maj; print(maj._lancer([sys.executable, "-c", sys.argv[2]], "."))'
    r = subprocess.run([sys.executable, '-B', '-c', seul, os.path.dirname(maj.__file__), lit], input='un secret\n', capture_output=True, text=True, cwd=tmp_path, timeout=60)
    assert r.stdout.strip() == repr((0, "''")), r.stderr


@pytest.mark.skipif(not GIT, reason='git absent')
def test_git_abandonne_un_site_muet(tmp_path):
    """Un site qui accepte la liaison puis se tait : git renonce de lui-même, au bout du temps qu'on lui donne (raccourci ici à une seconde) [M11]."""
    e = dict(maj._env(), GIT_ALLOW_PROTOCOL='http', NO_PROXY='*', no_proxy='*', GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    assert 1 <= int(e.get('GIT_HTTP_LOW_SPEED_TIME', 0)) <= 300
    with base.socket.create_server(('127.0.0.1', 0)) as muet:      # il n'accepte personne : le système tient la liaison ouverte à sa place
        r = subprocess.run([GIT, 'ls-remote', 'http://127.0.0.1:%d/x' % muet.getsockname()[1]], env=dict(e, GIT_HTTP_LOW_SPEED_TIME='1'), cwd=tmp_path, timeout=40, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert r.returncode != 0


@pytest.mark.parametrize('occupe', ['examen', 'prepare', 'envoie'])
def test_pas_de_mise_a_jour_pendant_un_autre_travail(tmp_path, copie, monkeypatch, occupe):  # noqa: F811
    """Les fichiers ne changent pas pendant l'examen d'un modèle, ni pendant qu'un envoi se prépare ou part [G05, G06]."""
    L, faites = ouvert(tmp_path), []
    monkeypatch.setattr(maj, 'recevoir', lambda *a: faites.append(1) or {'fichiers': 0, 'outils': False})
    if occupe == 'examen':
        L.essaye = '11434/un-modele'
    else:
        L.poser('envoi', phase=occupe)
    with pytest.raises(ValueError):
        L.agir('maj', {})
    assert L.etat['maj']['phase'] == 'prete' and faites == []
    L.essaye = None
    L.poser('envoi', phase='pret')
    L.agir('maj', {})                                          # le travail fini, elle part
    assert attendre_que(lambda: L.etat['maj']['phase'] == 'faite') and faites == [1]


def test_une_mise_a_jour_finie_d_un_coup_ne_reste_pas_en_cours(tmp_path, copie, monkeypatch):  # noqa: F811
    """Le fil finit avant même que le lanceur ait continué : l'écran dit « faite », pas « en cours » pour toujours [G14]."""
    class Immediat(threading.Thread):
        def start(self):
            self.run()
    L = ouvert(tmp_path)
    monkeypatch.setattr(maj, 'recevoir', lambda *a: {'fichiers': 0, 'outils': False})
    monkeypatch.setattr(la, 'threading', types.SimpleNamespace(**dict(vars(threading), Thread=Immediat)))      # pour lanceur.py seul : sous Windows, subprocess lit les réponses de git dans des fils à lui, et les attend
    L.agir('maj', {})
    assert L.etat['maj']['phase'] == 'faite'


def test_seuls_les_sujets_nouveaux_sont_annonces(tmp_path, copie):  # noqa: F811
    """Un sujet déjà là, un sujet qui arrive : l'écran en annonce un [G13]."""
    la_bas(copie, **{'wiki|index.json': index(copie, SUJET)})
    g(copie, 'pull', '--ff-only', 'origin', 'main')
    L = ouvert(tmp_path)
    la_bas(copie, **{'wiki|index.json': index(copie, dict(SUJET, id='prob-00000000bb'))})
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and L.etat['maj']['neufs'] == 1 and len(L.etat['wiki']['sujets']) >= 2


@pytest.mark.parametrize('zip_', [False, True], ids=['clone', 'zip'])
def test_des_l_ouverture_l_ecran_sait_si_la_copie_se_met_a_jour(tmp_path, copie, monkeypatch, zip_):  # noqa: F811
    """Le bouton « mettre à jour » apparaît sans rien demander ; une copie prise en ZIP est dite tout de suite [G12]."""
    if zip_:
        os.rename(copie / '.git', tmp_path / 'git-parti')
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.source = VERS
    for autre in ('preparer', 'regarder_agents', 'regarder_github', 'regarder_sites'):      # le dossier de git est dans le chemin : le vrai « gh » de la machine y est peut-être aussi
        monkeypatch.setattr(L, autre, lambda *a: None)
    L.demarrer()
    try:
        assert attendre_que(lambda: L.etat['maj']['phase'] == ('zip' if zip_ else 'prete'), 10)
    finally:
        L.arreter()


# ================================================================ partir, encore
def test_un_arret_ne_retient_pas_la_session_suivante(deux_agents, monkeypatch):
    """ARRÊTER vaut pour la session en cours : la suivante ne s'arrête pas aussitôt ouverte [P11]."""
    L, vus, attend = deux_agents[0], [], threading.Event()
    monkeypatch.setattr(L, 'donner', lambda *a: (vus.append(L.stop.is_set()), attend.wait(30)))
    L.partir(dict(DEMANDE))
    L.agir('arreter', {})
    attend.set()
    L.fil.join(30)
    assert L.stop.is_set()
    L.partir(dict(DEMANDE))
    L.fil.join(30)
    assert vus[1:] == [False]


def test_un_modele_change_apres_le_oui_ne_travaille_pas(tmp_path, monkeypatch):
    """La personne dit oui pour un modèle local qui a passé son examen. Juste après, un autre prend son nom, et l'écran le sait déjà : il ne travaille pas avec l'accord de l'ancien [P04]."""
    L, ouverts = ouvrir(tmp_path, jusque=None), []
    L.choisi = {'cle': 'local', 'famille': 'local', 'nom': 'un-modele', 'modele': '11434/un-modele'}
    L.etat['agent'] = dict(L.choisi, phase='trouve', mode='temps', argent='non', connecte=True, empreinte='a' * 64, essai={'phase': 'fini', 'sait': True, 'minutes': 5})
    L.etat['limites'] = {'phase': 'sans'}
    monkeypatch.setattr(la.locaux, 'empreinte', lambda cle: 'b' * 64)
    monkeypatch.setattr(L, 'regarder_agents', lambda *a: None)
    monkeypatch.setattr(la.session, 'Session', lambda *a, **k: ouverts.append(1))
    L.agir('averti', {'agent': 'local'})

    def change():
        L.etat['agent'] = dict(L.etat['agent'], empreinte='b' * 64)
    monkeypatch.setattr(L, 'cond', Guichet(L.cond, change))
    L.partir({'travail': 'chercher', 'don': {'genre': 'minutes', 'valeur': 5}, 'agent': 'local'})
    L.fil.join(30)
    assert (L.etat['session']['phase'], L.etat['session'].get('code')) == ('refus', 'modele') and ouverts == []


# ================================================================ l'édition, un lien, une panne
def test_une_empreinte_publiee_mal_ecrite_ne_publie_rien(tmp_path, monkeypatch):
    """Un signe de trop dans edition.json : aucune édition ne lui serait jamais égale. L'écran dit « pas encore en ligne », et rien n'est demandé [E02]."""
    monkeypatch.setattr(la, 'EPINGLE', str(tmp_path / 'edition.json'))
    for trop in ('0' * 33, '0' * 64, '0' * 32 + '\n'):
        (tmp_path / 'edition.json').write_text(json.dumps({'origine': 'https://127.0.0.1:9/x/', 'empreinte': trop}))
        assert la.Lanceur(str(tmp_path / 'd')).origine is None, trop


def test_une_empreinte_en_majuscules_est_la_meme(tmp_path, juste):  # noqa: F811
    """L'édition déjà sur le disque est retrouvée, sans rien redemander, quelle que soit la façon d'écrire son empreinte [E08]."""
    empreinte = ed.P.empreinte_fichier(os.path.join(juste, 'racine.txt'))[:32]
    shutil.copytree(juste, tmp_path / 'loin')
    L = ouvrir(tmp_path, str(tmp_path / 'loin'), empreinte)
    assert L.etat['cosmos']['phase'] == 'pret'
    L.rendre_les_fichiers()                                    # sous Windows, un fichier tenu ouvert ne se déplace pas
    shutil.move(tmp_path / 'loin', tmp_path / 'parti')
    L = ouvrir(tmp_path, str(tmp_path / 'loin'), empreinte.upper())
    assert empreinte != empreinte.upper() and L.installee() and L.etat['cosmos']['phase'] == 'pret'
    L.rendre_les_fichiers()


def test_un_site_ecrit_en_majuscules_s_ouvre(f, monkeypatch):  # noqa: F811
    """« https://DOI.ORG/… » est une bonne adresse : le lien s'ouvre [L05]."""
    ouvertes = []
    monkeypatch.setattr(la.webbrowser, 'open', lambda a: ouvertes.append(a) or True)
    assert f.carte('dehors', b'https://DOI.ORG/10.1000/1')[0] == 200 and ouvertes == ['https://DOI.ORG/10.1000/1']


def test_une_panne_geante_ne_prend_pas_la_memoire():
    """Un site menteur répond par quatre millions de signes : le lanceur n'en lit que le début, et n'en montre que quatre cents [X02]."""
    dit = 'x\n' * (2 << 20)
    tracemalloc.start()
    try:
        r = ed.Refus('illisible', dit)
        pic = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert len(r.detail) == 400 and pic < 1 << 20


# ================================================================ les droits d'un agent, encore
def test_head_et_tail_lisent_un_debut_en_octets(ici):  # noqa: F811
    """« head -c 100 fichier » est une lecture ordinaire : permise, avec son nombre seulement [N07]."""
    open(os.path.join(ici, 'consignes', 'a.md'), 'w').close()
    for outil in ('head', 'tail'):
        assert juge(outil + ' -c 100 consignes/a.md', ici) and not juge(outil + ' -c consignes/a.md', ici)


@pytest.mark.parametrize('commande, enveloppe', [('ls -i consignes', POSH), ('dir -i consignes', POSH), ('ls -L consignes', 'bash -lc '), ('ls -L consignes', POSH), ('cat -N consignes/a.md', 'bash -lc ')])
def test_une_option_que_nous_ne_lisons_pas_pareil_est_refusee(ici, commande, enveloppe):  # noqa: F811
    """« -i » abrège autre chose sous PowerShell, « -L » suit les liens là où « -l » ne fait que lister : dans le doute, c'est non [O05, O06]."""
    open(os.path.join(ici, 'consignes', 'a.md'), 'w').close()
    assert not juge(enveloppe + cite(commande), ici)
    assert juge(enveloppe + cite('ls -l consignes'), ici)      # la même demande, sans l'option de trop


def test_un_lien_pose_dans_le_depot_ne_nomme_pas_l_interprete(ici, tmp_path):  # noqa: F811
    """Un lien écrit par l'agent dans son dossier mène à un « bash » de la machine : il pourrait mener ailleurs l'instant d'après. Refusé d'après sa place [B07]."""
    (tmp_path / 'dehors').mkdir()
    base.lier(os.path.join(ici, *B.split('/'), 'bin'), tmp_path / 'dehors')
    assert not juge('"%s/%s/bin/bash"' % (ici.replace(os.sep, '/'), B) + LIT, ici)


# ================================================================ le chemin des programmes
def lancer_cosmos_sh(tmp_path, chemin, sh='/bin/sh', **plus):
    """(code, ce que dit le témoin mis à la place du lanceur)."""
    (tmp_path / 'c' / 'cosmos' / 'lanceur').mkdir(parents=True)
    shutil.copy(os.path.join(RACINE, 'cosmos.sh'), tmp_path / 'c')
    (tmp_path / 'c' / 'cosmos' / 'lanceur' / 'lanceur.py').write_text(TEMOIN)
    r = subprocess.run([sh, 'cosmos.sh'], cwd=tmp_path / 'c', stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env=dict({'PATH': chemin, 'HOME': str(tmp_path), 'LANG': 'C.UTF-8'}, **plus))
    return r.returncode, json.loads(r.stdout) if r.stdout.startswith('[') else r.stderr


@SHELL
def test_cosmos_sh_ne_developpe_pas_une_etoile_du_chemin(tmp_path):
    """Un dossier du chemin qui s'écrit avec une étoile n'en ouvre pas d'autres : le « python3 » qui s'y trouve n'est pas lancé [H05]."""
    poser_un_faux(tmp_path / 'etoile' / 'a', 'python3', trace=tmp_path / 'joue')
    code, dit = lancer_cosmos_sh(tmp_path, '%s/etoile/*:%s:/usr/bin:/bin' % (tmp_path, os.path.dirname(sys.executable)))
    assert code == 0 and not (tmp_path / 'joue').exists() and str(tmp_path / 'etoile' / '*') in dit[1]


@SHELL
@pytest.mark.skipif(not os.path.exists('/bin/bash'), reason='bash absent : lui seul prend une fonction dans l\'environnement')
def test_cosmos_sh_ne_lance_pas_une_fonction_au_nom_de_python(tmp_path):
    """Une fonction « python3 » laissée dans l'environnement n'est pas prise pour un programme : le vrai Python sert, sous un autre nom [H04]."""
    (tmp_path / 'vrai').mkdir()
    os.symlink(sys.executable, tmp_path / 'vrai' / 'python')
    code, dit = lancer_cosmos_sh(tmp_path, '%s:/usr/bin:/bin' % (tmp_path / 'vrai'), '/bin/bash', **{'BASH_FUNC_python3%%': '() { echo joue >> "%s"; }' % (tmp_path / 'joue')})
    assert not (tmp_path / 'joue').exists() and code == 0 and os.path.isabs(dit[0]), dit


@SHELL
def test_les_dossiers_ajoutes_au_chemin(tmp_path, monkeypatch):
    """Un agent rangé là où les installeurs officiels le mettent est trouvé ; un dossier absent n'est pas ajouté, ni deux fois le même écrit autrement [K03, K06, K07]."""
    sien, presents = str(tmp_path / '.local' / 'bin'), ['/usr/local/bin']
    monkeypatch.delenv('COSMOS_LOCAUX')
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr(os.path, 'isdir', lambda d: d in presents)      # la même machine partout
    monkeypatch.setenv('PATH', '/nulle/part')
    la.agents.completer()
    assert os.environ['PATH'].split(':') == ['/nulle/part', '/usr/local/bin']      # « .local/bin » et « /opt/homebrew/bin » manquent ici
    presents += [sien, '/opt/homebrew/bin']
    monkeypatch.setenv('PATH', '/nulle/part:' + sien + '/')
    la.agents.completer()
    assert os.environ['PATH'].split(':') == ['/nulle/part', sien + '/', '/usr/local/bin', '/opt/homebrew/bin']


def test_un_agent_installe_depuis_l_ouverture_est_trouve_sous_windows(tmp_path, monkeypatch):
    """Windows ne dit le nouveau chemin qu'aux programmes ouverts ensuite : le lanceur le relit là où il est gardé, pour la machine et pour la personne [V06]. Joué partout, avec un faux registre."""
    machine, personne = tmp_path / 'machine', tmp_path / 'personne'
    machine.mkdir()
    personne.mkdir()
    garde = {1: '%MACHINE%' + os.pathsep + str(tmp_path / 'absent'), 2: str(personne)}
    monkeypatch.setitem(sys.modules, 'winreg', types.SimpleNamespace(
        HKEY_LOCAL_MACHINE=1, HKEY_CURRENT_USER=2, OpenKey=lambda racine, cle: contextlib.nullcontext(racine), QueryValueEx=lambda k, nom: (garde[k], 2),
        ExpandEnvironmentStrings=lambda x: x.replace('%MACHINE%', str(machine))))
    monkeypatch.delenv('COSMOS_LOCAUX')
    monkeypatch.setenv('PATH', str(tmp_path / 'vieux'))
    for nom in ('USERPROFILE', 'APPDATA'):
        monkeypatch.setenv(nom, str(tmp_path / 'rien'))
    with monkeypatch.context() as m:
        m.setattr(sys, 'platform', 'win32')
        la.agents.completer()
    assert os.environ['PATH'].split(os.pathsep) == [str(tmp_path / 'vieux'), str(machine), str(personne)]


@pytest.mark.parametrize('numero', [32, 33])
def test_un_fichier_tenu_par_un_autre_programme_est_dit(numero):
    """Un antivirus tient le fichier (pannes 32 et 33 de Windows) : l'écran dit qu'un autre programme le tient, pas « tu n'as pas le droit » [V07]. Joué partout, avec la panne telle que Windows la donne."""
    panne = PermissionError(13, 'non')
    assert ed.refus(panne).code == 'droits'
    panne.winerror = numero
    assert ed.refus(panne).code == 'tenu'


# ================================================================ Cosmos.cmd
@windows
def test_cosmos_cmd_dit_que_tout_va_bien(dossier):  # noqa: F811
    """Le premier démarrage a réussi : Cosmos.cmd rend 0, pas une panne [V01]."""
    (dossier / 'cosmos' / 'lanceur' / 'demarrer.ps1').write_bytes(b'exit 0\r\n')
    assert double_clic(dossier, 'rien')[0] == 0


@windows
def test_cosmos_cmd_laisse_le_temps_de_lire(tmp_path):
    """Ouvert depuis un ZIP : la fenêtre dit quoi faire, et attend une touche avant de se fermer [V02]."""
    d = tmp_path / 'un zip'
    d.mkdir()
    shutil.copy(os.path.join(RACINE, 'Cosmos.cmd'), d)
    env = {k: v for k, v in os.environ.items() if k != 'COSMOS_SANS_QUESTION'}
    p = subprocess.Popen('cmd /d /c ""%s""' % (d / 'Cosmos.cmd'), cwd=os.environ['SystemRoot'], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            p.wait(5)
        assert b'Extraire tout' in p.communicate(b'\r\n', timeout=30)[0] and p.returncode == 1
    finally:
        p.kill()

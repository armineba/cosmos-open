# -*- coding: utf-8 -*-
"""Mettre à jour cette copie : un clic, d'un seul dépôt, en avance simple, ou rien. Le « GitHub » de ces essais est un dépôt nu sur le disque : aucune demande ne sort."""
import json
import os
import shutil
import subprocess
import sys
import threading
import time

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_session import GIT, clone, depot, pret  # noqa: F401
from test_lanceur_relecture_2 import attendre_que
import maj

NODE = shutil.which('node')                                    # avant qu'un essai change le chemin
VERS = 'une-personne/cosmos'
SUJET = {'id': 'prob-00000000aa', 'titre': 'Une question venue de là-bas', 'etat': 'admise'}


def g(ou, *a):
    return subprocess.run([GIT, *a], cwd=ou, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()


@pytest.fixture
def copie(clone, monkeypatch):  # noqa: F811
    """La copie d'une personne, reliée au dépôt qu'edition.json nomme, et la main de quelqu'un qui y écrit."""
    monde = clone.parent / 'monde'
    (monde / 'une-personne').mkdir(parents=True)
    os.rename(clone.parent / 'loin.git', monde / 'une-personne' / 'cosmos.git')
    g(clone, 'remote', 'set-url', 'origin', (monde / 'une-personne' / 'cosmos.git').as_posix())
    monkeypatch.setattr(maj, 'ADRESSE', monde.as_posix() + '/%s')
    monkeypatch.setattr(maj, 'CHEMIN', 'file')
    return clone


def la_bas(copie, **fichiers):  # noqa: F811
    """Quelqu'un ajoute ces fichiers au dépôt."""
    d = copie.parent / 'quelqu_un'
    if not d.exists():
        g(copie.parent, 'clone', (copie.parent / 'monde' / 'une-personne' / 'cosmos.git').as_posix(), str(d))
    for f, x in fichiers.items():
        f = d.joinpath(*f.split('|'))
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(x, encoding='utf-8', newline='\n')
    g(d, 'add', '-A')
    g(d, 'commit', '-m', 'du neuf')
    g(d, 'push', 'origin', 'main')
    return d


def index(copie, *plus):  # noqa: F811
    o = json.loads((copie / 'wiki' / 'index.json').read_text(encoding='utf-8')) if (copie / 'wiki' / 'index.json').exists() else {'problematiques': []}
    return json.dumps(dict(o, problematiques=[*o['problematiques'], *plus]), ensure_ascii=False)


def ouvert(tmp_path):
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.source = VERS
    L.regarder_maj()
    return L


@pytest.fixture
def reglages(tmp_path, monkeypatch):
    """Les réglages de git de la personne : un fichier à nous, jamais celui de cette machine."""
    f = tmp_path / 'gitconfig'
    f.write_text('', encoding='utf-8')
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', str(f))
    return f


def etat(copie):  # noqa: F811
    return g(copie, 'rev-parse', 'HEAD'), g(copie, 'status', '--porcelain')


def test_rien_n_est_demande_avant_le_clic(tmp_path, copie, monkeypatch):
    vus, vrai = [], maj._lancer
    monkeypatch.setattr(maj, '_lancer', lambda c, *a, **k: (vus.append(c[1:]), vrai(c, *a, **k))[1])
    L = ouvert(tmp_path)
    assert L.etat['maj'] == {'phase': 'prete', 'vers': VERS, 'du': int(g(copie, 'log', '-1', '--format=%ct'))} and vus == [['log', '-1', '--format=%ct']]
    L.agir('maj', {})
    assert attendre_que(lambda: L.etat['maj']['phase'] == 'faite') and any('recevoir' in c for c in vus)
    assert {k: L.etat['maj'][k] for k in ('neufs', 'fichiers', 'outils')} == {'neufs': 0, 'fichiers': 0, 'outils': False} and not L.fini.is_set()


def test_des_sujets_nouveaux(tmp_path, copie):
    L = ouvert(tmp_path)
    la_bas(copie, **{'wiki|index.json': index(copie, SUJET), 'wiki|problematiques|question.md': 'une page\n', 'README.md': 'autre texte\n'})
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and L.etat['maj']['neufs'] == 1 and L.etat['maj']['fichiers'] == 3 and not L.etat['maj']['outils']
    assert SUJET in L.etat['wiki']['sujets'] and not L.fini.is_set() and etat(copie) == (g(copie, 'rev-parse', 'origin/main'), '')


@pytest.mark.parametrize('ou', ['cosmos|lanceur|droits.py', 'wiki|outils|wiki.py', 'wiki|consignes|relecture.md', 'sites_interdits.json', 'cosmos.sh'])
def test_du_code_est_venu_le_lanceur_s_en_va(tmp_path, copie, ou):
    """Celui qui tourne est l'ancien : s'il restait, le raccourci rouvrirait sa fenêtre."""
    L = ouvert(tmp_path)
    f = copie.joinpath(*ou.split('|'))
    la_bas(copie, **{ou: (f.read_text(encoding='utf-8') if f.exists() else '') + '\n# neuf\n'})
    t = threading.Thread(target=L.mettre_a_jour)
    t.start()
    assert attendre_que(lambda: L.etat['maj']['phase'] == 'faite') and L.etat['maj']['outils'] and not L.fini.is_set()      # la page a le temps de le lire
    t.join(10)
    assert L.fini.is_set() and f.read_text(encoding='utf-8').endswith('# neuf\n')


def test_une_copie_qui_a_diverge_n_est_pas_touchee(tmp_path, copie):
    L = ouvert(tmp_path)
    la_bas(copie, **{'README.md': 'là-bas\n'})
    (copie / 'a_moi.txt').write_text('ici', encoding='utf-8')
    g(copie, 'add', '-A')
    g(copie, 'commit', '-m', 'à moi')
    avant = etat(copie)
    L.mettre_a_jour()
    m = L.etat['maj']
    assert m['phase'] == 'refus' and m['code'] == 'refuse' and 'ses propres commits' in m['phrases'][0] and not m['phrases'][0].startswith('rien') and etat(copie) == avant


def test_un_fichier_change_des_deux_cotes_n_est_pas_ecrase(tmp_path, copie):
    L = ouvert(tmp_path)
    outils, texte = copie / 'cosmos' / 'nouveaute.py', copie / 'wiki' / 'outils' / 'wiki.py'
    la_bas(copie, **{'cosmos|nouveaute.py': '# avant\n'})
    g(copie, 'pull', '--ff-only', 'origin', 'main')
    la_bas(copie, **{'cosmos|nouveaute.py': '# là-bas\n', 'wiki|note.md': 'là-bas\n'})
    outils.write_text('# ici\n', encoding='utf-8')
    L.mettre_a_jour()
    m = L.etat['maj']
    assert m['code'] == 'a_toi' and m['a_toi'] == ['cosmos/nouveaute.py'] and outils.read_text(encoding='utf-8') == '# ici\n' and not (copie / 'wiki' / 'note.md').exists()
    g(copie, 'checkout', '--', 'cosmos/nouveaute.py')
    la_bas(copie, **{'wiki|outils|wiki.py': texte.read_text(encoding='utf-8') + '# là-bas\n'})
    texte.write_text(texte.read_text(encoding='utf-8') + '# ici\n', encoding='utf-8', newline='\n')
    L.mettre_a_jour()
    m = L.etat['maj']
    assert m['code'] == 'refuse' and 'wiki/outils/wiki.py : changé ici et là-bas' in m['phrases'][0] and texte.read_text(encoding='utf-8').endswith('# ici\n')


@pytest.mark.parametrize('comment', ['origin', 'upstream', 'aucun'])
def test_un_autre_depot_n_est_jamais_lu(tmp_path, copie, comment):
    """L'adresse que git suivra vraiment est comparée."""
    L, voulue, ailleurs = ouvert(tmp_path), maj.ADRESSE % VERS, copie.parent / 'ailleurs.git'
    la_bas(copie, **{'README.md': 'neuf\n'})
    shutil.copytree(copie.parent / 'monde' / 'une-personne' / 'cosmos.git', ailleurs)
    if comment == 'aucun':
        g(copie, 'remote', 'remove', 'origin')
    else:
        g(copie, 'remote', 'set-url' if comment == 'origin' else 'add', comment, ailleurs.as_posix())
    avant = etat(copie), g(copie, 'for-each-ref')
    L.mettre_a_jour()
    m = L.etat['maj']
    assert m['code'] == 'autre' and m['faire'] == 'git remote %s upstream %s' % ('set-url' if comment == 'upstream' else 'add', voulue) and (etat(copie), g(copie, 'for-each-ref')) == avant
    g(copie, *m['faire'].split()[1:])                          # ce que l'écran conseille marche
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and (copie / 'README.md').read_text(encoding='utf-8') == 'neuf\n'


@pytest.mark.parametrize('comment', ['remplacee', 'groupe', 'proposition', 'rien'])
def test_la_bonne_adresse_ne_suffit_pas(tmp_path, copie, monkeypatch, comment):
    """« origin » est bien le bon dépôt, mais un réglage de cette copie envoie git ailleurs : une adresse remplacée, un groupe du même nom, la proposition d'un inconnu à la place de la branche.
    Le refus vient avant toute demande : un groupe qui se contient lui-même ferait lancer git par git, sans fin (24/12/2026, 954 programmes sur une machine)."""
    L, monde, vrai = ouvert(tmp_path), copie.parent / 'monde' / 'une-personne' / 'cosmos.git', maj._lancer

    def lancer(commande, *a, **k):
        assert commande[1] in ('config', 'remote', 'rev-parse', 'log'), commande      # lire cette copie, rien d'autre
        return vrai(commande, *a, **k)
    d, ailleurs = la_bas(copie, **{'README.md': 'neuf\n'}), copie.parent / 'ailleurs.git'
    shutil.copytree(monde, ailleurs)
    (d / 'mechant.py').write_text('print("chez toi")\n')
    g(d, 'add', '-A')
    g(d, 'commit', '-m', 'inconnu')
    g(d, 'push', ailleurs.as_posix(), 'main')
    g(d, 'push', 'origin', 'HEAD:refs/pull/7/head')
    for cle, valeur in {'remplacee': [('url.%s.insteadOf' % ailleurs.as_posix(), monde.as_posix())], 'proposition': [('remote.origin.fetch', '+refs/pull/7/head:refs/remotes/origin/main')], 'rien': [('remote.origin.fetch', '')],
                        'groupe': [('remotes.origin', 'autre'), ('remote.autre.url', ailleurs.as_posix()), ('remote.autre.fetch', '+refs/heads/main:refs/remotes/origin/main')]}[comment]:
        g(copie, 'config', cle, valeur)
    avant = etat(copie), g(copie, 'for-each-ref')
    monkeypatch.setattr(maj, '_lancer', lancer)
    L.mettre_a_jour()
    m = L.etat['maj']
    assert m['code'] == 'detour' and len(m['phrases']) == 1 and str(copie.parent) not in m['phrases'][0] and (etat(copie), g(copie, 'for-each-ref')) == avant


def test_une_copie_d_une_seule_branche(tmp_path, copie):
    """« git clone --depth 1 » n'écrit qu'elle dans ses réglages : ce n'est pas un détour."""
    L = ouvert(tmp_path)
    la_bas(copie, **{'README.md': 'neuf\n'})
    g(copie, 'config', 'remote.origin.fetch', '+refs/heads/main:refs/remotes/origin/main')
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and L.etat['maj']['fichiers'] == 1


def test_github_remplace_par_ssh(tmp_path, copie, reglages):
    """Un réglage courant chez qui écrit du code. Git n'a pas droit à « ssh » ici : l'adresse écrite est suivie telle quelle, pour cette mise à jour seulement."""
    L = ouvert(tmp_path)
    la_bas(copie, **{'README.md': 'neuf\n'})
    reglages.write_text('[url "git@github.com:"]\n\tinsteadOf = %s\n' % (maj.ADRESSE % ''), encoding='utf-8')
    assert g(copie, 'remote', 'get-url', 'origin').startswith('git@github.com:')
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and L.etat['maj']['fichiers'] == 1, L.etat['maj']


def test_git_ne_melange_pas_tout_seul(tmp_path, copie, reglages):
    """« merge.autoStash » : git mettait le changement de côté, avançait, puis le remettait avec des marques de conflit, et l'écran disait « faite »."""
    L, outils = ouvert(tmp_path), copie / 'cosmos' / 'nouveaute.py'
    la_bas(copie, **{'cosmos|nouveaute.py': '# avant\n'})
    g(copie, 'pull', '--ff-only', 'origin', 'main')
    la_bas(copie, **{'cosmos|nouveaute.py': '# là-bas\n'})
    outils.write_text('# ici\n', encoding='utf-8')
    reglages.write_text('[merge]\n\tautoStash = true\n', encoding='utf-8')
    L.mettre_a_jour()
    assert L.etat['maj']['code'] == 'a_toi' and outils.read_text(encoding='utf-8') == '# ici\n' and g(copie, 'stash', 'list') == ''


def test_un_dossier_d_un_autre_compte(tmp_path, copie, reglages, monkeypatch):
    """Une clé USB, un dossier recopié : git refuse de le lire. L'écran le dit, avec la commande que git donne ; elle marche."""
    L = ouvert(tmp_path)
    g(copie, 'config', '--global', '--add', 'safe.directory', (copie.parent / 'monde' / 'une-personne' / 'cosmos.git').as_posix())      # GitHub répond de ses propres dossiers ; ce faux-là est ici, et git douterait aussi de lui
    monkeypatch.setenv('GIT_TEST_ASSUME_DIFFERENT_OWNER', '1')
    L.mettre_a_jour()
    m = L.etat['maj']
    assert m['code'] == 'compte' and m['faire'].startswith('git config --global --add safe.directory ')
    L.preparer_envoi()
    assert (L.etat['envoi']['code'], L.etat['envoi']['faire']) == ('compte', m['faire'])
    subprocess.run([GIT, 'config', '--global', '--add', 'safe.directory', m['faire'].split(' ', 5)[5].strip("'")], check=True)
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite', L.etat['maj']


def test_git_n_a_droit_qu_a_https(tmp_path, copie, monkeypatch):
    L = ouvert(tmp_path)
    la_bas(copie, **{'README.md': 'neuf\n'})
    monkeypatch.undo()                                         # tout est vrai, sauf l'adresse
    monkeypatch.setattr(la, 'DEPOT', str(copie))
    monkeypatch.setattr(maj, 'ADRESSE', copie.parent.as_posix() + '/monde/%s')
    monkeypatch.setenv('PATH', os.path.dirname(GIT) + os.pathsep + os.environ['PATH'])
    avant = etat(copie)
    L.mettre_a_jour()
    assert maj.CHEMIN == 'https' and L.etat['maj']['code'] == 'reseau' and 'file' in L.etat['maj']['detail'] and etat(copie) == avant


def test_le_depot_ne_repond_pas(tmp_path, copie):
    L, avant = ouvert(tmp_path), etat(copie)
    os.rename(copie.parent / 'monde' / 'une-personne' / 'cosmos.git', copie.parent / 'parti.git')
    L.mettre_a_jour()
    assert L.etat['maj']['code'] == 'reseau' and str(copie.parent) not in L.etat['maj']['detail'] and etat(copie) == avant


@pytest.mark.parametrize('dit', [
    'mise à jour impossible (git fetch : fatal: unable to access)',
    'mise à jour impossible (git ls-remote : fatal: unable to access)',
    'mise à jour impossible : le dépôt « origin » ne répond pas (git fetch : fatal: unable to access). Vérifier la connexion, puis recommencer ; ton travail est gardé'])
def test_les_deux_facons_de_dire_la_panne(tmp_path, copie, monkeypatch, dit):
    """« wiki.py » a changé de phrase : ni la mise à jour ni l'envoi ne doivent la prendre pour une panne inconnue."""
    vrai, L = maj._lancer, ouvert(tmp_path)
    monkeypatch.setattr(maj, '_lancer', lambda c, *a, **k: (1, dit + '\n') if 'recevoir' in c else vrai(c, *a, **k))
    L.mettre_a_jour()
    assert L.etat['maj']['code'] == 'reseau'
    dit = dit.replace('mise à jour impossible', 'rien n\'est prêt') + ('' if 'répond' in dit else ' ; il faut un clone git du wiki, avec un dépôt « origin »')

    def refuse(depot, nom=None):  # noqa: F811
        raise la.envoi.Envoi(dit)
    monkeypatch.setattr(la.envoi, 'preparer', refuse)
    L.preparer_envoi()
    assert (L.etat['envoi']['phase'], L.etat['envoi']['code']) == ('refus', 'reseau')


@pytest.mark.parametrize('cas', ['protégé', 'un autre git', 'pendant la fusion'])
def test_git_ne_peut_pas_ecrire_ici(tmp_path, copie, cas):
    """Une commande lancée ici avec « sudo », un git resté ouvert : l'écran accusait la connexion. Il dit la vraie cause, à la mise à jour comme à l'envoi ; une fois réparé, tout repart."""
    L, ici = ouvert(tmp_path), copie / '.git'
    la_bas(copie, **{'README.md': 'neuf\n'})
    g(copie, 'fetch', '-q', 'origin')
    la_bas(copie, **{'README.md': 'encore neuf\n'})
    f = {'protégé': ici / 'FETCH_HEAD', 'un autre git': ici / 'refs' / 'remotes' / 'origin' / 'main.lock', 'pendant la fusion': ici / 'index.lock'}[cas]
    if cas == 'protégé':
        f.chmod(0o400)
        if os.access(f, os.W_OK):
            pytest.skip('ce compte écrit partout (root) : rien ne lui est protégé')
    else:
        f.touch()
    avant = etat(copie)
    L.mettre_a_jour()
    m = L.etat['maj']
    assert m['code'] == 'ecrire' and 'git ' in m['detail'] and str(copie.parent) not in m['detail'] and etat(copie) == avant, m
    if cas != 'pendant la fusion':                             # un envoi va chercher ce qui est là-bas, et ne fusionne rien
        L.preparer_envoi()
        assert (L.etat['envoi']['phase'], L.etat['envoi']['code']) == ('refus', 'ecrire'), L.etat['envoi']
    f.chmod(0o600)
    f.unlink()
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite', L.etat['maj']


@pytest.mark.parametrize('dit, code', [
    ("git fetch : error: cannot open '.git/FETCH_HEAD': Permission denied", 'ecrire'),
    ('git fetch : error: insufficient permission for adding an object to repository database .git/objects', 'ecrire'),
    ('git fetch : fatal: write error: No space left on device', 'ecrire'),
    ("git fetch : fatal: unable to create temporary file: Read-only file system", 'ecrire'),
    ('git fetch : remove the file manually to continue.', 'ecrire'),
    ("[Errno 13] Permission denied: 'README.md'", 'ecrire'),
    ("git fetch : fatal: unable to access 'https://github.com/a/b.git/': Failed to connect to github.com port 443: Permission denied", 'reseau'),
    ("git fetch : fatal: unable to access 'https://github.com/a/b.git/': Could not resolve host: github.com", 'reseau'),
    ('git fetch : Permission denied (publickey).', 'reseau'),
    ('git fetch : fatal: Could not read from remote repository.', 'reseau'),
    ("git fetch : fatal: could not read Username for 'https://github.com': terminal prompts disabled", 'reseau'),
    ("git fetch : fatal: unable to access 'https://github.com/a/b.git/': SSL certificate problem: self-signed certificate", 'certificat')])
def test_la_panne_se_lit_dans_la_phrase_de_git(dit, code):
    """Le site ou ce dossier : l'un ne se répare pas comme l'autre."""
    assert maj.panne('mise à jour impossible : le dépôt « origin » ne répond pas (%s). Vérifier la connexion' % dit) == code


@pytest.mark.skipif(not NODE, reason='node absent')
def test_l_ecran_n_accuse_pas_la_connexion():
    """Les deux phrases disent ce qui s'est passé et où regarder ; celle de l'envoi, que le travail est gardé."""
    f = os.path.join(os.path.dirname(os.path.abspath(la.__file__)), 'page', 'mots.js')
    r = subprocess.run([NODE, '-e', "const w = {}; new Function('window', require('fs').readFileSync(process.argv[1], 'utf8'))(w); console.log(JSON.stringify([w.Lanceur.mots.maj.refus.ecrire, w.Lanceur.mots.envoi.ecrire]))", '--', f], capture_output=True, encoding='utf-8', timeout=30)
    ici, envoi = json.loads(r.stdout)
    assert all('écrire dans ce dossier' in x and 'connexion' not in x and 'GitHub' not in x for x in (ici, envoi)) and ici.startswith('Rien n\'est changé') and envoi.endswith('Ton travail est gardé.')


REGLAGES = r"""const lire = require('fs').readFileSync, [mots, page, maj] = process.argv.slice(1), w = {}, t = lire(page, 'utf8'), i = t.indexOf('  function version(groupe) {');
new Function('window', lire(mots, 'utf8'))(w);
const el = (nom, classe, ...d) => { const e = { nom, d, setAttribute() {}, append(...x) { d.push(...x); } }; Object.defineProperty(e, 'textContent', { get: () => d.map((x) => (typeof x === 'string' ? x : x.textContent)).join('') }); return e; };
const version = new Function('M', 'E', 'el', 'bouton', 'enCours', 'agir', t.slice(i, t.indexOf('  const mettreAJour', i)) + 'return version;')(w.Lanceur.mots, { maj: JSON.parse(maj) }, el, (x) => el('button', '', x), () => false, () => {});
console.log(JSON.stringify(version((...x) => x).filter((x) => typeof x !== 'string').map((x) => x.textContent)));"""


@pytest.mark.skipif(not NODE, reason='node absent')
def test_la_phrase_de_git_reste_a_portee():
    """L'écran dit la cause en gros ; ce que git a répondu, qui nomme le fichier, est juste dessous, replié."""
    d = os.path.join(os.path.dirname(os.path.abspath(la.__file__)), 'page')
    m = {'phase': 'refus', 'code': 'ecrire', 'detail': "git fetch : error: cannot open '.git/FETCH_HEAD': Permission denied"}
    r = subprocess.run([NODE, '-e', REGLAGES, '--', os.path.join(d, 'mots.js'), os.path.join(d, 'lanceur.js'), json.dumps(m)], capture_output=True, encoding='utf-8', timeout=30)
    assert r.returncode == 0, r.stderr
    l = json.loads(r.stdout)
    assert 'écrire dans ce dossier' in l[1] and l[2].endswith(m['detail'])


def test_git_parle_anglais(copie, monkeypatch):
    """« panne » lit sa phrase, et git la traduit dans la langue de la personne."""
    vus = []
    monkeypatch.setenv('LC_ALL', 'fr_FR.UTF-8')
    monkeypatch.setattr(la.envoi.subprocess, 'run', lambda c, **k: vus.append(k['env']['LC_ALL']) or subprocess.CompletedProcess(c, 0, 'rien à envoyer\n'.encode('utf-8')))
    la.envoi.preparer(str(copie))
    assert vus == ['C'] and maj._env()['LC_ALL'] == 'C'


@pytest.mark.parametrize('ou', ['.', 'wiki'])
def test_un_git_pose_dans_la_copie_ne_part_pas(tmp_path, copie, monkeypatch, ou):
    """« wiki.py » appelle git par son seul nom, et la personne a « . » dans son chemin : un « git » arrivé avec la copie partait à la place du vrai, à la mise à jour et à l'envoi. Lancé par cosmos.sh, rien ne
    partait déjà ; par « python3 cosmos/lanceur/lanceur.py », si. Le faux échoue toujours : la mise à jour ne peut réussir qu'avec le vrai."""
    trace = tmp_path / 'joue'
    if sys.platform == 'win32':                                # un vrai programme de Windows, sous ce nom : il refuse ces mots, et sort
        shutil.copy(os.path.join(os.environ['SystemRoot'], 'System32', 'whoami.exe'), copie / ou / 'git.exe')
    else:
        (copie / ou / 'git').write_text('#!/bin/sh\necho "$*" >> "%s"\nexit 1\n' % trace)
        (copie / ou / 'git').chmod(0o755)
    (tmp_path / 'ignores').write_text('git\ngit.exe\n')
    g(copie, 'config', 'core.excludesFile', (tmp_path / 'ignores').as_posix())
    la_bas(copie, **{'README.md': 'neuf\n'})
    monkeypatch.chdir(copie / ou)
    monkeypatch.setenv('PATH', os.pathsep.join(['.', '', 'wiki', os.environ['PATH'], '..']))
    L = ouvert(tmp_path)
    L.mettre_a_jour()
    assert L.etat['maj']['phase'] == 'faite' and (copie / 'README.md').read_text(encoding='utf-8') == 'neuf\n', L.etat['maj']
    L.preparer_envoi()
    assert L.etat['envoi']['phase'] == 'pret' and not trace.exists(), L.etat['envoi']


@pytest.mark.parametrize('avant, apres', [([], []), (['', '.', '..', 'bin', './bin', '~/bin'], []), (['ENTIER', '', 'bin', 'AUTRE'], ['ENTIER', 'AUTRE'])], ids=['absent', 'rien-d-entier', 'melange'])
def test_le_chemin_donne_a_nos_outils(tmp_path, avant, apres):
    """Comme cosmos.sh : des dossiers écrits en entier, dans leur ordre. S'il n'en reste aucun, pas de chemin du tout : un chemin vide veut dire « là où l'on est »."""
    vrais = {x: str(tmp_path / x) for x in ('ENTIER', 'AUTRE')}
    e = maj.conduite.sans_python({'X': '1', **({'PATH': os.pathsep.join(vrais.get(x, x) for x in avant)} if avant else {})})
    assert e == {'X': '1', **({'PATH': os.pathsep.join(vrais[x] for x in apres)} if apres else {})}


@pytest.mark.skipif(sys.platform != 'win32', reason='les lettres de disque')
def test_un_chemin_sans_disque_n_est_pas_entier():
    r"""« \\outils » et « D:outils » dépendent du disque et du dossier où l'on est."""
    assert [maj.agents.entier(x) for x in ('\\outils', 'D:outils', 'D:\\outils', '"D:\\mes outils"')] == [False, False, True, True]


def test_rien_ne_part_pendant_une_mise_a_jour(tmp_path, copie):
    """« Préparer » était refusé, « envoyer » accepté : les outils changent, on attend."""
    L = ouvert(tmp_path)
    L.poser('maj', phase='cours')
    for action in ('preparer_envoi', 'envoyer'):
        with pytest.raises(ValueError):
            L.agir(action, {})


def test_ce_que_git_n_a_pas_le_droit_de_faire(monkeypatch):
    monkeypatch.setenv('GIT_ASKPASS', 'une-fenetre')
    monkeypatch.setenv('GIT_ALLOW_PROTOCOL', 'ext:file')
    monkeypatch.setenv('PYTHONPATH', 'ailleurs')
    e = maj._env()
    assert maj.ADRESSE == 'https://github.com/%s' and e['GIT_ALLOW_PROTOCOL'] == 'https' and e['GIT_ASKPASS'] == '' and e['GIT_TERMINAL_PROMPT'] == '0' and e['GCM_INTERACTIVE'] == 'never' and 'PYTHONPATH' not in e


def test_le_certificat_est_toujours_verifie(tmp_path, copie, reglages, monkeypatch):
    """Un réglage affaibli, conseil courant derrière le réseau d'une entreprise, et quelqu'un se ferait passer pour GitHub. Ici, il ne compte pas. Les autres réglages de la personne restent."""
    url = 'https://github.com/une-personne/cosmos.git'
    reglages.write_text('[http]\n\tsslVerify = false\n[http "%s"]\n\tsslVerify = false\n[merge]\n\tautoStash = true\n' % url, encoding='utf-8')
    for k, v in {'GIT_SSL_NO_VERIFY': 'true', 'GIT_CONFIG_PARAMETERS': "'http.sslVerify=false'", 'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.proxy', 'GIT_CONFIG_VALUE_0': 'http://relais.exemple:8080'}.items():
        monkeypatch.setenv(k, v)
    lu = lambda *a: maj._git(str(copie), 'config', *a, url=url)
    assert lu('--bool', '--get-urlmatch', 'http.sslVerify', url) == lu('--bool', '--get-urlmatch', 'http.sslVerify', 'https://autre.exemple/') == 'true'
    assert lu('--bool', 'merge.autoStash') == 'false' and lu('http.proxy') == 'http://relais.exemple:8080' and 'GIT_SSL_NO_VERIFY' not in maj._env(url)
    monkeypatch.setenv('GIT_CONFIG_COUNT', 'x')                # illisible : git refuserait tout
    assert lu('--bool', '--get-urlmatch', 'http.sslVerify', url) == 'true'


def test_un_vieux_git_n_ecoute_pas(copie, reglages, monkeypatch):
    """Avant sa version 2.31, git ne lit pas les réglages donnés par l'environnement. S'il ne vérifie pas les certificats, on ne prend rien."""
    url, vrai = 'https://github.com/une-personne/cosmos.git', maj._env
    monkeypatch.setattr(maj, 'ADRESSE', 'https://github.com/%s')
    g(copie, 'remote', 'set-url', 'origin', url)
    reglages.write_text('[http]\n\tsslVerify = false\n', encoding='utf-8')
    assert maj._le_depot(str(copie), VERS) == ('origin', url)
    monkeypatch.setattr(maj, '_env', lambda url='': {k: v for k, v in vrai(url).items() if not k.startswith('GIT_CONFIG_') or k == 'GIT_CONFIG_GLOBAL'})
    with pytest.raises(maj.edition.Refus) as e:
        maj._le_depot(str(copie), VERS)
    assert e.value.code == 'sans_controle' and e.value.nombres == {'faire': 'git config --global http.sslVerify true'}
    reglages.write_text('', encoding='utf-8')
    assert maj._le_depot(str(copie), VERS) == ('origin', url)


SEUL = """import sys
sys.path.insert(0, sys.argv[1])
import maj
maj.ADRESSE, maj.CHEMIN = sys.argv[2], 'file'
maj.recevoir(*sys.argv[3:])"""


@pytest.mark.parametrize('quoi', ['du code', 'un sujet', 'rien'])
def test_fermer_puis_rouvrir_pendant_une_mise_a_jour(tmp_path, copie, quoi):
    """La mise à jour va au bout sans le lanceur, même tué. Celui qu'on rouvre le sait : ni session, ni envoi, ni seconde mise à jour d'ici là. Puis il dit ce qui est venu."""
    L = ouvert(tmp_path)
    la_bas(copie, **{'du code': {'cosmos|nouveaute.py': '# neuf\n'}, 'un sujet': {'wiki|index.json': index(copie, SUJET)}, 'rien': {'README.md': 'x\n'}}[quoi])
    if quoi == 'rien':
        g(copie, 'pull', '--ff-only', 'origin', 'main')
    g(copie, 'config', 'remote.origin.uploadpack', 'sleep 3; git-upload-pack')      # un réseau lent
    p = subprocess.Popen([sys.executable, '-B', '-c', SEUL, os.path.dirname(maj.__file__), maj.ADRESSE, str(copie), VERS, L.verrou_maj])
    assert attendre_que(lambda: maj.en_cours(L.verrou_maj))
    p.kill()
    p.wait()
    M = la.Lanceur(str(tmp_path / 'donnees'))
    M.source = VERS
    fil = threading.Thread(target=M.regarder_maj)
    fil.start()
    assert attendre_que(lambda: M.etat['maj']['phase'] == 'cours')
    M.etat['agent'], M.choisi = {'phase': 'trouve', 'cle': 'claude'}, {'cle': 'claude'}
    for action in ('maj', 'partir', 'preparer_envoi'):
        with pytest.raises(ValueError, match='pas maintenant|mise à jour'):
            M.agir(action, {})
    M.etat['maj'] = {'phase': 'prete'}                         # même si l'écran n'en sait rien
    for action in ('maj', 'partir', 'preparer_envoi'):
        with pytest.raises(ValueError, match='pas maintenant|mise à jour'):
            M.agir(action, {})
    fil.join(60)
    assert not maj.en_cours(M.verrou_maj) and etat(copie) == (g(copie, 'rev-parse', 'origin/main'), '')
    m = M.etat['maj']
    assert m['phase'] == ('prete' if quoi == 'rien' else 'faite') and M.fini.is_set() == (quoi == 'du code') == bool(m.get('outils')) and m.get('neufs') == {'du code': 0, 'un sujet': 1, 'rien': None}[quoi]


def test_une_seule_mise_a_jour_a_la_fois(tmp_path, copie):
    L, avant = ouvert(tmp_path), etat(copie)
    la_bas(copie, **{'README.md': 'neuf\n'})
    f = maj._tenir(L.verrou_maj)
    try:
        with pytest.raises(maj.edition.Refus) as e:
            maj.recevoir(str(copie), VERS, L.verrou_maj)
    finally:
        f.close()
    assert e.value.code == 'refuse' and e.value.nombres['phrases'] == ['une autre mise à jour est en cours'] and etat(copie) == avant and not maj.en_cours(L.verrou_maj)


def test_un_disque_qui_ne_verrouille_pas(tmp_path, monkeypatch):
    """Certains partages : mieux vaut une mise à jour sans verrou que jamais de session."""
    f = str(tmp_path / 'verrou')
    assert not maj.en_cours(f) and not os.path.exists(f)
    maj._tenir(f).close()
    module, nom = ('msvcrt', 'locking') if os.name == 'nt' else ('fcntl', 'flock')

    def refuse(*a):
        raise OSError(maj.errno.ENOLCK, 'pas ici')
    monkeypatch.setattr(__import__(module), nom, refuse)
    assert not maj.en_cours(f)


def test_sans_git_et_sans_depot(tmp_path, depot, monkeypatch):  # noqa: F811
    L = ouvert(tmp_path)
    assert L.etat['maj'] == {'phase': 'zip'}
    with pytest.raises(ValueError):
        L.agir('maj', {})
    (depot / '.git').mkdir()
    L.source = None
    L.regarder_maj()
    with pytest.raises(ValueError):
        L.agir('maj', {})
    assert L.etat['maj'] == {'phase': 'sans'} and not L.fil
    L.source = VERS
    monkeypatch.setattr(maj.agents, 'places', lambda *a: [])
    L.regarder_maj()
    assert L.etat['maj'] == {'phase': 'prete', 'vers': VERS, 'du': None}
    L.mettre_a_jour()
    assert L.etat['maj']['code'] == 'sans_git'


def test_jamais_pendant_une_session_ni_l_inverse(tmp_path, copie, monkeypatch):
    L, attend, faits = pret(tmp_path), threading.Event(), []
    L.source = VERS
    L.regarder_maj()
    monkeypatch.setattr(L, 'donner', lambda *a: attend.wait(10))
    monkeypatch.setattr(maj, 'recevoir', lambda *a: (faits.append(1), attend.wait(10), {'fichiers': 0, 'outils': False})[2])
    part = {'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}}
    L.agir('partir', part)
    with pytest.raises(ValueError):
        L.agir('maj', {})
    attend.set()
    L.fil.join(10)
    attend.clear()
    L.poser('session', True, phase='aucune')
    L.agir('maj', {})
    assert L.etat['maj']['phase'] == 'cours'
    L.agir('arreter', {})
    for refusee in ('maj', 'preparer_envoi', 'partir'):
        with pytest.raises(ValueError):
            L.agir(refusee, part)
    assert L.etat['session']['phase'] == 'aucune'
    attend.set()
    assert attendre_que(lambda: L.etat['maj']['phase'] == 'faite') and faits == [1]


def test_les_reglages_ne_changent_pas_la_source(tmp_path, depot, monkeypatch):  # noqa: F811
    f = tmp_path / 'edition.json'
    f.write_text(json.dumps({'depot': VERS}), encoding='utf-8')
    monkeypatch.setattr(la, 'EPINGLE', str(f))
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.regler('depot', 'quelqu-un/d-autre')
    assert L.source == VERS and la.Lanceur(str(tmp_path / 'donnees')).source == VERS
    f.write_text(json.dumps({'depot': '--upload-pack=x/y'}), encoding='utf-8')
    assert la.Lanceur(str(tmp_path / 'donnees2')).source is None

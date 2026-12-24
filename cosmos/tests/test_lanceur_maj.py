# -*- coding: utf-8 -*-
"""Mettre à jour cette copie : un clic, d'un seul dépôt, en avance simple, ou rien. Le « GitHub » de ces essais est un dépôt nu sur le disque : aucune demande ne sort."""
import json
import os
import shutil
import subprocess
import threading
import time

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_session import GIT, clone, depot, pret  # noqa: F401
from test_lanceur_relecture_2 import attendre_que
import maj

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


def etat(copie):  # noqa: F811
    return g(copie, 'rev-parse', 'HEAD'), g(copie, 'status', '--porcelain')


def test_rien_n_est_demande_avant_le_clic(tmp_path, copie, monkeypatch):
    vus, vrai = [], maj._lancer
    monkeypatch.setattr(maj, '_lancer', lambda c, *a: (vus.append(c[1:]), vrai(c, *a))[1])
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


@pytest.mark.parametrize('comment', ['origin', 'upstream', 'instead', 'aucun'])
def test_un_autre_depot_n_est_jamais_lu(tmp_path, copie, comment):
    """L'adresse que git suivra vraiment est comparée, même quand ses réglages en remplacent une autre."""
    L, voulue, ailleurs = ouvert(tmp_path), maj.ADRESSE % VERS, copie.parent / 'ailleurs.git'
    la_bas(copie, **{'README.md': 'neuf\n'})
    shutil.copytree(copie.parent / 'monde' / 'une-personne' / 'cosmos.git', ailleurs)
    if comment == 'instead':
        g(copie, 'config', 'url.%s.insteadOf' % ailleurs.as_posix(), voulue + '.git')
    elif comment == 'aucun':
        g(copie, 'remote', 'remove', 'origin')
    else:
        g(copie, 'remote', 'set-url' if comment == 'origin' else 'add', comment, ailleurs.as_posix())
    avant = etat(copie), g(copie, 'for-each-ref')
    L.mettre_a_jour()
    m = L.etat['maj']
    assert m['code'] == 'autre' and m['faire'] == 'git remote %s upstream %s' % ('set-url' if comment == 'upstream' else 'add', voulue) and (etat(copie), g(copie, 'for-each-ref')) == avant
    if comment != 'instead':                                   # ce que l'écran conseille marche
        g(copie, *m['faire'].split()[1:])
        L.mettre_a_jour()
        assert L.etat['maj']['phase'] == 'faite' and (copie / 'README.md').read_text(encoding='utf-8') == 'neuf\n'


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
    monkeypatch.setattr(maj, '_lancer', lambda c, *a: (1, dit + '\n') if 'recevoir' in c else vrai(c, *a))
    L.mettre_a_jour()
    assert L.etat['maj']['code'] == 'reseau'
    dit = dit.replace('mise à jour impossible', 'rien n\'est prêt') + ('' if 'répond' in dit else ' ; il faut un clone git du wiki, avec un dépôt « origin »')

    def refuse(depot):  # noqa: F811
        raise la.envoi.Envoi(dit)
    monkeypatch.setattr(la.envoi, 'preparer', refuse)
    L.preparer_envoi()
    assert (L.etat['envoi']['phase'], L.etat['envoi']['code']) == ('refus', 'reseau')


def test_ce_que_git_n_a_pas_le_droit_de_faire(monkeypatch):
    monkeypatch.setenv('GIT_ASKPASS', 'une-fenetre')
    monkeypatch.setenv('GIT_ALLOW_PROTOCOL', 'ext:file')
    monkeypatch.setenv('PYTHONPATH', 'ailleurs')
    e = maj._env()
    assert maj.ADRESSE == 'https://github.com/%s' and e['GIT_ALLOW_PROTOCOL'] == 'https' and e['GIT_ASKPASS'] == '' and e['GIT_TERMINAL_PROMPT'] == '0' and e['GCM_INTERACTIVE'] == 'never' and 'PYTHONPATH' not in e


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
    L.agir('partir', part)
    L.agir('arreter', {})
    for refusee in ('maj', 'preparer_envoi'):
        with pytest.raises(ValueError):
            L.agir(refusee, {})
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

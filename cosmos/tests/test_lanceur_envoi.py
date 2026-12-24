# -*- coding: utf-8 -*-
"""Un envoi est public, pour toujours : ce qui part est ce que la personne a lu à l'écran, ni plus, ni autre chose."""
import json
import re
import threading
import time

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_session import appels, clone, controler, depot, poser, une_page  # noqa: F401
import envoi
import session

SECRET = 'mot de passe : 1234'


def corps(tmp_path):
    """Ce que l'outil de GitHub a lu, et donc publié."""
    f = tmp_path / 'faux' / 'corps.txt'
    return [json.loads(x) for x in f.read_text(encoding='utf-8').splitlines()] if f.exists() else []


def prete(tmp_path, clone, **gh):
    """Une page contrôlée, prête à partir, à l'écran."""
    controler(tmp_path, clone, une_page(tmp_path, clone), 'essai-c')
    poser(tmp_path, gh=dict({'compte': 'une-personne'}, **gh))
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.regler('depot', 'une-personne/wiki')
    L.regarder_github()
    L.preparer_envoi()
    return L


def en_deux(clone):
    """L'outil du wiki de cet essai coupe ses textes bien plus tôt : le colis a une suite."""
    f = clone / 'wiki' / 'outils' / 'wiki.py'
    t = f.read_text(encoding='utf-8')
    assert t.count('= 60, 60000 ') == 1
    f.write_text(t.replace('= 60, 60000 ', '= 60, 1700 '), encoding='utf-8', newline='\n')


def test_ce_qui_part_est_ce_qui_a_ete_montre(tmp_path, clone):
    """L'agent, ou n'importe quel programme, a eu le temps de changer le fichier entre la lecture et le clic."""
    L = prete(tmp_path, clone)
    c, d = L.etat['envoi']['colis'][0], clone / 'wiki' / 'brouillon' / 'colis'
    (d / (c['nom'] + '.md')).write_text(SECRET, encoding='utf-8')
    (d / (c['nom'] + '-suite.md')).write_text(SECRET, encoding='utf-8')
    L.envoyer(c['nom'])
    assert L.etat['envoi']['colis'][0]['adresse'] and corps(tmp_path) == [['create', c['textes'][0]]] and len(c['textes']) == 1


@pytest.mark.parametrize('ou', ['.md', '-suite.md'])
def test_un_colis_retouche_ne_se_propose_plus(tmp_path, clone, ou):
    L = prete(tmp_path, clone)
    c = L.etat['envoi']['colis'][0]
    f = clone / 'wiki' / 'brouillon' / 'colis' / (c['nom'] + ou)
    f.write_text((f.read_text(encoding='utf-8') if f.exists() else '') + '\n' + SECRET, encoding='utf-8')
    L.preparer_envoi()
    e = L.etat['envoi']
    assert e['colis'] == [] == list(L.colis) and [x['id'] for x in e['restent']] == [c['titre'].rsplit(', ', 1)[-1]] and 'changé après coup' in e['restent'][0]['pourquoi']
    L.envoyer(c['nom'])
    assert not corps(tmp_path)


def test_le_numero_d_un_colis_est_celui_de_son_texte(tmp_path, clone, monkeypatch):
    """Même si l'outil du wiki ne trouvait rien à redire au texte retouché."""
    L = prete(tmp_path, clone)
    c = L.etat['envoi']['colis'][0]
    monkeypatch.setattr(session.wiki(str(clone)), 'ouvrir_colis', lambda t: ({'a.md': 'x'}, ''))
    assert [x['nom'] for x in envoi.preparer(str(clone))[0]] == [c['nom']]
    f = clone / 'wiki' / 'brouillon' / 'colis' / (c['nom'] + '.md')
    f.write_text(f.read_text(encoding='utf-8') + ' ', encoding='utf-8', newline='\n')
    assert envoi.preparer(str(clone))[0] == []


def test_deux_clics_un_seul_ticket(tmp_path, clone, monkeypatch):
    L, partis = prete(tmp_path, clone), []
    c = L.etat['envoi']['colis'][0]
    monkeypatch.setattr(envoi, 'deposer', lambda *a: (partis.append(1), time.sleep(0.6), 'https://exemple.org/1')[2])
    fils = [threading.Thread(target=L.envoyer, args=(c['nom'],)) for _ in range(4)]
    for t in fils:
        t.start()
        time.sleep(0.05)
    for t in fils:
        t.join(10)
    assert partis == [1] and L.etat['envoi']['colis'][0]['adresse']


def test_les_variables_de_python_ne_genent_pas_l_envoi(tmp_path, clone, monkeypatch):
    """PYTHONHOME, laissée par un autre logiciel, empêche tout Python de démarrer."""
    monkeypatch.setenv('PYTHONHOME', str(tmp_path / 'nulle part'))
    monkeypatch.setenv('PYTHONPATH', str(tmp_path))
    assert envoi.preparer(str(clone)) == ([], [])


def test_l_ecran_nomme_chaque_fichier_joint(tmp_path, clone):
    c = prete(tmp_path, clone).etat['envoi']['colis'][0]
    noms = [n for n, _ in c['fichiers']]
    assert noms == sorted(re.findall('(?m)^#### `(.+)`$', '\n'.join(c['textes']))) and len(noms) == 3 and all(o > 0 for _, o in c['fichiers'])


def test_la_suite_est_montree_et_part(tmp_path, clone):
    en_deux(clone)
    L = prete(tmp_path, clone)
    c = L.etat['envoi']['colis'][0]
    assert len(c['textes']) == 2 and len(c['fichiers']) == 3
    L.envoyer(c['nom'])
    assert corps(tmp_path) == [['create', c['textes'][0]], ['comment', c['textes'][1]]] and L.etat['envoi']['colis'][0]['adresse']


def test_une_suite_refusee_repart_seule(tmp_path, clone):
    en_deux(clone)
    L = prete(tmp_path, clone, refuse='comment')
    c = L.etat['envoi']['colis'][0]
    L.envoyer(c['nom'])
    assert L.etat['envoi']['faute'] and L.etat['envoi']['colis'][0]['adresse'] is None
    poser(tmp_path, gh={'compte': 'une-personne'})
    L.envoyer(c['nom'])
    assert [x for x, _ in corps(tmp_path)] == ['create', 'comment', 'comment'] and L.etat['envoi']['colis'][0]['adresse']      # un seul ticket


def test_sans_etre_relie_rien_ne_part(tmp_path, clone):
    L = prete(tmp_path, clone, compte=None)
    assert L.etat['envoi']['phase'] == 'pret' and L.etat['github']['phase'] != 'relie'
    L.envoyer(L.etat['envoi']['colis'][0]['nom'])
    assert not appels(tmp_path, 'create') and L.etat['envoi']['colis'][0]['adresse'] is None


def test_sans_savoir_ou_rien_ne_part(tmp_path, clone):
    L = prete(tmp_path, clone)
    L.reglages = dict(L.reglages, depot=None)
    L.envoyer(L.etat['envoi']['colis'][0]['nom'])
    assert not appels(tmp_path, 'create') and L.etat['envoi']['colis'][0]['adresse'] is None


def test_un_refus_de_github_n_est_jamais_un_envoi(tmp_path):
    """Son code de sortie compte, même quand une adresse s'affiche."""
    poser(tmp_path, gh={'compte': 'une-personne', 'refuse': True})
    c = {'nom': 'colis-0123', 'titre': 'Wiki : page, prob-0123456789', 'textes': ['x']}
    with pytest.raises(envoi.Envoi):
        envoi.deposer(c, 'a/b', str(tmp_path))
    assert not c.get('ticket')

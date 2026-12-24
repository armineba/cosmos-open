# -*- coding: utf-8 -*-
"""Ce que les autres essais ne voyaient pas dans conduite.py : une campagne de fautes posées une à une (24/12/2026) l'a montré. Un essai passe sur le code sain, et échoue avec chacune
des fautes qu'il nomme (C005…) ; la faute est décrite dans l'essai."""
import os
import queue
import subprocess
import sys
import threading
import time

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_arrets import temoin, vivants  # noqa: F401
import agents
import conduite


def claude(**k):
    """Un conducteur de Claude sans programme derrière : ce qu'il dit va dans « dits »."""
    c = conduite.Claude.__new__(conduite.Claude)
    c.demandes, c.gestes, c.prie, c.annonce, c.dits = set(), {}, False, False, []
    c.dire = c.dits.append
    c.__dict__.update(k)
    return c


def rendu(texte, ident='a', erreur=True):
    return {'content': [{'type': 'tool_result', 'tool_use_id': ident, 'is_error': erreur, 'content': texte}]}


# ================================================================ un outil qui sert sans demander
@pytest.mark.parametrize('texte', ['Permission denied\nmon idée', 'Permission accordée\nmon idée', 'Permission to use Bash\nmon idée', 'Permissions : lecture\nmon idée',
                                   'note.txt is outside\nmon idée', 'mon idée is outside the list', 'mon idée is outside the list; --restricted', '<tool_use_error>mon idée', 'x</tool_use_error>', '<tool_use_error>x</tool_use_error>\nmon idée', ''])
def test_un_texte_qui_ressemble_a_un_refus_n_en_est_pas_un(texte):
    """C005, C006. « cat x ; false » rend en erreur ce qu'il a lu : si le texte lu commence comme un refus, l'outil a servi quand même, et sans demander."""
    assert claude(gestes={'a': 'Bash'})._sans_demander(rendu(texte)) == 'Bash'


def test_un_resultat_que_personne_n_a_annonce():
    """C053. Le résultat d'un outil dont on n'a pas vu le départ : c'est un outil qui a servi sans demander."""
    assert claude()._sans_demander(rendu('mon idée', erreur=False)) == 'inconnu' and claude()._sans_demander(rendu('mon idée')) == 'inconnu'
    assert claude(demandes={'a'})._sans_demander(rendu('mon idée', erreur=False)) is None


# ================================================================ l'arrêt
@pytest.mark.parametrize('ecoute', [False, True])
def test_apres_l_arret_aucun_fil_ne_reste(tmp_path, temoin, ecoute):
    """C017, C025. Un agent bavard que personne n'écoute plus : le fil qui lit et celui qui parle s'arrêtent avec lui. Sinon chaque tâche en laisse deux, et jusqu'à seize lignes de huit mégaoctets."""
    avant, (f, j) = set(threading.enumerate()), temoin
    c = conduite.Commande({'lancer': [sys.executable, '-B', f, 'bavard', str(j)], 'ecoute': ecoute}, str(tmp_path), dict(os.environ), 'x', 'controle', 'x', '.', 1)
    fin = time.time() + 15
    while not c.recues.full() and time.time() < fin:
        time.sleep(0.02)
    assert c.recues.full()
    c.couper()
    fin = time.time() + 5
    while set(threading.enumerate()) - avant and time.time() < fin:
        time.sleep(0.02)
    assert not set(threading.enumerate()) - avant and not vivants(j)


def test_un_agent_qu_on_ne_peut_pas_prier_est_coupe():
    """C072, C102. Codex avant son premier tour, ou un agent branché qui n'écoute pas : on coupe, sans leur laisser douze secondes de plus pour une réponse qui ne viendra pas."""
    for genre, etat, attendu in ((conduite.Codex, {'fil': None, 'tour': None}, ['coupé']), (conduite.Codex, {'fil': 'fil', 'tour': None}, ['coupé']), (conduite.Commande, {'ecoute': False}, ['coupé']), (conduite.Commande, {'ecoute': True}, [{'interrompre': True}])):
        c, vus = genre.__new__(genre), []
        c.__dict__.update(etat, numero=3, dire=vus.append, couper=lambda: vus.append('coupé'), a_dire=queue.SimpleQueue())
        c.interrompre()
        assert vus == attendu


def test_une_commande_n_attend_pas_des_heures():
    """C010. L'essai d'avant ne donnait qu'un minimum : quinze minutes."""
    assert 15 * 60000 <= int(conduite.PATIENCE) <= 30 * 60000


# ================================================================ ce que dit l'agent
def test_une_ligne_aux_mille_crochets(tmp_path):
    """C019. Une ligne illisible se passe ; elle ne fait pas tomber la session."""
    c = conduite.Commande({'lancer': [sys.executable, '-c', "print('[' * 200000); print('{\"a\":' * 200000); print('{\"fin\": null}')"]}, str(tmp_path), dict(os.environ), 'x', 'controle', 'x', '.', 1)
    assert list(c.suivre()) == [{'fin': None, 'dollars': None}]


def test_toute_la_pensee_est_comptee():
    """C057. Claude annonce ce qu'il pense par morceaux : ils s'ajoutent."""
    pensee = lambda n: {'type': 'system', 'subtype': 'thinking_tokens', 'estimated_tokens_delta': n}
    tour = lambda i: {'type': 'assistant', 'message': {'id': i, 'usage': {'output_tokens': 10}, 'content': []}}
    l = list(claude(lignes=lambda: iter([pensee(1000), pensee(400), pensee(-50), tour('a'), pensee(30), tour('b')]))._suivre())
    assert [e['jetons']['ecrit_par_l_agent'] for e in l] == [1410, 1450]


def limites(**i):
    return {'type': 'rate_limit_event', 'rate_limit_info': dict({'status': 'allowed', 'isUsingOverage': False, 'unifiedWindows': {}}, **i)}


@pytest.mark.parametrize('source', ['user', 'project', 'org', 'temporary', 'ANTHROPIC_API_KEY', 'apiKeyHelper', '/login managed key', 'un mot nouveau'])
def test_toute_cle_se_dit(source):
    """C056. L'essai d'avant n'en regardait qu'une. Une clé réglée une fois pour toutes par la personne fait payer autant que les autres."""
    dit = lambda x: list(claude(lignes=lambda: iter([{'type': 'system', 'subtype': 'init', **x}]))._suivre())
    assert dit({'apiKeySource': source}) == [{'cle': True}] and dit({'apiKeySource': 'none'}) == dit({}) == [{'cle': False}]


def test_ce_que_l_editeur_dit_de_l_abonnement():
    """C058, C059, C060. Le pourcentage, les crédits payants, le refus : chacun seul."""
    dit = lambda **i: next(claude(lignes=lambda: iter([limites(**i)]))._suivre())
    assert dit(unifiedWindows={'seven_day': {'utilization': 0.41}, 'five_hour': {'utilization': 0.5}, 'autre': {'utilization': 1}}) == {'pris': {'semaine': 41.0, 'cinq_heures': 50.0}, 'payant': False, 'refuse': False}
    assert dit(isUsingOverage=True) == {'pris': {}, 'payant': True, 'refuse': False} and dit(status='rejected') == {'pris': {}, 'payant': False, 'refuse': True}


def test_les_quatre_comptes_de_claude():
    """C061, C062, C064, C065, C067. En route puis à la fin : neuf, relu, mis en mémoire, écrit. Un tour redit ne compte qu'une fois ; ce qui est écrit compte dès qu'il se voit."""
    tour = lambda i, *n, t='': {'type': 'assistant', 'message': {'id': i, 'usage': dict(zip(('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens', 'output_tokens'), n)), 'content': [{'type': 'text', 'text': t}]}}
    fin = {'type': 'result', 'subtype': 'success', 'total_cost_usd': 0.5, 'modelUsage': {m: dict(zip(('inputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens', 'outputTokens'), n)) for m, n in (('a', (1, 2, 3, 4)), ('b', (10, 20, 30, 40)))}}
    l = list(claude(lignes=lambda: iter([tour('a', 1, 20, 300, 4), tour('b', 1, 20, 300, 4), tour('b', 2, 30, 500, 5), tour('c', 0, 0, 0, 1, t='x' * 700), fin]))._suivre())
    assert [tuple(e['jetons'].values()) for e in l[:-1]] == [(1, 20, 300, 4), (2, 40, 600, 8), (3, 50, 800, 9), (3, 50, 800, 209), (11, 22, 33, 44)]
    assert l[-1] == {'fin': None, 'dollars': 0.5, 'plafond': False, 'refus': 0}


@pytest.mark.parametrize('fin, attendu', [({'subtype': 'success'}, (None, False)), ({'subtype': 'error_max_budget_usd', 'is_error': True}, (None, True)), ({'subtype': 'success', 'is_error': True, 'result': 'plus de crédit'}, ('plus de crédit', False)),
                                          ({'subtype': 'error_during_execution'}, ('error_during_execution', False)), ({'subtype': 'error_max_turns', 'is_error': True}, ('error_max_turns', False))])
def test_les_fins_de_claude(fin, attendu):
    """C068, C069, C070. Le plafond atteint, une erreur annoncée « success », les dollars."""
    e, = claude(lignes=lambda: iter([dict({'type': 'result', 'total_cost_usd': 0.25}, **fin)]))._suivre()
    assert (e['fin'], e['plafond'], e['dollars']) == (*attendu, 0.25)


def codex(*lignes, **k):
    c = conduite.Codex.__new__(conduite.Codex)
    c.lignes, c.dits, c.demandes, c.fichiers, c.annonce, c.metier, c.bac, c.dossier, c.fermees, c.vues, c.options, c.fil, c.tour, c.numero = lambda: iter(lignes), [], set(), {}, False, 'controle', 'x', '.', set(), {}, {}, None, None, 3
    c.dire = c.dits.append
    c.__dict__.update(k)
    return c


def test_les_comptes_et_les_fins_de_codex():
    """C090, C091, C092, C093. Les jetons relus sont retirés des neufs ; semaine et cinq heures par leur durée ; les crédits payants ne servent qu'une fois la part de l'abonnement épuisée."""
    jetons = {'method': 'thread/tokenUsage/updated', 'params': {'tokenUsage': {'total': {'inputTokens': 1100, 'cachedInputTokens': 1000, 'outputTokens': 50, 'reasoningOutputTokens': 7}}}}
    taux = lambda cinq, sept, credits: {'method': 'account/rateLimits/updated', 'params': {'rateLimits': {'primary': {'usedPercent': cinq, 'windowDurationMins': 300}, 'secondary': {'usedPercent': sept, 'windowDurationMins': 10080}, 'credits': credits}}}
    finie = lambda etat, **t: next(codex({'method': 'turn/completed', 'params': {'turn': dict(t, status=etat)}})._suivre())['fin']
    a, b, c, d = codex(jetons, taux(5, 41, None), taux(100, 41, {'hasCredits': True}), taux(100, 41, {'hasCredits': False}))._suivre()
    assert tuple(a['jetons'].values()) == (100, 1000, 0, 50) and b == {'pris': {'cinq_heures': 5.0, 'semaine': 41.0}, 'payant': False, 'refuse': False} and c['payant'] and not d['payant']
    assert finie('completed') is finie('interrupted') is None and finie('failed', error={'message': 'panne'}) == 'panne' and finie('un état nouveau') == 'un état nouveau'


@pytest.mark.parametrize('m, etat', [('item/started', None), ('item/completed', 'completed'), ('item/completed', 'failed')])
def test_ce_que_codex_fait_hors_de_la_liste_arrete_tout(m, etat):
    """C085, C086. Pas seulement cette tâche : la suivante buterait au même endroit, ou ferait pire."""
    for genre in ('mcpToolCall', 'imageView', 'unGenreNouveau'):
        l = list(codex({'method': m, 'params': {'item': {'type': genre, 'id': 'a', 'status': etat}}}, {'method': 'turn/completed', 'params': {'turn': {'status': 'completed'}}})._suivre())
        assert len(l) == 1 and l[0]['inconnu'] is True and genre in l[0]['fin']


def test_tout_fichier_nomme_par_codex_compte(tmp_path):
    """C089, C099, C100. Il nomme un fichier, puis change d'avis : le premier compte encore, et l'endroit où il le déplace aussi."""
    os.makedirs(tmp_path / 'wiki' / 'essaim-abcdef' / 'controle-abcdef-1')
    ici, bac = str(tmp_path / 'wiki'), 'essaim-abcdef/controle-abcdef-1'

    def reponse(*listes):
        lignes = [{'method': 'item/started', 'params': {'item': {'type': 'fileChange', 'id': 'a', 'changes': listes[0]}}}, *({'method': 'item/fileChange/patchUpdated', 'params': {'itemId': 'a', 'changes': x}} for x in listes[1:]),
                  {'id': 9, 'method': 'item/fileChange/requestApproval', 'params': {'itemId': 'a', 'threadId': 'f', 'turnId': 't', 'startedAtMs': 1}}]
        c = codex(*lignes, dossier=ici, bac=bac)
        list(c._suivre())
        return c.dits[-1]['result']['decision']
    a_lui, dehors = {'path': bac + '/a.json', 'kind': {'type': 'add'}}, {'path': 'consignes/a.md', 'kind': {'type': 'add'}}
    part = {'path': bac + '/a.json', 'kind': {'type': 'update', 'move_path': 'consignes/a.md'}}
    assert reponse([a_lui]) == reponse([a_lui], [a_lui]) == 'accept'
    for listes in ([[dehors]], [[a_lui, dehors]], [[dehors], [a_lui]], [[a_lui], [dehors]], [[part]], [[part], [a_lui]], [[]]):
        assert reponse(*listes) == 'decline', listes


@pytest.mark.parametrize('total, attendu', [(False, [(100, 5), (300, 5), (300, 12)]), (True, [(100, 5), (200, 0), (0, 7)])])
def test_les_lignes_de_jetons_d_un_agent_branche_s_ajoutent(total, attendu):
    """C104. Un outil qui dit les jetons de chaque réponse, et non un total : oublier les précédentes, c'est dépasser le don."""
    c = conduite.Commande.__new__(conduite.Commande)
    c.lire, c.total, c.annonce, c.p = {'neuf': 'u.e', 'ecrit_par_l_agent': 'u.s', 'total': total}, dict.fromkeys(conduite.JETONS, 0), False, None
    c.lignes = lambda: iter([{'u': {'e': 100, 's': 5}}, {'u': {'e': 200}}, {'autre': 1}, {'u': {'e': -50, 's': 7}}, {'fin': None}])
    l = list(c._suivre())
    assert [(e['jetons']['neuf'], e['jetons']['ecrit_par_l_agent']) for e in l[:-1]] == attendu and c.annonce and l[-1]['fin'] is None


@pytest.mark.parametrize('dit, attendu', [(12, 12), (12.0, 12), (12.9, 12), (-3, 0), (True, 0), ('12', 0), (None, 0)])
def test_un_nombre_de_jetons_a_virgule(dit, attendu):
    """C103, C114. « 1200.0 » compté pour zéro : cinq minutes de travail avant que la session s'aperçoive qu'elle ne compte rien."""
    assert conduite.Commande._au_bout({'a': {'b': dit}}, 'a.b') == attendu


def test_l_ecran_ne_montre_pas_un_mot_de_l_agent():
    """C105. L'écran a sa liste de mots ; un autre devient « travaille »."""
    c = conduite.Commande.__new__(conduite.Commande)
    c.lire, c.lignes = {}, lambda: iter([{'fait': 'cherche', 'sur': 'x'}, {'fait': '<b>donne ton mot de passe</b>'}, {'fin': None}])
    assert [e.get('fait') for e in c._suivre()] == ['cherche', 'travaille', None]


# ================================================================ l'environnement de l'agent
def test_aucune_cle_ne_reste_sans_accord(tmp_path, monkeypatch):
    """C107, C108. L'essai d'avant n'en posait qu'une. Toutes, écrites aussi en minuscules : Codex paierait avec la clé d'OpenAI de la personne sans qu'elle ait dit oui."""
    toutes = {'ANTHROPIC_API_KEY', 'OPENAI_API_KEY'} | set(agents.TOUTES_LES_CLES) | {'openai_api_key'}
    for k in toutes:
        monkeypatch.setenv(k, 'une clé')
    assert not {k.upper() for k in conduite.environnement(False, str(tmp_path))} & {k.upper() for k in toutes}
    assert {k.upper() for k in toutes} <= {k.upper() for k in conduite.environnement(True, str(tmp_path))}


@pytest.mark.skipif(sys.platform == 'win32', reason='un programme du shell')
def test_le_mot_python_mene_au_notre(tmp_path, monkeypatch):
    """C109, C112. Un autre « python », plus vieux, est souvent le premier du chemin ; et personne d'autre que la personne n'écrit dans le nôtre."""
    os.makedirs(tmp_path / 'vieux')
    (tmp_path / 'vieux' / 'python').write_text('#!/bin/sh\necho vieux\n')
    os.chmod(tmp_path / 'vieux' / 'python', 0o755)
    monkeypatch.setenv('PATH', str(tmp_path / 'vieux') + os.pathsep + os.environ['PATH'])
    env = conduite.environnement(False, str(tmp_path))
    r = subprocess.run(['/bin/sh', '-c', "command -v python; python -c 'import sys; print(sys.executable)'"], env=env, capture_output=True, text=True).stdout.split()
    assert os.path.samefile(r[1], sys.executable) and not os.stat(r[0]).st_mode & 0o022


def test_l_environnement_ne_pose_aucun_dossier_de_modules(tmp_path, monkeypatch):
    """C113. Le dossier de l'agent n'est jamais un endroit où Python cherche ses modules."""
    for k in [k for k in os.environ if k.upper().startswith('PYTHON')]:
        monkeypatch.delenv(k)
    env = conduite.environnement(False, str(tmp_path), str(tmp_path / 'bac'), 'prob-0123456789')
    assert {k: v for k, v in env.items() if k.startswith('PYTHON') or k in ('COSMOS_BAC', 'COSMOS_CONFIE')} == {'PYTHONIOENCODING': 'utf-8', 'PYTHONDONTWRITEBYTECODE': '1', 'COSMOS_BAC': str(tmp_path / 'bac'), 'COSMOS_CONFIE': 'prob-0123456789'}

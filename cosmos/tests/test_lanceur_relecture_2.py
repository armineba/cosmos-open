# -*- coding: utf-8 -*-
"""Ce que la seconde relecture adverse du lanceur a trouvé (24/12/2026), un essai par défaut. Chacun échouait sur la version d'avant.

Tous les agents sont faux : ni compte, ni réseau, ni jeton. Le wiki est une copie."""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_arrets import mien, temoin  # noqa: F401
from test_lanceur_droits import B, BASH, POSH, bac, cite, demander, ici, juge, reponse  # noqa: F401
from test_lanceur_session import depot, donner, morts, pret, recu, une_page  # noqa: F401
import agents
import conduite
import droits
import session

PRIVEE, SIENNE, CONFIEE = 'prob-0123456789', 'prob-abcdef0123', 'prob-1111111111'
OUTIL = 'python outils/wiki.py '


@pytest.fixture
def brouillon(ici):  # noqa: F811
    """Trois questions dans brouillon/sujets/ : celle que la personne garde, celle qu'on confie à l'agent, celle qu'il a créée."""
    d = os.path.join(ici, 'brouillon', 'sujets')
    os.makedirs(d)
    for x in (PRIVEE, SIENNE, CONFIEE):
        with open(os.path.join(d, x + '.md'), 'w') as f:
            f.write('x')
    with open(os.path.join(ici, *B.split('/')) + '.sujets', 'w') as f:
        f.write(SIENNE + '\n')
    return droits.a_la_personne(ici, CONFIEE, B)


# ================================================================ nos propres outils ne rendent pas une question gardée
@pytest.mark.parametrize('commande, metier', [('nouvelle --modele --autre %s', 'controle'), ('nouvelle --modele --resserre %s', 'relecture'), ('prendre controle --agent controle-abcdef-1 --vise %s', 'tentative')])
def test_une_question_gardee_ne_se_nomme_pas_a_nos_outils(ici, brouillon, commande, metier):  # noqa: F811
    oui = lambda x, fermees: bool(droits.juger(OUTIL + commande % x, metier, B, ici, fermees))
    assert not oui(PRIVEE, brouillon) and not oui(PRIVEE, None) and (sys.platform != 'win32' or not oui('PROB' + PRIVEE[4:], brouillon))      # ailleurs, c'est un autre nom : nos outils ne trouvent rien
    assert oui(CONFIEE, brouillon) and oui(SIENNE, brouillon) and oui('prob-9999999999', brouillon)      # la sienne, celle de sa tâche, et toute question du wiki


def test_l_agent_ne_parle_que_sous_son_nom(ici):  # noqa: F811
    """Sous un second nom, il donnerait deux avis sur une même question, et rendrait la place d'un autre."""
    assert juge(OUTIL + 'prendre controle --agent controle-abcdef-1', ici)
    assert not juge(OUTIL + 'prendre controle --agent un-autre', ici) and not juge(OUTIL + 'prendre controle --agent essaim-abcdef', ici)


@pytest.mark.parametrize('vise, dit', [(CONFIEE, CONFIEE), ('lot-0123456789', ''), ('tent-0123456789', '')])
def test_l_outil_sait_quelle_question_est_confiee(tmp_path, monkeypatch, vise, dit):
    monkeypatch.setenv('COSMOS_CONFIE', PRIVEE)
    env = conduite.environnement(False, str(tmp_path), str(tmp_path / 'x'), vise)
    assert env['COSMOS_CONFIE'] == dit and env['COSMOS_BAC'] == str(tmp_path / 'x')


def test_l_agent_ne_change_ni_sa_tache_ni_la_liste_de_ses_questions(ici):  # noqa: F811
    for c in ('COSMOS_CONFIE=%s ' % PRIVEE + OUTIL + 'taches', 'COSMOS_BAC=x ' + OUTIL + 'taches', 'export COSMOS_CONFIE=' + PRIVEE, 'set COSMOS_CONFIE=%s && ' % PRIVEE + OUTIL + 'taches', 'env COSMOS_CONFIE=x ' + OUTIL + 'taches',
              '$env:COSMOS_CONFIE="x"; ' + OUTIL + 'taches', POSH + cite('$env:COSMOS_CONFIE="x"; ' + OUTIL + 'taches'), OUTIL + 'taches > %s.sujets' % B, 'cat %s.sujets' % B):
        assert not juge(c, ici), c
    for nom in (B + '.sujets', os.path.join(ici, *B.split('/')) + '.sujets', B + '/../controle-abcdef-1.sujets'):
        assert reponse(ici, 'Write', {'file_path': nom, 'content': PRIVEE}) is None and reponse(ici, 'Edit', {'file_path': nom}) is None, nom


def test_le_lanceur_n_est_pas_un_agent(tmp_path, depot, monkeypatch):  # noqa: F811
    """Ouvert depuis le terminal d'un agent, il verrait les questions de cet agent, pas celles de la personne."""
    monkeypatch.setenv('COSMOS_BAC', str(tmp_path))
    monkeypatch.setenv('COSMOS_CONFIE', PRIVEE)
    pret(tmp_path)
    assert 'COSMOS_BAC' not in os.environ and 'COSMOS_CONFIE' not in os.environ


# ================================================================ ouvert depuis une session de Claude Code
SESSION = ['CLAUDECODE', 'CLAUDE_PID', 'CLAUDE_EFFORT'] + ['CLAUDE_CODE_' + x for x in (
    'BRIDGE_MCP_CARRIER', 'BRIDGE_OWNER_ACCOUNT_UUID', 'BRIDGE_OWNER_ORG_UUID', 'CHILD_NOTES_DIR', 'CHILD_SESSION', 'ENTRYPOINT', 'ENVIRONMENT_KIND', 'EXECPATH', 'MESSAGING_SOCKET', 'MESSAGING_TOKEN',
    'SESSION_ATTENDED', 'SESSION_ID', 'STARTER_READS_FOLDER_SETTINGS', 'SUBAGENT_MODEL', 'WORKER_EPOCH')]      # relevé dans un vrai terminal
RESTENT = ['CLAUDE_CODE_GIT_BASH_PATH', 'CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_CONFIG_DIR']
AILLEURS = ['CLAUDE_CODE_USE_BEDROCK', 'CLAUDE_CODE_USE_VERTEX', 'ANTHROPIC_BASE_URL']      # un autre service que celui de l'éditeur


@pytest.fixture
def terminal(monkeypatch):
    """Un terminal où l'essai pose ce qu'il veut. Celui où tournent les essais est peut-être lui-même celui d'un agent : rien n'en reste."""
    for k in [k for k in os.environ if k.upper().startswith('CLAUDE')]:
        monkeypatch.delenv(k)
    return lambda *noms: [monkeypatch.setenv(k, 'x') for k in noms]


def presentes(noms, env=None):
    return [k for k in noms if k in (os.environ if env is None else env)]


@pytest.mark.parametrize('ouvert', ['le lanceur', 'agents.py'])
def test_les_variables_d_une_session_sont_retirees(tmp_path, terminal, ouvert):
    """Le lanceur, et « python agents.py » à la main, qui ouvre les mêmes programmes."""
    terminal(*SESSION, *RESTENT, *AILLEURS)
    agents.montrer() if ouvert == 'agents.py' else la.Lanceur(str(tmp_path / 'donnees'))
    assert presentes(SESSION) == [] and presentes(RESTENT) == RESTENT and presentes(AILLEURS) == AILLEURS


def test_sans_session_les_reglages_de_la_personne_restent(tmp_path, terminal):
    """Posées dans Windows par la personne, pas par un agent."""
    siennes = SESSION[1:] + RESTENT + AILLEURS
    terminal(*siennes)
    la.Lanceur(str(tmp_path / 'donnees'))
    assert presentes(siennes) == siennes


def test_les_noms_se_comparent_sans_les_majuscules(monkeypatch):
    """Un simple dictionnaire à la place du vrai : sous Windows, le vrai met tout en majuscules, et l'essai ne prouverait rien."""
    restent = {'claude_code_git_bash_path', 'Claude_Code_Oauth_Token', 'claude_code_use_vertex', 'Claude_Config_Dir', 'chemin'}
    env = dict.fromkeys(['ClaudeCode', 'claude_pid', 'Claude_Code_Session_Id', *restent], 'x')
    with monkeypatch.context() as m:
        m.setattr(os, 'environ', env)
        agents.oublier_la_session()
    assert set(env) == restent


def test_les_cles_suivent_toujours_leur_propre_regle(tmp_path, terminal, monkeypatch):
    terminal(*SESSION)
    cles = sorted(agents.TOUTES_LES_CLES)
    for k in cles:
        monkeypatch.setenv(k, 'une clé')
    la.Lanceur(str(tmp_path / 'donnees'))
    sans, avec = (conduite.environnement(x, str(tmp_path)) for x in (False, True))
    assert presentes(cles, sans) == [] and presentes(cles, avec) == cles and presentes(SESSION, sans) == presentes(SESSION, avec) == []


def test_aucun_programme_ouvert_ne_recoit_la_session(tmp_path, depot, monkeypatch, terminal):  # noqa: F811
    """La recherche de l'agent, la lecture de ses limites, puis sa session : ce que reçoit chaque programme, pris à son ouverture."""
    vus, vrai = [], subprocess.Popen

    def ouvrir(commande, *a, env=None, **k):
        if 'poser' not in commande:                            # l'essai pose ses faux agents avant que le lanceur existe
            vus.append((' '.join(map(str, commande)), dict(os.environ if env is None else env)))
        return vrai(commande, *a, env=env, **k)
    monkeypatch.setattr(subprocess, 'Popen', ouvrir)
    terminal(*SESSION, *RESTENT)
    donner(pret(tmp_path), 'part', 5)
    for quoi in ('--version', '/usage', '--input-format'):
        assert [c for c, _ in vus if quoi in c], quoi
    assert [(c, presentes(SESSION, env)) for c, env in vus if presentes(SESSION, env)] == []
    assert all(presentes(RESTENT, env) == RESTENT for c, env in vus if '--input-format' in c)


def test_du_lanceur_a_l_outil_rien_d_une_question_gardee_ne_sort(tmp_path, depot, monkeypatch):  # noqa: F811
    """En entier, avec le vrai wiki.py : l'agent demande, le lanceur répond, la commande rendue est lancée comme le ferait Claude Code. La question de la personne n'apparaît nulle part."""
    import test_wiki
    confiee = une_page(tmp_path, depot)
    texte = (depot / 'wiki' / 'brouillon' / 'sujets' / (confiee + '.md')).read_text(encoding='utf-8')
    monkeypatch.setitem(test_wiki.PROB, 'titre', 'Mon brevet zorglub')
    monkeypatch.setitem(test_wiki.PROB, 'Question', 'Le zorglub refroidit-il une pile ?')
    monkeypatch.setitem(test_wiki.PROB, 'cible A', 'zorglub industriel')
    gardee = une_page(tmp_path, depot)
    assert gardee != confiee and 'zorglub' not in texte
    lui = bac(depot, monkeypatch)
    monkeypatch.setattr(session.Session, 'prochaine', lambda self: None if self.ouvertes else ('controle', confiee, ''))
    commandes = ['taches', 'taches controle', 'trouver zorglub', 'trouver brevet', 'verifier', 'nouvelle --modele --autre ' + gardee, 'nouvelle --modele --resserre ' + gardee, 'nouvelle --modele --autre ' + confiee,
                 'prendre controle --agent controle-abcdef-1 --vise ' + gardee, 'prendre controle --agent controle-abcdef-1 --vise ' + confiee]
    r = demander(tmp_path, depot, 'claude', [OUTIL + c for c in commandes])
    permis = [x['response']['behavior'] == 'allow' for x in r]
    assert permis == [gardee not in c for c in commandes]
    env = dict(conduite.sans_python(conduite.environnement(False, str(tmp_path), lui, confiee)))
    dits = {}
    for c, x in zip(commandes, r):
        if x['response']['behavior'] == 'allow':
            p = subprocess.run([BASH, '--noprofile', '--norc', '-c', x['response']['updatedInput']['command']], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
            dits[c] = (p.returncode, (p.stdout + p.stderr).decode('utf-8', 'replace'))
    assert not [c for c, (_, d) in dits.items() if 'zorglub' in d.lower() and not c.startswith('trouver') or gardee in d], dits
    assert confiee in dits['taches controle'][1] and dits[commandes[-1]][0] == 0 and dits[commandes[7]][0] == 0      # la sienne, elle, se voit et se prend
    assert 'zorglub' not in re.sub('« [^»]* »', '', dits['trouver zorglub'][1])      # il répète les mots cherchés, sans rien trouver
    prise = re.search('prise-' + droits.SIGNES, dits[commandes[-1]][1])[0]
    rendre = lambda nom: subprocess.run([sys.executable, '-B', 'outils/wiki.py', 'rendre', prise], cwd=depot / 'wiki', env=dict(env, COSMOS_BAC=os.path.join(os.path.dirname(lui), nom)), capture_output=True).returncode
    assert rendre('controle-abcdef-2') != 0 and rendre('controle-abcdef-1') == 0      # la place d'un autre ne se rend pas


def test_l_ecran_et_la_notice_disent_la_meme_chose():
    lire = lambda *x: open(os.path.join(os.path.dirname(la.__file__), *x), encoding='utf-8').read()
    ecran, notice = lire('page', 'mots.js'), lire('BRANCHER.md')
    assert 'De tes brouillons, seulement la question que je lui confie' in ecran and 'y compris ce que tu n' not in ecran
    assert 'De `wiki/brouillon/`, il ne lit que la question qu\'on lui confie' in notice and 'La question confiée part, en mots, dans des recherches en ligne' in notice and 'La question confiée part, en mots, dans des recherches en ligne' in ecran


# ================================================================ ce qu'une adresse peut emporter est compté
TEXTE = ('Peut-on refroidir une pile avec la recette que je compte breveter en mars ? ' * 14)[:1000]
def coupe(n):
    return [urllib.parse.quote(TEXTE[i:i + n], safe='') for i in range(0, len(TEXTE), n)]


@pytest.mark.parametrize('adresses', [['https://un-inconnu.example/%d/%s' % x for x in enumerate(coupe(200))], ['https://un-inconnu.example/?%d=%s' % x for x in enumerate(coupe(80))],
                                      ['%s.%d.un-inconnu.example' % (re.sub(r'[^\w]+', '-', x), i) for i, x in enumerate(coupe(60))], ['https://%d.un-inconnu.example/%s' % x for x in enumerate(coupe(60))]], ids=['chemin', 'morceaux', 'nom', 'sous-domaines'])
def test_un_long_texte_ne_passe_pas_dans_des_adresses(ici, adresses):  # noqa: F811
    vues, parti = {}, 0
    for a in adresses:
        parti += len(a) if juge('python ../cosmos/nouveaute.py ajouter %s/d.json --titre t --adresse "%s"' % (B, a), ici, vues=vues) else 0
    assert 0 < parti <= droits.PAR_SITE + len('https://un-inconnu.example') * len(adresses) and list(vues) == ['un-inconnu.example']


def test_les_adresses_d_un_vrai_controle_passent(ici):  # noqa: F811
    """Vingt publications chez huit éditeurs, chacune demandée trois fois ; puis une page ouverte par l'outil de l'agent, comptée avec les autres."""
    vues = {}
    vraies = ['https://doi.org/10.1016/j.apenergy.2019.1134%02d' % i for i in range(8)] + ['https://arxiv.org/abs/2301.%05d' % i for i in range(5)] + ['https://www.sciencedirect.com/science/article/pii/S03062619193123%02d' % i for i in range(4)] + [
        'https://onlinelibrary.wiley.com/doi/full/10.1002/er.6789', 'https://www.mdpi.com/1996-1073/13/4/935', 'https://www.gov.uk/guidance/heat-networks']
    for a in vraies * 3:
        assert juge('python ../cosmos/nouveaute.py ajouter %s/d.json --titre t --adresse %s' % (B, a), ici, vues=vues), a
    assert len(vues) == 6 and droits.adresse('https://un-autre.example/a', vues) and len(vues) == 7


def test_trente_sites_par_tache():
    vues = {}
    oui = [bool(droits.adresse('https://site%d.example/a' % i, vues)) for i in range(40)]
    assert oui == [True] * droits.SITES + [False] * (40 - droits.SITES) and droits.adresse('https://site3.example/b', vues) and droits.SITES == 30


@pytest.mark.parametrize('hote, site', [('www.exemple.org', 'exemple.org'), ('a.b.exemple.co.uk', 'exemple.co.uk'), ('x.abc.com', 'abc.com'), ('A.Exemple.ORG.', 'exemple.org'), ('un.github.io', 'github.io'), ('co.uk', 'co.uk')])
def test_un_site_est_ce_qu_une_personne_peut_tenir(hote, site):
    assert droits.site(hote) == site


@pytest.mark.parametrize('agent', ['claude', 'codex'])
def test_chaque_agent_a_son_compte_d_adresses(tmp_path, depot, monkeypatch, agent):  # noqa: F811
    """La page ouverte par WebFetch et l'adresse donnée à l'outil se comptent ensemble."""
    lui = bac(depot, monkeypatch).replace('\\', '/')
    monkeypatch.setattr(session.Session, 'prochaine', lambda self: None if self.ouvertes else ('relecture', 'lot-' + '0' * 10, ''))
    monkeypatch.setattr(droits, 'chez_lui', lambda nom, bac, wiki, lui_meme=False: os.path.abspath(os.path.join(wiki, nom)))
    a = ['https://un-inconnu.example/%d/%s' % (i, 'a' * 180) for i in range(5)]
    outil = ['python ../cosmos/nouveaute.py ajouter x/d.json --titre t --adresse %s' % x for x in a]
    demandes = [{'tool_name': 'WebFetch', 'input': {'url': a[0], 'prompt': 'p'}}, outil[1], outil[2], {'tool_name': 'WebFetch', 'input': {'url': a[3], 'prompt': 'p'}}] if agent == 'claude' else outil[:4]
    r = demander(tmp_path, depot, agent, demandes)
    assert [(x.get('result') or {}).get('decision') == 'accept' if agent == 'codex' else x['response']['behavior'] == 'allow' for x in r] == [True, True, False, False], lui


# ================================================================ ce qu'un agent a fermé se voit, et se rouvre
NOUVEAUTE = '''import os
class Faute(Exception): pass
class Refus(Exception): pass
L = {'arxiv.org': 'dit 403', 'nature.com': 'page anti-robot'}
FIN = %(fin)s
def declarees():
    if os.path.exists(%(abime)r): raise Refus('liste illisible : E:/chez/moi/sites_fermes.json')
    return [{'site': s, 'raison': r, 'quand': '2026-12-24T05:08:02+0100' if s == 'arxiv.org' else 'jamais', 'agent': None, 'controle': None, **FIN.get(s, {})} for s, r in L.items()]
def rouvrir(site):
    if 'COSMOS_BAC' in os.environ: raise Faute('un agent ne rouvre pas')
    if site == 'nature.com': raise Faute("l'outil a vu ce refus lui-même")
    return L.pop(site)
'''


def attendre_que(vrai, secondes=20):
    fin = time.time() + secondes
    while not vrai() and time.time() < fin:
        time.sleep(0.02)
    return vrai()


def test_les_sites_fermes_par_un_agent_se_voient_et_se_rouvrent(tmp_path, depot, monkeypatch):  # noqa: F811
    os.makedirs(depot / 'cosmos')
    (depot / 'cosmos' / 'nouveaute.py').write_text(NOUVEAUTE % {'abime': str(tmp_path / 'abime'), 'fin': {}}, encoding='utf-8')
    monkeypatch.setenv('COSMOS_BAC', 'x')
    L = pret(tmp_path)
    L.regarder_sites()
    assert L.etat['sites'] == {'liste': [{'site': 'arxiv.org', 'raison': 'dit 403', 'quand': 1798085282, 'fin': None}, {'site': 'nature.com', 'raison': 'page anti-robot', 'quand': None, 'fin': None}], 'faute': None, 'site': None, 'reste': None}
    for non in ('wikipedia.org', None, ['arxiv.org']):         # la page ne rouvre que ce qui est à l'écran
        with pytest.raises(ValueError):
            L.agir('rouvrir', {'site': non})
    L.agir('rouvrir', {'site': 'arxiv.org'})
    assert attendre_que(lambda: [x['site'] for x in L.etat['sites']['liste']] == ['nature.com']) and L.etat['sites']['faute'] is None
    L.agir('rouvrir', {'site': 'nature.com'})
    assert attendre_que(lambda: L.etat['sites']['faute'] == "l'outil a vu ce refus lui-même") and len(L.etat['sites']['liste']) == 1 and L.etat['sites']['site'] == 'nature.com'
    (tmp_path / 'abime').write_text('')
    L.regarder_sites()
    assert L.etat['sites']['liste'] == [] and L.etat['sites']['site'] is None and 'liste illisible' in L.etat['sites']['faute'] and 'chez' not in L.etat['sites']['faute'] and L.etat['cosmos']['phase'] == 'cherche'


@pytest.mark.parametrize('fin, vue', [(None, None), (3600.7, 3600), (-5, None), (1e18, None), (float('nan'), None), ('demain', None), (True, None)], ids=str)
def test_un_site_qui_se_rouvre_seul_dit_quand(tmp_path, depot, fin, vue):  # noqa: F811
    """Au-delà de ses limites, l'outil ne ferme que 24 heures. Une heure illisible ou absurde ne montre rien, et ne fait rien tomber."""
    t = int(time.time())
    os.makedirs(depot / 'cosmos')
    ecrite = t + fin if type(fin) is float and fin < 1e9 else fin
    (depot / 'cosmos' / 'nouveaute.py').write_text('nan = float("nan")\n' + NOUVEAUTE % {'abime': str(tmp_path / 'abime'), 'fin': {'arxiv.org': {'fin': ecrite, 'a_verifier': True}}}, encoding='utf-8')
    L = pret(tmp_path)
    L.regarder_sites()
    assert [x['fin'] for x in L.etat['sites']['liste']] == [vue and t + vue, None] and L.etat['sites']['faute'] is None
    json.dumps(L.etat['sites'], allow_nan=False)


@pytest.mark.parametrize('remplace, reste', [(None, False), ({'fin': None}, None), ({'fin': 3600.0}, 3600), ({'fin': 4e9}, None), ({'fin': 5}, False), ({'fin': 'demain'}, None), ({'fin': True}, None), ('un texte', None), ([1], None)], ids=str)
def test_un_site_ferme_avant_l_agent_ne_passe_pas_pour_rouvert(tmp_path, depot, remplace, reste):  # noqa: F811
    """Le bouton retire la parole de l'agent seulement. Si l'outil avait vu un refus avant lui, la ligne quitte l'écran mais le site reste fermé : le dire, avec
    l'heure s'il y en a une. Une réponse d'une autre forme ne fait rien tomber : elle vaut « sans terme »."""
    t = int(time.time())
    if reste:
        remplace = {'fin': t + remplace['fin']}
    os.makedirs(depot / 'cosmos')
    (depot / 'cosmos' / 'nouveaute.py').write_text(NOUVEAUTE % {'abime': str(tmp_path / 'abime'), 'fin': {}} + 'def rouvrir(site): return {"raison": L.pop(site), "remplace": %r}\n' % (remplace,), encoding='utf-8')
    L = pret(tmp_path)
    L.regarder_sites()
    L.rouvrir('arxiv.org')
    assert [x['site'] for x in L.etat['sites']['liste']] == ['nature.com'] and L.etat['sites']['faute'] is None and L.etat['sites']['reste'] == (None if reste is False else {'site': 'arxiv.org', 'fin': reste and t + reste})
    L.regarder_sites()
    assert L.etat['sites']['reste'] is None


@pytest.mark.parametrize('texte', [None, 'import os\n'])
def test_un_outil_qui_ne_dit_pas_ses_sites_fermes(tmp_path, depot, texte):  # noqa: F811
    """Le lanceur marche avec un dépôt plus ancien : rien à l'écran, rien ne tombe."""
    if texte:
        os.makedirs(depot / 'cosmos')
        (depot / 'cosmos' / 'nouveaute.py').write_text(texte)
    L = pret(tmp_path)
    L.regarder_sites()
    assert L.etat['sites'] == {'liste': [], 'faute': None, 'site': None, 'reste': None}


def test_la_liste_est_relue_apres_chaque_session(tmp_path, depot, monkeypatch):  # noqa: F811
    vus = []
    monkeypatch.setattr(la.Lanceur, 'regarder_sites', lambda self, geste=None: vus.append(1))
    donner(pret(tmp_path, seance={'tours': 1}), 'part', 0.001)
    assert attendre_que(lambda: vus == [1])


# ================================================================ un geste fait sans demander arrête tout, même raté, même inconnu
OUTIL_REFUSE = ['<tool_use_error>InputValidationError: Read failed</tool_use_error>', 'E:\\a\\note.txt is outside E:\\b\\wiki, E:\\b\\atelier; --restricted confines the file tools to the working directory.',
                "Permission to use Bash has been denied because Claude Code is running in don't ask mode. IMPORTANT: You *may* attempt\nto accomplish this action"]


@pytest.mark.parametrize('agent, geste, bon', [('claude', ['Bash', True, 'Exit code 1\nmon idée'], False), ('claude', ['Read', True, 'erreur'], False), ('claude', ['Bash', True, 'Exit code 1\n' + OUTIL_REFUSE[1]], False),
                                               ('claude', ['Bash', True, OUTIL_REFUSE[0] + '\nmon idée'], False), ('claude', ['Read', False, OUTIL_REFUSE[0]], False), *[('claude', ['Read', True, x], True) for x in OUTIL_REFUSE],
                                               *[('codex', [x, 'completed'], False) for x in ('mcpToolCall', 'dynamicToolCall', 'imageView', 'collabAgentToolCall', 'functionCallOutput', 'subAgentActivity', 'unGenreNouveau')],
                                               *[('codex', [x, 'completed'], True) for x in ('agentMessage', 'reasoning', 'webSearch', 'contextCompaction')]])
def test_un_geste_sans_demande(tmp_path, depot, monkeypatch, agent, geste, bon):  # noqa: F811
    monkeypatch.setattr(session.Session, 'prochaine', lambda self: None if self.ouvertes else ('controle', sorted(self.W.Wiki(self.ici).prob)[0], ''))
    L = pret(tmp_path, agent=agent, seance={'tours': 1, 'sans_demander': geste})
    donner(L, 'part', 50)
    r = recu(tmp_path)
    assert r['raison'] == ('fini' if bon else 'panne') and (bon or geste[0] in str(r['pannes'])) and 'mon idée' not in json.dumps(r, ensure_ascii=False) and morts(tmp_path), r


def test_un_geste_coupe_par_notre_arret_n_est_pas_une_faute():
    c = conduite.Claude.__new__(conduite.Claude)
    c.demandes, c.gestes, c.prie, c.dire = set(), {'a': 'Bash'}, False, lambda o: None
    m = {'content': [{'type': 'tool_result', 'tool_use_id': 'a', 'is_error': True, 'content': [{'type': 'text', 'text': '[Request interrupted by user for tool use]'}]}]}
    assert c._sans_demander(m) == 'Bash'
    c.interrompre()
    assert c._sans_demander(m) is None
    m['content'][0]['is_error'] = False
    assert c._sans_demander(m) == 'Bash'


@pytest.mark.parametrize('ancien', [False, True])
def test_codex_part_sans_les_serveurs_de_la_personne(tmp_path, depot, ancien):  # noqa: F811
    """Chacun est éteint par son nom, pour cette session seulement. Une version qui ne sait pas dire ses réglages part quand même : la garde d'au-dessus reste."""
    L = pret(tmp_path, agent='codex', serveurs=['courrier', 'mes_notes'], seance={'tours': 1, 'sans_reglages': ancien})
    donner(L, 'part', 1)
    ouvert, _ = json.loads((tmp_path / 'faux' / 'demandes.txt').read_text(encoding='utf-8').splitlines()[0])
    assert ouvert['method'] == 'thread/start' and ouvert['params']['config'] == dict({} if ancien else {'mcp_servers.courrier.enabled': False, 'mcp_servers.mes_notes.enabled': False}, **{'apps._default.enabled': False})


# ================================================================ une tâche arrêtée reste à faire
def seule(monkeypatch):
    """Une seule tâche, toujours la même si elle reste à faire."""
    vrai = session.Session.prochaine
    monkeypatch.setattr(session.Session, 'prochaine', lambda self: None if self.ouvertes else vrai(self))


@pytest.mark.parametrize('agent, role, geste, faite', [('claude', {'tours': 400, 'pause': 0.05}, 'arreter', False), ('claude', {'tours': 3, 'plante': True}, None, False), ('claude', {'tours': 1, 'panne': 'usine en feu'}, None, False),
                                                       ('claude', {'tours': 1}, None, True), ('claude', {'tours': 5000, 'pause': 0.02}, 'temps', True), ('claude', {'tours': 1, 'depose': 1}, None, True)],
                         ids=['arrêtée', 'plantée', 'en panne', 'rendue', 'au bout de son temps', 'déposée'])
def test_seule_une_tache_menee_au_bout_ne_revient_pas(tmp_path, depot, monkeypatch, agent, role, geste, faite):  # noqa: F811
    seule(monkeypatch)
    if geste == 'temps':
        monkeypatch.setitem(session.MINUTES, 'controle', 0.02)
    L = pret(tmp_path, agent=agent, seance=role)
    donner(L, 'part', 50, attendre=None if geste == 'arreter' else 60)
    if geste == 'arreter':
        assert attendre_que(lambda: (L.etat['session'].get('jetons') or 0) > 0)
        L.agir('arreter', {})
        L.fil.join(30)
    r = recu(tmp_path)
    assert r['taches'] == 1 and len(r['faites']) == faite and set(r['faites']) <= L.deja and morts(tmp_path), r


def test_priee_de_conclure_sans_rien_deposer_elle_reste_a_faire(tmp_path, depot, monkeypatch):  # noqa: F811
    """À 85 % du don, l'agent est prié de rendre sa place : il n'a pas fini, il a obéi."""
    seule(monkeypatch)
    L = pret(tmp_path, limites=[], seance={'tours': 96, 'pause': 0.06})
    donner(L, 'jetons', 100 * 800)                             # 96 tours sur 100 : au-delà de 85 %, sous 100 %
    r = recu(tmp_path)
    assert (r['taches'], r['faites'], r['raison']) == (1, [], 'fini'), r


def test_un_sujet_choisi_se_retente(tmp_path, depot):  # noqa: F811
    poids = dict.fromkeys(conduite.JETONS, 1)
    s = session.Session(str(depot), str(tmp_path), {'cle': 'claude'}, session.Don('jetons', 1e9, poids), 'resoudre', [PRIVEE], lambda **k: None, {'dollars_par_million': 1}, deja={PRIVEE, SIENNE})
    s.W = type('W', (), {'SANS_ACCENT': {}, 'CREES': (), 'taches': staticmethod(lambda w: {'tentative': [(PRIVEE, PRIVEE, None), (SIENNE, SIENNE, None), (CONFIEE, CONFIEE, None)]})})
    assert [x[1] for x in s.libres(None, 'tentative')] == [PRIVEE, CONFIEE]
    s.ouvertes.append(PRIVEE)
    assert [x[1] for x in s.libres(None, 'tentative')] == [CONFIEE]


# ================================================================ une question écrite pendant la session est à la personne
def test_une_question_ecrite_pendant_la_session_reste_fermee(ici, brouillon):  # noqa: F811
    neuve = os.path.join(ici, 'brouillon', 'sujets', 'prob-2222222222.md')
    lit = lambda: bool(droits.juger('cat brouillon/sujets/prob-2222222222.md', 'controle', B, ici, brouillon))
    with open(neuve, 'w') as f:
        f.write('écrite pendant')
    assert not lit()
    with open(os.path.join(ici, *B.split('/')) + '.sujets', 'a') as f:
        f.write('prob-2222222222\n')
    assert lit()


# ================================================================ les petits points
def test_une_option_de_powershell_n_est_pas_a_rg(ici):  # noqa: F811
    """« rg » lit « -encoding brouillon » comme « cherche ncoding », puis « brouillon » comme un dossier de plus : ses noms de fichiers sortaient."""
    for c in ('rg --files -encoding brouillon consignes', 'rg -encoding brouillon IDEE consignes', 'rg -path consignes x', 'cat -encoding utf8 consignes/a.md'):
        assert not juge(c, ici) and (c.startswith('cat') or not juge(POSH + cite(c), ici)), c
    for c in ('rg -n -i idee consignes', 'rg --files consignes', 'Get-Content -Encoding utf8 consignes/a.md', 'cat -n consignes/a.md'):
        assert juge(c, ici), c
    assert juge(POSH + cite('cat -Encoding utf8 consignes/a.md'), ici) and juge(POSH + cite('Select-String -Pattern x -Path consignes/a.md -Encoding utf8'), ici)


@pytest.mark.parametrize('rates, arrete', [(1, False), (2, False), (3, True)])
def test_une_lecture_ratee_n_arrete_pas_la_session(rates, arrete, monkeypatch):
    monkeypatch.setattr(session, 'PAUSE', 0.01)
    s = session.Session.__new__(session.Session)
    s.raison, s.halte, s.don, lus = None, threading.Event(), session.Don('part', 5, dict.fromkeys(conduite.JETONS, 1), 'semaine', 40), []

    def relire():
        lus.append(1)
        if len(lus) == 1:
            raise OSError('réseau')
        return {'semaine': 42} if len(lus) > rates else {}
    s.relire = relire
    s._redemander(threading.Event())
    assert (s.raison == 'illisible') == arrete and (arrete or s.don.points() == 2) and len(lus) == min(3, rates + 1)


ICI = ['http://127.0.0.1:%d/', 'https://127.0.0.1/', 'http://localhost:%d/api/etat', 'http://[::1]:%d/', 'http://0.0.0.0:%d/', 'http://2130706433/', 'http://127.1/', 'http://0x7f.0.0.0x1/', 'http://127.0.0.1./', 'http://192.168.1.1/',
       'http://[::ffff:127.0.0.1]/', 'http://127.0.0.\u2460/', 'http://127\u30020\u30020\u30021/', 'http://127%%2e0%%2e0%%2e1/', 'http://box.local/', 'http://a.localhost/', 'http://nas.home/', 'http://nas/', 'http://NAS.Local/', 'http://box.LOCALHOſT/', 'http://a.loca%%6c/',
       'http://127.0.0.1\\@exemple.org/', 'http://127.0.0.1:%d\\.exemple.org/', 'http://moi:mot@exemple.org/', 'http://exemple.org@127.0.0.1/', 'http://exemple.org /', '127.0.0.1', 'box.local']


@pytest.mark.parametrize('ou', ICI)
def test_un_agent_ne_parle_pas_a_cet_ordinateur(ou, ici):  # noqa: F811
    """Ni au lanceur, dont les boutons sont à la personne, ni à un modèle local, ni à la box : par ses outils ou par les nôtres, l'adresse est refusée."""
    ou = ou.replace('%d', '8123').replace('%%', '%')
    assert droits.adresse(ou) is None and reponse(ici, 'WebFetch', {'url': ou}) is None
    for c in ('site "%s"', 'fermer "%s" --raison 403'):
        assert not juge('python ../cosmos/nouveaute.py ' + c % ou, ici)


@pytest.mark.parametrize('bon', ['https://exemple.org/a', 'http://exemple.org:8080/a', 'exemple.org', 'https://EXEMPLE.org./a', 'https://münchen.exemple.de/', 'https://www.exemple.co.uk/a?b=c', 'https://a-b.exemple.info/', 'https://xn--e1afmkfd.xn--p1ai/', 'https://doi.org/10.1000/a@b', 'https://un.home.exemple.org/'])
def test_un_site_du_web_reste_ouvert(bon):
    assert droits.adresse(bon) == bon


@pytest.mark.parametrize('commande', ['python ../cosmos/lanceur/lanceur.py', 'python -E -s -B ../cosmos/lanceur/lanceur.py --sans-fenetre', '../Cosmos.cmd', 'cmd /c ../Cosmos.cmd', 'start ../Cosmos.cmd', 'sh ../cosmos.sh', '../cosmos.sh', "bash -lc 'sh ../cosmos.sh'",
                                      'powershell -File ../cosmos/lanceur/demarrer.ps1', 'curl http://127.0.0.1:8123/', 'cat ../donnees/lanceur/ouvert.json'])
def test_un_agent_n_ouvre_pas_le_lanceur(commande, ici):  # noqa: F811
    """Le lanceur oublie au départ qu'un agent l'appelle (COSMOS_BAC) : c'est la personne qui l'ouvre. Un agent qui l'ouvrirait rouvrirait des sites à sa place."""
    assert not juge(commande, ici)


def test_l_arret_n_attend_pas_la_lecture_suivante(monkeypatch):
    s = session.Session.__new__(session.Session)
    s.raison, s.halte, s.don, s.relire = None, threading.Event(), session.Don('part', 5, dict.fromkeys(conduite.JETONS, 1), 'semaine', 40), lambda: {}
    threading.Timer(0.3, s.arreter).start()
    t = time.time()
    assert s._relu(s.halte) is False and time.time() - t < 5 and s.raison == 'personne'


def test_le_recu_s_ecrit_meme_apres_une_faute_a_nous(tmp_path, depot, monkeypatch):  # noqa: F811
    """Des jetons ont été donnés : le total et le reçu les disent. L'écran montre la panne, sans chemin de la machine, et l'agent ne continue pas seul."""
    vrai, suivre, tenus = session.Session.compte, conduite.Conducteur.suivre, []
    monkeypatch.setattr(conduite.Conducteur, 'suivre', lambda self: tenus.append(suivre(self)) or tenus[-1])      # tenu : Python ne le ferme pas à notre place

    def tombe(self):
        if self.don.jetons() > 2000:
            raise KeyError('E:/chez/moi/secret.txt')
        return vrai(self)
    L = pret(tmp_path, seance={'tours': 5000, 'pause': 0.02})
    monkeypatch.setattr(session.Session, 'compte', tombe)
    s, r = donner(L, 'part', 50), recu(tmp_path)
    assert (r['raison'], r['taches'], r['faites']) == ('erreur', 1, []) and r['jetons'] > 2000 and L.etat['don']['jetons'] == r['jetons']
    assert s['phase'] == 'finie' and s['raison'] == 'erreur' and 'KeyError' in s['panne'] and 'chez' not in s['panne'] and morts(tmp_path)


def test_le_lanceur_part_sans_les_paquets_ranges_a_cote():
    """« -E » écarte les variables, « -s » les paquets qu'un autre logiciel a posés dans le dossier de la personne."""
    lire = lambda x: open(os.path.join(la.DEPOT, *x.split('/')), encoding='utf-8-sig').read()
    assert 'pythonw.exe" -E -s -B "' in lire('Cosmos.cmd') and lire('cosmos.sh').count('-E -s -') == 2
    assert "@('-E', '-s', '-B', $lanceur)" in lire('cosmos/lanceur/demarrer.ps1') and '"-E -s -B $lanceur"' in lire('cosmos/lanceur/demarrer.ps1')


def test_un_programme_qu_on_ne_saurait_pas_arreter_ne_fait_rien(tmp_path, monkeypatch):
    if sys.platform == 'win32':
        vrai = agents._lier

        def rate(p, avec_nous):
            r = vrai(p, avec_nous)
            r.tient = False
            return r
        monkeypatch.setattr(agents, '_lier', rate)
        monkeypatch.setattr(agents, '_reveiller', lambda p: pytest.fail('réveillé sans lien'))
    else:
        monkeypatch.setattr(agents._Groupe, 'tient', False)
    with pytest.raises(OSError, match='lien'):
        agents.ouvrir([sys.executable, '-c', 'pass'], str(tmp_path), avec_nous=True)


@pytest.mark.parametrize('dit, reste', [(None, False), ({'raison': 'dit 403', 'fin': None}, None), ({'raison': 'dit 403', 'fin': 3600.0}, 3600)], ids=str)
def test_un_site_ferme_par_une_autre_ligne_ne_passe_pas_pour_rouvert(tmp_path, depot, dit, reste):  # noqa: F811
    """Un sous-domaine que l'outil a fermé, ou la liste de la récolte : « rouvrir » n'y touche pas. L'outil, s'il sait le dire, a le dernier mot, même contre « remplace »."""
    t = int(time.time())
    if reste:
        dit = dict(dit, fin=t + dit['fin'])
    os.makedirs(depot / 'cosmos')
    (depot / 'cosmos' / 'nouveaute.py').write_text(NOUVEAUTE % {'abime': str(tmp_path / 'abime'), 'fin': {}} + 'def rouvrir(site): return {"raison": L.pop(site), "remplace": {"fin": 5} if %r else {"fin": None}}\ndef encore_ferme(site): return %r\n' % (bool(dit), dit), encoding='utf-8')
    L = pret(tmp_path)
    L.regarder_sites()
    L.rouvrir('arxiv.org')
    assert L.etat['sites']['reste'] == (None if reste is False else {'site': 'arxiv.org', 'fin': reste and t + reste})


def test_un_texte_retourne_ne_trompe_pas_l_ecran(tmp_path):
    """« \u202e » fait lire la suite à l'envers : une raison, un titre ou un nom de fichier montrerait autre chose que ce qu'il dit. Rien d'autre ne change, et ce qui part vient de la mémoire, pas de l'écran."""
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.poser('sites', liste=[{'site': 'a.org', 'raison': 'x\u202egro.b\u2066 é 日本 \U0001f600'}])
    vu = json.loads(L.attendre(0).decode('utf-8'))['sites']['liste'][0]['raison']
    assert vu == 'x\ufffdgro.b\ufffd é 日本 \U0001f600' and '\u202e' in L.etat['sites']['liste'][0]['raison']


# ================================================================ le premier démarrage chez quelqu'un d'autre
@pytest.mark.skipif(os.name != 'posix', reason='droits Unix')
def test_le_dossier_prive_l_est_des_sa_creation(tmp_path, monkeypatch):
    """Sans attendre principal() : entre les deux, un autre compte de la machine pouvait y entrer."""
    vus, vrai = [], os.makedirs
    monkeypatch.setattr(os, 'makedirs', lambda d, *a, **k: (vrai(d, *a, **k), vus.append((str(d), os.stat(d).st_mode & 0o077))))
    masque = os.umask(0o022)                                   # le plus courant ; un masque plus fermé cacherait un dossier créé ouvert
    try:
        L = la.Lanceur(str(tmp_path / 'donnees'))
    finally:
        os.umask(masque)
    assert [m for d, m in vus if d == L.a_moi][0] == 0 and os.stat(L.a_moi).st_mode & 0o077 == 0      # celui d'au-dessus est créé avant lui, ouvert : le lanceur n'y range que l'édition, publique


def test_un_agent_installe_pendant_que_le_lanceur_est_ouvert(tmp_path, monkeypatch):
    """« chercher encore » le trouve : le chemin de Windows est relu, et les dossiers des installeurs officiels sont regardés. Ce qui était trouvé avant reste le premier."""
    import agents
    neuf, vieux = tmp_path / 'maison' / '.local' / 'bin', tmp_path / 'vieux'
    neuf.mkdir(parents=True)
    vieux.mkdir()
    monkeypatch.setenv('USERPROFILE' if sys.platform == 'win32' else 'HOME', str(tmp_path / 'maison'))
    monkeypatch.setenv('APPDATA', str(tmp_path / 'rien'))
    monkeypatch.setenv('PATH', str(vieux))
    agents.completer()
    assert os.environ['PATH'] == str(vieux)                    # un essai, COSMOS_LOCAUX posée : rien de cette machine
    if sys.platform == 'win32':
        import winreg
        monkeypatch.setattr(winreg, 'QueryValueEx', lambda k, nom: ('%USERPROFILE%\\ailleurs;relatif;' + str(vieux).upper() + '\\', 2))
        (tmp_path / 'maison' / 'ailleurs').mkdir()
    monkeypatch.delenv('COSMOS_LOCAUX')
    agents.completer()
    agents.completer()
    vu = os.environ['PATH'].split(os.pathsep)
    assert vu[0] == str(vieux) and vu.count(str(neuf)) == 1 and len(vu) == len(set(map(os.path.normcase, vu))) and 'relatif' not in vu
    if sys.platform == 'win32':
        assert vu == [str(vieux), str(tmp_path / 'maison' / 'ailleurs'), str(neuf)]


def test_la_fenetre_rouverte_est_celle_qu_on_surveille(tmp_path, monkeypatch):
    """Fermée puis rouverte sur un ordinateur lent : le lanceur gardait l'ancienne, déjà finie, et s'éteignait avant que la neuve demande la page."""
    L, finis = la.Lanceur(str(tmp_path / 'donnees')), []

    class Faux:
        def __init__(self, *a, **k):
            self.n = len(finis)
            finis.append(None)

        def poll(self):
            return finis[self.n]
    monkeypatch.setattr(la, 'navigateur', lambda: 'navigateur')
    monkeypatch.setattr(la.subprocess, 'Popen', Faux)
    s = la.Serveur(L)
    try:
        s.ouvrir()
        premier = s.programme
        s.ouvrir()
        assert s.programme is premier                          # il tourne encore : le second n'a fait que lui passer l'adresse
        finis[0] = 0
        s.ouvrir()
        assert s.programme.n == 2
    finally:
        s.server_close()


@pytest.mark.parametrize('texte, code', [
    ('dépôt injoignable (SSLCertVerificationError : [SSL: CERTIFICATE_VERIFY_FAILED] certificate has expired) : aucune réponse, réessayer', 'certificat'),
    ('dépôt injoignable (OSError : Tunnel connection failed: 407 Proxy Authentication Required) : aucune réponse, réessayer', 'relais'),
    ('dépôt injoignable (OSError : Tunnel connection failed: 502 Bad Gateway) : aucune réponse, réessayer', 'reseau'),
    ('dépôt injoignable (SSLEOFError : EOF occurred) : aucune réponse, réessayer', 'reseau')])
def test_une_panne_de_reseau_dit_laquelle(texte, code):
    """Une horloge fausse ou un réseau qui demande un mot de passe ne se réparent pas en vérifiant sa connexion."""
    assert la.edition.refus(SystemExit(json.dumps({'erreur': texte}))).code == code and code in la.PASSAGER


@pytest.mark.skipif(sys.platform != 'win32', reason='seulement sous Windows')
def test_un_fichier_tenu_n_est_pas_un_dossier_interdit(tmp_path):
    (tmp_path / 'a').write_text('x')
    with pytest.raises(PermissionError) as e, open(tmp_path / 'a'):
        os.replace(tmp_path / 'a', tmp_path / 'b')
    assert e.value.winerror == 32 and la.edition.refus(e.value).code == 'tenu' and la.edition.refus(PermissionError(13, 'non')).code == 'droits'

# -*- coding: utf-8 -*-
"""LANCER : la session d'un agent. Le don est tenu, l'argent n'est jamais pris par surprise, l'agent s'arrête avec le lanceur, rien d'un texte du wiki n'entre dans une commande.

Tous les agents sont faux (cosmos/lanceur/essais/faux.py) : ni compte, ni réseau, ni jeton. Le wiki est une copie."""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types

import pytest

import test_lanceur as base
from test_lanceur import la, sans_agent  # noqa: F401
import conduite
import droits
import envoi
import session

FAUX = os.path.join(os.path.dirname(la.__file__), 'essais', 'faux.py')
GIT = shutil.which('git')
LIMITES = [['session', 12, None], ['weekly_all', 41, None]]
PAR_TOUR = 100 + 50 + 400 + 250                                # jetons comptés d'un tour du faux agent


@pytest.fixture
def depot(tmp_path, monkeypatch):
    d = tmp_path / 'depot'
    base.faux.petit_depot(str(d))
    monkeypatch.setattr(la, 'DEPOT', str(d))
    monkeypatch.setattr(session, 'REPONDRE', 1.0)
    return d


def poser(tmp_path, **roles):
    f = tmp_path / 'faux'
    subprocess.run([sys.executable, '-B', FAUX, 'poser', str(f), json.dumps(roles)], check=True)
    return f


def pret(tmp_path, agent='claude', autre=None, averti=('claude', 'codex', 'autre:mien'), payer='abonnement', **role):
    """Un lanceur dont l'agent est choisi et lu."""
    if autre is not None:
        os.makedirs(tmp_path / 'donnees' / 'lanceur' / 'agents')
        (tmp_path / 'donnees' / 'lanceur' / 'agents' / 'mien.json').write_text(json.dumps(autre), encoding='utf-8')
    poser(tmp_path, **{agent: dict({'limites': LIMITES} if agent == 'claude' else {'semaine': [41, None], 'cinq_heures': [5, None]} if agent == 'codex' else {}, **role)})
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.reglages = L.etat['reglages'] = dict(L.reglages, averti=list(averti), payer=payer, agent='autre:mien' if autre is not None else None, puissance={'mode': 'un'})      # un agent à la fois, quelle que soit la place libre sur la machine de l'essai ; à plusieurs : test_lanceur_plusieurs.py
    L.regarder_agents()
    return L


def oui(L, genre, valeur, **k):
    """L'accord que la page envoie : pour cet agent, cette façon de payer, cette somme."""
    return dict({'agent': L.etat['agent']['cle'], 'argent': L.etat['agent']['argent'], 'genre': genre, 'valeur': valeur}, **k)


def donner(L, genre, valeur, travail='chercher', sujets=(), accord='comme il faut', attendre=60, **plus):
    if accord == 'comme il faut':
        accord = oui(L, genre, valeur) if L.etat['agent']['argent'] != 'non' else None
    L.partir({'travail': travail, 'sujets': list(sujets), 'don': {'genre': genre, 'valeur': valeur}, 'accord': accord, **plus})
    if attendre:
        L.fil.join(attendre)
        assert not L.fil.is_alive(), L.etat['session']
    return L.etat['session']


def recu(tmp_path):
    return json.loads((tmp_path / 'donnees' / 'lanceur' / 'recus.jsonl').read_text(encoding='utf-8').splitlines()[-1])


def appels(tmp_path, quoi='--input-format'):
    return [a for a in map(json.loads, (tmp_path / 'faux' / 'appels.txt').read_text(encoding='utf-8').splitlines()) if quoi in a]


def entendu(tmp_path):
    return (tmp_path / 'faux' / 'entendu.txt').read_text(encoding='utf-8')


def prises(depot):
    return [f for r in ('wiki', 'atelier') for _, _, l in os.walk(depot / r) for f in l if f.startswith('prise-')]


def vit(pid):
    """Sous Linux. Un programme fini que personne n'a encore ramassé garde son numéro : il ne compte pas."""
    try:
        with open('/proc/%d/stat' % pid) as f:
            return f.read().rsplit(')', 1)[1].split()[0] != 'Z'
    except OSError:
        return False


def morts(tmp_path):
    """Tous les agents ouverts sont arrêtés."""
    pids = [int(l.split()[0]) for l in (tmp_path / 'faux' / 'agents.txt').read_text().splitlines()]
    for fin in range(50):
        if sys.platform == 'win32':
            t = subprocess.run([os.path.join(os.environ['SystemRoot'], 'System32', 'tasklist.exe'), '/FO', 'CSV', '/NH'], capture_output=True, text=True, errors='replace').stdout
            vivants = [p for p in pids if '"%d"' % p in t]
        else:
            vivants = [p for p in pids if vit(p)]
        if not vivants:
            return True
        time.sleep(0.1)
    return False


# ================================================================ une tâche, du départ au reçu
def test_une_tache_menee_a_bien(tmp_path, depot):
    L = pret(tmp_path, seance={'depose': 1})
    s = donner(L, 'part', 5, attendre=None)
    fin = time.time() + 60
    while len(L.etat['session'].get('deposes') or []) < 2 and L.fil.is_alive() and time.time() < fin:
        time.sleep(0.05)
    L.agir('arreter', {})
    L.fil.join(30)
    s, r = L.etat['session'], recu(tmp_path)
    assert s['phase'] == 'finie' and s['raison'] == 'personne' and r['taches'] >= 2
    assert [d['genre'] for d in r['deposes'][:2]] == ['prob', 'prob'] and r['deposes'][0]['titre'] == 'Une page d\'essai'
    assert r['couts'][0][2] is True and r['couts'][0][1] == 3 * PAR_TOUR                    # le compte exact de l'outil
    assert not prises(depot) and morts(tmp_path)
    assert L.etat['don']['sessions'] == 1 and L.etat['don']['jetons'] == r['jetons'] and set(r['faites']) <= L.deja


def test_l_ordre_n_est_jamais_dans_la_commande(tmp_path, depot):
    L = pret(tmp_path, seance={'tours': 2, 'prend': True})
    s = donner(L, 'part', 5, attendre=None)
    time.sleep(3)
    L.session and L.session.arreter()
    L.fil.join(30)
    for a in appels(tmp_path):
        assert a[1] == str(depot / 'wiki') and all(len(x) < 400 for x in a) and not re.search('bypass|dangerously|consigne|essaim|Agent|Task|dontAsk|acceptEdits', ' '.join(a))
        dit = lambda x: a[a.index(x) + 1]
        assert {'--restricted', '--safe-mode', '--strict-mcp-config', '--no-session-persistence'} <= set(a) and dit('--permission-mode') == 'default' and dit('--permission-prompt-tool') == 'stdio'
        assert [a[i + 1] for i, x in enumerate(a) if x == '--add-dir'] == ['../atelier'] and a[a.index('--add-dir') + 2] == '--tools'       # rien d'autre du dépôt
        assert set(dit('--tools').split(',')) <= {'Bash', 'Read', 'Write', 'Edit', 'Glob', 'Grep', 'WebSearch', 'WebFetch'} and set(a[a.index('--allowedTools') + 1:]) <= {'WebSearch', 'WebFetch'}
    assert s is not None and not prises(depot)


@pytest.mark.parametrize('vise', ['prob-0123456789; calc', 'prob-xyz', '../x', '--commande', '', 'prob-0123456789\n'])
def test_un_identifiant_hostile_n_ouvre_rien(tmp_path, depot, vise):
    L = pret(tmp_path)
    s = session.Session(str(depot), str(tmp_path / 'donnees' / 'lanceur'), L.choisi, session.Don('jetons', 1e6, L.etat['equivalences']['compter']), 'chercher', [], lambda **k: None, L.etat['equivalences'])
    with pytest.raises(ValueError):
        s.une_tache('controle', vise, '')
    assert not appels(tmp_path)


# ================================================================ le don est tenu
def test_arret_aux_jetons(tmp_path, depot):
    L = pret(tmp_path, limites=[], seance={'tours': 5000, 'pause': 0.1})
    s, r = donner(L, 'jetons', 20 * PAR_TOUR), recu(tmp_path)
    assert s['raison'] == 'don' and r['taches'] == 1 and 20 * PAR_TOUR <= r['jetons'] <= 80 * PAR_TOUR, r
    assert 'Conclus maintenant' in entendu(tmp_path) and '"interrupt"' in entendu(tmp_path) and morts(tmp_path) and not prises(depot)


def test_arret_au_pourcentage(tmp_path, depot):
    L = pret(tmp_path, seance={'tours': 5000, 'pause': 0.05, 'monte': 0.25})
    s, r = donner(L, 'part', 3), recu(tmp_path)
    assert s['raison'] == 'don' and 3 <= r['points'] <= 5 and s['points'] == r['points'] and morts(tmp_path)


def test_pas_plus_que_ce_qui_reste(tmp_path, depot):
    L = pret(tmp_path, limites=[['weekly_all', 98, None]], seance={'tours': 5000, 'pause': 0.05, 'monte': 0.25})
    donner(L, 'part', 50)
    r = recu(tmp_path)
    assert r['valeur'] == 2 and r['raison'] == 'don' and r['points'] <= 4


def test_une_semaine_pleine_ne_part_pas(tmp_path, depot):
    L = pret(tmp_path)
    poser(tmp_path, claude={'limites': [['weekly_all', 100, None]]})
    s = donner(L, 'part', 5)
    assert s['phase'] == 'refus' and s['code'] == 'plein' and not appels(tmp_path)


def test_l_agent_sourd_est_coupe(tmp_path, depot):
    L = pret(tmp_path, limites=[], seance={'tours': 100000, 'pause': 0.01, 'sourd': True})
    t = time.time()
    s, r = donner(L, 'jetons', 5 * PAR_TOUR), recu(tmp_path)
    assert s['raison'] == 'don' and r['jetons'] >= 5 * PAR_TOUR and morts(tmp_path) and time.time() - t < 30          # ce qu'il a consommé avant d'être coupé est compté


def test_l_agent_muet_s_arrete_a_la_demande(tmp_path, depot):
    L = pret(tmp_path, seance={'muet': 300})
    donner(L, 'part', 5, attendre=None)
    fin = time.time() + 30
    while not (tmp_path / 'faux' / 'agents.txt').exists() and time.time() < fin:
        time.sleep(0.05)
    L.agir('arreter', {})
    L.fil.join(20)
    assert L.etat['session']['raison'] == 'personne' and morts(tmp_path)


def test_arreter_pendant_la_preparation(tmp_path, depot, monkeypatch):
    """La personne change d'avis tout de suite, avant même que l'agent soit ouvert : il ne s'ouvre pas."""
    L = pret(tmp_path)
    lire = la.agents.limites
    monkeypatch.setattr(la.agents, 'limites', lambda *a: time.sleep(1) or lire(*a))
    donner(L, 'part', 5, attendre=None)
    L.agir('arreter', {})
    assert L.etat['session']['phase'] == 'arrete'
    L.fil.join(30)
    assert L.etat['session']['raison'] == 'personne' and not appels(tmp_path)


def test_les_cinq_heures_pleines_arretent(tmp_path, depot):
    L = pret(tmp_path, seance={'tours': 5000, 'cinq': 99, 'pause': 0.02})
    assert donner(L, 'part', 5)['raison'] == 'limite' and morts(tmp_path)


def test_le_temps_donne(tmp_path, depot):
    L = pret(tmp_path, agent='mien', autre={'nom': 'Le mien', 'lancer': ['mien'], 'ecoute': True}, ecoute=True, seance={'tours': 100000, 'pause': 0.05})
    assert (L.etat['agent']['nom'], L.etat['agent']['famille'], L.genre_du_don()) == ('Le mien', 'autre', 'minutes')
    s, r = donner(L, 'minutes', 0.05), recu(tmp_path)
    assert s['raison'] == 'don' and 3 <= r['secondes'] <= 10 and r['unite'] == 'secondes' and morts(tmp_path)


def test_sans_nouvelle_de_l_editeur_on_ne_donne_pas_a_l_aveugle(tmp_path, depot, monkeypatch):
    monkeypatch.setattr(conduite.Claude, '_suivre', lambda self: iter([{'jetons': dict.fromkeys(conduite.JETONS, 10)}, {'fin': None, 'dollars': 0.0}]))
    L = pret(tmp_path)
    lire = la.agents.limites
    vus = []
    monkeypatch.setattr(la.agents, 'limites', lambda *a: vus.append(1) or (lire(*a) if len(vus) == 1 else dict(lire(*a), fenetres=[])))
    s = donner(L, 'part', 5)
    assert s['raison'] == 'illisible' and recu(tmp_path)['taches'] == 1


# ================================================================ jamais d'argent par surprise
def test_les_credits_payants_arretent_sans_accord(tmp_path, depot):
    L = pret(tmp_path, seance={'tours': 5000, 'credit': True, 'pause': 0.02})
    s = donner(L, 'part', 5)
    assert s['raison'] == 'payant' and recu(tmp_path)['jetons'] < 60 * PAR_TOUR and morts(tmp_path)


def test_une_cle_oubliee_n_est_pas_donnee_a_l_agent(tmp_path, depot, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'une-cle')
    L = pret(tmp_path, seance={'tours': 2})
    assert L.etat['agent']['mode'] == 'abonnement' and L.etat['agent']['cle_presente'] is True
    assert L.genre_du_don() == 'jetons' and L.etat['agent']['argent'] == 'peut_etre'          # rien n'est lu quand une clé est là : on ne sait pas si des crédits payants sont ouverts
    donner(L, 'jetons', 1e6, attendre=None)
    time.sleep(2)
    L.agir('arreter', {})
    L.fil.join(30)
    assert {l.split()[1] for l in (tmp_path / 'faux' / 'agents.txt').read_text().splitlines()} == {'False'}
    ecrits = ''.join(open(os.path.join(d, f), encoding='utf-8', errors='replace').read() for d, _, l in os.walk(tmp_path / 'donnees') for f in l)
    assert 'une-cle' not in ecrits and 'une-cle' not in json.dumps(L.etat)


def test_l_outil_paie_avec_une_cle_malgre_tout(tmp_path, depot):
    L = pret(tmp_path, seance={'tours': 5000, 'cle': 'ANTHROPIC_API_KEY', 'pause': 0.02})
    assert donner(L, 'part', 5)['raison'] == 'payant' and morts(tmp_path)


def test_payer_avec_la_cle(tmp_path, depot, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'une-cle')
    L = pret(tmp_path, payer='cle', methode='api_key', seance={'tours': 5000, 'pause': 0.02, 'cle': 'ANTHROPIC_API_KEY'})
    assert L.genre_du_don() == 'dollars'
    for accord in (None, False, True, 'oui', 1, oui(L, 'dollars', 2), oui(L, 'dollars', 1, argent='peut_etre'), oui(L, 'dollars', 1, agent='codex'), oui(L, 'jetons', 1)):
        with pytest.raises(ValueError):
            donner(L, 'dollars', 1, accord=accord)
    assert not appels(tmp_path)
    s, r = donner(L, 'dollars', 0.05), recu(tmp_path)
    a = appels(tmp_path)[0]
    assert a[a.index('--max-budget-usd') + 1] == '0.05' and s['raison'] == 'don' and r['dollars'] > 0       # deux ceintures : la nôtre, et celle de l'outil


@pytest.mark.parametrize('faute', [{'averti': ['codex']}, {'genre': 'jetons'}, {'genre': 'dollars'}, {'valeur': 0}, {'valeur': -3}, {'valeur': 101}, {'valeur': True}, {'valeur': '5'}, {'valeur': float('nan')},
                                   {'valeur': None}, {'sujets': ['prob-0000000000']}, {'sujets': 'prob'}, {'sujets': [['a']]}, {'travail': 'autre'}, {'don': 3}], ids=range(15))
def test_une_demande_fausse_n_ouvre_rien(tmp_path, depot, faute):
    L = pret(tmp_path, averti=faute.get('averti', ['claude']))
    o = {'travail': faute.get('travail', 'chercher'), 'sujets': faute.get('sujets', []), 'don': faute.get('don', {'genre': faute.get('genre', 'part'), 'valeur': faute.get('valeur', 5)})}
    with pytest.raises((ValueError, TypeError, AttributeError)):
        L.partir(o)
    assert L.etat['session'] == {'phase': 'aucune'} and L.fil is None and not appels(tmp_path)


def test_un_agent_pas_connecte_ne_part_pas(tmp_path, depot):
    L = pret(tmp_path, connecte=False)
    with pytest.raises(ValueError):
        L.partir({'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}})


def test_une_seule_session_a_la_fois(tmp_path, depot):
    L = pret(tmp_path, seance={'tours': 5000, 'pause': 0.05})
    donner(L, 'part', 5, attendre=None)
    fil, fin = L.fil, time.time() + 30
    while not (tmp_path / 'faux' / 'agents.txt').exists() and time.time() < fin:
        time.sleep(0.05)
    donner(L, 'part', 5, attendre=None)
    assert L.fil is fil
    L.arreter()                                                # la fenêtre se ferme : l'agent s'arrête, le reçu s'écrit
    fil.join(20)
    assert not fil.is_alive() and recu(tmp_path)['raison'] == 'fermee' and morts(tmp_path)


# ================================================================ un agent qui tombe, ou qui change de forme
@pytest.mark.parametrize('seance', [{'plante': True}, {'panne': 'plus de place'}, {'forme': {'type': 'assistant', 'message': {'autre': 1}}}, {'forme': {'type': 'rate_limit_event'}}, {'forme': [1]}, {'forme': 'x'}], ids=range(6))
def test_l_agent_tombe(tmp_path, depot, seance):
    L = pret(tmp_path, seance=dict({'prend': True}, **seance))
    s = donner(L, 'part', 50)
    assert s['raison'] in ('panne', 'illisible') and recu(tmp_path)['taches'] <= 2 and not prises(depot) and morts(tmp_path)


def test_le_programme_a_disparu(tmp_path, depot):
    L = pret(tmp_path, agent='mien', autre={'lancer': ['un-programme-absent']})
    s = donner(L, 'minutes', 5)
    assert s['raison'] == 'panne' and str(tmp_path) not in json.dumps(L.etat, ensure_ascii=False).replace('\\\\', '\\')


def ouvrir_et_partir(tmp_path, depot):
    """Le vrai programme, dans le sien, un agent au travail."""
    poser(tmp_path, claude={'limites': LIMITES, 'seance': {'tours': 100000, 'pause': 0.05}})
    os.makedirs(tmp_path / 'donnees' / 'lanceur')
    (tmp_path / 'donnees' / 'lanceur' / 'reglages.json').write_text('{"averti": ["claude"]}')
    code = 'import sys; sys.path.insert(0, %r); import lanceur; lanceur.DEPOT = %r; lanceur.principal(sys.argv[1:])' % (os.path.dirname(la.__file__), str(depot))
    p = subprocess.Popen([sys.executable, '-B', '-c', code, '--sans-fenetre', '--donnees', str(tmp_path / 'donnees'), '--edition', str(tmp_path / 'aucune')], stdout=subprocess.PIPE, text=True, env=dict(os.environ, PATH=os.environ['PATH'] + (os.pathsep + os.environ['SystemRoot'] + r'\System32' if sys.platform == 'win32' else '')))
    adresse = p.stdout.readline().strip()
    port, billet = int(re.search(r':(\d+)/', adresse)[1]), adresse.split('billet=')[1]

    def demander(methode, chemin, corps=None, jeton=''):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
        c.request(methode, chemin, json.dumps(corps) if corps is not None else None, {'Content-Type': 'application/json', 'X-Cosmos-Jeton': jeton, 'Origin': 'http://127.0.0.1:%d' % port})
        r = c.getresponse()
        return json.loads(r.read() or b'{}')
    jeton = demander('POST', '/api/entrer', {'billet': billet})['jeton']
    fin = time.time() + 30
    while demander('GET', '/api/etat?vu=0', jeton=jeton)['limites']['phase'] != 'lu' and time.time() < fin:
        time.sleep(0.1)
    demander('POST', '/api/agir', {'action': 'partir', 'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}}, jeton)
    while not (tmp_path / 'faux' / 'agents.txt').exists() and time.time() < fin:
        time.sleep(0.1)
    return p


def test_le_lanceur_tue_emmene_l_agent(tmp_path, depot):
    p = ouvrir_et_partir(tmp_path, depot)
    p.kill()                                                   # comme le gestionnaire des tâches : aucune chance de ranger
    p.wait(10)
    assert morts(tmp_path)


# ================================================================ Codex, et l'agent de la personne
def test_codex_est_conduit_et_arrete(tmp_path, depot):
    L = pret(tmp_path, agent='codex', seance={'tours': 5000, 'pause': 0.05, 'monte': 0.25})
    s, r = donner(L, 'part', 3), recu(tmp_path)
    assert s['raison'] == 'don' and 3 <= r['points'] <= 5 and r['jetons'] > 0 and 'turn/interrupt' in entendu(tmp_path) and morts(tmp_path)


def test_mon_agent_tout_simple(tmp_path, depot):
    L = pret(tmp_path, agent='mien', autre={'lancer': ['mien']}, seance={'depose': 1, 'tours': 2})
    donner(L, 'minutes', 2, attendre=0)                        # arrêtée au premier dépôt, pas à une heure fixe : une machine occupée met plus de six secondes
    fin = time.time() + 90
    while not L.etat['session'].get('deposes') and L.fil.is_alive() and time.time() < fin:
        time.sleep(0.05)
    L.agir('arreter', {})
    L.fil.join(30)
    r = recu(tmp_path)
    assert r['deposes'] and r['jetons'] >= 2000 and r['pannes'] == []


def test_mon_agent_a_sa_facon_de_compter(tmp_path, depot):
    L = pret(tmp_path, agent='mien', autre={'lancer': ['mien'], 'lire': {'neuf': 'usage.entree', 'ecrit_par_l_agent': 'usage.sortie'}}, forme=True, seance={'tours': 3})
    s = donner(L, 'minutes', 0.15)
    r = recu(tmp_path)
    assert r['bruts']['neuf'] >= 3000 and r['bruts']['ecrit_par_l_agent'] * 10 == r['bruts']['neuf'] and s['phase'] == 'finie'


def test_une_tache_rendue_sans_depot_laisse_passer_la_suivante(tmp_path, depot, monkeypatch):
    """L'agent n'a rien pu dire d'une question et rend sa place : elle ne revient pas, et la suivante passe."""
    s = session.Session(str(depot), str(tmp_path), {'cle': 'claude'}, session.Don('jetons', 1e9, dict.fromkeys(session.conduite.JETONS, 1)), 'chercher', [], lambda **k: None, {'dollars_par_million': 1})
    libres = [v for m in ('contrôle', 'relecture', 'resserrement', 'démenti') for v, i, prise in s.W.taches(s.W.Wiki(s.ici))[m] if not prise]

    def rendre(metier, vise, titre):
        s.tour += 1
        s.ouvertes.append(vise)
        s.faites.append(vise)
    monkeypatch.setattr(s, 'une_tache', rendre)
    s.faire()
    assert len(libres) >= 5 and sorted(s.faites) == sorted(set(libres)) and s.raison == 'fini', (len(s.faites), len(libres))


class Fiche(dict):
    """Une page du wiki, réduite à ce que « voix » en lit ; comme dans une vraie, une ligne qui manque est vide."""
    def __init__(self, genre, **c):
        super().__init__(c)
        self.genre = genre

    def __missing__(self, ligne):
        return ''


@pytest.mark.parametrize('quand', ['cette session', 'une session d\'avant'])
def test_une_personne_n_a_qu_une_voix_par_sujet(tmp_path, depot, monkeypatch, quand):
    """Le dépôt refuse un second avis du même compte sur un sujet, et la vérification de son propre travail : le lanceur ne fait pas dépenser pour ça."""
    P = {n: 'prob-' + n * 10 for n in 'abcde'}
    c = lambda n, i, verdict: Fiche('controle', identifiant='controle-%d' % n, verdict=verdict, **{'problématique': P[i]})
    pages = {'controle': [c(1, 'a', 'rien trouvé'), c(2, 'd', 'déjà fait'), c(7, 'b', 'rien trouvé'), c(8, 'e', 'voisin')], 'tent': [Fiche('tent', identifiant='tent-1', **{'problématique': P['c']})],
             'rejeu': [Fiche('rejeu', identifiant='rejeu-1', **{'problématique': P['b'], 'fichier rejoué': 'controle-7'})]}
    nous = ['controle-1', 'controle-2', 'tent-1', 'rejeu-1']
    S = session.Session(str(depot), str(tmp_path), {'cle': 'claude'}, session.Don('jetons', 1000, {}), 'chercher', [], lambda **k: None, {}, deja=nous if 'avant' in quand else ())
    if 'avant' not in quand:
        S.deposes = [{'id': x} for x in nous]
    w = types.SimpleNamespace(pages={g: pages.get(g, []) for g in S.W.CREES})
    monkeypatch.setattr(S.W, 'taches', lambda w: {'contrôle': [(P[i], P[i], None) for i in 'abde'], 'démenti': [(P[i], P[i], None) for i in 'abe'],
                                                  'rejeu': [('controle-1', P['a'], None), ('controle-7', P['b'], None), ('controle-8', P['e'], None), ('tent-1', P['c'], None), ('tent-5', P['c'], None), ('tent-6', P['a'], None)]})
    assert [v[5] for _, v, _ in S.libres(w, 'controle')] == ['d', 'e'] and [v[5] for _, v, _ in S.libres(w, 'dementi')] == ['e']
    assert [v for _, v, _ in S.libres(w, 'rejeu')] == ['controle-8', 'tent-5', 'tent-6']


@pytest.mark.parametrize('fichier', ['[]', '{}', '{"lancer": "calc"}', '{"lancer": []}', '{"lancer": [3]}', '{', '[' * 100000], ids=range(7))
def test_un_mauvais_fichier_d_agent_est_ignore(tmp_path, depot, fichier):
    os.makedirs(tmp_path / 'donnees' / 'lanceur' / 'agents')
    for n in ('mien.json', 'mon agent.json', 'x.txt'):
        (tmp_path / 'donnees' / 'lanceur' / 'agents' / n).write_text(fichier)
    assert la.Lanceur(str(tmp_path / 'donnees')).adaptateurs() == []


def test_l_exemple_se_copie(tmp_path, depot):
    """Le lanceur pose un modèle à copier. Il ne le prend jamais pour un agent ; copié sous un autre nom, il en est un."""
    d = tmp_path / 'donnees' / 'lanceur' / 'agents'
    L = la.Lanceur(str(tmp_path / 'donnees'))
    assert L.adaptateurs() == [] and json.loads((d / 'exemple.json').read_text(encoding='utf-8')) == la.EXEMPLE
    shutil.copy(d / 'exemple.json', d / 'mien.json')
    L.reglages['agent'] = 'autre:mien'
    L.regarder_agents()
    assert (L.etat['agent']['nom'], L.etat['agent']['argent'], L.etat['agent']['mode']) == ('Mon agent', 'non', 'temps')


def test_la_notice_dit_vrai(tmp_path, depot):
    """BRANCHER.md est la seule description de l'interface : chaque champ, chaque mot et chaque exemple y sont ceux du programme."""
    t = open(os.path.join(os.path.dirname(la.__file__), 'BRANCHER.md'), encoding='utf-8').read()
    exemple = json.loads(re.search(r'(?s)## Le fichier.*?```json\n(.*?)```', t)[1])
    assert set(exemple) == {'nom', 'lancer', 'ecoute', 'payant', 'lire'} and set(exemple['lire']) <= {*conduite.JETONS, 'total'} and set(la.EXEMPLE) <= set(exemple)
    assert set(re.findall(r'`(\w+)`', re.search(r'- `fait` : (.*?) ; un autre mot', t)[1])) == conduite.DITS - {'travaille', 'ouvre'}
    source = open(conduite.__file__, encoding='utf-8').read()
    assert set(re.findall(r"'(\{\w+\})'", source)) == set(re.findall(r'`(\{\w+\})`', t))
    for x in re.findall(r'(?m)^\{".*\}$', re.search(r'(?s)## Ce que l.agent écrit.*?```json\n(.*?)```', t)[1]):
        assert set(json.loads(x)) <= {'fait', 'sur', 'jetons', 'fin'}
    r = subprocess.run([sys.executable, '-B', *re.search(r'`python (outils/wiki\.py essaim [^`]+)`', t)[1].split()], cwd=depot / 'wiki', capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    assert r.returncode == 0 and 'Tu es l\'agent' in r.stdout


# ================================================================ le compte
def test_le_compte_du_pourcentage():
    d = session.Don('part', 5, {'neuf': 1, 'relu': 0.05, 'mis_en_memoire': 2, 'ecrit_par_l_agent': 5}, 'semaine', 41.0)
    d.lire({'cinq_heures': 3})
    assert d.points() == 0 and not d.lu
    for p, n in ((41, 500), (42, 1000), (43, 3000), (42.5, 3100)):
        d.cours = dict(d.cours, neuf=n)
        d.lire({'semaine': p})
    assert d.points() == 2 and d.du_point() == 2000 and d.part() == 0.4 and 0.4 < d.avance() < 0.42
    d.lire({'semaine': 0})                                     # la semaine est repartie de zéro : ce qui était donné reste donné
    assert d.points() == 2
    d.lire({'semaine': 3})
    assert d.part() == 1


def test_l_etalonnage_vient_de_cette_machine(tmp_path):
    f = tmp_path / 'donnees' / 'lanceur' / 'recus.jsonl'
    os.makedirs(f.parent)
    r = {'agent': 'claude', 'offre': 'pro', 'fenetre': 'semaine', 'jetons': 1000, 'points': 1}
    f.write_text('\n'.join(json.dumps(x) for x in [dict(r, offre='max', jetons=9e9), r, r]))
    assert la.Lanceur(str(tmp_path / 'donnees')).etat['don']['calage'] == {}              # deux points : trop peu pour le dire
    f.write_text('\n'.join(json.dumps(x) for x in [dict(r, offre='max', jetons=9e9), r, r, dict(r, jetons=4000)]))
    L = la.Lanceur(str(tmp_path / 'donnees'))
    assert L.etat['don']['calage']['claude']['par_point'] == 2000
    assert L.par_point({'cle': 'claude', 'offre': 'max'}, 'semaine') == 10000 and L.par_point({'cle': 'claude', 'offre': 'inconnue'}, 'semaine') is None


# ================================================================ envoyer : la personne décide, un colis à la fois
@pytest.fixture
def clone(depot, monkeypatch):
    if not GIT:
        pytest.skip('git absent')
    d = os.path.dirname(os.path.dirname(GIT))
    monkeypatch.setenv('PATH', os.pathsep.join([os.environ['PATH'], os.path.dirname(GIT), os.path.join(d, 'bin'), os.path.join(d, 'usr', 'bin'), os.path.join(os.path.dirname(d), 'usr', 'bin')]))      # git et son « sh », rien d'autre
    for k, v in {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_AUTHOR_NAME': 'a', 'GIT_AUTHOR_EMAIL': 'a@exemple.org', 'GIT_COMMITTER_NAME': 'a', 'GIT_COMMITTER_EMAIL': 'a@exemple.org'}.items():
        monkeypatch.setenv(k, v)
    g = lambda *a, ou=depot: subprocess.run([GIT, *a], cwd=ou, check=True, capture_output=True)
    g('init', '-b', 'main')
    g('add', '-A')
    g('commit', '-m', 'depart')
    g('clone', '--bare', str(depot), str(depot.parent / 'loin.git'))
    g('remote', 'add', 'origin', str(depot.parent / 'loin.git'))
    g('fetch', 'origin')
    return depot


def outil(clone, *a):
    r = subprocess.run([sys.executable, '-B', 'outils/wiki.py', *a], cwd=clone / 'wiki', capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def brouillon(clone):
    d = clone / 'wiki' / 'brouillon'
    d.mkdir(exist_ok=True)
    return d


def controler(tmp_path, clone, page, agent, **plus):
    import test_wiki
    p = brouillon(clone) / 'champs.json'
    p.write_text(json.dumps(dict(test_wiki.PREMIER, agent=agent, **{'problématique': page}, **plus)), encoding='utf-8')
    (p.parent / 'court.json').write_text(json.dumps({'page': page, 'agent': agent}))
    outil(clone, 'controle', str(p), '--preuve', str(p.parent / 'court.json'))


def une_page(tmp_path, clone):
    import test_wiki
    p = brouillon(clone) / 'champs.json'
    p.write_text(json.dumps(test_wiki.PROB), encoding='utf-8')
    return re.search('prob-' + droits.SIGNES, outil(clone, 'nouvelle', str(p)))[0]


def test_deux_avis_du_meme_compte_restent_ici_et_on_dit_pourquoi(tmp_path, clone):
    page = une_page(tmp_path, clone)
    for agent in ('essai-c', 'essai-d'):
        controler(tmp_path, clone, page, agent)
    colis, restent = envoi.preparer(str(clone))
    assert colis == [] and [x['id'] for x in restent] == [page] and "n'a qu'une voix par sujet" in restent[0]['pourquoi']


def test_une_question_jugee_par_un_modele_local_attend_ici(tmp_path, clone):
    """L'écran d'envoi dit pourquoi elle reste ; un agent en ligne ne trouve rien : elle part, avec les deux avis."""
    page = une_page(tmp_path, clone)
    controler(tmp_path, clone, page, 'petit', **{'verdict': 'déjà fait', 'Trouvé': 'https://openalex.org/W123456 la traite.', 'Ce qui reste neuf': 'rien', 'lu par': session.LOCAL_LU})
    colis, restent = envoi.preparer(str(clone))
    assert colis == [] and [x['id'] for x in restent] == [page] and 'modèle local' in restent[0]['pourquoi'], restent
    controler(tmp_path, clone, page, 'grand')
    colis, restent = envoi.preparer(str(clone))
    assert restent == [] and len(colis) == 1 and page in colis[0]['titre'] and '- lu par : modèle local' in colis[0]['textes'][0]


def test_envoyer_un_colis(tmp_path, clone):
    import test_wiki
    page = une_page(tmp_path, clone)
    assert envoi.preparer(str(clone))[0] == [] and envoi.preparer(str(clone))[1][0]['id'] == page          # sans contrôle, elle reste ici, et on dit pourquoi
    controler(tmp_path, clone, page, 'essai-c')
    poser(tmp_path, gh={'compte': 'une-personne'})
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.regler('depot', 'une-personne/wiki')
    L.regarder_github()
    L.preparer_envoi()
    c = L.etat['envoi']['colis'][0]
    assert L.etat['envoi']['phase'] == 'pret' and page in c['titre'] and test_wiki.PROB['titre'] in c['textes'][0] and not appels(tmp_path, 'create')           # rien n'est parti
    L.envoyer('colis-0000')
    assert not appels(tmp_path, 'create')
    L.envoyer(c['nom'])
    assert L.etat['envoi']['colis'][0]['adresse'] == 'https://github.com/une-personne/wiki/issues/7' and len(appels(tmp_path, 'create')) == 1
    a = appels(tmp_path, 'create')[0]
    assert a[a.index('--repo') + 1] == 'une-personne/wiki' and re.fullmatch(r'Wiki : [\w ,é-]+', a[a.index('--title') + 1])
    L.envoyer(c['nom'])
    assert len(appels(tmp_path, 'create')) == 1                # un colis ne part pas deux fois


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows seul cherche un programme dans le dossier courant')
def test_un_git_pose_dans_le_wiki_ne_part_jamais(tmp_path, clone, monkeypatch):
    """wiki.py appelle « git » par son seul nom, depuis le wiki : quelqu'un a pu y poser un programme de ce nom."""
    for d in (clone, clone / 'wiki'):
        shutil.copy(os.path.join(os.environ['SystemRoot'], 'System32', 'whoami.exe'), d / 'git.exe')
    dit = [sys.executable, '-c', 'import subprocess; print(subprocess.run(["git", "--version"], capture_output=True, text=True).stdout)']
    assert 'git version' in subprocess.run(dit, cwd=clone / 'wiki', capture_output=True, text=True).stdout      # le lanceur a posé la règle pour tout ce qu'il ouvre
    assert envoi.preparer(str(clone)) == ([], [])
    monkeypatch.delenv('NoDefaultCurrentDirectoryInExePath')
    assert 'git version' not in subprocess.run(dit, cwd=clone / 'wiki', capture_output=True, text=True).stdout  # sans elle, c'est l'intrus qui part : l'essai prouve bien quelque chose


def test_pourquoi_rien_ne_part(tmp_path, depot, monkeypatch):
    """Trois pannes que l'outil du wiki dit d'une même phrase : une copie prise en ZIP, pas de git, pas de réseau. Dire « il manque git » à qui l'a, c'est l'envoyer chercher ailleurs."""
    L = la.Lanceur(str(tmp_path / 'donnees'))
    vu = lambda: (L.preparer_envoi(), L.etat['envoi']['phase'], L.etat['envoi']['code'])[1:]
    assert vu() == ('refus', 'zip')
    (depot / '.git').mkdir()
    assert vu() == ('refus', 'sans_git')
    if GIT:
        monkeypatch.setenv('PATH', os.path.dirname(GIT))
        shutil.rmtree(depot / '.git')
        for a in (['init', '-q'], ['remote', 'add', 'origin', str(tmp_path / 'parti.git')]):
            subprocess.run([GIT, *a], cwd=depot, check=True, capture_output=True)
        assert vu() == ('refus', 'reseau')

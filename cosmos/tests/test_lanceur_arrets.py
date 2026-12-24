# -*- coding: utf-8 -*-
"""L'arrêt est une promesse : au don, au bouton ou à la fermeture, l'agent s'arrête, et avec lui tout ce qu'il a ouvert. Même s'il se tait, s'il ment sur ses comptes, ou s'il est déjà parti."""
import json
import os
import re
import subprocess
import sys
import threading
import time

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_session import PAR_TOUR, appels, depot, donner, morts, pret, recu  # noqa: F401
import agents
import conduite
import session

TEMOIN = r'''import os, signal, subprocess, sys, time
quoi, journal = sys.argv[1:3]
def note(x):
    with open(journal, 'a') as f: f.write('%s %d\n' % (x, os.getpid()))
if quoi.startswith('enfant'):
    if quoi == 'enfant_sourd': signal.signal(signal.SIGTERM, signal.SIG_IGN)
    note('enfant'); time.sleep(100); sys.exit()
note('agent')
muet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
enfant = lambda q='enfant', **k: subprocess.Popen([sys.executable, '-B', sys.argv[0], q, journal], stdin=subprocess.DEVNULL, **k)
def attendre():
    while 'enfant' not in open(journal).read(): time.sleep(0.02)
if quoi == 'laisse_sortie': enfant(); attendre()
if quoi == 'laisse_muet': enfant(**muet); attendre()
if quoi == 'laisse_sourd': enfant('enfant_sourd', **muet); attendre()
if quoi == 'garde_enfant': enfant(**muet); time.sleep(100)
if quoi == 'garde_a_part': enfant(start_new_session=True, **muet); time.sleep(100)
if quoi == 'ne_lit_pas': time.sleep(100)
if quoi == 'sans_fin':
    for _ in range(40): sys.stdout.write('x' * (1 << 18))
    sys.stdout.flush(); time.sleep(100)
if quoi == 'bavard':
    for _ in range(300): print('{"fait": "cherche", "sur": "%s"}' % ('x' * 9000), flush=True)
'''


@pytest.fixture
def temoin(tmp_path):
    """Un agent de la personne, qui se comporte mal. rend (programme, journal des numéros)."""
    (tmp_path / 'temoin.py').write_text(TEMOIN, encoding='utf-8')
    return str(tmp_path / 'temoin.py'), tmp_path / 'numeros.txt'


def etat_du_programme(p):
    """La lettre d'état que Linux donne au programme p (« Z » : fini, pas encore relevé), ou '' s'il n'est plus là. Il peut finir entre l'ouverture et la lecture de sa fiche : c'est « plus là »."""
    try:
        with open('/proc/%s/stat' % p, encoding='utf-8', errors='replace') as f:
            return f.read().rpartition(')')[2].split()[0]       # après le nom, qui peut porter des espaces
    except (OSError, IndexError):
        return ''


def vivants(journal, tours=40):
    """Les programmes du témoin encore en marche, une fois laissé le temps de s'éteindre."""
    pids = [l.split()[1] for l in journal.read_text().splitlines()]
    for _ in range(tours):
        if sys.platform == 'win32':
            t = subprocess.run([agents.du_systeme('tasklist.exe'), '/FO', 'CSV', '/NH'], capture_output=True, text=True, errors='replace').stdout
            r = [p for p in pids if re.search(r'^"python[^"]*","%s"' % p, t, re.M | re.I)]      # le nom aussi : Windows redonne vite un numéro à un autre programme
        else:
            r = [p for p in pids if etat_du_programme(p) not in ('', 'Z')]
        if not r:
            break
        time.sleep(0.1)
    return r


def test_un_programme_vivant_se_voit(tmp_path):
    """Le contrôle de tous les essais d'ici : aveugle, il dirait bon à tout."""
    j = tmp_path / 'numeros.txt'
    j.write_text('moi %d\n' % os.getpid())
    assert vivants(j, 1) == [str(os.getpid())]


def mien(tmp_path, temoin, quoi, **k):
    f, j = temoin
    return pret(tmp_path, agent='mien', autre=dict({'nom': 'Le mien', 'payant': False, 'lancer': ['{python}', '-B', f, quoi, str(j)]}, **k)), j


@pytest.fixture(autouse=True)
def signaux_ordinaires():
    """Lancé par « pytest … & » dans un script, ou par nohup, tout ce qui suit ignore Ctrl-C ou la fermeture du terminal : l'essai qui attend l'un d'eux attendrait toujours."""
    import signal
    avant = {}
    for nom, faire in (('SIGINT', signal.default_int_handler), ('SIGHUP', signal.SIG_DFL)):
        s = getattr(signal, nom, None)
        if s and signal.getsignal(s) == signal.SIG_IGN:
            avant[s] = signal.signal(s, faire)
    yield
    for s, faire in avant.items():
        signal.signal(s, faire)


# ================================================================ tout ce que l'agent a ouvert
@pytest.mark.parametrize('quoi', ['laisse_sortie', 'laisse_muet', 'garde_enfant', 'garde_a_part', pytest.param('laisse_sourd', marks=pytest.mark.skipif(sys.platform == 'win32', reason='un programme de Windows ne peut pas refuser l\'arrêt'))])
def test_l_agent_s_en_va_en_laissant_un_programme(tmp_path, depot, temoin, quoi):
    """Un programme qui en ouvre un autre et se termine : la session tient quand même son don, et rien ne reste."""
    L, j = mien(tmp_path, temoin, quoi)
    t = time.time()
    donner(L, 'minutes', 0.05, attendre=25)
    assert time.time() - t < 20 and j.read_text().count('enfant') >= 1 and not vivants(j)


def test_le_bouton_arrete_tout(tmp_path, depot, temoin):
    L, j = mien(tmp_path, temoin, 'laisse_sortie')
    donner(L, 'minutes', 60, attendre=None)
    while not (j.exists() and 'enfant' in j.read_text()):
        time.sleep(0.05)
    t = time.time()
    L.agir('arreter', {})
    L.fil.join(20)
    assert not L.fil.is_alive() and time.time() - t < 10 and recu(tmp_path)['raison'] == 'personne' and not vivants(j)


def test_un_agent_qui_ne_lit_pas_son_ordre(tmp_path, temoin):
    """Un ordre plus long que ce que le système garde en attente : on ne reste pas bloqué à le lui dire."""
    f, j = temoin
    t = time.time()
    c = conduite.Commande({'lancer': [sys.executable, '-B', f, 'ne_lit_pas', str(j)]}, str(tmp_path), dict(os.environ), 'x' * 5_000_000, 'controle', 'x', '.', 1)
    assert time.time() - t < 5
    threading.Timer(1, c.couper).start()
    assert list(c.suivre())[-1]['fin'] and time.time() - t < 15 and (not j.exists() or not vivants(j))


def test_sans_lien_l_agent_ne_part_pas(tmp_path, depot, temoin, monkeypatch):
    """Un programme qu'on ne saurait pas arrêter avec tout ce qu'il ouvre n'est pas ouvert."""
    if sys.platform != 'win32':
        monkeypatch.setattr(agents._Groupe, 'tient', False)
    else:
        vrai = agents._lier

        def rate(p, avec_nous):
            r = vrai(p, avec_nous)
            r.tient = False
            return r
        monkeypatch.setattr(agents, '_lier', rate)
    L, j = mien(tmp_path, temoin, 'garde_enfant')
    donner(L, 'minutes', 5, attendre=30)
    assert recu(tmp_path)['raison'] == 'panne' and (not j.exists() or not vivants(j))
    assert sys.platform != 'win32' or not j.exists()          # il dort encore quand on l'arrête : pas une ligne de lui n'a tourné


@pytest.mark.skipif(sys.platform != 'win32', reason='ailleurs, le groupe est posé avant le départ')
def test_rien_ne_nait_avant_le_lien(tmp_path, temoin, monkeypatch):
    """Un agent installé par npm est un .cmd : il ouvre aussitôt le vrai programme. Né avant la pose du lien, celui-ci échappait à ARRÊTER, 27 fois sur 30 avec un lanceur occupé (24/12/2026)."""
    f, j = temoin
    vrai, vu = agents._lier, []

    def tard(p, avec_nous):
        time.sleep(1.5)
        vu.append(j.exists())
        return vrai(p, avec_nous)
    monkeypatch.setattr(agents, '_lier', tard)
    p = agents.ouvrir([sys.executable, '-B', f, 'garde_enfant', str(j)], str(tmp_path), avec_nous=True)
    fin = time.time() + 15
    while not (j.exists() and 'enfant' in j.read_text()) and time.time() < fin:
        time.sleep(0.05)
    assert vu == [False] and j.read_text().count('enfant') == 1
    agents.arreter(p)
    assert not vivants(j)


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows seul crée le programme endormi')
@pytest.mark.parametrize('ou', ['_lier', '_reveiller'])
def test_un_programme_qui_ne_se_reveille_pas_n_est_pas_laisse_la(tmp_path, monkeypatch, ou):
    vus, vrai = [], subprocess.Popen
    monkeypatch.setattr(agents.subprocess, 'Popen', lambda *a, **k: vus.append(vrai(*a, **k)) or vus[-1])
    monkeypatch.setattr(agents, ou, lambda *a: 1 if ou == '_reveiller' else 1 / 0)
    with pytest.raises((OSError, ZeroDivisionError)):
        agents.ouvrir([sys.executable, '-c', 'pass'], str(tmp_path))
    assert vus[0].wait(5) is not None


def test_deux_departs_au_meme_instant(tmp_path, depot, monkeypatch):
    """Deux sessions s'ouvraient, et ARRÊTER n'en arrêtait qu'une. La seconde demande arrive ici au pire moment : entre le choix du fil et son départ."""
    parties, autres = [], []
    monkeypatch.setattr(la.Lanceur, 'donner', lambda self, *a: (parties.append(1), time.sleep(1)))
    L, poser = pret(tmp_path), la.Lanceur.poser
    o = {'travail': 'chercher', 'sujets': [], 'don': {'genre': 'part', 'valeur': 1}, 'accord': None}

    def pendant(self, partie, *a, **k):
        poser(self, partie, *a, **k)
        if k.get('phase') == 'prepare' and not autres:
            autres.append(threading.Thread(target=self.partir, args=(o,)))
            autres[0].start()
            autres[0].join(0.5)
    monkeypatch.setattr(la.Lanceur, 'poser', pendant)
    L.partir(o)
    autres[0].join(5)
    L.fil.join(5)
    assert parties == [1]


def test_un_agent_parti_trop_tot_ne_fait_pas_de_bruit(tmp_path):
    """Ce qu'on n'a pas pu lui dire restait dans le tuyau : Python s'en plaignait bien plus tard, dans la sortie du lanceur (vu sous Linux, 24/12/2026)."""
    c = conduite.Commande({'lancer': [sys.executable, '-c', 'pass']}, str(tmp_path), dict(os.environ), 'x' * 3000, 'controle', 'x', '.', 1)
    c.p.wait(10)
    for _ in range(3):
        c.a_dire.put(b'x' * 3000)
    list(c.suivre())
    fin = time.time() + 5
    while not c.p.stdin.closed and time.time() < fin:
        time.sleep(0.02)
    assert c.p.stdin.closed


def test_les_groupes_de_l_agent():
    """L'agent 10 a ouvert 11 chez lui, 12 dans un groupe à part, 13 dans une session à part ; 14 a perdu son parent. 20 et 21 ne sont pas à lui."""
    tous = [(1, 0, 1, 1), (10, 1, 10, 10), (11, 10, 10, 10), (12, 11, 12, 10), (13, 12, 13, 13), (14, 1, 12, 10), (20, 1, 20, 20), (21, 20, 21, 20)]
    assert agents._groupes(10, tous) == {10, 12, 13} and agents._groupes(10, [t[:3] for t in tous]) == {10, 12, 13} and agents._groupes(10, []) == {10}


@pytest.mark.parametrize('quoi', ['garde_enfant', 'garde_a_part'])
def test_le_lanceur_tue_l_agent_ne_reste_pas(tmp_path, temoin, quoi):
    """Un lanceur arrêté de force ne peut plus rien demander : c'est Windows, ou le gardien, qui arrête l'agent et ce qu'il a ouvert."""
    f, j = temoin
    dit = 'import sys, time; sys.path[:0] = [%r, %r]; import agents; p = agents.ouvrir([sys.executable, "-B", %r, %r, %r], %r, avec_nous=True); print(1, flush=True); time.sleep(100)' % (
        os.path.dirname(agents.__file__), os.path.dirname(os.path.dirname(agents.__file__)), f, quoi, str(j), str(tmp_path))
    p = subprocess.Popen([sys.executable, '-B', '-c', dit], stdout=subprocess.PIPE, **agents._SANS_FENETRE)
    try:
        assert p.stdout.readline().strip() == b'1'
        fin = time.time() + 15
        while not (j.exists() and 'enfant' in j.read_text()) and time.time() < fin:
            time.sleep(0.05)
        assert j.read_text().count('\n') == 2
    finally:
        p.kill()
        p.wait()
        p.stdout.close()
    assert not vivants(j)


# ================================================================ une sortie démesurée
def test_les_bornes_sont_petites():
    """Les essais qui suivent les rapetissent pour aller vite : voici les vraies."""
    assert conduite.LIGNE_MAX == 8 << 20 and conduite.JOURNAL_MAX == 64 << 20 and session.CEINTURE == 15


def test_une_ligne_sans_fin(tmp_path, temoin, monkeypatch):
    monkeypatch.setattr(conduite, 'LIGNE_MAX', 1 << 20, raising=False)
    f, j = temoin
    with open(tmp_path / 'journal', 'wb', buffering=0) as journal:
        c = conduite.Commande({'lancer': [sys.executable, '-B', f, 'sans_fin', str(j)]}, str(tmp_path), dict(os.environ), 'x', 'controle', 'x', '.', 1, journal)
        t = time.time()
        assert list(c.suivre()) == [{'fin': 'une ligne sans fin', 'dollars': None}] and time.time() - t < 20 and not vivants(j)
    assert (tmp_path / 'journal').stat().st_size == 1 << 20


def test_le_journal_a_une_taille(tmp_path, temoin, monkeypatch):
    monkeypatch.setattr(conduite, 'JOURNAL_MAX', 100_000)
    f, j = temoin
    with open(tmp_path / 'journal', 'wb', buffering=0) as journal:
        c = conduite.Commande({'lancer': [sys.executable, '-B', f, 'bavard', str(j)]}, str(tmp_path), dict(os.environ), 'x', 'controle', 'x', '.', 1, journal)
        l = list(c.suivre())
    assert len(l) == 301 and l[-1]['fin'] is None and 100_000 <= (tmp_path / 'journal').stat().st_size < 120_000      # le journal s'arrête, pas le suivi


# ================================================================ les comptes manquent
def caler(tmp_path, par_point):
    """Des sessions d'avant ont mesuré combien de jetons font un point, sur cette machine."""
    os.makedirs(tmp_path / 'donnees' / 'lanceur')
    (tmp_path / 'donnees' / 'lanceur' / 'recus.jsonl').write_text(json.dumps({'agent': 'claude', 'offre': None, 'fenetre': 'semaine', 'jetons': 4 * par_point, 'points': 4}) + '\n')


def test_l_editeur_se_tait_on_arrete_sur_l_estimation(tmp_path, depot):
    caler(tmp_path, 50 * PAR_TOUR)
    L = pret(tmp_path, seance={'tours': 5000, 'pause': 0.02, 'tait': True})
    L.etat['agent']['offre'] = None
    s, r = donner(L, 'part', 2), recu(tmp_path)
    assert s['raison'] == 'estime' and r['taches'] == 1 and 100 * PAR_TOUR <= r['jetons'] <= 200 * PAR_TOUR and r['points'] == 0 and morts(tmp_path)


@pytest.mark.parametrize('dit', [None, 44])
def test_l_editeur_se_tait_on_lui_demande(tmp_path, depot, monkeypatch, dit):
    """Rien pour estimer : on redemande le pourcentage pendant la tâche. S'il ne vient plus, on s'arrête là, sans attendre la fin de la tâche."""
    monkeypatch.setattr(session, 'SANS_NOUVELLE', 1.0)
    monkeypatch.setattr(session, 'PAUSE', 0.2)
    L = pret(tmp_path, seance={'tours': 5000, 'pause': 0.02, 'tait': True})
    vrai, parti = L.lire_limites, []

    def lire(agent, age=0):
        r = vrai(agent, age)
        if parti:                                              # la première lecture est celle du départ
            r['fenetres'] = [{'genre': 'semaine', 'pris': dit, 'fin': None}] if dit else []
        parti.append(1)
        return r
    monkeypatch.setattr(L, 'lire_limites', lire)
    s, r = donner(L, 'part', 3), recu(tmp_path)
    assert (s['raison'], r['points'], r['taches']) == (('don', 3, 1) if dit else ('illisible', 0, 1)) and morts(tmp_path)


def test_un_outil_qui_annonce_toujours_zero(tmp_path, depot):
    L = pret(tmp_path, limites=[], seance={'tours': 2, 'par_tour': [0, 0, 0, 0], 'dollars': 0})
    s, r = donner(L, 'jetons', 1000), recu(tmp_path)
    assert (s['raison'], r['taches']) == ('illisible', 1)


def test_un_outil_qui_n_annonce_rien_de_la_tache(tmp_path, depot, monkeypatch):
    monkeypatch.setattr(session, 'SANS_COMPTE', 1.0)
    L = pret(tmp_path, limites=[], seance={'tours': 5000, 'pause': 0.02, 'par_tour': [0, 0, 0, 0], 'dollars': 0})
    t = time.time()
    s = donner(L, 'jetons', 1e8)
    assert s['raison'] == 'illisible' and time.time() - t < 20 and morts(tmp_path)


# ================================================================ les bornes, une par une
def test_l_arret_vient_au_don_pas_apres(tmp_path, depot, monkeypatch):
    parts, vrai = [], conduite.Claude.interrompre
    monkeypatch.setattr(conduite.Claude, 'interrompre', lambda c: parts.append(L.session.don.part()) or vrai(c))
    L = pret(tmp_path, limites=[], seance={'tours': 50000, 'pause': 0.02})
    donner(L, 'jetons', 150 * PAR_TOUR)
    assert len(parts) == 1 and 1 <= parts[0] < 1.25


def budget(tmp_path):
    return [float(a[a.index('--max-budget-usd') + 1]) for a in appels(tmp_path)]


def test_la_ceinture_en_dollars(tmp_path, depot):
    """Sur abonnement, l'outil lui-même s'arrête à 15 $ par tâche ; en dollars, à ce qui reste du don ; peut-être facturé, à une fois et demie ce que valent les jetons acceptés."""
    donner(pret(tmp_path, seance={'tours': 1}), 'part', 0.001)
    assert set(budget(tmp_path)) == {15.0}


@pytest.mark.parametrize('genre, valeur, plafond, role', [('jetons', 200_000, 1.5 * 5e-6 * 200_000, {'payant': None}), ('dollars', 1, 1, {'payant': None, 'methode': 'console'})])
def test_la_ceinture_suit_ce_qui_a_ete_accepte(tmp_path, depot, genre, valeur, plafond, role):
    L = pret(tmp_path, limites=[], seance={'tours': 1}, **role)
    assert L.etat['agent']['argent'] != 'non' and L.genre_du_don() == genre
    donner(L, genre, valeur)
    assert budget(tmp_path)[0] == pytest.approx(plafond, abs=0.01)


def test_une_tache_a_une_duree(tmp_path, depot, monkeypatch):
    monkeypatch.setitem(session.MINUTES, 'controle', 0.03)
    monkeypatch.setattr(session.Session, 'prochaine', lambda self: None if self.ouvertes else ('controle', sorted(self.W.Wiki(self.ici).prob)[0], ''))
    L = pret(tmp_path, seance={'tours': 50000, 'pause': 0.05})
    t = time.time()
    s = donner(L, 'part', 50)
    assert s['raison'] == 'fini' and time.time() - t < 20 and morts(tmp_path)


@pytest.mark.skipif(sys.platform == 'win32', reason='Windows arrête lui-même un programme dont on ferme la console')
@pytest.mark.parametrize('signe', ['SIGHUP', 'SIGTERM'])
def test_le_terminal_se_ferme_le_recu_s_ecrit(tmp_path, depot, signe):
    """La même fin qu'un Ctrl-C : l'agent s'arrête, et le reçu dit ce qui a été dépensé."""
    import signal
    from test_lanceur_session import ouvrir_et_partir
    p = ouvrir_et_partir(tmp_path, depot)
    p.send_signal(getattr(signal, signe))
    p.wait(40)
    assert p.returncode == 0 and morts(tmp_path) and recu(tmp_path) and not (tmp_path / 'donnees' / 'lanceur' / 'ouvert.json').exists()


@pytest.mark.parametrize('quand', ['ouvrir', 'veiller', 'demarrer', 'quitter'])
def test_ctrl_c_a_n_importe_quel_moment(tmp_path, monkeypatch, quand):
    """Même pendant que l'adresse s'affiche : le port est rendu, la clé effacée, et les signaux sont remis comme avant."""
    import signal
    vus, avant = [], signal.getsignal(signal.SIGINT)

    def coupe(ici, *a):
        vus.append(ici)
        if quand != 'quitter':                                 # « quitter » : la personne a fermé par l'écran, Ctrl-C n'arrive qu'ensuite
            signal.raise_signal(signal.SIGINT)
            time.sleep(5)
    monkeypatch.setattr(la.Lanceur if quand == 'demarrer' else la.Serveur, 'veiller' if quand == 'quitter' else quand, coupe)
    monkeypatch.setattr(la.Lanceur, 'arreter', lambda L: signal.raise_signal(signal.SIGINT))      # un second Ctrl-C, impatient : l'arrêt va quand même au bout
    try:
        la.principal(['--sans-fenetre', '--donnees', str(tmp_path / 'donnees')])
    except KeyboardInterrupt:
        pytest.fail('arrêt coupé en route')
    assert len(vus) == 1 and not (tmp_path / 'donnees' / 'lanceur' / 'ouvert.json').exists() and signal.getsignal(signal.SIGINT) == avant


def test_deux_signaux_a_la_fois():
    """Un terminal qu'on ferme prévient souvent deux fois."""
    import signal
    avant = la.une_seule_fin()
    try:
        with pytest.raises(KeyboardInterrupt):
            signal.raise_signal(signal.SIGINT)
        signal.raise_signal(signal.SIGINT)
        signal.raise_signal(signal.SIGTERM)
    except KeyboardInterrupt:
        pytest.fail('le second signal est passé')
    finally:
        for signe, faire in avant.items():
            signal.signal(signe, faire)


def test_une_fenetre_qui_ne_s_ouvre_pas(tmp_path, monkeypatch, capsys):
    """Le navigateur part et meurt sans avoir ouvert la page : la main passe à l'autre, et sans aucun navigateur l'adresse est dite."""
    L = la.Lanceur(str(tmp_path / 'donnees'))
    s = la.Serveur(L)
    try:
        ouvertes = []
        monkeypatch.setattr(la.webbrowser, 'open', lambda a: ouvertes.append(a))
        s.programme = type('Mort', (), {'poll': lambda self: 1})()
        L.vu -= 60
        t = threading.Thread(target=s.veiller, daemon=True)
        t.start()
        t.join(3)
        assert t.is_alive() and len(ouvertes) == 1 and ouvertes[0] in capsys.readouterr().out
        L.entrer(ouvertes[0].split('billet=')[1])
        s.programme, L.vu = type('Mort', (), {'poll': lambda self: 0})(), L.vu - 60      # cette fois la page a servi, puis la personne a fermé sa fenêtre
        t.join(5)
        assert not t.is_alive() and len(ouvertes) == 1
    finally:
        L.fini.set()
        s.server_close()

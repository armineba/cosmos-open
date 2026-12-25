# -*- coding: utf-8 -*-
"""Le gardien : hors de Windows, un petit programme (« agents.py NUMÉRO ») attend à côté de chaque agent, et l'arrête si le lanceur meurt. Il ne fait que cela.

Jusqu'au 25/12/2026, il commençait par tout le diagnostic de « agents.py » sans numéro : il ouvrait claude, codex et gh à chaque tâche, avec l'environnement brut, et ne gardait qu'ensuite ;
l'agent survivait vingt secondes à un lanceur tué. Vu sous Linux seulement : sous Windows, le lanceur n'ouvre jamais ce programme. Ces essais l'ouvrent partout, par le même passage que le
lanceur (agents._Groupe). Le chemin des programmes ne contient que de faux outils (sans_agent, faux.py), et « agents.py » ne cherche nulle part ailleurs : jamais un vrai claude, codex ou gh."""
import os
import runpy
import subprocess
import sys
import threading
import time
import types

import pytest

from test_lanceur import sans_agent  # noqa: F401
from test_lanceur_arrets import TEMOIN, vivants
from test_lanceur_session import LIMITES, poser
import agents

VITE, LENT = 5, 20                                             # secondes : ce qu'on laisse au gardien ; ce que met un outil lent à répondre une seule fois
WINDOWS = sys.platform == 'win32'


def outils(tmp_path, attente=0):
    """De faux claude, codex et gh : chacun note qu'on l'a ouvert, puis attend avant de répondre. Rend de quoi lire qui a été ouvert."""
    d = poser(tmp_path, claude={'limites': LIMITES, 'muet': attente}, codex={'semaine': [41, None], 'cinq_heures': [5, None], 'muet': attente}, gh={'compte': 'une-personne', 'muet': attente})
    assert os.environ['PATH'] == str(d) and [len(agents.places(x)) for x in ('claude', 'codex', 'gh')] == [1, 1, 1]
    f = d / 'appels.txt'
    return lambda: sorted({l.split('"')[1] for l in f.read_text(encoding='utf-8').splitlines()}) if f.exists() else []


@pytest.fixture
def garde(tmp_path):
    """Un agent qui dort, dans son groupe à lui, et son gardien, ouvert comme le lanceur l'ouvre. L'agent est relevé dès qu'il s'arrête, comme le ferait le système si le lanceur était mort."""
    ouverts = []

    def ouvrir():
        agent = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(100)'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **agents._SANS_FENETRE)
        ouverts.append(agent)
        threading.Thread(target=agent.wait, daemon=True).start()
        groupe = agents._Groupe(agent.pid, True)
        ouverts.append(groupe.garde)
        return agent, groupe, groupe.garde
    yield ouvrir
    for p in reversed(ouverts):
        p.kill()
        p.wait(10)


def fini(p, secondes):
    try:
        p.wait(secondes)
        return True
    except subprocess.TimeoutExpired:
        return False


# ================================================================ rien d'autre que garder
@pytest.mark.parametrize('quoi', ['il attend', 'un octet', 'tuyau fermé'])
def test_le_gardien_n_ouvre_aucun_outil(tmp_path, garde, quoi):
    """Ni pendant qu'il attend, ni quand le lanceur lui dit de s'en aller, ni quand le lanceur meurt."""
    ouverts = outils(tmp_path)
    agent, groupe, g = garde()
    if quoi == 'il attend':
        assert not fini(g, 2) and ouverts() == []              # il est là, et il n'a rien fait
    if quoi == 'tuyau fermé':
        g.stdin.close()
    else:
        groupe.lacher()
    assert fini(g, 60) and ouverts() == []
    if quoi != 'tuyau fermé':
        assert g.returncode == 0 and agent.poll() is None      # lâché : l'agent n'est plus son affaire


@pytest.mark.parametrize('quoi', ['un octet', 'tuyau fermé'])
def test_le_gardien_finit_vite_meme_si_les_outils_sont_lents(tmp_path, garde, quoi):
    """ARRÊTER attend qu'il s'en aille, et un agent dont le lanceur est mort travaille tant qu'il n'a rien fait."""
    outils(tmp_path, LENT)
    _, groupe, g = garde()
    t = time.monotonic()
    if quoi == 'un octet':
        groupe.lacher()
    else:
        g.stdin.close()
    a_temps = fini(g, max(0.1, VITE - (time.monotonic() - t)))
    assert a_temps, 'le gardien fait autre chose que garder : toujours là après %d secondes' % VITE


def test_ce_qui_n_est_pas_un_numero(tmp_path):
    """Tout ce qui suit « agents.py » est pour le gardien : un numéro qui n'en est pas un s'arrête là, sans rien attendre ni rien ouvrir."""
    ouverts = outils(tmp_path)
    p = subprocess.Popen([sys.executable, '-I', '-B', agents.__file__, 'claude'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert fini(p, 60) and p.returncode != 0 and ouverts() == []
    finally:
        p.kill()
        p.communicate()


# ================================================================ et il garde
@pytest.mark.parametrize('octet, signes', [(b'', [(424242, 15)]), (b'x', [])], ids=['tuyau fermé', 'un octet'])
def test_ce_que_fait_le_gardien(tmp_path, monkeypatch, octet, signes):
    """Le même fichier, joué ici même, sur tous les systèmes : le signal est noté au lieu de partir."""
    outils(tmp_path)
    vus = []

    def killpg(groupe, signe):
        vus.append((groupe, signe))
        raise ProcessLookupError                               # plus personne dans ce groupe
    monkeypatch.setattr(os, 'killpg', killpg, raising=False)   # Windows n'en a pas
    monkeypatch.setattr(sys, 'argv', [agents.__file__, '424242'])
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(buffer=types.SimpleNamespace(read=lambda n: octet[:n])))
    monkeypatch.setattr(os, 'listdir', lambda d='.': [])       # le vrai 424242, s'il existe, n'a rien à faire ici
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: types.SimpleNamespace(stdout=b''))
    runpy.run_path(agents.__file__, run_name='__main__')
    assert vus == signes


@pytest.mark.skipif(WINDOWS, reason='sous Windows, pas de gardien : l\'agent est dans un groupe de travail que le système ferme avec le lanceur')
def test_le_tuyau_ferme_l_agent_s_arrete(tmp_path, garde):
    """Pour de vrai, avec des outils lents dans le chemin : le gardien finit bien, et l'agent est arrêté par lui."""
    outils(tmp_path, LENT)
    agent, _, g = garde()
    g.stdin.close()
    assert fini(agent, VITE) and agent.returncode == -15 and fini(g, VITE) and g.returncode == 0


@pytest.mark.parametrize('quoi', ['garde_enfant', 'garde_a_part'])
def test_le_lanceur_tue_l_agent_s_arrete_vite(tmp_path, quoi):
    """Le chemin entier, sur tous les systèmes : un lanceur tué net, des outils lents dans le chemin, et l'agent s'arrête avec ce qu'il a ouvert."""
    outils(tmp_path, LENT)
    f, j = tmp_path / 'temoin.py', tmp_path / 'numeros.txt'
    f.write_text(TEMOIN, encoding='utf-8')
    dit = 'import sys, time; sys.path[:0] = [%r, %r]; import agents; p = agents.ouvrir([sys.executable, "-B", %r, %r, %r], %r, avec_nous=True); print(1, flush=True); time.sleep(100)' % (
        os.path.dirname(agents.__file__), os.path.dirname(os.path.dirname(agents.__file__)), str(f), quoi, str(j), str(tmp_path))
    p = subprocess.Popen([sys.executable, '-B', '-c', dit], stdout=subprocess.PIPE, **agents._SANS_FENETRE)
    try:
        assert p.stdout.readline().strip() == b'1'
        fin = time.time() + 15
        while not (j.exists() and j.read_text().count('\n') == 2) and time.time() < fin:
            time.sleep(0.05)
        assert j.read_text().count('\n') == 2
    finally:
        p.kill()
        p.wait()
        p.stdout.close()
    assert not vivants(j)                                      # quatre secondes d'attente au plus


def test_arreter_juste_apres_le_depart(tmp_path):
    """ARRÊTER ne dure pas cinq secondes parce que le gardien est occupé ailleurs, et il ne reste personne : ni agent, ni gardien, ni outil ouvert après coup."""
    ouverts = outils(tmp_path, LENT)
    t = time.monotonic()
    p = agents.ouvrir([sys.executable, '-I', '-c', 'import time; time.sleep(100)'], str(tmp_path), avec_nous=True)
    g = getattr(p.lien, 'garde', None)
    assert WINDOWS or g
    try:
        agents.arreter(p)
        duree = time.monotonic() - t
        assert p.poll() is not None and duree < 4 and (g is None or g.poll() == 0) and ouverts() == []
    finally:
        for x in filter(None, (p, g)):
            x.kill()
            x.wait(10)
        for flux in (p.stdin, p.stdout):
            flux.close()


# ================================================================ sans numéro : le diagnostic, à la main
def test_le_diagnostic_a_la_main_marche(tmp_path):
    """« python agents.py » : les agents, leur pourcentage et GitHub, sans le nom du compte ni un chemin ; puis il s'en va, sans rien attendre du clavier."""
    ouverts = outils(tmp_path)
    r = subprocess.run([sys.executable, '-B', agents.__file__], stdin=subprocess.DEVNULL, capture_output=True, encoding='utf-8', timeout=120)
    lignes = r.stdout.splitlines()
    assert [l.split(' 2.0.0 ')[0] for l in lignes[:2]] == ['Claude Code', 'Codex'] and "'pris': 41.0" in lignes[0] and "'pris': 41.0" in lignes[1] and 'cassés : [] · GitHub : relie' in lignes[2] and len(lignes) == 3
    assert ouverts() == ['claude', 'codex', 'gh'] and not any(x in r.stdout for x in ('une-personne', 'secret', str(tmp_path)))
    assert r.returncode == 0, r.stderr

# -*- coding: utf-8 -*-
"""Une preuve se rejoue à l'identique, ou ne vaut rien. Sur un processeur où le bac à sable n'a jamais tourné, le lanceur laisse voir et chercher, et rien d'autre."""
import json
import os
import sys

import pytest

import test_lanceur as base
from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_session import clone, controler, depot, donner, oui, pret, une_page  # noqa: F401
import processeur
import session

PC = 'processor\t: 0\nvendor_id\t: GenuineIntel\nmodel name\t: Intel(R) Core(TM)\n'
MACHINES = {  # système, ce que dit la machine, numéro donné par Windows, /proc/cpuinfo -> peut faire une preuve
    'PC sous Windows': ('win32', 'AMD64', 0x8664, None, True),
    'Windows ARM': ('win32', 'ARM64', 0xAA64, None, False),
    'Windows ARM qui imite un PC': ('win32', 'AMD64', 0xAA64, None, False),
    'Windows 32 bits': ('win32', 'x86', 0x014C, None, False),
    'Windows qui ne répond pas': ('win32', 'AMD64', None, None, False),
    'PC sous Linux': ('linux', 'x86_64', None, PC, True),
    'PC AMD sous Linux': ('linux', 'x86_64', None, PC.replace('GenuineIntel', 'AuthenticAMD'), True),
    'Linux sur ARM': ('linux', 'aarch64', None, 'processor\t: 0\nCPU implementer\t: 0x61\n', False),
    'conteneur x86 sur un Mac M1 (Rosetta)': ('linux', 'x86_64', None, PC.replace('GenuineIntel', 'VirtualApple'), False),
    'conteneur x86 sur ARM (imité)': ('linux', 'x86_64', None, 'processor\t: 0\nCPU implementer\t: 0x61\n', False),
    'Linux qui ne dit rien': ('linux', 'x86_64', None, '', False),
    'Mac M1': ('darwin', 'arm64', None, None, False),
    'Mac M1 qui imite un Mac Intel': ('darwin', 'x86_64', None, None, False),
    'Mac Intel': ('darwin', 'x86_64', None, None, False),
}


@pytest.mark.parametrize('nom', MACHINES)
def test_quel_ordinateur_peut_prouver(monkeypatch, nom):
    systeme, machine, windows, info, attendu = MACHINES[nom]
    monkeypatch.setattr(processeur, 'SYSTEME', systeme)
    monkeypatch.setattr(processeur.platform, 'machine', lambda: machine)
    monkeypatch.setattr(processeur, '_numero_de_windows', lambda: windows)
    monkeypatch.setattr(processeur, '_dit_par_linux', lambda: info or '')
    assert processeur.peut_prouver() is attendu


def test_l_outil_du_wiki_n_est_jamais_plus_severe(monkeypatch):
    """wiki.py refuse aussi de calculer hors d'un PC. Là où le lanceur dit oui, il dit oui ; il laisse passer les machines qui imitent un PC : le bac à sable, lui, les refuse (essai suivant)."""
    W, vus = session.wiki(la.DEPOT), {}
    for nom, (systeme, machine, *_, attendu) in MACHINES.items():
        monkeypatch.setattr(W.platform, 'system', lambda: {'win32': 'Windows', 'linux': 'Linux', 'darwin': 'Darwin'}[systeme])
        monkeypatch.setattr(W.platform, 'machine', lambda: machine)
        vus[nom] = not W.pas_un_pc()
        assert vus[nom] or not attendu, nom
    assert {n for n in vus if vus[n] and not MACHINES[n][-1]} == {'Windows ARM qui imite un PC', 'Windows qui ne répond pas', 'conteneur x86 sur un Mac M1 (Rosetta)', 'conteneur x86 sur ARM (imité)', 'Linux qui ne dit rien'}


def bac_a_sable():
    pytest.importorskip('wasmtime')
    noyau = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(la.__file__)))), 'cosmos', 'noyau')
    for d in (noyau, os.path.join(noyau, 'rust')):
        if d not in sys.path:
            sys.path.insert(0, d)
    import rust_noyau
    return rust_noyau


def test_le_bac_a_sable_dit_comme_le_lanceur(monkeypatch):
    """Les deux lisent le processeur chacun de leur côté. S'ils n'étaient pas d'accord, l'écran proposerait RÉSOUDRE pour rien, ou le fermerait à tort."""
    R = bac_a_sable()

    def calcule():
        try:
            R.controler_machine()
            return True
        except R.MachineRefusee:
            return False
    assert calcule() == processeur.peut_prouver()              # cet ordinateur, sans rien imiter
    for nom, (systeme, machine, windows, info, attendu) in MACHINES.items():
        monkeypatch.setattr(R, 'lire_machine', lambda: (systeme, machine, windows if systeme == 'win32' else info))
        assert calcule() == attendu, nom


def test_celui_ci_se_lit_vraiment():
    """Sans rien imiter : la réponse vient de Windows ou de Linux lui-même."""
    if sys.platform == 'win32':
        assert processeur._numero_de_windows() in (0x8664, 0xAA64)
    if sys.platform.startswith('linux'):
        assert 'processor' in processeur._dit_par_linux()
    assert processeur.peut_prouver() in (True, False)


@pytest.fixture
def arm(monkeypatch):
    monkeypatch.setattr(processeur, 'peut_prouver', lambda: False)


def test_sur_arm_on_ne_resout_pas(tmp_path, depot, arm, monkeypatch):  # noqa: F811
    L = pret(tmp_path)
    assert L.etat['preuves'] is False and L.etat['agent']['phase'] == 'trouve'
    don = {'genre': 'part', 'valeur': 5}
    with pytest.raises(ValueError, match='preuve'):
        L.partir({'travail': 'resoudre', 'sujets': [], 'don': don, 'accord': None})
    assert L.fil is None and L.etat['session']['phase'] == 'aucune'
    monkeypatch.setattr(session.Session, 'faire', lambda s: (metiers.append(s.metiers), s.recu())[1])
    metiers = []
    donner(L, 'part', 5)                                       # chercher ne calcule rien : c'est permis
    assert 'controle' in metiers[0] and not {'tentative', 'rejeu'} & set(metiers[0])


def test_sur_un_pc_rien_ne_change(tmp_path, depot, monkeypatch):  # noqa: F811
    monkeypatch.setattr(processeur, 'peut_prouver', lambda: True)
    L, metiers = pret(tmp_path), []
    monkeypatch.setattr(session.Session, 'faire', lambda s: (metiers.append(s.metiers), s.recu())[1])
    assert L.etat['preuves'] is True
    donner(L, 'part', 5, travail='resoudre')
    assert {'tentative', 'rejeu'} <= set(metiers[0])


def test_sur_arm_aucun_calcul_ne_part(tmp_path, depot, arm, monkeypatch):  # noqa: F811
    """Même fait à la main, à côté du lanceur : un essai ou un rejeu reste ici, et on dit pourquoi. Un contrôle et un démenti, qui ne calculent rien, partent."""
    c = lambda n, quoi: {'nom': 'colis-000%d' % n, 'titre': 'Wiki : %s, prob-%s' % (quoi, str(n) * 10), 'textes': ['x']}
    tous = [c(1, 'contrôle'), c(2, 'tentative'), c(3, 'rejeu'), c(4, 'démenti'), c(5, 'contrôle, rejeu')]
    monkeypatch.setattr(la.envoi, 'preparer', lambda depot: ([dict(x) for x in tous], []))
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.preparer_envoi()
    e = L.etat['envoi']
    assert [x['nom'][-1] for x in e['colis']] == ['1', '4'] == [n[-1] for n in L.colis]
    assert [x['id'] for x in e['restent']] == ['prob-' + n * 10 for n in '235'] and all('Intel ou AMD' in x['pourquoi'] for x in e['restent'])
    monkeypatch.setattr(processeur, 'peut_prouver', lambda: True)
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.preparer_envoi()
    assert len(L.etat['envoi']['colis']) == 5

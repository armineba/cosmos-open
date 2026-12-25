# -*- coding: utf-8 -*-
"""Une preuve se rejoue à l'identique, ou ne vaut rien. Sur un processeur où le bac à sable n'a jamais tourné, le lanceur laisse voir et chercher, et rien d'autre."""
import json
import os
import sys

import pytest

import test_lanceur as base
from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_droits import bac, demander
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


@pytest.mark.parametrize('prouve', [False, True])
@pytest.mark.parametrize('agent', ['claude', 'codex'])
def test_sur_arm_relire_un_controle_ne_lance_rien(tmp_path, depot, monkeypatch, agent, prouve):  # noqa: F811
    """La relecture d'un contrôle s'appelle « rejeu », comme la vérification d'une réponse, et ce métier-là peut lancer un calcul. Ici, il ne le peut pas."""
    monkeypatch.setattr(processeur, 'peut_prouver', lambda: prouve)
    bac(depot, monkeypatch)
    monkeypatch.setattr(session.Session, 'prochaine', lambda self: None if self.ouvertes else ('rejeu', 'controle-0123456789', ''))
    veut, dit = ['python outils/wiki.py lancer tent-0123456789', 'python outils/wiki.py rejeu --modele'], lambda x: x['result']['decision'] if agent == 'codex' else x['response']['behavior']
    assert [dit(x) in ('allow', 'accept') for x in demander(tmp_path, depot, agent, veut)] == [prouve, True]


def test_sur_arm_on_ne_relit_que_des_controles(tmp_path, depot, arm, monkeypatch):  # noqa: F811
    """Vingt réponses et vingt contrôles attendent un autre regard : il ne prend que les contrôles, et seulement s'il avait ce métier."""
    W = session.wiki(str(depot))
    vraies = W.taches
    monkeypatch.setattr(W, 'taches', lambda w: dict(vraies(w), rejeu=[(g + '-%010x' % i, 'prob-%010x' % i, None) for i in range(20) for g in ('controle', 'tent')]))
    monkeypatch.setattr(W, 'rang_rejeu', lambda w, v: -1)
    L = la.Lanceur(str(tmp_path / 'donnees'))

    def pris(agent, travail='chercher'):
        S = session.Session(str(depot), str(tmp_path), L.selon_la_machine(agent), None, travail, (), None, {})
        return {v.split('-')[0] for _, v, _ in S.libres(S.W.Wiki(S.ici), 'rejeu')}, bool(S.tirees(S.W.Wiki(S.ici), 'rejeu', 'controle-'))
    assert pris({'cle': 'claude'}) == ({'controle'}, True) and pris({'cle': 'local', 'metiers': ('controle',)}) == (set(), False)
    L.etat['preuves'] = True
    assert pris({'cle': 'claude'}) == ({'controle', 'tent'}, True) and pris({'cle': 'local', 'metiers': ('controle',)}) == (set(), False)


def test_sur_arm_seule_la_relecture_d_un_controle_part(tmp_path, depot, arm, monkeypatch):  # noqa: F811
    """Le titre dit « rejeu » dans les deux cas : c'est le texte qui décide. Au moindre doute, le colis reste."""
    W, p = session.wiki(str(depot)), 'prob-0123456789'

    def rejeu(n, vise, puis=lambda t: t):
        champs = {'problématique': p, 'fichier rejoué': vise, 'agent': 'Un agent', 'lu par': 'agent en ligne', 'date': '2026-12-24', 'résultat': 'identique', 'Ce qui a été refait': 'lu', 'Écarts': 'aucun'}
        return {'rejeu-%032x.md' % n: puis(W.ecrire('rejeu', 'Relu', champs))}

    def part(quoi, *fichiers, puis=lambda t: t):
        tous = {n: x for f in fichiers for n, x in f.items()}
        monkeypatch.setattr(la.envoi, 'preparer', lambda depot, nom=None: ([{'nom': 'colis-1', 'titre': 'Wiki : %s, %s' % (quoi, p), 'textes': [puis(W.emballer(tous))]}], []))
        L = la.Lanceur(str(tmp_path / 'donnees'))
        L.preparer_envoi()
        e = L.etat['envoi']
        assert len(e['colis']) + len(e['restent']) == 1
        return bool(e['colis'])
    c, t, autre = 'controle-0123456789', 'tent-0123456789', {'controle-%032x.md' % 5: 'un contrôle'}
    assert part('rejeu', rejeu(1, c)) and part('rejeu', rejeu(1, c), rejeu(2, 'controle-' + 'a' * 32)) and part('contrôle, rejeu', autre, rejeu(1, c))
    assert not part('rejeu', rejeu(1, t)) and not part('rejeu', rejeu(1, c), rejeu(2, t)) and not part('contrôle, rejeu', autre, rejeu(1, t))
    assert not part('tentative, rejeu', rejeu(1, c)) and not part('rejeu', rejeu(1, c), {'tent-%032x.md' % 3: 'une réponse'}) and not part('rejeu', rejeu(1, c), {'code-%032x/main.rs' % 4: 'fn main() {}'})
    assert not part('rejeu', autre) and not part('rejeu', rejeu(1, c), puis=lambda x: x + '\nplus')      # rien ne dit ce qui est refait ; un texte retouché
    double = lambda *deux: lambda x: x.replace('- fichier rejoué : ' + c, '- fichier rejoué : %s\n- fichier rejoué : %s' % deux)
    assert double(t, c)(rejeu(1, c).popitem()[1]).count('fichier rejoué') == 2
    for vise, puis in (('', str), ('controle-', str), (c + ' ' + t, str), (t + ' ' + c, str), ('Controle-0123456789', str), (c, double(t, c)), (c, double(c, t))):
        assert not part('rejeu', rejeu(1, vise, puis)), (vise, puis)
    with monkeypatch.context() as m:                           # un outil qui dirait une faute, et rendrait quand même les fichiers
        vrai = W.ouvrir_colis
        m.setattr(W, 'ouvrir_colis', lambda x: (vrai(x)[0], 'une faute'))
        assert not part('rejeu', rejeu(1, c))
    monkeypatch.setattr(processeur, 'peut_prouver', lambda: True)
    assert part('rejeu', rejeu(1, t)) and part('tentative', {'tent-%032x.md' % 3: 'une réponse'})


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
    monkeypatch.setattr(la.envoi, 'preparer', lambda depot, nom=None: ([dict(x) for x in tous], []))
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.preparer_envoi()
    e = L.etat['envoi']
    assert [x['nom'][-1] for x in e['colis']] == ['1', '4'] == [n[-1] for n in L.colis]
    assert [x['id'] for x in e['restent']] == ['prob-' + n * 10 for n in '235'] and all('Intel ou AMD' in x['pourquoi'] for x in e['restent'])
    monkeypatch.setattr(processeur, 'peut_prouver', lambda: True)
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.preparer_envoi()
    assert len(L.etat['envoi']['colis']) == 5

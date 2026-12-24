# -*- coding: utf-8 -*-
"""Le noyau ne rend ni réponse ni preuve ailleurs que sur un PC (x86-64) sous Windows ou Linux : il n'a été éprouvé que là. Les autres machines sont imitées ici. Rien n'est sauté : ces essais ne demandent
ni Rust, ni la bibliothèque."""
import ast
import inspect
import os
import platform
import re
import shutil
import subprocess
import sys

import pytest

pytest.importorskip('wasmtime')

NOYAU = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'noyau')
sys.path[:0] = [os.path.join(NOYAU, 'rust'), NOYAU]

import compteur
import module_a_part
import pont
import rust_noyau as R

VRAIE = R.lire_machine
PC = 'processor\t: 0\nvendor_id\t: GenuineIntel\ncpu family\t: 6\n'
ARM = 'processor\t: 0\nBogoMIPS\t: 48.00\nCPU implementer\t: 0x61\n'
PERMISES = {
    'PC sous Windows': ('win32', 'AMD64', 0x8664),
    'PC Intel sous Linux': ('linux', 'x86_64', PC),
    'PC AMD sous Linux': ('linux', 'x86_64', PC.replace('GenuineIntel', 'AuthenticAMD')),
}
REFUSEES = {  # ce que la machine dit d'elle -> ce que le message en dit
    'Linux sur ARM': (('linux', 'aarch64', ARM), 'Linux, processeur aarch64'),
    'conteneur de PC sur un Mac (Rosetta)': (('linux', 'x86_64', PC.replace('GenuineIntel', 'VirtualApple')), 'Linux, un autre processeur qui imite un PC'),
    'conteneur de PC sur ARM': (('linux', 'x86_64', ARM), 'Linux, un autre processeur qui imite un PC'),
    'Linux qui ne dit rien': (('linux', 'x86_64', ''), 'Linux, processeur illisible'),
    'Linux sans nom de processeur': (('linux', '', PC), 'Linux, processeur illisible'),
    'Linux de 32 bits': (('linux', 'i686', PC), 'Linux, processeur i686'),
    'Windows ARM': (('win32', 'ARM64', 0xAA64), 'Windows, processeur ARM64'),
    'Windows ARM qui imite un PC': (('win32', 'AMD64', 0xAA64), 'Windows, processeur ARM64 qui imite un PC'),
    'Windows de 32 bits': (('win32', 'x86', 0x14C), 'Windows, processeur x86 de 32 bits'),
    'Windows sur un processeur inconnu': (('win32', 'AMD64', 0x5064), 'Windows, processeur n° 0x5064'),
    'Windows qui ne répond pas': (('win32', 'AMD64', None), 'Windows, processeur illisible'),
    'Mac Apple': (('darwin', 'arm64', None), 'macOS, processeur arm64, jamais essayé'),
    'Mac Apple qui imite un Mac Intel': (('darwin', 'x86_64', None), 'macOS, processeur x86_64, jamais essayé'),
    'Mac Intel': (('darwin', 'x86_64', None), 'macOS, processeur x86_64, jamais essayé'),
    'autre système': (('freebsd14', 'amd64', None), 'système « freebsd14 », jamais essayé'),
}


def imiter(monkeypatch, machine):
    """Un processus tout neuf sur cette machine-là, où rien ne se lance."""
    def interdit(*a, **k):
        raise AssertionError('un programme a été lancé')
    monkeypatch.setattr(R, 'lire_machine', lambda: machine)
    monkeypatch.delattr(R.outils, 'vu', raising=False)
    monkeypatch.setattr(R.module_a_part.OUVRIER, 'reveiller', interdit)
    for nom in ('run', 'Popen'):
        monkeypatch.setattr(subprocess, nom, interdit)


@pytest.mark.parametrize('nom', PERMISES)
def test_un_pc_calcule(monkeypatch, nom):
    monkeypatch.setattr(R, 'lire_machine', lambda: PERMISES[nom])
    assert R.controler_machine() is None


@pytest.mark.parametrize('nom', REFUSEES)
def test_ailleurs_ni_reponse_ni_preuve(monkeypatch, tmp_path, capsys, nom):
    """Par toutes les entrées : la compilation (même d'une source qui serait refusée), les outils, la marque, le rejeu d'une preuve, la ligne de commande."""
    machine, dit = REFUSEES[nom]
    imiter(monkeypatch, machine)
    preuve = {'plafonds': dict(pas=1, memoire=1, octets_lus=1, lectures=1), 'compilation': dict(edition_rust='2021', optimiser=3, controles=False), 'fonction': 'f'}
    for f in (lambda: R.compiler('pub fn f() -> i64 { 1 }'), lambda: R.compiler('include!("x");'), R.outils, R.marque,
              lambda: R.rejouer(preuve, 'pub fn f() {}', [], None)):
        with pytest.raises(R.MachineRefusee) as e:
            f()
        assert '(%s)' % dit in str(e.value) and 'il faut un PC, processeur x86-64, sous Windows ou Linux' in str(e.value) and '\n' not in str(e.value)
    (tmp_path / 'f.rs').write_text('pub fn f() -> i64 { 1 }', encoding='utf-8')
    for args in (['marque'], ['appeler', str(tmp_path / 'f.rs'), 'f'], ['essais', str(tmp_path / 'f.rs')]):
        assert R.principal(args) == 3 and dit in capsys.readouterr().out


def test_ce_n_est_pas_un_verdict():
    assert issubclass(R.MachineRefusee, R.RustAbsent) and not issubclass(R.MachineRefusee, R.RustRefuse) and not issubclass(R.MachineRefusee, R.CompilationArretee)


def test_aucun_reglage_ne_passe_outre(monkeypatch):
    """Ni une variable, ni ce que la machine annonce, que Python peut lire dans l'environnement : ici, toucher à l'environnement est une erreur."""
    vue = VRAIE()
    with monkeypatch.context() as m:
        m.setattr(R.platform, 'machine', lambda: 'ARM64' if vue[2] == 0x8664 else 'AMD64')
        m.setattr(R.os, 'environ', None)
        assert (VRAIE()[0], VRAIE()[2]) == (vue[0], vue[2])
        for machine in PERMISES.values():
            m.setattr(R, 'lire_machine', lambda: machine)
            R.controler_machine()
        for machine, _ in REFUSEES.values():
            m.setattr(R, 'lire_machine', lambda: machine)
            with pytest.raises(R.MachineRefusee):
                R.controler_machine()


def test_celle_ci_se_lit_vraiment():
    """Sans rien imiter : la réponse vient du système lui-même."""
    systeme, dit, su = VRAIE()
    assert systeme == sys.platform and dit
    if systeme == 'win32':
        assert su in (0x8664, 0xAA64)
    if systeme == 'linux':
        assert 'processor' in su


def vrai_pc():
    """Cette machine est-elle un PC, sans rien demander au noyau ? None : elle ne le dit pas clairement."""
    if sys.platform == 'linux':
        with open('/proc/cpuinfo', encoding='utf-8', errors='replace') as f:
            fabricants = set(re.findall(r'(?m)^vendor_id\s*:\s*(\S+)', f.read()))
        return True if platform.machine() == 'x86_64' and fabricants and fabricants <= {'GenuineIntel', 'AuthenticAMD'} else None
    if sys.platform == 'win32':
        return True if os.environ.get('PROCESSOR_ARCHITECTURE') == 'AMD64' and re.search('GenuineIntel|AuthenticAMD', os.environ.get('PROCESSOR_IDENTIFIER', '')) else None


@pytest.mark.skipif(not vrai_pc(), reason='pas un PC ordinaire sous Windows ou Linux')
def test_ce_pc_est_reconnu(monkeypatch):
    """Une faute dans la lecture de la machine ferait que le noyau se refuse partout. Tous les autres essais, eux, se sautent quand il se refuse : la suite resterait verte. Celui-ci échoue."""
    monkeypatch.delattr(R.outils, 'vu', raising=False)
    assert R.controler_machine() is None
    systeme, dit, su = R.lire_machine()
    assert systeme == sys.platform and dit.lower() in ('x86_64', 'amd64') and (su == 0x8664 if systeme == 'win32' else 'vendor_id' in su)


# ---- le bac n'a pas de porte vers la machine

def test_rien_ne_mene_hors_du_bac():
    """Le noyau sait aussi compiler pour la machine même, sans aucune protection : test_noyau_rust.py compare ainsi ses réponses à celles de la machine. Rien de ce qui reçoit le programme d'un inconnu ne doit
    pouvoir y mener : ni un réglage de compiler, ni un champ d'une preuve, ni un appel d'un autre fichier."""
    for f in R.compiler, R.rejouer, R.principal, R.Module.appeler, R.Module.essayer:
        assert 'natif' not in inspect.signature(f).parameters
    place = {'construire': 5, 'enveloppe': 0, 'lancer_rustc': 3, 'communs': 0, 'milieu': 1}      # où ces fonctions reçoivent « natif »
    racine, vus = os.path.dirname(os.path.dirname(NOYAU)), 0
    for haut in 'cosmos', 'wiki', 'juge':
        for d, dossiers, fichiers in os.walk(os.path.join(racine, haut)):
            dossiers[:] = [x for x in dossiers if x not in ('tests', '_venv', '__pycache__', 'node_modules')]
            for nom in fichiers:
                if nom.endswith('.py'):
                    with open(os.path.join(d, nom), encoding='utf-8') as f:
                        t = f.read()
                    for x in ast.walk(ast.parse(t)) if 'rust_noyau' in t or nom == 'rust_noyau.py' else ():
                        if isinstance(x, ast.Call):
                            qui = getattr(x.func, 'id', None) or getattr(x.func, 'attr', None)
                            for v in [k.value for k in x.keywords if k.arg == 'natif'] + (x.args[place[qui]:place[qui] + 1] if qui in place else []):                      # « natif » lui-même : passé d'une fonction à l'autre, depuis le « False » de compiler
                                vus += 1
                                assert isinstance(v, ast.Constant) and v.value is False or isinstance(v, ast.Name) and v.id == 'natif', (nom, x.lineno)
    assert vus > 5


# ---- la marque : elle nomme le noyau. Un fichier oublié, et deux noyaux différents porteraient la même : un calcul honnête passerait pour faux

COMPTES = 'rust_noyau.py', 'abaisser.py', 'compteur.py', 'enveloppe.rs', 'pont.py', 'cosmos.rs', 'decompresser.rs', 'edition.rs', '../module_a_part.py', '../ouvrier.py'


@pytest.fixture
def copie(tmp_path, monkeypatch):
    """Le dossier du noyau, copié là où l'on peut le changer, et un compilateur qu'on peut changer aussi. -> (dossier, ce que dit le compilateur)"""
    d = str(tmp_path / 'rust')
    shutil.copytree(os.path.join(NOYAU, 'rust'), d, ignore=shutil.ignore_patterns('__pycache__'))
    for nom in os.listdir(NOYAU):
        if nom.endswith('.py'):
            shutil.copy(os.path.join(NOYAU, nom), str(tmp_path))
    dit = ['rustc 1.93.0 (254b59607 2026-01-19)\nhost: x86_64-pc-windows-msvc\nrelease: 1.93.0\n', 'rustc 1.93.0, bibliothèque aaaa\n']
    monkeypatch.setattr(R, 'ICI', d)
    monkeypatch.setattr(R, 'outils', lambda: ('rustc', 'lld', ''.join(dit)))
    return d, dit


def ecrire(chemin, faire):
    with open(chemin, 'rb') as f:
        o = f.read()
    with open(chemin, 'wb') as f:
        f.write(faire(o))


@pytest.mark.parametrize('nom', COMPTES)
def test_chaque_fichier_compte_dans_la_marque(copie, nom):
    """Un octet de plus change la marque ; les fins de ligne d'un autre système, non."""
    f, avant = os.path.join(copie[0], nom), R.marque()
    ecrire(f, lambda o: o.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
    assert R.marque() == avant
    ecrire(f, lambda o: o + b'\n')
    assert R.marque() != avant


def test_ce_qui_ne_compte_pas_dans_la_marque(copie):
    """Ni le mode d'emploi, ni les autres fichiers du dossier, ni le système ; mais le compilateur et la bibliothèque, chacun."""
    d, dit = copie
    vues, autres = [R.marque()], [x for x in sorted(set(os.listdir(d)) - set(COMPTES)) if os.path.isfile(os.path.join(d, x))]
    assert 'LISEZMOI.md' in autres
    for nom in autres:
        ecrire(os.path.join(d, nom), lambda o: o + b'\n')
    dit[0] = dit[0].replace('x86_64-pc-windows-msvc', 'x86_64-unknown-linux-gnu')
    assert R.marque() == vues[0]
    for k, a, b in (0, '254b59607', '000000000'), (1, 'aaaa', 'bbbb'):
        dit[k] = dit[k].replace(a, b)
        vues.append(R.marque())
    assert len(set(vues)) == 3


def test_la_pile_des_programmes_compte_dans_la_marque(copie):
    """La pile laissée à un programme récursif est dans module_a_part.py : une autre, et il s'arrête ailleurs. Deux noyaux réglés autrement ne portent pas la même marque."""
    avant = R.marque()
    ecrire(os.path.join(copie[0], '..', 'module_a_part.py'), lambda o: o.replace(b'PILE_WASM = 48 << 20', b'PILE_WASM = 47 << 20'))
    assert R.marque() != avant


# ---- les bornes

def test_bornes_ecrites():
    """Aucun essai ne peut attendre une heure, ni remplir un disque : une borne multipliée par mille ne se verrait pas. La changer demande donc de la changer ici aussi, exprès."""
    bornes = {R: dict(PYTHON=(3, 11), DIT=16 << 20, CALCUL=20, MEMOIRE=2 << 30, ATTENTE=60, MARGE=(3, 2), MODULE=96 << 20, DISQUE=2 << 30, PILE=8 << 20, PREPARER=10 ** 12, EMBOITES=100, SUITE=1000),
              pont: dict(PLUS_LONGUE=64_000_000, FORFAIT=100_000, OCTETS=300 << 20, LECTURES=10_000), compteur: dict(SOUPLE=64, PAR_NS=4),
              module_a_part: dict(PILE_WASM=48 << 20, PILE_FIL=64 << 20, CALCUL=10, HORLOGE=300, ATTENTE=120, MEMOIRE=512 << 20, FILS=4)}
    for m, attendues in bornes.items():
        assert {n: getattr(m, n) for n in attendues} == attendues, m.__name__
    o = module_a_part.OUVRIER
    assert (o.calcul, o.horloge, o.attente) == (10, 300, 120)

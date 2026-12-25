# -*- coding: utf-8 -*-
"""La machine du lanceur, quand elle répond mal, quand elle est petite dans une grande, et quand la commande de la personne coûte quelque chose.

Aucun vrai « nvidia-smi », jamais : du_systeme mène à un faux, posé par l'essai. Aucun vrai conteneur, aucun vrai Linux : leurs textes."""
import io
import json
import os
import re
import sys
import threading
import time

import pytest

import test_lanceur as base
from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_mutations_session import FIN, POIDS, jetons
from test_lanceur_plusieurs import ADAPTATIF, EN_LIGNE, GRAND, PART, attendre, en_marche, equipe, jamais, ouvriers  # noqa: F401
from test_lanceur_session import depot, donner, pret  # noqa: F401
import agents
import ressources
import session

GO = ressources.GO
BON = 'NVIDIA GeForce RTX 3080, 10240, 8704'
CARTE = {'nom': 'NVIDIA GeForce RTX 3080', 'memoire': 10.0, 'libre': 8.5}


# ================================================================ une commande qui coûte reste seule
SIENNE = {'cle': 'autre:mien', 'famille': 'autre', 'plusieurs': True}


def test_a_plusieurs_seulement_si_rien_n_est_a_payer():
    """« payant » vrai, absent, ou écrit de travers : un seul agent. Il se compte en minutes, et chaque agent les prend toutes."""
    c = lambda **k: ressources.combien(PART(1.0), GRAND, (), dict(SIENNE, **k))
    assert c() == (1, 'agent') and all(c(payant=x) == (1, 'agent') for x in (True, None, 0, '', 'false', 'non', [], 1))
    assert c(payant=False)[0] > 1 and c(payant=False, plusieurs=1) == c(payant=False, plusieurs=None) == (1, 'agent')
    assert ressources.un_seul(dict(EN_LIGNE, payant=True)) is None      # un outil officiel a son propre compte : sa règle est ailleurs


@pytest.mark.parametrize('plus, ensemble', [({'payant': True}, 1), ({}, 1), ({'payant': False}, 3)], ids=['payante', 'on ne sait pas', 'gratuite'])
def test_les_minutes_payantes_ne_se_paient_qu_une_fois(tmp_path, depot, ouvriers, monkeypatch, plus, ensemble):  # noqa: F811
    """Le vrai lanceur, le fichier de la personne, son accord pour des minutes : un agent si cela peut coûter, plusieurs sinon."""
    L = pret(tmp_path, autre=dict({'nom': 'x', 'lancer': ['mon-agent'], 'ecoute': True, 'plusieurs': True}, **plus))
    monkeypatch.setattr(L.machine, 'mesurer', lambda: dict(GRAND, coeurs=3))
    L.couts = {'secondes': {'controle': 1, 'relecture': 1}}
    L.regler('puissance', PART(1.0))
    donner(L, 'minutes', 5, attendre=None, agents=8)
    try:
        attendre(lambda: len(ouvriers) == ensemble)
        jamais(lambda: len(ouvriers) > ensemble, 0.9)
        assert L.etat['session']['limite'] == ('coeurs' if ensemble == 3 else 'agent')
    finally:
        L.agir('arreter', {})
        L.fil.join(30)
    base.au_repos()


def test_la_notice_dit_plusieurs():
    t = open(os.path.join(os.path.dirname(la.__file__), 'BRANCHER.md'), encoding='utf-8').read()
    ligne = re.search(r'(?m)^\| `plusieurs` \| (.*)$', t)[1]
    assert '`true`' in ligne and '`"payant": false`' in ligne and 'un seul agent' in ligne.rsplit('|', 2)[1]


# ================================================================ la carte graphique : le programme du système, et lui seul
def faux(dossier, code, nom='nvidia-smi'):
    """Un faux programme de ce nom : un petit script Python, que son environnement ne peut pas détourner. Rend son adresse."""
    os.makedirs(str(dossier), exist_ok=True)
    (dossier / (nom + '.py')).write_text(code, encoding='utf-8')
    if sys.platform == 'win32':
        c = dossier / (nom + '.cmd')
        c.write_text('@"%s" -I -B "%s" %%*\n' % (sys.executable, dossier / (nom + '.py')), encoding='utf-8')
    else:
        c = dossier / nom
        c.write_text('#!/bin/sh\nexec "%s" -I -B "%s" "$@"\n' % (sys.executable, dossier / (nom + '.py')), encoding='utf-8')
        c.chmod(0o755)
    return str(c)


@pytest.fixture
def systeme(monkeypatch, tmp_path):
    """systeme(code) : le « nvidia-smi » du système est ce faux-là ; sans code, il n'y en a pas. COSMOS_LOCAUX enlevée, comme chez la personne : elle interdit tout programme de la machine."""
    vrai, la_, demandes = agents.du_systeme, [str(tmp_path / 'systeme' / 'aucun')], []
    monkeypatch.delenv('COSMOS_LOCAUX')
    monkeypatch.setattr(agents, 'du_systeme', lambda nom: vrai(nom) if nom != 'nvidia-smi.exe' else demandes.append(nom) or la_[0])
    if sys.platform != 'win32':
        monkeypatch.setattr(ressources, 'NVIDIA', la_[0])

    def poser(code=None):
        if code:
            la_[0] = faux(tmp_path / 'systeme', code)
            if sys.platform != 'win32':
                monkeypatch.setattr(ressources, 'NVIDIA', la_[0])
        return la_[0]
    poser.demandes = demandes
    return poser


@pytest.fixture
def accueil(monkeypatch, tmp_path):
    """accueil() : le lanceur suit sa machine dans un fil ; à la fin de l'essai, tout est arrêté."""
    fils = []
    monkeypatch.setattr(ressources.Machine, 'mesurer', lambda self: dict(GRAND))
    monkeypatch.setattr(ressources, 'RELIRE', 25)               # ce qui se voit avant n'a pas attendu le regard suivant

    def ouvrir():
        L = la.Lanceur(str(tmp_path / 'd'))
        f = threading.Thread(target=L.suivre_la_machine, daemon=True)
        fils.append((L, f))
        f.start()
        return L
    yield ouvrir
    for L, f in fils:
        L.arreter()
        f.join(10)
        assert not f.is_alive()
    for f in [f for f in threading.enumerate() if f.name == 'carte']:
        f.join(20)
        assert not f.is_alive()


def test_jamais_celle_du_chemin(systeme, accueil, monkeypatch, tmp_path):
    """Un dossier du chemin ouvert à tous, un « nvidia-smi » posé dedans : il ne part pas."""
    faux(tmp_path / 'commun', 'open(%r, "w").write("lancé"); print(%r)' % (str(tmp_path / 'vu'), BON))
    monkeypatch.setenv('PATH', str(tmp_path / 'commun'))
    assert agents.places('nvidia-smi') and ressources.nvidia() == []      # il est bien là où l'ancien le prenait
    L = accueil()
    attendre(lambda: L.etat['machine']['phase'] == 'lu')
    jamais(lambda: (tmp_path / 'vu').exists() or L.etat['machine']['carte'], 1.5)
    c = systeme('print(%r)' % BON)
    assert ressources.nvidia() == [c] and (sys.platform != 'win32' or set(systeme.demandes) == {'nvidia-smi.exe'})


def test_dans_un_essai_rien_de_cette_machine(systeme, monkeypatch):
    """COSMOS_LOCAUX, posée par tous les essais du lanceur : le vrai programme de cette machine ne part jamais."""
    systeme('print(%r)' % BON)
    monkeypatch.setenv('COSMOS_LOCAUX', '')
    assert ressources.nvidia() == []


def test_l_adresse_ailleurs_que_sous_windows():
    assert ressources.NVIDIA == '/usr/bin/nvidia-smi'


def test_elle_se_montre_et_ne_recoit_aucune_cle(systeme, accueil, monkeypatch, tmp_path):
    """Le vrai chemin, avec un faux programme : il est lancé une fois, sans rien de la personne, et l'accueil montre sa réponse sans attendre le regard suivant, même sans page."""
    secrets = {'ANTHROPIC_API_KEY': 'secret-1', 'OPENAI_API_KEY': 'secret-2', 'GH_TOKEN': 'secret-3', 'HF_TOKEN': 'secret-4', 'MON_MOT_DE_PASSE': 'secret-5', 'PYTHONPATH': 'secret-6', 'LD_PRELOAD': '', 'une_cle': 'secret-7'}
    for k, v in secrets.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv('PATH', os.pathsep.join([str(tmp_path / 'faux'), 'secret-8']))
    systeme('import json, os, sys; open(%r, "a").write(json.dumps([sys.argv[1:], os.getcwd(), dict(os.environ)]) + "\\n"); print(%r)' % (str(tmp_path / 'vu'), BON))
    L = accueil()
    attendre(lambda: (L.etat['machine'].get('carte') or {}) == CARTE, 15)
    L.regard.set()
    time.sleep(0.5)
    ligne, = (tmp_path / 'vu').read_text(encoding='utf-8').splitlines()
    mots, ici, env = json.loads(ligne)
    assert mots[0].startswith('--query-gpu=') and os.path.samefile(ici, L.vide)
    assert 'secret' not in json.dumps(env) and not {k.upper() for k in secrets} & {k.upper() for k in env}


def test_la_machine_d_abord(systeme, accueil, monkeypatch):
    """Tant que la carte se tait, l'accueil a déjà tout le reste ; et rien ne la cherche avant que la machine soit montrée."""
    systeme('pass')
    suite, vus, L = threading.Event(), [], None

    def lente(programmes, demander):
        vus.append((L.etat['machine']['phase'], threading.current_thread().name))
        suite.wait(30)
        return CARTE
    monkeypatch.setattr(ressources, 'carte', lente)
    depart, lues = threading.Event(), []
    monkeypatch.setattr(ressources.Machine, 'mesurer', lambda self: depart.wait(30) and lues.append(1) or dict(GRAND, libre=(24 - 4 * (len(lues) - 1)) * GO))
    L = accueil()
    time.sleep(0.3)
    assert not vus
    depart.set()
    attendre(lambda: vus)
    assert vus == [('lu', 'carte')] and L.etat['machine']['carte'] is None and L.etat['machine']['libre'] == 24.0
    L.pages = 1
    L.regard.set()                                              # un autre agent, une page : la machine est relue sans l'attendre, et la carte n'est pas redemandée
    attendre(lambda: L.etat['machine']['libre'] == 20.0, 5)
    assert L.etat['machine']['carte'] is None
    suite.set()
    attendre(lambda: L.etat['machine']['carte'] == CARTE, 5)
    assert len(vus) == 1


def test_une_carte_en_panne_ne_dit_rien(systeme, accueil, monkeypatch):
    """Quoi qu'il arrive de ce côté, l'accueil garde le reste, et aucune erreur ne sort."""
    systeme('pass')

    def casse(*a):
        raise RuntimeError('rien')
    monkeypatch.setattr(ressources, 'carte', casse)
    fautes = []
    monkeypatch.setattr(threading, 'excepthook', fautes.append)
    L = accueil()
    attendre(lambda: L.etat['machine']['phase'] == 'lu')
    time.sleep(0.4)
    assert not fautes and L.etat['machine']['phase'] == 'lu' and L.etat['machine']['carte'] is None and L.etat['cosmos'] == {'phase': 'cherche'}


def test_muette_elle_est_coupee(systeme, tmp_path):
    """Deux secondes, pas une minute."""
    assert ressources.CARTE_DUREE == 2
    c, t = systeme('import time; time.sleep(600)'), time.monotonic()
    assert ressources.demander_la_carte([c], str(tmp_path)) == (None, '') and 1.5 < time.monotonic() - t < 8


@pytest.mark.parametrize('fin', ['', 'raise SystemExit', 'import time; time.sleep(600)'], ids=['sort', 'sort vite', 'reste'])
def test_bavarde_elle_est_coupee(systeme, tmp_path, fin):
    """Quatre millions d'espaces, puis une bonne réponse : on en lit 4 Ko, et chercher dedans ne fige rien."""
    c, t = systeme('import sys\ntry:\n    sys.stdout.write(" " * 4000000 + %r); sys.stdout.flush()\nexcept OSError: pass\n%s' % (BON, fin)), time.monotonic()
    _, texte = ressources.demander_la_carte([c], str(tmp_path))
    assert texte == ' ' * 4096 and time.monotonic() - t < 8
    t = time.perf_counter()
    assert ressources.carte([c], lambda c: (0, texte)) is None and time.perf_counter() - t < 0.2


# ================================================================ une mesure inattendue n'arrête rien
MEM = 'MemTotal:       16314572 kB\nMemFree:          812340 kB\nMemAvailable:    9123456 kB\n'
CPU = 'cpu  1000 20 300 8000 100 5 6 7 500 0\n'


@pytest.fixture
def linux(monkeypatch):
    """linux(textes) : une machine Linux de 64 cœurs dont les fichiers disent cela. Un texte peut être une fonction ; un fichier absent l'est vraiment."""
    def machine(textes, coeurs=64):
        def ouvrir(chemin, *a, **k):
            if chemin not in textes:
                raise FileNotFoundError(chemin)
            t = textes[chemin]
            return io.StringIO(t() if callable(t) else t)
        monkeypatch.setattr(ressources, 'open', ouvrir, raising=False)
        monkeypatch.setattr(os, 'sched_getaffinity', lambda p: set(range(coeurs)), raising=False)
        monkeypatch.setattr(os, 'cpu_count', lambda: coeurs)
        monkeypatch.setattr(ressources, 'ECHANTILLON', 0.01)
        return ressources.Machine('linux')
    return machine


def temps(oisif=1.0):
    """/proc/stat, regard après regard : cette part du temps, rien ne tourne."""
    n = [0]

    def dire():
        n[0] += 1000
        return 'cpu  %d 0 0 %d 0 0 0 0 0 0\n' % (n[0] * (1 - oisif), n[0] * oisif)
    return dire


@pytest.mark.parametrize('mem, cpu', [(MEM, 'cpu 1000 20 300 8000\n'), (MEM, 'cpu 5\n'), (MEM, 'cpu \n'), (MEM, ''), ('', CPU), ('MemTotal: %s kB\nMemAvailable: %s kB\n' % ('9' * 400, '9' * 400), temps())],
                         ids=['quatre colonnes', 'une colonne', 'aucune', 'stat vide', 'meminfo vide', 'nombre géant'])
def test_un_texte_inattendu_c_est_un_agent(linux, mem, cpu):
    M = linux({'/proc/meminfo': mem, '/proc/stat': cpu})
    assert M.mesurer() is None and M.permis(PART(1.0), (), EN_LIGNE) == M.permis(ADAPTATIF, (), EN_LIGNE) == (1, 'mesure')


@pytest.mark.parametrize('faute', [IndexError, OverflowError, ZeroDivisionError, RuntimeError, MemoryError, RecursionError, AssertionError])
def test_aucune_erreur_ne_sort_de_la_mesure(linux, monkeypatch, faute):
    M = linux({'/proc/meminfo': MEM, '/proc/stat': temps()})
    assert M.mesurer()['coeurs'] == 64

    def casse(*a):
        raise faute('rien')
    for ou in ('_linux', 'coeurs', '_temps_linux'):
        with monkeypatch.context() as m:
            m.setattr(ressources, ou, casse)
            assert ressources.Machine('linux').mesurer() is None, ou      # une neuve : l'autre se souvient de son dernier regard


def test_la_mesure_tombe_en_route_personne_n_est_coupe(depot, tmp_path, ouvriers, linux):  # noqa: F811
    """Trois agents travaillent, et /proc/stat perd des colonnes. Ils finissent, la session continue à un agent, et dit pourquoi."""
    textes = {'/proc/meminfo': MEM, '/proc/stat': temps()}
    M = linux(textes, coeurs=3)
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), lambda ages: M.permis(PART(1.0), ages, EN_LIGNE), couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        textes['/proc/stat'] = 'cpu 5\n'
        attendre(lambda: (S.ecran['permis'], S.ecran['limite']) == (1, 'mesure'))
        jamais(lambda: any(o.dits or o.fini for o in ouvriers) or S.raison or not f.is_alive())
        for o in ouvriers[:3]:
            o.dire(jetons(10), FIN)
        attendre(lambda: len(ouvriers) == 4)
        jamais(lambda: len(ouvriers) > 4 or S.raison, 0.6)


# ================================================================ un petit morceau d'une grande machine
C = '/sys/fs/cgroup/'
HOTE = {'/proc/meminfo': 'MemTotal: 268435456 kB\nMemAvailable: 230000000 kB\n'}      # 256 Go


def mesure(linux, oisif=1.0, **textes):
    return linux(dict(HOTE, **{'/proc/stat': temps(oisif)}, **{C + k.replace('__', '/').replace('_POINT_', '.'): v for k, v in textes.items()})).mesurer()


V2 = lambda memoire='max\n', cpu='max 100000\n', **k: dict({'memory_POINT_max': memoire, 'cpu_POINT_max': cpu}, **k)
V1 = lambda memoire='9223372036854771712\n', temps='-1\n', sur='100000\n': {'memory__memory_POINT_limit_in_bytes': memoire, 'cpu__cpu_POINT_cfs_quota_us': temps, 'cpu__cpu_POINT_cfs_period_us': sur}
TOUTE = {'coeurs': 64, 'memoire': 256 * GO, 'libre': 230000000 * 1024, 'oisif': 1.0}


@pytest.mark.parametrize('textes', [V2('2147483648\n', '100000 100000\n'), V1('2147483648\n', '100000\n')], ids=['version 2', 'version 1'])
def test_un_conteneur_d_un_coeur_et_deux_go(linux, textes):
    """« docker run --cpus=1 -m 2g », sur 64 cœurs et 256 Go : c'était vingt agents."""
    assert mesure(linux) == TOUTE
    m = mesure(linux, **textes)
    assert m == {'coeurs': 1, 'memoire': 2 * GO, 'libre': 2 * GO, 'oisif': 1.0}
    assert ressources.combien(PART(1.0), m, (), EN_LIGNE)[0] == 1 and ressources.combien(ADAPTATIF, m, (), EN_LIGNE)[0] <= 1
    assert ressources.combien(ADAPTATIF, TOUTE, (), EN_LIGNE) == (20, 'plafond')


@pytest.mark.parametrize('textes', [{}, V2(), V1(), V2('', ''), V2('abc\n', 'abc def\n'), V2('\x00\ufffd', '100000\n'), V2('0\n', '0 0\n'), V2('-1\n', '-1 100000\n'), V2(cpu='100000 0\n'), V1(sur=''), V1('?', '?', '?'),
                                    V2('%d\n' % 2 ** 50, '99999999 1000\n')],
                         ids=['pas de limite', 'max', 'max, version 1', 'vides', 'des mots', 'illisibles', 'zéros', 'négatifs', 'sur zéro', 'coupé', 'faux, version 1', 'plus que la machine'])
def test_illisible_ou_sans_limite_c_est_la_mesure_d_avant(linux, textes):
    assert mesure(linux, **textes) == TOUTE


@pytest.mark.parametrize('dit, coeurs', [('50000 100000\n', 1), ('150000 100000\n', 1), ('250000 100000\n', 2), ('400000 100000\n', 4), ('800000 50000\n', 16)])
def test_les_coeurs_permis(linux, dit, coeurs):
    m = mesure(linux, **V2(cpu=dit))
    assert m['coeurs'] == coeurs and m['memoire'] == TOUTE['memoire']


def test_ce_que_le_conteneur_a_deja_pris(linux):
    """Huit Go permis, six pris, dont deux de fichiers relus, que le système rend à qui en demande : quatre de libres. Et jamais moins que rien."""
    v2 = lambda pris, relus: V2('%d\n' % (8 * GO), memory_POINT_current='%d\n' % pris, memory_POINT_stat='anon 5\nfile 9\ninactive_anon 7\ninactive_file %d\nactive_file 3\n' % relus)
    assert mesure(linux, **v2(6 * GO, 2 * GO))['libre'] == 4 * GO and mesure(linux, **v2(9 * GO, 0))['libre'] == 0 and mesure(linux, **v2(GO, 2 * GO))['libre'] == 8 * GO
    v1 = dict(V1('%d\n' % (8 * GO)), memory__memory_POINT_usage_in_bytes='%d\n' % (6 * GO), memory__memory_POINT_stat='inactive_file 1\ntotal_inactive_file %d\n' % (2 * GO))
    assert mesure(linux, **v1)['libre'] == 4 * GO


def test_la_place_libre_de_la_grande_compte_pour_la_petite(linux):
    """La machine entière est à moitié prise : 32 cœurs libres. Le conteneur, qui en a deux, peut prendre ses deux ; pas la moitié. Prise à 99 %, il ne reste pas de quoi."""
    assert mesure(linux, 0.5)['oisif'] == pytest.approx(0.5)
    assert mesure(linux, 0.5, **V2(cpu='200000 100000\n'))['oisif'] == 1.0
    assert mesure(linux, 0.01, **V2(cpu='200000 100000\n'))['oisif'] == pytest.approx(0.32)

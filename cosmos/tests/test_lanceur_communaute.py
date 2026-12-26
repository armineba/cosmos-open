# -*- coding: utf-8 -*-
"""La page « Communauté » du lanceur (cosmos/lanceur/communaute.py) : ce qui se calcule ici, le seul nombre qui se lit chez GitHub, et le travail que J'Y VAIS prépare.

GitHub est faux (lanceur/essais/faux.py) : « gh api » y joue le vrai texte de nos filtres sur des tickets écrits ici."""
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

from test_lanceur import Fenetre, au_repos, la, sans_agent  # noqa: F401
from test_lanceur_session import appels, depot, donner, pret, recu  # noqa: F401
import agents
import communaute as co
import droits
import faux
import session

NODE = shutil.which('node')                                    # avant qu'un essai change le chemin
RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAGE = os.path.join(RACINE, 'cosmos', 'lanceur', 'page')
DEPOT_LU, BON = 'une-equipe/le-cosmos', 'Wiki : problématique, contrôle, prob-0123456789'
HOSTILE = '<script>alert(1)</script> "; rm -rf / \t\n {{7*7}} ${x} é\u202e'


def ticket(n, age, compte, titre=BON, verrou=True, **k):
    """Un ticket tel que GitHub le donne, né il y a « age » secondes."""
    return dict({'number': n, 'age': age, 'locked': verrou, 'title': titre, 'body': HOSTILE, 'user': {'login': 'compte-%s' % compte, 'id': compte, 'type': 'User'}}, **k)


def reponse(n, age, corps=co.VERDICT + '\nTout est bon.', qui=co.MACHINE, genre='Bot', touche=30):
    return {'touche': touche, 'issue_url': 'https://api.github.com/repos/%s/issues/%d' % (DEPOT_LU, n), 'age': age, 'body': corps, 'user': {'login': qui, 'id': 5, 'type': genre}}


def relie(tmp_path, source=DEPOT_LU, **gh):
    """Un lanceur dont la personne est reliée à GitHub."""
    faux.poser(str(tmp_path / 'faux'), {'gh': dict({'compte': 'Une-Personne'}, **gh)})
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.source = source
    L.regarder_github()
    return L


def lus(tmp_path):
    f = tmp_path / 'faux' / 'appels.txt'
    return [a for a in map(json.loads, f.read_text(encoding='utf-8').splitlines()) if a[2:3] == ['api']] if f.exists() else []


def garde(tmp_path):
    f = tmp_path / 'donnees' / 'lanceur' / 'communaute.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else None


@pytest.fixture
def horloge(monkeypatch):
    """Avance l'heure du lanceur ; le faux GitHub garde la vraie."""
    vraie, plus = time.time, [0]
    monkeypatch.setattr(time, 'time', lambda: vraie() + plus[0])
    return plus


# ================================================================ les actifs dans l'heure : ce qui est demandé
def test_deux_lectures_et_jamais_un_envoi(tmp_path, depot):  # noqa: F811
    """Deux adresses fixes, du dépôt écrit dans edition.json. Des champs sans « --method GET », et « gh » en ferait un ticket."""
    L = relie(tmp_path, tickets=[ticket(1, 60, 7)])
    L.reglages = dict(L.reglages, depot='un-inconnu/autre')    # ce que la personne a écrit pour ses envois n'est pas une adresse à lire
    L.regarder_actifs()
    a = lus(tmp_path)
    assert [x[2:8] for x in a] == [['api', '--method', 'GET', '--hostname', 'github.com', 'repos/%s/%s' % (DEPOT_LU, ou)] for ou in ('issues', 'issues/comments')]
    assert all(os.path.normcase(x[1]) == os.path.normcase(L.vide) for x in a)
    champs = [[y for x, y in zip(b, b[1:]) if x == '-f'] for b in a]
    assert champs[0] == champs[1] and champs[0][:4] == ['state=all', 'sort=created', 'direction=desc', 'per_page=100'] and re.fullmatch(r'since=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', champs[0][4]) and len(champs[0]) == 5
    assert not any('"' in y for x in a for y in x)             # un guillemet se lirait de travers à travers un fichier .cmd
    assert L.etat['actifs'] == {'nombre': 1, 'genre': 'juste', 'lu': pytest.approx(time.time(), abs=60), 'vieux': False}


@pytest.mark.parametrize('cas', ['absent', 'retiré depuis', 'pas relié', 'pas de dépôt', 'panne'])
def test_sans_github_rien_n_est_demande(tmp_path, depot, cas):  # noqa: F811
    L = relie(tmp_path, source=None if cas == 'pas de dépôt' else DEPOT_LU, tickets=[ticket(1, 60, 7)], **({'compte': None} if cas == 'pas relié' else {}))
    if cas in ('absent', 'retiré depuis'):
        for f in list((tmp_path / 'faux').glob('gh*')):
            f.unlink()
        if cas == 'absent':
            L.regarder_github()
    if cas == 'panne':
        L.poser('github', phase='refus')
    L.regarder_actifs()
    assert L.etat['actifs'] == {} and not lus(tmp_path) and garde(tmp_path) is None


def test_rien_n_est_lu_hors_de_la_page(tmp_path, depot):  # noqa: F811
    """Le lanceur ouvert, et même la page calculée : aucune lecture. Seule la page ouverte la demande (essai de la page, plus bas)."""
    L = relie(tmp_path, tickets=[ticket(1, 60, 7)])
    L.demarrer()
    au_repos(30)
    L.regarder_communaute()
    assert L.etat['communaute']['phase'] == 'pret' and not lus(tmp_path)
    with Fenetre(L) as x:                                      # et la page qui s'ouvre, elle, lance les deux
        assert x.agir({'action': 'communaute'})[0] == 200
        au_repos(30)
        assert len(lus(tmp_path)) == 2 and L.etat['actifs']['nombre'] == 1


def test_une_lecture_en_dix_minutes(tmp_path, depot, horloge):  # noqa: F811
    L = relie(tmp_path, tickets=[ticket(1, 60, 7)])
    fils = [threading.Thread(target=L.regarder_actifs) for _ in range(5)]      # la page s'ouvre, se ferme, se rouvre : un seul lecteur
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert len(lus(tmp_path)) == 2
    for plus, combien in ((590, 2), (601, 4), (601, 4)):
        horloge[0] = plus
        L.regarder_actifs()
        assert len(lus(tmp_path)) == combien, plus
    L2 = relie(tmp_path, tickets=[])                           # refermé, rouvert : la même attente
    L2.regarder_actifs()
    assert len(lus(tmp_path)) == 4 and L2.etat['actifs']['nombre'] == 1


@pytest.mark.parametrize('panne', [403, 429, 404, 500, 'geant', 'abime', 'coupe', 'lent', {'issues/comments': 403}], ids=str)
def test_un_refus_et_une_heure_de_silence(tmp_path, depot, horloge, monkeypatch, panne):  # noqa: F811
    """Le dernier nombre reste, avec son heure ; plus rien n'est demandé pendant une heure, même par un lanceur rouvert."""
    L = relie(tmp_path, tickets=[ticket(1, 60, 7), ticket(2, 60, 8)])
    L.regarder_actifs()
    avant = L.etat['actifs']
    assert avant['nombre'] == 2 and not avant['vieux'] and len(lus(tmp_path)) == 2
    if panne == 'lent':
        monkeypatch.setattr(co, 'DUREE', 2)
    horloge[0] = 700
    L = relie(tmp_path, tickets=[ticket(1, 60, 7)], api=panne)
    debut = time.monotonic()
    L.regarder_actifs()
    assert time.monotonic() - debut < 25 and L.etat['actifs'] == dict(avant, vieux=True)
    n = 4 if isinstance(panne, dict) else 3                    # la première refusée, la seconde ne part pas
    assert len(lus(tmp_path)) == n
    for plus in (701, 1400, 700 + 3590):
        horloge[0] = plus
        L.regarder_actifs()
        L = relie(tmp_path, tickets=[], api=None)
        L.regarder_actifs()
        assert len(lus(tmp_path)) == n and L.etat['actifs']['nombre'] == 2, plus
    horloge[0] = 700 + 3610
    L.regarder_actifs()
    assert len(lus(tmp_path)) == n + 2 and L.etat['actifs'] == dict(nombre=0, genre='juste', lu=L.etat['actifs']['lu'], vieux=False) and L.etat['actifs']['lu'] > avant['lu']


@pytest.mark.parametrize('cas', ['geant', 'abime', 'coupe', 'heure', 'lent', 404, 500, 401, 403, 429])
def test_une_lecture_ratee_ne_fait_taire_que_cette_page(tmp_path, depot, horloge, monkeypatch, cas):  # noqa: F811
    """Incomprise, coupée, 404, 500 : les envois et le tableau ne se taisent pas. Cette page, elle, attend une heure. Un vrai refus fait taire tout le monde."""
    monkeypatch.setattr(co, 'DUREE', 2 if cas == 'lent' else co.DUREE)
    debut = horloge[0] = -600 if cas == 'heure' else 0
    L = relie(tmp_path, tickets=[ticket(1, 30, 7)], api=None if cas == 'heure' else cas)
    L.regarder_actifs()
    n = len(lus(tmp_path))
    assert n and L.etat['actifs'] == {} and bool(L.memoire.repos.jusqu_a(DEPOT_LU)) == (cas in (401, 403, 429))
    horloge[0] = debut + 3500
    L.regarder_actifs()
    assert len(lus(tmp_path)) == n


def test_ce_que_gh_dit_de_sa_panne_se_lit_a_part(tmp_path):
    """Un titre de ticket ne passe pas pour un refus : quand la commande rate, sa réponse est jetée. Quand elle réussit, ce qu'elle dit à côté ne la gâche pas ; et elle peut en dire beaucoup sans se bloquer."""
    dire = lambda code: agents.demander([sys.executable, '-c', 'import sys; ' + code], str(tmp_path), 20, erreurs='a_part')
    assert dire('print("HTTP 403"); sys.exit(1)') == (1, '')
    assert dire('sys.stderr.write("HTTP 403"); print("bon", end="")') == (0, 'bon')
    code, texte = dire('sys.stderr.write("x" * 3000000 + "gh: HTTP 403"); sys.exit(4)')
    assert code == 4 and texte.endswith('xgh: HTTP 403') and len(texte) <= 8192


@pytest.mark.parametrize('texte, refus', [
    ('gh: API rate limit exceeded for user ID 1. (HTTP 403)', True), ('gh: Bad credentials (HTTP 401)\nTry authenticating with:  gh auth login', True), ('GraphQL: API rate limit already exceeded for user ID 1.', True),
    ('To get started with GitHub CLI, please run:  gh auth login', True), ('You have exceeded a secondary rate limit', True), ('gh: HTTP 429', True), ('gh: Not Found (HTTP 404)', False), ('gh: Issues are disabled for this repo (HTTP 410)', False),
    ('gh: HTTP 502', False), ('error connecting to api.github.com\ncheck your internet connection or https://githubstatus.com', False), ('', False)])
def test_un_refus_dit_par_gh_se_reconnait(texte, refus):
    """Les phrases sont recopiées de mémoire : aucun vrai « gh » n'a été interrogé ici."""
    assert co.dit_non(1, texte) == refus and not co.dit_non(0, texte) and not co.dit_non(None, texte)


def test_un_lanceur_ferme_au_milieu_se_repose_aussi(tmp_path, depot, monkeypatch):  # noqa: F811
    """Le repos est écrit avant de demander. S'il ne peut pas l'être, rien n'est demandé : rouvrir le lanceur redemanderait à chaque fois. C'est notre disque, pas GitHub : les envois ne se taisent pas."""
    L, vus = relie(tmp_path), []
    monkeypatch.setattr(agents, 'demander', lambda *a, **k: vus.append(garde(tmp_path)['pas_avant'] - time.time()) or (None, ''))
    L.regarder_actifs()
    assert len(vus) == 1 and vus[0] == pytest.approx(co.REPOS, abs=5)

    def plein(*a):
        raise OSError(28, 'plus de place')
    monkeypatch.setattr(co.os, 'replace', plein)
    L.memoire.tout = {}
    with pytest.raises(OSError):
        L.regarder_actifs()
    assert len(vus) == 1 and not L.memoire.repos.jusqu_a(DEPOT_LU)


def test_une_heure_qui_recule_ne_bloque_pas(tmp_path, depot):  # noqa: F811
    L = relie(tmp_path, tickets=[ticket(1, 60, 7)])
    L.memoire.garder(pas_avant=int(time.time()) + 90 * 86400)
    L.regarder_actifs()
    assert not lus(tmp_path) and garde(tmp_path)['pas_avant'] <= time.time() + co.REPOS
    L.memoire.garder(pas_avant=int(time.time()))
    L.regarder_actifs()
    assert len(lus(tmp_path)) == 2


# ================================================================ les actifs dans l'heure : ce qui compte
@pytest.mark.parametrize('nom, tickets, reponses, nombre', [
    ('rien', [], [], 0),
    ('un dépôt', [ticket(1, 60, 7)], [], 1),
    ('le même compte deux fois', [ticket(1, 60, 7), ticket(2, 90, 7), ticket(3, 99, 8)], [reponse(1, 30)], 2),
    ('pas verrouillé : le portier ne l\'a pas reconnu', [ticket(1, 60, 7, verrou=False)], [reponse(1, 30)], 0),
    ('fermé par le portier', [ticket(1, 60, 7, 'Fermé : ce n\'est pas un colis de l\'outil')], [], 0),
    ('titres d\'inconnus', [ticket(k, 60, k, t) for k, t in enumerate((HOSTILE, 'x' * 60_000, '', BON + ' <b>', ' ' + BON, 'Wiki : bonjour, prob-0123456789', 'Wiki : contrôle, prob-012345678', 'Wiki : contrôle, prob-0123456789 et la suite', 'wiki : contrôle, prob-0123456789'), 1)], [], 0),
    ('les titres de l\'outil', [ticket(k, 60, k, t) for k, t in enumerate(('Wiki : démenti, prob-' + 'a' * 32, 'Wiki : relecture, lot-0123456789', 'Wiki : contrôle, plan de test, rejeu, tentative, réservation', 'Wiki : réservation, prob-0123456789'), 1)], [], 4),
    ('une demande de fusion', [ticket(1, 60, 7, pull_request={'url': 'x'})], [], 0),
    ('un ancien ticket, jugé dans l\'heure', [ticket(1, 9000, 7, touche=60)], [reponse(1, 60)], 1),
    ('un ancien ticket, touché dans l\'heure par le portier', [ticket(1, 9000, 7, touche=60)], [reponse(1, 60, '<!-- cosmos-inscription v1 -->')], 0),
    ('un ancien verdict', [ticket(1, 9000, 7, touche=60)], [reponse(1, 8000)], 0),
    ('un inconnu qui imite la machine', [ticket(1, 9000, 7, touche=60)], [reponse(1, 60, qui='github-actions'), reponse(1, 60, genre='User'), reponse(1, 60, 'Voici : ' + co.VERDICT)], 0),
    ('un verdict sur un ticket qui n\'est pas là', [], [reponse(1, 60)], 0),
    ('un compte effacé', [ticket(1, 60, 7, user=None)], [], 0)], ids=lambda x: x if isinstance(x, str) else '')
def test_qui_compte(tmp_path, depot, nom, tickets, reponses, nombre):  # noqa: F811
    L = relie(tmp_path, tickets=tickets, reponses=reponses)
    L.regarder_actifs()
    assert L.etat['actifs'].get('nombre') == nombre and len(lus(tmp_path)) == 2, nom


@pytest.mark.parametrize('lien', co.ECRIVENT)
def test_qui_peut_ecrire_dans_le_depot_est_actif_sans_verrou(tmp_path, depot, lien):  # noqa: F811
    """Le portier ne touche pas à ses tickets, il ne les verrouille donc pas : un dépôt neuf compte, et un ancien jugé dans l'heure aussi. Ni une demande de fusion, ni un ticket écrit à la main. Le mot de GitHub reste ici."""
    k = {'verrou': False, 'author_association': lien}
    L = relie(tmp_path, tickets=[ticket(1, 60, 7, **k), ticket(2, 9000, 8, touche=60, **k), ticket(3, 60, 9, pull_request={'url': 'x'}, **k), ticket(4, 60, 10, 'Une idée', **k), ticket(5, 9000, 11, touche=60, **k)], reponses=[reponse(2, 60)])
    L.regarder_actifs()
    assert L.etat['actifs']['nombre'] == 2 and lien not in L.attendre(0).decode('utf-8') and set(garde(tmp_path)) == {'nombre', 'genre', 'lu', 'pas_avant'} and lien not in json.dumps(garde(tmp_path))


@pytest.mark.parametrize('verrou, nombre', [(False, 1), (True, 11)])
def test_le_ticket_ouvert_d_un_inconnu_ne_compte_pas(tmp_path, depot, verrou, nombre):  # noqa: F811
    """Tout autre lien, inconnu, vide ou absent, ne donne aucun droit. Verrouillés, les mêmes comptent."""
    liens = ['NONE', 'CONTRIBUTOR', 'FIRST_TIMER', 'FIRST_TIME_CONTRIBUTOR', 'MANNEQUIN', 'OWNERS', 'CO_OWNER', '_', '', None]
    L = relie(tmp_path, tickets=[ticket(n, 60, n, verrou=verrou, author_association=x) for n, x in enumerate(liens, 1)] + [ticket(50, 60, 50)])
    L.regarder_actifs()
    assert L.etat['actifs']['nombre'] == nombre


def test_ecrire_owner_ne_rend_pas_actif(tmp_path, depot):  # noqa: F811
    """Le droit vient de GitHub, jamais de ce que l'auteur écrit : ni son titre, ni son texte, ni son nom de compte."""
    k = {'verrou': False, 'author_association': 'NONE'}
    L = relie(tmp_path, tickets=[ticket(1, 60, 1, 'OWNER', **k), ticket(2, 60, 2, BON + '\tOWNER', **k), ticket(3, 60, 3, BON + '\n4\t2026-12-24T10:00:00Z\ttrue\ttrue\ttrue\t4\tOWNER', **k), ticket(4, 60, 4, body='OWNER', **k),
                                 ticket(5, 60, 5, user={'login': 'OWNER', 'id': 5, 'type': 'User'}, **k), ticket(50, 60, 50)])
    L.regarder_actifs()
    assert L.etat['actifs']['nombre'] == 1


def test_le_lien_a_une_forme_stricte_et_peut_manquer(monkeypatch):
    """Des capitales et « _ », rien d'autre. Une ligne à l'ancienne forme, sans ce champ, se lit comme avant."""
    t, dit = 1_800_000_000, []
    le = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
    monkeypatch.setattr(agents, 'demander', lambda *a, **k: (0, '\n'.join((str(len(dit)), *dit)) + '\n'))
    ligne = lambda n, verrou, *lien: '\t'.join((str(n), le, verrou, 'true', 'true', str(n), *lien))
    lire = lambda *l: (dit.__setitem__(slice(None), l), co.compter(co._demander('gh', 'repos/a/b/issues', '.', co.TICKET, 'x', '.'), [], t)[0])[1]
    assert [lire(x) for x in (ligne(1, 'true'), ligne(2, 'false'), ligne(3, 'false', 'OWNER'), ligne(4, 'false', ''), ligne(5, 'true', ''))] == [1, 0, 1, 0, 1]
    for faux_lien in ('owner', 'OWNER ', 'OWNER,NONE', 'OWNER\tOWNER', '7'):
        with pytest.raises(co.Illisible):
            lire(ligne(1, 'true'), ligne(2, 'false', faux_lien))


def test_rien_de_ce_qu_un_inconnu_ecrit_n_arrive_a_la_page(tmp_path, depot):  # noqa: F811
    """Ni titre, ni texte, ni nom de compte : ni à l'écran, ni sur le disque."""
    L = relie(tmp_path, tickets=[ticket(1, 60, 4242, 'Wiki : contrôle, prob-0123456789'), ticket(2, 60, 5151, HOSTILE)], reponses=[reponse(1, 60, HOSTILE, 'mechant')])
    L.regarder_actifs()
    L.regarder_communaute()
    dit, disque = L.attendre(0).decode('utf-8'), (tmp_path / 'donnees' / 'lanceur' / 'communaute.json').read_text(encoding='utf-8')
    assert L.etat['actifs']['nombre'] == 1
    for x in ('script', '4242', '5151', 'mechant', 'compte-', 'rm -rf'):
        assert x not in dit and x not in disque, x
    assert 'Une-Personne' not in disque and set(json.loads(disque)) == {'lignes', 'visite', 'nombre', 'genre', 'lu', 'pas_avant'}


def test_une_heure_pile():
    """Soixante minutes pile comptent ; une seconde de plus, non. Une date en avance dit que l'heure de cet ordinateur est fausse : on ne sait plus ce qu'est « dans l'heure »."""
    t = 1_800_000_000
    le = lambda age: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t - age))
    T = lambda age, n='1', compte='7': (n, le(age), 'true', 'true', 'true', compte, None)
    assert [co.compter([T(x)], [], t)[0] for x in (0, 3600, 3601, -co.EN_AVANCE)] == [1, 1, 0, 1]
    assert [co.compter([T(9000)], [('1', le(x), 'true', 'true')], t)[0] for x in (3600, 3601)] == [1, 0]
    for mauvais in (le(-co.EN_AVANCE - 1), '2026-13-40T00:00:00Z'):
        with pytest.raises(ValueError):
            co.compter([('1', mauvais, 'true', 'true', 'true', '7', None)], [], t)


@pytest.mark.parametrize('comptes, combien, attendu', [(99, 99, (99, 'juste')), (100, 100, (100, 'plus')), (140, 140, (100, 'plus')), (40, 130, (40, 'moins'))])
def test_plus_de_cent(tmp_path, depot, comptes, combien, attendu):  # noqa: F811
    """Une page pleine : il y en a d'autres, qu'on ne va pas lire. « moins » : au moins autant."""
    L = relie(tmp_path, tickets=[ticket(n + 1, 60, n % comptes + 1) for n in range(combien)])
    L.regarder_actifs()
    assert (L.etat['actifs']['nombre'], L.etat['actifs']['genre']) == attendu


def test_trop_de_reponses_se_dit_aussi():
    t = 1_800_000_000
    le = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
    assert co.compter([('1', le, 'true', 'true', 'true', '7', None)], [('9', le, 'true', 'true')] * co.UNE_PAGE, t) == (1, 'moins')


@pytest.mark.parametrize('texte', ['', '1', '0\n1\t2026-12-24T10:00:00Z\ttrue\ttrue\ttrue\t7', '1\n<b>\t2026-12-24T10:00:00Z\ttrue\ttrue\ttrue\t7', '1\n1\thier\ttrue\ttrue\ttrue\t7', '1\n1\t2026-12-24T10:00:00Z\ttrue\ttrue\ttrue\t7\tx',
                                   '1\n1\t2026-12-24T10:00:00Z\tpeut-être\ttrue\ttrue\t7', '101' + '\n1\t2026-12-24T10:00:00Z\ttrue\ttrue\ttrue\t7' * 101, 'x' * co.LU_MAX, '1\n1\t2026-12-24T10:00:00Z\ttrue\ttrue\ttrue\t' + '7' * co.LU_MAX], ids=range(10))
def test_une_reponse_mal_formee_est_jetee(monkeypatch, texte):
    monkeypatch.setattr(agents, 'demander', lambda *a, **k: (0, texte))
    with pytest.raises(co.Illisible):
        co._demander('gh', 'repos/a/b/issues', '.', co.TICKET, 'x', '.')


def test_ce_qui_est_garde_d_une_reponse(tmp_path, monkeypatch):
    """Un code de sortie qui n'est pas zéro, ou une réponse coupée au milieu d'un numéro de compte : rien n'en est gardé, même si chaque ligne a la bonne forme."""
    bon, dit, vus = '1\n1\t2026-12-24T10:00:00Z\ttrue\ttrue\ttrue\t7', [0], []
    monkeypatch.setattr(agents, 'demander', lambda *a, **k: vus.append((a[2], k)) or (dit[0], bon))
    lire = lambda: co._demander('gh', 'repos/a/b/issues', '.', co.TICKET, 'x', '.')
    assert lire() == [('1', '2026-12-24T10:00:00Z', 'true', 'true', 'true', '7', None)] and vus == [(co.DUREE, {'au_plus': co.LU_MAX, 'erreurs': 'a_part'})]
    for dit[0], plus_long in ((1, 1), (None, 1), (4, 1), (0, 0)):
        monkeypatch.setattr(co, 'LU_MAX', len(bon) + plus_long)
        with pytest.raises(co.Illisible):
            lire()
    monkeypatch.undo()
    assert agents.demander([sys.executable, '-c', 'print("x" * 5000)'], str(tmp_path), 20, au_plus=100) == (0, 'x' * 100)


# ================================================================ ce qui reste d'une fois à l'autre
@pytest.mark.parametrize('contenu', ['', '[]', '{', '[' * 100_000, '{"nombre": "<b>", "genre": "juste", "lu": 5}', '{"nombre": -3, "genre": ["juste"], "lu": 1e99, "pas_avant": NaN, "lignes": true, "visite": null, "nom": "quelqu\'un"}'], ids=range(6))
def test_une_memoire_abimee_est_une_memoire_vide(tmp_path, contenu):
    f = tmp_path / 'communaute.json'
    f.write_text(contenu, encoding='utf-8')
    M = co.Memoire(str(f))
    assert M.actifs(10) == {} and M.avant == {'lignes': None, 'visite': None} and M.parmi(10) is None and M.libre(10)
    M.garder(nombre=3, genre='juste', lu=10)
    assert co.Memoire(str(f)).actifs(11) == {'nombre': 3, 'genre': 'juste', 'lu': 10, 'vieux': False} and 'quelqu' not in f.read_text(encoding='utf-8')


def test_combien_travaillent_pour_le_tirage(tmp_path):
    """Lu depuis moins d'une heure : ce nombre-là, un au moins. Sinon, on n'en sait rien, et l'outil garde sa propre estimation. Un nombre d'hier ne se montre plus."""
    M = co.Memoire(str(tmp_path / 'c.json'))
    assert M.parmi(5000) is None
    for nombre, genre, dit in ((0, 'juste', 1), (12, 'juste', 12), (100, 'plus', 100)):
        M.garder(nombre=nombre, genre=genre, lu=5000)
        assert (M.parmi(5000), M.parmi(5000 + 3599), M.parmi(5000 + 3600), M.parmi(4999)) == (dit, dit, None, None)
    assert M.actifs(5000 + 86399) and M.actifs(5000 + 86400) == {}


# ================================================================ ce qui se calcule ici
def calculer(L):
    L.regarder_communaute()
    c = L.etat['communaute']
    assert c['phase'] == 'pret', c
    return c


def test_le_soir_de_l_ouverture(tmp_path, depot):  # noqa: F811
    """Zéro sujet admis, pas de registre, pas de GitHub : le chemin et ce qui sert le plus ; rien d'autre. Et sans même un index, rien du tout, mais pas de panne."""
    L = la.Lanceur(str(tmp_path / 'donnees'))
    c = calculer(L)
    assert c['chemin'][1:] == [0, 0, 0] and c['chemin'][0] > 0 and c['voix'] == [] and c['visite'] is None and L.etat['wiki']['sujets'] == []
    if hasattr(session.wiki(str(depot)), 'liste_des_taches'):
        assert (c['utile']['quoi'], c['utile']['travail']) == ('controle', 'chercher') and c['porte']
    (depot / 'wiki' / 'index.json').unlink()
    assert calculer(L)['chemin'] is None


@pytest.mark.parametrize('index, attendu', [({}, None), ([], None), (None, None), ({'atelier': 3, 'comptes': []}, None), ({'atelier': {'pistes': '<b>', 'a_verifier': 0}, 'comptes': {'tient, fond pas relu': 1}}, None),
                                            ({'atelier': {'pistes': 67, 'a_verifier': 12}, 'comptes': {'admise': 2, 'tient, fond pas relu': 1, 'ne tient pas, fond pas relu': 4}}, [67, 12, 7, 1]), ({'atelier': {'pistes': True, 'a_verifier': -1}, 'comptes': {}}, None)], ids=range(7))
def test_le_chemin(index, attendu):
    """Des pistes ne sont pas des sujets, et « ne tient pas » n'est pas « tient »."""
    assert co.chemin(session.wiki(RACINE), index) == attendu


def fausses_taches(**k):
    """{metier: [rangs]} -> ce que rend l'outil, et une session qui peut toutes les prendre. relire : les questions dont on refait les contrôles, deux contrôles par question."""
    T = {'metiers': [{'commande': m, 'taches': [{'vise': '%s-%d' % (m, i), 'rang': r, 'prise': None} for i, r in enumerate(l)]} for m, l in k.items()], 'voix': {}, 'porte': None}
    relire = [('rejeu', 'controle-%d%s' % (i, x), 'prob-%d' % i) for i in range(len(k.get('relire', ()))) for x in 'ab']
    return types.SimpleNamespace(tirees=lambda w, m, de: relire if (m, de) == ('rejeu', 'controle-') else [(m, '%s-%d' % (m, i), None) for i in range(len(k.get(m, ())))]), T


def test_le_plus_utile():
    """D'abord ce qui fait entrer une question ou tenir une réponse. La troisième voix compte des questions, pas leurs contrôles. Un second contrôle passe devant un premier, et ne compte que ceux-là."""
    tout = {'dementi': [0], 'relire': [-1, -1, -2], 'rejeu': [0, 1], 'controle': [-1, 0, 2, 3, 3], 'tentative': [0], 'resserrement': [0], 'relecture': [0, 0]}
    vus = []
    while tout:
        S, T = fausses_taches(**tout)
        u = co.utile(S, None, T)
        vus.append((u['quoi'], u['combien']))
        if u['quoi'] == 'second_controle':
            tout['controle'] = [2, 3, 3]
        elif u['quoi'] == 'troisieme_voix':
            del tout['relire']
        else:
            del tout[u['metier']]
        assert u['metier'] in session.PREMIERS[u['travail']]
    assert vus == [('dementi', 1), ('troisieme_voix', 3), ('rejeu', 2), ('second_controle', 2), ('tentative', 1), ('controle', 3), ('resserrement', 1), ('relecture', 2)]
    assert co.utile(*[fausses_taches()[0], None, fausses_taches()[1]]) is None


def test_le_plus_utile_est_ce_que_cet_agent_peut_faire(tmp_path, depot, monkeypatch):  # noqa: F811
    """Ni ce qu'il a déjà fait, ni un calcul que ce processeur ne sait pas prouver, ni ce qu'un modèle local n'a pas le droit de juger."""
    L = la.Lanceur(str(tmp_path / 'donnees'))
    n = calculer(L)['utile']['combien']
    W = session.wiki(str(depot))
    une = W.taches(W.Wiki(str(depot / 'wiki')))['contrôle'][0][0]
    L.deja = {une}
    assert calculer(L)['utile']['combien'] == n - 1
    L.choisi = {'cle': 'local', 'famille': 'local', 'metiers': ('relecture',)}
    assert calculer(L)['utile']['quoi'] == 'relecture'
    vrai = W.taches
    monkeypatch.setattr(W, 'taches', lambda w: dict(vrai(w), tentative=[(une, une, None)]))
    L.choisi, L.deja, L.etat['preuves'] = None, set(), True
    assert calculer(L)['utile']['quoi'] == 'tentative'
    L.etat['preuves'] = False
    assert calculer(L)['utile']['quoi'] == 'controle'
    a_relire(W, monkeypatch)                                   # la troisième voix ne calcule rien : ce processeur peut la donner, et elle passe devant un contrôle
    assert calculer(L)['utile'] == {'quoi': 'troisieme_voix', 'combien': 20, 'metier': 'rejeu', 'travail': 'chercher'}
    monkeypatch.setattr(W, 'rang_rejeu', lambda w, v: 0)       # personne ne l'attend
    assert calculer(L)['utile']['quoi'] == 'controle'


def test_les_voix_qui_manquent():
    v = lambda c=0, r=False, d=False, sure=False, s=False: {'controles': c, 'relecture': r, 'dementi': d, 'confiance': sure, 'suspendue': s}
    p = 'prob-000000000%d'
    T = {'voix': {p % 0: v(), p % 1: v(1), p % 2: v(2, sure=True), p % 3: v(2, True, sure=True), p % 4: v(2, True, True, True), p % 5: v(2), p % 6: v(1, s=True), 'prob-<b>': v(1)}}
    r = co.voix(T, {p % 3: 'Un titre'})
    assert [(x['id'][-1], ''.join('■' if c else '□' for c in x['cases']), x['attend'], x['titre']) for x in r] == [
        ('3', '■■■□', 'dementi', 'Un titre'), ('2', '■■□□', 'relecture', None), ('5', '■■□□', 'confiance', None), ('1', '■□□□', 'controle', None), ('6', '■□□□', 'avis', None)]


def test_un_titre_piege():
    """Un inconnu a pu l'écrire : une ligne, quatre-vingts signes, aucun signe de contrôle ni signe caché. Ce qui n'est pas un titre laisse l'identifiant."""
    p = 'prob-000000000%d'
    v = {'controles': 1, 'relecture': False, 'dementi': False, 'confiance': True, 'suspendue': False}
    pieges = ['<b onclick=x>gras</b>', 'x' * 10_000, 'un\r\ndeux\x00\x07\x1b[31mtrois\u2028quatre\u202ecinq\u200b\ufeff', '\x00\n\u200b', '', None, 7]
    atelier = {'a_verifier': [{'id': p % i, 'titre': t} for i, t in enumerate(pieges)], 'pistes': [{'id': p % 7, 'titre': 'Une piste'}, {'id': ['x'], 'titre': 'y'}, 'z', None], 'deja_faits': 3}
    r = {x['id'][-1]: x['titre'] for x in co.voix({'voix': {p % i: v for i in range(9)}}, co.titres_en_chemin(atelier))}
    assert r == {'0': '<b onclick=x>gras</b>', '1': 'x' * 79 + '…', '2': 'un deux [31mtrois quatre cinq', '3': None, '4': None, '5': None, '6': None, '7': 'Une piste', '8': None}
    assert [co.titres_en_chemin(x) for x in (None, [], [3], {}, {'pistes': {'id': 1}}, {'a_verifier': 'x'})] == [{}] * 6


def test_le_titre_d_une_question_en_chemin(tmp_path, depot, monkeypatch):  # noqa: F811
    """Il est dans atelier/index.json. Celui d'un sujet du wiki passe avant ; sans titre, l'identifiant."""
    W, L = session.wiki(str(depot)), la.Lanceur(str(tmp_path / 'donnees'))
    p = 'prob-000000000%d'
    (depot / 'atelier' / 'index.json').write_text(json.dumps({'pistes': [{'id': p % 1, 'titre': 'En chemin'}, {'id': p % 2, 'titre': 'Vieux titre'}]}), encoding='utf-8')
    L.etat['wiki'] = {'sujets': [{'id': p % 2, 'titre': 'Un sujet', 'etat': 'admise'}]}
    vraie = W.liste_des_taches
    monkeypatch.setattr(W, 'liste_des_taches', lambda w: dict(vraie(w), voix={p % i: {'controles': 1, 'relecture': False, 'dementi': False, 'confiance': True, 'suspendue': False} for i in (1, 2, 3)}))
    assert [x['titre'] for x in calculer(L)['voix']] == ['En chemin', 'Un sujet', None]
    (depot / 'atelier' / 'index.json').write_text('{', encoding='utf-8')
    assert [x['titre'] for x in calculer(L)['voix']] == [None, 'Un sujet', None]


def test_cinq_questions_a_l_ecran(tmp_path, depot, monkeypatch):  # noqa: F811
    """L'état est relu en entier à chaque changement : la page reçoit les cinq questions qu'elle montre, et combien il en reste."""
    W = session.wiki(str(depot))
    vraie = W.liste_des_taches
    monkeypatch.setattr(W, 'liste_des_taches', lambda w: dict(vraie(w), voix={'prob-%010d' % i: {'controles': 1 + (i == 3), 'relecture': False, 'dementi': False, 'confiance': True, 'suspendue': False} for i in range(7)}))
    c = calculer(la.Lanceur(str(tmp_path / 'donnees')))
    assert [x['id'][-1] for x in c['voix']] == ['3', '0', '1', '2', '4'] and c['autres'] == 2


def test_un_outil_d_avant(tmp_path, depot, monkeypatch):  # noqa: F811
    """Il ne sait pas donner la liste des tâches, et sa fonction « tirer » fait tout autre chose. Le lanceur garde sa façon d'avant : la première tâche libre. Les panneaux qui en dépendent ne s'affichent pas."""
    W = session.wiki(str(depot))
    monkeypatch.delattr(W, 'liste_des_taches', raising=False)
    monkeypatch.setattr(W, 'tirer', lambda *a, **k: pytest.fail('la fonction « tirer » de l\'ancien outil'), raising=False)
    c = calculer(la.Lanceur(str(tmp_path / 'donnees')))
    assert c['utile'] is None and c['porte'] is None and c['voix'] == [] and c['chemin'][0] > 0
    for _ in range(4):                                         # le nom de la session est au hasard : il ne change rien ici
        S = une_session(depot, tmp_path, parmi=lambda: 100)
        assert S.prochaine()[:2] == S.libres(W.Wiki(S.ici), 'controle')[0][:2]


# ================================================================ la troisième voix
def test_l_ordre_de_chercher(tmp_path, depot, monkeypatch):  # noqa: F811
    """Le démenti, puis le contrôle qu'une question attend, puis les autres métiers. RÉSOUDRE ne refait que des réponses, CHERCHER que des contrôles."""
    monkeypatch.setattr(session, 'en_tete', lambda W, w, nom, liste, qui, parmi: liste)
    rangs = {'controle-aaaaaaaaaa': 2, 'controle-bbbbbbbbbb': -1, 'controle-cccccccccc': -2, 'tent-aaaaaaaaaa': 0}
    monkeypatch.setattr(session.wiki(str(depot)), 'rang_rejeu', lambda w, v: rangs[v])
    libres = {'dementi': ['prob-dddddddddd'], 'rejeu': list(rangs), 'controle': ['prob-aaaaaaaaaa'], 'relecture': ['lot-aaaaaaaaaa'], 'resserrement': ['prob-bbbbbbbbbb'], 'tentative': ['prob-cccccccccc']}
    monkeypatch.setattr(session.Session, 'libres', lambda self, w, metier: [(metier, x, x) for x in libres[metier] if x not in self.ouvertes])

    def tout(travail):
        S, vus = une_session(depot, tmp_path, travail), []
        while t := S.prochaine():
            vus.append(t[1])
            S.ouvertes.append(t[1])
        return vus
    assert tout('chercher') == ['prob-dddddddddd', 'controle-bbbbbbbbbb', 'controle-cccccccccc', 'prob-aaaaaaaaaa', 'lot-aaaaaaaaaa', 'prob-bbbbbbbbbb']
    assert tout('resoudre') == ['prob-cccccccccc', 'tent-aaaaaaaaaa']


def test_quatre_lanceurs_font_entrer_une_question(tmp_path, capsys, monkeypatch):
    """Quatre comptes, chacun avec son lanceur, et rien d'autre : deux contrôles, la relecture des dossiers, la recherche de démenti. Personne ne donne deux avis, ni ne relit le sien."""
    import test_wiki
    W = test_wiki.W
    monkeypatch.setattr(W, 'MESURES', {2: '2 sur 24 (22/12/2026), intervalle à 95 % : 2 à 26 %'})      # sans mesure, rien n'entre jamais
    test_wiki.confier(monkeypatch, W)
    monkeypatch.setattr(session, 'wiki', lambda depot: W)
    b = test_wiki.Bac(tmp_path / 'depot' / 'wiki', capsys)
    page, siens = b.creer('nouvelle', test_wiki.PROB), {n: set() for n in 'abcd'}
    q = test_wiki.ident(page)

    def lanceur(n, travail='chercher', **agent):
        S = une_session(b.depot, tmp_path, travail, deja=siens[n])
        S.agent, S.metiers = dict(S.agent, **agent), agent.get('metiers') or S.metiers
        return S
    recoit = lambda **k: [(lanceur(n, **k).prochaine() or (None,))[0] for n in 'abcd']

    def depose(n, faire):
        avant = W.deposes(W.Wiki(b.d))
        faire()
        neufs = W.deposes(W.Wiki(b.d)) - avant
        assert len(neufs) == 1
        siens[n] |= neufs
    assert recoit() == ['controle'] * 4
    depose('a', lambda: b.suivi('controle', test_wiki.CONTROLE, page, agent='essai-a'))
    assert recoit() == [None, 'controle', 'controle', 'controle']
    assert [i for _, _, i in lanceur('c').libres(W.Wiki(b.d), 'rejeu')] == [q]      # l'outil propose déjà de refaire ce contrôle, mais rien ne l'attend : un second passe avant
    depose('b', lambda: b.suivi('controle', test_wiki.CONTROLE, page, agent='essai-b'))
    assert recoit() == [None, None, 'rejeu', 'rejeu']          # ni l'un ni l'autre des deux juges, même pour relire celui qui n'est pas lui

    w = W.Wiki(b.d)
    assert lanceur('c', famille='local').tirees(w, 'rejeu', 'controle-') == [] != lanceur('c').tirees(w, 'rejeu', 'controle-')      # un modèle local ne confirme rien
    S = lanceur('c')
    metier, vise, titre = S.prochaine()
    assert vise in siens['a'] | siens['b'] and titre == test_wiki.PROB['titre']
    ordre, bac = S.ordre('rejeu-abcdef-1', metier, vise), 'essaim-abcdef/rejeu-abcdef-1'
    code, dit = b.lancer('prendre', metier, '--agent', 'essai-c', '--vise', vise)
    assert code == 0 and not re.search(r'wiki\.py lancer|\.rs\b|Rust', ordre + dit), ordre + dit      # aucun calcul ; une commande en ligne, que ses droits d'aujourd'hui permettent
    commande, = re.findall(r'(?m) : (\S+ \S+nouveaute\.py relire .+)$', dit)
    for c in (re.search('commande : (python .+)', ordre)[1], commande.replace('--dossiers brouillon', '--dossiers ' + bac)):
        assert droits.juger(c.replace(b.d.replace(os.sep, '/') + '/', ''), metier, bac, b.d, droits.a_la_personne(b.d, vise, bac)), c
    b.lancer('rendre', re.search('prise-' + droits.SIGNES, dit)[0])
    depose('c', lambda: b.relire(page, vise, agent='essai-c'))
    assert recoit() == [None, None, None, 'dementi']
    depose('d', lambda: b.dementir(page, agent='essai-d'))
    assert recoit() == [None] * 4 and recoit(travail='resoudre') == [None] * 4
    b.ranger()
    assert recoit() == [None] * 4 and recoit(travail='resoudre') == ['tentative'] * 4


def a_relire(W, monkeypatch):
    """Comme si vingt contrôles attendaient chacun leur relecture."""
    vraies = W.taches
    monkeypatch.setattr(W, 'taches', lambda w: dict(vraies(w), rejeu=[('controle-%010x' % i, 'prob-%010x' % i, None) for i in range(20)]))
    monkeypatch.setattr(W, 'rang_rejeu', lambda w, v: -1)


# ================================================================ depuis la dernière visite
def une_session(depot, tmp_path, travail='chercher', sujets=(), **k):  # noqa: F811
    return session.Session(str(depot), str(tmp_path), {'cle': 'claude'}, session.Don('jetons', 1e9, dict.fromkeys(session.conduite.JETONS, 1)), travail, sujets, lambda **x: None, {}, **k)


def inscrire(depot, *lignes):  # noqa: F811
    with open(depot / 'atelier' / 'depots.jsonl', 'a', encoding='utf-8', newline='\n') as f:
        for compte, noms in lignes:
            f.write(json.dumps({'compte': compte, 'compte_id': 1 + len(compte), 'le': '2026-12-20', 'fichiers': [n + '.md' for n in noms]}) + '\n')


def test_depuis_ta_derniere_visite(tmp_path, depot):  # noqa: F811
    """La première fois, rien. Ensuite, ce qui est entré depuis ; ce panneau reste tant que le lanceur est ouvert, et repart de zéro au suivant. Rien n'est demandé à personne."""
    W = session.wiki(str(depot))
    w = W.Wiki(str(depot / 'wiki'))
    if not w.pages['tent']:                                    # un dépôt neuf n'a pas encore de réponse : en poser une, réduite à ce qui se lit ici
        q = w.pages['prob'][0]['identifiant']
        os.makedirs(depot / 'atelier' / 'suivi' / q, exist_ok=True)
        (depot / 'atelier' / 'suivi' / q / 'tent-2123456789.md').write_text('# Une réponse\n\n- identifiant : tent-2123456789\n- problématique : %s\n' % q, encoding='utf-8')
        w = W.Wiki(str(depot / 'wiki'))
    essai = w.pages['tent'][0]
    question, autre = essai['problématique'], next(p['identifiant'] for p in w.pages['prob'] if p['identifiant'] != essai['problématique'])
    ouvrir = lambda compte='Une-Personne': (lambda L: (L.siens.add(question), L.poser('github', True, phase='relie', compte=compte), L)[-1])(la.Lanceur(str(tmp_path / 'donnees')))
    inscrire(depot, ('quelqu-un', [essai['identifiant']]))
    assert calculer(ouvrir())['visite'] is None and garde(tmp_path)['lignes'] == 1
    assert calculer(ouvrir())['visite'] is None                # rien de neuf depuis
    inscrire(depot, ('quelqu-un', [essai['identifiant']]), ('UNE-personne', ['tent-0123456789', 'tent-1123456789']), ('quelqu-un', ['controle-inconnu']))
    L = ouvrir()
    voulu = {'acceptes': 1, 'controlees': 0, 'refaits': 0, 'reponses': 1}
    assert calculer(L)['visite'] == voulu and calculer(L)['visite'] == voulu and L.etat['communaute']['depuis'] <= time.time()
    assert calculer(ouvrir())['visite'] is None and garde(tmp_path)['lignes'] == 4
    inscrire(depot, ('quelqu-un', [question]))                 # entré sous un autre nom, mais déposé d'ici : un reçu le dit
    L = ouvrir(None)
    L.siens.add(autre)
    assert calculer(L)['visite'] == {'acceptes': 1, 'controlees': 0, 'refaits': 0, 'reponses': 0}


def test_ce_que_d_autres_ont_fait_de_ton_travail():
    F = lambda genre, **c: type('F', (dict,), {'genre': genre, '__missing__': lambda s, k: ''})(c)
    pages = {'controle': [F('controle', identifiant='c1', **{'problématique': 'p1'}), F('controle', identifiant='c2', **{'problématique': 'p1'})], 'rejeu': [F('rejeu', identifiant='r1', **{'fichier rejoué': 't1'}), F('rejeu', identifiant='r2', **{'fichier rejoué': ''})],
             'tent': [F('tent', identifiant='t2', **{'problématique': 'p1'}), F('tent', identifiant='t3', **{'problématique': 'p9'})]}
    W, w = types.SimpleNamespace(CREES=tuple(pages)), types.SimpleNamespace(pages=pages)
    lignes = [{'compte': 'x', 'fichiers': [n + '.md']} for n in ('c1', 'c2', 'r1', 'r2', 't2', 't3')]
    assert co.visite(W, w, lignes, {'p1', 't1'}, None, 0) == {'acceptes': 0, 'controlees': 1, 'refaits': 1, 'reponses': 1}
    assert co.visite(W, w, lignes, {'p1', 't1'}, None, 6) is None and co.visite(W, w, lignes, set(), None, 0) is None and co.visite(W, w, lignes, {'p1'}, None, 7) is None      # plus court qu'avant : un autre registre


def test_un_registre_abime(tmp_path, depot):  # noqa: F811
    """Le panneau manque, les autres sont là, et la visite d'avant reste la dernière."""
    inscrire(depot, ('Une-Personne', ['prob-0123456789']))
    calculer(la.Lanceur(str(tmp_path / 'donnees')))
    avant = garde(tmp_path)
    (depot / 'atelier' / 'depots.jsonl').write_text('{"compte": \n', encoding='utf-8')
    c = calculer(la.Lanceur(str(tmp_path / 'donnees')))
    assert c['visite'] is None and c['chemin'][0] > 0 and garde(tmp_path) == avant


# ================================================================ J'Y VAIS, et le choix de la tâche
@pytest.mark.parametrize('metier', ['relecture', None])
def test_le_metier_prepare_part_en_premier(tmp_path, depot, metier):  # noqa: F811
    """De la page à l'agent : la session commence par ce métier. Le clic LANCER reste le seul départ."""
    L = pret(tmp_path, seance={'tours': 1})
    partis = appels(tmp_path)
    L.agir('communaute', {})
    au_repos(30)
    assert appels(tmp_path) == partis and L.etat['session'] == {'phase': 'aucune'} and L.fil is None      # la page ouverte ne lance rien
    L.partir({'travail': 'chercher', 'sujets': [], 'metier': metier, 'don': {'genre': 'part', 'valeur': 5}, 'accord': None})
    fin = time.time() + 60
    while not L.etat['session'].get('metier') and time.time() < fin:
        time.sleep(0.02)
    premier = L.etat['session'].get('metier')
    L.agir('arreter', {})
    L.fil.join(30)
    assert premier == (metier or 'controle') and recu(tmp_path)['taches'] >= 1


@pytest.mark.parametrize('prouve', [True, False])
def test_j_y_vais_donne_la_troisieme_voix(tmp_path, depot, monkeypatch, prouve):  # noqa: F811
    """Même sur un processeur qui ne sait pas prouver un calcul : relire un contrôle n'en demande aucun. Le démenti, qui passerait devant, attend : la personne a choisi."""
    monkeypatch.setattr(la.processeur, 'peut_prouver', lambda: prouve)
    W = session.wiki(str(depot))
    a_relire(W, monkeypatch)
    vraies = W.taches
    monkeypatch.setattr(W, 'taches', lambda w: dict(vraies(w), **{'démenti': [('prob-dddddddddd', 'prob-dddddddddd', None)]}))
    L, vus = pret(tmp_path), []
    monkeypatch.setattr(session.Session, 'faire', lambda s: (vus.append(s.prochaine()[:2]), s.recu())[1])
    for metier in ('rejeu', None):
        L.partir({'travail': 'chercher', 'sujets': [], 'metier': metier, 'don': {'genre': 'part', 'valeur': 5}, 'accord': None})
        L.fil.join(30)
        au_repos(30)                                           # il relit l'agent, entre deux sessions
    assert vus[0][0] == 'rejeu' and vus[0][1].startswith('controle-') and vus[1] == ('dementi', 'prob-dddddddddd')


@pytest.mark.parametrize('travail, metier', [('chercher', 'tentative'), ('resoudre', 'controle'), ('chercher', 'plan'), ('chercher', ''), ('chercher', ['controle']), ('chercher', {'x': 1}), ('chercher', '--vise prob-0'), ('chercher', 7)], ids=str)
def test_un_autre_metier_est_refuse(tmp_path, depot, travail, metier):  # noqa: F811
    L = pret(tmp_path)
    L.etat['preuves'] = True
    with pytest.raises((ValueError, TypeError)):
        L.partir({'travail': travail, 'sujets': [], 'metier': metier, 'don': {'genre': 'part', 'valeur': 5}, 'accord': None})
    assert L.fil is None


def test_le_metier_voulu_puis_la_suite(tmp_path, depot, monkeypatch):  # noqa: F811
    """Ce métier n'a plus rien : la session continue comme d'habitude. Des sujets choisis passent avant lui."""
    monkeypatch.setattr(session, 'en_tete', lambda W, w, nom, liste, qui, parmi: liste)
    monkeypatch.setattr(session.wiki(str(depot)), 'rang_rejeu', lambda w, v: 2)
    monkeypatch.setattr(session.Session, 'libres', lambda self, w, metier: [(metier, x, x) for x in {'controle': ['prob-aaaaaaaaaa'], 'rejeu': ['controle-bbbbbbbbbb', 'tent-bbbbbbbbbb'], 'tentative': ['prob-cccccccccc']}.get(metier, []) if x not in self.ouvertes])
    S = une_session(depot, tmp_path, premier='relecture')
    assert S.prochaine()[:2] == ('controle', 'prob-aaaaaaaaaa')
    S = une_session(depot, tmp_path, 'resoudre', premier='rejeu')
    assert S.prochaine()[:2] == ('rejeu', 'tent-bbbbbbbbbb')
    S.ouvertes.append('tent-bbbbbbbbbb')
    assert S.prochaine()[:2] == ('tentative', 'prob-cccccccccc')
    assert une_session(depot, tmp_path, 'resoudre', ['prob-cccccccccc'], premier='rejeu').prochaine()[:2] == ('tentative', 'prob-cccccccccc')


def test_cent_ordinateurs_ne_prennent_pas_la_meme_tache(tmp_path, depot, monkeypatch):  # noqa: F811
    """La tâche est tirée par l'outil, dans la liste déjà filtrée, avec le nombre d'actifs. Il est relu à chaque tâche."""
    W = session.wiki(str(depot))
    vus, vrai = [], W.tirer
    monkeypatch.setattr(W, 'tirer', lambda w, pour, liste, qui, parmi=None: vus.append((pour, qui, parmi, [x[0] for x in liste])) or vrai(w, pour, liste, qui, parmi))
    choix = {une_session(depot, tmp_path, parmi=lambda: 100).prochaine()[1] for _ in range(12)}
    assert len(choix) > 1
    a_relire(W, monkeypatch)
    choix = {une_session(depot, tmp_path, parmi=lambda: 100).prochaine()[:2] for _ in range(12)}
    assert len(choix) > 1 and {m for m, _ in choix} == {'rejeu'}
    del vus[:]
    actifs = [3]
    S = une_session(depot, tmp_path, deja={'x'}, parmi=lambda: actifs[0])
    v = S.prochaine()[1]
    assert {x[0] for x in vus} == {'démenti', 'rejeu', 'contrôle', 'relecture', 'resserrement'} and {x[1:3] for x in vus} == {(S.bac + '-0', 3)}
    S.tour, actifs[0] = 1, None
    S.ouvertes.append(v)
    del vus[:]
    S.prochaine()
    assert {x[1:3] for x in vus} == {(S.bac + '-1', None)} and not any(v in x[3] for x in vus)


def test_l_ordre_de_la_personne_reste_le_sien(tmp_path, depot, monkeypatch):  # noqa: F811
    monkeypatch.setattr(session.Session, 'libres', lambda self, w, metier: [(metier, 'prob-' + x * 10, 'prob-' + x * 10) for x in 'abcdef' if metier == 'tentative' and 'prob-' + x * 10 not in self.ouvertes])
    voulus = ['prob-' + x * 10 for x in 'dbf']
    for _ in range(6):
        S = une_session(depot, tmp_path, 'resoudre', voulus, parmi=lambda: 100)
        vus = []
        while t := S.prochaine():
            vus.append(t[1])
            S.ouvertes.append(t[1])
        assert vus == voulus


def test_le_tirage_recoit_les_actifs(tmp_path, depot, monkeypatch):  # noqa: F811
    """Du nombre lu à la session."""
    L = pret(tmp_path)
    vus = []
    monkeypatch.setattr(session.Session, 'faire', lambda self: vus.append((self.parmi(), self.premier)) or self.recu())
    L.memoire.garder(nombre=14, genre='juste', lu=int(time.time()))
    donner(L, 'part', 5)
    L.memoire.garder(lu=int(time.time()) - 3700)
    au_repos(30)
    donner(L, 'part', 5)
    assert vus == [(14, None), (None, None)]


# ================================================================ la page, jouée dans node avec de faux éléments
FAUX_ECRAN = r"""const lire = require('fs').readFileSync, [mots, page, cas] = process.argv.slice(1), vus = [], minuteurs = [];
class Elt { constructor(nom) { this.nom = nom; this.classList = { add() {} }; this.attr = {}; this.l = []; }
  append(...x) { this.l.push(...x); } replaceChildren(...x) { this.l = x; } setAttribute(k, v) { this.attr[k] = v; } contains() { return false; } querySelector() { return null; } querySelectorAll() { return []; }
  get textContent() { return this.l.map((x) => (typeof x === 'string' ? x : x.textContent)).join(''); }
  tous() { return this.l.flatMap((x) => (typeof x === 'string' ? [] : [x, ...x.tous()])); }
  showModal() { this.open = true; } close() { this.open = false; vus.push(['close', this.id]); } focus() { vus.push(['focus', this.id]); } }
const ids = {}, $ = (id) => ids[id] || (ids[id] = Object.assign(new Elt('div'), { id })), window = {};
new Function('window', lire(mots, 'utf8'))(window);
const document = { activeElement: null, hidden: false }, choisis = new Set(['prob-a']), t = lire(page, 'utf8'), i = t.indexOf('  const C = M.communaute;'), bloc = t.slice(i, t.indexOf('  // ----------------------------------------------------------------', i));
const el = (nom, classe, ...d) => { const e = new Elt(nom); e.append(...d.filter((x) => x !== null && x !== undefined && x !== '')); return e; }, bouton = (texte, faire) => Object.assign(el('button', '', texte), { onclick: faire });
const ouvrir = new Function('M', 'L', '$', 'el', 'bouton', 'agir', 'choisir', 'choisis', 'document', 'setInterval', 'E', bloc + '\nreturn peindreCommunaute;')
let E = JSON.parse(cas);
const peindre = ouvrir(window.Lanceur.mots, window.Lanceur, $, el, bouton, (...x) => vus.push(['agir', ...x]), (...x) => vus.push(['choisir', ...x]), choisis, document, (f, ms) => minuteurs.push([f, ms]), E);
const battre = () => { vus.length = 0; minuteurs.forEach(([f]) => f()); return vus.map((x) => x.join(' ')); };
const d = $('communaute'), battu = [battre()];
$('ouvrir-communaute').onclick(); const ouverture = vus.map((x) => x.join(' ')); battu.push(battre()); document.hidden = true; battu.push(battre()); document.hidden = false; d.close(); battu.push(battre()); d.open = true;
const lignes = d.l.map((x) => x.textContent), b = d.tous().filter((x) => x.nom === 'button'), noms = d.tous().map((x) => x.nom); vus.length = 0;
if (b.length > 1) b[0].onclick();
console.log(JSON.stringify({ battu, ouverture, lignes, noms, boutons: b.map((x) => x.textContent), clic: vus.map((x) => x.join(' ')), choisis: [...choisis], ms: minuteurs.map((x) => x[1]), etiquettes: d.tous().map((x) => x.attr['aria-label']).filter(Boolean) }));"""


def ecran(actifs=None, session_='aucune', **c):
    if not NODE:
        pytest.skip('node absent')
    E = {'communaute': dict({'phase': 'pret'}, **c), 'actifs': actifs or {}, 'session': {'phase': session_}}
    r = subprocess.run([NODE, '-e', FAUX_ECRAN, '--', os.path.join(PAGE, 'mots.js'), os.path.join(PAGE, 'lanceur.js'), json.dumps(E)], capture_output=True, encoding='utf-8', timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    o['lignes'] = [re.sub('[\u00a0\u202f]', ' ', x) for x in o['lignes']]
    return o


UTILE = {'quoi': 'second_controle', 'combien': 12, 'metier': 'controle', 'travail': 'chercher'}


def test_page_fermee_aucune_lecture():
    """Fermée ou cachée, la page ne demande rien ; ouverte, elle ne demande que « actifs », et c'est le lanceur qui sait si c'est l'heure."""
    o = ecran(chemin=[67, 12, 3, 1])
    assert o['battu'] == [[], ['agir actifs'], [], []] and o['ouverture'] == ['agir communaute'] and len(o['ms']) == 1 and o['ms'][0] >= 20000


def test_j_y_vais_prepare_et_ne_lance_rien():
    o = ecran(utile=UTILE, chemin=[67, 12, 3, 1])
    assert o['boutons'] == ['J\'Y VAIS', 'FERMER'] and o['clic'] == ['close communaute', 'choisir chercher controle', 'focus chercher'] and o['choisis'] == []
    assert ecran(utile=UTILE, session_='travaille')['boutons'] == ['FERMER']      # pendant une session, il n'y a rien à préparer


@pytest.mark.parametrize('quoi, metier, travail', co.UTILES, ids=[x[0] for x in co.UTILES])
def test_chaque_chose_utile_a_sa_phrase_et_son_depart(quoi, metier, travail):
    """« rejeu » a deux sens : J'Y VAIS prépare le bon travail, et la phrase dit lequel."""
    un, sept = (ecran(utile={'quoi': quoi, 'combien': n, 'metier': metier, 'travail': travail}, chemin=[67, 12, 3, 1]) for n in (1, 7))
    assert '1 ' in un['lignes'][1] and '7 ' in sept['lignes'][1] and 'choisir %s %s' % (travail, metier) in sept['clic'] and metier in session.PREMIERS[travail]
    if quoi == 'troisieme_voix':
        assert '1 question attend qu\'un autre relise ses contrôles' in un['lignes'][1] and '7 questions attendent qu\'un autre relise leurs contrôles' in sept['lignes'][1]


def test_ce_que_la_page_montre():
    lui = {'id': 'prob-0123456789', 'titre': None, 'cases': [True, True, False, False], 'attend': 'relecture'}
    o = ecran({'nombre': 9, 'genre': 'juste', 'lu': int(time.time()), 'vieux': False}, utile=UTILE, chemin=[67, 12, 3, 1], porte='rien', voix=[dict(lui, titre='<img src=x>')] + [lui] * 4, autres=2, visite={'acceptes': 2, 'controlees': 1, 'refaits': 0, 'reponses': 0}, depuis=1_700_000_000)
    assert o['lignes'][1] == 'actifs dans l\'heure9' and o['lignes'][2].startswith('le plus utile maintenant12 questions attendent un second contrôleJ\'Y VAIS67 pistes ▸ 12 à vérifier ▸ 3 sujets ▸ 1 réponse qui tient')
    assert '■■□□<img src=x> · attend une relecture' in o['lignes'][3] and o['lignes'][3].count('■■□□') == 5 and o['lignes'][3].endswith('et 2 autres') and not {'img', 'a'} & set(o['noms']) and '2 voix sur 4' in o['etiquettes']
    assert o['lignes'][4].endswith('2 dépôts acceptés1 de tes questions contrôlée') and 'pourquoi' not in ''.join(o['lignes'])
    assert 'pourquoi aucun sujet ?' in ecran(utile=UTILE, chemin=[67, 0, 0, 0], porte='pas encore mesuré')['lignes'][1]


@pytest.mark.parametrize('actifs, attendu', [({'nombre': 0, 'genre': 'juste', 'lu': 5, 'vieux': False}, None), ({}, None), ({'phase': 'refus', 'code': 'inconnue'}, None), ({'nombre': 100, 'genre': 'plus', 'lu': 0, 'vieux': False}, 'plus de 100'), ({'nombre': 40, 'genre': 'moins', 'lu': 0, 'vieux': False}, 'au moins 40')], ids=str)
def test_le_nombre_a_l_ecran(actifs, attendu):
    """Un panneau sans donnée ne s'affiche pas ; zéro non plus."""
    o = ecran(dict(actifs, **({'lu': int(time.time())} if 'lu' in actifs else {})))
    assert o['lignes'][1] == ('actifs dans l\'heure' + attendu if attendu else 'Rien à montrer pour l\'instant.')
    if attendu:                                                # pas pu relire, ou trop vieux : son heure
        assert ' · lu ' in ecran(dict(actifs, lu=int(time.time()), vieux=True))['lignes'][1] and ' · lu ' in ecran(dict(actifs, lu=int(time.time()) - 1000))['lignes'][1]


@pytest.mark.skipif(not NODE, reason='node absent')
def test_les_mots_de_la_page():
    """Jamais « connecté » ni « en ligne » : on compte des dépôts. Jamais « solution » : personne n'a relu le fond. Jamais « neuf » d'une question : personne ne peut le savoir."""
    r = subprocess.run([NODE, '-e', "const w = {}; new Function('window', require('fs').readFileSync(process.argv[1], 'utf8'))(w); const t = [], voir = (x) => { if (typeof x === 'string') t.push(x); else if (typeof x === 'function') [0, 1, 7].forEach((n) => { try { t.push(x(n)); } catch (e) {} try { t.push(x({ nombre: n, genre: 'plus' })); } catch (e) {} }); else Object.values(x).forEach(voir); }; voir(w.Lanceur.mots.communaute); console.log(JSON.stringify(t));", '--', os.path.join(PAGE, 'mots.js')], capture_output=True, encoding='utf-8', timeout=30)
    mots = json.loads(r.stdout)
    assert len(mots) > 60 and 'actifs dans l\'heure' in mots and '7 réponses qui tiennent'.split(' ', 1)[1] in mots
    assert not [x for x in mots if re.search(r'neuf|neuve|nouve|solution|connect|en ligne', x, re.I)]

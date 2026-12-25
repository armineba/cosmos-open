# -*- coding: utf-8 -*-
"""Plusieurs agents en même temps, autant que l'ordinateur le permet : un seul don, jamais deux fois la même tâche, un arrêt qui arrête tout, et une place relue sans cesse.

Aucun vrai agent, aucun réseau. Presque tout se joue avec des agents dont l'essai tient les fils (Ouvrier) ; deux essais ouvrent les faux programmes de cosmos/lanceur/essais/faux.py.
« P1 » à « P9 » : les neuf règles écrites quand la session a appris à en conduire plusieurs."""
import contextlib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time

import pytest

import test_lanceur as base
from test_lanceur import Fenetre, la, sans_agent  # noqa: F401
from test_lanceur_mutations_session import FIN, POIDS, SEMAINE, jetons, une_session
from test_lanceur_session import depot, donner, morts, prises, recu, pret  # noqa: F401
import conduite
import ressources
import session

EN_LIGNE = {'cle': 'claude', 'famille': 'officiel'}
SEMAINE_A = lambda p, **k: {'pris': {'semaine': p, **k}, 'payant': False, 'refuse': False}


class Ouvrier:
    """Un agent qui ne dit que ce que l'essai lui fait dire, et qui attend le reste du temps. Interrompu, il finit sa réponse en cours (« vol » jetons, zéro d'habitude) et s'arrête ; sourd, il n'entend rien
    et il faut le couper."""
    annonce, sourd, tous, vol, pris = True, False, None, 0, 0

    def __init__(self, agent, dossier, env, ordre, metier, vise, bac, dollars, journal=None, plus=()):
        self.env, self.ordre, self.metier, self.vise, self.bac, self.dollars, self.journal = env, ordre, metier, vise, bac, dollars, journal
        self.file, self.dits, self.fini = queue.Queue(), [], False
        self.tous.append(self)

    def suivre(self):
        try:
            while True:
                e = self.file.get(timeout=60)
                if e is None:
                    return
                yield e() if callable(e) else e
                if 'fin' in e:
                    return
        finally:
            self.fini = True

    def dire(self, *evenements):
        for e in evenements:
            self.file.put(e)

    def conclure(self, texte):
        self.dits.append('conclure')

    def interrompre(self):
        self.dits.append('interrompre')
        if not self.sourd:
            self.dire(*[jetons(self.pris + self.vol)] * bool(self.vol), FIN)

    def repondre(self, jusqua, pas=10):
        """Des réponses de « pas » jetons, une par une : le compte de l'agent monte jusqu'à « jusqua »."""
        self.dire(*(jetons(n) for n in range(self.pris + pas, jusqua + 1, pas)))
        self.pris = jusqua

    def couper(self):
        self.dits.append('couper')
        self.dire(None)


@pytest.fixture
def ouvriers(monkeypatch):
    """La liste des agents ouverts, dans l'ordre."""
    c = type('Celui-ci', (Ouvrier,), {'tous': []})
    monkeypatch.setattr(conduite, 'conducteur', lambda agent: c)
    monkeypatch.setattr(ressources, 'RELIRE', 0.3)              # la vraie valeur a son essai
    return c.tous


def attendre(quoi, secondes=30):
    fin = time.monotonic() + secondes
    while not quoi() and time.monotonic() < fin:
        time.sleep(0.01)
    assert quoi()


def jamais(quoi, secondes=1.2):
    """Rien ne se passe, pendant trois regards au moins."""
    fin = time.monotonic() + secondes
    while time.monotonic() < fin:
        assert not quoi()
        time.sleep(0.02)


def equipe(depot, tmp_path, don, places=3, **k):
    """Une session à qui l'ordinateur permet « places » agents, et l'écran autant qu'il en faut ; S.vu : tout ce que l'écran a reçu, S.ecran : ce qu'il montre."""
    S = une_session(depot, tmp_path, don, places=places if callable(places) else lambda ages: (places, 'coeurs'), **dict({'annonce': ressources.PLAFOND}, **k))
    S.vu, S.ecran = [], {}

    def dire(**x):
        S.vu.append(x)
        S.ecran.update(json.loads(json.dumps(x)))
    S.dire = dire
    return S


@contextlib.contextmanager
def en_marche(S):
    """La session tourne dans son fil, comme dans le lanceur ; sortie : elle est finie, quoi que l'essai ait trouvé. S.rendu : le reçu."""
    f = threading.Thread(target=lambda: setattr(S, 'rendu', S.faire()), daemon=True)
    f.start()
    try:
        yield f
    finally:
        S.arreter('essai')
        f.join(30)
        assert not f.is_alive()


def finie(f):
    f.join(30)
    assert not f.is_alive()


# ================================================================ P1 : le don est un seul
def test_p1_le_don_est_la_somme_de_tous(depot, tmp_path, ouvriers):
    """Trois agents, 900 jetons donnés, des réponses de 10. À 85 %, les trois sont priés de conclure ; au don, les trois sont interrompus. Aucun, à lui seul, n'en a pris la moitié.
    Et la réponse que chacun est en train de finir est comptée d'avance : arrêtés à 870, ils finissent à 900, pas à 930."""
    S = equipe(depot, tmp_path, session.Don('jetons', 900, POIDS), couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        for o in ouvriers:
            o.vol = 10
            o.repondre(240)
        attendre(lambda: S.don.jetons() == 720)
        jamais(lambda: any(o.dits for o in ouvriers), 0.6)      # 720 et trois réponses : 83 %
        ouvriers[0].repondre(260)
        attendre(lambda: all(o.dits == ['conclure'] for o in ouvriers))      # 740 et trois réponses : 85 % et un peu
        assert S.raison is None
        ouvriers[1].repondre(360)
        attendre(lambda: S.don.jetons() == 860)
        jamais(lambda: S.raison, 0.6)
        ouvriers[1].repondre(370)
        finie(f)
    assert [o.dits for o in ouvriers] == [['conclure', 'interrompre']] * 3 and S.rendu['raison'] == 'don' and S.rendu['jetons'] == 900 and S.rendu['taches'] == 3


def test_p1_le_pourcentage_est_celui_du_compte(depot, tmp_path, ouvriers):
    """L'éditeur dit le même nombre à tous : ce n'est pas la part de chacun. Trois agents qui lisent « 43 » ont pris trois points ensemble, pas neuf."""
    S = equipe(depot, tmp_path, SEMAINE(4, par_point=1000), couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        for o in ouvriers:
            o.repondre(1000, 100)
        attendre(lambda: S.don.jetons() == 3000)
        for o in ouvriers:
            o.dire(SEMAINE_A(43))
        attendre(lambda: S.don.points() == 3)
        jamais(lambda: S.raison, 0.6)
        ouvriers[2].dire(SEMAINE_A(44))
        finie(f)
    assert S.rendu['raison'] == 'don' and S.rendu['points'] == 4 and all('interrompre' in o.dits for o in ouvriers)


def test_p1_pas_de_tache_de_plus_si_les_autres_vont_tout_prendre(depot, tmp_path, ouvriers):
    """1000 jetons, 400 par tâche, de la place pour cinq : deux partent, pas trois. L'un finit après 100 seulement : il reste de quoi en finir une de plus, elle part."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1000, POIDS), 5, couts={'controle': 400, 'relecture': 400})
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 2)
        jamais(lambda: len(ouvriers) > 2)
        assert (S.ecran['permis'], S.ecran['limite']) == (2, 'don') and S.raison is None
        ouvriers[0].dire(jetons(100), FIN)
        attendre(lambda: len(ouvriers) == 3)
        jamais(lambda: len(ouvriers) > 3)


def test_p1_ce_que_les_autres_ont_deja_pris_n_est_pas_compte_deux_fois(depot, tmp_path):
    """Il reste à chacun son prix moins ce qu'il a déjà pris ; et un quart de son prix, au moins, s'il l'a dépassé."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1000, POIDS), couts={'controle': 400})
    for i in range(2):
        S._inscrire('controle', 'prob-%010d' % i, '')
    prend = lambda *n: [S.don.compter(dict(dict.fromkeys(conduite.JETONS, 0), neuf=x), i + 1) for i, x in enumerate(n)] and (S.don.sauts.clear() or S._assez('controle'))      # sans les réponses en route : elles ont leur essai
    assert [prend(0, 0), prend(100, 100), prend(350, 300), prend(300, 100)] == [False, False, False, False]      # 400 + 2 × 400 ; 400 + 2 × 300 sur 800 ; 400 + 100 + 100 sur 350
    S.don.valeur = 1200
    assert prend(0, 0) and prend(200, 200) and not prend(600, 200)      # 400 + 100 (un quart) + 200 sur 400


def test_p1_la_plus_grosse_reponse():
    """Ce qu'un agent a pris entre deux de ses comptes. La plus grosse vue ici, pas la dernière ; sans le dernier compte d'une tâche finie, où l'outil ajoute parfois ce qu'il n'avait pas dit en route."""
    d = session.Don('jetons', 1000, POIDS)
    vus = []
    for qui, n in ((1, 30), (2, 20), (1, 80), (1, 90), (2, 25)):
        d.compter(jetons(n)['jetons'], qui)
        vus.append(d.reponse())
    assert vus == [30, 30, 50, 50, 50]
    d.solder(None, 1)
    d.compter(jetons(500)['jetons'], 2)
    assert d.reponse() == 475
    d.solder(None, 2)
    assert d.reponse() == 50                                    # 50 reste après la tâche ; les 475 du dernier compte, non
    d.compter(jetons(60)['jetons'], 3)
    d.compter(jetons(40)['jetons'], 3)
    assert d.reponse() == 60                                    # un compte corrigé vers le bas n'est pas une réponse


def test_p1_ce_que_prendront_les_reponses_en_route():
    """Une part du don par agent, dès qu'ils sont deux. Un seul : rien, comme avant. En dollars, chaque outil a son plafond ; en minutes, c'est l'horloge."""
    def don(genre, valeur=1000, **k):
        d = session.Don(genre, valeur, POIDS, 'semaine', 40, **k)
        d.compter(jetons(50)['jetons'], 1)
        return d
    assert [don('jetons').en_vol(n) for n in (0, 1, 2, 10)] == [0, 0, 0.1, 0.5]
    assert don('part', 5, par_point=100).en_vol(4) == pytest.approx(0.4) and don('part', 5).en_vol(4) == 0      # deux points sur cinq ; rien lu, rien à traduire
    d = don('part', 5)
    d.lire({'semaine': 40})
    assert d.en_vol(4) == pytest.approx(0.8)                    # aucun point n'est passé : il en vaut au moins ce qui a été pris, cinquante jetons
    assert don('dollars').en_vol(4) == don('minutes').en_vol(4) == 0


def test_p1_un_agent_de_plus_compte_aussi_les_reponses_en_route(depot, tmp_path):
    """200 jetons par tâche, un agent au travail qui en a pris 100 : le deuxième demande 200, plus 100 pour finir le premier, plus une réponse de 100 pour chacun des deux."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1000, POIDS), couts={'controle': 200})
    S._inscrire('controle', 'prob-0000000001', '')
    S.don.compter(jetons(100)['jetons'], 1)
    for valeur, oui in ((1000, True), (610, True), (590, False)):      # 100 pris, 300 à prendre, 200 en route : 600
        S.don.valeur = valeur
        assert S._assez('controle') == oui, valeur
    S = equipe(depot, tmp_path, session.Don('jetons', 1000, POIDS), couts={'controle': 10})
    for i, n in ((1, 60), (2, 700)):
        S._inscrire('controle', 'prob-000000000%d' % i, '')
        S.don.compter(jetons(n)['jetons'], i)
    S.don.sauts[2] = 60, 0
    assert not S._assez('controle')                             # 76 %, et deux réponses de 60 : 88 %. Les autres sont priés de conclure, même s'il reste de quoi payer dix jetons de plus
    S.don.sauts = {1: (0, 40)}
    assert S._assez('controle')                                 # 84 % : pas encore


def test_p1_a_plusieurs_on_ne_depasse_pas_plus_qu_a_un(depot, tmp_path, ouvriers):
    """Autant d'agents que l'essai a de tâches, bien plus chères que prévu, et des réponses de cent jetons, une seule de deux cents : chacun finit la sienne après l'arrêt, et le don tient."""
    S = equipe(depot, tmp_path, session.Don('jetons', 10_000, POIDS), 20, couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        attendre(lambda: S.ecran.get('limite') == 'taches' and len(ouvriers) == S.ecran['permis'])
        n, fin = len(ouvriers), time.monotonic() + 60
        for o in ouvriers:
            o.vol = 200
        ouvriers[0].repondre(200, 200)
        while not S.raison and time.monotonic() < fin:
            for o in ouvriers:
                o.repondre(o.pris + 100, 100)
            time.sleep(0.6)                                     # le garde regarde quatre fois par seconde
        finie(f)
    assert n >= 6 and S.rendu['raison'] == 'don' and 9_000 < S.rendu['jetons'] <= 10_000 + 100 * n      # un tour de réponses au plus, entre deux regards ; sans les compter d'avance, deux cents de plus par agent


def test_p1_la_premiere_part_toujours(depot, tmp_path, ouvriers):
    """Même sans place et sans de quoi la finir : la personne vient de le demander. La deuxième, non : il ne reste pas de quoi la finir, et la session le dit au lieu d'attendre."""
    S = equipe(depot, tmp_path, session.Don('jetons', 100, POIDS), lambda ages: (0, 'memoire'), couts={'controle': 5000, 'relecture': 5000})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 1)
        ouvriers[0].dire(jetons(50), FIN)
        finie(f)
    assert (S.rendu['raison'], S.rendu['taches'], len(ouvriers)) == ('reste_trop_peu', 1, 1)


def test_p1_sans_point_mesure_la_place_s_ouvre_a_mesure(depot, tmp_path, ouvriers):
    """Première session sur cet abonnement : personne ne sait ce que vaut un point. Le deuxième agent attend que le premier ait assez pris pour le borner, puis il part."""
    S = equipe(depot, tmp_path, SEMAINE(10), 2, couts={'controle': 1000, 'relecture': 1000})
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 1)
        ouvriers[0].dire(jetons(100), SEMAINE_A(40))            # neuf points à cent jetons au moins : 900, il en faut 1000 et 900
        jamais(lambda: len(ouvriers) > 1)
        assert S.ecran['limite'] == 'don'
        ouvriers[0].dire(jetons(300), SEMAINE_A(40))            # 2700, il en faut 1000 et 700
        attendre(lambda: len(ouvriers) == 2)


def test_p1_les_plafonds_en_dollars_ne_depassent_jamais_le_don(depot, tmp_path, ouvriers):
    """Chaque outil a son propre plafond, qui tient même si nos comptes se trompent : leur somme est le don, pas le don fois trois. Celui qui atteint sa part s'arrête seul."""
    S = equipe(depot, tmp_path, session.Don('dollars', 9, POIDS), couts={'controle': 1000, 'relecture': 1000})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        assert sum(o.dollars for o in ouvriers) <= 9.0001 and min(o.dollars for o in ouvriers) >= 2 * 1000 * 5e-6 and ouvriers[0].dollars == pytest.approx(3)
        ouvriers[0].dire(jetons(10), {'fin': None, 'dollars': 3.0, 'plafond': True})
        jamais(lambda: S.raison or len(ouvriers) > 3 or ouvriers[1].dits or ouvriers[2].dits)      # trois dollars pris, six promis aux deux autres : il ne reste rien à promettre à un quatrième
        assert S.ecran['limite'] == 'don' and S.couts != {} and S.faites == []      # coupée par sa part : la tâche reste à faire
        ouvriers[1].dire(jetons(10), {'fin': None, 'dollars': 0.5})
        attendre(lambda: len(ouvriers) == 5)                    # deux et demi rendus, à deux
        assert f.is_alive() and 3 + 0.5 + sum(o.dollars for o in ouvriers[2:]) == pytest.approx(9)
        ouvriers[4].dire(jetons(10), {'fin': None, 'dollars': 1.25, 'plafond': True})      # il avait tout ce qui restait à promettre, mais deux autres travaillent encore avec le leur
        jamais(lambda: S.raison or ouvriers[2].dits, 0.6)
    assert S.rendu['raison'] == 'essai'
    seul = equipe(depot, tmp_path, session.Don('dollars', 9, POIDS), 1)
    with en_marche(seul) as f:
        attendre(lambda: len(ouvriers) == 6)
        ouvriers[5].dire(jetons(10), {'fin': None, 'dollars': 9.0, 'plafond': True})      # seul, sa part est tout le don
        finie(f)
    assert ouvriers[5].dollars == 9 and seul.rendu['raison'] == 'don'


PRIX = 5e-6                                                    # dollars d'un jeton compté, dans ces essais (une_session)
PARTI = {'fin': 'parti', 'dollars': None}                      # ce que rend le vrai conducteur quand l'agent plante, ou qu'on le coupe


def test_p1_un_agent_parti_sans_compte_garde_ses_dollars():
    """Le compte seul. Ce qu'on avait estimé reste donné ; ce qui manque pour aller à son plafond, il l'a peut-être pris : « doute »."""
    def solde(dollars, vus, genre='dollars', plafond=3):
        d = session.Don(genre, 9, POIDS)
        if vus:
            d.compter(jetons(vus)['jetons'], 1)
        assert d.solder(dollars, 1, PRIX, plafond) == vus and d.jetons() == vus and d.solder(0, 1, PRIX, plafond) == 0      # le second appel ne trouve plus rien
        return round(d.dollars, 6), round(d.doute, 6)
    assert solde(None, 200_000) == (1.0, 2.0) and solde(None, 0) == (3, 0) and solde(None, 800_000) == (4.0, 0)      # vu ; rien vu ; vu plus que son plafond
    assert solde(0.0, 200_000) == (1.0, 2.0) and solde(0.0, 0) == (0, 0) and solde(0.5, 200_000) == (0.5, 0)      # zéro après des jetons n'est pas un compte ; zéro sans rien, si ; un vrai compte vaut mieux que le nôtre
    assert solde(None, 200_000, 'part') == (0, 0) and solde(None, 0, 'jetons') == (0, 0)      # Codex ne dit jamais de dollars, et son don n'en est pas un


@pytest.mark.parametrize('vus, compte', [(580_000, 2.9), (100_000, 0.5), (0, 3.0)], ids=['presque-tout', 'nos-comptes-se-trompent', 'rien-vu'])
def test_p1_une_panne_ne_rend_pas_ses_dollars(depot, tmp_path, ouvriers, vus, compte):
    """Neuf dollars, trois agents à trois dollars. Le premier plante. On a pu mal compter ce qu'il a pris : son outil lui en permettait trois, donc trois ne sont plus à personne."""
    S = equipe(depot, tmp_path, session.Don('dollars', 9, POIDS), couts={'controle': 1000, 'relecture': 1000})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        for o in ouvriers[1:]:
            o.dire(jetons(100_000))
        ouvriers[0].dire(*[jetons(vus)] * bool(vus), PARTI)
        attendre(lambda: len(S.postes) == 2 and S.don.jetons() == vus + 200_000)
        assert S.don.estimes(PRIX) == pytest.approx(compte + 1) and S.ecran['dollars'] == pytest.approx(compte + 1)
        jamais(lambda: S.raison or len(ouvriers) > 3)           # trois peut-être pris, six promis aux deux autres : rien pour un quatrième
        ouvriers[1].dire({'fin': None, 'dollars': 0.5})
        ouvriers[2].dire({'fin': None, 'dollars': 0.5})
        attendre(lambda: len(ouvriers) == 6)                    # cinq dollars rendus : trois autres se les partagent
        assert f.is_alive() and 4.95 < sum(o.dollars for o in ouvriers[3:]) <= 5 + 1e-9
    assert S.rendu['dollars'] == pytest.approx(compte + 1 + 3 * 0.1)      # à la fin, chacun des trois derniers a dit dix centimes


def test_p1_trois_agents_coupes_ensemble_gardent_leurs_dollars(depot, tmp_path, ouvriers, monkeypatch):
    """Leur temps est fini, ils n'entendent rien, on les coupe : un dollar chacun, et aucun ne repart avec. (Un dollar : plus gros, les réponses en route, comptées d'avance, finiraient la session au don.)"""
    monkeypatch.setattr(session, 'REPONDRE', 1)
    S = equipe(depot, tmp_path, session.Don('dollars', 9, POIDS), couts={'controle': 1000, 'relecture': 1000}, minutes=dict.fromkeys(session.MINUTES, 0.03))
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        for o in ouvriers:
            o.sourd, o.couper = True, lambda o=o: o.dits.append('couper') or o.dire(PARTI)
            o.dire(jetons(200_000))
        finie(f)
    assert len(ouvriers) == 3 and all(o.dits[-1] == 'couper' for o in ouvriers) and S.rendu['raison'] == 'panne' and S.rendu['dollars'] == pytest.approx(3.0) and S.don.doute == pytest.approx(6.0)


def test_p1_un_agent_seul_qui_plante_avait_tout_le_don(depot, tmp_path, ouvriers):
    """À un seul, son outil a tout le don pour plafond. Il plante après un dollar vu : on ne sait pas ce qu'il a pris, personne ne repart avec le reste, et la session dit pourquoi."""
    S = equipe(depot, tmp_path, session.Don('dollars', 9, POIDS), 1, couts={'controle': 1000, 'relecture': 1000})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 1)
        ouvriers[0].dire(jetons(200_000), PARTI)
        finie(f)
    assert ouvriers[0].dollars == 9 and len(ouvriers) == 1 and (S.rendu['raison'], S.rendu['pannes'], S.rendu['dollars']) == ('panne', ['parti'], 1.0)


def test_p1_les_plafonds_s_arrondissent_vers_le_bas(depot, tmp_path, ouvriers):
    """L'outil reçoit deux décimales : dix dollars à six agents, 1,67 chacun, feraient 10,02."""
    S = equipe(depot, tmp_path, session.Don('dollars', 10, POIDS), 6, couts={'controle': 100, 'relecture': 100})
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 6)
        assert 9.9 < sum(float('%.2f' % max(o.dollars, 0.01)) for o in ouvriers) <= 10 + 1e-9
        ouvriers[0].dire({'fin': None, 'dollars': ouvriers[0].dollars - 0.005})      # un demi-centime rendu : l'outil n'accepte pas moins d'un centime, personne ne part avec
        attendre(lambda: len(S.postes) == 5)
        jamais(lambda: len(ouvriers) > 6)


# ================================================================ P2 : jamais deux fois la même tâche
def test_p2_chacun_sa_tache_et_une_voix_par_question(depot, tmp_path, ouvriers):
    """Autant d'agents que l'essai a de tâches : toutes différentes, et une seule par question."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), 20, couts={'controle': 10, 'relecture': 10})
    with en_marche(S):
        attendre(lambda: S.ecran.get('limite') == 'taches' and len(ouvriers) == S.ecran['permis'])
        vises = [o.vise for o in ouvriers]
        assert len(vises) == len(set(vises)) >= 6 and len({p.question for p in S.postes.values()}) == len(vises)
        jamais(lambda: len(ouvriers) > len(vises), 0.6)
        assert S.raison is None                                 # rien à prendre, mais d'autres travaillent : ce n'est pas fini


def test_p2_une_question_en_cours_est_prise_pour_qui_donne_un_avis(depot, tmp_path):
    """Le dépôt n'accepte d'un compte qu'un avis par question (W.voix) : deux agents de la même session ne la jugent pas ensemble. Qui ne donne pas d'avis n'est pas gêné."""
    S = equipe(depot, tmp_path, SEMAINE(5))
    S.W = type('W', (), {'SANS_ACCENT': {'contrôle': 'controle', 'démenti': 'dementi'}, 'CREES': ('g',), 'voix': staticmethod(lambda t: t['sur']), 'cle_mot': staticmethod(lambda x: (x.lower(),)),
                         'taches': staticmethod(lambda w: {n: [('tent-' + x if n == 'rejeu' else x, x, None) for x in 'abc'] for n in ('contrôle', 'démenti', 'rejeu', 'tentative')})})
    w = type('w', (), {'pages': {'g': [{'identifiant': 'ctrl-1', 'sur': 'c', 'agent': 'Controle-%s-1' % S.bac[7:]}]}})
    libres = lambda m: ''.join(i for _, v, i in S.libres(w, m))
    assert [libres(m) for m in ('controle', 'dementi', 'rejeu', 'tentative')] == ['abc'] * 4
    S.questions['a'] = 'a'
    S._inscrire('controle', 'a', '')                            # il a déjà écrit « ctrl-1 » sur la question c, et n'a pas encore fini
    assert [libres(m) for m in ('controle', 'dementi', 'tentative')] == ['b', 'b', 'bc'] and libres('rejeu') == 'bc'      # refaire tent-c : une autre voix que celle de c
    S._retirer('a')
    assert libres('dementi') == 'bc'                            # il est parti sans rien rendre de compté : la question c redevient libre ; a, déjà ouverte dans cette session, non


def test_p2_le_choix_se_fait_un_fil_a_la_fois(depot, tmp_path, ouvriers, monkeypatch):
    """Deux choix ensemble verraient la même tâche libre. Ici un choix lent, pendant que des agents finissent et rangent ce qu'ils ont rendu."""
    dedans, plus, qui = [], [], set()

    def lent(nom):
        vrai = getattr(session.Session, nom)

        def g(self, *a):
            dedans.append(1)
            plus.append(len(dedans))
            nom == 'prochaine' and qui.add(threading.get_ident())
            time.sleep(0.05)
            try:
                return vrai(self, *a)
            finally:
                dedans.pop()
        monkeypatch.setattr(session.Session, nom, g)
    lent('prochaine')
    lent('_de_lui')                                             # ranger, c'est aussi changer ce qui est libre
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), 4, couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        servis = 0
        while f.is_alive() and servis < 30:                     # une tâche rendue libre à tort reviendrait sans fin
            for o in ouvriers[servis:]:
                o.dire(jetons(5), FIN)
                servis += 1
            time.sleep(0.005)
    vises = [o.vise for o in ouvriers]
    assert S.rendu['raison'] == 'fini' and len(vises) == len(set(vises)) >= 6 and max(plus) == 1 and len(qui) == 1


def test_p2_la_place_ne_se_rend_qu_a_la_fin(depot, tmp_path, ouvriers, monkeypatch):
    """La tâche suivante part quand celle-ci est tout à fait finie, pas un instant avant : un agent à la fois veut dire un."""
    vrai, dedans, plus = session.Session.une_tache, [], []

    def une_tache(self, *a):
        dedans.append(1)
        plus.append(len(dedans))
        vrai(self, *a)
        time.sleep(0.5)
        dedans.pop()
    monkeypatch.setattr(session.Session, 'une_tache', une_tache)
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), 1, couts={'controle': 10, 'relecture': 10})
    with en_marche(S):
        for n in (1, 2, 3):
            attendre(lambda: len(ouvriers) == n)
            ouvriers[-1].dire(jetons(5), FIN)
    assert set(plus) == {1}


def test_p2_un_depot_est_a_celui_qui_l_a_signe(depot, tmp_path):
    """Deux agents déposent en même temps : chacun a sa page dans son compte, et le reçu ne la compte qu'une fois."""
    S = equipe(depot, tmp_path, SEMAINE(5))
    a, b = (S._inscrire('controle', 'prob-%010d' % i, '') for i in range(2))
    w = type('w', (), {'pages': {g: [] for g in S.W.CREES}})
    w.pages['prob'] = [{'identifiant': 'prob-de-a', 'agent': a.nom}, {'identifiant': 'prob-de-b', 'agent': b.nom.upper()}, {'identifiant': 'prob-sans-nom', 'agent': ''}]
    neufs = {'prob-de-a', 'prob-de-b', 'prob-sans-nom'}
    assert S._de_lui(w, neufs, a) == ['prob-de-a', 'prob-sans-nom'] and S._de_lui(w, neufs, b) == ['prob-de-b', 'prob-sans-nom']
    S.deposes += [{'id': 'prob-de-a'}, {'id': 'prob-sans-nom'}]
    S._retirer(a.vise)
    assert S._de_lui(w, neufs, b) == ['prob-de-b']


# ================================================================ P3 : chacun chez soi
def test_p3_chacun_son_dossier_et_son_journal(depot, tmp_path, ouvriers, monkeypatch):
    """L'agent n'écrit que dans son dossier (COSMOS_BAC) : deux agents dans le même liraient et remplaceraient le travail l'un de l'autre. Et l'ordre reste celui d'un agent seul."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), couts={'controle': 10, 'relecture': 10})
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 3)
        bacs, noms = [os.path.join(S.ici, *o.bac.split('/')) for o in ouvriers], [o.bac.split('/')[1] for o in ouvriers]
        assert len(set(bacs)) == 3 and all(os.path.isdir(b) and os.listdir(b) == ['ordre.txt'] and os.path.dirname(b) == os.path.join(S.ici, S.bac) for b in bacs)
        assert [o.env['COSMOS_BAC'] for o in ouvriers] == bacs and sorted(o.journal.name for o in ouvriers) == sorted(b + '.jsonl' for b in bacs)
        for o, b, n in zip(ouvriers, bacs, noms):
            with open(os.path.join(b, 'ordre.txt'), encoding='utf-8') as f:
                assert f.read() == o.ordre
            assert 'Travaille seul : n\'ouvre aucun autre agent' in o.ordre and '--agent ' + n in o.ordre and o.vise in o.ordre and not any(x in o.ordre for x in noms if x != n)


def test_p3_deux_agents_ouverts_au_meme_instant(tmp_path, monkeypatch):
    """Là où « python » n'est pas à côté du programme (Linux, macOS), chaque ouverture écrit ce petit fichier, puis le met en place : pas deux fois sous le même nom provisoire, l'un partirait avec celui de l'autre."""
    noms, ensemble = [], threading.Barrier(3)
    monkeypatch.setattr(conduite.sys, 'executable', str(tmp_path / 'ailleurs' / 'python3'))
    monkeypatch.setattr(conduite.os, 'replace', lambda de, vers: noms.append(de) or ensemble.wait(20))
    fils = [threading.Thread(target=conduite.environnement, args=(False, str(tmp_path / 'moi'), str(tmp_path / 'bac'))) for _ in range(3)]
    for f in fils:
        f.start()
    for f in fils:
        f.join(30)
    assert len(noms) == len(set(noms)) == 3


# ================================================================ P4 : l'arrêt arrête tout
RAISONS = [({'cle': True}, 'payant'), ({'pris': {'semaine': 40}, 'payant': True, 'refuse': False}, 'payant'), ({'pris': {}, 'payant': False, 'refuse': True}, 'limite'), (SEMAINE_A(40, cinq_heures=98), 'limite'),
           ({'fin': 'outil inconnu', 'dollars': None, 'inconnu': True}, 'panne'), ({'fin': None, 'dollars': 15.0, 'plafond': True}, 'don'), ({'fait': 'x'}, 'erreur')]


@pytest.mark.parametrize('dit, raison', RAISONS, ids=['cle', 'credits', 'refus', 'cinq-heures', 'outil', 'plafond', 'faute-a-nous'])
def test_p4_ce_qui_arrete_la_session_arrete_tous_les_agents(depot, tmp_path, ouvriers, dit, raison):
    """Dit par un seul, à lui seul : les deux autres sont interrompus aussi, et aucun ne s'ouvre après."""
    S = equipe(depot, tmp_path, SEMAINE(50, par_point=1e6), couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        ouvriers[1].dire(jetons(10), dit)
        finie(f)
    assert S.rendu['raison'] == raison and len(ouvriers) == 3 and all(o.fini for o in ouvriers) and [ouvriers[i].dits for i in (0, 2)] == [['interrompre']] * 2
    assert len(S.rendu['pannes']) == (raison in ('panne', 'erreur'))      # ceux que nous avons arrêtés ne sont pas en panne


def test_p4_arreter_arrete_tous_les_agents_meme_sourds(depot, tmp_path, ouvriers):
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        ouvriers[1].sourd = True
        t = time.monotonic()
        S.arreter()
        finie(f)
    assert time.monotonic() - t < 10 and [o.dits for o in ouvriers] == [['interrompre'], ['interrompre', 'couper'], ['interrompre']] and all(o.fini for o in ouvriers)
    assert S.rendu['raison'] == 'personne' and not S.equipe() and S.ecran['agents'] == [] and S.ecran['phase'] == 'arrete'


def test_p4_la_panne_d_une_tache_laisse_les_autres_travailler(depot, tmp_path, ouvriers):
    """Aujourd'hui, une panne après du travail laisse la session continuer ; la deuxième l'arrête. À plusieurs aussi."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        ouvriers[0].dire(jetons(10), {'fin': 'en feu', 'dollars': None})
        attendre(lambda: len(ouvriers) == 4)
        jamais(lambda: S.raison or ouvriers[1].dits or ouvriers[2].dits, 0.6)
        ouvriers[1].dire(jetons(10), {'fin': 'en feu', 'dollars': None})
        finie(f)
    assert S.rendu['raison'] == 'panne' and S.rendu['pannes'] == ['en feu'] * 2 and ouvriers[2].dits == ['interrompre']


def test_p4_le_temps_d_une_tache_n_arrete_qu_elle(depot, tmp_path, ouvriers):
    """L'écran d'une session ne dit « arrêt » que si tout s'arrête."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), 2, couts={'controle': 10, 'relecture': 10}, minutes={'controle': 0.01})
    with en_marche(S):
        attendre(lambda: any(o.metier == 'controle' and o.dits for o in ouvriers))
        lot = next(o for o in ouvriers if o.metier == 'relecture')
        assert S.raison is None and not lot.dits and not any(x.get('phase') == 'arrete' for x in S.vu)


def test_p4_fermer_le_lanceur_arrete_tous_les_programmes(tmp_path, depot, monkeypatch):  # noqa: F811
    """De vrais programmes cette fois (les faux agents) : trois sont ouverts, le lanceur se ferme, plus aucun ne vit, et aucune place ne reste réservée."""
    L = pret(tmp_path, seance={'tours': 5000, 'pause': 0.05, 'prend': True})
    monkeypatch.setattr(L.machine, 'permis', lambda *a: (3, 'coeurs'))
    L.couts = {'jetons': {'controle': 10, 'relecture': 10}}
    monkeypatch.setattr(L, 'par_point', lambda *a: 10_000_000)
    donner(L, 'part', 50, attendre=None, agents=3)
    pids = tmp_path / 'faux' / 'agents.txt'
    try:
        attendre(lambda: len(L.etat['session'].get('agents') or []) == 3 and pids.exists() and len(pids.read_text().splitlines()) == 3)
    finally:
        L.arreter()
        L.fil.join(40)
    r = recu(tmp_path)
    assert not L.fil.is_alive() and r['raison'] == 'fermee' and r['taches'] == r['ensemble'] == 3 and morts(tmp_path) and not prises(depot)
    base.au_repos()


def test_p4_ouvert_juste_apres_l_arret_coupe_tout_de_suite(depot, tmp_path, ouvriers, monkeypatch):
    """La personne arrête pendant qu'un programme s'ouvre : il est coupé dès qu'il est là, sans attendre son garde. Il n'a rien fait : rien n'est compté."""
    S = equipe(depot, tmp_path, session.Don('dollars', 9, POIDS), couts={'controle': 1000, 'relecture': 1000})
    c = conduite.conducteur({})

    def ouvrir(*a, **k):
        o = c(*a, **k)
        S.arreter()
        return o
    monkeypatch.setattr(conduite, 'conducteur', lambda agent: ouvrir)
    with en_marche(S) as f:
        finie(f)
    assert 1 <= len(ouvriers) <= 3 and all(o.dits == ['couper'] for o in ouvriers) and (S.rendu['raison'], S.rendu['dollars'], S.rendu['pannes'], S.rendu['faites']) == ('personne', 0, [], [])


@pytest.mark.parametrize('refus', [3, 10_000], ids=['un-instant', 'toujours'])
def test_p4_une_reservation_lue_par_un_autre_n_arrete_rien(depot, tmp_path, ouvriers, monkeypatch, refus):
    """L'agent tombe en panne sans rendre sa place, et un autre programme lit sa réservation : Windows refuse de l'effacer. On réessaie un court moment, puis elle finit seule ; les autres travaillent."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), couts={'controle': 10, 'relecture': 10})
    vrai, essais = os.remove, []

    def remove(f, *a, **k):
        if os.path.basename(str(f)).startswith('prise-'):
            essais.append(1)
            if len(essais) <= refus:
                raise PermissionError(13, 'lue par un autre')
        return vrai(f, *a, **k)
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 3)
        o = next(o for o in ouvriers if o.metier == 'controle')
        r = subprocess.run([sys.executable, '-B', 'outils/wiki.py', 'prendre', 'controle', '--vise', o.vise, '--agent', o.bac.split('/')[1], '--minutes', '60'], cwd=str(depot / 'wiki'), capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0 and len(prises(depot)) == 1, r.stdout + r.stderr
        monkeypatch.setattr(os, 'remove', remove)
        o.dire(jetons(10), {'fin': 'en feu', 'dollars': None})
        attendre(lambda: len(ouvriers) == 4)                    # sa place est rendue, un autre part
        jamais(lambda: S.raison or any(x.dits for x in ouvriers if x is not o), 0.6)
        assert S.pannes == ['en feu'] and len(prises(depot)) == (refus > 100) and S.payes[0][1] == 10
        monkeypatch.setattr(os, 'remove', vrai)


# ================================================================ P5 : ce que l'ordinateur permet
GRAND = {'coeurs': 16, 'memoire': 32 * ressources.GO, 'libre': 24 * ressources.GO, 'oisif': 1.0}
PART = lambda p: {'mode': 'part', 'part': p}
ADAPTATIF = {'mode': 'adaptatif'}


def test_p5_le_calcul(monkeypatch):
    """16 cœurs, 32 Go, un Go et un cœur par agent : ce qui manque le premier limite, et le mot le dit."""
    c = lambda r, ages=(), agent=EN_LIGNE, **m: ressources.combien(r, dict(GRAND, **m), ages, agent)
    assert c({'mode': 'un'}) == (1, 'reglage') and c(PART(0.8)) == (12, 'reglage') and c(PART(1.0)) == (16, 'coeurs') and c(ADAPTATIF) == (14, 'coeurs')
    assert c(PART(0.1)) == (1, 'reglage') and c(PART(0.1), coeurs=2) == (1, 'reglage')      # la plus petite part laisse un agent
    assert c(PART(1.0), libre=5.5 * ressources.GO) == (5, 'memoire') and c(ADAPTATIF, libre=5.5 * ressources.GO) == (2, 'memoire')      # 5,5 Go libres, moins 3,2 pour les autres usages
    assert c(PART(1.0), oisif=0.5) == (8, 'coeurs') and c(ADAPTATIF, oisif=0.5) == (6, 'coeurs')
    assert c(ADAPTATIF, oisif=0.05) == c(ADAPTATIF, (1, 200, 200), oisif=0.05) == (1, 'coeurs') and c(PART(1.0), libre=0) == c(PART(1.0), (1, 200, 200), libre=0) == (1, 'memoire')      # quelqu'un joue : un seul, jamais zéro
    assert c(PART(1.0), agent={'cle': 'autre:x', 'famille': 'autre', 'plusieurs': True, 'payant': False}, libre=5.5 * ressources.GO) == (2, 'memoire')      # une commande inconnue : le double


def test_p5_un_agent_installe_ne_rend_que_ce_qu_il_a_pris():
    """Au bout de deux minutes, un agent a pris 0,4 Go, pas le Go qu'on lui compte : le reste, il le prendra peut-être encore. Et jamais plus de place que quand personne ne travaillait."""
    vieux, jeune = ressources.JEUNE + 1, 1
    c = lambda libre, ages, vide=None, agent=EN_LIGNE, **m: ressources.combien(PART(1.0), dict(GRAND, libre=libre * ressources.GO, **m), ages, agent, vide and vide * ressources.GO)[0]
    assert c(3, ()) == c(3, (jeune,) * 3) == 3                  # partis à l'instant : leur place est encore dans ce qui est libre
    assert c(3.6, (vieux,) * 6, 6) == 6 and c(2.1, (vieux,) * 6, 6) == 4      # six de 0,4 Go : six ; de 0,65 : quatre
    assert c(5.4, (vieux,) * 6, 6) == 6 and c(5.4, (vieux,) * 6) == 5      # légers : pas un de plus qu'au départ ; départ jamais vu : rien n'est rendu
    assert c(9, (vieux,) * 6, 6) == 9                           # un autre programme a rendu de la place : elle sert
    assert c(3.6, (vieux,) * 3 + (jeune,) * 3, 6) == 4
    assert c(3.6, (vieux,) * 6, 6, {'cle': 'autre:x', 'famille': 'autre', 'plusieurs': True}) == 1      # une commande inconnue : rien de mesuré, rien de rendu
    assert c(20, (vieux,) * 6, 20, oisif=0.5) == c(20, (), oisif=0.5) == 8      # les cœurs : l'âge ne change rien


def dix_minutes(monkeypatch, ordinateur, prend, reglage, autres=lambda t: 0):
    """Le vrai calcul, par le chemin de la session (Machine.permis), sur un ordinateur simulé : un regard toutes les 15 secondes, un agent part dès qu'il a la place. prend(âge) : les Go d'un agent ;
    autres(t) : les Go pris par les autres programmes depuis le départ. Rend (le nombre permis au départ, tous les suivants, les Go libres au plus bas)."""
    M, nes, permis, bas, t = ressources.Machine(), [], [], ordinateur['libre'], 0
    pris = lambda: ressources.GO * (sum(prend(t - n) for n in nes) + autres(t))
    monkeypatch.setattr(M, 'mesurer', lambda: dict(ordinateur, libre=max(0, ordinateur['libre'] - pris())))
    depart = M.permis(reglage, (), EN_LIGNE)[0]
    for t in range(0, 601, ressources.RELIRE):
        while True:
            permis.append(M.permis(reglage, [t - n for n in nes], EN_LIGNE)[0])
            if len(nes) >= permis[-1]:
                break
            nes.append(t)
        bas = min(bas, ordinateur['libre'] - pris())
    return depart, permis, bas / ressources.GO, len(nes)


PCS = {'8 Go': (8, 8, 4, 0.95), '16 Go': (16, 16, 6, 0.95), '32 Go': (32, 24, 10, 0.95), 'processeur a moitie pris': (64, 16, 60, 0.5)}


@pytest.mark.parametrize('nom', PCS)
@pytest.mark.parametrize('reglage', [{'mode': 'adaptatif'}, {'mode': 'part', 'part': 1.0}], ids=['adaptatif', 'tout'])
def test_p5_le_nombre_ne_monte_pas_parce_que_le_temps_passe(monkeypatch, nom, reglage):
    """Dix minutes. Au bout de deux, un agent est installé ; ce qu'il n'a pas encore pris n'est offert à personne."""
    total, coeurs, libre, oisif = PCS[nom]
    pc = {'coeurs': coeurs, 'memoire': total * ressources.GO, 'libre': libre * ressources.GO, 'oisif': oisif}
    monte = lambda a, b: lambda age: a + (b - a) * min(1, max(0, (age - ressources.JEUNE) / 300))
    for prend in (lambda age: 0.02, lambda age: 0.2, lambda age: 0.4, monte(0.2, 0.65), monte(0.2, 1.0), monte(0.4, 1.0), lambda age: 0.4 * min(1, age / 60)):
        depart, permis, bas, ouverts = dix_minutes(monkeypatch, pc, prend, reglage)
        assert max(permis) <= depart and ouverts <= depart, (nom, depart, permis)
        assert bas >= (0.1 * total if reglage['mode'] == 'adaptatif' else 0) - 1e-6      # même s'ils prennent tout le Go compté, la réserve tient
    depart, permis, _, ouverts = dix_minutes(monkeypatch, pc, lambda age: 0.4 * min(1, age / 60), reglage)
    assert permis[-1] == depart == ouverts                      # 0,4 Go chacun : autant qu'au départ, jusqu'au bout
    if nom != 'processeur a moitie pris':
        assert dix_minutes(monkeypatch, pc, monte(0.4, 1.0), reglage)[1][-1] < depart      # ils grossissent : il baisse
        assert dix_minutes(monkeypatch, pc, lambda age: 0.4, reglage, lambda t: (libre + 0.5 - total) * (t > 300))[1][-1] > depart      # un autre programme rend presque toute la mémoire : il monte


def test_p5_le_plafond():
    """Une machine énorme n'ouvre pas cent agents : pas plus qu'un essaim (wiki.py)."""
    enorme = {'coeurs': 256, 'memoire': 1024 * ressources.GO, 'libre': 1000 * ressources.GO, 'oisif': 1.0}
    assert ressources.combien(PART(1.0), enorme, (), EN_LIGNE) == ressources.combien(ADAPTATIF, enorme, (), EN_LIGNE) == (20, 'plafond')
    assert ressources.PLAFOND == session.wiki(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(la.__file__))))).ESSAIM_AGENTS


def test_p5_un_modele_local_reste_seul():
    """C'est son serveur qui décide de la carte graphique. La commande d'une personne aussi, tant que son fichier ne dit pas le contraire."""
    c = lambda agent: ressources.combien(PART(1.0), GRAND, (), agent)
    assert c({'cle': 'local', 'famille': 'local'}) == c({'cle': 'local', 'famille': 'local', 'plusieurs': True}) == (1, 'modele_local')
    assert c({'cle': 'autre:x', 'famille': 'autre'}) == c({'cle': 'autre:x', 'famille': 'autre', 'plusieurs': 'oui'}) == (1, 'agent')
    M = ressources.Machine()
    M.mesurer = lambda: pytest.fail('mesurer pour rien')
    assert M.permis(PART(1.0), (), {'cle': 'local', 'famille': 'local'}) == (1, 'modele_local') and M.permis({'mode': 'un'}) == (1, 'reglage')


def test_p5_ne_pas_savoir_mesurer_c_est_un_agent(monkeypatch):
    """Et on le dit : « mesure », pas un nombre inventé."""
    def casse(*a):
        raise OSError('rien')
    for ou in ('_windows', '_linux', '_mac'):
        monkeypatch.setattr(ressources, ou, casse)
    for systeme in ('win32', 'linux', 'darwin', 'autre'):
        M = ressources.Machine(systeme)
        assert M.mesurer() is None and M.permis(PART(1.0), (), EN_LIGNE) == M.permis(ADAPTATIF, (), EN_LIGNE) == (1, 'mesure')


def test_p5_cette_machine_se_mesure():
    """La vraie, là où tourne l'essai (Windows, Linux ou macOS)."""
    M = ressources.Machine()
    m = M.mesurer()
    assert m['coeurs'] >= 1 and 0.4 * ressources.GO < m['libre'] + ressources.GO and 0 <= m['libre'] <= m['memoire'] and m['memoire'] > ressources.GO / 2 and 0 <= m['oisif'] <= 1
    t = time.monotonic()
    M.mesurer()
    assert time.monotonic() - t < 5 and 0 <= M.permis(ADAPTATIF, (), EN_LIGNE)[0] <= 20


def test_p5_ce_que_disent_linux_et_macos(monkeypatch):
    """Leurs vrais textes, coupés : ces systèmes ne sont pas là où cet essai est le plus souvent lancé."""
    textes = {'/proc/meminfo': 'MemTotal:       16314572 kB\nMemFree:          812340 kB\nMemAvailable:    9123456 kB\nBuffers:           12 kB\nHugePages_Total:       0\n',
              '/proc/stat': 'cpu  1000 20 300 8000 100 5 6 7 500 0\ncpu0 1 1 1 1 1 1 1 1 1 1\nintr 5\n'}
    assert ressources._linux(textes.get) == (16314572 * 1024, 9123456 * 1024) and ressources._temps_linux(textes.get) == (8100, 9438)
    with pytest.raises(KeyError):
        ressources._linux({'/proc/meminfo': 'MemTotal:       16314572 kB\nMemFree:          812340 kB\n'}.get)      # un vieux noyau : on ne devine pas
    monkeypatch.setattr(os, 'sysconf', {'SC_PHYS_PAGES': 1048576, 'SC_PAGE_SIZE': 16384}.get, raising=False)
    vm = 'Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free:                               10000.\nPages active:                            300000.\nPages inactive:                          200000.\n' \
         'Pages speculative:                         5000.\nPages wired down:                        100000.\nPages purgeable:                           1000.\n"Translation faults":                 123456789.\n'
    assert ressources._mac(vm) == (1048576 * 16384, 216000 * 16384)


def test_p5_le_processeur_se_mesure_entre_deux_regards(monkeypatch):
    """La part libre depuis le regard d'avant ; après une longue pause, celle d'il y a une heure ne dit rien de maintenant."""
    M, h, temps = ressources.Machine('linux'), [100.0], [(0, 0)]
    monkeypatch.setattr(ressources, '_temps_linux', lambda: temps[0])
    monkeypatch.setattr(ressources, 'time', type('t', (), {'monotonic': staticmethod(lambda: h[0]), 'sleep': staticmethod(lambda s: (h.__setitem__(0, h[0] + s), temps.__setitem__(0, (temps[0][0] + 75, temps[0][1] + 100))))}))
    assert M.oisif() == 0.75
    h[0], temps[0] = h[0] + 10, (temps[0][0] + 100, temps[0][1] + 1000)
    assert M.oisif() == pytest.approx(0.1)
    h[0], temps[0] = h[0] + 3600, (temps[0][0], temps[0][1] + 100_000)
    assert M.oisif() == 0.75


def test_p5_rien_n_est_coupe_et_ca_repart(depot, tmp_path, ouvriers):
    """Quelqu'un lance un jeu : les agents au travail finissent, et ne sont pas remplacés. Quand il n'y en a plus un seul, il en part toujours un : la session n'attend jamais à vide. Il quitte son jeu :
    les autres repartent, sans rien demander à personne."""
    place = [(3, 'coeurs')]
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), lambda ages: place[0], couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        place[0] = (0, 'memoire')
        attendre(lambda: (S.ecran['permis'], S.ecran['limite']) == (1, 'memoire'))
        jamais(lambda: any(o.dits or o.fini for o in ouvriers))
        for o in ouvriers[:2]:
            o.dire(jetons(10), FIN)
        attendre(lambda: len(S.equipe()) == 1)
        jamais(lambda: len(ouvriers) > 3 or S.raison)           # un seul travaille encore : personne ne vient à côté de lui
        for n in (4, 5):
            ouvriers[-1].dire(jetons(10), FIN)
            attendre(lambda: len(ouvriers) == n)
            jamais(lambda: len(ouvriers) > n or S.raison, 0.6)
        attendre(lambda: S.ecran['phase'] == 'travaille' and len(S.ecran['agents']) == 1)
        place[0] = (2, 'coeurs')
        attendre(lambda: len(ouvriers) == 6)
        assert S.ecran['phase'] == 'travaille' and S.raison is None and f.is_alive()


PETITS = {'4 Go': {'coeurs': 2, 'memoire': 4 * ressources.GO, 'libre': int(1.2 * ressources.GO), 'oisif': 0.5}, '8 Go': {'coeurs': 4, 'memoire': 8 * ressources.GO, 'libre': int(1.7 * ressources.GO), 'oisif': 0.9},
          'sans rien de libre': {'coeurs': 2, 'memoire': 4 * ressources.GO, 'libre': 0, 'oisif': 0.0}}


@pytest.mark.parametrize('nom', PETITS)
@pytest.mark.parametrize('reglage', [{'mode': 'adaptatif'}, {'mode': 'part', 'part': 0.8}], ids=['adaptatif', 'part'])
def test_p5_un_petit_pc_donne_tout_le_don(depot, tmp_path, ouvriers, nom, reglage):
    """Le vrai calcul sur un petit ordinateur occupé : les tâches s'enchaînent, une à la fois, jusqu'au bout du don."""
    M = ressources.Machine()
    M.mesurer = lambda: PETITS[nom]
    S = equipe(depot, tmp_path, session.Don('jetons', 65, POIDS), lambda ages: M.permis(reglage, ages, EN_LIGNE), couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        for n in range(1, 7):
            attendre(lambda: len(ouvriers) == n, 10)
            ouvriers[-1].dire(jetons(10), FIN)
        finie(f)
    assert S.rendu['jetons'] == 60 and (S.rendu['taches'], S.rendu['ensemble']) == (6, 1) and S.rendu['raison'] == 'reste_trop_peu'      # cinq jetons : pas de quoi en finir une de plus
    assert {x['permis'] for x in S.vu if x.get('permis') is not None} == {1}


def test_p5_la_place_est_relue_avant_chaque_tache_et_toutes_les_trente_secondes(depot, tmp_path, ouvriers, monkeypatch):
    """La vraie durée entre deux regards, puis un compte de ces regards : un avant chaque départ, avec l'âge de ceux qui sont là."""
    monkeypatch.undo()
    assert 0 < ressources.RELIRE <= 30
    c = type('Celui-ci', (Ouvrier,), {'tous': ouvriers})
    monkeypatch.setattr(conduite, 'conducteur', lambda agent: c)
    monkeypatch.setattr(ressources, 'RELIRE', 0.2)
    regards = []
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), lambda ages: regards.append((len(ouvriers), len(ages))) or (3, 'coeurs'), couts={'controle': 10, 'relecture': 10})
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 3)
        assert {a for _, a in regards} >= {0, 1, 2}
        n = len(regards)
        attendre(lambda: len(regards) >= n + 3, 5)              # rien ne bouge, et elle est relue quand même


def test_p5_la_carte_graphique_se_montre_et_rien_de_plus():
    """Lue si son programme est déjà là ; illisible ou absente, tant pis."""
    dit = lambda texte: ressources.carte(['nvidia-smi'], lambda c: (0, texte))
    assert dit('NVIDIA GeForce RTX 3080, 10240, 8704\n') == {'nom': 'NVIDIA GeForce RTX 3080', 'memoire': 10.0, 'libre': 8.5}
    assert dit('NVIDIA-SMI has failed\n') is None and dit('') is None and dit('X, [N/A], [N/A]\n') is None
    assert ressources.carte([], lambda c: pytest.fail('rien à lancer')) is None


# ================================================================ P6 : le réglage de la personne
MAUVAIS = [None, 'adaptatif', 1, [], {}, {'mode': 'tout'}, {'mode': None}, {'mode': ['un']}, {'mode': 'part'}, {'mode': 'part', 'part': 0}, {'mode': 'part', 'part': 0.09}, {'mode': 'part', 'part': 1.01}, {'mode': 'part', 'part': 80},
           {'mode': 'part', 'part': '0.8'}, {'mode': 'part', 'part': True}, {'mode': 'part', 'part': float('nan')}, {'mode': 'part', 'part': None}, {'mode': 'un', 'part': 0.5}, {'mode': 'adaptatif', 'x': 1}, {'mode': 'part', 'part': 0.5, 'x': 1}]
BONS = [{'mode': 'un'}, {'mode': 'adaptatif'}, {'mode': 'part', 'part': 0.1}, {'mode': 'part', 'part': 0.8}, {'mode': 'part', 'part': 1}, {'mode': 'part', 'part': 1.0}]


def test_p6_trois_formes_et_aucune_autre(tmp_path):
    """Contrôlé ici, pas seulement dans la page ; le même contrôle relit le fichier des réglages au départ."""
    L = la.Lanceur(str(tmp_path / 'd'))
    assert L.reglages['puissance'] == la.REGLAGES['puissance'] == ADAPTATIF == L.etat['reglages']['puissance']
    for v in MAUVAIS:
        with pytest.raises(ValueError):
            L.regler('puissance', v)
        (tmp_path / 'd' / 'lanceur' / 'reglages.json').write_text(json.dumps({'puissance': v}), encoding='utf-8')
        assert la.Lanceur(str(tmp_path / 'd')).reglages['puissance'] == ADAPTATIF, v
    assert L.reglages['puissance'] == ADAPTATIF
    for v in BONS:
        L.regler('puissance', v)
        assert L.etat['reglages']['puissance'] == v == la.Lanceur(str(tmp_path / 'd')).reglages['puissance']


def test_p6_la_page_l_envoie_comme_les_autres(tmp_path):
    L = la.Lanceur(str(tmp_path / 'd'))
    with Fenetre(L) as x:
        assert x.agir({'action': 'regler', 'cle': 'puissance', 'valeur': PART(0.8)})[0] == 200 and L.reglages['puissance'] == PART(0.8)
        r = x.agir({'action': 'regler', 'cle': 'puissance', 'valeur': PART(8)})
        assert r[0] == 200 and json.loads(r[1]) == {'refuse': True} and L.reglages['puissance'] == PART(0.8)


def test_p6_une_session_construite_sans_rien_dire_reste_a_un_agent(depot, tmp_path, ouvriers):
    S = une_session(depot, tmp_path, session.Don('jetons', 1e9, POIDS), couts={'controle': 10, 'relecture': 10})
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 1)
        jamais(lambda: len(ouvriers) > 1)
        ouvriers[0].dire(jetons(10), FIN)
        attendre(lambda: len(ouvriers) == 2)
    assert S.rendu['ensemble'] == 1 and S.rendu['taches'] == 2


def test_p6_changer_le_reglage_compte_tout_de_suite(depot, tmp_path, ouvriers, monkeypatch):  # noqa: F811
    """La personne passe de « un » à « tout », au milieu d'une session partie avec trois à l'écran : les suivants partent sans attendre le prochain regard. Et dans l'autre sens, rien n'est coupé."""
    L = pret(tmp_path)
    monkeypatch.setattr(ressources, 'RELIRE', 25)
    monkeypatch.setattr(L.machine, 'mesurer', lambda: dict(GRAND, coeurs=3))
    monkeypatch.setattr(L, 'par_point', lambda *a: 10_000_000)
    L.couts = {'jetons': {'controle': 10, 'relecture': 10}}
    L.regler('puissance', {'mode': 'un'})
    donner(L, 'part', 50, attendre=None, agents=3)
    try:
        attendre(lambda: len(ouvriers) == 1)
        jamais(lambda: len(ouvriers) > 1, 0.6)
        L.regler('puissance', PART(1.0))
        attendre(lambda: len(ouvriers) == 3, 8)
        assert (L.etat['session']['permis'], L.etat['session']['limite']) == (3, 'coeurs')
        L.regler('puissance', {'mode': 'un'})
        attendre(lambda: L.etat['session']['permis'] == 1, 8)
        jamais(lambda: any(o.dits for o in ouvriers), 0.6)
    finally:
        L.agir('arreter', {})
        L.fil.join(30)
    assert L.etat['session']['phase'] == 'finie' and L.etat['session']['ensemble'] == 3
    base.au_repos()


def test_p6_un_reglage_qui_ne_s_ecrit_pas_ne_change_rien(tmp_path, monkeypatch):
    """Un antivirus tient le fichier : le disque, l'écran et le moteur gardent tous les trois l'ancien. Avant, l'écran disait « 1 agent » et le moteur suivait le nouveau."""
    L = la.Lanceur(str(tmp_path / 'd'))
    L.regler('puissance', {'mode': 'un'})
    v, vrai = L.version, os.replace

    def tenu(de, vers):
        raise PermissionError(13, 'tenu ouvert')
    monkeypatch.setattr(la.os, 'replace', tenu)
    with pytest.raises(PermissionError):
        L.regler('puissance', PART(1.0))
    assert L.reglages['puissance'] == L.etat['reglages']['puissance'] == {'mode': 'un'} and L.version == v
    monkeypatch.setattr(la.os, 'replace', vrai)
    assert la.Lanceur(str(tmp_path / 'd')).reglages['puissance'] == {'mode': 'un'}
    L.regler('puissance', PART(1.0))                            # lâché : le même geste compte
    assert L.reglages['puissance'] == L.etat['reglages']['puissance'] == la.Lanceur(str(tmp_path / 'd')).reglages['puissance'] == PART(1.0)


def test_p6_deux_reglages_ensemble_sont_gardes_tous_les_deux(tmp_path, monkeypatch):
    """Le premier s'écrit lentement ; le second ne part pas de ce qui était là avant lui."""
    L, vrai = la.Lanceur(str(tmp_path / 'd')), os.replace
    monkeypatch.setattr(la.os, 'replace', lambda de, vers: time.sleep(0.3) or vrai(de, vers))
    fils = [threading.Thread(target=L.regler, args=x) for x in (('puissance', {'mode': 'un'}), ('theme', 'clair'), ('nom_au_tableau', 'oui'))]
    for f in fils:
        f.start()
    for f in fils:
        f.join(20)
    for r in (L.reglages, L.etat['reglages'], la.Lanceur(str(tmp_path / 'd')).reglages):
        assert (r['puissance'], r['theme'], r['nom_au_tableau']) == ({'mode': 'un'}, 'clair', 'oui')


# ================================================================ l'annonce : le nombre d'agents que l'écran montrait au clic
def lancee(tmp_path, monkeypatch, **demande):
    """Un lanceur dont l'ordinateur permet huit agents, réglé sur « tout », et sa session partie."""
    L = pret(tmp_path)
    monkeypatch.setattr(L.machine, 'mesurer', lambda: dict(GRAND, coeurs=8))
    monkeypatch.setattr(L, 'par_point', lambda *a: 10_000_000)
    L.couts = {'jetons': {'controle': 10, 'relecture': 10}}
    L.regler('puissance', PART(1.0))
    donner(L, 'part', 50, attendre=None, **demande)
    return L


def arretee(L):
    L.agir('arreter', {})
    L.fil.join(30)
    assert not L.fil.is_alive()
    base.au_repos()


@pytest.mark.parametrize('demande', [{'agents': 1}, {}], ids=['un', 'une-page-d-avant'])
def test_annonce_un_seul_agent_jusqu_au_bout(depot, tmp_path, ouvriers, monkeypatch, demande):  # noqa: F811
    """L'écran a dit « 1 agent », ou n'a rien dit : un seul, du début à la fin, alors que l'ordinateur en permet huit."""
    L = lancee(tmp_path, monkeypatch, **demande)
    try:
        for n in range(1, 5):
            attendre(lambda: len(ouvriers) == n)
            jamais(lambda: len(ouvriers) > n, 0.5)
            s = L.etat['session']
            assert (s['annonce'], s['permis'], s['limite'], len(s['agents'])) == (1, 1, 'annonce', 1)
            ouvriers[-1].dire(jetons(10), FIN)
    finally:
        arretee(L)
    assert L.etat['session']['ensemble'] == 1 and L.etat['session']['annonce'] == 1


def test_annonce_trois_jamais_plus(depot, tmp_path, ouvriers, monkeypatch):  # noqa: F811
    """Trois à l'écran, huit possibles : trois. Celui qui finit est remplacé, un par un."""
    L = lancee(tmp_path, monkeypatch, agents=3)
    try:
        for n in range(3, 7):
            attendre(lambda: len(ouvriers) == n)
            jamais(lambda: len(ouvriers) > n or len(L.etat['session']['agents']) > 3, 0.5)
            s = L.etat['session']
            assert (s['annonce'], s['permis'], s['limite']) == (3, 3, 'annonce')
            ouvriers[n - 3].dire(jetons(10), FIN)
    finally:
        arretee(L)
    assert L.etat['session']['ensemble'] == 3


def test_annonce_le_reglage_baisse_mais_ne_monte_pas_au_dessus(depot, tmp_path, ouvriers, monkeypatch):  # noqa: F811
    """Partie avec deux. « Un » : un seul est remplacé, et la raison est le réglage. « Tout » : deux, pas huit ; pour plus, la personne arrête et relance."""
    L = lancee(tmp_path, monkeypatch, agents=2)
    try:
        attendre(lambda: len(ouvriers) == 2)
        L.regler('puissance', {'mode': 'un'})
        attendre(lambda: (L.etat['session']['permis'], L.etat['session']['limite']) == (1, 'reglage'))
        ouvriers[0].dire(jetons(10), FIN)
        attendre(lambda: len(L.etat['session']['agents']) == 1)
        jamais(lambda: len(ouvriers) > 2, 0.6)
        L.regler('puissance', PART(1.0))
        attendre(lambda: len(ouvriers) == 3)
        jamais(lambda: len(ouvriers) > 3)
        assert (L.etat['session']['annonce'], L.etat['session']['permis'], L.etat['session']['limite']) == (2, 2, 'annonce')
    finally:
        arretee(L)
    assert L.etat['session']['ensemble'] == 2


def test_annonce_plus_que_l_ordinateur(depot, tmp_path, ouvriers):
    """L'écran a dit dix, il n'y a plus de place que pour deux : deux, et c'est l'ordinateur qui limite. À égalité aussi."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), 2, couts={'controle': 10, 'relecture': 10}, annonce=10)
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 2)
        jamais(lambda: len(ouvriers) > 2, 0.6)
        assert (S.ecran['annonce'], S.ecran['permis'], S.ecran['limite']) == (10, 2, 'coeurs')
        S.annonce = 2
        S.reveiller()
        jamais(lambda: S.ecran['limite'] != 'coeurs', 0.6)


@pytest.mark.parametrize('faux', [0, -1, 2.5, 3.0, '3', True, None, [3], ressources.PLAFOND + 1, 10_000], ids=repr)
def test_annonce_fausse_n_ouvre_rien(depot, tmp_path, ouvriers, monkeypatch, faux):  # noqa: F811
    with pytest.raises(ValueError):
        lancee(tmp_path, monkeypatch, agents=faux)
    L = la.Lanceur(str(tmp_path / 'donnees'))
    assert not ouvriers and L.fil is None and L.etat['don']['sessions'] == 0


def test_annonce_par_la_page(depot, tmp_path, ouvriers, monkeypatch):  # noqa: F811
    """Le même chemin que la page : une annonce fausse est une demande illisible, et aucune session ne s'ouvre ; la plus grande permise passe, et l'état la dit dès le départ."""
    L = pret(tmp_path)
    demande = {'action': 'partir', 'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}}
    with Fenetre(L) as x:
        assert x.agir(dict(demande, agents=0))[1] == x.agir(dict(demande, agents=ressources.PLAFOND + 1))[1] == b'{"erreur":400}' and L.fil is None and L.etat['session'] == {'phase': 'aucune'}
        monkeypatch.setattr(L, 'donner', lambda *a: None)       # la demande seule
        assert x.agir(dict(demande, agents=ressources.PLAFOND))[1] == b'{}' and L.etat['session']['annonce'] == ressources.PLAFOND
        L.fil.join(10)


# ================================================================ P7 : ce que l'écran reçoit
def test_p7_une_ligne_par_agent_et_les_champs_d_avant(depot, tmp_path, ouvriers):
    """L'écran d'aujourd'hui lit metier, titre, fait, sur : ils disent l'agent qui a parlé en dernier. Le nouveau lit « agents »."""
    place = [(3, 'coeurs')]
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), lambda ages: place[0], couts={'controle': 10, 'relecture': 10})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3 and len(S.ecran['agents']) == 3)
        assert (S.ecran['permis'], S.ecran['limite'], S.ecran['phase']) == (3, 'coeurs', 'travaille')
        ouvriers[2].dire({'fait': 'cherche', 'sur': 'un titre'})
        attendre(lambda: S.ecran['fait'] == 'cherche')
        ouvriers[0].dire({'fait': 'lit', 'sur': 'une page'})
        attendre(lambda: S.ecran['fait'] == 'lit')
        lignes = S.ecran['agents']
        assert [set(x) for x in lignes] == [{'numero', 'metier', 'titre', 'fait', 'sur'}] * 3 and [x['numero'] for x in lignes] == [1, 2, 3]
        par = {o.bac.rsplit('-', 1)[1]: o for o in ouvriers}
        assert all(par[str(x['numero'])].metier == x['metier'] for x in lignes)
        un, trois = (next(x for x in lignes if x['numero'] == int(ouvriers[i].bac.rsplit('-', 1)[1])) for i in (0, 2))
        assert (un['fait'], un['sur']) == ('lit', 'une page') and (trois['fait'], trois['sur']) == ('cherche', 'un titre')
        assert {k: S.ecran[k] for k in un} == un                # en haut : celui qui a parlé en dernier, en entier
        place[0] = (0, 'memoire')                               # personne ne le remplace : sa ligne s'en va quand même, sans attendre qu'un autre parle
        attendre(lambda: S.ecran['limite'] == 'memoire')
        ouvriers[0].dire(jetons(10), FIN)
        attendre(lambda: un['numero'] not in [x['numero'] for x in S.ecran['agents']], 5)
        assert f.is_alive() and len(S.ecran['agents']) == 2 and S.ecran['numero'] in [x['numero'] for x in S.ecran['agents']]


def test_p7_l_accueil_sait_ce_que_chaque_reglage_donnerait(tmp_path, monkeypatch):
    """« 16 cœurs, 32 Go ; à 80 % : jusqu'à N agents à la fois »."""
    L = la.Lanceur(str(tmp_path / 'd'))
    assert L.etat['machine'] == {'phase': 'lecture'}
    m = dict(GRAND)
    monkeypatch.setattr(L.machine, 'mesurer', lambda: m)
    L.choisi = EN_LIGNE
    L.regarder_machine({'nom': 'Carte', 'memoire': 10.0, 'libre': 9.0})
    e = json.loads(L.attendre(0))['machine']
    assert {k: e[k] for k in ('phase', 'coeurs', 'memoire', 'libre', 'carte', 'un_seul')} == {'phase': 'lu', 'coeurs': 16, 'memoire': 32.0, 'libre': 24.0, 'carte': {'nom': 'Carte', 'memoire': 10.0, 'libre': 9.0}, 'un_seul': None}
    assert [x.get('part') for x in e['choix']] == [None, *(k / 10 for k in range(1, 11)), None] and [x['mode'] for x in e['choix']] == ['un', *['part'] * 10, 'adaptatif']
    assert all(ressources.juste({k: v for k, v in x.items() if k in ('mode', 'part')}) for x in e['choix'])      # l'écran peut renvoyer tel quel
    dit = {x.get('part', x['mode']): (x['agents'], x['limite']) for x in e['choix']}
    assert dit['un'] == (1, 'reglage') and dit[0.8] == (12, 'reglage') and dit[1.0] == (16, 'coeurs') and dit['adaptatif'] == (14, 'coeurs')
    v = L.version
    m['libre'] -= ressources.GO // 10
    L.regarder_machine({'nom': 'Carte', 'memoire': 10.0, 'libre': 9.0})
    assert L.version == v                                       # un dixième de Go : la page dort
    m['libre'] = 3 * ressources.GO
    L.regarder_machine()
    assert L.version == v + 1 and L.etat['machine']['libre'] == 3.0 and L.etat['machine']['choix'][-1]['limite'] == 'memoire'
    L.choisi = {'cle': 'local', 'famille': 'local'}
    L.regarder_machine()
    assert L.etat['machine']['un_seul'] == 'modele_local' and {x['agents'] for x in L.etat['machine']['choix']} == {1}
    monkeypatch.setattr(L.machine, 'mesurer', lambda: None)
    L.choisi = EN_LIGNE
    L.regarder_machine()
    assert L.etat['machine']['phase'] == 'inconnu' and L.etat['machine']['memoire'] is None and {x['agents'] for x in L.etat['machine']['choix']} == {1}


def test_p7_l_accueil_se_remplit_tout_seul(tmp_path, monkeypatch):
    """Au départ, puis tant qu'une page regarde ; et tout de suite quand la personne choisit un autre agent."""
    L, vus = la.Lanceur(str(tmp_path / 'd')), []
    monkeypatch.setattr(la.agents, 'places', lambda *a: [])
    monkeypatch.setattr(ressources, 'RELIRE', 0.1)
    monkeypatch.setattr(L, 'regarder_machine', lambda carte: vus.append(1) or setattr(L, 'vue', {}))
    f = threading.Thread(target=L.suivre_la_machine, daemon=True)
    f.start()
    attendre(lambda: vus)
    time.sleep(0.5)
    assert len(vus) == 1                                        # aucune page : rien n'est relu
    L.pages = 1
    attendre(lambda: len(vus) >= 3)
    L.arreter()
    f.join(5)
    assert not f.is_alive()


# ================================================================ P8 : le reçu
def test_p8_le_recu_additionne_tout(depot, tmp_path, ouvriers):
    """Jetons, dollars, tâches de tous ; le plus d'agents ouverts en même temps ; et le lanceur le relit comme les autres."""
    S = equipe(depot, tmp_path, session.Don('dollars', 100, POIDS), couts={'controle': 10, 'relecture': 10})
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 3)
        for k, o in enumerate(ouvriers[:3]):
            o.dire(jetons(100 * (k + 1)), {'fin': None, 'dollars': 0.25 * (k + 1)})
        attendre(lambda: len(ouvriers) == 6 and len(S.payes) == 3)
        for o in ouvriers[3:]:
            o.dire(jetons(1000))
        attendre(lambda: S.don.jetons() == 3600)
    r = S.rendu
    assert r['jetons'] == 3600 and r['bruts']['neuf'] == 3600 and r['dollars'] == pytest.approx(1.5 + 3 * 0.1) and r['taches'] == 6 and r['ensemble'] == 3
    assert sorted(n for _, n, _ in r['couts'][:3]) == [100, 200, 300] and len(r['couts']) == 6 and len(r['faites']) == 3
    avant = {'le', 'travail', 'agent', 'offre', 'raison', 'secondes', 'jetons', 'bruts', 'dollars', 'genre', 'valeur', 'fenetre', 'points', 'taches', 'couts', 'unite', 'faites', 'deposes', 'pannes', 'journal'}
    assert set(r) == avant | {'ensemble'}
    L = la.Lanceur(str(tmp_path / 'd'))
    session.noter(L.a_moi, r)
    assert L.lire_recus()['jetons'] == 3600 and L.lire_recus()['sessions'] == 1 and set(r['faites']) <= L.deja


def test_p8_de_vrais_depots_a_plusieurs(tmp_path, depot, monkeypatch):  # noqa: F811
    """Trois faux programmes ouverts ensemble, qui réservent et déposent vraiment dans le wiki d'essai : chaque page une fois, chaque réservation rendue, chaque compte exact."""
    L = pret(tmp_path, seance={'depose': 1, 'pause': 0.3})
    monkeypatch.setattr(L.machine, 'permis', lambda *a: (3, 'coeurs'))
    monkeypatch.setattr(L, 'par_point', lambda *a: 10_000_000)
    L.couts = {'jetons': {'controle': 10, 'relecture': 10}}
    donner(L, 'part', 50, attendre=None, agents=3)
    try:
        attendre(lambda: len(L.etat['session'].get('deposes') or []) >= 4, 90)
    finally:
        L.agir('arreter', {})
        L.fil.join(40)
    r = recu(tmp_path)
    ids = [d['id'] for d in r['deposes']]
    assert r['raison'] == 'personne' and r['ensemble'] == 3 and len(ids) == len(set(ids)) >= 4 and not prises(depot) and morts(tmp_path) and not r['pannes']
    assert [n for _, n, bien in r['couts'] if bien] == [3 * 800] * len(ids) and L.etat['session']['ensemble'] == 3
    bacs = (tmp_path / 'faux' / 'bacs.txt').read_text(encoding='utf-8').splitlines()
    assert 4 <= len(bacs) == len(set(bacs)) <= r['taches']      # la dernière tâche était parfois choisie, et son agent pas encore ouvert, quand la personne a arrêté
    base.au_repos()


# ================================================================ P9 : les minutes sont celles de l'horloge
def test_p9_les_minutes_ne_se_multiplient_pas(depot, tmp_path, ouvriers, monkeypatch):
    """Une heure donnée finit une heure plus tard, qu'un agent travaille ou trois."""
    S = equipe(depot, tmp_path, session.Don('minutes', 60, POIDS), couts={'controle': 60, 'relecture': 60})
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 3)
        for o in ouvriers:
            o.dire(jetons(10))
        attendre(lambda: S.don.jetons() == 30)
        S.don.debut -= 30 * 60
        assert S.don.part() == pytest.approx(0.5, abs=0.01)
        jamais(lambda: any(o.dits for o in ouvriers), 0.6)
        S.don.debut -= 22 * 60                                  # 52 minutes : 87 %
        attendre(lambda: all(o.dits == ['conclure'] for o in ouvriers))
        S.don.debut -= 9 * 60
        finie(f)
    assert S.rendu['raison'] == 'don' and all(o.dits == ['conclure', 'interrompre'] for o in ouvriers) and S.rendu['unite'] == 'secondes' and all(n < 60 for _, n, _ in S.rendu['couts'])


def test_p9_le_temps_finit_aussi_quand_la_place_manque(depot, tmp_path, ouvriers):
    """La place n'est pas revenue : un agent travaille quand même, et l'heure donnée finit à l'heure."""
    place = [(1, 'coeurs')]
    S = equipe(depot, tmp_path, session.Don('minutes', 60, POIDS), lambda ages: place[0])
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 1)
        place[0] = (0, 'coeurs')
        ouvriers[0].dire(FIN)
        attendre(lambda: len(ouvriers) == 2)
        jamais(lambda: len(ouvriers) > 2 or not f.is_alive(), 0.6)
        S.don.debut -= 3600
        finie(f)
    assert S.rendu['raison'] == 'don' and S.rendu['taches'] == 2 and ouvriers[1].dits[-1] == 'interrompre'


# ================================================================ les comptes, à plusieurs fils
def test_le_don_compte_juste_a_plusieurs_fils():
    """Huit agents comptent et soldent ensemble : pas un jeton perdu, pas un compté deux fois."""
    d = session.Don('jetons', 1e9, POIDS)

    def agent(qui):
        for _ in range(200):
            for n in (1, 2, 3):
                d.compter(dict(dict.fromkeys(conduite.JETONS, 0), neuf=n), qui)
                d.jetons()
            assert d.solder(0.01, qui) == 3 and d.solder(0, qui) == 0
    fils = [threading.Thread(target=agent, args=(k,)) for k in range(8)]
    for f in fils:
        f.start()
    for f in fils:
        f.join(60)
    assert d.jetons() == 8 * 200 * 3 and d.dollars == pytest.approx(16) and not d.en_route


def test_l_editeur_n_est_interroge_que_par_un_agent_a_la_fois(depot, tmp_path):
    """Trois agents sans nouvelle : une question, dont la réponse vaut pour les trois."""
    S, dedans, plus = equipe(depot, tmp_path, SEMAINE(5)), [], []

    def relire():
        dedans.append(1)
        plus.append(len(dedans))
        time.sleep(0.3)
        dedans.pop()
        return {'semaine': 41}
    S.relire = relire
    rendus = []
    fils = [threading.Thread(target=lambda: rendus.append(S._relu(threading.Event()))) for _ in range(3)]
    for f in fils:
        f.start()
    for f in fils:
        f.join(20)
    assert rendus == [True] * 3 and plus == [1]


def test_le_pourcentage_dans_le_desordre():
    """Une réponse lente rapporte un nombre d'avant. Le compte est à 47, parti de 40 : sept points, quel que soit l'ordre."""
    d, t = SEMAINE(20), time.perf_counter()
    assert [d.lire({'semaine': p}) or d.points() for p in (47, 45, 47, 45, 47, 45, 47)] == [7] * 7      # jamais deux baisses de suite : aucune n'est crue
    d = SEMAINE(20)
    assert [d.lire({'semaine': p}) or d.points() for p in (41, 43, 41, 43, 41, 43)] == [1, 3, 3, 3, 3, 3]
    d = SEMAINE(20)
    d.compter(jetons(100)['jetons'], 1)
    d.lire({'semaine': 47}, t + 20)
    d.compter(jetons(300)['jetons'], 1)
    for quand in (10, 11, 12, 19):                              # demandées avant : ignorées, même quatre de suite, et elles ne disent pas où en sont les jetons
        d.lire({'semaine': 45}, t + quand)
    assert (d.points(), d.vu_a, d.basse, d.lectures) == (7, 100, None, 1)
    d.lire({'semaine': 46.5}, t + 15)                           # presque le même nombre, mais d'avant : lui non plus
    assert (d.points(), d.vu_a) == (7, 100)
    d.lire({'semaine': 47}, t + 21)
    assert (d.points(), d.vu_a) == (7, 300)


def test_une_semaine_neuve_se_reconnait_encore():
    """Une grande baisse, confirmée par une lecture demandée après l'arrivée de la première. Ce qui était donné reste donné ; rien de la semaine neuve n'est perdu ; une réponse de l'ancienne semaine n'y change rien."""
    d, t = SEMAINE(20), time.perf_counter()
    d.lire({'semaine': 47}, t - 30)
    d.lire({'semaine': 1}, t - 10)                              # mise de côté
    assert d.points() == 7 and d.basse[0] == 1
    d.lire({'semaine': 1.5}, t - 9)                             # partie avant que la première arrive : les deux étaient peut-être en route ensemble, elle ne confirme rien
    assert d.points() == 7
    d.lire({'semaine': 3})
    assert d.points() == 9 and d.pris == 3                      # sept, et deux depuis « 1 »
    d.lire({'semaine': 47}, t - 20)                             # l'ancienne semaine, très en retard
    assert d.points() == 9 and d.pris == 3
    d.lire({'semaine': 4})
    assert d.points() == 10


def test_chaque_lecture_est_datee_de_sa_question(depot, tmp_path, ouvriers):
    """Deux agents. Le second répond vite et lit 47 ; la longue réponse du premier, partie avant, dit 45 deux fois. Puis la question que nous posons nous-mêmes, doublée par un autre."""
    S = equipe(depot, tmp_path, SEMAINE(50, par_point=1e6), 2, couts={'controle': 10, 'relecture': 10})
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 2)
        ouvriers[0].dire(jetons(10))
        attendre(lambda: S.don.jetons() == 10)
        ouvriers[1].dire(jetons(10), jetons(20), SEMAINE_A(47))
        attendre(lambda: S.don.points() == 7)
        ouvriers[0].dire(SEMAINE_A(45), SEMAINE_A(45), jetons(20))
        attendre(lambda: S.don.jetons() == 40)
        assert S.don.points() == 7 and S.don.basse is None
        S.relire = lambda: S.don.lire({'semaine': 48}) or {'semaine': 45}
        assert S._relu(threading.Event()) and S.don.points() == 8 and S.don.basse is None


def test_la_page_ne_dit_aucun_chemin(depot, tmp_path, ouvriers):
    """Ce que l'écran reçoit d'une équipe : des nombres, des métiers, des titres. Ni dossier, ni nom d'ordinateur."""
    S = equipe(depot, tmp_path, session.Don('jetons', 1e9, POIDS), couts={'controle': 10, 'relecture': 10})
    with en_marche(S):
        attendre(lambda: len(ouvriers) == 3)
    assert not re.search(re.escape(os.path.basename(str(tmp_path))), json.dumps(S.vu, ensure_ascii=False))


def test_p8_une_page_encore_vide_n_est_a_personne():
    """L'outil du wiki crée la page d'un dépôt, puis l'écrit. Lue entre les deux par un autre agent qui finit sa tâche, elle n'a pas encore de nom : elle n'est le dépôt de personne."""
    import types
    faux = types.SimpleNamespace(deposes=[], postes={}, _cle=str, W=types.SimpleNamespace(CREES=()))
    assert session.Session._de_lui(faux, None, {'', 'controle-1'}, None) == ['controle-1']
    assert session.Session._de_lui(faux, None, {''}, None) == []


def test_p1_en_dollars_les_reponses_en_route_sont_comptees(depot, tmp_path, ouvriers):  # noqa: F811
    """Le plafond en dollars de chaque outil ne se regarde qu'entre deux réponses, et un agent interrompu finit la sienne, déjà prise : à huit, huit réponses de trop. Elles sont comptées
    d'avance, comme en jetons : don de 5 dollars, réponses de 10 centimes, pas un centime de plus au reçu (5,60 avant)."""
    prix, rep, don, fins = 5e-6, 20_000, 5, {}
    S = equipe(depot, tmp_path, session.Don('dollars', don, POIDS), 8, couts={'controle': 1000, 'relecture': 1000})

    def finir(o, **k):
        if id(o) not in fins:
            fins[id(o)] = o.pris * prix
            o.dire(jetons(o.pris), dict({'fin': None, 'dollars': round(o.pris * prix, 4)}, **k))

    def interrompre(o):
        def g():
            o.dits.append('interrompre')
            o.pris += rep                                      # la réponse en route se finit quand même
            finir(o)
        return g
    with en_marche(S) as f:
        attendre(lambda: len(ouvriers) == 8)
        tours = 0
        while not S.raison and tours < 3000:
            tours += 1
            for o in ouvriers:
                if 'g' not in o.__dict__:
                    o.g = o.interrompre = interrompre(o)
            vifs = [o for o in ouvriers if id(o) not in fins]
            if not vifs:
                time.sleep(0.1)
                continue
            o = min(vifs, key=lambda o: o.pris)
            o.pris += rep
            if o.pris * prix >= o.dollars:
                finir(o, plafond=True)
            else:
                o.dire(jetons(o.pris))
            time.sleep(0.3)                                    # une réponse ne va pas plus vite que le regard du lanceur (0,25 s)
        finie(f)
    assert S.rendu['raison'] == 'don' and S.rendu['jetons'] * prix <= don + 1e-6, S.rendu

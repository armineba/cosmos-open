# -*- coding: utf-8 -*-
"""L'envoi fait par le lanceur : dès qu'un travail est déposé, puis à la fin de la session, il part sans autre clic, si la personne l'a laissé réglé ainsi.
Seulement ce que ses sessions ont déposé ; jamais deux fois le même texte, jamais un colis douteux, jamais plus que le plafond du wiki (20 tickets par compte en 24 heures)."""
import json
import os
import re
import stat
import threading
import time

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_communaute import horloge  # noqa: F401
from test_lanceur_envoi import corps, en_deux
from test_lanceur_session import LIMITES, appels, brouillon, clone, controler, depot, donner, outil, poser, pret, une_page  # noqa: F401
import droits
import maj
import session


def autre_page(clone, n):
    import test_wiki
    p = brouillon(clone) / 'champs.json'
    p.write_text(json.dumps(dict(test_wiki.PROB, titre='Sol nu et creux de midi %d' % n, **{'cible A': 'solar power [K%d]' % (20 + n), 'source B': 'soil albedo %d' % n,
                                                                                          'Question': 'Un sol nu creuse-t-il le midi, cas %d ?' % n, 'Question in English': 'Does bare soil deepen noon, case %d?' % n})), encoding='utf-8')
    return re.search('prob-' + droits.SIGNES, outil(clone, 'nouvelle', str(p)))[0]


def pretes(tmp_path, clone, monkeypatch, n=2, **gh):
    """n pages contrôlées, déposées par une session de ce lanceur, donc dues au wiki ; un lanceur relié, une session qui vient de finir. Rien n'est encore préparé."""
    monkeypatch.setattr(la, 'PAUSE_ENVOI', 0)
    pages = [une_page(tmp_path, clone)] + [autre_page(clone, i) for i in range(1, n)]
    for page in pages:
        controler(tmp_path, clone, page, 'essai-c')
    poser(tmp_path, gh=dict({'compte': 'une-personne'}, **gh))
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.regler('depot', 'une-personne/wiki')
    L.regarder_github()
    L.poser('session', True, phase='finie', raison='don', deposes=[])
    L.dus, L.pages = set(pages), pages
    return L


def partis(tmp_path):
    return [x for x, _ in corps(tmp_path)].count('create')


def attendre(quoi, secondes=30):
    fin = time.monotonic() + secondes
    while time.monotonic() < fin and not quoi():
        time.sleep(0.1)
    return quoi()


def suivi(tmp_path):
    return json.loads((tmp_path / 'donnees' / 'lanceur' / 'envois_suivi.json').read_text(encoding='utf-8'))


def test_le_reglage_d_origine_est_l_envoi_seul_et_il_se_change(tmp_path, sans_agent):
    L = la.Lanceur(str(tmp_path / 'donnees'))
    assert L.reglages['envoi'] == 'auto'
    L.regler('envoi', 'main')
    assert la.Lanceur(str(tmp_path / 'donnees')).reglages['envoi'] == 'main'
    for faux in ('oui', '', None, 1, 'AUTO', ['auto']):
        with pytest.raises(ValueError):
            L.regler('envoi', faux)


def test_a_la_fin_d_une_session_tout_part_seul(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    L.envoyer_seul()
    e = L.etat['envoi']
    assert partis(tmp_path) == 2 and e['phase'] == 'pret' and e['seul'] and not e['tout'] and e['envoyes'] == 2 == e['a_envoyer'] == e['total'] and all(c['adresse'] for c in e['colis']) and not e.get('faute')
    assert [t for _, t in corps(tmp_path)] == [c['textes'][0] for c in e['colis']]      # ce qui est parti est ce que l'outil a mis en colis, dans l'ordre de l'écran
    assert sorted(json.loads((tmp_path / 'donnees' / 'lanceur' / 'envoyes.json').read_text(encoding='utf-8'))) == sorted(c['nom'] for c in e['colis']) and not L.colis and not L.tout
    assert not L.dus and not L.rates and suivi(tmp_path) == {'dus': [], 'douteux': []}      # plus rien n'est dû, rien n'est douteux, et c'est écrit


def test_la_fin_de_session_appelle_l_envoi_seul(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    monkeypatch.setattr(L, 'chercher_du_neuf', lambda *a: None)
    L.apres_la_session()                                       # dans un fil à part : LANCER et ARRÊTER restent libres
    assert attendre(lambda: partis(tmp_path) == 1 and not L.seul) and L.etat['envoi']['seul'] and L.etat['envoi']['total'] == 1 and L.a_la_fin


def test_une_mise_a_jour_qui_attend_part_apres_l_envoi_de_fin(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    vus = []
    monkeypatch.setattr(L, 'mettre_a_jour', lambda: vus.append(partis(tmp_path)))
    L.poser('maj', phase='prete')
    L.poser('neuf', armee=True)
    L.apres_la_session()
    assert vus == [1] and not L.seul and L.etat['envoi']['total'] == 1      # le travail est parti avant que les outils changent


def test_le_meme_texte_ne_part_jamais_deux_fois(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    L.envoyer_seul()
    L.envoyer_seul()                                           # la session suivante finit : les mêmes colis sont encore là, pas encore acceptés
    assert partis(tmp_path) == 2 and all(c['adresse'] for c in L.etat['envoi']['colis'])
    N = la.Lanceur(str(tmp_path / 'donnees'))                  # le lanceur fermé puis rouvert s'en souvient
    N.regarder_github()
    N.poser('session', True, phase='finie', raison='don', deposes=[])
    assert not N.dus
    N.dus = set(L.pages)                                       # même s'il les croyait encore dus
    N.envoyer_seul(True)
    N.preparer_envoi()
    for c in N.etat['envoi']['colis']:
        assert c['adresse']
        N.envoyer(c['nom'])
    N.envoyer_tout()
    assert partis(tmp_path) == 2 and not N.colis


def test_regle_a_la_main_rien_ne_part_seul(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    L.regler('envoi', 'main')
    L.envoyer_seul()
    assert partis(tmp_path) == 0 and L.etat['envoi'] == {'phase': 'aucun'}
    L.preparer_envoi()                                         # à la main, un clic suffit encore pour tout
    L.envoyer_tout()
    assert partis(tmp_path) == 2 and not L.etat['envoi'].get('seul') and L.etat['envoi']['envoyes'] == 2


@pytest.mark.parametrize('cas', ['pas_relie', 'sans_depot', 'pas_de_session', 'session_refusee', 'fermeture', 'mise_a_jour', 'rien_de_du'])
def test_rien_ne_part_seul_quand_il_ne_faut_pas(tmp_path, clone, monkeypatch, cas):
    L = pretes(tmp_path, clone, monkeypatch, **({'compte': None} if cas == 'pas_relie' else {}))
    if cas == 'sans_depot':
        L.reglages = dict(L.reglages, depot=None)
    elif cas in ('pas_de_session', 'session_refusee'):
        L.poser('session', True, phase='aucune' if cas == 'pas_de_session' else 'refus')
    elif cas == 'fermeture':
        L.fini.set()
    elif cas == 'mise_a_jour':
        L.poser('maj', phase='cours')
    elif cas == 'rien_de_du':
        L.dus = set()                                          # des colis sont prêts, mais aucun ne vient d'une session de ce lanceur : envoyés avant cette version, ou gardés exprès
    if cas in ('pas_de_session', 'session_refusee'):
        monkeypatch.setattr(L, 'chercher_du_neuf', lambda *a: None)
        L.apres_la_session()                                   # seule une session finie fait partir ce qui est dû
        time.sleep(2)
    L.envoyer_seul() if cas not in ('pas_de_session', 'session_refusee') else None
    assert partis(tmp_path) == 0 and L.etat['envoi'] == {'phase': 'aucun'} and not (tmp_path / 'donnees' / 'lanceur' / 'envoyes.json').exists()


def test_au_premier_refus_de_github_tout_s_arrete(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=3, refuse=True)
    L.envoyer_seul()
    e = L.etat['envoi']
    assert len(appels(tmp_path, 'create')) == 1 and e['faute'] and e['envoyes'] == 0 and not e['tout'] and not any(c['adresse'] for c in e['colis']) and len(L.colis) == 3
    poser(tmp_path, gh={'compte': 'une-personne'})             # GitHub répond de nouveau : un clic sur « tout envoyer »
    L.envoyer_tout()
    assert len(appels(tmp_path, 'create')) == 4 and all(c['adresse'] for c in L.etat['envoi']['colis']) and L.etat['envoi']['envoyes'] == 3 and not L.colis      # le refusé, puis les trois


def test_pas_plus_que_le_plafond_du_jour_meme_avec_un_clic(tmp_path, clone, monkeypatch):
    """Le dépôt n'accepte que 20 tickets par compte en 24 heures : en envoyer un de plus, c'est le faire refuser. Le reste attend, et l'écran le dit."""
    L = pretes(tmp_path, clone, monkeypatch, n=3)
    monkeypatch.setattr(la, 'ENVOIS_JOUR', 2)
    L.envoyer_seul()
    e = L.etat['envoi']
    assert partis(tmp_path) == 2 and [bool(c['adresse']) for c in e['colis']] == [True, True, False] and e['envoyes'] == 2 == e['a_envoyer'] == e['total'] and e['plein'] and len(L.colis) == 1 and L.du_jour() == 2
    L.envoyer_seul()                                           # un dépôt de plus : rien ne se reprépare, rien ne part
    L.envoyer_tout()                                           # ni au clic sur « tout envoyer »
    assert partis(tmp_path) == 2 and L.etat['envoi']['plein'] and not L.tout and not L.seul
    L.partis = {k: [a, quand - 90000] for k, (a, quand) in L.partis.items()}      # le lendemain
    L.envoyer_seul()
    assert partis(tmp_path) == 3 and all(c['adresse'] for c in L.etat['envoi']['colis']) and not L.etat['envoi'].get('plein') and not L.colis


def test_les_reservations_comptent_dans_le_plafond_du_jour(tmp_path, clone, monkeypatch):
    """Une réservation est un ticket comme un autre : le dépôt la compte dans les vingt du jour. Sans elle dans le compte, un travail de trop partirait, et il ne serait pas contrôlé."""
    L, t = pretes(tmp_path, clone, monkeypatch), int(time.time())
    monkeypatch.setattr(la, 'ENVOIS_JOUR', 2)
    L.reseau.garder(publies=[t - 90000, t - 60])               # celle d'hier ne compte plus, celle d'aujourd'hui oui
    L.envoyer_seul()
    e = L.etat['envoi']
    assert partis(tmp_path) == 1 and L.du_jour() == 2 and e['plein'] and [bool(c['adresse']) for c in e['colis']] == [True, False]
    L.envoyer_tout()                                           # ni au clic sur « tout envoyer », ni au clic sur ce colis
    L.envoyer(e['colis'][1]['nom'])
    assert partis(tmp_path) == 1 and len(L.colis) == 1
    L.reseau.garder(publies=[t - 90000, t - 90000])            # la réservation a plus d'un jour : sa place revient au travail
    L.envoyer_tout()
    assert partis(tmp_path) == 2 and L.du_jour() == 2 and not L.colis


def test_un_seul_envoi_de_tout_a_la_fois_et_la_liste_ne_bouge_pas(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    L.preparer_envoi()
    L.poser('envoi', marque=1)                                 # ce qui est à l'écran pendant l'envoi : une préparation de plus l'effacerait
    avant = L.etat['envoi']
    L.tout = True                                              # un envoi de tout est en route
    L.envoyer_tout()
    L.envoyer_seul()
    L.agir('ranger', {})
    L.agir('preparer_envoi', {})
    time.sleep(3)                                              # le temps qu'une préparation lancée à tort aurait pris
    assert partis(tmp_path) == 0 and L.etat['envoi'] == avant and L.etat['envoi']['marque'] == 1 and L.etat['session']['phase'] == 'aucune'
    L.tout, L.seul = False, True                               # pareil pendant un envoi fait par le lanceur
    L.poser('session', True, phase='finie')
    L.agir('ranger', {})
    L.agir('preparer_envoi', {})
    time.sleep(3)
    assert L.etat['envoi'] == avant and partis(tmp_path) == 0


def test_un_fichier_des_envois_abime_ne_casse_rien_et_ne_fait_croire_a_rien(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    f, bon = tmp_path / 'donnees' / 'lanceur' / 'envoyes.json', 'https://github.com/a/b/issues/2'
    for texte in ('[1, 2]', '{', '{"colis-00ff": "%s"}' % bon, '{"colis-00ff": ["https://exemple.org/x/y/issues/1", 5], "autre": ["%s", 5], "colis-00aa": 3, "colis-00bb": ["javascript:alert(1)", 5]}' % bon,
                  '{"colis-00ff": ["%s", "hier"], "colis-00aa": ["%s", true], "colis-00bb": ["%s", NaN], "colis-00cc": ["%s", 1e12], "colis-00dd": ["%s"], "colis-00ee": ["%s", -1]}' % ((bon,) * 6)):
        f.write_text(texte, encoding='utf-8')
        assert la.Lanceur(str(tmp_path / 'donnees')).partis == {}
    f.write_text('{"colis-00ff": ["%s", 1766700000]}' % bon, encoding='utf-8')
    N = la.Lanceur(str(tmp_path / 'donnees'))
    assert N.partis == {'colis-00ff': [bon, 1766700000]} and N.du_jour() == 0      # parti il y a longtemps : il ne compte plus dans le jour


def test_un_depot_pendant_la_session_part_tout_de_suite(tmp_path, clone, monkeypatch):
    """Les autres ordinateurs ne voient un travail qu'une fois envoyé : il part dès son dépôt, sans attendre la fin, et sans retenir les agents."""
    L = pretes(tmp_path, clone, monkeypatch)
    L.dus = set()                                              # deux pages prêtes, aucune déposée par cette session
    L.poser('session', True, phase='cours', deposes=[])
    L.dire_session(fait=1, sur=5)                              # rien de déposé : rien ne se prépare
    assert L.vus == 0 and L.etat['envoi'] == {'phase': 'aucun'} and L.etat['session']['fait'] == 1
    un = {'id': L.pages[0], 'genre': 'prob'}
    L.dire_session(deposes=[un])
    assert attendre(lambda: partis(tmp_path) == 1 and not L.seul) and L.etat['session']['phase'] == 'cours' and L.etat['session']['deposes'] == [un]
    e = L.etat['envoi']
    assert L.vus == 1 and L.seuls == 1 and e['total'] == 1 and [L.pages[0] in L.portes(c) for c in e['colis'] if c['adresse']] == [True] and len(e['colis']) == 2      # la page déposée est partie ; l'autre, qui était là avant, attend un clic
    assert not L.dus and suivi(tmp_path) == {'dus': [], 'douteux': []}
    tours = []
    monkeypatch.setattr(L, '_envoyer_seul', lambda: tours.append(1))
    L.dire_session(deposes=[un])                               # la même liste redite : pas un tour de plus
    time.sleep(0.5)
    assert partis(tmp_path) == 1 and L.vus == 1 and tours == []
    L.dire_session(deposes=[un, {'id': 'prob-b'}, {'id': '../x'}, {'id': 7}, 'prob-c'])      # des dépôts de plus : un tour, et seuls les identifiants bien faits sont retenus
    assert attendre(lambda: tours == [1] and not L.seul) and L.vus == 5 and L.dus == {'prob-b'} and suivi(tmp_path)['dus'] == ['prob-b']


def test_regle_a_la_main_un_depot_ne_fait_rien_partir(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    L.regler('envoi', 'main')
    L.poser('session', True, phase='cours', deposes=[])
    L.dire_session(deposes=[{'id': 'prob-a'}])
    time.sleep(1.5)
    assert partis(tmp_path) == 0 and L.etat['envoi'] == {'phase': 'aucun'} and not L.seul


def test_un_depot_arrive_pendant_un_envoi_vaut_un_tour_de_plus(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    tours = []
    monkeypatch.setattr(L, '_envoyer_seul', lambda: (tours.append(1), len(tours) == 1 and L.envoyer_seul()))      # pendant le premier tour, un autre dépôt appelle l'envoi
    L.envoyer_seul()
    assert len(tours) == 2 and not L.seul and not L.encore
    L.seul = True                                              # un envoi est en route ailleurs : celui-ci ne fait que laisser un mot
    L.envoyer_seul()
    assert len(tours) == 2 and L.encore


def test_le_compte_de_la_session_repart_de_zero_pas_celui_du_jour(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=3)
    monkeypatch.setattr(la, 'ENVOIS_JOUR', 2)
    L.envoyer_seul()
    assert partis(tmp_path) == 2 and L.seuls == 2
    L.seuls = L.vus = 0                                        # ce que fait « donner » à l'ouverture d'une session
    L.poser('envoi', True, phase='aucun')
    L.envoyer_seul()
    assert partis(tmp_path) == 2 and L.seuls == 0 and L.etat['envoi']['plein'] and L.etat['envoi']['total'] == 0      # une autre session, le même jour : le plafond tient


def test_une_suite_refusee_ne_refait_jamais_un_second_ticket(tmp_path, clone, monkeypatch, horloge):  # noqa: F811
    """Le ticket est créé, sa suite ne part pas. Le lanceur ne recommence pas de lui-même ; et quand la personne clique, seule la suite part, dans le même ticket."""
    en_deux(clone)
    L = pretes(tmp_path, clone, monkeypatch, n=1, refuse='comment')
    L.envoyer_seul()
    nom = L.etat['envoi']['colis'][0]['nom']
    assert [x for x, _ in corps(tmp_path)] == ['create', 'comment'] and L.etat['envoi']['faute'] and not L.etat['envoi']['colis'][0]['adresse'] and nom in L.rates and not L.partis
    poser(tmp_path, gh={'compte': 'une-personne'})             # GitHub répond de nouveau, et l'heure de repos est passée
    horloge[0] = 3700
    L.envoyer_seul()                                           # un dépôt de plus, puis la fin de la session : tout est repréparé, rien ne repart seul
    L.envoyer_seul()
    assert [x for x, _ in corps(tmp_path)] == ['create', 'comment'] and len(appels(tmp_path, 'create')) == 1 and L.etat['envoi']['phase'] == 'pret'
    assert 'ticket' not in L.etat['envoi']['colis'][0]         # l'écran ne change pas de forme
    L.envoyer(nom)                                             # le clic de la personne : la suite seule, dans le ticket déjà créé
    assert [x for x, _ in corps(tmp_path)] == ['create', 'comment', 'comment'] and len(appels(tmp_path, 'create')) == 1 and L.etat['envoi']['colis'][0]['adresse'] and nom in L.partis and nom not in L.rates and not L.tickets


def test_un_colis_qui_a_rate_n_est_pas_renvoye_par_le_lanceur_les_autres_si(tmp_path, clone, monkeypatch, horloge):  # noqa: F811
    """GitHub a peut-être créé le ticket sans le dire : le renvoyer à chaque dépôt ferait un ticket de plus à chaque fois, sans personne pour le voir."""
    L = pretes(tmp_path, clone, monkeypatch, n=3, refuse=True)
    L.envoyer_seul()
    rate = L.etat['envoi']['colis'][0]['nom']
    assert len(appels(tmp_path, 'create')) == 1 and L.rates == {rate}
    poser(tmp_path, gh={'compte': 'une-personne'})
    horloge[0] = 3700
    L.envoyer_seul()                                           # l'heure de repos est passée, au dépôt suivant : les deux autres partent, pas celui-là
    e = L.etat['envoi']
    assert len(appels(tmp_path, 'create')) == 3 and [bool(c['adresse']) for c in e['colis']] == [False, True, True] and e['envoyes'] == 2 == e['a_envoyer'] and not e.get('faute')
    L.envoyer_seul()
    assert len(appels(tmp_path, 'create')) == 3
    L.envoyer_tout()                                           # un clic sur « tout envoyer » : la personne a vu, il part
    assert len(appels(tmp_path, 'create')) == 4 and all(c['adresse'] for c in L.etat['envoi']['colis']) and not L.rates


def test_la_case_decochee_pendant_un_envoi_arrete_la_suite(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=3)
    vrai = la.envoi.deposer

    def deposer(*a):
        r = vrai(*a)
        L.regler('envoi', 'main')                              # la personne décoche la case pendant que le premier part
        return r
    monkeypatch.setattr(la.envoi, 'deposer', deposer)
    L.envoyer_seul()
    assert partis(tmp_path) == 1 and [bool(c['adresse']) for c in L.etat['envoi']['colis']] == [True, False, False] and not L.tout and not L.seul
    L.envoyer_seul()
    assert partis(tmp_path) == 1
    L.envoyer_tout()                                           # son clic, lui, envoie le reste
    assert partis(tmp_path) == 3


def test_un_clic_sur_un_colis_respecte_aussi_le_plafond_du_jour(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    monkeypatch.setattr(la, 'ENVOIS_JOUR', 1)
    L.regler('envoi', 'main')
    L.preparer_envoi()
    un, deux = [c['nom'] for c in L.etat['envoi']['colis']]
    L.envoyer(un)
    L.envoyer(deux)
    e = L.etat['envoi']
    assert partis(tmp_path) == 1 and len(appels(tmp_path, 'create')) == 1 and [bool(c['adresse']) for c in e['colis']] == [True, False] and e['plein'] and e['phase'] == 'pret' and deux in L.colis and deux not in L.rates


def test_un_colis_en_route_au_clic_ne_repart_pas_avec_l_envoi_seul(tmp_path, clone, monkeypatch):
    """La personne clique sur un colis ; pendant que GitHub répond, un agent dépose un travail. Le lanceur attend la fin du clic, et le même colis ne part qu'une fois."""
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    L.preparer_envoi()
    nom = L.etat['envoi']['colis'][0]['nom']
    entre, sortir, vrai = threading.Event(), threading.Event(), la.envoi.deposer

    def deposer(*a):
        entre.set()
        sortir.wait(30)
        return vrai(*a)
    monkeypatch.setattr(la.envoi, 'deposer', deposer)
    clic = threading.Thread(target=L.envoyer, args=(nom,))
    clic.start()
    assert entre.wait(30)
    seul = threading.Thread(target=L.envoyer_seul)
    seul.start()
    time.sleep(2)
    assert seul.is_alive() and L.etat['envoi']['phase'] == 'envoie' and L.en_vol == {nom}      # il attend, sans rien repréparer
    L.poser('envoi', phase='pret')                             # même si l'écran était refait entre-temps
    L.envoyer(nom)                                             # ce colis est en route : pas une seconde fois
    assert len(appels(tmp_path, 'create')) == 0
    sortir.set()
    clic.join(30)
    seul.join(30)
    assert not clic.is_alive() and not seul.is_alive() and partis(tmp_path) == 1 == len(appels(tmp_path, 'create')) and L.etat['envoi']['colis'][0]['adresse'] and not L.en_vol and not L.seul and nom in L.partis


def test_ce_qu_une_session_n_a_pas_depose_ne_part_pas_seul(tmp_path, clone, monkeypatch):
    """Des colis déjà envoyés avant cette version, au clic, et pas encore acceptés : l'outil du wiki les repropose. Le lanceur ne les renvoie pas de lui-même, même à la fin."""
    L = pretes(tmp_path, clone, monkeypatch)
    L.dus = {L.pages[1]}
    L.envoyer_seul()
    L.envoyer_seul(True)                                       # la fin de la session
    e = L.etat['envoi']
    assert partis(tmp_path) == 1 and [L.pages[1] in L.portes(c) for c in e['colis'] if c['adresse']] == [True] and len(L.colis) == 1 and e['seul'] and e['total'] == 1 and not L.dus
    L.envoyer_tout()                                           # le clic, lui, envoie ce qui reste
    assert partis(tmp_path) == 2 and not L.colis


def test_pendant_la_session_un_sujet_ne_part_qu_une_fois_la_suite_part_a_la_fin(tmp_path, clone, monkeypatch):
    """Un colis porte tout ce qui n'est pas encore accepté sur un sujet : chaque ajout en ferait un ticket de plus, avec tout le début dedans."""
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    L.poser('session', True, phase='cours', deposes=[])
    L.envoyer_seul()
    assert partis(tmp_path) == 1 and len(L.sujets) == 1 and not L.dus
    autre = autre_page(clone, 7)                               # un travail de plus arrive dans le même colis : une page liée, ou un second contrôle
    controler(tmp_path, clone, autre, 'essai-c')
    L.dus = {L.pages[0], autre}
    L.sujets |= {autre}                                        # comme si ce sujet-là aussi était déjà parti pendant la session
    L.envoyer_seul()
    assert partis(tmp_path) == 1 and len(L.colis) == 1 and L.dus == {L.pages[0], autre}
    L.envoyer_seul(True)                                       # la session finit : ce qui s'est ajouté part, une fois
    assert partis(tmp_path) == 2 and not L.colis and L.dus == {L.pages[0]}


def test_un_envoi_coupe_reste_douteux_meme_apres_la_reouverture(tmp_path, clone, monkeypatch, horloge):  # noqa: F811
    """Le lanceur est fermé, ou tombe, pendant que GitHub répond : le ticket existe peut-être. C'est écrit AVANT de partir, et le lanceur rouvert ne le renvoie pas de lui-même."""
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    lus, vrai = [], la.envoi.deposer

    def deposer(c, *a):
        lus.append(suivi(tmp_path))
        raise la.envoi.Envoi('gh a répondu -9')
    monkeypatch.setattr(la.envoi, 'deposer', deposer)
    L.envoyer_seul()
    nom = L.etat['envoi']['colis'][0]['nom']
    assert lus == [{'dus': [L.pages[0]], 'douteux': [nom]}] and suivi(tmp_path) == lus[0] and L.etat['envoi']['faute']
    monkeypatch.setattr(la.envoi, 'deposer', vrai)             # jamais « undo » ici : il rendrait aussi le vrai chemin des programmes, et le vrai gh
    N = la.Lanceur(str(tmp_path / 'donnees'))
    assert N.rates == {nom} and N.dus == {L.pages[0]}
    N.regarder_github()
    horloge[0] = 3700                                          # l'heure de repos est passée
    N.envoyer_seul(True)
    assert partis(tmp_path) == 0 and N.etat['envoi']['phase'] == 'pret' and not N.etat['envoi']['colis'][0]['adresse']
    N.envoyer(nom)                                             # la personne a regardé, elle clique
    assert partis(tmp_path) == 1 and not N.rates and not N.dus and suivi(tmp_path) == {'dus': [], 'douteux': []}


def test_le_suivi_abime_ne_casse_rien(tmp_path, clone, monkeypatch):
    f = tmp_path / 'donnees' / 'lanceur'
    f.mkdir(parents=True)
    for texte in ('[1]', '{', '{"dus": "prob-a", "douteux": 3}', '{"dus": [1, null, "../x", "a b", ""], "douteux": ["colis-ZZ", "prob-a", ["colis-00ff"]]}'):
        (f / 'envois_suivi.json').write_text(texte, encoding='utf-8')
        N = la.Lanceur(str(tmp_path / 'donnees'))
        assert N.dus == set() and N.rates == set()
    (f / 'envois_suivi.json').write_text('{"dus": ["prob-0a1b", "controle-9z"], "douteux": ["colis-00ff"], "autre": 1}', encoding='utf-8')
    N = la.Lanceur(str(tmp_path / 'donnees'))
    assert N.dus == {'prob-0a1b', 'controle-9z'} and N.rates == {'colis-00ff'}


def test_ouvert_dans_le_navigateur_un_colis_devient_douteux(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    ouverts = []
    monkeypatch.setattr(la.webbrowser, 'open', ouverts.append)
    L.preparer_envoi()
    nom = L.etat['envoi']['colis'][0]['nom']
    L.agir('site', {'colis': nom})                             # « ouvrir GitHub » : la personne y colle peut-être le texte
    assert len(ouverts) == 1 and L.rates == {nom} and suivi(tmp_path)['douteux'] == [nom]
    L.envoyer_seul(True)
    assert partis(tmp_path) == 0


def test_un_autre_wiki_ne_croit_pas_le_colis_deja_parti(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    L.envoyer_seul()
    nom = L.etat['envoi']['colis'][0]['nom']
    assert partis(tmp_path) == 1 and L.adresse_partie(nom)
    L.reglages = dict(L.reglages, depot='une-personne/ailleurs')      # la personne change de wiki dans PARAMÈTRES
    L.preparer_envoi()
    assert L.adresse_partie(nom) is None and not L.etat['envoi']['colis'][0]['adresse'] and nom in L.colis      # rien n'est parti vers celui-là : l'écran ne dit pas « envoyé »
    L.reglages = dict(L.reglages, depot='UNE-personne/Wiki')    # GitHub ne distingue pas les majuscules
    assert L.adresse_partie(nom)


def test_la_fermeture_arrete_entre_deux_envois(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=3)
    vrai = la.envoi.deposer

    def deposer(*a):
        r = vrai(*a)
        L.fini.set()                                           # la personne ferme le lanceur pendant que le premier part
        return r
    monkeypatch.setattr(la.envoi, 'deposer', deposer)
    L.envoyer_seul()
    assert partis(tmp_path) == 1 and len(L.partis) == 1 and not L.seul and not L.tout


def test_pendant_un_envoi_ni_mise_a_jour_ni_ecran_efface(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    L.preparer_envoi()
    L.poser('envoi', marque=1)
    L.poser('maj', phase='prete')
    faits = []
    monkeypatch.setattr(L, 'donner', lambda *a: faits.append(a))
    monkeypatch.setattr(L, 'chercher_du_neuf', lambda *a: None)
    L.reglages = dict(L.reglages, averti=['claude'])
    L.choisi = {'cle': 'claude'}
    L.etat['agent'] = {'phase': 'trouve', 'cle': 'claude', 'mode': 'abonnement', 'connecte': True, 'argent': 'non', 'famille': 'officiel'}
    L.etat['limites'] = {'phase': 'lu', 'fenetres': []}
    for drapeau in ('tout', 'seul'):
        setattr(L, drapeau, True)
        with pytest.raises(ValueError):
            L.agir('maj', {})                                  # les outils ne changent pas pendant qu'un colis part
        setattr(L, drapeau, False)
    L.seul = True
    L.agir('ranger', {})
    L.partir({'travail': 'chercher', 'sujets': [], 'don': {'genre': 'jetons', 'valeur': 1000}, 'agent': 'claude', 'agents': 1})      # une session s'ouvre pendant qu'un dépôt de la précédente part encore
    L.fil.join(30)
    assert faits and L.etat['envoi'].get('marque') == 1 and L.etat['envoi']['phase'] == 'pret'      # l'envoi en route garde son écran
    L.seul = False
    L.poser('maj', phase='cours')
    with pytest.raises(ValueError):
        L.agir('envoyer_tout', {})                             # et pendant une mise à jour, aucun envoi ne part, même au clic
    assert partis(tmp_path) == 0


def test_une_panne_pendant_l_envoi_seul_rend_la_main(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    vrai_tour = L._envoyer_seul

    def panne():
        raise RuntimeError('panne')
    monkeypatch.setattr(L, '_envoyer_seul', panne)
    with pytest.raises(RuntimeError):
        L.envoyer_seul()
    assert not L.seul
    monkeypatch.setattr(L, '_envoyer_seul', vrai_tour)
    L.envoyer_seul()
    assert partis(tmp_path) == 1


def test_un_depot_pendant_un_tout_envoyer_au_clic_a_son_tour_juste_apres(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    L.preparer_envoi()
    vrai, tours, vrai_tour = la.envoi.deposer, [], L._envoyer_seul

    def deposer(*a):
        if not tours:
            L.dus.add('prob-tard')
            L.envoyer_seul()                                   # un agent dépose pendant que le clic envoie : pas maintenant
            assert L.apres_tout and not L.seul
        return vrai(*a)
    monkeypatch.setattr(la.envoi, 'deposer', deposer)
    monkeypatch.setattr(L, '_envoyer_seul', lambda: (tours.append(L.tout), vrai_tour()))
    L.envoyer_tout()
    assert attendre(lambda: len(tours) >= 2 and not L.seul and not L.tout) and tours[0] is True and tours[-1] is False and partis(tmp_path) == 2 and not L.apres_tout


def test_la_vraie_session_dit_ses_depots_au_lanceur(tmp_path, depot, monkeypatch):
    """Le fil entier, avec un faux agent qui dépose : chaque dépôt arrive au lanceur pendant la session, devient dû, et un tour d'envoi part sans attendre la fin."""
    monkeypatch.setattr(la, 'PAUSE_ENVOI', 0)
    L = pret(tmp_path, seance={'depose': 1})
    poser(tmp_path, claude={'limites': LIMITES, 'seance': {'depose': 1}}, gh={'compte': 'une-personne'})
    L.regler('depot', 'une-personne/wiki')
    L.regarder_github()
    tours, vrai_tour = [], L._envoyer_seul
    monkeypatch.setattr(L, '_envoyer_seul', lambda: (tours.append((L.etat['session']['phase'], set(L.dus), L.a_la_fin)), vrai_tour()))
    L.seuls, L.vus, L.a_la_fin = 9, 9, True                    # les restes d'une session d'avant
    L.sujets = {'prob-vieux'}
    donner(L, 'part', 5, attendre=None)
    assert attendre(lambda: len(L.etat['session'].get('deposes') or []) >= 2 and len(tours) >= 1, 60), L.etat['session']
    en_route = L.etat['session']['phase']
    L.agir('arreter', {})
    L.fil.join(30)
    assert attendre(lambda: not L.seul and tours[-1][2] is True, 30)
    ids = {d['id'] for d in L.etat['session']['deposes']}
    assert en_route != 'finie' and tours[0][0] != 'finie' and tours[0][1] and tours[0][1] <= ids and tours[0][2] is False      # un tour pendant la session, avec le dépôt déjà dû
    assert L.vus == len(L.etat['session']['deposes']) and ids <= L.dus | {x for c in L.etat['envoi'].get('colis') or [] for x in L.portes(c)} and 'prob-vieux' not in L.sujets
    assert partis(tmp_path) == 0 and set(suivi(tmp_path)['dus']) == L.dus      # une question sans contrôle ne part pas : l'outil du wiki la retient, elle reste due


def test_une_mise_a_jour_qui_attend_laisse_finir_l_envoi_d_un_depot(tmp_path, clone, monkeypatch):
    """La session finit pendant qu'un dépôt part encore, dans son fil : la mise à jour demandée attend la fin de cet envoi, les outils ne changent pas sous lui."""
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    faites = []
    monkeypatch.setattr(L, 'mettre_a_jour', lambda: faites.append(1))
    L.poser('maj', phase='prete')
    L.poser('neuf', armee=True)
    L.seul = True                                              # l'envoi d'un dépôt est en route
    fin = threading.Thread(target=L.apres_la_session)
    fin.start()
    time.sleep(2)
    assert fin.is_alive() and not faites and L.encore and L.a_la_fin and partis(tmp_path) == 0
    L.seul = False
    fin.join(30)
    assert not fin.is_alive() and faites == [1]


# ---------------------------------------------------------------- GitHub a refusé : sans un clic, plus rien ne lui est demandé
WIKI = 'une-personne/wiki'


def demandes(tmp_path):
    """Tout ce que le faux « gh » a entendu."""
    return (tmp_path / 'faux' / 'appels.txt').read_text(encoding='utf-8')


def compter(monkeypatch):
    """Combien de fois l'envoi a été préparé : chaque fois, git va chez GitHub."""
    vues, vrai = [], la.envoi.preparer
    monkeypatch.setattr(la.envoi, 'preparer', lambda *a: (vues.append(1), vrai(*a))[1])
    return vues


def refuser_le_tableau(L):
    """Une demande du tableau qui rate, au même dépôt : elle laisse l'heure de repos."""
    with L.reseau.repos.demande('Une-Personne/Wiki') as bon:
        assert bon


@pytest.mark.parametrize('cas', ['git', 'repos'])
def test_apres_un_refus_un_depot_ne_demande_rien_a_github(tmp_path, clone, monkeypatch, cas):
    """git a refusé depuis l'ouverture, ou c'est l'heure de repos du dépôt : ni préparation, ni ticket. Rien n'est perdu, rien ne devient douteux, et l'écran le sait. Un clic, lui, part."""
    L = pretes(tmp_path, clone, monkeypatch)
    pages, vues, avant = set(L.pages), compter(monkeypatch), demandes(tmp_path)
    if cas == 'git':
        L.refusee = True
    else:
        refuser_le_tableau(L)
    L.poser('session', True, phase='cours', deposes=[])
    L.dire_session(deposes=[{'id': L.pages[0]}])               # un travail de plus, pendant la session
    assert attendre(lambda: L.etat['envoi'].get('repos') and not L.seul)
    L.envoyer_seul(True)                                       # puis la fin de la session
    assert vues == [] and demandes(tmp_path) == avant and L.etat['envoi'] == {'phase': 'aucun', 'repos': True}
    assert L.dus == pages and not L.rates and suivi(tmp_path) == {'dus': sorted(pages), 'douteux': []}
    fin = L.reseau.repos.jusqu_a(WIKI)
    L.preparer_envoi()                                         # la personne clique
    L.envoyer_tout()
    assert len(vues) == 1 and partis(tmp_path) == 2 and not L.dus and not L.etat['envoi'].get('repos')
    assert L.reseau.repos.jusqu_a(WIKI) == fin and bool(fin) == (cas == 'repos') and L.refusee == (cas == 'git')      # le clic n'a ni levé ni posé le silence


def test_git_refuse_la_preparation_sans_clic_et_n_est_plus_redemande(tmp_path, clone, monkeypatch):
    L, vues = pretes(tmp_path, clone, monkeypatch), []

    def refus(*a):
        vues.append(1)
        raise la.envoi.Envoi('GitHub ne répond pas (git fetch : The requested URL returned error: 403)')
    monkeypatch.setattr(la.envoi, 'preparer', refus)
    L.envoyer_seul()
    assert vues == [1] and L.refusee and L.etat['envoi']['repos'] and L.etat['envoi']['phase'] == 'refus' and L.reseau.repos.jusqu_a(WIKI)      # dit tout de suite, pas au dépôt suivant ; et écrit pour un lanceur rouvert
    L.envoyer_seul()
    L.envoyer_seul(True)
    assert vues == [1] and L.dus == set(L.pages) and not L.rates and partis(tmp_path) == 0


@pytest.mark.parametrize('cas', ['git', 'repos'])
def test_un_refus_pendant_qu_on_attend_son_tour_arrete_la_preparation(tmp_path, clone, monkeypatch, cas):
    """La question sans clic est en route ; un travail est déposé, il attend son tour ; GitHub refuse la question, ou le tableau. La préparation qui attendait ne part pas."""
    L = pretes(tmp_path, clone, monkeypatch)
    vues = compter(monkeypatch)
    with L.question:
        t = threading.Thread(target=L.envoyer_seul, daemon=True)
        t.start()
        assert attendre(lambda: L.etat['envoi']['phase'] == 'prepare')
        if cas == 'git':
            L.refusee = True
        else:
            refuser_le_tableau(L)
    t.join(60)
    assert not t.is_alive() and vues == [] and partis(tmp_path) == 0 and L.etat['envoi']['repos'] and L.dus == set(L.pages) and not L.rates


@pytest.mark.parametrize('refuse', [False, True, 'comment'])
def test_un_envoi_sans_clic_ecrit_le_repos_avant_et_seul_un_ticket_cree_le_leve(tmp_path, clone, monkeypatch, refuse):
    en_deux(clone)
    L = pretes(tmp_path, clone, monkeypatch, n=1, refuse=refuse)
    pendant, vrai = [], la.envoi.deposer
    monkeypatch.setattr(la.envoi, 'deposer', lambda *a: (pendant.append(json.loads((tmp_path / 'donnees' / 'lanceur' / 'repos.json').read_text(encoding='utf-8'))), vrai(*a))[1])
    L.envoyer_seul()
    assert [list(x) for x in pendant] == [[WIKI]]              # déjà écrit quand la demande part : un lanceur coupé au milieu le retrouve
    fin = la.Lanceur(str(tmp_path / 'donnees')).reseau.repos.jusqu_a(WIKI)
    assert bool(fin) == bool(refuse) == L.etat['envoi']['repos'] and bool(L.etat['envoi'].get('faute')) == bool(refuse) and L.memoire.repos.jusqu_a(WIKI) == fin      # le tableau et la page Communauté lisent le même


def test_rien_de_demande_ne_laisse_pas_de_repos(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    L.preparer_envoi()
    monkeypatch.setattr(la, 'ENVOIS_JOUR', 0)
    L.envoyer_sans_clic(next(iter(L.colis)))                   # le plafond du jour : GitHub n'a rien entendu
    assert L.reseau.repos.jusqu_a(WIKI) == 0 and partis(tmp_path) == 0 and not L.rates


def test_un_clic_refuse_fait_taire_la_suite_et_le_clic_suivant_part_quand_meme(tmp_path, clone, monkeypatch):
    """GitHub refuse un clic : le dépôt suivant ne lui demande rien, pendant une heure. La personne, elle, reclique quand elle veut."""
    L = pretes(tmp_path, clone, monkeypatch, refuse=True)
    vues = compter(monkeypatch)
    L.preparer_envoi()
    L.envoyer(L.etat['envoi']['colis'][0]['nom'])
    assert L.reseau.repos.jusqu_a(WIKI) and L.etat['envoi']['repos'] and L.etat['envoi']['faute'] and not L.refusee
    L.envoyer_seul()
    assert len(appels(tmp_path, 'create')) == 1 and vues == [1] and len(L.etat['envoi']['colis']) == 2      # et la liste reste à l'écran
    poser(tmp_path, gh={'compte': 'une-personne'})             # GitHub répond de nouveau
    for n, encore in ((1, True), (0, False)):
        L.envoyer(L.etat['envoi']['colis'][n]['nom'])
        assert L.etat['envoi']['colis'][n]['adresse'] and L.etat['envoi']['repos'] is encore      # la ligne s'en va avec le dernier travail dû
    assert len(appels(tmp_path, 'create')) == 3 and L.reseau.repos.jusqu_a(WIKI)


@pytest.mark.parametrize('fin', [False, True])
def test_a_la_fin_du_repos_les_travaux_dus_partent_au_depot_suivant_ou_a_la_fin(tmp_path, clone, monkeypatch, horloge, fin):
    L = pretes(tmp_path, clone, monkeypatch)
    refuser_le_tableau(L)
    horloge[0] = 3500
    L.envoyer_seul(fin)
    assert partis(tmp_path) == 0 and L.etat['envoi']['repos']
    horloge[0] = 3700
    L.envoyer_seul(fin)
    assert partis(tmp_path) == 2 and not L.dus and not L.rates and L.etat['envoi']['total'] == 2 and L.etat['envoi']['repos'] is False


@pytest.mark.parametrize('cas', ['repos', 'git', 'au dépôt de cette copie'])
def test_un_refus_arrive_en_cours_d_envoi_arrete_la_suite_sans_rendre_douteux(tmp_path, clone, monkeypatch, cas):
    """Le tableau, ou git, est refusé juste après le premier ticket : les autres ne partent pas, et restent dus."""
    L = pretes(tmp_path, clone, monkeypatch, n=3)
    vrai = L.noter_parti

    def noter(nom, adresse):
        vrai(nom, adresse)
        if cas == 'git':
            L.refusee = True
        if cas == 'au dépôt de cette copie':
            with L.reseau.repos.demande(L.source):
                pass
    L.source = 'une-equipe/le-cosmos'
    monkeypatch.setattr(L, 'noter_parti', noter)
    if cas == 'repos':
        sans_clic = L.envoyer_sans_clic
        monkeypatch.setattr(L, 'envoyer_sans_clic', lambda nom: (sans_clic(nom), refuser_le_tableau(L) if partis(tmp_path) == 1 and not L.reseau.repos.jusqu_a(WIKI) else None))
    L.envoyer_seul()
    e = L.etat['envoi']
    assert partis(tmp_path) == 1 and len(L.dus) == 2 and not L.rates and suivi(tmp_path)['douteux'] == [] and e['repos'] and e['total'] == 1 and not e.get('faute') and not e['tout']


def test_une_nouvelle_session_oublie_ce_que_l_ecran_disait_du_repos(tmp_path, depot):  # noqa: F811
    """Le repos de tout à l'heure est peut-être fini : l'écran ne le redit qu'au premier travail déposé."""
    L = pret(tmp_path, seance={'tours': 3})
    L.poser('envoi', repos=True)
    assert donner(L, 'part', 1)['phase'] == 'finie' and L.etat['envoi'] == {'phase': 'aucun', 'repos': False}


@pytest.mark.parametrize('cas', ['fin de session', 'réouverture', 'au dépôt de cette copie'])
def test_pendant_le_repos_la_question_ne_part_pas(tmp_path, clone, monkeypatch, horloge, cas):  # noqa: F811
    """« Y a-t-il une version plus récente ? » se pose sans clic : elle se tait comme le reste, puis reprend."""
    L = pretes(tmp_path, clone, monkeypatch, n=1, refuse=True)
    vues = []
    monkeypatch.setattr(maj, 'du_neuf', lambda *a: (vues.append(1), ('muet', None))[1])
    if cas == 'au dépôt de cette copie':
        L.source = 'une-equipe/le-cosmos'                      # le tableau y a été refusé ; les envois, eux, vont ailleurs
        with L.reseau.repos.demande(L.source):
            pass
        L.envoyer_seul()
        assert appels(tmp_path, 'create') == [] and L.etat['envoi']['repos']
    else:
        L.envoyer_seul()
        assert len(appels(tmp_path, 'create')) == 1
    if cas == 'réouverture':
        L = la.Lanceur(str(tmp_path / 'donnees'))
    if cas == 'fin de session':
        L.apres_la_session()
        time.sleep(1)
    L.chercher_du_neuf()
    assert vues == []
    horloge[0] = 3700
    L.chercher_du_neuf()
    assert vues == [1]


@pytest.mark.parametrize('geste', ['question', 'preparer_envoi', 'mettre_a_jour'])
def test_git_refuse_et_un_lanceur_rouvert_se_tait_encore_une_heure(tmp_path, clone, monkeypatch, horloge, geste):  # noqa: F811
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    L.source = 'une-equipe/le-cosmos'

    def refus(*a):
        raise (la.envoi.Envoi if geste == 'preparer_envoi' else la.edition.Refus)('GitHub ne répond pas (git fetch : The requested URL returned error: 403)')
    monkeypatch.setattr(maj, 'du_neuf', lambda *a: ('refus', None))
    monkeypatch.setattr(la.envoi, 'preparer', refus)
    monkeypatch.setattr(maj, 'recevoir', refus)
    L.chercher_du_neuf() if geste == 'question' else L._proteger(getattr(L, geste))
    assert L.refusee and L.reseau.repos.jusqu_a(WIKI) and L.reseau.repos.jusqu_a(L.source)
    N = la.Lanceur(str(tmp_path / 'donnees'))
    assert not N.refusee and N.au_repos()
    horloge[0] = 3700
    assert not N.au_repos() and L.au_repos()                   # celui qui est resté ouvert se tait encore


def test_git_a_refuse_le_tableau_et_la_page_se_taisent_aussi(tmp_path, clone, monkeypatch):
    """Lire, publier, fermer, compter les actifs : tout passe par « gh », sans clic. Rien ne part tant que git est refusé."""
    L, W = pretes(tmp_path, clone, monkeypatch, n=1), session.wiki(str(clone))
    L.source, avant = WIKI, demandes(tmp_path)
    L.reseau.accorder('oui')
    L.reseau.garder(tickets=[[9, int(time.time()), WIKI, '00000a']])
    L.refusee = True
    assert L.reseau.lire(W, WIKI, L.vide) is False and L.reseau.publier(None, WIKI, L.vide, 0, {'dite'}) == {'dite'}
    L.reseau.fermer(WIKI, L.vide, L.reseau.tout['tickets'])
    L.regarder_actifs()
    L.regarder_actifs()
    assert demandes(tmp_path) == avant and len(L.reseau.tout['tickets']) == 1 and L.memoire.tout['pas_avant'] > time.time() + 3000
    L.refusee = False
    assert L.reseau.lire(W, WIKI, L.vide) is True


@pytest.mark.parametrize('ecriture', [1, 2])
def test_un_antivirus_qui_tient_le_repos_un_instant_ne_change_rien(tmp_path, clone, monkeypatch, ecriture):
    """« Accès refusé » une fois, avant la demande ou juste après la réponse : on réessaie, et tout part."""
    L = pretes(tmp_path, clone, monkeypatch)
    vrai, vus = os.replace, []

    def replace(a, b, **k):
        vus.extend([1] if str(b).endswith('repos.json') else [])
        if str(b).endswith('repos.json') and len(vus) == ecriture:
            raise PermissionError(5, 'Accès refusé')
        return vrai(a, b, **k)
    monkeypatch.setattr(os, 'replace', replace)
    L._proteger(L.envoyer_seul, True)
    e = L.etat['envoi']
    assert partis(tmp_path) == 2 and not L.dus and e['phase'] == 'pret' and e['total'] == 2 and not e['repos'] and not L.reseau.repos.jusqu_a(WIKI)


def test_le_repos_ne_s_ecrit_plus_apres_un_ticket_accepte(tmp_path, clone, monkeypatch):
    """GitHub a dit oui, et le disque se ferme : ce ticket est compté, il ne repart jamais, et le reste attend."""
    L = pretes(tmp_path, clone, monkeypatch)
    vrai, vus = os.replace, []

    def replace(a, b, **k):
        vus.extend([1] if str(b).endswith('repos.json') else [])
        if str(b).endswith('repos.json') and len(vus) > 1:
            raise PermissionError(5, 'Accès refusé')
        return vrai(a, b, **k)
    monkeypatch.setattr(os, 'replace', replace)
    for _ in range(2):
        L._proteger(L.envoyer_seul, True)
        e = L.etat['envoi']
        assert partis(tmp_path) == 1 == len(L.partis) == len(L.dus) and not L.rates and e['phase'] == 'pret' and e['total'] == 1 and e['repos']


@pytest.mark.parametrize('cas', ['illisible', 'en lecture seule'])
def test_un_fichier_du_repos_bloque_ne_fait_ni_oubli_ni_silence(tmp_path, clone, monkeypatch, horloge, cas):  # noqa: F811
    """Le lanceur fait comme s'il n'existait pas. Un refus est retenu en mémoire, une heure ; ensuite tout repart."""
    L = pretes(tmp_path, clone, monkeypatch, refuse=True)
    f, vues = tmp_path / 'donnees' / 'lanceur' / 'repos.json', compter(monkeypatch)
    if cas == 'illisible':
        os.makedirs(f)
    else:
        f.write_text('{}', encoding='utf-8')
        os.chmod(f, stat.S_IREAD)
    try:
        L.preparer_envoi()
        L.envoyer(L.etat['envoi']['colis'][0]['nom'])
        L.envoyer_seul()
        assert len(appels(tmp_path, 'create')) == 1 and vues == [1] and L.au_repos() and L.etat['envoi']['repos']
        horloge[0] = 3700
        poser(tmp_path, gh={'compte': 'une-personne'})
        L._proteger(L.envoyer_seul, True)
        e = L.etat['envoi']
        assert len(appels(tmp_path, 'create')) == 2 and e['total'] == 1 and len(L.dus) == 1 and not L.au_repos() and not e['repos'] and e['phase'] == 'pret'      # l'autre est douteux : il attend un clic
    finally:
        if cas != 'illisible':
            os.chmod(f, stat.S_IWRITE)


@pytest.mark.parametrize('cas', ['trop lente', 'pas de tickets là-bas'])
def test_une_liste_du_tableau_qui_rate_a_chaque_heure_n_eteint_pas_l_envoi(tmp_path, clone, monkeypatch, horloge, cas):  # noqa: F811
    """Une ligne lente, ou un dépôt de cette copie sans tickets (410) : GitHub n'a rien refusé. Le tableau attend son heure, seul."""
    L, lent = pretes(tmp_path, clone, monkeypatch), cas == 'trop lente'
    monkeypatch.setattr(la.reseau, 'DUREE', 1 if lent else la.reseau.DUREE)
    poser(tmp_path, gh={'compte': 'une-personne', 'api': 'lent' if lent else 410})
    L.source, W = WIKI if lent else 'une-equipe/le-cosmos', session.wiki(str(clone))
    for heure in range(2):
        horloge[0] = heure * 3700
        assert not L.reseau.lire(W, L.source, L.vide) and not L.au_repos()
        assert not L.reseau.lire(W, L.source, L.vide) and len(appels(tmp_path, 'api')) == heure + 1
    L.envoyer_seul(True)
    assert partis(tmp_path) == 2 and not L.dus


def test_un_clic_refuse_par_gh_n_efface_pas_un_refus_de_git(tmp_path, clone, monkeypatch, horloge):  # noqa: F811
    """git a refusé : silence jusqu'à la réouverture. Un clic refusé ensuite par « gh » n'en fait pas une simple heure."""
    L = pretes(tmp_path, clone, monkeypatch, refuse=True)
    L.refuser(git=True)
    L.preparer_envoi()
    L.envoyer(L.etat['envoi']['colis'][0]['nom'])
    assert L.etat['envoi']['faute'] and L.refusee
    horloge[0] = 3700
    assert L.au_repos()


def clic_pendant(L, monkeypatch, puis):
    """La personne demande la liste pendant un tour sans clic qui n'en prépare pas ; « puis » : ce qui arrive à ce tour."""
    monkeypatch.setattr(L, 'au_repos', lambda: (L.agir('preparer_envoi', {}), puis())[1])


def test_le_tour_tombe_en_panne_le_clic_retenu_est_servi_quand_meme(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    vues = compter(monkeypatch)

    def tombe():
        raise RuntimeError('imprévu')
    clic_pendant(L, monkeypatch, tombe)
    with pytest.raises(RuntimeError):
        L.envoyer_seul()
    assert attendre(lambda: L.etat['envoi']['phase'] == 'pret') and vues == [1] and not L.seul and not L.clic


def test_le_lanceur_se_ferme_le_clic_retenu_ne_part_plus(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch)
    vues = compter(monkeypatch)
    clic_pendant(L, monkeypatch, lambda: L.fini.set() or True)
    L.envoyer_seul()
    time.sleep(0.5)
    assert vues == [] and L.etat['envoi']['phase'] == 'aucun' and not L.seul and not L.clic


def test_le_clic_retenu_se_voit_avant_meme_que_la_preparation_commence(tmp_path, clone, monkeypatch):
    """Un autre travail déposé à cet instant doit voir qu'une préparation est en route, et l'attendre."""
    L, lances = pretes(tmp_path, clone, monkeypatch), []
    clic_pendant(L, monkeypatch, lambda: True)
    monkeypatch.setattr(L, 'lancer', lambda f, *a: lances.append(f))
    L.envoyer_seul()
    assert L.etat['envoi']['phase'] == 'prepare' and lances == [L.preparer_envoi]


@pytest.mark.parametrize('cas', ['il attend le tableau', 'il attend git'])
def test_un_clic_pendant_un_tour_qui_ne_prepare_rien_est_servi_juste_apres(tmp_path, clone, monkeypatch, cas):
    """La page dit « Je prépare… » dès le clic : la liste doit venir. Le tour sans clic se tait, le clic, lui, part."""
    L = pretes(tmp_path, clone, monkeypatch)
    vues = compter(monkeypatch)
    with L.reseau.repos.demande(WIKI) if cas == 'il attend le tableau' else L.question:
        if cas == 'il attend git':
            t = threading.Thread(target=L.envoyer_seul, args=(True,), daemon=True)
            t.start()
            assert attendre(lambda: L.etat['envoi']['phase'] == 'prepare')
            L.refusee = True
        else:
            t = threading.Thread(target=L.envoyer_seul, args=(True,), daemon=True)
            t.start()
            assert attendre(lambda: L.seul)
        time.sleep(0.5)
        vu = L.version
        L.agir('preparer_envoi', {})
        assert L.version > vu and L.etat['envoi'].get('clic', False) == (cas == 'il attend le tableau') and vues == []
    t.join(60)
    assert attendre(lambda: L.etat['envoi']['phase'] == 'pret') and vues == [1] and len(L.etat['envoi']['colis']) == 2 and partis(tmp_path) == 0 and not L.clic and not L.seul


def test_un_clic_pendant_un_tour_qui_envoie_ne_prepare_pas_une_seconde_fois(tmp_path, clone, monkeypatch):
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    vues, vrai = compter(monkeypatch), la.envoi.deposer
    monkeypatch.setattr(la.envoi, 'deposer', lambda *a: (L.agir('preparer_envoi', {}), vrai(*a))[1])
    L.envoyer_seul(True)
    time.sleep(1)
    assert vues == [1] and partis(tmp_path) == 1 and L.etat['envoi']['total'] == 1 and not L.clic      # son compte reste à lire


@pytest.mark.parametrize('cas', ['mise à jour', 'tout envoyer'])
def test_un_clic_que_le_lanceur_ne_sert_pas_ne_laisse_pas_la_page_attendre(tmp_path, clone, monkeypatch, cas):
    """Une mise à jour est en cours, ou un « tout envoyer » au clic : rien ne se prépare. L'état bouge quand même d'un cran, et la page se redessine."""
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    vues, vu = compter(monkeypatch), L.version
    if cas == 'mise à jour':
        monkeypatch.setattr(maj, 'en_cours', lambda *a: True)
        with pytest.raises(ValueError):
            L.agir('preparer_envoi', {})
    else:
        L.tout = True
        L.agir('preparer_envoi', {})
    time.sleep(0.5)
    assert L.version > vu and L.etat['envoi'] == {'phase': 'aucun'} and vues == [] and not L.clic


def test_le_repos_est_regarde_apres_le_clic_qu_on_laisse_finir(tmp_path, clone, monkeypatch):
    """Un clic est en route, un travail est déposé, GitHub refuse le clic : le tour qui attendait derrière se tait, et la liste que la personne lisait reste à l'écran."""
    L = pretes(tmp_path, clone, monkeypatch, refuse=True)
    L.preparer_envoi()
    vues, vrai, partie, finir = compter(monkeypatch), la.envoi.deposer, threading.Event(), threading.Event()
    monkeypatch.setattr(la.envoi, 'deposer', lambda *a: (partie.set(), finir.wait(30), vrai(*a))[2])
    fils = [threading.Thread(target=L.envoyer, args=(L.etat['envoi']['colis'][0]['nom'],), daemon=True), threading.Thread(target=L.envoyer_seul, daemon=True)]
    fils[0].start()
    assert partie.wait(10)
    fils[1].start()
    time.sleep(0.5)
    finir.set()
    for f in fils:
        f.join(60)
    e = L.etat['envoi']
    assert vues == [] and len(appels(tmp_path, 'create')) == 1 and e['phase'] == 'pret' and len(e['colis']) == 2 and e['repos'] and len(L.dus) == 2


def test_un_tout_envoyer_refuse_n_est_suivi_de_rien(tmp_path, clone, monkeypatch):
    """Un travail est déposé pendant un « tout envoyer » au clic, que GitHub refuse : le tour gardé pour après se tait."""
    L = pretes(tmp_path, clone, monkeypatch, n=3, refuse=True)
    vues, vrai = compter(monkeypatch), la.envoi.deposer
    L.preparer_envoi()
    monkeypatch.setattr(la.envoi, 'deposer', lambda *a: (L.envoyer_seul(), vrai(*a))[1])
    L.envoyer_tout()
    time.sleep(1)
    assert attendre(lambda: not L.seul) and vues == [1] and len(appels(tmp_path, 'create')) == 1 and L.etat['envoi']['repos'] and len(L.dus) == 3


def test_rien_n_attend_l_ecran_ne_parle_pas_de_repos(tmp_path, clone, monkeypatch):
    """Tout est parti, puis le tableau est refusé : c'est l'heure de repos, mais aucun travail n'attend."""
    L = pretes(tmp_path, clone, monkeypatch, n=1)
    tout = L.envoyer_tout
    monkeypatch.setattr(L, 'envoyer_tout', lambda *a: (tout(*a), refuser_le_tableau(L)))
    L.envoyer_seul()
    assert partis(tmp_path) == 1 and not L.dus and L.au_repos() and L.etat['envoi']['repos'] is False


def test_une_erreur_imprevue_pendant_l_envoi_laisse_le_repos(tmp_path, clone, monkeypatch):
    """On ne sait pas ce que GitHub a reçu : comme après un refus."""
    L = pretes(tmp_path, clone, monkeypatch)

    def tombe(*a):
        raise RuntimeError('imprévu')
    monkeypatch.setattr(la.envoi, 'deposer', tombe)
    with pytest.raises(RuntimeError):
        L.envoyer_seul()
    assert L.reseau.repos.jusqu_a(WIKI) and len(L.dus) == 2 and len(L.rates) == 1 and not L.seul


def test_un_colis_ouvert_dans_le_navigateur_pendant_le_tour_n_est_pas_envoye_aussi(tmp_path, clone, monkeypatch):
    """Le tour a choisi ses colis au départ. Pendant le premier, la personne ouvre le second dans son navigateur : il est douteux, seul un clic le renvoie. GitHub n'a rien refusé : pas de repos."""
    L = pretes(tmp_path, clone, monkeypatch)
    vrai = la.envoi.deposer
    monkeypatch.setattr(la.webbrowser, 'open', lambda *a: None)
    monkeypatch.setattr(la.envoi, 'deposer', lambda *a: (L.agir('site', {'colis': L.etat['envoi']['colis'][1]['nom']}), vrai(*a))[1])
    L.envoyer_seul(True)
    assert partis(tmp_path) == 1 and L.rates == {L.etat['envoi']['colis'][1]['nom']} and len(L.dus) == 1 and not L.reseau.repos.jusqu_a(WIKI)

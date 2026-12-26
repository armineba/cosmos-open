# -*- coding: utf-8 -*-
"""L'envoi fait par le lanceur : dès qu'un travail est déposé, puis à la fin de la session, il part sans autre clic, si la personne l'a laissé réglé ainsi.
Seulement ce que ses sessions ont déposé ; jamais deux fois le même texte, jamais un colis douteux, jamais plus que le plafond du wiki (20 tickets par compte en 24 heures)."""
import json
import re
import threading
import time

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_envoi import corps, en_deux
from test_lanceur_session import LIMITES, appels, brouillon, clone, controler, depot, donner, outil, poser, pret, une_page  # noqa: F401
import droits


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


def test_une_suite_refusee_ne_refait_jamais_un_second_ticket(tmp_path, clone, monkeypatch):
    """Le ticket est créé, sa suite ne part pas. Le lanceur ne recommence pas de lui-même ; et quand la personne clique, seule la suite part, dans le même ticket."""
    en_deux(clone)
    L = pretes(tmp_path, clone, monkeypatch, n=1, refuse='comment')
    L.envoyer_seul()
    nom = L.etat['envoi']['colis'][0]['nom']
    assert [x for x, _ in corps(tmp_path)] == ['create', 'comment'] and L.etat['envoi']['faute'] and not L.etat['envoi']['colis'][0]['adresse'] and nom in L.rates and not L.partis
    poser(tmp_path, gh={'compte': 'une-personne'})             # GitHub répond de nouveau
    L.envoyer_seul()                                           # un dépôt de plus, puis la fin de la session : tout est repréparé, rien ne repart seul
    L.envoyer_seul()
    assert [x for x, _ in corps(tmp_path)] == ['create', 'comment'] and len(appels(tmp_path, 'create')) == 1 and L.etat['envoi']['phase'] == 'pret'
    assert 'ticket' not in L.etat['envoi']['colis'][0]         # l'écran ne change pas de forme
    L.envoyer(nom)                                             # le clic de la personne : la suite seule, dans le ticket déjà créé
    assert [x for x, _ in corps(tmp_path)] == ['create', 'comment', 'comment'] and len(appels(tmp_path, 'create')) == 1 and L.etat['envoi']['colis'][0]['adresse'] and nom in L.partis and nom not in L.rates and not L.tickets


def test_un_colis_qui_a_rate_n_est_pas_renvoye_par_le_lanceur_les_autres_si(tmp_path, clone, monkeypatch):
    """GitHub a peut-être créé le ticket sans le dire : le renvoyer à chaque dépôt ferait un ticket de plus à chaque fois, sans personne pour le voir."""
    L = pretes(tmp_path, clone, monkeypatch, n=3, refuse=True)
    L.envoyer_seul()
    rate = L.etat['envoi']['colis'][0]['nom']
    assert len(appels(tmp_path, 'create')) == 1 and L.rates == {rate}
    poser(tmp_path, gh={'compte': 'une-personne'})
    L.envoyer_seul()                                           # le dépôt suivant : les deux autres partent, pas celui-là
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


def test_un_envoi_coupe_reste_douteux_meme_apres_la_reouverture(tmp_path, clone, monkeypatch):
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

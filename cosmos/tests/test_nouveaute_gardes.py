# -*- coding: utf-8 -*-
"""Les gardes du contrôle en ligne, un essai par protection qu'on pouvait abîmer sans qu'aucun autre essai n'échoue. Trouvées le 24/12/2026 en remettant 281 fautes dans la livraison 16.
Hors ligne : les sites sont inventés. Les outils viennent de test_nouveaute.py."""
import contextlib
import json
import os

import pytest

import nouveaute as N
from test_nouveaute import (attente_de, chez_l_agent, commande, depot, dossier, faux, fermee, jugement, l_attente_est_finie, lancer, le, lecteur, lecteur_de,  # noqa: F401
                            projet, repond, vraie_porte)

# ---------------------------------------------------------------- la liste des sites fermés : une ligne qu'on ne comprend pas arrête tout
PREMIER = {'raison': 'code 429', 'quand': '2026-12-24T00:00:00'}


@pytest.mark.parametrize('x', [{'etat': 'ferme', 'fin': 9e9}, {'etat': 'ouvert', 'fin': 9e9}, {'etat': 'ferme'}, {'etat': ''}, {'raison': None}, {'raison': 3}, {'quand': None}, {'quand': 3}, {'par': None}, {'par': ['agent']}, {'fin': True}, {'fin': False}, {'fin': '2027-01-01'},
                               {'agent': 3}, {'agent': ['c1']}, {'adresse': 3}, {'adresse': None}, {'premier': 'x'}, {'premier': None}, {'premier': {}}, {'premier': dict(PREMIER, raison=3)}, {'premier': dict(PREMIER, quand=None)},
                               {'premier': dict(PREMIER, page=3)}, {'remplace': 3}, {'remplace': None}, {'remplace': {}}, {'remplace': {'etat': 'fermé', 'raison': 'x', 'quand': 'x', 'par': 'x', 'fin': 'demain'}},
                               {'remplace': {'etat': 'fermé', 'raison': 'x', 'quand': 'x', 'par': 'x', 'fin': None, 'sauf': ['api.exemple.org']}}], ids=str)
def test_une_ligne_qu_on_ne_comprend_pas_arrete_tout(tmp_path, x):
    """« ferme » sans accent, une fin « true », une ligne remplacée abîmée : elle cache peut-être un refus. On ne demande rien, à personne."""
    r, vus = lecteur(tmp_path)
    N.ecrire_json(N.FERMES_PROJET, {'exemple.org': dict(fermee(60), **x)})
    with pytest.raises(N.Refus, match='fichier commun illisible .« exemple.org »'):
        r.lire('https://ailleurs.net/x')
    assert not vus


@pytest.mark.parametrize('cle', ['etat', 'raison', 'quand', 'par', 'fin'])
def test_une_cle_qui_manque_arrete_tout(tmp_path, cle):
    r, vus = lecteur(tmp_path)
    N.ecrire_json(N.FERMES_PROJET, {'exemple.org': {k: v for k, v in fermee(60).items() if k != cle}})
    with pytest.raises(N.Refus, match='fichier commun illisible .« exemple.org »'):
        r.lire('https://ailleurs.net/x')
    assert not vus


@pytest.mark.parametrize('x', [{}, {'agent': None}, {'agent': 'c1', 'adresse': 'https://exemple.org/a', 'venue': 'v'}, {'premier': PREMIER}, {'premier': dict(PREMIER, page='abc')}, {'remplace': fermee(90, par='outil')}], ids=str)
def test_une_ligne_bien_faite_passe(tmp_path, x):
    r, vus = lecteur(tmp_path)
    N.ecrire_json(N.FERMES_PROJET, {'exemple.org': dict(fermee(60), **x)})
    assert r.lire('https://ailleurs.net/x')['code'] == 200


@pytest.mark.parametrize('texte', ['{"heures": 3}', '{"2026-12-24": 700}', '{"repos": []}', '{"loyer": {"janvier": 700}}', '{"2026": {"a": 1}}'])
def test_un_quota_a_moitie_reconnu_n_est_pas_reecrit(tmp_path, texte):
    """Les bons noms avec de mauvaises valeurs, ou l'inverse : ce fichier n'est pas de l'outil."""
    r, vus = lecteur(tmp_path)
    os.makedirs(r.dossier)
    f = os.path.join(r.dossier, 'quota.json')
    with open(f, 'w', encoding='utf-8') as g:
        g.write(texte)
    with pytest.raises(N.Refus, match='pas demandé : fichier commun illisible'):
        r.lire('https://ex.org/a')
    with open(f, encoding='utf-8') as g:
        assert g.read() == texte


# ---------------------------------------------------------------- rien par-dessus une fermeture
def test_une_attente_plus_longue_ne_remplace_pas_une_fermeture(tmp_path):
    """La ligne d'attente ferait oublier le refus, et qui l'a dit : ni la personne, ni le juge ne le verraient plus."""
    r, _, ferme = repond(tmp_path, {})
    for par in ('personne', 'outil', 'agent'):
        x, y = fermee(60, par=par, fin=N.time.time() + 5000), attente_de(90_000)
        N.ecrire_json(os.path.join(r.dossier, N.FERMES), {'ex.org': x})
        r.changer(N.FERMES, lambda L: L.update({'ex.org': y}) or True)
        assert ferme()['ex.org'] == (dict(x, remplace=y) if par == 'agent' else x)      # sous la parole d'un agent, ce que l'outil a vu est gardé dessous


@pytest.mark.parametrize('code', [429, 503])
def test_une_fermeture_finie_ne_protege_plus_sa_ligne(tmp_path, code):
    """Fermé 24 heures, la semaine dernière ; le site demande aujourd'hui d'attendre dix minutes : c'est écrit, et le lancement suivant s'y tient."""
    r, vus, ferme = repond(tmp_path, {'https://ex.org/a': (code, b'', {'retry-after': '600'})})
    N.ecrire_json(os.path.join(r.dossier, N.FERMES), {'ex.org': fermee(600_000, par='outil', fin=N.time.time() - 500_000)})
    with pytest.raises(N.Refus):
        r.lire('https://ex.org/a')
    assert ferme()['ex.org']['etat'] == 'attente' and ferme()['ex.org']['fin'] > N.time.time() + 590
    n = len(vus)
    with pytest.raises(N.Refus, match='laissée jusqu'):
        N.Reseau(r.ouvrir, r.dossier, attendre=lambda s: None, cache=False).lire('https://ex.org/b')
    assert len(vus) == n


def test_une_reouverture_finie_ne_revient_pas_avec_un_nouveau_refus(tmp_path):
    """La personne avait rouvert l'interface d'un site fermé jusqu'à hier. Le site refuse aujourd'hui : c'est un autre refus, il ferme tout."""
    r, vus, ferme = repond(tmp_path, {'https://ex.org/a': (403, b'', {})})
    r.dossier = os.path.dirname(N.FERMES_PROJET)                          # la liste du projet, la seule où « sauf » compte
    N.ecrire_json(N.FERMES_PROJET, {'ex.org': fermee(600_000, par='personne', fin=N.time.time() - 10, sauf=['api.ex.org'], sauf_decide='la personne, 01/12/2026')})
    r.lire('https://ex.org/a')
    assert projet()['ex.org']['etat'] == 'fermé' and 'sauf' not in projet()['ex.org']
    with pytest.raises(N.Refus, match='site fermé'):
        r.lire('https://api.ex.org/b')


def test_la_parole_d_un_agent_sur_celle_d_un_agent_garde_le_refus_de_l_outil(monkeypatch):
    """L'outil ferme 24 heures ; un agent déclare un refus au-delà des limites, puis un autre sans terme. Le bouton retire la parole des agents, pas le refus vu par l'outil."""
    monkeypatch.setattr(N, 'SORTIE', os.path.dirname(N.FERMES_PROJET))
    r, vieux = N.Reseau(), fermee(60, par='outil', fin=N.time.time() + 80_000)
    N.ecrire_json(N.FERMES_PROJET, {'ex.org': vieux})
    assert r.fermer('ex.org', '403', par='agent', limite=lambda L: 'assez.')['a_verifier'] and r.fermer('ex.org', '403', par='agent')['fin'] is None
    assert projet()['ex.org']['remplace'] == vieux
    N.rouvrir('ex.org')
    assert projet() == {'ex.org': vieux}


@pytest.mark.parametrize('un, deux', [('code 403', 'code 401'), ('code 403', N.REFUS_NOMME), (N.REFUS_NOMME + ', lu le 23/12/2026', N.REFUS_NOMME + ', lu le 24/12/2026')])
def test_la_premiere_raison_d_une_fermeture_reste(tmp_path, un, deux):
    """Fermé deux fois sans terme : la date, la raison et l'auteur du premier refus restent, et l'outil ne prétend pas avoir écrit le second."""
    r, _, ferme = repond(tmp_path, {})
    assert r.fermer('ex.org', un)['raison'] == un
    avant = ferme()
    assert r.fermer('ex.org', deux, par='agent') is None and ferme() == avant


def test_l_outil_n_annonce_pas_une_fermeture_qui_n_a_pas_ete_ecrite(tmp_path):
    """Le site est déjà fermé pour trois jours ; un refus qui ne vaudrait que 24 heures ne change rien, et c'est ce qui est dit."""
    r, _, ferme = repond(tmp_path, {})
    L = {'ex.org': fermee(60, par='outil', fin=N.time.time() + 260_000)}
    N.ecrire_json(os.path.join(r.dossier, N.FERMES), L)
    assert r.fermer('ex.org', '429', duree=86_400) is None and ferme() == L


def test_la_limite_d_un_agent_se_juge_une_fois_sur_la_liste_du_projet(monkeypatch, tmp_path):
    """La liste d'un dossier déplacé a trois fermetures de plus : elles ne raccourcissent pas celle-ci dans une liste sur deux."""
    vraie_porte(monkeypatch, lambda a: None)
    monkeypatch.setattr(N, 'SORTIE', str(tmp_path / 'ailleurs'))
    monkeypatch.setattr(N, 'vrai_terminal', lambda: False)
    f = os.path.join(N.SORTIE, N.FERMES)
    N.ecrire_json(f, {'rien%d.org' % i: fermee(60) for i in range(3)})
    assert N.declarer('https://ex.org/a', '403')['fermé'] == 'ex.org'
    assert [N.lire_json(x)['ex.org']['fin'] for x in (N.FERMES_PROJET, f)] == [None, None]


# ---------------------------------------------------------------- qui ferme cette adresse
def test_a_duree_egale_un_refus_plus_recent_l_emporte_sur_la_reouverture(tmp_path):
    """La liste du dossier déplacé porte un autre refus du même site, sans terme lui aussi : l'hôte rouvert dans la liste du projet reste fermé."""
    r, vus, _ = repond(tmp_path, {})
    N.ecrire_json(N.FERMES_PROJET, {'ex.org': fermee(9000, par='personne', sauf=['api.ex.org'], sauf_decide='la personne')})
    N.ecrire_json(os.path.join(r.dossier, N.FERMES), {'ex.org': fermee(60, par='outil')})
    with pytest.raises(N.Refus, match='site fermé'):
        r.lire('https://api.ex.org/a')
    assert not vus


@pytest.mark.parametrize('raison', [N.REFUS_NOMME + ', lu le 23/12/2026', 'code 403'])
def test_un_sous_domaine_d_un_hote_ferme_est_ferme(tmp_path, raison):
    """Un refus nommé vaut pour son hôte et ce qui est dessous."""
    r, vus, _ = repond(tmp_path, {})
    N.ecrire_json(os.path.join(r.dossier, N.FERMES), {'data.ex.org': fermee(60, par='outil', raison=raison)})
    for hote in ('data.ex.org', 'api.data.ex.org'):
        with pytest.raises(N.Refus, match='site fermé'):
            r.lire('https://%s/a' % hote)
    assert not vus


@pytest.mark.parametrize('premiere', [dict(raison='code 403', fin=60), dict(raison=N.REFUS_NOMME + ', lu le 23/12/2026', fin=None)], ids=['elle finira', 'un seul hôte'])
def test_de_deux_fermetures_celle_qui_ferme_le_plus_est_dite(faux, tmp_path, premiere):
    """Le site entier est déjà fermé sans terme : le dire, et ne pas prendre une place de plus à l'agent."""
    faux()
    L = {'fr.ex.org': fermee(60, par='outil', **dict(premiere, fin=premiere['fin'] and N.time.time() + premiere['fin'])), 'ex.org': fermee(60, par='outil', raison='code 401')}
    N.ecrire_json(N.FERMES_PROJET, L)
    assert 'code 401' in N.declarer('https://fr.ex.org/a', '403')['deja_ferme' and 'raison'] and projet() == L
    with pytest.raises(N.Refus, match='site fermé pour toutes les voies : code 401'):
        N.Reseau()._ferme('fr.ex.org')


# ---------------------------------------------------------------- l'attente demandée par un site
OPENALEX, SENS = 'https://api.openalex.org/works?search=x', 'https://api.openalex.org/works?search.semantic=x'


def test_de_deux_attentes_la_plus_longue_est_tenue(tmp_path):
    r, vus, _ = repond(tmp_path, {})
    N.ecrire_json(os.path.join(r.dossier, N.FERMES), {'openalex.org': attente_de(5), 'openalex.org:sens': attente_de(600)})
    with pytest.raises(N.Refus, match='laissée jusqu'):
        r.lire(OPENALEX)
    assert not vus


def test_une_date_demesuree_est_bornee_a_un_mois(tmp_path):
    tete = {'retry-after': 'Fri, 31 Dec 9999 23:59:59 GMT'}
    assert N.attente_demandee(tete) == N.attente_demandee(tete, b'', 503) == 30 * 86_400 + N.MARGE
    r, _, ferme = repond(tmp_path, {'https://ex.org/a': (429, b'', tete)})
    with pytest.raises(N.Refus, match='laissée jusqu'):
        r.lire('https://ex.org/a')
    assert ferme()['ex.org']['fin'] - N.time.time() < 31 * 86_400


def pendant(r, page, ligne):
    """Un autre lancement écrit cette ligne pendant que le site répond à « page »."""
    avant = r.ouvrir

    def ouvrir(a, e):
        if a == page:
            f = os.path.join(r.dossier, N.FERMES)
            N.ecrire_json(f, dict(N.lire_json(f, {}), **ligne()))
        return avant(a, e)
    r.ouvrir = ouvrir


def test_une_demande_partie_avant_l_attente_ne_ferme_pas_le_site(tmp_path):
    """Deux agents demandent au même moment, tous deux reçoivent 429 : c'est un seul refus. La première attente n'a pas encore été faite."""
    r, _, ferme = repond(tmp_path, {'https://ex.org/b': (429, b'', {'retry-after': '6'})})
    pendant(r, 'https://ex.org/b', lambda: {'ex.org': attente_de(30, premier=dict(PREMIER, page=N.page_de('https://ex.org/a')))})
    with pytest.raises(N.Refus):
        r.lire('https://ex.org/b')
    assert ferme()['ex.org']['etat'] == 'attente' and ferme()['ex.org']['premier']['page'] == N.page_de('https://ex.org/a')


@pytest.mark.parametrize('court, demande, tenu', [(600, 6, 600), (10, 300, 305)], ids=['plus courte', 'plus longue'])
@pytest.mark.parametrize('code', [429, 503])
def test_de_deux_attentes_du_meme_site_la_plus_longue_reste_ecrite(tmp_path, court, demande, tenu, code):
    """Le site avait demandé dix minutes à un autre lancement, il en demande six à celui-ci (ou l'inverse) : le suivant tient la plus longue."""
    r, _, ferme = repond(tmp_path, {'https://ex.org/a': (code, b'', {'retry-after': str(demande)})})
    pendant(r, 'https://ex.org/a', lambda: {'ex.org': attente_de(court, panne=True)})
    with pytest.raises(N.Refus):
        r.lire('https://ex.org/a')
    assert abs(ferme()['ex.org']['fin'] - N.time.time() - tenu) < 5


@pytest.mark.parametrize('panne', ['https://api.openalex.org/works?search=y', 'https://api.openalex.org/robots.txt', 'https://api.openalex.org/rate-limit'])
def test_une_panne_puis_un_premier_429_ne_ferment_pas_le_site(tmp_path, panne):
    """La panne est écrite par l'outil lui-même, son attente est faite, puis vient le premier 429 : il a droit à son attente, la base n'est pas fermée 24 heures."""
    pages = {panne: (503, b'', {'retry-after': '6'}), OPENALEX: (429, b'', {'retry-after': '6'})}
    r, _, ferme = repond(tmp_path, pages)
    with contextlib.suppress(N.Refus):
        r._credits_restants({'x': 'y'}) if 'rate-limit' in panne else r.lire(panne if 'works' in panne else OPENALEX)
    assert [x['etat'] for x in ferme().values()] == ['attente'] and all('premier' not in x for x in ferme().values())
    if 'robots' in panne:
        del pages[panne]
    r = l_attente_est_finie(r)
    with pytest.raises(N.Refus):
        r.lire(OPENALEX)
    assert [x['etat'] for x in ferme().values()] == ['attente']


def test_fermer_la_recherche_par_le_sens_laisse_l_attente_du_site(tmp_path):
    """Pendant le second refus de la recherche par le sens, une autre recherche s'est fait demander dix minutes : elles restent dues."""
    r, _, ferme = repond(tmp_path, {SENS: (429, b'', {'retry-after': '6'})})
    with pytest.raises(N.Refus):
        r.lire(SENS)
    pendant(r, SENS, lambda: {'openalex.org': attente_de(600)})
    with pytest.raises(N.Refus):
        r.lire(SENS)
    assert ferme()['api.openalex.org:sens']['etat'] == 'fermé' and ferme()['openalex.org']['fin'] > N.time.time() + 590


def test_apres_24_heures_la_recherche_par_le_sens_a_de_nouveau_droit_a_une_attente(tmp_path):
    """Sa fermeture finie, un seul 429 ne la referme pas pour un jour de plus."""
    r, _, ferme = repond(tmp_path, {SENS: (429, b'', {'retry-after': '50'})})
    for _ in range(2):
        with pytest.raises(N.Refus):
            r.lire(SENS)
    assert ferme()['api.openalex.org:sens']['etat'] == 'fermé'
    f = os.path.join(r.dossier, N.FERMES)
    N.ecrire_json(f, {c: dict(x, fin=x['fin'] - 86_410) for c, x in ferme().items()})                   # un jour passe
    r = N.Reseau(r.ouvrir, r.dossier, attendre=lambda s: None, cache=False)
    with pytest.raises(N.Refus):
        r.lire(SENS)
    assert not any(N.ferme_encore(x) for x in ferme().values()) and any(x['etat'] == 'attente' and x['fin'] > N.time.time() for x in ferme().values())


@pytest.mark.parametrize('avant', ['rien', 'une panne', 'un 429, puis la page a répondu'])
def test_une_demande_partie_avant_l_attente_ne_ferme_rien_quoi_qu_on_ait_recu_avant(tmp_path, avant):
    """Ce lancement n'a pas de 429 en cours : une panne, ou un 429 oublié depuis, n'en sont pas un. Un autre lancement en reçoit un pendant sa demande : un seul refus, une seule attente."""
    pages = {'https://ex.org/a': (503 if avant == 'une panne' else 429, b'', {'retry-after': '6'}), 'https://ex.org/b': (429, b'', {'retry-after': '6'})}
    r, _, ferme = repond(tmp_path, pages)
    if avant != 'rien':
        with pytest.raises(N.Refus):
            r.lire('https://ex.org/a')
        if avant != 'une panne':
            del pages['https://ex.org/a']
            assert r.lire('https://ex.org/a')['code'] == 200 and ferme() == {}
    pendant(r, 'https://ex.org/b', lambda: {'ex.org': attente_de(30, premier=dict(PREMIER, page='celle d\'un autre'))})
    with pytest.raises(N.Refus):
        r.lire('https://ex.org/b')
    assert ferme()['ex.org']['etat'] == 'attente'


def test_un_site_ferme_l_est_dans_les_deux_listes(monkeypatch, tmp_path):
    """Le premier 429 n'est écrit que dans la liste du projet. Le second ferme le site : la liste du dossier déplacé le dit aussi, et l'agent lit « fermé », pas « attendez six secondes »."""
    vraie_porte(monkeypatch, lambda a: (429, b'', {'retry-after': '6'}) if a.endswith('/a') else None)
    r = lecteur_de(tmp_path / 'ailleurs')
    N.ecrire_json(N.FERMES_PROJET, {'ex.org': attente_de(-60, premier=dict(PREMIER, page='abc'))})
    with pytest.raises(N.Refus):
        r.lire('https://ex.org/a')
    assert N.lire_json(N.FERMES_PROJET, {})['ex.org']['etat'] == N.lire_json(os.path.join(r.dossier, N.FERMES), {})['ex.org']['etat'] == 'fermé'


def test_un_vieux_429_s_efface_quand_le_site_repond(tmp_path):
    """Sinon la liste se remplit de lignes mortes, que chacun relit avant chaque demande."""
    r, _, ferme = repond(tmp_path, {})
    N.ecrire_json(os.path.join(r.dossier, N.FERMES), {'ex.org': attente_de(-86_500, premier=dict(PREMIER, page='abc'))})
    assert r.lire('https://ex.org/b')['code'] == 200 and ferme() == {}


def test_un_429_du_site_compte_pour_la_recherche_par_le_sens(tmp_path):
    """La recherche ordinaire refusée, l'attente faite, la recherche par le sens refuse aussi : c'est le second refus du site ; elle, elle seule, est fermée."""
    r, _, ferme = repond(tmp_path, {OPENALEX: (429, b'', {'retry-after': '6'}), SENS: (429, b'', {'retry-after': '6'})})
    with pytest.raises(N.Refus):
        r.lire(OPENALEX)
    r = l_attente_est_finie(r)
    with pytest.raises(N.Refus, match='site fermé'):
        r.lire(SENS)
    assert ferme()['api.openalex.org:sens']['etat'] == 'fermé' and [c for c, x in ferme().items() if x['etat'] == 'fermé'] == ['api.openalex.org:sens']


@pytest.mark.parametrize('page', [SENS, OPENALEX, 'https://api.ex.org/a'], ids=['recherche par le sens', 'interface', 'sous-domaine'])
def test_apres_une_panne_sans_delai_on_attend_huit_secondes(tmp_path, page):
    """Un 503 qui ne dit pas quand revenir : huit secondes au moins, quel que soit le nom sous lequel le site a été demandé."""
    r, _, ferme = repond(tmp_path, {page: (503, b'', {})})
    with pytest.raises(N.Refus):
        r.lire(page)
    attentes = []
    r.attendre = attentes.append
    with pytest.raises(N.Refus):
        r.lire(page)
    assert max(attentes, default=0) > 7 and ferme() == {}


def test_deux_429_du_robots_txt_ferment_le_site(tmp_path):
    """Un site qui répond 429 à son robots.txt à chaque lancement : le second, après l'attente, le ferme 24 heures."""
    r, vus, ferme = repond(tmp_path, {'https://ex.org/robots.txt': (429, b'', {'retry-after': '6'})})
    for etat in ('attente', 'fermé'):
        with pytest.raises(N.Refus):
            r.lire('https://ex.org/a')
        assert [x['etat'] for x in ferme().values()] == [etat]
        r = l_attente_est_finie(r)
    assert len(vus) == 2


def test_un_compteur_en_panne_n_efface_pas_son_429(tmp_path):
    """429, puis une panne sans délai, puis 429 : c'est le second refus."""
    page = 'https://api.openalex.org/rate-limit'
    pages = {page: (429, b'', {'retry-after': '6'})}
    r, _, ferme = repond(tmp_path, pages)
    for reponse, etat in ((pages[page], 'attente'), ((500, b'', {}), 'attente'), (pages[page], 'fermé')):
        pages[page] = reponse
        r._credits_restants({'x': 'y'})
        assert [x['etat'] for x in ferme().values()] == [etat]
        r = l_attente_est_finie(r)


# ---------------------------------------------------------------- juste avant de demander
def test_la_liste_devient_impossible_a_ecrire_pendant_l_attente(tmp_path):
    """Le tour est pris, tout va bien, on attend sa seconde ; pendant ce temps le fichier ne peut plus s'écrire. La demande ne part pas."""
    r, vus, _ = repond(tmp_path, {'https://ex.org/b': (403, b'', {})})
    r.lire('https://ex.org/a')
    v, n = os.path.join(r.dossier, N.FERMES + '.verrou'), len(vus)

    def attendre(s):
        if os.path.isfile(v):
            os.remove(v)
            os.makedirs(v)
    r.attendre = attendre
    with pytest.raises(N.Refus, match='pas demandé : si ce site refusait'):
        r.lire('https://ex.org/b')
    assert len(vus) == n


@pytest.mark.parametrize('ou', ['projet', 'dossier déplacé'])
def test_les_deux_listes_doivent_pouvoir_s_ecrire(monkeypatch, tmp_path, ou):
    """Une variable déplace le dossier : un refus s'écrit dans les deux listes ; si l'une ne le peut pas, on ne demande pas."""
    vus = vraie_porte(monkeypatch, lambda a: (403, b'', {}) if a.endswith('/a') else None)
    r = lecteur_de(tmp_path / 'ailleurs')
    os.makedirs((N.FERMES_PROJET if ou == 'projet' else os.path.join(r.dossier, N.FERMES)) + '.verrou')
    with pytest.raises(N.Refus, match='pas demandé : si ce site refusait'):
        r.lire('https://ex.org/a')
    assert not vus


def test_la_fermeture_ne_garde_ni_la_recherche_ni_une_adresse_sans_fin(tmp_path):
    """La liste est relue et montrée par tous : elle dit la page refusée, pas ce qu'on y cherchait."""
    longue = 'https://ex.org/' + 'x' * 500
    r, _, ferme = repond(tmp_path, {'https://un.org/a?q=mon+secret': (403, b'', {}), 'https://deux.org/a#mon-secret': (403, b'', {}), longue: (403, b'', {})})
    for a in ('https://un.org/a?q=mon+secret', 'https://deux.org/a#mon-secret', longue):
        r.lire(a)
    assert [ferme()[x]['adresse'] for x in ('un.org', 'deux.org', 'ex.org')] == ['https://un.org/a', 'https://deux.org/a', longue[:200]] and 'secret' not in json.dumps(ferme())


def test_il_faut_la_place_de_reecrire_toute_la_liste(tmp_path, monkeypatch):
    """Il reste dix mille octets sur le disque, la liste en fait bien plus : l'essai d'écriture est aussi gros qu'elle. Il ne laisse rien derrière lui."""
    r, vus, _ = repond(tmp_path, {})
    f = os.path.join(r.dossier, N.FERMES)
    N.ecrire_json(f, {'site%d.org' % i: fermee(60) for i in range(200)})
    assert r.lire('https://ex.org/a')['code'] == 200 and not [x for x in os.listdir(r.dossier) if x.endswith('.essai')]
    n, vrai, taille = len(vus), open, os.path.getsize(f)

    class Reste:
        def __init__(self, g):
            self.g = g

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.g.close()

        def write(self, x):
            if len(x) > 10_000:
                raise OSError(28, 'No space left on device')
            return self.g.write(x)
    monkeypatch.setattr('builtins.open', lambda a, mode='r', *b, **k: Reste(vrai(a, mode, *b, **k)) if 'w' in mode and N.FERMES in str(a) else vrai(a, mode, *b, **k))
    with pytest.raises(N.Refus, match='pas demandé : si ce site refusait'):
        r.lire('https://ex.org/b')
    assert taille > 20_000 and len(vus) == n


def test_un_verrou_occupe_ne_se_passe_pas_de_force(tmp_path):
    """Un autre programme écrit la liste : passer quand même effacerait le refus qu'il vient de noter."""
    f, entre = str(tmp_path / N.FERMES), []
    with N.verrou(f):
        with pytest.raises(N.Refus, match='occupé par un autre programme'):
            with N.verrou(f, attente=0.2):
                entre.append(1)
    assert not entre
    with N.verrou(f, attente=0.2):                                        # rendu : le suivant passe
        entre.append(1)
    assert entre


def test_un_compte_des_requetes_impossible_a_verrouiller_n_est_pas_une_panne_du_site(tmp_path):
    """« Pas demandé », et non « ne répond pas » : la page n'est pas partie, et le site n'y est pour rien."""
    r, vus, _ = repond(tmp_path, {})
    os.makedirs(os.path.join(r.dossier, 'quota.json.verrou'))
    with pytest.raises(N.Refus, match='pas demandé : .*ne peut pas être verrouillé') as e:
        r.lire('https://ex.org/a')
    assert not isinstance(e.value, N.Occupee) and [a for a, _ in vus] == ['https://ex.org/robots.txt']


def test_la_trace_du_premier_refus_reste_dans_la_liste_du_projet(monkeypatch):
    """Sans variable, la liste du projet et celle du dossier sont le même fichier : écrit une fois, sinon la seconde écriture efface la trace."""
    vraie_porte(monkeypatch, lambda a: (429, b'', {'retry-after': '6'}) if a.endswith('/a') else None)
    r = lecteur_de(os.path.dirname(N.FERMES_PROJET))
    for _ in range(2):
        with pytest.raises(N.Refus):
            r.lire('https://ex.org/a')
    assert projet()['ex.org']['etat'] == 'fermé' and projet()['ex.org']['premier_refus']['raison'].startswith('trop sollicitée')


# ---------------------------------------------------------------- ce qu'un agent peut fermer
def test_un_agent_reconnu_ne_retrouve_pas_ses_trois_fermetures_au_bout_d_une_heure(depot):
    """Trois par jour, pas trois par heure : sinon un agent seul remplit la limite de la machine."""
    f, c1 = str(depot / 'brut' / '_cosmos' / 'nouveaute' / N.FERMES), str(depot / 'wiki' / 'brouillon' / 'c1')
    for age, limite in ((80_000, True), (90_000, False)):
        N.ecrire_json(f, {'s%d.org' % i: fermee(age, agent='brouillon/c1') for i in range(3)})
        code, dit, erreur, _ = lancer(depot, 'fermer', 'https://quatre.org', '--raison', '403', COSMOS_BAC=c1)
        assert code == 0 and ('pour cette tâche en un jour' in dit) == limite and (N.lire_json(f)['quatre.org']['fin'] is not None) == limite, (dit, erreur)


def test_un_dossier_deplace_ne_remet_pas_les_limites_a_zero(depot):
    """COSMOS_NOUVEAUTE vers un dossier neuf : sa liste est vide, mais c'est sur celle du projet que l'on compte."""
    f = str(depot / 'brut' / '_cosmos' / 'nouveaute' / N.FERMES)
    N.ecrire_json(f, {'s%d.org' % i: fermee(60) for i in range(3)})
    code, dit, erreur, _ = lancer(depot, 'fermer', 'https://quatre.org', '--raison', '403', COSMOS_NOUVEAUTE=str(depot.parent / 'neuf'))
    assert code == 0 and 'Déjà 3 sites' in json.loads(dit)['à vérifier'] and N.lire_json(f)['quatre.org']['fin'] is not None, (dit, erreur)


@pytest.mark.parametrize('tape, confirme', [('quatre.org', True), ('oui', False), ('', False), (EOFError, False)])
def test_au_dela_de_la_limite_seul_le_nom_retape_ferme_sans_terme(monkeypatch, tape, confirme):
    """Devant un vrai terminal, on demande ; sans la confirmation, c'est la parole d'un agent : 24 heures, à vérifier."""
    questions = []

    def clavier(question):
        questions.append(question)
        if tape is EOFError:
            raise EOFError
        return tape
    monkeypatch.setattr(N, 'SORTIE', os.path.dirname(N.FERMES_PROJET))
    monkeypatch.setattr(N, 'vrai_terminal', lambda: True)
    monkeypatch.setattr('builtins.input', clavier)
    N.ecrire_json(N.FERMES_PROJET, {'s%d.org' % i: fermee(60) for i in range(3)})
    N.declarer('https://quatre.org/a', '403')
    x = projet()['quatre.org']
    assert len(questions) == 1 and (x['par'], x['fin'] is None, 'a_verifier' in x) == (('personne', True, False) if confirme else ('agent', False, True))


# ---------------------------------------------------------------- le bouton de la personne
def au_projet(monkeypatch, L):
    monkeypatch.setattr(N, 'SORTIE', os.path.dirname(N.FERMES_PROJET))
    monkeypatch.setattr(N, 'enferme', lambda: False)
    N.ecrire_json(N.FERMES_PROJET, L)


def test_la_trace_d_abord_et_sous_le_verrou_de_la_liste(monkeypatch):
    """La trace ne peut pas s'écrire (disque plein) : le site reste fermé. Et personne n'écrit la liste en même temps."""
    au_projet(monkeypatch, {'nature.com': fermee(60)})
    avant, vrai, libre = projet(), N.ecrire_json, []

    def ecrire(f, d, plein=[True]):
        with contextlib.suppress(N.Refus):
            with N.verrou(N.FERMES_PROJET, attente=0.0):
                libre.append(f)
        if plein[0] and os.path.basename(f) == N.ROUVERTS:
            plein[0] = False
            raise OSError(28, 'No space left on device')
        vrai(f, d)
    monkeypatch.setattr(N, 'ecrire_json', ecrire)
    with pytest.raises(OSError):
        N.rouvrir('nature.com')
    assert projet() == avant
    N.rouvrir('nature.com')
    assert projet() == {} and len(N.rouverts()) == 1 and not libre


def test_chaque_reouverture_garde_sa_trace(monkeypatch):
    """Deux sites rouverts : deux traces, qui comptent toutes deux dans les limites de l'agent."""
    au_projet(monkeypatch, {'a.org': fermee(60), 'b.org': fermee(50), 'c.org': fermee(40)})
    monkeypatch.setattr(N, 'vrai_terminal', lambda: False)
    N.rouvrir('a.org'), N.rouvrir('b.org')
    assert sorted(x['site'] for x in N.rouverts().values()) == ['a.org', 'b.org']
    assert 'Déjà 3 sites' in N.declarer('https://d.org/x', '403')['à vérifier']


def test_rouvrir_ne_rend_pas_un_refus_dont_le_terme_est_passe(monkeypatch):
    au_projet(monkeypatch, {'ex.org': fermee(90_000, remplace=fermee(100_000, par='outil', fin=N.time.time() - 10))})
    N.rouvrir('ex.org')
    assert projet() == {}


def test_rouvrir_ne_reecrit_pas_une_liste_illisible(monkeypatch):
    au_projet(monkeypatch, {'nature.com': fermee(60), 'autre.org': 3})
    avant = projet()
    with pytest.raises(N.Refus, match='illisible .« autre.org »'):
        N.rouvrir('nature.com')
    assert projet() == avant and N.rouverts() == {}


@pytest.mark.parametrize('rouvert, dit', [(-60, True), (-7200, False)], ids=['pendant le contrôle', 'avant le contrôle'])
def test_le_juge_sait_ce_qui_etait_encore_ferme_pendant_son_controle(faux, dossier, monkeypatch, rouvert, dit):
    """Fermé il y a trois heures ; contrôle commencé il y a une heure. Rouvert depuis : ce contrôle n'a pas pu le lire, c'est dit. Rouvert avant : il a pu, on ne dit rien."""
    faux()
    dossier['debut'] = le(-3600)
    au_projet(monkeypatch, {'nature.com': fermee(10_800)})
    vrai = N.maintenant
    monkeypatch.setattr(N, 'maintenant', lambda: le(rouvert))
    N.rouvrir('nature.com')
    monkeypatch.setattr(N, 'maintenant', vrai)
    assert [x['site'] for x in N.fermetures(dossier)] == (['nature.com'] if dit else [])


def test_etat_montre_ce_que_des_agents_ont_ferme(faux, monkeypatch, capsys):
    faux()
    monkeypatch.setattr(N, 'entetes_openalex', dict)
    N.ecrire_json(N.FERMES_PROJET, {'nature.com': fermee(60, agent='essaim-ab/c1'), 'outil.org': fermee(60, par='outil')})
    assert [(x['site'], x['agent']) for x in json.loads(commande(monkeypatch, capsys, 'etat')[1])['fermes_sur_la_parole_d_un_agent']] == [('nature.com', 'essaim-ab/c1')]


# ---------------------------------------------------------------- l'agent reconnu : son dossier
def test_un_dossier_d_agent_qui_est_un_lien_ne_mene_pas_dehors(depot):
    """COSMOS_BAC dit wiki/brouillon/lien, et ce lien mène chez la personne : ce n'est pas un dossier de contrôle."""
    lien, dehors = depot / 'wiki' / 'brouillon' / 'lien', depot.parent / 'dehors'
    if os.name == 'nt':
        import subprocess
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(lien), str(dehors)], check=True, capture_output=True)
    else:
        os.symlink(str(dehors), str(lien))
    code, dit, erreur, change = lancer(depot, 'court', str(dehors / 'd.json'), '--sortie', str(dehors / 'neuf.json'), COSMOS_BAC=str(lien))
    assert code == 1 and change == {} and not dit and 'COSMOS_BAC ne désigne pas un dossier de contrôle' in erreur


def test_des_jugements_pris_hors_de_tout_controle_ne_se_posent_pas(depot, dossier):
    """Un fichier de jugements laissé dans atelier/ n'est l'avis de personne : il ne se pose dans aucun contrôle."""
    N.ecrire_json(str(depot / 'atelier' / 'suivi' / 'j.json'), jugement(dossier, classe='voisin'))
    for c in ('juger', 'conclure'):
        code, dit, erreur, change = lancer(depot, c, 'brouillon/c1/d.json', '../atelier/suivi/j.json')
        assert code == 1 and change == {} and 'même dossier de contrôle' in erreur, (erreur, change)

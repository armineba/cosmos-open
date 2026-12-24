# -*- coding: utf-8 -*-
"""Le modèle local : un examen avant tout départ, un seul métier, un seul mot permis (« déjà fait »), aucune commande choisie par le modèle.

Le serveur de modèles est faux et n'écoute que sur 127.0.0.1 ; les bases de publications aussi sont fausses ; le wiki est une copie, avec son vrai outil."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import pytest

import test_lanceur as base
from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_session import depot, donner, recu  # noqa: F401
import local
import locaux
import session

ICI = os.path.dirname(os.path.abspath(__file__))
FAIT = 'Using weather radar to help'                             # la publication des fausses bases à qui le faux modèle dit oui
BASES = '''# -*- coding: utf-8 -*-
"""Le vrai outil des contrôles, sur de fausses bases ; il note les commandes reçues."""
import json, os, sys
ICI = os.path.dirname(os.path.abspath(__file__))
sys.path[0:1] = [%r, %r]
sys.path.append(%r)                                          # là où est pytest : le lanceur ne transmet pas PYTHONPATH
if __name__ != '__main__':
    raise OSError('un programme : le lanceur, qui veut lire la liste des sites fermés, fait comme si elle manquait')
with open(os.path.join(ICI, 'commandes.txt'), 'a', encoding='utf-8') as f:
    f.write(json.dumps(sys.argv[1:]) + '\\n')
import test_nouveaute as T
N = T.N
N.RACINE = os.path.dirname(ICI)                                 # le dépôt de l'essai : c'est là qu'il a le droit d'écrire
N.TOURS, N.FERMES_PROJET = os.path.join(ICI, 'tours'), os.path.join(ICI, 'fermes.json')      # rien dans le vrai dépôt
if os.path.exists(os.path.join(ICI, 'panne.txt')):
    sys.exit('aucune base ne répond')
N.SORTIE, N.CLE_OPENALEX, N.F_MOISSONS, N.F_INDEX, N.RETIREES = (os.path.join(ICI, x) for x in ('sortie', 'cle', 'm', 'i', 'r'))
N.FERMES_RECOLTE = []
vrai = N.Reseau
N.Reseau = lambda *a, **k: vrai(T.Faux(), ICI, attendre=lambda s: None)
N.main()
'''


@pytest.fixture
def serveur(monkeypatch):
    ouverts = []

    def creer(comportement='bon', **k):
        s = base.faux.Modeles(0, comportement, **k)
        ouverts.append(s)
        monkeypatch.setenv('COSMOS_LOCAUX', 'Ollama:%d' % s.server_port)
        return s
    yield creer
    for s in ouverts:
        s.shutdown()
        s.server_close()


def pret(tmp_path, depot, essai=True):
    os.makedirs(depot / 'cosmos')
    regles = [os.path.join(os.path.dirname(os.path.dirname(ICI)), x) for x in ('oa_robots.py', 'sites_interdits.json')]
    for x in regles if all(map(os.path.exists, regles)) else ():          # sans eux, l'outil des contrôles ne demande plus rien à personne ; avant qu'ils y soient tous les deux, il ne les lit pas
        shutil.copy(x, str(depot))
    (depot / 'cosmos' / 'nouveaute.py').write_text(BASES % (ICI, os.path.dirname(ICI), os.path.dirname(os.path.dirname(pytest.__file__))), encoding='utf-8')
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.reglages = L.etat['reglages'] = dict(L.reglages, averti=['local'], agent='local')
    L.regarder_agents()
    assert L.etat['agent']['cle'] == 'local' and L.etat['agent']['essai'] == {'phase': 'aucun'} and L.etat['agent']['argent'] == 'non'
    if essai:
        L.essayer()
        assert L.etat['agent']['essai']['sait'], L.etat['agent']['essai']
    return L


def commandes(depot):
    return [json.loads(x) for x in (depot / 'cosmos' / 'commandes.txt').read_text(encoding='utf-8').splitlines()]


def pages(depot, genre):
    return [f for r, _, fs in os.walk(depot) for f in fs if f.startswith(genre + '-') and f.endswith('.md')]


# ---------------------------------------------------------------- l'examen
@pytest.mark.parametrize('comportement, sait, vus', [('bon', True, 24), ('pense', True, 24), ('vieux', True, 24), ('oui', False, None), ('non', False, None), ('invente', False, None)])
def test_l_examen_separe_ceux_qui_savent(serveur, comportement, sait, vus):
    s = serveur(comportement)
    r = local.epreuve(s.server_port, 'essai-petit')
    assert r['sait'] is sait and (r['vus'] == vus and r['justes'] == 24 if sait else r['vus'] < 24 and r['justes'] < r['vus'])


def test_l_examen_rate_s_arrete_des_que_c_est_joue(serveur):
    s = serveur('oui')
    r = local.epreuve(s.server_port, 'essai-petit')
    assert r['vus'] - r['justes'] == local.NON_MAX + 1


@pytest.mark.parametrize('comportement', ['bavard', 'tombe'])
def test_un_modele_qui_ne_suit_pas_le_formulaire_est_dit(serveur, comportement):
    with pytest.raises(local.Panne):
        local.epreuve(serveur(comportement).server_port, 'essai-petit')


def test_un_modele_trop_lent_est_dit(serveur):
    with pytest.raises(local.Panne, match='trop de temps'):
        local.epreuve(serveur('lent').server_port, 'essai-petit', attente=0.5)


def test_la_cle_de_l_examen_tient():
    E = local.lire_epreuve()
    cas = [(q, c) for q in E['questions'] for c in q['cas']]
    assert len(cas) == 24 and sum(c['reponse'] for _, c in cas) == 10
    for q, c in cas:
        assert q['question'] and q['anglais'] and q['mecanisme'] and q['ailleurs'] and re.match(r'https://(doi|arxiv)\.org/', c['adresse']) and 150 < len(c['resume']) <= local.RESUME
    hasard = max(sum(_bin(14, k, p) for k in range(local.NON_MAX + 1)) * sum(_bin(10, k, p) for k in range(local.OUI_MIN, 11)) for p in [i / 100 for i in range(101)])
    assert hasard < 0.001                                      # répondre au hasard, quelle que soit la façon, ne passe pas une fois sur mille


def de_qui(c):
    """Pourquoi le texte d'un cas ne peut pas être publié, ou ''. Un résumé appartient à ses auteurs : il ne sort pas d'ici sans une permission écrite."""
    if c.get('texte_de') == 'nous':
        return 'écrit par nous, il n\'a pas de licence à citer' if 'licence' in c or 'phrase' in c else ''
    if c.get('texte_de') == 'source':
        return '' if all(isinstance(c.get(k), str) and c[k].strip() for k in ('licence', 'phrase')) else 'recopié, sans dire ce qui le permet'
    return 'on ne sait pas de qui est ce texte'


def test_chaque_texte_de_l_examen_dit_de_qui_il_est():
    assert [(c['titre'], de_qui(c)) for q in local.lire_epreuve()['questions'] for c in q['cas'] if de_qui(c)] == []


@pytest.mark.parametrize('cas', [{}, {'texte_de': ''}, {'texte_de': 'eux'}, {'texte_de': 'source'}, {'texte_de': 'source', 'licence': 'CC BY 4.0'}, {'texte_de': 'source', 'licence': 'CC BY 4.0', 'phrase': ' '},
                                 {'texte_de': 'nous', 'licence': 'CC BY 4.0'}], ids=range(7))
def test_un_texte_qui_ne_dit_pas_de_qui_il_est_est_refuse(cas):
    assert de_qui(cas) and not de_qui({'texte_de': 'source', 'licence': 'CC BY 4.0', 'phrase': 'This work is licensed under CC BY 4.0.'})


def _bin(n, k, p):
    from math import comb
    return comb(n, k) * p ** k * (1 - p) ** (n - k)


@pytest.mark.parametrize('texte, bon', [('{"note": 8, "constat": "a", "manque": "", "extrait": "b"}', 8), ('Voici : ```json\n{"note": 3.0, "constat": "a", "manque": "c", "extrait": "b"}\n```', 3),
                                        ('<think>{"note": 9}</think>{"note": 0, "constat": "a", "manque": "c", "extrait": "b"}', 0), *(('{"note": %s, "constat": "a", "manque": "c", "extrait": "b"}' % x, False) for x in ('"8"', 'true', '11', '-1', '7.5', '1e999', 'NaN', 'null')),
                                        ('{"note": 8}', False), ('[1]', False), ('', False), (None, False), ('{' * 5000, False)])
def test_une_reponse_se_lit_ou_se_refuse(texte, bon):
    o = local.lire_reponse(texte, local.FORMES['lire'])
    assert o is None if bon is False else o['note'] == bon and type(o['note']) is int


# ---------------------------------------------------------------- dans le lanceur
def test_sans_examen_rien_ne_part(tmp_path, depot, serveur):  # noqa: F811
    serveur()
    L = pret(tmp_path, depot, essai=False)
    with pytest.raises(ValueError, match='examen'):
        L.partir({'travail': 'chercher', 'sujets': [], 'don': {'genre': 'minutes', 'valeur': 30}, 'accord': None})
    L.essayer()
    assert L.etat['agent']['essai']['justes'] == 24
    with pytest.raises(ValueError, match='examen'):            # résoudre : jamais avec un modèle local
        L.partir({'travail': 'resoudre', 'sujets': [], 'don': {'genre': 'minutes', 'valeur': 30}, 'accord': None})
    M = la.Lanceur(str(tmp_path / 'donnees'))                  # l'examen réussi est gardé, pour ce modèle-là seulement
    M.regarder_agents()
    assert M.etat['agent']['essai']['sait']
    M.regler('modele', M.etat['agent']['modeles'][1]['cle'])
    M.regarder_agents()
    assert M.etat['agent']['nom'] == 'essai-grand:8b' and M.etat['agent']['essai'] == {'phase': 'aucun'}


def test_ce_qui_tourne_ailleurs_n_est_pas_propose(tmp_path, depot, serveur):  # noqa: F811
    """Ollama répond aussi pour des modèles en ligne. Avec eux, « le modèle tourne ici » serait faux, et le travail pourrait coûter."""
    s = serveur()
    s.modeles = {'grand:120b-cloud': {}, 'grand:cloud': {}, 'copie-a-moi': {'remote_model': 'grand:120b', 'remote_host': 'https://exemple.org:443'}, 'sans-empreinte': {'digest': ''}, 'essai-petit': {'remote_host': ''}}
    L = pret(tmp_path, depot, essai=False)
    assert [m['nom'] for m in L.etat['agent']['modeles']] == ['essai-petit']
    s.modeles.pop('essai-petit')
    L.regarder_agents()
    assert L.etat['agent']['phase'] == 'absent' and not L.etat['agent']['modeles']


def test_un_relais_sur_le_port_de_llama_cpp_n_est_pas_un_modele_local(monkeypatch, serveur):
    s = serveur()
    monkeypatch.setenv('COSMOS_LOCAUX', 'llama.cpp:%d,LM Studio:%d' % (s.server_port, s.server_port))
    assert [x['nom'] for x in locaux.serveurs()] == ['LM Studio']
    s.signe = 'llamacpp'
    assert [x['nom'] for x in locaux.serveurs()] == ['llama.cpp', 'LM Studio'] and list(locaux.serveurs()[0]['modeles']) == ['essai-petit', 'essai-grand:8b']


@pytest.mark.parametrize('nom', ['Ollama', 'LM Studio'])
def test_l_examen_vaut_pour_ce_modele_pas_pour_son_nom(tmp_path, depot, serveur, monkeypatch, nom):  # noqa: F811
    s = serveur()
    monkeypatch.setenv('COSMOS_LOCAUX', '%s:%d' % (nom, s.server_port))
    L = pret(tmp_path, depot)
    L.regarder_agents()
    assert L.etat['agent']['essai']['sait']
    M = la.Lanceur(str(tmp_path / 'donnees'))                  # le lanceur rouvert : sans vraie empreinte, l'examen est à refaire
    M.regarder_agents()
    assert M.etat['agent']['essai'].get('sait', False) == (nom == 'Ollama')
    s.poids = 'b'                                              # le même nom, d'autres poids
    L.partir({'travail': 'chercher', 'sujets': [], 'don': {'genre': 'minutes', 'valeur': 30}, 'accord': None})
    L.fil.join(30)
    assert (L.etat['session']['phase'], L.etat['session']['code']) == ('refus', 'modele') and not pages(depot, 'controle')
    L.regarder_agents()
    assert L.etat['agent']['essai'] == {'phase': 'aucun'}


def test_un_modele_change_pendant_son_examen(tmp_path, depot, serveur):  # noqa: F811
    s = serveur()
    L = pret(tmp_path, depot, essai=False)
    vrai = local.epreuve
    try:
        local.epreuve = lambda *a: (vrai(*a), setattr(s, 'poids', 'b'))[0]
        L.essayer()
    finally:
        local.epreuve = vrai
    assert L.etat['agent']['essai']['phase'] == 'panne' and not L.essais


def test_deux_mots_recopies_ne_prouvent_rien():
    q, m = {'question': 'q'}, lambda extrait: type('M', (), {'demander': lambda *a: {'constat': 'c', 'manque': 'rien', 'note': 10, 'extrait': extrait}})()
    titre, resume = 'Radar for birds', 'We stop the turbines when the radar sees a flock of birds coming.'
    assert not local.repond(m('Radar for birds'), q, titre, resume) and not local.repond(m('the turbines'), q, titre, resume) and not local.repond(m('We stop turbines when a flock comes near'), q, titre, resume)
    assert local.repond(m('We stop the turbines when the radar sees a flock'), q, titre, resume)


def test_un_modele_trop_faible_ne_part_pas(tmp_path, depot, serveur):  # noqa: F811
    serveur('oui')
    L = pret(tmp_path, depot, essai=False)
    L.essayer()
    assert L.etat['agent']['essai']['phase'] == 'fini' and not L.etat['agent']['essai']['sait']
    with pytest.raises(ValueError, match='examen'):
        L.partir({'travail': 'chercher', 'sujets': [], 'don': {'genre': 'minutes', 'valeur': 30}, 'accord': None})


def test_l_examen_s_arrete(tmp_path, depot, serveur):  # noqa: F811
    serveur(attente=0.05)
    L = pret(tmp_path, depot, essai=False)
    L.agir('essayer', {})
    fin = time.monotonic() + 10
    while L.etat['agent']['essai'].get('fait', 0) < 2 and time.monotonic() < fin:
        time.sleep(0.02)
    L.agir('arreter', {})
    while L.essaye and time.monotonic() < fin:
        time.sleep(0.02)
    assert L.etat['agent']['essai'] == {'phase': 'aucun'} and not os.path.exists(tmp_path / 'donnees' / 'lanceur' / 'essais.json')


def jusqua(L, assez):
    """Une session arrêtée dès qu'elle en a fait assez, aussi lente que soit la machine : quinze secondes suffisaient, sauf un jour où elle était chargée (24/12/2026)."""
    donner(L, 'minutes', 5, attendre=0)
    fin = time.monotonic() + 120
    while not assez() and L.fil.is_alive() and time.monotonic() < fin:
        time.sleep(0.05)
    L.agir('arreter', {})
    L.fil.join(30)
    assert not L.fil.is_alive()
    return L.etat['session']


def deposes(L):
    return L.etat['session'].get('deposes') or []


def test_une_reponse_trouvee_est_deposee_avec_sa_preuve(tmp_path, depot, serveur):  # noqa: F811
    s = serveur(titre=FAIT)
    L = pret(tmp_path, depot)
    n = len(s.vus)
    fini = jusqua(L, lambda: deposes(L))
    assert fini['deposes'], (fini, open(next((depot / 'wiki').glob('essaim-*/*.jsonl')), encoding='utf-8').read()[-900:])
    assert all(d['a_confirmer'] for d in fini['deposes']) and any('À confirmer par un autre agent.' in open(os.path.join(x, f), encoding='utf-8').read() for x, _, fs in os.walk(depot) for f in fs if f.startswith('controle-') and f.endswith('.md'))
    assert {d['verdict'] for d in fini['deposes']} == {'déjà fait'} and {d['genre'] for d in fini['deposes']} == {'controle'}
    f = next(os.path.join(r, x) for r, _, fs in os.walk(depot / 'atelier') for x in fs if x == fini['deposes'][0]['id'] + '.md')
    page = open(f, encoding='utf-8').read()
    assert FAIT in page and 'modèle local' in page and '10.1234/aaa' in page
    assert '\n- lu par : modèle local\n' in page
    assert not pages(depot, 'prise')
    assert all(o['model'] == 'essai-petit' and set(o) <= {'model', 'temperature', 'max_tokens', 'stream', 'messages', 'response_format', 'reasoning_effort', 'chat_template_kwargs'} for o in s.vus[n:])      # ni outil, ni fonction
    assert {c[0] for c in commandes(depot)} == {'controler', 'conclure'}


def lue(tmp_path, depot, serveur, combien=1):
    """Une question qu'un modèle local dit déjà faite, avec le vrai outil du wiki : (lanceur, wiki, question, avis). combien : les avis attendus avant d'arrêter."""
    serveur(titre=FAIT)
    L = pret(tmp_path, depot)
    avis = jusqua(L, lambda: len(deposes(L)) >= combien)['deposes'][0]['id']
    for v in depot.rglob('.verrou'):                           # un outil coupé net pendant qu'il réservait : il n'y a plus personne, et le suivant attendrait une minute
        v.unlink()
    W = session.wiki(str(depot))
    w = W.Wiki(str(depot / 'wiki'))
    return L, W, w.suivi[avis]['problématique'], avis


def nouveaute_de(W, depot, q):
    w = W.Wiki(str(depot / 'wiki'))
    return W.nouveaute(w.prob[q], w.de(q, 'controle')), W.suspendus(w.prob[q], w.de(q, 'controle'))


def outil(depot, *mots):
    r = subprocess.run([sys.executable, '-B', 'outils/wiki.py', *mots], cwd=depot / 'wiki', env=dict(os.environ, PYTHONIOENCODING='utf-8'), capture_output=True, timeout=60)
    return r.returncode, r.stdout.decode('utf-8', 'replace')


def test_son_avis_seul_n_ecarte_pas_la_question(tmp_path, depot, serveur):  # noqa: F811
    """Avec le vrai outil : la question reste ouverte ; un autre modèle local ne la reprend pas ; un agent en ligne de la même personne, si, et en premier."""
    L, W, q, avis = lue(tmp_path, depot, serveur, combien=2)
    assert session.LOCAL_LU == W.LOCAL_LU
    etat, attend = nouveaute_de(W, depot, q)
    assert etat == 'candidate' and [c['identifiant'] for c in attend] == [avis]
    w = W.Wiki(str(depot / 'wiki'))
    for famille, la_prend in (('local', False), ('claude', True)):
        s = session.Session(str(depot), str(tmp_path), {'famille': famille, 'cle': famille}, None, 'chercher', [], lambda **k: None, {}, deja=L.deja | (L.lues if famille == 'local' else set()))
        assert (q in [v for _, v, _ in s.libres(w, 'controle')]) == la_prend, famille
    s = session.Session(str(depot), str(tmp_path), {'famille': 'local', 'cle': 'local'}, None, 'chercher', [], lambda **k: None, {})      # sans la mémoire de ce lanceur : le wiki le dit
    assert q not in [v for _, v, _ in s.libres(w, 'controle')]
    autre = next(d['id'] for d in L.etat['session']['deposes'] if w.suivi[d['id']]['problématique'] != q)      # une question que personne n'a lue lui revient
    sujet, f = w.suivi[autre]['problématique'], next((depot / 'atelier').rglob(autre + '.md'))
    f.unlink()
    assert sujet in [v for _, v, _ in s.libres(W.Wiki(str(depot / 'wiki')), 'controle')]
    assert outil(depot, 'prendre', 'controle', '--vise', q, '--agent', 'petit', '--lu-par', 'modèle local')[0] == 3
    assert outil(depot, 'prendre', 'controle', '--vise', q, '--agent', 'grand')[0] == 0


@pytest.mark.parametrize('resultat, etat', [('identique', 'déjà connue'), ('contesté', 'candidate')])
def test_un_agent_en_ligne_a_le_dernier_mot(tmp_path, depot, serveur, resultat, etat):  # noqa: F811
    _, W, q, avis = lue(tmp_path, depot, serveur)
    f = depot / 'wiki' / 'brouillon' / 'second.json'
    modele = json.loads(outil(depot, 'rejeu', '--modele')[1])
    champs = {'problématique': q, 'fichier rejoué': avis, 'agent': 'grand', 'titre': 'Second avis', 'date': W.aujourdhui(), 'résultat': resultat, 'lu par': 'agent en ligne'}
    f.write_text(json.dumps({k: champs.get(k, 'Relu en entier.') for k in modele if k in champs or k[:1].isupper()}, ensure_ascii=False), encoding='utf-8')
    code, dit = outil(depot, 'rejeu', 'brouillon/second.json')
    assert code == 0, dit
    assert nouveaute_de(W, depot, q) == (etat, []), dit


def test_il_dit_qui_il_est_en_prenant_la_place():
    """Entre le choix du lanceur et la réservation, un autre modèle local a pu passer : l'outil répond 3, et rien ne se fait."""
    c, vues = local.Controle(1, 'm', 'prob-0123456789', 'essaim-a/b'), []
    c.pret.set()
    c.outil = lambda *mots: (vues.append(mots), (3, 'à un agent en ligne'))[1]
    assert c.faire() is False and len(vues) == 1 and vues[0][1] == 'prendre' and vues[0][-2:] == ('--lu-par', session.LOCAL_LU)


def test_arrete_pendant_qu_il_reserve(monkeypatch):
    """Coupé net à ce moment-là, l'outil du wiki laisserait son verrou, et le suivant attendrait une minute : la réservation se finit, puis la place est rendue."""
    c, faits, commence = local.Controle(1, 'm', 'prob-0123456789', 'essaim-a/b'), [], threading.Event()
    c.pret.set()

    def outil(_, mot, *mots):
        faits.append(mot)
        commence.set()
        if mot == 'prendre':
            time.sleep(0.4)
            faits.append('pris')
        return 0, 'prise-0123456789'
    c.outil, c.question = outil, lambda: {}['la suite']
    monkeypatch.setattr(local.sys, 'stdin', ['{"interrompre": true}\n'])
    monkeypatch.setattr(local.os, '_exit', lambda n: faits.append('fin'))
    f = threading.Thread(target=lambda: commence.wait(5) and c.entendre(), daemon=True)
    f.start()
    with pytest.raises(KeyError):
        c.faire()
    f.join(5)
    assert faits == ['prendre', 'pris', 'rendre', 'fin']


def test_rien_trouve_ne_depose_rien_et_laisse_la_place(tmp_path, depot, serveur):  # noqa: F811
    serveur()                                                  # sait la clé de l'examen, ne reconnaît rien dans les bases
    L = pret(tmp_path, depot)
    avant = sorted(pages(depot, 'controle'))
    fini = jusqua(L, lambda: L.session and len(L.session.faites) >= 2)
    assert fini['raison'] != 'panne' and fini['deposes'] == [] and sorted(pages(depot, 'controle')) == avant and not pages(depot, 'prise'), fini
    r = recu(tmp_path)
    assert len(r['faites']) >= 2 and len(set(r['faites'])) == len(r['faites'])      # une question sans réponse n'arrête pas la suite
    assert set(r['faites']) <= L.lues and not set(r['faites']) & L.deja               # un agent plus fort peut encore les prendre ici


def test_un_oui_sans_preuve_ne_compte_pas(tmp_path, depot, serveur):  # noqa: F811
    s = serveur()
    L = pret(tmp_path, depot)
    s.comportement = 'invente'
    s.titre = FAIT
    fini = jusqua(L, lambda: deposes(L) or L.session and L.session.faites)      # une question finie, avec ou sans dépôt
    assert any('PUBLICATION : ' + FAIT in o['messages'][1]['content'] and 'note : de 0 à 10' in o['messages'][0]['content'] for o in s.vus), fini      # il l'a bien lue, et a dit oui
    assert fini['deposes'] == [] and 'conclure' not in {c[0] for c in commandes(depot)}


def test_les_bases_en_panne_rendent_la_place(tmp_path, depot, serveur):  # noqa: F811
    serveur()
    L = pret(tmp_path, depot)
    (depot / 'cosmos' / 'panne.txt').write_text('', encoding='utf-8')
    fini = donner(L, 'minutes', 5)
    assert fini['raison'] == 'panne' and 'recherche en ligne' in fini['panne'] and not pages(depot, 'prise')


def test_arreter_n_attend_pas_le_modele(tmp_path, depot, serveur):  # noqa: F811
    s = serveur()
    L = pret(tmp_path, depot)
    s.comportement = 'lent'
    donner(L, 'minutes', 30, attendre=0)
    fin = time.monotonic() + 30
    while not pages(depot, 'prise') and time.monotonic() < fin:
        time.sleep(0.05)
    time.sleep(0.5)
    t = time.monotonic()
    L.agir('arreter', {})
    L.fil.join(20)
    assert not L.fil.is_alive() and time.monotonic() - t < 12 and L.etat['session']['raison'] == 'personne' and not pages(depot, 'prise')


def test_le_modele_ne_choisit_ni_commande_ni_adresse():
    source = open(local.__file__, encoding='utf-8').read()
    assert 'shell' not in source and source.count('HTTPConnection(') == 1 and "HTTPConnection('127.0.0.1'" in source
    assert re.findall(r"self\.outil\('([^']+)', '([^']+)'", source) == [('outils/wiki.py', 'rendre'), ('outils/wiki.py', 'prendre'), ('../cosmos/nouveaute.py', 'controler'),
                                                                        ('../cosmos/nouveaute.py', 'conclure'), ('outils/wiki.py', 'controle')]


@pytest.mark.parametrize('metier, vise, bac', [('tentative', 'prob-0123456789', 'essaim-a/b'), ('controle', '--aide', 'essaim-a/b'), ('controle', 'prob-0123456789', '../ailleurs')])
def test_le_programme_refuse_un_autre_travail(tmp_path, metier, vise, bac):
    r = subprocess.run([sys.executable, '-B', local.__file__, '1', 'm', metier, vise, bac], cwd=tmp_path, input=b'', capture_output=True, timeout=30)
    assert json.loads(r.stdout)['fin'] and not os.listdir(tmp_path)


@pytest.mark.parametrize('dit, depose', [('déjà fait', True), ('à confirmer', False), ('rien trouvé', False), (None, False)])
def test_un_seul_verdict_se_depose(tmp_path, monkeypatch, dit, depose):
    """Un modèle local ne sait dire que « déjà fait ». Si l'outil conclut autre chose de ses réponses, rien ne part."""
    c, vues = local.Controle(1, 'm', 'prob-0123456789', 'essaim-a/b'), []
    c.modele = type('M', (), {'demander': lambda *a: None})()
    c.ecrire, c.signer = lambda nom, o: nom, lambda: 'champs.json'
    c.outil = lambda *mots: (vues.append(mots), (0, 'du texte\n' + json.dumps({'verdict': dit})))[1]
    q, e = {'question': 'q', 'anglais': 'q', 'mecanisme': 'm', 'ailleurs': 'b'}, {'titre': 't', 'resume': 'r'}
    assert bool(c.deposer('d.json', q, e, {'r': 1, 'recette': False, 'extrait': 'x'}, 3)) == depose
    assert any('controle' in v for v in vues) == depose and any('conclure' in v for v in vues)


def test_un_examen_d_avant_ne_vaut_plus(tmp_path, depot, serveur):  # noqa: F811
    """L'examen a changé depuis : il est à repasser."""
    serveur()
    L = pret(tmp_path, depot)
    f = tmp_path / 'donnees' / 'lanceur' / 'essais.json'
    o = json.loads(f.read_text(encoding='utf-8'))
    assert [r['sait'] for r in o.values()] == [True]
    f.write_text(json.dumps({k: dict(r, version=r['version'] - 1) for k, r in o.items()}), encoding='utf-8')
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.regarder_agents()
    assert L.etat['agent']['essai'] == {'phase': 'aucun'}


def test_les_modeles_ne_sont_cherches_que_sur_cette_machine(monkeypatch):
    """« localhost » est un nom : la machine, ou quelqu'un, peut le faire mener ailleurs. 127.0.0.1 est cette machine."""
    vus = []

    def creer(adresse, *a, **k):
        vus.append(adresse[0])
        raise ConnectionRefusedError
    monkeypatch.setattr('socket.create_connection', creer)
    monkeypatch.setenv('COSMOS_LOCAUX', 'Ollama:1,LM Studio:2,llama.cpp:3')
    assert locaux.serveurs() == []
    with pytest.raises(local.Panne):
        local.Modele(1, 'm').demander('lire', 'c', 't')
    assert vus == ['127.0.0.1'] * 4


def test_le_serveur_dit_ses_modeles(serveur):
    s = serveur()
    assert [dict(x, modeles=list(x['modeles'])) for x in locaux.serveurs()] == [{'nom': 'Ollama', 'port': s.server_port, 'modeles': ['essai-petit', 'essai-grand:8b']}]

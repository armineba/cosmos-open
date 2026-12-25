# -*- coding: utf-8 -*-
"""La part de l'ordinateur, à l'écran : le choix dans PARAMÈTRES, la ligne du départ, et la session à plusieurs.

La vraie page tourne dans node (le banc de test_lanceur_langue.py) ; l'état vient du vrai lanceur, dont seule la mesure est fausse. Le navigateur, lui, est joué par lanceur/essais/navigateur.js."""
import json
import os
import re

import pytest

import test_lanceur_langue as langue
from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_langue import avec_node, lire, PAGE
import ressources

GO = ressources.GO
GRAND = {'coeurs': 16, 'memoire': 32 * GO, 'libre': 24 * GO, 'oisif': 1.0}
SERRE = dict(GRAND, libre=8 * GO)
CARTE = {'nom': '<img src=x onerror=alert(1)>', 'memoire': 10.0, 'libre': 9.0}
UN, ADAPTATIF = {'mode': 'un'}, {'mode': 'adaptatif'}
EN_LIGNE, LOCAL, COMMANDE = {'cle': 'claude', 'famille': 'officiel'}, {'cle': 'local', 'famille': 'local', 'nom': 'X'}, {'cle': 'autre:x', 'famille': 'autre', 'nom': 'X'}
PART = lambda p: {'mode': 'part', 'part': p}

# Le même faux écran ; à la suite, un geste après l'autre. Son serveur tient le contrat du vrai : « partir » sans un entier de 1 à 20 dans « agents » est refusé (400), et ce nombre revient dans l'état, « annonce ».
# cas.refuse : le lanceur ne garde aucun réglage ; cas.lent : la première demande traîne, la suivante moins
CONTRAT = r"""demandes.push(x); if (x.action === 'partir') { if (!Number.isInteger(x.agents) || x.agents < 1 || x.agents > 20) return { ok: false, status: 400, json: async () => ({}) };
    const a = { numero: 1, metier: 'controle', titre: 'T', fait: 'lit', sur: '' }; E.session = Object.assign({ phase: 'travaille', genre: 'part', valeur: 5, avance: 0, deposes: [], agents: [a], permis: x.agents, limite: 'annonce', annonce: x.agents }, a); E.version++; reveil(); }"""
BANC = langue.ECRAN.split('const langue = (mot)')[0].replace('demandes.push(x);', CONTRAT).replace("if (x.action === 'regler') {", "if (x.action === 'regler' && cas.refuse) return { ok: true, json: async () => ({ refuse: true }) }; if (x.action === 'regler') { for (let i = cas.lent ? cas.lent-- : 0; i > 0; i--) await new Promise(setImmediate);") + r"""
const boutons = new Set(), tousDe = (id, nom) => $(id).tous().filter((x) => x.nom === nom), fautes = []; process.on('unhandledRejection', (e) => fautes.push(String(e)));
const vu = () => { const p = $('reglages').tous().find((x) => x.id === 'puissance'); if ($('s-boutons').children[0]) boutons.add($('s-boutons').children[0]);
  return { phrase: $('phrase').textContent, eteint: !!$('lancer').disabled, coupe: $('coupe').hidden === false ? $('coupe').textContent : null, boite: $('avertir').open ? tousDe('avertir', 'li').map((x) => x.textContent) : null,
  part: p && { nom: p.children[0].nom === 'legend' ? p.children[0].textContent : null, dites: p.tous().filter((x) => x.nom === 'input').map((x) => x.parent.nom === 'label' && x.type === 'radio' ? x.parent.textContent : null), choix: p.tous().filter((x) => x.nom === 'label').map((x) => [x.children[1].textContent, x.children[2] ? x.children[2].textContent : null, x.children[0].checked]), dits: p.children.filter((x) => x.nom === 'p').map((x) => x.textContent) },
  session: { titre: $('s-titre').textContent, place: $('s-place').textContent, serre: $('s-place').className === 'attention', sujet: $('s-sujet').textContent, seul: $('s-fait').hidden ? null : $('s-fait').textContent, agents: $('s-agents').hidden ? null : $('s-agents').children.map((x) => x.children.map((y) => y.textContent)), boutons: $('s-boutons').textContent }, textes: photo().textes }; };
(async () => { const r = []; await attendre(); $('ouvrir-reglages').onclick(); await attendre(); r.push(vu());
  for (const pas of cas.suite || []) {
    if (pas.etat) { Object.assign(E, pas.etat); E.version++; reveil(); }
    for (let k = 0; k < (pas.gestes || 0); k++) { const s = E.session, a = s.agents[k % s.agents.length]; Object.assign(a, { fait: ['cherche', 'note', 'lit'][k % 3], sur: 'mots ' + k }); Object.assign(s, a); E.version++; reveil(); await attendre(); vu(); }      // un agent après l'autre fait autre chose
    if (pas.lancer) $('lancer').onclick(); if (pas.oui) { const o = tousDe('avertir', 'input')[0]; if (o) { o.checked = true; o.onchange(); } tousDe('avertir', 'button').pop().onclick(); }
    if (pas.sujets) { $('resoudre').onclick(); for (const c of tousDe('sujet-liste', 'input').slice(0, pas.sujets)) { c.checked = true; c.onchange(); } }
    for (const clic of [pas.clic || []].flat()) { const l = tousDe('puissance', 'label').find((x) => x.children[1].textContent === clic); l.children[0].focus(); tousDe('puissance', 'input').forEach((x) => { x.checked = x === l.children[0]; }); l.children[0].onchange(); }
    await attendre(); r.push(Object.assign(vu(), { tenu: $('puissance').contains(document.activeElement) })); }
  console.log(JSON.stringify({ r, demandes, fautes, boutons: boutons.size })); process.exit(0); })();
"""


def etat(tmp_path, mesure=GRAND, reglage=ADAPTATIF, agent=None, carte=None, **plus):
    """L'état complet que donnerait le vrai lanceur sur cette machine-là."""
    L = la.Lanceur(str(tmp_path / 'donnees'))
    L.machine.mesurer, L.choisi = lambda: mesure, agent or EN_LIGNE
    L.regarder_machine(carte)
    E = langue.etat(L)
    E['reglages']['puissance'] = reglage
    if agent:
        E['agent'].update(agent, mode='temps', argent='non', essai={'phase': 'fini', 'sait': True, 'minutes': 2})
    return dict(E, **plus)


def jouer(E, *suite, langue_='fr-FR', **cas):
    x = langue.node(BANC, os.path.join(PAGE, 'lanceur.js'), json.dumps(dict(cas, E=E, navigateur=langue_, suite=suite)))
    for v in x['r']:                                           # rien d'oublié ne se voit, quel que soit le cas
        assert not [t for t in v['textes'] if re.search(r'undefined|null|NaN|\[object|function', t)]
    assert x['fautes'] == []
    return x


def page(*a, **k):
    x = jouer(*a, **k)
    return x['r'], x['demandes']


N = lambda t: int(re.search(r'\d+', t)[0])
DIT = lambda v: N(v['phrase'].split(' · ')[-1])                # le nombre d'agents que montre la phrase de départ


# ================================================================ le choix, dans PARAMÈTRES
@avec_node
def test_chaque_choix_envoie_son_reglage_et_dit_son_nombre_d_agents(tmp_path):
    noms = {'un seul agent': UN, '50 %': PART(0.5), '80 %': PART(0.8), '100 %': PART(1), 'adaptatif': ADAPTATIF}
    r, demandes = page(etat(tmp_path), *[{'clic': n} for n in noms])
    assert [c[:2] for c in r[0]['part']['choix']] == [['un seul agent', '1 agent'], ['50 %', 'jusqu\'à 8 agents'], ['80 %', 'jusqu\'à 12 agents'], ['100 %', 'jusqu\'à 16 agents'], ['adaptatif', 'jusqu\'à 14 agents']]
    assert [x['valeur'] for x in demandes if x.get('cle') == 'puissance'] == list(noms.values()) and all(ressources.juste(v) for v in noms.values())
    assert [[c[0] for c in v['part']['choix'] if c[2]] for v in r] == [['adaptatif'], *([n] for n in noms)] and all(v['tenu'] for v in r[1:])      # le bon est coché, et le clavier y reste
    assert [v['phrase'].split(' · ')[-1] for v in r] == ['jusqu\'à 14 agents', '1 agent', 'jusqu\'à 8 agents', 'jusqu\'à 12 agents', 'jusqu\'à 16 agents', 'jusqu\'à 14 agents']


@avec_node
def test_le_reglage_a_un_nom_pour_qui_ecoute_l_ecran(tmp_path):
    """Un lecteur d'écran dit le nom du groupe, puis celui du choix, et le nombre d'agents est dans ce nom : cocher l'annonce."""
    for langue_, nom, choix in (('fr-FR', 'PART DE L\'ORDINATEUR', ['un seul agent1 agent', '50 %jusqu\'à 8 agents', '80 %jusqu\'à 12 agents', '100 %jusqu\'à 16 agents', 'adaptatifjusqu\'à 14 agents']),
                                ('en-US', 'SHARE OF THIS COMPUTER', ['one agent only1 agent', '50%up to 8 agents', '80%up to 12 agents', '100%up to 16 agents', 'adaptiveup to 14 agents'])):
        p = page(etat(tmp_path), langue_=langue_)[0][0]['part']
        assert (p['nom'], p['dites']) == (nom, choix)


@avec_node
def test_deux_clics_de_suite_le_dernier_est_garde(tmp_path):
    """Les demandes partent l'une après l'autre : ce que l'écran montre est ce que le lanceur garde, même quand on hésite."""
    r, demandes = page(etat(tmp_path), {'clic': ['50 %', '100 %', '80 %']}, lent=5)
    assert [x['valeur'] for x in demandes if x.get('cle') == 'puissance'] == [PART(0.5), PART(1), PART(0.8)]
    assert [c[0] for c in r[1]['part']['choix'] if c[2]] == ['80 %'] and DIT(r[1]) == 12


@avec_node
def test_un_reglage_refuse_ne_reste_pas_coche(tmp_path):
    r, _ = page(etat(tmp_path), {'clic': '80 %'}, refuse=True)
    assert [c[0] for c in r[1]['part']['choix'] if c[2]] == ['adaptatif'] and r[1]['tenu'] and DIT(r[1]) == 14


@avec_node
@pytest.mark.parametrize('mesure', [GRAND, SERRE, dict(GRAND, oisif=0.0), dict(GRAND, libre=0), dict(GRAND, coeurs=1, memoire=2 * GO, libre=GO), dict(GRAND, coeurs=256, memoire=512 * GO, libre=500 * GO)], ids=['grand', 'serré', 'occupé', 'plein', 'petit', 'énorme'])
def test_l_ecran_dit_le_nombre_du_moteur(tmp_path, mesure):
    """Ce que la page annonce est ce que le moteur permettrait à la seconde même ; et jamais zéro : le premier agent part toujours."""
    r, _ = page(etat(tmp_path, mesure))
    voulu = [max(1, ressources.combien(x, mesure, (), EN_LIGNE)[0]) for x in (UN, PART(0.5), PART(0.8), PART(1.0), ADAPTATIF)]
    assert [N(c[1]) for c in r[0]['part']['choix']] == voulu and DIT(r[0]) == voulu[-1]


@avec_node
def test_la_machine_se_dit_en_une_ligne_et_la_carte_ne_sert_pas_en_ligne(tmp_path):
    r, _ = page(etat(tmp_path, SERRE, carte=CARTE))
    assert r[0]['part']['dits'] == ['Adaptatif : un agent de plus ne part que si 10 % restent libres.', '16 cœurs · 32 Go, 8 Go libres · limité par la mémoire', 'Carte graphique : <img src=x onerror=alert(1)>, 10 Go. Elle ne sert pas à un agent en ligne.']
    r, _ = page(etat(tmp_path, SERRE, carte=CARTE), langue_='en-US')
    assert r[0]['part']['choix'][4] == ['adaptive', 'up to 4 agents', True] and r[0]['part']['dits'] == ['Adaptive: one more agent only starts if 10% stays free.', '16 cores · 32 GB, 8 GB free · limited by memory', 'Graphics card: <img src=x onerror=alert(1)>, 10 GB. An online agent does not use it.']


def test_rien_n_est_pose_comme_du_html():
    """Un nom de carte graphique, un nom d'agent, un titre : du texte, jamais une page."""
    for f in ('lanceur.js', 'mots.js', 'pixels.js'):
        assert not re.search(r'innerHTML|outerHTML|insertAdjacentHTML|document\.write|createContextualFragment|DOMParser|setHTML|\beval\b', re.sub(r'(?m)(?:^|\s)//.*$', '', lire(PAGE, f))), f


@avec_node
@pytest.mark.parametrize('agent, phrase', [(LOCAL, 'Avec un modèle local, un seul agent à la fois.'), (COMMANDE, 'Avec ta commande, un seul agent à la fois.')], ids=['local', 'commande'])
def test_un_agent_qui_reste_seul_n_a_pas_de_choix_sans_effet(tmp_path, agent, phrase):
    r, _ = page(etat(tmp_path, reglage=PART(1), agent=agent, carte=CARTE))
    p = r[0]['part']
    assert p['choix'] == [] and p['dits'][0].startswith(phrase) and p['dits'][-1] == 'Carte graphique : <img src=x onerror=alert(1)>, 10 Go.' and r[0]['phrase'].endswith(' · 1 agent') and not r[0]['eteint']


@avec_node
def test_une_commande_qui_peut_tourner_a_plusieurs_a_tous_les_choix(tmp_path):
    """Le mode d'emploi, BRANCHER.md, dit comment l'écrire."""
    r, _ = page(etat(tmp_path, agent=dict(COMMANDE, plusieurs=True, payant=False)))
    assert len(r[0]['part']['choix']) == 5 and r[0]['phrase'].endswith('jusqu\'à 10 agents')      # une commande compte pour deux Go
    assert 'plusieurs' in lire(langue.LANCEUR, 'BRANCHER.md')


@avec_node
def test_une_part_ecrite_a_la_main_se_montre_telle_qu_elle_est(tmp_path):
    """0.29 n'est pas 20 % : elle est à sa place dans la liste, cochée, et ce qu'elle annonce n'est jamais moins que ce que le moteur permet."""
    for part, rang, nom in ((0.3, 1, '30 %'), (0.29, 1, '29 %'), (0.6, 2, '60 %'), (0.295, 1, '29,5 %')):
        for mesure in (GRAND, dict(GRAND, coeurs=32, memoire=64 * GO, libre=60 * GO)):
            r, _ = page(etat(tmp_path, mesure, PART(part)))
            c, moteur = r[0]['part']['choix'], ressources.combien(PART(part), mesure, (), EN_LIGNE)[0]
            assert len(c) == 6 and c[rang][0] == nom and [x[2] for x in c] == [k == rang for k in range(6)] and DIT(r[0]) == N(c[rang][1]) >= moteur
    assert (DIT(r[0]), moteur) == (9, 9)
    E = etat(tmp_path, reglage=PART(0.29))
    E['machine']['choix'].insert(3, dict(PART(0.29), agents=3, limite='reglage'))      # un lanceur qui dit aussi le nombre du réglage gardé : c'est celui-là
    assert DIT(page(E)[0][0]) == 3


# ================================================================ ce que la page annonce est ce qu'elle envoie
def parti(x):
    d = [q for q in x['demandes'] if q['action'] == 'partir']
    assert len(d) == 1 and type(d[0]['agents']) is int and 1 <= d[0]['agents'] <= 20
    return d[0]['agents']


CAS = {'machine lue': (lambda E: E, 14), 'réglage un': (lambda E: E['reglages'].update(puissance=UN), 1), 'part': (lambda E: E['reglages'].update(puissance=PART(0.8)), 12), 'plus de place': (lambda E: [c.update(agents=0) for c in E['machine']['choix']], 1), 'en lecture': (lambda E: E.update(machine={'phase': 'lecture'}), 1),
       'fil de mesure mort': (lambda E: E['machine'].update(phase='refus', code='inconnue', detail='X'), 1), 'illisible': (lambda E: E['machine'].update(phase='inconnu', memoire=None, libre=None), 1), 'nombre absurde': (lambda E: [c.update(agents=10 ** 9) for c in E['machine']['choix']], 20),
       'agent changé, local puis en ligne': (lambda E: E['machine'].update(un_seul='modele_local'), 1), 'lanceur plus ancien': (lambda E: E.pop('machine'), 1)}


@avec_node
@pytest.mark.parametrize('cas', CAS)
def test_le_nombre_montre_au_clic_est_celui_qui_part(tmp_path, cas):
    """Le plafond de la session est le nombre que la personne avait sous les yeux : la page l'envoie, dans tous les cas."""
    E = etat(tmp_path)
    CAS[cas][0](E)
    x = jouer(E, {'lancer': 1}, {'oui': 1})
    n = CAS[cas][1]
    assert (DIT(x['r'][0]), parti(x)) == (n, n) and not x['r'][0]['eteint']
    assert (x['r'][2]['session']['titre'], x['r'][2]['session']['place']) == ('vérification d\'une question', '1 agent sur %d' % n if n > 1 else '')      # accepté, et la session le redit


@avec_node
def test_un_modele_local_choisi_avant_la_mesure_part_seul(tmp_path):
    E = etat(tmp_path)
    E['agent'].update(LOCAL, mode='temps', argent='non', essai={'phase': 'fini', 'sait': True, 'minutes': 2})      # la machine, elle, parle encore de l'agent d'avant
    x = jouer(E, {'lancer': 1}, {'oui': 1})
    assert (DIT(x['r'][0]), parti(x)) == (1, 1) and x['r'][0]['part']['choix'] == []


@avec_node
def test_la_machine_bouge_apres_le_clic_le_nombre_lu_reste(tmp_path):
    """Occupée au moment du regard, puis libre pendant que la boîte est ouverte : c'est le nombre lu qui part, et la boîte le dit."""
    E, libre = etat(tmp_path, dict(GRAND, oisif=0.3)), etat(tmp_path)['machine']
    x = jouer(E, {'lancer': 1}, {'etat': {'machine': libre}}, {'oui': 1})
    assert DIT(x['r'][0]) == 3 and parti(x) == 3 and [t for t in x['r'][2]['boite'] if 'agents' in t] == ['Jusqu\'à 3 agents travaillent ensemble : ce que tu donnes part plus vite.']


@avec_node
def test_jamais_plus_d_agents_que_de_sujets_choisis(tmp_path):
    for k in (1, 2):
        x = jouer(etat(tmp_path), {'sujets': k}, {'lancer': 1}, {'oui': 1})
        assert (DIT(x['r'][1]), parti(x)) == (k, k) and x['r'][1]['phrase'].startswith('Résoudre · %d sujet' % k)


@avec_node
def test_l_accord_dit_combien_d_agents_et_que_chacun_finit_sa_reponse(tmp_path):
    def boite(E, **k):
        return page(E, {'lancer': 1}, **k)[0][1]['boite']
    fr, en = boite(etat(tmp_path)), boite(etat(tmp_path), langue_='en-US')
    assert 'Jusqu\'à 14 agents travaillent ensemble : ce que tu donnes part plus vite.' in fr and 'La réponse en cours de chaque agent se termine : un léger dépassement est possible.' in fr
    assert 'Up to 14 agents work together: what you give goes faster.' in en and 'The answer each agent is working on is allowed to finish: it may go slightly over.' in en
    assert 'Un seul agent travaille.' in boite(etat(tmp_path, reglage=UN)) and 'Un seul agent travaille.' in boite(etat(tmp_path, agent=LOCAL))
    assert 'Jusqu\'à 10 agents travaillent ensemble.' in boite(etat(tmp_path, agent=dict(COMMANDE, plusieurs=True, payant=False)))      # du temps d'horloge : le don ne part pas plus vite


# ================================================================ la page tient, quoi que dise le lanceur
@avec_node
def test_la_page_tient_quand_la_machine_ne_se_lit_pas(tmp_path):
    """En lecture, illisible, ou un fil de mesure mort : on peut toujours lancer, un seul agent est annoncé, et la suite revient dès que la machine se lit."""
    bon, inconnu = etat(tmp_path), etat(tmp_path, None)
    assert inconnu['machine']['phase'] == 'inconnu'
    r, demandes = page(dict(bon, machine={'phase': 'lecture'}), {'etat': {'machine': inconnu['machine']}}, {'etat': {'machine': {'phase': 'refus', 'code': 'inconnue', 'detail': 'X'}}}, {'clic': 'un seul agent'}, {'etat': {'machine': bon['machine']}}, {'clic': '80 %'})
    lecture, illisible, mort, un, lu, choisi = r
    assert not any(v['eteint'] for v in r) and [x['valeur'] for x in demandes if x.get('cle') == 'puissance'] == [UN, PART(0.8)] and [DIT(v) for v in r] == [1, 1, 1, 1, 1, 12]
    assert [c[1] for c in lecture['part']['choix']] == ['1 agent'] + 4 * [None] and lecture['part']['dits'][-1] == 'Je regarde cet ordinateur…'      # pas encore lu : aucun nombre inventé
    assert illisible['part']['choix'] == [] and illisible['part']['dits'][0] == 'Cet ordinateur ne se mesure pas : un seul agent à la fois.'
    assert mort['part']['dits'][-1] == 'Cet ordinateur ne se laisse pas lire pour l\'instant.' and lu['part']['choix'][3][1] == 'jusqu\'à 16 agents'


def ancien(E, *quoi):
    """Un lanceur d'avant, qui lit la page neuve sur le disque : il ne dit pas tout."""
    if 'choix' in quoi:
        del E['machine']['choix']
    if 'machine' in quoi:
        del E['machine']
    if 'puissance' in quoi:
        del E['reglages']['puissance']
    return E


@avec_node
@pytest.mark.parametrize('quoi', [('choix',), ('machine',), ('puissance',), ('machine', 'puissance')], ids='+'.join)
def test_une_page_neuve_devant_un_lanceur_d_avant_ne_se_fige_pas(tmp_path, quoi):
    session = {'session': dict(SESSION, metier='controle', titre='X', fait='page', sur='x.org')}
    r, _ = page(ancien(etat(tmp_path), *quoi), {'etat': {'don': {'sessions': 0, 'jetons': 0, 'calage': {}, 'couts': {}}}}, {'etat': session})
    assert [v['phrase'] for v in r[:2]] == 2 * ['Chercher · 5 % de ta semaine · 1 agent'] and not r[0]['eteint']
    assert (r[0]['part'] is None if 'machine' in quoi else len(r[0]['part']['choix']) == 5) if 'part' in r[0] else 'machine' in quoi
    s = r[2]['session']
    assert (s['titre'], s['place'], s['agents'], s['seul'], s['boutons']) == ('vérification d\'une question', '', None, 'lit une page : x.org', 'ARRÊTER')


@avec_node
def test_apres_une_mise_a_jour_le_vieux_lanceur_montre_son_bandeau(tmp_path):
    """La page neuve ne casse pas avant d'avoir dit : ferme cette fenêtre, puis rouvre-le."""
    r, _ = page(ancien(etat(tmp_path), 'machine', 'puissance'), {'etat': {'maj': {'phase': 'faite', 'outils': True, 'phrases': [], 'a_toi': []}}})
    assert r[1]['coupe'] == 'Mis à jour. Les outils ont changé : le lanceur s\'est fermé. Ferme cette fenêtre, puis rouvre-le.'


# ================================================================ pendant la session
SESSION = {'phase': 'travaille', 'genre': 'part', 'valeur': 5, 'avance': 0.3, 'numero': 1}


def equipe(n):
    return [{'numero': k, 'metier': ('controle', 'relecture')[k % 2], 'titre': 'T%d' % k, 'fait': 'page', 'sur': 'x.org'} for k in range(n)]


def session(n, permis, limite, annonce=6, **k):
    return {'etat': {'session': dict(SESSION, **dict(equipe(max(n, 1))[-1], agents=equipe(n), permis=permis, limite=limite, annonce=annonce, **k))}}


@avec_node
def test_la_session_dit_combien_travaillent_sur_combien_et_ce_qui_limite(tmp_path):
    """À plusieurs : une ligne par agent. « x agents sur N » : N est ce qui était annoncé au clic."""
    suite = {('4 agents au travail', '4 agents sur 6 · limité par la mémoire', False): session(4, 4, 'memoire'), ('6 agents au travail', '6 agents sur 6 · c\'est ce qui était annoncé au départ', False): session(6, 6, 'annonce'),
             ('4 agents au travail', '4 agents sur 6', False): session(4, 6, 'annonce'), ('4 agents au travail', '4 agents sur 6 · 2 au plus pour l\'instant · limité par la mémoire', True): session(4, 2, 'memoire'),
             ('3 agents au travail', '3 agents sur 6 · le suivant attend · limité par la mémoire', True): session(3, 0, 'memoire'), ('vérification d\'une question', '1 agent sur 6 · le suivant attend · limité par le processeur', True): session(1, 0, 'coeurs'),
             ('vérification d\'une question', '1 agent sur 6 · aucune autre tâche libre', False): session(1, 1, 'taches'), ('2 agents au travail', '2 agents sur 6', False): session(2, 2, 'inventée'), ('20 agents au travail', '20 agents sur 20 · le lanceur n\'en ouvre jamais plus', False): session(20, 20, 'plafond', 20),
             ('3 agents au travail', '', False): session(3, None, None), ('arrêt en cours', '', False): session(2, 2, 'memoire', phase='arrete'), ('fini', '', False): {'etat': {'session': {'phase': 'finie', 'raison': 'don', 'genre': 'part', 'points': 5, 'secondes': 60, 'deposes': []}}}}
    r, _ = page(etat(tmp_path), *suite.values())
    assert [(x['session']['titre'], x['session']['place'], x['session']['serre'] and bool(x['session']['place'])) for x in r[1:]] == list(suite)
    a, seul = r[1]['session'], r[6]['session']
    assert a['agents'] == [['contrôle', 'T0', 'lit une page'], ['relecture', 'T1', 'lit une page'], ['contrôle', 'T2', 'lit une page'], ['relecture', 'T3', 'lit une page']] and a['sujet'] == '' and a['seul'] is None
    assert seul['agents'] is None and seul['sujet'] == 'T0' and seul['seul'] == 'lit une page : x.org' and r[-1]['session']['agents'] is None
    assert [c[1] for c in r[1]['part']['choix']] == [None] * 5      # pendant une session, la place libre ne compte plus celle des agents au travail : la liste ne dit pas un nombre faux
    en = page(etat(tmp_path), session(6, 6, 'annonce'), session(4, 2, 'memoire'), langue_='en-US')[0]
    assert [x['session']['place'] for x in en[1:]] == ['6 agents out of 6 · as announced when you started', '4 agents out of 6 · at most 2 for now · limited by memory']


@avec_node
def test_page_rechargee_pendant_l_attente_elle_dit_qu_elle_attend(tmp_path):
    """Personne au travail et pas de place : l'état garde le métier et le geste du dernier agent, et la page ne les montre pas comme s'il travaillait encore. De la place, mais rien de choisi encore : « préparation »."""
    r, _ = page(dict(etat(tmp_path), **session(0, 0, 'memoire', phase='prepare')['etat']), session(0, 0, 'coeurs'), session(0, 6, 'annonce', phase='prepare'), session(0, 0, 'memoire', None))
    s = [(x['session']['titre'], x['session']['place'], x['session']['sujet'], x['session']['seul'], x['session']['agents']) for x in r]
    assert s == [('en attente', '0 agent sur 6 · limité par la mémoire', '', None, None), ('en attente', '0 agent sur 6 · limité par le processeur', '', None, None), ('préparation', '', '', None, None), ('en attente', 'limité par la mémoire', '', None, None)]


@avec_node
def test_a_un_seul_agent_la_session_ne_dit_rien_de_plus(tmp_path):
    for E in (etat(tmp_path, reglage=UN), etat(tmp_path, agent=LOCAL)):
        s = page(E, session(1, 1, 'reglage', 1))[0][1]['session']
        assert (s['titre'], s['place'], s['agents'], s['seul']) == ('vérification d\'une question', '', None, 'lit une page : x.org')


@avec_node
def test_arreter_reste_le_meme_bouton_pendant_que_les_agents_travaillent(tmp_path):
    """Un bouton refait entre l'appui et le lâcher perd le clic : quatorze agents, quarante-deux gestes, un seul bouton. Il change quand il le doit : l'arrêt demandé, puis la fin."""
    fin = {'etat': {'session': {'phase': 'finie', 'raison': 'don', 'genre': 'part', 'points': 5, 'secondes': 60, 'deposes': []}}}
    x = jouer(etat(tmp_path), session(14, 14, 'annonce', 14), {'gestes': 42})
    assert x['boutons'] == 1 and x['r'][-1]['session']['boutons'] == 'ARRÊTER' and x['r'][-1]['session']['agents'][13][2] == 'lit'
    x = jouer(etat(tmp_path), session(14, 14, 'annonce', 14), fin)
    assert x['boutons'] == 2 and 'ARRÊTER' not in x['r'][-1]['session']['boutons']

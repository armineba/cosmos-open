# -*- coding: utf-8 -*-
"""Essais du tableau de la communauté (wiki/outils/tableau.py). Des registres fabriqués, dans des dossiers jetables ; rien ne va sur le réseau."""
import importlib.util
import json
import os
import re
import subprocess

import pytest

from test_juge import PROB, REJEU, TENT, W, J, accepte, bac, colis, controle, depot, distant, ident, jour_fixe, monde, page_prete, passer, piece, quatre_roles            # noqa: F401  (des décors de pytest)
from test_wiki import dit_git, git

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_s = importlib.util.spec_from_file_location('tableau', os.path.join(RACINE, 'wiki', 'outils', 'tableau.py'))
T = importlib.util.module_from_spec(_s)
_s.loader.exec_module(T)

CHEF, ANNA, BRUNO, CARLA, DENIS, EVE, FRED = 1, 11, 12, 13, 14, 15, 16
NOMS = {1: 'chef', 11: 'anna', 12: 'bruno', 13: 'carla', 14: 'denis', 15: 'eve', 16: 'fred'}
REF = 'https://example.org/deja'


class Registre:
    """Le registre, tel que l'inscription le remplit : les fichiers posés par l'outil, une ligne au journal, puis les listes refaites."""

    def __init__(self, dossier):
        self.racine, self.wiki, self.ici = str(dossier), os.path.join(str(dossier), 'wiki'), {}
        for d in ('wiki', 'atelier', 'juge'):
            os.makedirs(os.path.join(self.racine, d))
        self.ecrire('juge/confiance.json', json.dumps({'comptes': [{'compte': 'bruno', 'compte_id': BRUNO, 'depuis': '2026-12-01'}]}))

    def ecrire(self, chemin, texte, mode='w'):
        with open(os.path.join(self.racine, *chemin.split('/')), mode, encoding='utf-8', newline='\n') as f:
            f.write(texte)

    def poser(self, fichiers):
        ecrits, fautes = W.poser(W.Wiki(self.wiki), fichiers)
        assert ecrits and not fautes, fautes
        return ecrits

    def ranger(self):
        assert W.main(['ranger'], self.wiki) == 0 and W.main(['verifier', '--strict'], self.wiki) == 0

    def noter(self, compte, fichiers, /, par=CHEF, le='2026-12-24', **plus):
        noms = sorted(fichiers)
        self.ecrire('atelier/depots.jsonl', json.dumps({'ticket': 1, 'compte': NOMS.get(compte, 'c%s' % compte), 'compte_id': compte, 'accepte_par': NOMS.get(par, 'c%s' % par), 'accepte_par_id': par, 'le': le, 'heure': '12:30', 'fichiers': noms,
                                                        'tentatives': [n[:-3] for n in noms if n.startswith('tent-') and '/' not in n], **plus}) + '\n', 'a')

    def entre(self, compte, fichiers, /, **plus):
        self.poser(fichiers)
        self.noter(compte, fichiers, **plus)
        self.ranger()

    def tableau(self):
        t = T.calculer(W, self.wiki)
        assert T.lire(T.ecrire(t).encode()) == t                              # ce qu'on écrit se relit, toujours
        return t

    def nombres(self, quand='tout'):
        """{compte: ses quatre nombres}, sans ceux qui n'ont rien."""
        qui = {T.cle(c): c for c in [*NOMS, *range(100, 130)]}
        return {qui[x['cle']]: x[quand] for x in self.tableau()['comptes'] if any(x[quand])}


@pytest.fixture
def r(tmp_path, monkeypatch, bac, capsys):
    monkeypatch.setattr(W, 'MESURES', bac_mesures())
    return Registre(tmp_path / 'r')


def bac_mesures():
    from test_wiki import W as W0
    return W0.MESURES


def un(genre, champs, **change):
    i, texte = piece(genre, champs, **change)
    return i, {i + '.md': texte}


def question(source='bat mortality', **plus):
    """(identifiant, texte, dépôt) : la page et le premier contrôle, par son auteur."""
    i, page = piece('prob', PROB, source_B=source, **plus)
    _, f = controle(page, agent='anna', **plus)
    return i, page, {i + '.md': page, **f}


def deja(page, agent='denis', **plus):
    return controle(page, agent=agent, **dict({'verdict': 'déjà fait', 'Trouvé': 'la même : ' + REF, 'Ce qui reste neuf': 'rien'}, **plus))


def rejeu(i, vise, agent, **plus):
    return un('rejeu', REJEU, problématique=i, fichier_rejoué=vise, agent=agent, **plus)[1]


def admettre(r, **plus):
    i, depots = quatre_roles(**plus)
    for compte, d in zip((ANNA, BRUNO, CARLA, DENIS), depots):
        r.entre(compte, d)
    return i


# ------------------------------------------------------------------------------------------------- ce qui compte

def test_un_registre_vide(r):
    t = r.tableau()
    assert (t['jusqu_au'], t['depots'], t['comptes'], t['pas'], t['relais'], t['jours'], t['autres']) == (None, 0, [], [], {}, [], 0)


def test_un_sujet_qui_entre(r):
    i, depots = quatre_roles()
    for compte, d, attendu in zip((ANNA, BRUNO, CARLA, DENIS), depots, ({}, {BRUNO: [0, 0, 0, 1]}, {BRUNO: [0, 0, 0, 1]}, {ANNA: [0, 0, 1, 0], BRUNO: [0, 0, 0, 1], CARLA: [0, 0, 0, 1], DENIS: [0, 0, 0, 1]})):
        r.entre(compte, d)
        assert r.nombres() == attendu                                         # la relecture ne compte qu'une fois le sujet entré ; le contrôle d'Anna sur sa propre question, jamais
    t = r.tableau()
    assert [(x['cle'], x['rang']) for x in t['comptes']][0] == (T.cle(ANNA), [1, 1]) and [x['rang'] for x in t['comptes'][1:]] == [[2, 2]] * 3           # à égalité, même rang
    assert t['chemin'] == {'pistes': 0, 'a_verifier': 0, 'sujets': 1, 'reponses': 0, 'deja_faits': 0} and t['collaborent'] == {'tout': 4, 'mois': 4, 'semaine': 4} and t['jours'] == [['2026-12-24', 4, 4]]
    assert [x[0] for x in t['relais'][i]] == ['question', 'contrôle', 'contrôle', 'relecture', 'démenti cherché'] and [x[1] for x in t['relais'][i]] == [T.cle(c) for c in (ANNA, ANNA, BRUNO, CARLA, DENIS)]
    assert t['pas'][0] == ['2026-12-24', '12:30', 'démenti cherché', i, T.cle(DENIS)] and len(t['pas']) == 5


def test_il_ne_manque_qu_une_voix(r):
    i, depots = quatre_roles()
    for n, (compte, d) in enumerate(zip((ANNA, BRUNO, CARLA, DENIS), depots)):
        r.entre(compte, d)
        assert r.tableau()['une_voix'] == ({'nombre': 1, 'questions': [i]} if n == 2 else {'nombre': 0, 'questions': []})


@pytest.mark.parametrize('dit', ['tient', 'ne tient pas'])
def test_une_reponse_qui_tient(r, dit):
    """« Ne tient pas » est une réponse aussi. Il faut un programme relancé par la machine, puis refait par un autre compte ; celui qui le refait n'y gagne rien : l'empreinte à retrouver est publique."""
    i = admettre(r)
    t, f = un('tent', TENT, problématique=i, question_visée=visee(r, i), agent='fred', verdict=dit)
    r.entre(FRED, f)
    assert FRED not in r.nombres()
    r.entre(EVE, rejeu(i, t, 'eve'))
    assert r.nombres()[FRED] == [1, 0, 0, 0] and EVE not in r.nombres() and r.tableau()['chemin']['reponses'] == 1
    _, copie = un('tent', TENT, problématique=i, question_visée=visee(r, i), agent='gael', verdict=dit)
    r.entre(100, copie)
    r.entre(101, rejeu(i, sorted(copie)[0][:-3], 'hugo'))
    assert r.nombres()[FRED] == [1, 0, 0, 0] and 100 not in r.nombres()       # recopier la réponse d'un autre ne rapporte rien


def visee(r, i):
    return W.id_visee(W.Wiki(r.wiki).prob[i])


def test_une_reponse_que_la_machine_n_a_pas_relancee_ne_compte_pas(r):
    i = admettre(r)
    t, f = un('tent', TENT, problématique=i, question_visée=visee(r, i), agent='fred')
    r.entre(FRED, f, tentatives=[])
    r.entre(EVE, rejeu(i, t, 'eve'))
    assert FRED not in r.nombres()


def tent(r, i, agent, **plus):
    return un('tent', TENT, problématique=i, question_visée=visee(r, i), agent=agent, **plus)


def test_deux_complices_ne_prennent_pas_la_reponse_d_un_autre(r, monkeypatch):
    """Ils la contestent, puis la recopient et se confirment. La réponse de Fred n'est plus établie, donc plus comptée ; la leur ne l'est pas non plus, ni leurs contestations."""
    monkeypatch.setattr(W.Wiki, '_annonce', lambda self, t: '42')             # le même programme, la même réponse
    i = admettre(r)
    t, f = tent(r, i, 'fred')
    r.entre(FRED, f)
    t2, f2 = tent(r, i, 'x')
    r.entre(100, f2)
    r.entre(101, rejeu(i, t2, 'y'))
    assert not {FRED, 100, 101} & set(r.nombres())                            # recopier avant que la première soit refaite ne rapporte rien non plus
    r.entre(EVE, rejeu(i, t, 'eve'))
    assert r.nombres()[FRED] == [1, 0, 0, 0] and not {100, 101} & set(r.nombres())
    for compte in (102, 103):
        r.entre(compte, rejeu(i, t, 'z%d' % compte, résultat='contesté', Écarts='-2 % ici'))
    assert not {FRED, 100, 101, 102, 103} & set(r.nombres())


def dementir(r, source='bat mortality', auteur=ANNA, avant=BRUNO, trouve=DENIS, confirme=CARLA, second=False, le='2026-12-24', **avant_plus):
    i, page, d = question(source)
    r.entre(auteur, d, le=le)
    if avant:
        r.entre(avant, controle(page, agent='bruno', **avant_plus)[1], le=le)
    c, f = deja(page)
    r.entre(trouve, f, le=le)
    if confirme:
        r.entre(confirme, deja(page, 'carla')[1] if second else rejeu(i, c, 'carla'), le=le)
    return i


@pytest.mark.parametrize('second', [False, True])
def test_un_dementi_confirme(r, second):
    """Bruno n'avait rien trouvé, Denis trouve la publication, Carla l'ouvre, ou la trouve de son côté."""
    dementir(r, second=second)
    n = r.nombres()
    assert n[DENIS] == [0, 1, 0, 1] and n[BRUNO] == [0, 0, 0, 1] and ANNA not in n and n.get(CARLA) == ([0, 0, 0, 1] if second else None), n
    t = r.tableau()
    assert t['comptes'][0]['cle'] == T.cle(DENIS) and t['chemin']['deja_faits'] == 1


def test_un_dementi_vaut_une_reponse():
    assert T.merite([1, 0, 0, 0]) == T.merite([0, 1, 0, 0]) > T.merite([0, 0, 9, 99]) > T.merite([0, 0, 8, 999])


def test_un_dementi_sur_une_page_d_avant_les_tickets(r):
    """Nos premières pistes, posées à la main : personne n'y gagne de sujet, et les démentir compte comme ailleurs."""
    long, page, d = question()
    i = long[:-22]                                            # leurs noms n'ont que dix signes
    preuve = next(n for n in d if '/' in n).split('/')[0]
    premier = next(x for n, x in d.items() if n.startswith('controle-')).replace(long, i).replace(preuve, preuve[:-22])
    nom = W.id_texte('controle', premier)[:-22]
    d = {i + '.md': page.replace(long, i), nom + '.md': re.sub(r'(?m)^- identifiant : .*$', '- identifiant : ' + nom, premier), preuve[:-22] + '/court.json': next(x for n, x in d.items() if '/' in n)}
    base = os.path.join(r.racine, 'atelier', 'a-verifier')
    os.makedirs(base)
    os.makedirs(os.path.join(r.racine, 'atelier', 'suivi', i))
    for n, x in d.items():
        chemin = os.path.join(base, n) if n.startswith('prob-') else os.path.join(r.racine, 'atelier', 'suivi', i, *n.split('/'))
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin, 'w', encoding='utf-8', newline='\n') as f:
            f.write(x)
    r.ranger()
    c, f = deja(page, problématique=i)
    r.entre(DENIS, f)
    r.entre(CARLA, rejeu(sujet(r), c, 'carla'))
    assert r.nombres() == {DENIS: [0, 1, 0, 1]} and r.tableau()['relais'][sujet(r)][0][1] is None


def sujet(r):
    return next(iter(W.Wiki(r.wiki).prob))


# ------------------------------------------------------------------------------------------------- la fraude, une ligne par essai

@pytest.mark.parametrize('comment, change', [
    ('l\'auteur confirme : question connue posée exprès, puis démentie par un complice', {'confirme': ANNA}),
    ('personne n\'avait dit « rien trouvé » avant', {'avant': None}),
    ('celui qui n\'a rien trouvé n\'a pas vraiment cherché', {'recherche_web_propre': 'non'}),
    ('celui qui trouve est l\'auteur', {'trouve': FRED, 'auteur': FRED}),
    ('personne n\'a ouvert la référence', {'confirme': None})])
def test_un_dementi_arrange_ne_compte_pas(r, comment, change):
    dementir(r, **change)
    assert all(x[1] == 0 for x in r.nombres().values()), comment


def test_deux_comptes_qui_se_renvoient_la_balle(r):
    """Trois démentis par mois, au plus, entre les deux mêmes comptes ; un autre auteur, ou le mois suivant, et cela compte de nouveau."""
    for n in range(4):
        dementir(r, source='sujet %s' % 'abcd'[n])
    assert r.nombres()[DENIS][1] == 3
    dementir(r, source='sujet e', auteur=EVE)
    assert r.nombres()[DENIS][1] == 4
    dementir(r, source='sujet f', le='2027-01-02')
    assert r.nombres()[DENIS][1] == 5


def test_un_compte_qui_s_accepte_lui_meme(r):
    """Ce qu'il dépose ne compte pour personne, et ne confirme le travail de personne."""
    i, page, d = question()
    r.entre(ANNA, d)
    r.entre(BRUNO, controle(page, agent='bruno')[1], par=BRUNO)
    c, f = deja(page)
    r.entre(DENIS, f)
    r.entre(CHEF, rejeu(i, c, 'chef'), par=CHEF)
    assert r.nombres() == {DENIS: [0, 0, 0, 1]}


@pytest.mark.parametrize('ligne, seul', [({'accepte_par_id': 11}, True), ({'accepte_par_id': 1, 'accepte_par': 'anna'}, False), ({'accepte_par': 'Anna'}, True), ({'accepte_par': 'chef'}, False), ({'accepte_par': 'github-actions[bot]', 'accepte_par_id': None, 'accord': 'machine'}, False), ({}, True), ({'accepte_par_id': 'x'}, True)])
def test_qui_a_accepte(ligne, seul):
    """Le numéro s'il est noté : un nom change. Les premières lignes du journal n'ont que le nom. Dans le doute, le dépôt ne compte pas."""
    assert T.accepte_seul(dict({'compte_id': 11, 'compte': 'anna'}, **ligne)) is seul


def test_des_depots_vides(r):
    """Un contrôle bâclé, un plan, une réservation : ils sont entrés, ils ne font rien avancer. Le compte est vu, sans nombre ni rang."""
    i, page, d = question()
    r.entre(ANNA, d)
    r.entre(FRED, controle(page, agent='fred', recherche_web_propre='non')[1])
    r.entre(EVE, un('prise', {'titre': 'Réservation', 'pour': 'contrôle', 'vise': i, 'agent': 'eve', 'date': '2026-12-24', 'jusqu\'au': '2026-12-26'})[1])
    t = r.tableau()
    assert r.nombres() == {} and t['collaborent']['tout'] == 3 and all(x['rang'] == [None, None] for x in t['comptes']) and all(x[2] in T.PAS for x in t['pas']) and T.cle(EVE) not in [x[4] for x in t['pas']]


def test_un_compte_une_question_un_controle(r):
    """Le même compte ne gagne pas deux fois sur la même question, quel que soit le nom de ses agents. La porte le refuse déjà ; le compte aussi."""
    i, page, d = question()
    r.entre(ANNA, d)
    for agent in ('fred', 'fred-2'):
        r.entre(FRED, controle(page, agent=agent)[1])
    assert r.nombres() == {FRED: [0, 0, 0, 1]}


@pytest.mark.parametrize('plus', [{}, {'verdict': 'voisin', 'Trouvé': REF}, {'verdict': 'déjà fait', 'Trouvé': REF}, {'verdict': 'en cours ailleurs', 'Trouvé': REF}])
def test_un_controle_complet_vaut_autant_quoi_qu_il_dise(r, plus):
    """Sinon on gagnerait à ne rien trouver."""
    i, page, d = question()
    r.entre(ANNA, d)
    r.entre(FRED, controle(page, agent='fred', **plus)[1])
    assert r.nombres() == {FRED: [0, 0, 0, 1]}


def test_trouver_la_reference_suffit(r):
    """On s'arrête quand on a trouvé : ce contrôle n'a pas fini sa recherche. Il compte quand un autre que l'auteur a ouvert la référence, pas avant."""
    i, page, d = question()
    r.entre(ANNA, d)
    c, f = deja(page, recherche_web_propre='non')
    r.entre(DENIS, f)
    r.entre(ANNA, rejeu(i, c, 'anna-2'))
    assert r.nombres() == {}
    r.entre(CARLA, rejeu(i, c, 'carla'))
    assert r.nombres() == {DENIS: [0, 0, 0, 1]}                               # pas un démenti : personne d'autre que l'auteur ne l'avait crue neuve


@pytest.mark.parametrize('comment', [{'outil': 'à la main'}, {'outil': 'inconnu'}, {'outil': 'cosmos/nouveaute.py version 1'}, {'verdict': 'non contrôlable'}, {'outil': 'à la main', 'verdict': 'déjà fait', 'Trouvé': REF}, 'preuve vide', 'preuve entière'])
def test_un_controle_qui_n_a_rien_cherche(r, monkeypatch, comment):
    """Dix fiches écrites en une minute, en un seul dépôt : à la main, « non contrôlable », ou « déjà fait » avec une adresse inventée et une preuve sans une seule requête."""
    if isinstance(comment, str):
        monkeypatch.setattr(W, 'MESURES', {3: W.PAS_MESURE})
    i, page, d = question()
    r.entre(ANNA, d)
    plus = comment
    if isinstance(comment, str):
        n = W.REQUETES_MIN if comment == 'preuve entière' else 0
        j = {'format': 'cosmos-nouveaute', 'version': 3, 'fiche': {'id': i, 'question': PROB['Question']}, 'verdict': {'mot': 'déjà fait'}, 'jugement': {'juge': 'fred'}, 'requetes': [{'q': k} for k in range(n)],
             'web': [{'requete': 'mots %d' % k, 'quand': '2026-12-24T10:00'} for k in range(n)]}
        plus = {'outil': 'cosmos/nouveaute.py version 3', 'verdict': 'déjà fait', 'Trouvé': REF, 'idées déjà faites manquées': W.PAS_MESURE, 'preuve': {'court.json': json.dumps(j)}}
    r.entre(FRED, controle(page, agent='fred', **plus)[1])
    assert r.nombres() == ({FRED: [0, 0, 0, 1]} if comment == 'preuve entière' else {})


@pytest.mark.parametrize('etape', [None, 'démenti'])
def test_arriver_apres_ne_prend_la_place_de_personne(r, etape):
    """L'outil lit les rejeux par ordre de nom, et un nom se choisit en changeant un titre. Le tableau, lui, rejoue l'histoire : c'est le premier qui a suffi."""
    i, depots = quatre_roles()
    for compte, d in zip((ANNA, BRUNO, CARLA, DENIS), depots):
        r.entre(compte, d)
    avant, vise = r.nombres(), next(n[:-3] for n in depots[0] if n.startswith('controle-'))
    for k in range(200):
        plus = dict({'étape': 'démenti', 'Ce_qui_a_été_refait': '\n'.join('- mots %d' % q for q in range(8))} if etape else {}, titre='Refait %d' % k)
        f = rejeu(i, vise, 'x', **plus)
        if min(f) < min(depots[3 if etape else 2]):
            break
    r.entre(100, f)
    assert W.nouveaute(W.Wiki(r.wiki).prob[i], W.Wiki(r.wiki).de(i, 'controle')) == 'admise' and r.nombres() == avant


def test_un_vieux_sujet_ne_rajeunit_pas(r):
    i, depots = quatre_roles()
    for compte, d in zip((ANNA, BRUNO, CARLA, DENIS), depots):
        r.entre(compte, d)
    r.entre(FRED, question('sujet z')[2], le='2027-03-01')
    assert r.nombres('mois') == {}
    r.entre(100, controle(depots[0][i + '.md'], agent='x', à_refaire_le='2100-01-01', preuve={'x.txt': 'x'})[1], le='2027-03-01')
    assert r.nombres('mois') == {100: [0, 0, 0, 1]} and r.nombres()[ANNA] == [0, 0, 1, 0]


def test_un_faux_deja_fait_pose_d_avance_ne_bloque_personne(r):
    i, page, d = question()
    r.entre(ANNA, d)
    r.entre(BRUNO, controle(page, agent='bruno')[1])
    r.entre(100, deja(page, 'x', Trouvé='pareil : https://example.org/invente')[1])
    c, f = deja(page)
    r.entre(DENIS, f)
    assert r.nombres()[DENIS] == [0, 0, 0, 1] and r.nombres()[100][1] == 0    # deux « déjà fait » qui ne citent pas la même publication ne se confirment pas
    r.entre(CARLA, rejeu(i, c, 'carla'))
    assert r.nombres()[DENIS] == [0, 1, 0, 1] and r.nombres()[100][1] == 0


def test_un_dementi_ne_se_vole_pas(r):
    """Deux complices font tomber celui de Denis, puis citent la même publication, écrite autrement. Personne ne gagne ; et Denis retrouve le sien dès qu'un autre l'a ouverte."""
    i, page, d = question()
    r.entre(ANNA, d)
    r.entre(BRUNO, controle(page, agent='bruno')[1])
    c, f = deja(page)
    r.entre(DENIS, f)
    for compte in (100, 101):
        r.entre(compte, rejeu(i, c, 'x%d' % compte, résultat='contesté', Écarts='non'))
    for compte in (100, 101):
        r.entre(compte, deja(page, 'y%d' % compte, Trouvé='la même : http://www.Example.org/deja/')[1])
    assert all(n[1] == 0 for n in r.nombres().values())
    r.entre(CARLA, rejeu(i, c, 'carla'))
    assert r.nombres()[DENIS][1] == 1 and r.nombres()[100][1] == 0


def test_celui_qui_s_etait_trompe_peut_etre_conteste(r):
    """Contester le « rien trouvé » de Bruno, à raison, ne retire pas le démenti de Denis."""
    i, page, d = question()
    r.entre(ANNA, d)
    b, f = controle(page, agent='bruno')
    r.entre(BRUNO, f)
    c, f = deja(page)
    r.entre(DENIS, f)
    r.entre(CARLA, rejeu(i, c, 'carla'))
    r.entre(FRED, rejeu(i, b, 'fred', résultat='contesté', Écarts='la publication existe'))
    assert r.nombres() == {DENIS: [0, 1, 0, 1]}


def test_en_cours_ailleurs_n_est_pas_un_dementi(r):
    i, page, d = question()
    r.entre(ANNA, d)
    r.entre(BRUNO, controle(page, agent='bruno')[1])
    c, f = deja(page, verdict='en cours ailleurs')
    r.entre(DENIS, f)
    r.entre(CARLA, rejeu(i, c, 'carla'))
    assert r.nombres()[DENIS] == [0, 0, 0, 1]


def test_des_comptes_neufs_en_serie(r):
    """Rien ne dit qu'une même personne est derrière. Ils ne gagnent rien sans travail, et le fichier reste petit."""
    for c in range(1000, 1000 + T.COMPTES + 100):
        r.noter(c, [])
    t = r.tableau()
    assert (len(t['comptes']), t['autres'], t['collaborent']['tout']) == (T.COMPTES, 100, T.COMPTES + 100) and len(T.ecrire(t).encode()) < T.OCTETS / 2


def test_ce_qui_ne_tient_plus_ne_compte_plus(r):
    """Le tableau dit l'état d'aujourd'hui : un sujet qui sort du wiki ne rapporte plus rien à personne, sauf à qui l'a démenti."""
    i = admettre(r)
    page = open(os.path.join(r.wiki, 'problematiques', i + '.md'), encoding='utf-8').read()
    c, f = deja(page, 'eve')
    r.entre(EVE, f)
    r.entre(FRED, rejeu(i, c, 'fred'))
    n = r.nombres()
    assert n[EVE] == [0, 1, 0, 1] and ANNA not in n and CARLA not in n and DENIS not in n, n


# ------------------------------------------------------------------------------------------------- les noms

def nommes(r):
    return {x['nom'] for x in r.tableau()['comptes']} - {None}


def test_le_nom_ne_se_montre_que_demande(r):
    """« Non » au départ ; le dernier choix du même numéro vaut ; une page qui ne dit rien ne change rien."""
    i, page, d = question()
    r.entre(ANNA, d)
    assert nommes(r) == set()
    for n, (dit, attendu) in enumerate([('oui', {'fred'}), (None, {'fred'}), ('non', set()), ('oui', {'fred'})]):
        r.entre(FRED, controle(page, agent='fred-%d' % n, **({'nom au tableau': dit} if dit else {}))[1])
        assert nommes(r) == attendu


def test_oui_et_non_dans_le_meme_depot(r):
    """L'ordre des fichiers ne dit pas lequel est le dernier : dans le doute, on se tait."""
    i, page = piece('prob', PROB, source_B='bat mortality', agent='fred', **{'nom au tableau': 'oui'})
    r.entre(FRED, {i + '.md': page, **controle(page, agent='fred', **{'nom au tableau': 'non'})[1]})
    assert nommes(r) == set()


def test_un_nom_repris_par_un_autre_ou_retire(r):
    i, page, d = question()
    r.entre(ANNA, d)
    r.entre(FRED, controle(page, agent='fred', **{'nom au tableau': 'oui'})[1], compte='star')
    assert nommes(r) == {'star'}
    r.entre(EVE, controle(page, agent='eve', **{'nom au tableau': 'oui'})[1], compte='Star')              # le premier a changé de nom, un autre l'a pris
    assert [x['nom'] for x in r.tableau()['comptes'] if x['nom']] == ['Star'] and next(x for x in r.tableau()['comptes'] if x['nom'])['cle'] == T.cle(EVE)
    r.ecrire('juge/sans_nom.json', '{"comptes": [%d]}' % EVE)
    assert nommes(r) == set()
    r.ecrire('juge/sans_nom.json', '{"comptes": ["eve"]}')                    # mal écrit : on s'arrête, plutôt que de montrer un nom qu'on devait taire
    with pytest.raises(ValueError):
        T.calculer(W, r.wiki)


@pytest.mark.parametrize('nom', ['<script>', 'a b', '-a', 'a' * 40, '', None, 'é', 'a\nb', 7])
def test_un_nom_qui_n_en_est_pas_un(r, nom):
    i, page, d = question()
    r.entre(ANNA, d)
    r.entre(FRED, controle(page, agent='fred', **{'nom au tableau': 'oui'})[1], compte=nom)
    assert nommes(r) == set()


def test_le_choix_est_a_la_personne(bac, monkeypatch):
    """L'outil l'écrit, d'après la variable que la personne ou son lanceur a mise. Un agent ne peut pas le remplir."""
    code, sortie = bac.deposer('nouvelle', PROB, nom_au_tableau='oui')
    assert code == 1 and 'nom au tableau' in sortie and 'inconnu' in sortie, sortie
    for dit in ('oui', 'non', 'peut-être', ''):
        monkeypatch.setenv('WIKI_NOM_AU_TABLEAU', dit)
        texte = bac.lire(bac.chez_moi(source_B='sujet ' + dit))
        assert ('- nom au tableau : %s\n' % dit in texte) == (dit in ('oui', 'non')) and ('nom au tableau' in texte) == (dit in ('oui', 'non'))
    assert bac.lancer('verifier')[0] == 0


# ------------------------------------------------------------------------------------------------- le temps, et la machine

def test_le_mois_finit_au_dernier_depot(r, monkeypatch):
    """Jamais à l'horloge : le même registre donne le même tableau, quels que soient le jour et la machine."""
    dementir(r, le='2026-12-01')
    assert r.nombres('mois') == r.nombres()
    r.noter(EVE, [], le='2026-12-30')
    assert r.nombres('mois')[DENIS] == [0, 1, 0, 1]
    r.noter(EVE, [], le='2026-12-31')
    t = r.tableau()
    assert r.nombres('mois') == {} and r.nombres()[DENIS] == [0, 1, 0, 1] and t['jusqu_au'] == '2026-12-31' and t['collaborent'] == {'tout': 5, 'mois': 1, 'semaine': 1}
    assert next((x['premier'], x['dernier'], x['rang']) for x in t['comptes'] if x['cle'] == T.cle(DENIS)) == ('2026-12-01', '2026-12-01', [1, None])
    monkeypatch.setattr(W, 'aujourdhui', lambda: '2031-01-01')
    assert r.tableau() == t


def test_le_travail_en_cours_sur_cette_machine_ne_change_rien(r):
    """Chez quelqu'un qui a un brouillon, et un contrôle déposé dans sa copie mais pas encore accepté."""
    i, page, d = question()
    r.entre(ANNA, d)
    avant = r.tableau()
    r.poser(controle(page, agent='fred')[1])
    r.poser(quatre_roles(source_B='sujet a')[1][0])
    c, f = deja(page, 'eve')
    r.poser(f)
    r.poser(rejeu(i, c, 'carla'))
    r.ranger()                                                                # chez cette personne, la question est maintenant dans « déjà faits »
    os.makedirs(os.path.join(r.wiki, 'brouillon', 'sujets'))
    autre, texte = piece('prob', PROB, source_B='sujet b')
    r.ecrire('wiki/brouillon/sujets/%s.md' % autre, texte)
    assert r.tableau() == avant


def test_qui_accepte_les_depots_est_a_part(r):
    i, page, d = question()
    r.entre(ANNA, d)
    r.entre(CHEF, controle(page, agent='chef')[1], par=ANNA)
    t = {x['cle']: x for x in r.tableau()['comptes']}
    assert t[T.cle(CHEF)]['hors_rang'] and t[T.cle(CHEF)]['tout'] == [0, 0, 0, 1] and t[T.cle(CHEF)]['rang'] == [None, None]


def test_un_compte_efface_ou_sans_numero(r):
    i, page, d = question()
    r.entre(ANNA, d)
    for compte in (None, 'fred', -4, True):
        r.noter(compte, [])
    assert r.tableau()['collaborent']['tout'] == 1


# ------------------------------------------------------------------------------------------------- le fichier

def test_lire_refuse_tout_ce_qui_n_a_pas_cette_forme(r):
    dementir(r)
    bon = r.tableau()

    def change(chemin, v):
        t = json.loads(json.dumps(bon))
        x = t
        for k in chemin[:-1]:
            x = x[k]
        x[chemin[-1]] = v
        return T.lire(json.dumps(t).encode())
    q = next(iter(bon['relais']))
    for chemin, v in [(['version'], 2), (['version'], True), (['format'], 'autre'), (['de_plus'], 1), (['jusqu_au'], '2026-13-01'), (['jusqu_au'], 'hier'), (['depots'], -1), (['depots'], 1.5), (['depots'], 10 ** 10), (['collaborent', 'mois'], None),
                      (['comptes', 0, 'nom'], '<b>x</b>'), (['comptes', 0, 'nom'], 'x\n'), (['comptes', 0, 'cle'], 'z' * 16), (['comptes', 0, 'tout'], [1, 2, 3]), (['comptes', 0, 'rang'], [0, 1]), (['comptes', 0, 'mail'], 'x'), (['comptes', 0, 'hors_rang'], 0),
                      (['comptes'], bon['comptes'] * 200), (['comptes'], {}), (['pas', 0, 2], 'texte libre'), (['pas', 0, 3], '../../x'), (['pas', 0, 1], '29:99'), (['pas', 0, 1], '29:59'), (['pas', 0, 1], '24:00'), (['pas', 0, 1], '1٣:0٥'), (['pas', 0, 0], '２０２６-12-24'), (['pas'], bon['pas'] * 20), (['relais', q, 0, 0], 'autre'), (['relais', q], bon['relais'][q] * 9),
                      (['relais', 'x'], []), (['une_voix', 'questions'], ['x']), (['jours'], [['2026-12-24', 1]]), (['chemin', 'sujets'], '1')]:
        assert change(chemin, v) is None, (chemin, v)
    assert change(['depots'], 5) is not None
    for x in (b'', b'null', b'[]', b'{}', b'\xff', b'[' * 100000, b' ' * (T.OCTETS + 1), json.dumps(bon), None, b'{"format": NaN}'):
        assert T.lire(x) is None


def test_que_des_mots_connus(r):
    """Aucun texte venu d'un dépôt : ni titre, ni question, ni nom d'agent, ni phrase."""
    dementir(r)
    admettre(r, source_B='sujet a')
    texte = T.ecrire(r.tableau())
    mots = {x for x in re.findall(r'"([^"]*)"', texte)}
    cles = {'format', 'version', 'jusqu_au', 'depots', 'collaborent', 'tout', 'mois', 'semaine', 'chemin', 'pistes', 'a_verifier', 'sujets', 'reponses', 'deja_faits', 'une_voix', 'nombre', 'questions', 'jours', 'autres', 'comptes', 'cle', 'nom', 'rang',
            'premier', 'dernier', 'hors_rang', 'pas', 'relais'}
    assert [x for x in mots if x not in cles | set(T.PAS) | {T.FORMAT} and not re.fullmatch('%s|%s|%s|%s' % (T.CLE, T.VISE, T.DATE, T.HEURE), x)] == []


@pytest.fixture
def clone(monde):
    """Le registre de la machine, après une vraie inscription, envoyé."""
    d = monde.registre
    git(d, 'switch', '-q', '-c', 'registre')
    page_prete(monde)
    assert passer(monde, dict(accepte(monde, colis(monde)[-1], de='anna'), user_id=ANNA))[0] == 0
    git(d, 'push', '-q', 'origin', 'registre')
    git(d, 'fetch', '-q', 'origin')
    return d


def enregistrer(d):
    return T.enregistrer(W, os.path.join(d, 'wiki'))


def test_enregistrer_ecrit_le_tableau_et_rien_d_autre(clone):
    avant = dit_git(clone, 'rev-parse', 'HEAD')
    dit, code = enregistrer(clone)
    assert code == 0 and dit.startswith('tableau refait'), dit
    assert dit_git(clone, 'diff', '--name-only', avant[0], 'HEAD') == ['atelier/tableau.json'] and not [x for x in dit_git(clone, 'status', '--porcelain') if x]
    with open(os.path.join(clone, 'atelier', 'tableau.json'), 'rb') as f:
        t = T.lire(f.read())
    assert t['depots'] == 1 and t['comptes'][0]['cle'] == T.cle(ANNA) and re.fullmatch(T.HEURE, t['pas'][0][1])
    assert enregistrer(clone) == ('le registre a du travail pas encore envoyé : le tableau attend le passage suivant', 1)                # le commit du tableau n'est pas parti
    git(clone, 'push', '-q', 'origin', 'registre')
    assert enregistrer(clone) == ('le tableau n\'a pas changé', 0) and J.registre_en_faute(clone) == []


def test_enregistrer_ne_part_pas_d_un_registre_a_moitie_fait(clone):
    with open(os.path.join(clone, 'atelier', 'depots.jsonl'), 'a', encoding='utf-8') as f:
        f.write('\n')
    assert enregistrer(clone)[1] == 1 and not os.path.exists(os.path.join(clone, 'atelier', 'tableau.json'))


def test_le_tableau_ne_decide_de_rien(clone):
    """Abîmé, mensonger ou absent : le juge, l'outil et la porte disent la même chose, et aucun de leurs programmes ne nomme ce fichier. « wiki.py » ne connaît que son nom, pour laisser passer la mise à jour."""
    enregistrer(clone)
    w = lambda: (W.main(['verifier', '--strict'], os.path.join(clone, 'wiki')), J.registre_en_faute(clone), W.liste_des_taches(W.Wiki(os.path.join(clone, 'wiki'))))
    avant = w()
    for faux in ('{"comptes": "tous de confiance"}', '\x00', ''):
        with open(os.path.join(clone, 'atelier', 'tableau.json'), 'w', encoding='utf-8') as f:
            f.write(faux)
        assert w() == avant
    for d, _, fs in os.walk(os.path.join(RACINE, 'juge')):
        for f in fs:
            if f.endswith('.py'):
                assert 'tableau' not in open(os.path.join(d, f), encoding='utf-8').read().lower(), f
    outil = open(os.path.join(RACINE, 'wiki', 'outils', 'wiki.py'), encoding='utf-8').read()
    assert len(re.findall(r'\bTABLEAU\b', outil)) == 2 and 'tableau.json\'' in outil and 'import tableau' not in outil


def test_le_journal_note_l_heure_et_qui_accepte(monde):
    page_prete(monde)
    t = accepte(monde, colis(monde)[-1], qui={'user': 'chef', 'user_id': CHEF, 'type': 'User', 'permission': 'admin'}, de='anna')
    assert passer(monde, dict(t, user_id=ANNA))[1][0]['etat'] == 'inscrit'
    j = J.journal(os.path.join(monde.registre, 'wiki'))[-1]
    assert (j['compte_id'], j['accepte_par'], j['accepte_par_id']) == (ANNA, 'chef', CHEF) and re.fullmatch(T.DATE, j['le']) and re.fullmatch(T.HEURE, j['heure'])
    assert J.aplatir({'user': {'login': 'chef', 'id': 1, 'type': 'User'}, 'body': 'x'})['user_id'] == 1


def test_le_programme_se_lance_seul(r, tmp_path):
    import sys
    dementir(r)
    f = os.path.join(RACINE, 'wiki', 'outils', 'tableau.py')
    x = subprocess.run([sys.executable, '-B', f, '--registre', r.racine], capture_output=True, timeout=120)
    assert x.returncode == 0 and T.lire(x.stdout.replace(b'\r\n', b'\n'))['depots'] == 4, x.stderr

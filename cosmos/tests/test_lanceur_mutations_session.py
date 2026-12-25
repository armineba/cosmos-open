# -*- coding: utf-8 -*-
"""Ce que les autres essais ne voyaient pas dans session.py : une campagne de fautes posées une à une (24/12/2026) l'a montré. Un essai passe sur le code sain, et échoue avec chacune
des fautes qu'il nomme (S001…) ; la faute est décrite dans l'essai."""
import json
import os
import threading
import time

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_session import depot  # noqa: F401
import conduite
import session

POIDS = {'neuf': 1, 'relu': 0.1, 'mis_en_memoire': 1.25, 'ecrit_par_l_agent': 5}


class FauxConducteur:
    """Un agent réduit à la liste de ce qu'il dit : ni programme, ni attente."""
    evenements, annonce, dits = (), True, None

    def __init__(self, agent, dossier, env, ordre, metier, vise, bac, dollars, journal=None, plus=()):
        self.dits.append(('ouvert', vise, dollars, env))

    def suivre(self):
        for e in self.evenements:
            yield e() if callable(e) else e

    def conclure(self, texte):
        self.dits.append(('conclure',))

    def interrompre(self):
        self.dits.append(('interrompre',))

    def couper(self):
        self.dits.append(('couper',))


@pytest.fixture
def agent(monkeypatch):
    c = type('Celui-ci', (FauxConducteur,), {'dits': []})
    monkeypatch.setattr(conduite, 'conducteur', lambda agent: c)
    return c


def une_session(depot, tmp_path, don, travail='chercher', sujets=(), **k):
    return session.Session(str(depot), str(tmp_path), {'cle': 'claude'}, don, travail, sujets, lambda **x: None, {'dollars_par_million': 5}, **k)


def jetons(n):
    return {'jetons': {'neuf': n, 'relu': 0, 'mis_en_memoire': 0, 'ecrit_par_l_agent': 0}}


FIN = {'fin': None, 'dollars': 0.1}
SEMAINE = lambda valeur, pris=40, **k: session.Don('part', valeur, POIDS, 'semaine', pris, **k)


# ================================================================ les bornes
def test_les_bornes_sont_ecrites():
    """S001 à S011. Les autres essais les rapetissent pour aller vite, ou les lisent dans le programme : voici les vraies."""
    assert (session.CONCLURE, session.REPONDRE, session.PLEIN, session.CEINTURE) == (0.85, 12, 98, 15)
    assert (session.SANS_NOUVELLE, session.SANS_COMPTE, session.ESSAIS, session.PAUSE) == (90, 300, 3, 10)
    assert session.MINUTES == {'controle': 60, 'relecture': 120, 'resserrement': 90, 'tentative': 120, 'rejeu': 60, 'dementi': 60, 'plan': 60}
    assert session.CALCULENT == ('tentative', 'rejeu')          # un processeur qui ne sait pas calculer, ou un modèle local, ne reçoit ni l'un ni l'autre


# ================================================================ les comptes
def cours(d, n, **k):
    d.cours = dict(dict.fromkeys(conduite.JETONS, 0), neuf=n, **k)


def test_les_taches_finies_restent_au_compte():
    """S012, S013, S014, S020, S023. Trois tâches, la dernière en route : jetons et dollars de toutes."""
    d = session.Don('dollars', 10, POIDS)
    for n, dollars in ((100, 0.5), (200, 0.25)):
        cours(d, n, relu=1000)
        d.solder(dollars)
    cours(d, 400_000)
    assert d.bruts()['neuf'] == 400_300 and d.bruts()['relu'] == 2000 and d.jetons() == 400_500 and d.dollars == 0.75
    assert d.estimes(5e-6) == pytest.approx(2.75) and d.part(5e-6) == pytest.approx(0.275) and d.reste(5e-6) == pytest.approx(7.25 / 5e-6)


def test_les_minutes_sont_des_minutes(monkeypatch):
    """S021."""
    d, t = session.Don('minutes', 2, POIDS), time.monotonic()
    monkeypatch.setattr(session.time, 'monotonic', lambda: t + 60)
    assert d.part() == pytest.approx(0.5, abs=0.01) and d.reste(0) == pytest.approx(60, abs=1) and d.compteur() in (59, 60)


def test_le_pourcentage_de_l_editeur():
    """S015, S016, S017. Un pourcentage qui baisse d'un demi-point n'est pas une semaine neuve ; une semaine neuve garde ce qui était donné ; un point de plus se voit."""
    d = SEMAINE(10)
    points = lambda p: d.lire({'semaine': p}) or d.points()
    assert [points(p) for p in (40, 41, 44, 43.5, 43, 44, 45, 1, 1, 2, 4)] == [0, 1, 4, 4, 4, 4, 5, 5, 5, 6, 8]
    assert d.lu and d.part() == 0.8


def test_ce_que_l_editeur_n_a_pas_encore_compte():
    """S018, S019, S022, S024, S025. Entre deux points, les jetons disent où on en est ; le prix d'un point ne se mesure qu'entre deux passages, car la session a pu partir au milieu d'un point."""
    d = SEMAINE(10, par_point=5000)
    assert d.du_point() == 5000 and d.reste(0) == 50_000
    cours(d, 2500)
    assert d.part() == pytest.approx(0.05) and d.avance() == pytest.approx(0.05) and d.reste(0) == pytest.approx(47_500)
    cours(d, 100)
    d.lire({'semaine': 41})
    assert d.du_point() == 5000                                 # un seul passage : la mesure des sessions d'avant vaut mieux
    cours(d, 2100)
    d.lire({'semaine': 42})
    assert d.du_point() == 2000 and d.part() == 0.2
    cours(d, 3100)
    assert d.part() == pytest.approx(0.25) and d.avance() == pytest.approx(0.25)
    d.lire({'semaine': 42})                                     # il a parlé, et dit le même point : la part ne compte que ce qu'il dit, l'avance sait que le point est entamé
    assert d.part() == 0.2 and d.avance() == pytest.approx(0.25) and d.reste(0) == pytest.approx(15_000)
    d = SEMAINE(10)
    cours(d, 3000)
    d.lire({'semaine': 41})
    assert d.du_point() == 3000                                 # rien d'autre : au moins ce qui a été vu


# ================================================================ la tâche choisie
def test_le_sujet_choisi_ou_rien(depot, tmp_path, monkeypatch):
    """S033. La personne a choisi une question : si elle n'est pas libre, on ne travaille pas à une autre à sa place. Sans choix, l'une des libres : laquelle, c'est l'outil qui la tire."""
    monkeypatch.setattr(session.Session, 'libres', lambda self, w, metier: [(metier, x, x) for x in ('prob-aaaaaaaaaa', 'prob-bbbbbbbbbb') if metier == 'tentative'])
    choix = lambda *sujets: une_session(depot, tmp_path, SEMAINE(5), 'resoudre', sujets).prochaine()
    assert choix()[1] in ('prob-aaaaaaaaaa', 'prob-bbbbbbbbbb') and choix('prob-bbbbbbbbbb')[1] == 'prob-bbbbbbbbbb' and choix('prob-cccccccccc', 'prob-bbbbbbbbbb')[1] == 'prob-bbbbbbbbbb'
    assert choix('prob-cccccccccc') is None


def test_ce_qui_est_libre_pour_cet_agent(depot, tmp_path):
    """S026 à S032. Ni une tâche prise par un autre, ni une déjà ouverte ici, ni un métier qui n'est pas le sien, ni ce qu'un modèle local n'a pas le droit de juger, ni son propre travail."""
    def libres(metier='controle', prises=(), **k):
        S = une_session(depot, tmp_path, SEMAINE(5))
        S.W = type('W', (), {'SANS_ACCENT': {'contrôle': 'controle', 'démenti': 'dementi'}, 'CREES': ('g',), 'voix': staticmethod(lambda t: t['sur']), 'pas_a_un_local': staticmethod(lambda w, nom, v, i: v == 'b'),
                             'taches': staticmethod(lambda w: {n: [(x, x, 'prise' if x in prises else None) for x in 'abc'] for n in ('contrôle', 'démenti', 'relecture', 'tentative')})})
        for x, y in k.items():
            setattr(S, x, y)
        w = type('w', (), {'pages': {'g': [{'identifiant': 'ctrl', 'sur': 'c'}, {'identifiant': 'autre', 'sur': 'a'}]}})
        return ''.join(x[1] for x in S.libres(w, metier))
    assert libres() == libres('dementi') == libres('relecture') == 'abc'
    assert libres(prises='a') == 'bc' and libres(ouvertes=['a']) == 'bc' and libres(ouvertes=['a'], sujets=['a']) == 'bc' and libres(deja={'a'}) == 'bc' and libres(deja={'a'}, sujets=['a']) == 'abc'
    local = {'cle': 'x', 'famille': 'local'}
    assert libres(agent=local) == 'ac' and libres(metiers=('relecture',)) == '' and libres('relecture', metiers=('relecture',)) == 'abc'
    assert [libres(m, deposes=[{'id': 'ctrl'}]) for m in ('controle', 'dementi', 'relecture')] == ['ab', 'ab', 'abc'] and libres(deja={'ctrl'}) == 'ab'


# ================================================================ ce que dit l'agent arrête la session
@pytest.mark.parametrize('dit, raison', [
    ({'fin': None, 'dollars': 15.0, 'plafond': True}, 'don'), ({'cle': True}, 'payant'), ({'pris': {'semaine': 41}, 'payant': True, 'refuse': False}, 'payant'), ({'pris': {}, 'payant': False, 'refuse': True}, 'limite'),
    ({'pris': {'semaine': 41, 'cinq_heures': 98}, 'payant': False, 'refuse': False}, 'limite'), ({'fin': 'x', 'dollars': None, 'inconnu': True}, 'panne'), ({'cle': False}, None), ({'pris': {'semaine': 41, 'cinq_heures': 97}, 'payant': False, 'refuse': False}, None)])
def test_chaque_signe_arrete_la_session(depot, tmp_path, agent, dit, raison):
    """S066 à S071. S070 : l'outil dit que son plafond en dollars est atteint ; aucun essai ne passait par là, et la session ouvrait une autre tâche."""
    agent.evenements = (jetons(1000), {'pris': {'semaine': 41}, 'payant': False, 'refuse': False}, dit, *(() if 'fin' in dit else (FIN,)))
    S = une_session(depot, tmp_path, SEMAINE(50))
    S.une_tache(*S.prochaine())
    assert S.raison == raison and S.halte.is_set() == bool(raison)


# ================================================================ ce qui part, et avec quel plafond
def plafonds(agent):
    return [d[2] for d in agent.dits if d[0] == 'ouvert']


def test_le_plafond_donne_a_l_outil(depot, tmp_path, agent):
    """S054, S055, S056, S057, S064, S085. Il baisse avec ce qui est déjà donné ; sur abonnement, il est de 15 $ par tâche ; en jetons peut-être facturés, une fois et demie leur prix."""
    agent.evenements = (jetons(100_000), {'fin': None, 'dollars': 0.4})
    for don, k, attendu in ((session.Don('dollars', 2, POIDS), {}, [2, 1.6]), (SEMAINE(50), {}, [15, 15]), (session.Don('jetons', 400_000, POIDS), {}, [15, 15]), (session.Don('jetons', 400_000, POIDS), {'payant': True}, [3, 2.25]),
                            (session.Don('jetons', 100_000_000, POIDS), {'payant': True}, [15, 15])):
        del agent.dits[:]
        S = une_session(depot, tmp_path, don, relire=lambda: {'semaine': 40}, **k)
        for _ in range(2):
            S.une_tache(*S.prochaine())
        assert plafonds(agent) == pytest.approx(attendu), (don.genre, k)


def test_a_qui_les_cles_sont_donnees(depot, tmp_path, agent, monkeypatch):
    """S060, S061, S062, S063. Une clé oubliée ne va qu'à l'agent que la personne a branché elle-même, ou avec son accord ; et l'agent n'est chez lui que dans le dossier de sa tâche."""
    vus = []
    monkeypatch.setattr(conduite, 'environnement', lambda *a: vus.append(a) or {})
    agent.evenements = (FIN,)
    for famille, payer, attendu in ((None, False, False), ('claude', False, False), ('codex', False, False), ('local', False, False), ('autre', False, True), ('codex', True, True)):
        S = une_session(depot, tmp_path, SEMAINE(50), payer_avec_la_cle=payer, relire=lambda: {'semaine': 40})
        S.agent = dict(S.agent, famille=famille)
        t = S.prochaine()
        S.une_tache(*t)
        assert bool(vus[-1][0]) == attendu and vus[-1][1:] == (str(tmp_path), os.path.join(S.ici, S.bac, '%s-%s-1' % (t[0], S.bac[7:])), t[1], None), famille      # None : la case « Mon nom au tableau », jamais touchée


# ================================================================ la tâche suivante
def test_une_tache_ne_part_pas_sans_de_quoi_la_finir(depot, tmp_path):
    """S034, S035, S036, S086. La première part toujours ; ensuite, ce que ce métier a coûté doit tenir dans ce qui reste, et un métier jamais mesuré est tenu pour le plus cher."""
    def suivante(donne, couts, don=None, deja=1):
        d = don or session.Don('jetons', 1000, POIDS)
        cours(d, donne)
        S = une_session(depot, tmp_path, d, couts=couts)
        S.ouvertes += ['x'] * deja
        return bool(S.prochaine()), S.raison
    juste = {'controle': 400, 'relecture': 400}
    assert suivante(600, juste) == (True, None) and suivante(601, juste) == (False, 'reste_trop_peu') and suivante(601, juste, deja=2) == (False, 'reste_trop_peu') and suivante(999, juste, deja=0) == (True, None)
    assert suivante(500, {'dementi': 400}) == (True, None) and suivante(700, {'dementi': 400}) == (False, 'reste_trop_peu')
    assert suivante(0, {}, SEMAINE(10)) == (True, None)
    d = SEMAINE(10, par_point=None)
    d.pris = 48.6                                              # 86 % du don, sans un seul passage mesuré : on ne sait pas traduire, mais il ne reste presque rien
    assert suivante(0, {}, d) == (False, 'reste_trop_peu')


def test_une_tache_sans_compte_final_reste_au_compte(depot, tmp_path, agent):
    """S074. Un agent parti sans son dernier mot : ce qui a été compté au fil de l'eau ne s'efface pas à la tâche suivante."""
    agent.evenements = (jetons(100), jetons(300))
    S = une_session(depot, tmp_path, session.Don('jetons', 1e6, POIDS))
    for _ in range(2):
        S.une_tache(*S.prochaine())
    assert S.don.bruts()['neuf'] == 600 and [x[1] for x in S.payes] == [300, 300]


@pytest.mark.parametrize('dits, raison, pannes', [((jetons(10), {'fin': 'en feu', 'dollars': None}), 'panne', 2), (({'fin': 'en feu', 'dollars': None},), 'panne', 1)])
def test_deux_pannes_suffisent(depot, tmp_path, agent, dits, raison, pannes):
    """S080. Une seule, si l'agent n'a rien fait du tout."""
    agent.evenements = dits
    S = une_session(depot, tmp_path, SEMAINE(50), relire=lambda: {'semaine': 40})
    r = S.faire()
    assert (r['raison'], len(r['pannes']), r['taches']) == (raison, pannes, pannes) and r['jetons'] == (20 if pannes == 2 else 0)


def test_sans_compte_on_s_arrete_apres_une_tache(depot, tmp_path, agent):
    """S078, S079. L'outil annonce toujours zéro, ou l'éditeur ne dit plus rien : la tâche suivante ne serait pas mieux comptée."""
    agent.evenements, agent.annonce = ({'fin': None, 'dollars': 0},), False
    r = une_session(depot, tmp_path, session.Don('jetons', 1000, POIDS)).faire()
    assert (r['raison'], r['taches']) == ('illisible', 1)
    agent.evenements, agent.annonce = (jetons(10), FIN), True
    S = une_session(depot, tmp_path, SEMAINE(50), relire=dict)
    S._relu = lambda assez: False
    r = S.faire()
    assert (r['raison'], r['taches']) == ('illisible', 1)


def test_ce_qu_a_coute_un_metier(depot, tmp_path, agent):
    """S072, S077. Le plus cher vu, pas le dernier ; et les dollars que l'outil annonce sont dans le reçu."""
    S = une_session(depot, tmp_path, session.Don('jetons', 1e6, POIDS))
    S.montrer = lambda w, n: {'id': n}
    for n in (500, 200):
        agent.evenements = (jetons(n), {'fin': None, 'dollars': 0.25})
        rendus = iter([set(), {'prob-%010d' % n}])
        S.W = type('W', (), {'__getattr__': lambda s, k, W=session.wiki(str(depot)): getattr(W, k), 'deposes': staticmethod(lambda w: next(rendus))})()
        S.une_tache('controle', 'prob-%010d' % n, '')
    assert S.couts == {'controle': 500} and S.recu()['dollars'] == 0.5 and S.payes == [['controle', 500, True], ['controle', 200, True]]


def test_apres_une_erreur_a_nous(depot, tmp_path, agent):
    """S073, S082. L'agent est arrêté, et le reçu s'écrit quand même."""
    fermes = []

    class Suite:
        def __iter__(self):
            return iter([jetons(100), {'fait': 'x'}])

        def close(self):
            fermes.append(1)
    agent.suivre = lambda self: Suite()
    r = une_session(depot, tmp_path, session.Don('jetons', 1000, POIDS)).faire()
    assert fermes == [1] and r['raison'] == 'erreur' and r['jetons'] == 100 and 'KeyError' in r['pannes'][0]


def test_chaque_recu_s_ajoute(tmp_path):
    """S083. Ils disent ce qui a été donné ce mois-ci : le dernier n'efface pas les autres."""
    for n in range(3):
        session.noter(str(tmp_path), {'jetons': n})
    assert [json.loads(l)['jetons'] for l in (tmp_path / 'recus.jsonl').read_text(encoding='utf-8').splitlines()] == [0, 1, 2]


# ================================================================ le garde, à la seconde près
class Horloge:
    """Une attente ne dure rien ici, et l'heure avance d'autant : une heure de garde se joue en un instant."""

    def __init__(self, pendant, jusqua):
        self.t, self.pendant, self.jusqua = 0.0, pendant, jusqua

    def time(self):
        return 1e6 + self.t

    monotonic = perf_counter = time

    def wait(self, n=None):
        self.t += n
        self.pendant(self.t)
        return self.t >= self.jusqua

    def is_set(self):
        return False


@pytest.fixture
def garder(depot, tmp_path, monkeypatch):
    def jouer(genre, valeur, pendant=lambda S, t: None, fin=1e5, annonce=True, jusqua=2000, relire=None):
        h, notes = Horloge(lambda t: pendant(S, t), jusqua), []
        monkeypatch.setattr(session, 'time', h)
        monkeypatch.setattr(session, 'REPONDRE', 12)            # « depot » la rapetisse pour les autres essais
        note = lambda quoi: lambda *a: notes.append((quoi, h.t))
        S = une_session(depot, tmp_path, session.Don(genre, valeur, POIDS, 'semaine', 40))
        S._redemander = note('redemande')
        c = type('c', (), {'annonce': annonce, 'conclure': note('conclure'), 'interrompre': note('interrompre'), 'couper': note('couper')})()
        S._garder(c, h.time() + fin, h)
        return notes, S.raison, S.presse
    return jouer


def test_le_garde_prie_puis_interrompt_puis_coupe(garder):
    """S038 à S047. À 85 % du don, au don, puis douze secondes plus tard : pas une seconde de plus."""
    dix_par_seconde = lambda S, t: cours(S.don, int(10 * t))
    assert garder('jetons', 1000, dix_par_seconde) == ([('conclure', 85), ('interrompre', 100), ('couper', 112.25)], 'don', 'conclu')
    assert garder('dollars', 0.005, dix_par_seconde) == ([('conclure', 85), ('interrompre', 100), ('couper', 112.25)], 'don', 'conclu')
    assert garder('minutes', 2) == ([('conclure', 102), ('interrompre', 120), ('couper', 132.25)], 'don', 'conclu')
    assert garder('jetons', 1e9, fin=60) == ([('interrompre', 60.25), ('couper', 72.5)], None, 'temps')
    assert garder('jetons', 1e9, lambda S, t: t == 30 and S.arreter()) == ([('interrompre', 30), ('couper', 42.25)], 'personne', 'arret')


@pytest.mark.parametrize('genre, arrete', [('jetons', True), ('dollars', True), ('minutes', False)])
def test_sans_un_seul_compte_le_garde_arrete(garder, genre, arrete):
    """S041. Cinq minutes sans un compte de jetons : on ne donne pas à l'aveugle. En minutes, l'heure suffit."""
    notes, raison, _ = garder(genre, 1000, annonce=False)
    assert (notes[:1], raison) == (([('interrompre', 300.25)], 'illisible') if arrete else ([], None))
    assert garder(genre, 1000)[0] == []


def test_le_garde_redemande_le_pourcentage(garder):
    """S005, S049. Au bout d'une minute et demie sans nouvelle, puis encore, tant que l'éditeur se tait ; jamais s'il parle."""
    notes, raison, _ = garder('part', 50, lambda S, t: time.sleep(0.001), jusqua=100)
    assert notes[0] == ('redemande', 90.25) and len(notes) > 5 and raison is None
    assert garder('part', 50, lambda S, t: S.don.lire({'semaine': 41}), jusqua=1000)[0] == []


@pytest.mark.parametrize('faute', [OSError, ValueError, KeyError, TypeError])
def test_une_reponse_mal_formee_de_l_editeur(faute, monkeypatch):
    """S050. Une lecture ratée de plus, pas un fil mort : sinon plus personne ne redemande, et la session donne à l'aveugle."""
    monkeypatch.setattr(session, 'PAUSE', 0)
    S, lus = session.Session.__new__(session.Session), []
    S.don = SEMAINE(5)

    def relire():
        lus.append(1)
        raise faute('x')
    S.relire = relire
    assert S._relu(threading.Event()) is False and len(lus) == session.ESSAIS and not S.don.lu


def test_une_lecture_ne_vaut_que_pour_sa_tache(depot, tmp_path, agent):
    """S058. L'éditeur a parlé pendant la première tâche, puis plus du tout : on s'arrête après la deuxième, pas à la dernière."""
    lectures = iter([({'pris': {'semaine': 41}, 'payant': False, 'refuse': False},)] + [()] * 9)
    agent.suivre = lambda self: (e for e in (*next(lectures), jetons(10), FIN))
    S = une_session(depot, tmp_path, SEMAINE(50))
    S._relu = lambda assez: False
    r = S.faire()
    assert (r['raison'], r['taches']) == ('illisible', 2)


def test_la_tache_a_la_duree_de_son_metier(depot, tmp_path, agent, monkeypatch):
    """S065."""
    fins = []
    monkeypatch.setattr(session.Session, '_garder', lambda self, c, fin, pret: fins.append(fin - time.time()))
    agent.evenements = (FIN,)
    S = une_session(depot, tmp_path, session.Don('jetons', 1e6, POIDS), minutes={'controle': 7})
    for metier in ('controle', 'relecture'):
        S.une_tache(metier, 'prob-0123456789' if metier == 'controle' else 'lot-0123456789', '')
    assert fins == [pytest.approx(7 * 60, abs=5), pytest.approx(120 * 60, abs=5)]


def test_un_dossier_deja_la_ne_sert_pas_deux_fois(depot, tmp_path, agent):
    """S053. Ce qu'un autre y a laissé partirait sous le nom de cet agent."""
    agent.evenements = (FIN,)
    S = une_session(depot, tmp_path, SEMAINE(5))
    os.makedirs(os.path.join(S.ici, S.bac, 'controle-%s-1' % S.bac[7:]))
    with pytest.raises(FileExistsError):
        S.une_tache('controle', 'prob-0123456789', '')
    assert not agent.dits


# ================================================================ après la tâche
def test_le_journal_est_a_cote_de_son_dossier(depot, tmp_path, agent):
    """S059. L'agent n'écrit pas dans ce qui sert à le surveiller."""
    agent.evenements = (FIN,)
    S = une_session(depot, tmp_path, SEMAINE(5), relire=lambda: {'semaine': 40})
    S.une_tache('controle', 'prob-0123456789', '')
    ou = os.path.join(S.ici, S.bac)
    assert sorted(os.listdir(ou)) == ['controle-%s-1' % S.bac[7:], 'controle-%s-1.jsonl' % S.bac[7:]] and os.listdir(os.path.join(ou, 'controle-%s-1' % S.bac[7:])) == ['ordre.txt']


@pytest.mark.parametrize('vise', ['prob-0123456789 ', 'prob-0123456789/../x', 'prob-0123456789\n', 'prob-01234567890', 'prob-012345678', 'autre-0123456789', 'prob-012345678G', ''])
def test_un_identifiant_est_exact(depot, tmp_path, agent, vise):
    """S052. Il entre dans la ligne de commande de l'agent."""
    S = une_session(depot, tmp_path, SEMAINE(5))
    with pytest.raises(ValueError):
        S.une_tache('controle', vise, '')
    assert not agent.dits and not os.path.exists(os.path.join(S.ici, S.bac))


def test_ce_qui_est_raye_et_ce_qui_reste_a_faire(depot, tmp_path, agent):
    """S037, S076. Rayée : l'agent a fini de lui-même, ou il a eu tout son temps. À refaire : arrêtée par la personne ou par le don, ou en panne."""
    def faites(fin, avant=lambda S: None):
        S = une_session(depot, tmp_path, session.Don('jetons', 1e6, POIDS))
        agent.evenements = (jetons(10), lambda: avant(S) or {'fait': 'x', 'sur': ''}, {'fin': fin, 'dollars': 0.1})
        S.une_tache('controle', 'prob-0123456789', '')
        return S.faites
    presse = lambda mot: lambda S: setattr(S, 'presse', mot)
    assert faites(None) == faites(None, presse('temps')) == ['prob-0123456789']
    assert faites('en feu') == faites(None, presse('conclu')) == faites(None, lambda S: S.arreter()) == []


@pytest.mark.parametrize('famille, verdict, attendu', [('local', 'nouvelle', True), ('local', '', False), ('claude', 'nouvelle', False), (None, 'nouvelle', False)])
def test_l_avis_d_un_modele_local_est_a_confirmer(depot, tmp_path, famille, verdict, attendu):
    """S081. Un modèle local ne suffit pas à écarter une question : l'écran le dit."""
    S = une_session(depot, tmp_path, SEMAINE(5))
    S.agent = {'cle': 'x', 'famille': famille}
    S.W = type('W', (), {'CREES': ('g',), 'sujet_de': staticmethod(lambda w, t: 'a')})
    w = type('w', (), {'pages': {'g': [{'identifiant': 'ctrl-1', 'verdict': verdict}]}, 'prob': {}})
    assert S.montrer(w, 'ctrl-1')['a_confirmer'] is attendu

# -*- coding: utf-8 -*-
"""Les pages que les agents ouvrent eux-mêmes (WebFetch), à plusieurs : un site n'est lu que par un seul à la fois, une seconde au moins sépare deux lectures, et un refus vaut pour tous.

Aucun vrai agent, aucun réseau, aucun site : le programme de l'agent est une file que l'essai remplit (Programme), et une page « lue » n'est qu'un message de lui. L'outil du dépôt
(nouveaute.py) est le vrai, dans un dépôt vide : c'est lui qui tient le tour et la liste."""
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time

import pytest

import test_lanceur as base  # noqa: F401
from test_lanceur import sans_agent  # noqa: F401
from test_lanceur_mutations_session import POIDS
from test_lanceur_plusieurs import attendre, en_marche, equipe, finie, jamais
from test_lanceur_session import depot  # noqa: F401
import agents
import conduite
import droits
import session

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = 'essaim-abcdef/relecture-abcdef-1'
A = 'https://www.essai-un.org/article'


class Programme:
    """Le programme de l'agent : ce qu'il dit est ce que l'essai lui fait dire ; recus : ce qu'on lui a dit."""

    def __init__(self):
        self.file, self.recus, self.mort = queue.Queue(), [], False
        self.stdin = self.stdout = self

    def write(self, b):
        self.recus.append((time.time(), json.loads(b)))

    def readline(self, _):
        return self.file.get()

    def flush(self):
        pass

    close = flush


class Agent:
    """Un vrai conducteur « Claude », et son faux programme. dits : ce que le lanceur a retenu de lui."""

    def __init__(self, wiki, metier='relecture', bavard=True):
        self.dits = []
        self.c = conduite.Claude({'chemin': 'x'}, wiki, {}, 'ordre', metier, 'lot-0123456789', B, 1)
        self.fil = threading.Thread(target=lambda: self.dits.extend(self.c.suivre()), daemon=True)
        self.fil.start()
        if bavard:
            self.annonce('debut', 'Read')

    def dit(self, o):
        self.c.p.file.put((json.dumps(o) + '\n').encode())

    def annonce(self, geste, nom='WebFetch'):
        self.dit({'type': 'assistant', 'message': {'id': 'm-' + geste, 'usage': {}, 'content': [{'type': 'tool_use', 'id': geste, 'name': nom, 'input': {}}]}})

    def demande(self, geste, entree, nom='WebFetch'):
        self.dit({'type': 'control_request', 'request_id': 'r-' + geste, 'request': {'subtype': 'can_use_tool', 'tool_name': nom, 'input': entree, 'tool_use_id': geste}})

    def page(self, geste, adresse=A):
        self.annonce(geste)
        self.demande(geste, {'url': adresse, 'prompt': 'p'})

    def ferme(self, geste, adresse=A):
        self.annonce(geste, 'Bash')
        self.demande(geste, {'command': 'python ../cosmos/nouveaute.py fermer %s --raison "403"' % adresse}, 'Bash')

    def lue(self, geste, texte='un résumé', erreur=False):
        self.dit({'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': geste, 'content': texte, 'is_error': erreur}]}})

    def _reponses(self, geste):
        return [(t, o['response']['response']) for t, o in list(self.c.p.recus) if o['type'] == 'control_response' and o['response']['request_id'] == 'r-' + geste]

    def oui(self, geste):
        """L'heure du oui, ou None."""
        return next((t for t, r in self._reponses(geste) if r['behavior'] == 'allow'), None)

    def non(self, geste):
        """La phrase du non, ou None."""
        return next((r['message'] for _, r in self._reponses(geste) if r['behavior'] == 'deny'), None)


@pytest.fixture
def ici(tmp_path):
    """Un dépôt vide, avec le vrai outil."""
    for d in ('wiki/consignes', 'wiki/outils', 'wiki/' + B, 'atelier', 'cosmos'):
        os.makedirs(tmp_path / 'depot' / d)
    outil(tmp_path / 'depot')
    return str(tmp_path / 'depot' / 'wiki')


def outil(d):
    os.makedirs(d / 'cosmos', exist_ok=True)
    for x in ('cosmos/nouveaute.py', 'oa_robots.py', 'sites_interdits.json'):
        shutil.copy(os.path.join(RACINE, x), d / x)


@pytest.fixture
def programmes(monkeypatch):
    """La liste des programmes ouverts ; en arrêter un le fait taire."""
    tous = []

    def ouvrir(commande, dossier, **k):
        tous.append(Programme())
        return tous[-1]

    def arreter(p):
        p.mort = True
        p.file.put(b'')
    monkeypatch.setattr(agents, 'ouvrir', ouvrir)
    monkeypatch.setattr(agents, 'arreter', arreter)
    yield tous
    for p in tous:
        arreter(p)


@pytest.fixture
def equipage(ici, programmes):
    """equipage(3) : trois agents au travail dans le même dépôt ; coupés à la fin."""
    tous = []

    def ouvrir(n, **k):
        tous.extend(Agent(ici, **k) for _ in range(n))
        return tous[-n:]
    yield ouvrir
    for a in tous:
        a.c.couper()
        a.fil.join(5)


def module(ici):
    """L'outil, comme un autre programme le chargerait."""
    return droits.Sites(os.path.join(os.path.dirname(ici), 'cosmos', 'nouveaute.py'))._charger()


def journal(ici):
    """[(début, fin)] de chaque demande, d'après l'outil."""
    d = os.path.join(os.path.dirname(ici), 'brut', '_cosmos', 'nouveaute', 'tours')
    return sorted(tuple(map(float, l.split()[:2])) for f in (os.listdir(d) if os.path.isdir(d) else ()) if f.endswith('.journal') for l in open(os.path.join(d, f)))


# ================================================================ un tour par site
def test_un_site_n_est_lu_que_par_un_agent_a_la_fois(equipage):
    """Trois agents, trois adresses du même site. Un seul oui ; le suivant part une seconde au moins après la fin de la lecture d'avant, et personne n'est refusé. Un autre site n'attend pas."""
    a, b, c = equipage(3)
    for x, ou in ((a, A), (b, 'https://essai-un.org/autre'), (c, 'http://fr.essai-un.org/')):
        x.page('p', ou)
    reste, avant = [a, b, c], None
    while reste:
        attendre(lambda: any(x.oui('p') for x in reste))
        jamais(lambda: sum(bool(x.oui('p')) for x in reste) > 1, 1.3)
        lui = next(x for x in reste if x.oui('p'))
        assert avant is None or lui.oui('p') - avant >= 1
        if avant is None:
            reste[-1].page('ailleurs', 'https://essai-deux.org/')
            attendre(lambda: reste[-1].oui('ailleurs'), 5)
        reste.remove(lui)
        avant = time.time()
        lui.lue('p')
    assert not any(x.non('p') for x in (a, b, c))


def test_un_seul_agent_qui_ouvre_deux_pages_ensemble(equipage):
    """Il demande deux pages du même site dans le même message : la seconde attend la fin de la première, pas seulement sa demande."""
    a, = equipage(1)
    a.page('p')
    a.page('q', A + '-suite')
    attendre(lambda: a.oui('p') or a.oui('q'))
    jamais(lambda: a.oui('p') and a.oui('q'), 1.5)
    premiere, seconde = ('p', 'q') if a.oui('p') else ('q', 'p')
    a.lue(premiere)
    attendre(lambda: a.oui(seconde))


def test_deux_agents_ensemble_dans_un_depot_neuf(ici):
    """Le dossier des tours est là avant la première demande. Créé pendant que deux fils le regardent, Windows lui donnait deux noms : l'outil prenait deux tours pour un, et attendait dix minutes
    le verrou qu'il tenait lui-même."""
    N = droits.sites(ici)._charger()
    assert os.path.isdir(N.TOURS) and os.path.isdir(os.path.join(N.SORTIE, 'tours')) and N.TOURS.startswith(os.path.dirname(ici))


def test_le_tour_est_rendu_quand_l_agent_est_coupe(equipage):
    """Coupé en pleine lecture, il ne garde pas le site : le suivant part, et pas avant que son programme soit mort."""
    a, b = equipage(2)
    a.page('p')
    attendre(lambda: a.oui('p'))
    b.page('p')
    jamais(lambda: b.oui('p'), 1.3)
    a.c.couper()
    attendre(lambda: b.oui('p'), 5)
    assert a.c.p.mort


def test_une_lecture_dont_on_ne_voit_pas_la_fin_est_bornee(equipage, monkeypatch):
    """L'agent se tait : son tour finit quand même. Deux minutes : bien moins que les dix où l'outil attend le sien."""
    assert conduite.LECTURE_MAX == 120
    monkeypatch.setattr(conduite, 'LECTURE_MAX', 0.5)
    a, b = equipage(2)
    a.page('p')
    attendre(lambda: a.oui('p'))
    b.page('p')
    attendre(lambda: b.oui('p'), 5)
    assert b.oui('p') - a.oui('p') >= 1.5


def test_un_agent_qui_n_annonce_pas_ses_gestes(equipage):
    """Rien ne dit la fin de sa lecture : c'est sa demande suivante. Mais la page qui attend encore son tour n'est pas perdue pour autant."""
    a, = equipage(1, bavard=False)
    demande = lambda g, u: a.demande(g, {'url': u, 'prompt': 'p'})
    demande('p', A)
    attendre(lambda: a.oui('p'))
    demande('q', A + '-suite')
    attendre(lambda: a.oui('q'), 5)
    demande('r', A + '-fin')
    demande('s', 'https://essai-deux.org/')
    attendre(lambda: a.oui('r') and a.oui('s'), 5)


# ================================================================ l'outil et les agents : le même tour
AUTRE = '''import importlib.util, sys, time
s = importlib.util.spec_from_file_location('n', sys.argv[1]); N = importlib.util.module_from_spec(s); s.loader.exec_module(N)
def page(adresse, entetes):
    print('part', time.time(), flush=True); time.sleep(float(sys.argv[2])); print('lue', time.time(), flush=True)
    return 200, b'x', {}
N.Reseau(ouvrir=page)._demander('https://essai-un.org/autre', {})
'''


def lancer_outil(ici, tmp_path, secondes):
    (tmp_path / 'autre.py').write_text(AUTRE, encoding='utf-8')
    return subprocess.Popen([sys.executable, '-B', str(tmp_path / 'autre.py'), os.path.join(os.path.dirname(ici), 'cosmos', 'nouveaute.py'), str(secondes)], stdout=subprocess.PIPE, text=True)


def test_un_agent_attend_la_fin_de_l_outil(ici, tmp_path, equipage):
    p = lancer_outil(ici, tmp_path, 1.5)
    try:
        assert p.stdout.readline().startswith('part')
        a, = equipage(1)
        a.page('p')
        fin = float(p.stdout.readline().split()[1])
        assert not a.oui('p')
        attendre(lambda: a.oui('p'))
        assert a.oui('p') - fin >= 1
    finally:
        p.kill()
        p.communicate()


def test_l_outil_attend_la_fin_de_la_lecture_d_un_agent(ici, tmp_path, equipage):
    a, = equipage(1)
    a.page('p')
    attendre(lambda: a.oui('p'))
    p = lancer_outil(ici, tmp_path, 0)
    try:
        dites = []
        threading.Thread(target=lambda: dites.append(p.stdout.readline()), daemon=True).start()
        jamais(lambda: dites, 3)
        fin = time.time()
        a.lue('p')
        attendre(lambda: dites)
        assert float(dites[0].split()[1]) - fin >= 1
    finally:
        p.kill()
        p.communicate()


# ================================================================ l'arrêt
@pytest.mark.parametrize('geste', ['interrompre', 'couper'])
def test_celui_qui_attend_son_tour_s_arrete_tout_de_suite(ici, equipage, geste):
    """Il n'aura jamais son oui, même quand le site se libère ; et il ne prend pas de tour pour rien."""
    a, b = equipage(2)
    a.page('p')
    attendre(lambda: a.oui('p'))
    b.page('p')
    jamais(lambda: b.oui('p'), 0.5)
    debut = time.time()
    getattr(b.c, geste)()
    if geste == 'interrompre':
        attendre(lambda: b.non('p'), 1)
    else:
        b.fil.join(1)
        assert not b.fil.is_alive()
    assert time.time() - debut < 1
    a.lue('p')
    jamais(lambda: b.oui('p'), 2.5)
    assert len(journal(ici)) == 1


def test_arreter_la_session_pendant_qu_un_agent_attend(depot, tmp_path, programmes, monkeypatch):  # noqa: F811
    """La session entière : deux agents, le même site, ARRÊTER. Ils obéissent dès qu'on les interrompt ; aucun fil d'attente ne retient la fin."""
    outil(depot)
    monkeypatch.setattr(session.Session, 'prochaine', lambda self: ('relecture', 'lot-%010d' % self.tour, '') if self.tour < 2 else None)
    S = equipe(depot, tmp_path, session.Don('jetons', 10 ** 9, POIDS), 2, couts={'relecture': 10})
    S.agent = dict(S.agent, chemin='x')
    parle = lambda p, o: p.file.put((json.dumps(o) + '\n').encode())
    oui = lambda p: [o for _, o in list(p.recus) if o['type'] == 'control_response' and o['response']['response']['behavior'] == 'allow']
    with en_marche(S) as f:
        attendre(lambda: len(programmes) == 2 and all(p.conducteur for p in S.postes.values()))
        for p in programmes:
            parle(p, {'type': 'assistant', 'message': {'id': 'm', 'usage': {'input_tokens': 5}, 'content': [{'type': 'tool_use', 'id': 'p', 'name': 'WebFetch', 'input': {'url': A}}]}})
            parle(p, {'type': 'control_request', 'request_id': 'r', 'request': {'subtype': 'can_use_tool', 'tool_name': 'WebFetch', 'input': {'url': A}, 'tool_use_id': 'p'}})
        attendre(lambda: any(map(oui, programmes)))
        jamais(lambda: all(map(oui, programmes)), 1.5)
        debut = time.time()
        S.arreter()
        attendre(lambda: all(any((o.get('request') or {}).get('subtype') == 'interrupt' for _, o in list(p.recus)) for p in programmes), 3)
        for p in programmes:
            parle(p, {'type': 'result', 'subtype': 'success', 'result': 'fini', 'total_cost_usd': 0})
        finie(f)
        assert time.time() - debut < 5
    assert S.rendu['raison'] == 'personne' and not all(map(oui, programmes))


# ================================================================ un refus vaut pour tous
def test_un_site_ferme_pendant_la_session_l_est_pour_tous(ici, equipage):
    """L'outil l'écrit dans sa liste pendant qu'un agent lit et qu'un autre attend : ni celui qui attend, ni celui qui n'a encore rien demandé n'y vont. La liste est relue à chaque fois."""
    a, b, c = equipage(3)
    a.page('p')
    attendre(lambda: a.oui('p'))
    b.page('p')
    jamais(lambda: b.oui('p') or b.non('p'), 0.5)
    N = module(ici)
    N.Reseau().fermer('essai-un.org', 'code 403')
    c.page('p', 'https://fr.essai-un.org/')
    attendre(lambda: c.non('p'), 2)                             # tout de suite, sans attendre un tour
    a.lue('p')
    attendre(lambda: b.non('p'), 5)
    assert all('site fermé' in x.non('p') and 'code 403' in x.non('p') and not x.oui('p') for x in (b, c))
    c.page('ailleurs', 'https://essai-deux.org/')
    attendre(lambda: c.oui('ailleurs'), 5)


def test_un_agent_le_declare_et_tous_le_savent_a_l_instant(ici, equipage):
    """« fermer » vient d'être permis ; la commande n'a pas encore tourné, et rien n'est écrit."""
    a, b, c = equipage(3)
    a.page('p')
    attendre(lambda: a.oui('p'))
    b.page('p')
    a.lue('p', 'une page « êtes-vous humain ? »')
    a.ferme('f')
    attendre(lambda: a.oui('f'))
    c.page('p')
    attendre(lambda: b.non('p') and c.non('p'), 5)
    assert not b.oui('p') and not c.oui('p') and 'vient de refuser' in b.non('p') and not N_ferme(ici)


def N_ferme(ici):
    return module(ici).encore_ferme('essai-un.org')


@pytest.mark.parametrize('adresse', ['https://doi.org/10.1000/182', 'https://api.crossref.org/works', 'https://wordpress.com/'])
def test_sa_parole_ne_ferme_pas_ce_que_l_outil_ne_fermerait_pas(equipage, adresse):
    """L'outil refuse de fermer une base, ou la fin commune à beaucoup d'adresses, sur la parole d'un agent : nous non plus."""
    a, b = equipage(2)
    a.ferme('f', adresse)
    attendre(lambda: a.oui('f'))
    b.page('p', adresse)
    attendre(lambda: b.oui('p'), 5)


@pytest.mark.parametrize('texte, erreur, ferme', [('Request failed with status code 403', True, True), ('Request failed with status code 401', True, True), ('HTTP 403 Forbidden', True, True), ('Request failed with status code 429', True, True), ('429 Too Many Requests', True, True), ('Request failed with status code 404', True, False),
                                                  ('Request failed with status code 500', True, False), ('La page dit : « status code 403 »', False, False)])
def test_un_refus_recu_par_un_agent_arrete_les_autres(equipage, texte, erreur, ferme):
    """Le site répond 403 à l'un. Il mettra des secondes à le déclarer : celui qui attendait n'y va pas entre-temps. Une page absente, une panne, un texte qui en parle : ce n'est pas un refus."""
    a, b = equipage(2)
    a.page('p')
    attendre(lambda: a.oui('p'))
    b.page('p')
    jamais(lambda: b.oui('p'), 0.3)
    a.lue('p', texte, erreur)
    attendre(lambda: b.non('p') if ferme else b.oui('p'), 5)
    assert bool(b.oui('p')) != ferme


def refus_recu(a, code, adresse=A):
    a.page('p', adresse)
    attendre(lambda: a.oui('p'))
    a.lue('p', 'Request failed with status code %d' % code, True)


def ligne(ici, site='essai-un.org'):
    f = os.path.join(os.path.dirname(ici), 'brut', '_cosmos', 'nouveaute', 'sites_fermes.json')
    for _ in range(100):                                       # Windows : on ne lit pas un fichier pendant qu'il se remplace
        try:
            with open(f, encoding='utf-8') as g:
                return json.load(g).get(site)
        except PermissionError:
            time.sleep(0.02)
        except FileNotFoundError:
            return None


def test_un_429_ferme_le_site_pour_tous_les_agents(ici, equipage):
    """« Trop de demandes » à un seul : aucun des trois autres ne part, ni celui qui attendait, ni ceux qui viennent après. Écrit pour 24 heures."""
    a, b, c, d = equipage(4)
    a.page('p')
    attendre(lambda: a.oui('p'))
    b.page('p')
    jamais(lambda: b.oui('p'), 0.3)
    a.lue('p', 'Request failed with status code 429', True)
    c.page('p')
    d.page('p', 'https://fr.essai-un.org/')
    attendre(lambda: all(x.non('p') for x in (b, c, d)), 5)
    assert not any(x.oui('p') for x in (b, c, d))
    attendre(lambda: ligne(ici), 5)
    x = ligne(ici)
    assert x['etat'] == 'fermé' and x['par'] == 'outil' and 86000 < x['fin'] - time.time() <= 86400


@pytest.mark.parametrize('code', [401, 403])
def test_un_refus_vu_par_le_lanceur_est_ecrit_pour_l_outil_et_le_lanceur_suivant(ici, equipage, code):
    """nouveaute.py, lancé juste après par un autre agent, ne redemande pas ce site ; un lanceur rouvert non plus. Sans terme, comme si l'outil l'avait reçu."""
    a, = equipage(1)
    refus_recu(a, code)
    N, partis = module(ici), []
    with pytest.raises(N.Refus, match='site fermé.*code %d' % code):
        N.Reseau(ouvrir=lambda *x: partis.append(x) or (200, b'x', {}))._demander(A, {})      # il attend le tour de la lecture, puis lit la liste
    suivant = droits.Sites(droits.sites(ici).outil)
    assert 'code %d' % code in suivant.lire(A, lambda: partis.append(1), lambda: False, time.sleep) and not partis
    assert ligne(ici)['fin'] is None and ligne(ici)['par'] == 'outil'


def test_la_seule_parole_d_un_agent_n_est_pas_ecrite_par_le_lanceur(ici, equipage):
    a, b = equipage(2)
    a.ferme('f')
    attendre(lambda: a.oui('f'))
    b.page('p')
    attendre(lambda: b.non('p'), 5)
    assert ligne(ici) is None


def test_un_refus_qui_ne_s_ecrit_pas_reste_en_memoire(ici, equipage, monkeypatch):
    N = droits.sites(ici)._charger()
    essais = []

    def rate(self, *a, **k):
        essais.append(a)
        raise N.Refus('liste en lecture seule')
    monkeypatch.setattr(N.Reseau, 'fermer', rate)
    a, b = equipage(2)
    refus_recu(a, 403)
    attendre(lambda: essais, 5)
    b.page('p')
    attendre(lambda: b.non('p'), 5)
    assert a.fil.is_alive() and not b.oui('p') and ligne(ici) is None


def test_une_page_du_site_d_une_base_ne_ferme_pas_la_base(ici, equipage):
    """Refusée aux agents ; mais l'outil, qui voit lui-même les refus de cette base, continue de l'interroger."""
    a, b = equipage(2)
    refus_recu(a, 403, 'https://www.crossref.org/blog')
    b.page('p', 'https://www.crossref.org/blog')
    attendre(lambda: b.non('p'), 5)
    assert ligne(ici, 'crossref.org') is None and not module(ici).encore_ferme('api.crossref.org')


def test_un_refus_retire_de_la_liste_par_la_personne_ne_reste_pas_en_memoire(ici, equipage):
    """Une fois écrit, c'est la liste qui fait foi : retiré à la main, ou ses 24 heures passées, le site se relit sans fermer le lanceur."""
    a, b = equipage(2)
    refus_recu(a, 429)
    attendre(lambda: ligne(ici) and not droits.sites(ici).refus, 5)
    os.remove(os.path.join(os.path.dirname(ici), 'brut', '_cosmos', 'nouveaute', 'sites_fermes.json'))
    b.page('p')
    attendre(lambda: b.oui('p'), 5)


def test_ce_que_la_personne_rouvre_se_relit(ici, equipage):
    """Un site fermé sur la parole d'un agent, puis rouvert par la personne : les agents y retournent."""
    a, b = equipage(2)
    a.ferme('f')
    attendre(lambda: a.oui('f'))
    b.page('p')
    attendre(lambda: b.non('p'), 5)
    N = module(ici)
    N.Reseau().fermer('essai-un.org', '403', par='agent')
    time.sleep(1)                                               # l'outil écrit l'heure à la seconde
    N.rouvrir('essai-un.org')
    b.page('q')
    attendre(lambda: b.oui('q'), 5)


def test_notre_propre_refus_n_est_pas_celui_d_un_site(ici, equipage):
    """La phrase du non parle de « code 403 », et l'agent nous la rend comme une erreur : ce n'est pas un site qui refuse. Sinon, la fermeture finie, il resterait fermé."""
    a, = equipage(1)
    N = module(ici)
    N.Reseau().fermer('essai-un.org', 'code 403', duree=2)
    a.page('p')
    attendre(lambda: a.non('p'), 1.5)
    assert 'code 403' in a.non('p')
    a.lue('p', a.non('p'), True)
    time.sleep(2.2)
    a.page('q')
    attendre(lambda: a.oui('q'), 5)


# ================================================================ dans le doute
def test_une_liste_illisible_n_ouvre_rien(ici, equipage):
    d = os.path.join(os.path.dirname(ici), 'brut', '_cosmos', 'nouveaute')
    os.makedirs(d)
    with open(os.path.join(d, 'sites_fermes.json'), 'w') as f:
        f.write('{"essai-')
    a, = equipage(1)
    a.page('p')
    attendre(lambda: a.non('p'), 5)
    assert 'illisible' in a.non('p') and not a.oui('p')


def test_un_outil_qui_ne_se_charge_pas_n_ouvre_rien(ici, equipage):
    with open(os.path.join(os.path.dirname(ici), 'cosmos', 'nouveaute.py'), 'w') as f:
        f.write('def (')
    a, = equipage(1)
    a.ferme('f')
    a.page('p')
    attendre(lambda: a.non('p'), 5)
    assert 'SyntaxError' in a.non('p') and a.fil.is_alive()


@pytest.mark.parametrize('commande, adresse', [('fermer https://a.org/x --raison "code 403"', 'https://a.org/x'), ('fermer --raison 403 a.org', 'a.org'), ('fermer --raison a.org --dossier %s/d.json b.org' % B, 'b.org'),
                                               ('fermer a.org --raison "l\'été" > %s/f.txt' % B, 'a.org'), ('site https://a.org/x', None), ('etat', None)])
def test_l_adresse_qu_une_commande_ferme(ici, commande, adresse):
    c = droits.juger('python ../cosmos/nouveaute.py ' + commande, 'relecture', B, ici)
    assert c and droits.declare_ferme(c) == adresse


def test_ce_qui_n_est_pas_une_fermeture():
    assert [droits.declare_ferme(c) for c in ('', 'cat "fermer', 'rg fermer consignes x', 'python x/cosmos/autre.py fermer a.org')] == [None] * 4

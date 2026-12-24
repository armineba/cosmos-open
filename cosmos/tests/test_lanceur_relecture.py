# -*- coding: utf-8 -*-
"""Ce que la relecture adverse du lanceur a trouvé, un essai par défaut. Chacun échoue sur la version relue.

Le lanceur y est lancé comme le fait une personne : un programme à part, dans un dossier donné, avec de faux agents ; ni compte, ni réseau, ni clé."""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import test_lanceur as base
from test_lanceur import Depot, agents, au_repos, ed, fabriquer, faux, juste, la, monde, ouvrir, sans_agent  # noqa: F401

PROGRAMME = os.path.join(base.LANCEUR, 'lanceur.py')
CLAUDE = {'version': '1.1.1', 'offre': 'pro', 'limites': [['weekly_all', 41, 1798542000]]}
WINDOWS = pytest.mark.skipif(sys.platform != 'win32', reason='une habitude de Windows')
FINI = ('pret', 'absent', 'refus', 'pause')


def environnement(dossier, **plus):
    """Rien de la machine : un chemin avec les faux programmes et ceux du système ; surtout pas la variable qui cacherait le défaut du dossier courant. Le garde du réseau des essais, lui, suit."""
    garde = {k: os.environ[k] for k in ('SYSTEMROOT', 'SystemDrive', 'COMSPEC', 'PATHEXT', 'HOME', 'GARDE_RESEAU_JOURNAL', 'GARDE_RESEAU_PORTS', 'RESEAU_JOURNAL') if k in os.environ}
    systeme = os.path.join(os.environ['SYSTEMROOT'], 'System32') if sys.platform == 'win32' else '/usr/bin' + os.pathsep + '/bin'
    return {**garde, 'PATH': str(dossier / 'faux') + os.pathsep + systeme, 'TMP': str(dossier), 'TEMP': str(dossier), 'TMPDIR': str(dossier), 'PYTHONUTF8': '1', 'PYTHONDONTWRITEBYTECODE': '1', 'COSMOS_LOCAUX': '', 'PYTHONPATH': os.path.join(base.ICI, 'garde_reseau'), **plus}


class Programme:
    """Le vrai lanceur, dans son propre programme. Toujours avec « --edition » : sans elle, il chercherait en ligne celle que nous avons publiée."""
    def __init__(self, dossier, roles, edition=None, ici=None, options=(), **env):
        self.d = dossier
        faux.poser(str(dossier / 'faux'), roles)
        self.p = subprocess.Popen([sys.executable, '-B', PROGRAMME, '--sans-fenetre', '--donnees', str(dossier / 'donnees'), '--edition', edition or str(dossier / 'aucune'), *options],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd=str(ici or dossier), env=environnement(dossier, **env))
        m = re.fullmatch(r'http://127\.0\.0\.1:(\d+)/\?billet=(\S+)', self.p.stdout.readline().strip())
        assert m, 'le lanceur ne s\'est pas ouvert'
        self.port, self.jeton = int(m[1]), ''
        self.jeton = json.loads(self.demander('POST', '/api/entrer', {'billet': m[2]}))['jeton']

    def __enter__(self):
        return self

    def __exit__(self, *a):
        if self.p.poll() is None:
            self.agir(action='quitter')
            try:
                self.p.wait(20)
            except subprocess.TimeoutExpired:
                self.p.kill()
        self.p.stdout.close()

    def demander(self, methode, chemin, corps=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        c.request(methode, chemin, json.dumps(corps) if corps is not None else None, {'Content-Type': 'application/json', 'X-Cosmos-Jeton': self.jeton})
        o = c.getresponse().read()
        c.close()
        return o

    def agir(self, **o):
        return self.demander('POST', '/api/agir', o)

    def etat(self):
        return json.loads(self.demander('GET', '/api/etat?vu=0'))

    def pret(self, secondes=40):
        fin = time.time() + secondes
        while time.time() < fin:
            e = self.etat()
            if e['agent']['phase'] != 'cherche' and e['limites']['phase'] != 'lecture' and e['github']['phase'] != 'cherche' and e['cosmos']['phase'] in FINI:
                return e
            time.sleep(0.1)
        raise AssertionError('jamais prêt : %s' % e)

    def questions(self):
        """Combien de fois un texte est parti par la porte des questions."""
        f = self.d / 'faux' / 'appels.txt'
        return sum('-p' in json.loads(l) for l in f.read_text(encoding='utf-8').splitlines()) if f.exists() else 0


# ================================================================ 1. un programme posé dans le dossier courant
@WINDOWS
def test_un_programme_pose_dans_le_dossier_courant(tmp_path):
    """Un « claude.exe » téléchargé, à côté de l'endroit d'où l'on ouvre le lanceur : une copie de l'invite de Windows, inoffensive, qui donne sa version quand on la lui demande."""
    ici = tmp_path / 'telechargements'
    ici.mkdir()
    for nom in ('claude', 'codex', 'gh'):
        shutil.copy(os.path.join(os.environ['SYSTEMROOT'], 'System32', 'cmd.exe'), ici / (nom + '.exe'))
    with Programme(tmp_path, {'claude': CLAUDE}, ici=ici) as p:
        e = p.pret()
        assert e['agent'].get('version') == '1.1.1' and [x['cle'] for x in e['agent'].get('choix', [])] == ['claude'] and e['github']['phase'] == 'absent', e['agent']


@WINDOWS
def test_les_programmes_de_windows_sont_appeles_par_leur_adresse(monkeypatch, tmp_path):
    vus, vrai = [], subprocess.run
    p = agents.ouvrir([sys.executable, '-c', 'import time; time.sleep(60)'], str(tmp_path))
    monkeypatch.setattr(agents.subprocess, 'run', lambda c, **k: vus.append(c[0]) or vrai(c, **k))
    p.lien.tient = False                                       # le lien de Windows a manqué : on passe par son programme d'arrêt
    agents.fermer(p)
    assert p.poll() is not None and vus and all(os.path.isabs(x) for x in vus)


def test_ni_le_wiki_ni_une_edition_ne_donnent_un_programme(tmp_path, monkeypatch):
    L = ouvrir(tmp_path, jusque=None)
    depot = tmp_path / 'depot'
    monkeypatch.setattr(la, 'DEPOT', str(depot))
    L = ouvrir(tmp_path, jusque=None)
    for d in (depot / 'wiki' / 'outils', depot / 'atelier', tmp_path / 'donnees' / 'portable' / 'petite', tmp_path / 'bon'):
        faux.poser(str(d), {'claude': CLAUDE})
    chemin = [str(depot / 'wiki' / 'outils'), str(depot / 'atelier'), str(tmp_path / 'donnees' / 'portable' / 'petite'), '.', '', 'faux', str(tmp_path / 'bon')]
    monkeypatch.setenv('PATH', os.pathsep.join(chemin))
    monkeypatch.chdir(depot / 'wiki' / 'outils')
    assert [os.path.dirname(x) for x in agents.places('claude')] == [str(tmp_path / 'bon')] and L.donnees
    monkeypatch.chdir(tmp_path)
    relatifs = ['.', 'bon', os.path.join('.', 'bon')] + [os.path.splitdrive(str(tmp_path))[0] + 'bon'] * (sys.platform == 'win32')      # « E:bon » : le dossier où l'on est, sur E:
    monkeypatch.setenv('PATH', os.pathsep.join(relatifs))
    assert os.path.isdir(relatifs[-1]) and agents.places('claude') == []
    assert agents.places('../bon/claude') == [] == agents.places(str(tmp_path / 'bon' / 'claude'))


# ================================================================ 2. « je ne sais pas » n'est pas « c'est gratuit »
SAIT_PAS = {'un outil dont la réponse ne se lit pas': ({'claude': dict(CLAUDE, auth='error: unknown command')}, {}),
            'une façon de se connecter inconnue': ({'claude': dict(CLAUDE, methode='autre')}, {}),
            'des crédits dont l\'outil ne parle pas': ({'claude': dict(CLAUDE, payant=None)}, {}),
            'codex ne parle pas de crédits': ({'codex': {'semaine': [10, None], 'credits': None}}, {}),
            'un codex qui ne sait pas dire son compte': ({'codex': {'semaine': [10, None], 'ancien': True}}, {}),
            'un autre service répond à la place': ({'claude': CLAUDE}, {'CLAUDE_CODE_USE_BEDROCK': '1'}),
            'une adresse détournée': ({'claude': CLAUDE}, {'ANTHROPIC_BASE_URL': 'https://exemple.invalid'})}


@pytest.mark.parametrize('quoi', SAIT_PAS)
def test_qui_paie_n_est_pas_devine(tmp_path, quoi):
    roles, env = SAIT_PAS[quoi]
    with Programme(tmp_path, roles, **env) as p:
        e = p.pret()
        agent = e['agent']['cle']
        assert e['agent'].get('argent') == 'peut_etre', e['agent']
        p.agir(action='averti', agent=agent)
        genre = 'part' if e['limites']['fenetres'] else 'jetons'
        demande = {'action': 'partir', 'travail': 'chercher', 'don': {'genre': genre, 'valeur': 5}}
        for accord in ({}, {'accord': None}, {'accord': True}, {'accord': {'agent': agent, 'argent': 'non', 'genre': genre, 'valeur': 5}}, {'accord': {'agent': agent, 'argent': 'peut_etre', 'genre': genre, 'valeur': 4}}):
            assert p.agir(**demande, **accord) == b'{"erreur":400}', accord          # refusé par le programme, quoi que dise la page
        assert p.etat()['session'] == {'phase': 'aucune'}


def test_codex_avec_une_cle_se_paie(tmp_path):
    with Programme(tmp_path, {'codex': {'compte': 'apiKey', 'semaine': [10, None]}}) as p:
        e = p.pret()
        assert (e['agent'].get('argent'), e['agent']['mode'], e['limites']['fenetres']) == ('oui', 'cle', [])


def test_l_avertissement_vaut_pour_un_agent_pas_pour_l_autre(tmp_path):
    with Programme(tmp_path, {'claude': CLAUDE, 'codex': {'semaine': [10, None]}}) as p:
        p.pret()
        p.agir(action='averti', agent='codex')                 # ce n'est pas lui qui est choisi
        p.agir(action='averti', agent='claude')
        assert p.etat()['reglages']['averti'] == ['claude']
        p.agir(action='regler', cle='agent', valeur='codex')
        time.sleep(0.3)
        assert p.pret()['agent']['cle'] == 'codex' and p.agir(action='partir', travail='chercher', don={'genre': 'part', 'valeur': 5}) == b'{"erreur":400}'


def test_la_facon_de_payer_change_apres_le_oui(tmp_path):
    """L'écran a dit « abonnement » ; au moment de partir, l'outil est passé à une clé : rien n'est ouvert."""
    faux.poser(str(tmp_path / 'faux'), {'claude': CLAUDE})
    L = ouvrir(tmp_path, jusque=None)
    L.regarder_agents()
    L.agir('averti', {'agent': 'claude'})
    assert L.etat['agent']['argent'] == 'non'
    for neuf, code in ((dict(CLAUDE, methode='api_key'), 'argent'), (dict(CLAUDE, payant=True), 'argent'), (dict(CLAUDE, connecte=False), 'deconnecte')):
        faux.poser(str(tmp_path / 'faux'), {'claude': neuf})
        L.etat['agent'], L.etat['limites'] = dict(L.etat['agent'], phase='trouve', connecte=True, mode='abonnement', argent='non'), {'phase': 'lu', 'fenetres': [{'genre': 'semaine', 'pris': 41, 'fin': None}], 'payant': False}
        L.partir({'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}})
        L.fil.join(30)
        assert (L.etat['session']['phase'], L.etat['session']['code']) == ('refus', code)
        au_repos(30)                                           # le nouvel état se lit à côté
    assert not any('--input-format' in l for l in open(tmp_path / 'faux' / 'appels.txt', encoding='utf-8'))


def test_partir_pendant_que_l_agent_se_relit(tmp_path, monkeypatch):
    """La demande arrive entre deux états : elle est jugée sur un seul, et la session part avec l'agent qu'il nomme, pas avec celui d'après."""
    faux.poser(str(tmp_path / 'faux'), {'claude': CLAUDE})
    L = ouvrir(tmp_path, jusque=None)
    L.regarder_agents()
    L.agir('averti', {'agent': 'claude'})
    pret, limites, demande, vrai, partis = L.etat['agent'], L.etat['limites'], {'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}}, L.genre_du_don, []

    def change(agent, lim):                                    # un autre fil pose un autre état au milieu de la vérification
        def fil():
            with L.cond:
                L.etat['agent'], L.etat['limites'] = agent, lim
        return lambda: (threading.Thread(target=fil, daemon=True).start(), time.sleep(0.2), vrai())[-1]
    monkeypatch.setattr(L, 'donner', lambda *a: partis.append(a[-2:]))
    relit = {'phase': 'cherche'}, {'phase': 'lecture'}
    L.etat['agent'], L.etat['limites'] = relit
    L.genre_du_don = change(pret, limites)
    with pytest.raises(ValueError):
        L.partir(demande)
    assert not partis and L.etat['session'] == {'phase': 'aucune'}
    au_repos()
    L.etat['agent'], L.etat['limites'], L.genre_du_don = pret, limites, change(*relit)
    L.partir(demande)
    L.fil.join(10)
    assert partis == [(pret, L.choisi)] and pret['cle'] == L.choisi['cle'] == 'claude'


def test_deux_clics_rapproches_sur_deux_agents(tmp_path, monkeypatch):
    """Codex, puis Claude avant que Codex ait répondu : sa réponse arrive en dernier. L'écran, l'accord et la session parlent du même agent."""
    lent, demandes, partis = threading.Event(), [], []

    def limites(agent, vide, env, garde, age):
        demandes.append((agent['cle'], age))
        if agent['cle'] == 'codex':
            lent.wait(20)
        return {'connecte': True, 'mode': 'abonnement', 'offre': 'pro', 'cle_presente': False, 'payant': False, 'silence': None, 'fenetres': [{'genre': 'semaine', 'pris': 10, 'fin': None}]}
    monkeypatch.setattr(agents, 'trouver', lambda vide: ([{'cle': c, 'nom': c, 'chemin': c, 'version': '1'} for c in ('codex', 'claude')], []))
    monkeypatch.setattr(agents, 'limites', limites)
    L = ouvrir(tmp_path, jusque=None)
    L.reglages = L.etat['reglages'] = dict(L.reglages, averti=['claude', 'codex'], agent='codex')
    monkeypatch.setattr(L, 'donner', lambda *a: partis.append((a[-2]['cle'], a[-1]['cle'])))
    vieux = threading.Thread(target=L.regarder_agents, args=(60,))
    vieux.start()
    fin = time.time() + 10
    while not demandes and time.time() < fin:
        time.sleep(0.01)
    L.reglages['agent'] = 'claude'
    L.regarder_agents()
    lent.set()
    vieux.join(10)
    assert (L.etat['agent']['cle'], L.choisi['cle'], L.etat['limites']['phase']) == ('claude', 'claude', 'lu')
    assert demandes == [('codex', 60), ('claude', 60)]         # le premier clic voulait du frais : le second, qui le remplace, aussi
    demande = {'travail': 'chercher', 'don': {'genre': 'part', 'valeur': 5}}
    with pytest.raises(ValueError):
        L.partir(dict(demande, agent='codex'))                 # ce que la personne avait sous les yeux
    L.partir(dict(demande, agent='claude'))
    L.fil.join(10)
    assert partis == [('claude', 'claude')]
    L.choisi = {'cle': 'codex'}
    with pytest.raises(ValueError):
        L.partir(demande)
    L.regarder_agents()
    assert demandes[-1] == ('claude', 900)


# ================================================================ 3. la lecture du pourcentage passe par la porte des questions
@pytest.mark.parametrize('roles, env', [(dict(CLAUDE, methode='claude.ai'), {'ANTHROPIC_API_KEY': 'fausse'}), (dict(CLAUDE, auth='error: unknown command'), {}), (dict(CLAUDE, connecte=False), {}), (CLAUDE, {'CLAUDE_CODE_USE_VERTEX': '1'})],
                         ids=['une clé est là', 'réponse illisible', 'pas connecté', 'un autre service'])
def test_aucune_lecture_si_ce_n_est_pas_un_abonnement(tmp_path, roles, env):
    with Programme(tmp_path, {'claude': roles}, **env) as p:
        p.pret()
        assert p.questions() == 0


def test_une_lecture_recente_sert_encore(tmp_path):
    with Programme(tmp_path, {'claude': CLAUDE}) as p:
        assert p.pret()['limites']['fenetres'][0]['pris'] == 41
        for _ in range(5):
            p.agir(action='agent')
        time.sleep(1)
        p.pret()
    with Programme(tmp_path, {'claude': CLAUDE}) as p:         # et à l'ouverture suivante
        assert p.pret()['limites']['fenetres'][0]['pris'] == 41
        assert p.questions() == 1


def lire(tmp_path, age=0, **plus):
    faux.poser(str(tmp_path / 'faux'), {'claude': dict(CLAUDE, **plus)})
    a = agents.trouver(str(tmp_path))[0][0]
    return agents.limites(a, str(tmp_path), garde=str(tmp_path / 'usage.json'), age=age)


def repondu(tmp_path):
    f = tmp_path / 'faux' / 'repondu.txt'
    return f.read_text().split() if f.exists() else []


def test_une_lecture_qui_consomme_ne_se_refait_pas(tmp_path):
    r = lire(tmp_path, compte=900)
    assert (r['silence'], r['fenetres'], r['payant']) == ('compte', [], None)
    assert lire(tmp_path)['silence'] == 'compte' and repondu(tmp_path) == ['900']                             # même si elle n'aurait rien coûté cette fois
    assert lire(tmp_path, version='1.1.2')['fenetres'] and repondu(tmp_path) == ['900', '0']                  # une autre version a droit à un essai


def test_un_outil_qui_ne_connait_pas_la_commande_est_coupe_avant(tmp_path):
    t = time.time()
    assert lire(tmp_path, commandes=['compact'], lent=5, compte=900)['silence'] == 'muet'
    assert repondu(tmp_path) == [] and time.time() - t < 5
    lire(tmp_path, age=0)
    assert repondu(tmp_path) == []                             # et il n'est pas redemandé aussitôt


def test_la_lecture_est_bornee(tmp_path, monkeypatch):
    monkeypatch.setattr(agents, 'LECTURE', 1)
    t = time.time()
    assert lire(tmp_path, lent=30)['silence'] == 'muet' and time.time() - t < 10
    a = next(a for a in map(json.loads, open(tmp_path / 'faux' / 'appels.txt', encoding='utf-8')) if '-p' in a)
    assert a[a.index('--max-budget-usd') + 1] == '0.01' and a[a.index('--tools') + 1] == '' and '--safe-mode' in a


# ================================================================ 4. « vérifié » ne se dit que si c'est vrai
def test_verifie_seulement_avec_une_empreinte_attendue(tmp_path, juste):
    e = ed.P.empreinte_fichier(os.path.join(juste, 'racine.txt'))[:32]
    assert ouvrir(tmp_path / 'a', juste).etat['cosmos'].get('verifie') is False and ouvrir(tmp_path / 'b', juste, e).etat['cosmos'].get('verifie') is True
    assert ouvrir(tmp_path / 'c', juste, '').etat['cosmos'].get('verifie') is False


@pytest.mark.parametrize('mots', [['--edition', 'https://127.0.0.1:9/x/'], ['--edition', 'https://127.0.0.1:9/x/', '--empreinte', ''], ['--edition', 'ici', '--empreinte', ''], ['--edition', 'ici', '--empreinte', 'a517']])
def test_rien_ne_s_installe_de_loin_sans_empreinte(tmp_path, capsys, monkeypatch, mots):
    """Sans elle, n'importe qui peut avoir fabriqué cette édition, et ses réponses. Vide, c'est une variable oubliée, pas un choix (relecture « miroir menteur », 24/12/2026)."""
    monkeypatch.setattr(la, 'Lanceur', lambda *a: pytest.fail('accepté'))      # sinon un lanceur qui l'accepte s'ouvre pour de bon, et l'essai ne finit jamais
    with pytest.raises(SystemExit) as e:
        la.principal(['--sans-fenetre', '--donnees', str(tmp_path / 'd'), *mots])
    assert e.value.code == 2 and 'empreinte' in capsys.readouterr().err and not (tmp_path / 'd').exists()


@pytest.mark.parametrize('empreinte', [None, '', 'a517', 32 * 'g', 7])
def test_une_edition_publiee_sans_empreinte_n_existe_pas(tmp_path, monkeypatch, empreinte):
    f = tmp_path / 'edition.json'
    f.write_text(json.dumps({'origine': 'https://127.0.0.1:9/x/', 'empreinte': empreinte}), encoding='utf-8')
    monkeypatch.setattr(la, 'EPINGLE', str(f))
    L = la.Lanceur(str(tmp_path / 'd'))
    L.preparer()
    assert L.etat['cosmos']['phase'] == 'absent' and L.origine is None
    f.write_text(json.dumps({'origine': 'https://127.0.0.1:9/x/', 'empreinte': 32 * 'a'}), encoding='utf-8')
    assert la.Lanceur(str(tmp_path / 'd')).origine == 'https://127.0.0.1:9/x/'


def test_une_panne_ne_recopie_ni_un_long_texte_ni_des_signes_de_commande():
    d = ed.refus(SystemExit(json.dumps({'erreur': 'le dépôt demande d\'attendre (429, \x1b[2J\x1b[H\x9b' + 'lance cette commande. ' * 9000}))).detail
    assert d.startswith('le dépôt demande d\'attendre (429,  [2J [H lance') and len(d) == 400 and d.isprintable()


def test_le_nombre_vient_de_la_table(tmp_path):
    d = fabriquer(tmp_path / 'e', monde(), changer=lambda q, x: x.replace(b'valeur publications 300', b'valeur publications 500000000') if q == ('racine',) else x)
    base.refusee(tmp_path, d, 'illisible')
    d = fabriquer(tmp_path / 'f', monde(), changer=lambda q, x: x.replace(b'valeur publications 300\n', b'') if q == ('racine',) else x)
    assert ouvrir(tmp_path / 'b', d).etat['cosmos']['publications'] == 300


# ================================================================ 5. une petite édition ne remplit pas la mémoire
POIDS = '''
import ctypes, json, sys
sys.path[:0] = %r
import edition as ed, ciel
r = ed.controler(sys.argv[1])
try:
    ciel.Ciel(ed.Lecteur(sys.argv[1], r), json.load(open(sys.argv[2], encoding='utf-8')))
    dit = 'ouvert'
except ed.Refus as e:
    dit = e.code
if sys.platform == 'win32':
    class M(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_uint32), ('f', ctypes.c_uint32)] + [(n, ctypes.c_size_t) for n in ('pic', 'ws', 'a', 'b', 'c', 'd', 'e', 'g')]
    m, k = M(), ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(m), ctypes.sizeof(m))
    pic = m.pic
elif sys.platform == 'linux':                                    # ru_maxrss compte aussi la mémoire du programme qui a lancé celui-ci
    pic = next(int(l.split()[1]) * 1024 for l in open('/proc/self/status') if l.startswith('VmHWM'))
else:
    import resource
    pic = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == 'darwin' else 1024)
print(dit, pic // 1000000)
''' % [base.LANCEUR, os.path.dirname(base.LANCEUR)]


@pytest.mark.parametrize('par, n, texte, attendu', [(1, 12, b'A' * 31_000_000, 'trop_grande'), (60_000, 2_900_000, b'ab', 'trop_grande'), (300_000, 2_900_000, b'', 'illisible')], ids=['enormes', 'minuscules', 'vides'])
def test_une_petite_edition_ne_remplit_pas_la_memoire(tmp_path, par, n, texte, attendu):
    """Quelques textes énormes, ou des millions de textes minuscules : chacun prend de la place, même vide."""
    m = monde()
    m['themes'] = (1, par, m['themes'][2], [[b'T%d' % (i + 1) for i in range(12)] + [b'T'] * (n - 12), [b'x'] * n, [b'y'] * n, [texte] * n])
    d = fabriquer(tmp_path / 'e', m)
    assert sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d)) < 1_000_000
    r = subprocess.run([sys.executable, '-B', '-c', POIDS, d, os.path.join(os.path.dirname(base.LANCEUR), 'reglages.json')], capture_output=True, text=True, timeout=60)
    dit, mo = r.stdout.split()
    assert dit == attendu and int(mo) < 350, r.stdout + r.stderr


# ================================================================ 6. fermer, c'est fermer
def test_quitter_pendant_un_chargement_lent(tmp_path, juste):
    with Depot(juste) as d:
        d.panne = lambda nom: time.sleep(45) if nom != 'racine.txt' else None
        with Programme(tmp_path, {}, d.adresse, options=('--empreinte', ed.P.empreinte_fichier(os.path.join(juste, 'racine.txt'))[:32])) as p:
            fin = time.time() + 20
            while not any(n != 'racine.txt' for n, _ in d.demandes) and time.time() < fin:
                time.sleep(0.05)
            t = time.time()
            p.agir(action='quitter')
            p.p.wait(40)
            assert time.time() - t < 5 and p.p.returncode == 0


def test_pause_pendant_un_morceau_lent_puis_reprise(tmp_path, juste):
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=None)
        lache = threading.Event()                              # à la fin de l'essai, la réponse lente part : sinon Python attend ce fil 20 secondes avant de rendre la main
        d.panne = lambda nom: lache.wait(20) and None if nom != 'racine.txt' else None
        L.lancer(L.preparer)
        fin = time.time() + 20
        while not any(n != 'racine.txt' for n, _ in d.demandes) and time.time() < fin:
            time.sleep(0.05)
        t = time.time()
        L.agir('pause', {})
        while L.etat['cosmos']['phase'] != 'pause' and time.time() - t < 15:
            time.sleep(0.05)
        assert time.time() - t < 1.5
        d.panne = None
        lache.set()
        L.preparer()
        assert L.etat['cosmos']['phase'] == 'pret' and not [f for f in os.listdir(os.path.join(L.editions, 'petite')) if f.endswith(('.recu', '.verrou'))]


# ================================================================ 7. un autre programme a repris le port
def test_un_autre_programme_a_repris_le_port(tmp_path):
    class Autre(BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(200)
            self.send_header('Content-Length', '2')
            self.end_headers()
            self.wfile.write(b'{}')

        def log_message(self, *a):
            pass
    s = ThreadingHTTPServer(('127.0.0.1', 0), Autre)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    os.makedirs(tmp_path / 'donnees' / 'lanceur')
    (tmp_path / 'donnees' / 'lanceur' / 'ouvert.json').write_text(json.dumps({'port': s.server_address[1], 'cle': 'ancienne'}))
    try:
        with Programme(tmp_path, {}) as p:
            assert p.pret()['agent']['phase'] == 'absent'
            r = subprocess.run([sys.executable, '-B', PROGRAMME, '--sans-fenetre', '--donnees', str(tmp_path / 'donnees'), '--edition', str(tmp_path / 'aucune')], capture_output=True, text=True, timeout=20, env=environnement(tmp_path))
            assert r.returncode == 0 and r.stdout == '' and '?billet=' in p.p.stdout.readline()                # le vrai, lui, est reconnu, et rouvre sa fenêtre
    finally:
        s.shutdown()


# ================================================================ 8. la fenêtre parle le moins possible à l'éditeur du navigateur
def test_la_fenetre_est_discrete(tmp_path, monkeypatch):
    vus = []
    monkeypatch.setattr(la, 'navigateur', lambda: 'un-navigateur')
    monkeypatch.setattr(la.subprocess, 'Popen', lambda c, **k: vus.append(c))
    s = la.Serveur(ouvrir(tmp_path, jusque=None))
    s.ouvrir()
    s.server_close()
    assert {'--disable-background-networking', '--disable-component-update', '--disable-sync', '--no-pings'} <= set(vus[0]) and any(x.startswith('--user-data-dir=' + str(tmp_path)) for x in vus[0])


# ================================================================ 9. rien sur la personne qui a fait le lanceur
def test_les_equivalences_ne_disent_rien_d_un_compte():
    o = json.load(open(os.path.join(base.LANCEUR, 'equivalences.json'), encoding='utf-8'))
    assert 'offre_mesuree' not in o and set(o) == {'lire', 'fait_le', 'compter', 'compter_dit', 'dollars_par_million', 'dollars_dit', 'offres', 'sources'}, sorted(o)

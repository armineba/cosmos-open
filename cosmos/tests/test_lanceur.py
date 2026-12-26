# -*- coding: utf-8 -*-
"""Le lanceur (cosmos/lanceur/) : lire une édition sans numpy, refuser proprement une édition fausse, reprendre un chargement, et ne répondre qu'à sa fenêtre.

L'édition d'essai est fabriquée ici, d'après cosmos/FORMAT.md seulement : la même fabrique fait des éditions justes et des éditions qui mentent avec de bonnes
empreintes. Les agents et GitHub sont faux (lanceur/essais/faux.py) : ni compte, ni jeton, ni réseau. L'écran a son essai à lui, dans un vrai navigateur :
cosmos/lanceur/essais/navigateur.js."""
import hashlib
import http.client
import json
import os
import random
import re
import socket
import subprocess
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from reseau_ferme import reseau_ferme  # noqa: F401

ICI = os.path.dirname(os.path.abspath(__file__))
LANCEUR = os.path.join(os.path.dirname(ICI), 'lanceur')
sys.path[:0] = [LANCEUR, os.path.join(LANCEUR, 'essais')]
import agents  # noqa: E402
import ciel  # noqa: E402
import edition as ed  # noqa: E402
import faux  # noqa: E402
import lanceur as la  # noqa: E402

P = ed.P
TAILLES = {'u8': 1, 'u16': 2, 'u32': 4, 'u64': 8}
COURT = lambda o: hashlib.sha256(o).digest()[:16]


# ================================================================ une fabrique d'éditions
def plans(x, o):
    return b''.join(bytes(v >> 8 * i & 255 for v in x) for i in range(o))


def ecarts(x, o):
    return [(v - (x[i - 1] if i else 0)) % (1 << 8 * o) for i, v in enumerate(x)]


def bloc(champs, colonnes):
    brut = b''
    for c, x in zip(champs, colonnes):
        _, t, *code = c.split(':')
        if t == 'texte':
            brut += plans([0 if v is None else len(v) + 1 for v in x], 4) + b''.join(v or b'' for v in x)
        elif code == ['liste']:
            v = sorted(set(x))
            brut += plans([len(v)], 4) + plans(ecarts(v, TAILLES[t]), TAILLES[t]) + plans([v.index(y) for y in x], 2)
        else:
            brut += plans(ecarts(x, TAILLES[t]) if code else x, TAILLES[t])
    return comprime(brut)


def comprime(brut):
    z = zlib.compressobj(9, zlib.DEFLATED, -15)
    return z.compress(brut) + z.flush()


def monde(n=300, graine=1):
    """Les colonnes d'un petit monde : {table: (base, lignes par bloc, champs, colonnes)}."""
    h = random.Random(graine)
    dirs = []
    for _ in range(n):
        v = [h.gauss(0, 1) for _ in range(3)]
        m = sum(x * x for x in v) ** .5
        dirs += [round(x / m * 32767) % 65536 for x in v]
    themes = json.dumps({'noms': [None, 'Vent', 'Marées'], 'ids': [None, 'T1', 'T2']}, ensure_ascii=False).encode()
    return {
        'publications': (1, 128, ['annee:u16', 'cites:u32'], [[h.choice([0, 1850, 1999, 2026, 2200]) for _ in range(n)], [h.randrange(1 << 20) for _ in range(n)]]),
        'numeros': (0, 16, ['numero:u64'], [[h.randrange(1, 1 << 36) for _ in range(n)]]),
        'titres': (0, 8, ['titre:texte'], [[None if i % 50 == 7 else ('Titre\tnuméro\n%d' % i).encode() for i in range(n)]]),
        'themes': (1, 4, ['cle:texte', 'nom:texte', 'sous_champ:texte', 'champ:texte'], [[b'T1', b'T2'], [b'Vent', b'Mar'], [b'Air', b'Eau'], [b'Energy', b'Energy']]),
        'listes': (0, 50, ['rang:u32:ecarts', 'quoi:u32:liste'], [sorted(h.randrange(1 << 32) for _ in range(120)), [h.choice([5, 1 << 31, 77]) for _ in range(120)]]),
        'pieces': (1, 8, ['nom:texte', 'octets:u32'], [[b'a.npz', b'themes.json'], [3, len(themes)]]),
        'pieces_octets': (1, 64, ['octet:u8'], [list(b'xyz' + themes)]),
        'reperes': (0, 100, ['d:u16', 'cat:u8', 'richesse:u8', 'type:u8', 'theme:u16', 'exemplaires:u32'],
                    [[h.randrange(65536) for _ in range(n)], [h.randrange(8) for _ in range(n)], [0] * n, [h.randrange(25) for _ in range(n)], [h.randrange(3) for _ in range(n)], [h.randrange(9) for _ in range(n)]]),
        'directions': (0, 96, ['axe:u16'], [dirs])}


def fabriquer(dossier, tables, nom='petite', lots=('socle',), changer=lambda quoi, x: x):
    """Écrit une édition. changer(('bloc', table, rang) | ('page', table) | ('racine',), octets) : pour mentir, avec des empreintes justes."""
    os.makedirs(dossier, exist_ok=True)
    fichiers, lignes_t, pages, index = [], [], [], b''
    for t, (base, par, champs, colonnes) in tables.items():
        nb, blocs = len(colonnes[0]), []
        for b, a in enumerate(range(0, nb, par)):
            blocs.append(changer(('bloc', t, b), bloc(champs, [c[a:a + par] for c in colonnes])))
        corps = b''.join(blocs)
        fichiers.append((t + '_00.bin', corps))
        lignes_t.append('table %s %d %d %d %d %d %d %s' % (t, base, nb, par, len(blocs), len(pages), len(index), ' '.join(champs)))
        debut = 0
        for p in range(0, len(blocs), 256):
            q = blocs[p:p + 256]
            page = changer(('page', t), (len(fichiers) + 1).to_bytes(4, 'little') + debut.to_bytes(8, 'little') + b''.join(len(x).to_bytes(4, 'little') for x in q) + b''.join(map(COURT, q)))
            debut += sum(map(len, q))
            index, pages = index + page, pages + [COURT(page).hex()]
    fichiers.insert(0, ('table_socle.bin', index))
    lignes = ['cosmos-edition 2', 'nom ' + nom, 'lot socle', 'valeur publications %d' % len(tables['publications'][3][0])]
    lignes += ['fichier %d %s %d %s' % (i + 1, n, len(o), hashlib.sha256(o).hexdigest()) for i, (n, o) in enumerate(fichiers)] + lignes_t + ['page ' + p for p in pages]
    racine = changer(('racine',), ('\n'.join(lignes) + '\n').encode())
    for n, o in fichiers + [('racine.txt', racine)]:
        with open(os.path.join(dossier, n), 'wb') as f:
            f.write(o)
    return str(dossier)


@pytest.fixture(scope='module')
def juste(tmp_path_factory):
    return fabriquer(tmp_path_factory.mktemp('edition') / 'juste', monde())


@pytest.fixture(autouse=True)
def sans_agent(monkeypatch, tmp_path):
    """Aucun vrai agent, aucun vrai GitHub, aucune clé : le chemin des programmes ne contient que ce que l'essai y met. Ni la vraie édition : publiée, un essai irait la chercher."""
    monkeypatch.setattr(la, 'EPINGLE', str(tmp_path / 'aucune.json'))
    monkeypatch.setenv('PATH', str(tmp_path / 'faux'))
    monkeypatch.setenv('COSMOS_LOCAUX', '')
    for x in [x for x in os.environ if x in agents.TOUTES_LES_CLES or agents.DETOUR.fullmatch(x)]:
        monkeypatch.delenv(x)
    monkeypatch.setattr(P, 'note', lambda *a: None)
    yield
    au_repos()


def au_repos(secondes=10):
    """Après une session, le lanceur relit l'agent dans son coin. Un essai qui n'attend pas le lit à moitié ; fini, il lui rendrait le chemin de la machine, et le vrai agent."""
    fin = time.monotonic() + secondes
    for f in [f for f in threading.enumerate() if '(_proteger)' in f.name]:
        f.join(max(0, fin - time.monotonic()))


def lier(lien, vers):
    """Un dossier qui en est un autre : ce que chaque système permet sans droits, une jonction sous Windows, un lien symbolique ailleurs."""
    if sys.platform == 'win32':
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(lien), str(vers)], check=True, capture_output=True)
    else:
        os.symlink(str(vers), str(lien), target_is_directory=True)


def ouvrir(tmp_path, origine=None, empreinte=None, jusque=('pret', 'refus', 'absent')):
    L = la.Lanceur(str(tmp_path / 'donnees'), origine, empreinte)
    if jusque:
        L.preparer()
        assert L.etat['cosmos']['phase'] in jusque, L.etat['cosmos']
    return L


# ================================================================ lire
def test_le_decodeur_rend_ce_qui_a_ete_ecrit(juste):
    r = ed.controler(juste)
    L = ed.Lecteur(juste, r)
    for t, (_, _, champs, colonnes) in monde().items():
        assert [list(x) for x in L.colonnes(t).values()] == [list(c) for c in colonnes], t


def test_le_decodeur_est_celui_de_portable(juste):
    """Valeur par valeur contre le lecteur de référence, sur la petite édition et sur celle que donne COSMOS_EDITION_ESSAI."""
    np = pytest.importorskip('numpy')
    for d in filter(None, (juste, os.environ.get('COSMOS_EDITION_ESSAI'))):
        r = ed.controler(d)
        moi, lui = ed.Lecteur(d, r), P.Lecteur(d)
        for t in r.tables.values():
            for b in range(t.blocs):
                for c, x, y in zip(t.champs, moi.bloc(t.nom, b), lui.lire([(t.nom, [b])])[0][b]):
                    if c[1] == 'texte':
                        assert [0 if z is None else len(z) + 1 for z in x] == y[0].tolist() and b''.join(z or b'' for z in x) == bytes(y[1])
                    else:
                        assert np.array_equal(np.array(x), y), (t.nom, b, c)


def test_les_cellules_sont_celles_de_la_carte():
    np = pytest.importorskip('numpy')
    outils = pytest.importorskip('outils')
    h = np.random.default_rng(3)
    D = h.normal(size=(4000, 3))
    D[:6] = [[1, 0, 0], [0, -1, 0], [0, 0, 1], [1, 1, 1], [-1, 1, -1], [0, 1, 1]]
    D /= np.linalg.norm(D, axis=1)[:, None]
    d = np.concatenate([[0, 1, 1, 0, .5, .0625], h.random(3994)])
    assert [ciel.cellule(*map(float, x), float(y)) for x, y in zip(D, d)] == outils.cellules(D, d).tolist()


# ================================================================ une édition qui ment
def refusee(tmp_path, dossier, code=None, **k):
    L = ouvrir(tmp_path, dossier, **k)
    c = L.etat['cosmos']
    assert c['phase'] == 'refus' and (code is None or c['code'] in (code if isinstance(code, tuple) else (code,))), c
    assert L.ciel is None and not re.search(r'(?<![A-Za-z])[A-Za-z]:[\\/]|Traceback', c['detail']) and tmp_path.parts[1] not in c['detail'], c
    return c


@pytest.mark.parametrize('faute', ['retourner', 'couper', 'allonger', 'retirer'])
def test_un_fichier_abime(tmp_path, juste, faute):
    for i, nom in enumerate(sorted(os.listdir(juste))):
        d = tmp_path / ('e%d' % i)
        d.mkdir()
        for f in os.listdir(juste):
            o = open(os.path.join(juste, f), 'rb').read()
            if f == nom:
                if faute == 'retirer':
                    continue
                m = len(o) // 2
                o = {'retourner': o[:m] + bytes([o[m] ^ 1]) + o[m + 1:], 'couper': o[:m], 'allonger': o + b'x'}[faute]
            (d / f).write_bytes(o)
        if nom == 'racine.txt' and faute == 'retourner':       # une racine changée peut rester lisible : c'est l'empreinte attendue qui la refuse
            refusee(tmp_path / ('l%d' % i), str(d), empreinte=P.empreinte_fichier(os.path.join(juste, 'racine.txt'))[:32])
        elif faute == 'allonger' and nom != 'racine.txt':      # on ne prend que les octets annoncés : ce qui dépasse n'arrive jamais
            assert ouvrir(tmp_path / ('l%d' % i), str(d)).etat['cosmos']['phase'] == 'pret'
        else:
            c = refusee(tmp_path / ('l%d' % i), str(d), ('empreinte', 'incomplete', 'illisible'))
            if faute == 'retourner' and nom != 'racine.txt':   # vu en comparant le fichier entier, avant d'en lire un seul bloc
                assert c['code'] == 'empreinte' and nom + ' : empreinte différente' in c['detail'], c


def avec(table, **quoi):
    """Le petit monde, avec une table changée : base, par, champs ou colonnes."""
    m = monde()
    base, par, champs, colonnes = m[table]
    m[table] = (quoi.get('base', base), quoi.get('par', par), quoi.get('champs', champs), quoi.get('colonnes', colonnes))
    return m


def colonne(table, i, f):
    c = [list(x) for x in monde()[table][3]]
    c[i] = f(c[i])
    return avec(table, colonnes=c)


def _page_d_ailleurs():
    """Les mêmes octets, avec les bonnes empreintes, mais rangés sous le nom d'une autre table : FORMAT.md, partie 2."""
    m = dict(monde(), copie=monde()['directions'])
    return m, lambda q, x: (list(m).index('copie') + 2).to_bytes(4, 'little') + x[4:] if q == ('page', 'directions') else x


BOMBE = comprime(bytes(40_000_000))
MENSONGES = {
    'constellation hors de sa liste': lambda: (colonne('reperes', 1, lambda x: [9] + x[1:]), None),
    'thème hors de sa liste': lambda: (colonne('reperes', 4, lambda x: [60000] + x[1:]), None),
    'moins de directions que de publications': lambda: (avec('directions', colonnes=[monde()['directions'][3][0][:-3]]), None),
    'plus de repères que de publications': lambda: (avec('reperes', colonnes=[x + x[:1] for x in monde()['reperes'][3]]), None),
    'une colonne absente': lambda: (avec('reperes', champs=['d:u16', 'cat:u8', 'autre:u8', 'type:u8', 'sujet:u16', 'exemplaires:u32']), None),
    'un petit fichier annoncé et absent': lambda: (avec('pieces', colonnes=[[b'a.npz'], [3]]), None),
    'pièce qui n\'est pas du JSON': lambda: (avec('pieces_octets', colonnes=[list(b'xyz' + b'{' * 40)]), None),
    'pièce faite de crochets': lambda: ({**avec('pieces_octets', colonnes=[list(b'xyz' + b'[' * 200_000)], par=16384), 'pieces': (1, 8, ['nom:texte', 'octets:u32'], [[b'a.npz', b'themes.json'], [3, 200_000]])}, None),
    'thèmes qui ne sont pas une liste': lambda: (avec('pieces_octets', colonnes=[list(b'xyz' + b'{"noms": 3, "ids": 4}'.ljust(60))]), None),
    'bloc qui gonfle': lambda: (monde(), lambda q, x: BOMBE if q == ('bloc', 'directions', 0) else x),
    'bloc coupé': lambda: (monde(), lambda q, x: x[:-1] if q == ('bloc', 'reperes', 1) else x),
    'bloc suivi d\'autre chose': lambda: (monde(), lambda q, x: x + b'\0' if q == ('bloc', 'themes', 0) else x),
    'bloc trop court': lambda: (monde(), lambda q, x: comprime(b'\0\1') if q[:2] == ('bloc', 'numeros') else x),
    'bloc trop long': lambda: (monde(), lambda q, x: comprime(bytes(16 * 8 + 1)) if q == ('bloc', 'numeros', 0) else x),
    'texte qui dépasse': lambda: (monde(), lambda q, x: comprime(b'\xff' * 32) if q == ('bloc', 'themes', 0) else x),
    'texte qui n\'est pas de l\'UTF-8': lambda: (colonne('themes', 1, lambda x: [b'Vent\xff'] + x[1:]), None),
    'signe coupé entre deux textes': lambda: (colonne('themes', 1, lambda x: [b'Mar\xc3', b'\xa9es']), None),
    'page vers le fichier d\'une autre table': _page_d_ailleurs,
    'page vers un fichier inconnu': lambda: (monde(), lambda q, x: b'\xff' * 4 + x[4:] if q == ('page', 'directions') else x),
    'page vers la fin d\'un fichier': lambda: (monde(), lambda q, x: x[:4] + b'\xff' * 7 + b'\0' + x[12:] if q == ('page', 'directions') else x),
    'page trop courte': lambda: (monde(), lambda q, x: x[:20] if q == ('page', 'directions') else x),
    'table démesurée': lambda: (monde(), lambda q, x: x.replace(b'table directions 0 900 96', b'table directions 0 900 90000000') if q == ('racine',) else x),
    'nombre géant': lambda: (monde(), lambda q, x: re.sub(rb'table directions 0 900 96 10', b'table directions 0 90000000000 9000000000 10', x) if q == ('racine',) else x),
    'nombre négatif': lambda: (monde(), lambda q, x: x.replace(b'table directions 0 900 96 10', b'table directions 0 -900 96 -9') if q == ('racine',) else x),
    'fichier hors du dossier': lambda: (monde(), lambda q, x: x.replace(b'directions_00.bin', b'../directions.bin') if q == ('racine',) else x),
    'fichier de Windows': lambda: (monde(), lambda q, x: x.replace(b' directions_00.bin', b' nul.bin') if q == ('racine',) else x),
    'racine vide': lambda: (monde(), lambda q, x: b'' if q == ('racine',) else x),
    'racine en octets': lambda: (monde(), lambda q, x: bytes(range(256)) if q == ('racine',) else x),
}


@pytest.mark.parametrize('quoi', MENSONGES)
def test_un_mensonge_bien_signe(tmp_path, quoi):
    tables, changer = MENSONGES[quoi]()
    c = refusee(tmp_path, fabriquer(tmp_path / 'e', tables, **({'changer': changer} if changer else {})))
    assert c['code'] in ('illisible', 'incomplete', 'empreinte', 'sans_table', 'trop_grande'), c


def test_un_bloc_faux_decouvert_plus_tard(tmp_path):
    """Les titres ne sont lus qu'à la demande : un bloc faux y est découvert quand la carte le demande, et l'accueil le dit."""
    d = fabriquer(tmp_path / 'e', monde(), changer=lambda q, x: x[:-2] if q[:2] == ('bloc', 'titres') else x)
    with Fenetre(ouvrir(tmp_path, d)) as f:
        assert f.carte('tuiles/oa/textes.bin', Range='bytes=0-2047')[0] == 500
        assert f.L.etat['cosmos']['phase'] == 'refus' and f.L.etat['cosmos']['code'] == 'illisible'


def test_la_petite_base_est_relue_en_entier(tmp_path, juste):
    """Avant tout affichage, et fichier par fichier : la lecture des blocs, elle, ne vérifie que ce que la carte demande."""
    r = P.Racine(open(os.path.join(juste, 'racine.txt'), 'rb').read())
    for k in r.de_la_base():
        f = os.path.join(juste, r.fichiers[k][0])
        vrai = open(f, 'rb').read()
        d = tmp_path / str(k)
        d.mkdir()
        for x in os.listdir(juste):
            (d / x).write_bytes(open(os.path.join(juste, x), 'rb').read() if x != r.fichiers[k][0] else vrai[:-1] + bytes([vrai[-1] ^ 1]))
        with pytest.raises(ed.Refus) as e:
            ed.controler(str(d))
        assert e.value.code == 'empreinte' and r.fichiers[k][0] in e.value.detail


def test_un_bloc_change_apres_l_ouverture(tmp_path, juste):
    """Chaque bloc est comparé à son empreinte quand on le lit : pour une édition lue de loin, c'est la seule barrière."""
    with Fenetre(ouvrir(tmp_path, juste)) as f:
        s = f.L.ciel.lecteur.source
        vrai = s.lire
        s.lire = lambda *a: (lambda o: o[:-1] + bytes([o[-1] ^ 1]))(bytes(vrai(*a)))
        assert f.carte('tuiles/oa/textes.bin', Range='bytes=0-2047')[0] == 500
        assert f.L.etat['cosmos']['phase'] == 'refus' and f.L.etat['cosmos']['code'] == 'empreinte'


def test_la_carte_ne_lit_pas_les_brouillons(f, tmp_path, monkeypatch):
    """La carte montre des textes venus du monde : elle ne doit pas pouvoir lire ce que la personne n'a montré à personne."""
    for x in ('problematiques/p1.md', 'suivi/p1/controle-1.md', 'brouillon/sujets/p2.md', 'essaim-1/a/fiche.md', 'README.md'):
        (tmp_path / 'depot' / 'wiki' / x).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / 'depot' / 'wiki' / x).write_text('x')
    monkeypatch.setattr(la, 'DEPOT', str(tmp_path / 'depot'))
    assert [f.carte('wiki/' + x)[0] for x in ('problematiques/p1.md', 'suivi/p1/controle-1.md', 'brouillon/sujets/p2.md', 'essaim-1/a/fiche.md', 'README.md')] == [200, 200, 404, 404, 404]


def test_la_carte_ne_suit_pas_un_lien_hors_du_wiki(f, tmp_path, monkeypatch):
    """Un lien posé dans wiki/ ferait servir n'importe quel dossier."""
    wiki = tmp_path / 'depot' / 'wiki'
    for x in (wiki / 'problematiques', tmp_path / 'ailleurs'):
        x.mkdir(parents=True)
        (x / 'a.md').write_text('x')
    lier(wiki / 'problematiques' / 'lien', tmp_path / 'ailleurs')
    monkeypatch.setattr(la, 'DEPOT', str(tmp_path / 'depot'))
    assert f.carte('wiki/problematiques/a.md')[0] == 200 and f.carte('wiki/problematiques/lien/a.md')[0] == 404


# ================================================================ charger, couper, reprendre
class Depot:
    """Un dépôt de fichiers en ligne, sur cette machine : sert des plages, et tombe en panne à la demande."""

    def __init__(self, dossier):
        depot = self
        self.servis, self.panne, self.lent, self.demandes, self.signe, self.renvois = 0, None, 0, [], None, {}

        class R(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def do_GET(self):
                nom, _, cle = self.path[1:].partition('?cle=')
                if depot.signe:                                # comme un hébergeur : chaque fichier renvoie vers une adresse signée, qui ne sert que « signe » fois
                    if not cle:
                        cle = '%s-%d' % (nom, len(depot.renvois))
                        depot.renvois[cle] = depot.signe
                        self.send_response(302)
                        self.send_header('Location', '/%s?cle=%s' % (nom, cle))
                        self.send_header('Content-Length', '0')
                        return self.end_headers()
                    depot.renvois[cle] -= 1
                    if depot.renvois[cle] < 0:
                        self.send_response(403)
                        self.send_header('Content-Length', '0')
                        return self.end_headers()
                depot.demandes.append((nom, dict(self.headers)))
                if depot.panne:
                    p = depot.panne(nom)
                    if p == 'couper':
                        self.close_connection = True
                        return self.connection.close()
                    if p:
                        self.send_response(p)
                        self.send_header('Content-Length', '0')
                        return self.end_headers()
                o = open(os.path.join(dossier, nom), 'rb').read()
                a, b = map(int, self.headers['Range'][6:].split('-'))
                time.sleep(depot.lent)
                depot.servis += b + 1 - a
                self.send_response(206)
                self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, b, len(o)))
                self.send_header('Content-Length', str(b + 1 - a))
                self.end_headers()
                self.wfile.write(o[a:b + 1])
        self.s = ThreadingHTTPServer(('127.0.0.1', 0), R)
        self.s.daemon_threads, self.s.handle_error = True, lambda *a: None
        self.adresse = 'http://127.0.0.1:%d/' % self.s.server_address[1]
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.s.shutdown()
        self.s.server_close()                                  # un port resté ouvert sans personne derrière : une demande tardive attendait 60 secondes, trois fois


@pytest.fixture
def petits_morceaux(monkeypatch):
    """Des plages de 500 octets : un petit fichier se charge en plusieurs fois, comme un gros."""
    monkeypatch.setattr(P, 'PLAGE_MAX', 500)
    monkeypatch.setattr(P.time, 'sleep', lambda s: None if s < 5 else (_ for _ in ()).throw(AssertionError('attente trop longue')))


def test_charger_de_loin_puis_lire_de_loin(tmp_path, juste, petits_morceaux):
    with Depot(juste) as d:
        e = P.empreinte_fichier(os.path.join(juste, 'racine.txt'))[:32]
        vus = []
        L = ouvrir(tmp_path, d.adresse, e, jusque=None)
        vrai = L.poser
        L.poser = lambda *a, **k: (vus.append(k), vrai(*a, **k))
        L.preparer()
        assert L.etat['cosmos']['phase'] == 'pret' and L.etat['cosmos']['empreinte'] == e
        total = next(k['total'] for k in vus if k.get('total'))
        faits = [k['fait'] for k in vus[:[k.get('phase') for k in vus].index('controle')] if 'fait' in k]
        assert faits == sorted(faits) and 0 < total < 10_000 and max(faits) <= total + 60_000
        ici = os.listdir(os.path.join(L.editions, 'petite'))
        assert 'publications_00.bin' in ici and 'titres_00.bin' not in ici       # la petite base seulement ; les titres viendront à la demande
        assert L.ciel.texte(0).decode().split('\t')[0].startswith('Titre num') or L.ciel.ordre[0] % 50 == 7
        assert {tuple(sorted(h)) for _, h in d.demandes} <= {('Accept-Encoding', 'Host', 'Range', 'User-Agent')} and {h['User-Agent'] for _, h in d.demandes} == {ed.P.CLIENT}


def test_des_adresses_signees_qui_expirent(tmp_path, juste, petits_morceaux):
    """Un hébergeur renvoie chaque fichier vers une adresse signée, qui expire en route : elle est redemandée, réutilisée tant qu'elle marche, et jamais écrite."""
    with Depot(juste) as d:
        d.signe = 6
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        assert L.ciel.texte(0) and L.ciel.texte(200)
        assert len(d.demandes) / 6 <= len(d.renvois) < len(d.demandes) / 2
        for ici, _, l in os.walk(tmp_path / 'donnees'):
            for f in l:
                assert b'cle=' not in open(os.path.join(ici, f), 'rb').read(), f
        d.panne = lambda nom: 403                              # et si le refus dure : une panne qui se dit, sans l'adresse signée
        d.renvois.clear()
        L2 = ouvrir(tmp_path / 'b', d.adresse, jusque=('refus',))
        assert L2.etat['cosmos']['code'] == 'depot' and 'cle=' not in json.dumps(L2.etat)


def test_coupure_puis_reprise(tmp_path, juste, petits_morceaux):
    base = {k: v for k, v in monde(3000).items()}
    grosse = fabriquer(tmp_path / 'grosse', base)
    with Depot(grosse) as d:
        reste = [12]

        def panne(nom):
            reste[0] -= nom != 'racine.txt'
            return 'couper' if reste[0] < 0 else None
        d.panne = panne
        L = ouvrir(tmp_path, d.adresse)
        assert (L.etat['cosmos']['phase'], L.etat['cosmos']['code']) == ('refus', 'reseau')
        d.panne, avant = None, d.servis
        L.preparer()
        assert L.etat['cosmos']['phase'] == 'pret'
        entiere = sum(os.path.getsize(os.path.join(grosse, f)) for f in os.listdir(grosse) if f.startswith(('table', 'publi', 'themes', 'pieces')))
        assert d.servis - avant < entiere + 100_000 and avant > 3000 and not [f for f in os.listdir(os.path.join(L.editions, 'petite')) if f.endswith(('.recu', '.verrou'))]


def test_pause_puis_reprise(tmp_path, juste, petits_morceaux):
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=None)
        d.panne = lambda nom: L.pause.set() if nom == 'table_socle.bin' else None
        L.preparer()
        assert L.etat['cosmos'] == {'phase': 'pause'}
        d.panne = None
        L.preparer()
        assert L.etat['cosmos']['phase'] == 'pret'


@pytest.mark.parametrize('panne, code', [(404, 'depot'), (403, 'depot'), (429, 'attendre'), (500, 'reseau'), (200, 'depot'), ('couper', 'reseau')])
def test_un_site_en_panne(tmp_path, juste, petits_morceaux, panne, code):
    with Depot(juste) as d:
        d.panne = lambda nom: panne
        assert refusee(tmp_path, d.adresse)['code'] == code


def test_pas_de_reseau(tmp_path, petits_morceaux):
    s = socket.socket()
    s.bind(('127.0.0.1', 0))                                    # un port où personne n'écoute
    assert refusee(tmp_path, 'http://127.0.0.1:%d/' % s.getsockname()[1])['code'] == 'reseau'
    s.close()
    assert refusee(tmp_path / 'b', 'http://exemple.org/cosmos')['code'] == 'depot'                          # ni en clair vers l'extérieur, ni par un fichier
    assert refusee(tmp_path / 'c', 'file:///etc/passwd')['code'] in ('depot', 'reseau', 'illisible')


@pytest.mark.parametrize('texte, propre', [('il manque x dans C:\\Users\\Jeanne Martin\\mes choses\\x.bin', 'il manque x dans …/x.bin'), ('{"erreur": "vu /home/jeanne martin/cosmos/x.bin ici"}', 'vu …/x.bin ici'),
                                          ('https://exemple.org/a/b.bin refuse', 'https://exemple.org/a/b.bin refuse'), ('D:/a/b', '…'), ("[WinError 5] Accès refusé: 'C:\\\\Users\\\\Jeanne Martin'", '[WinError 5] Accès refusé: \'…'),
                                          ("Permission denied: '\\\\\\\\NAS\\\\jeanne\\\\cosmos\\\\x.bin'", "Permission denied: '…/x.bin'"), (r'\\NAS\jeanne martin\cosmos\x.bin', '…/x.bin'), ("Permission denied: '/home/jeanne'", "Permission denied: '…"),
                                          ('refus de https://jeanne:motdepasse@exemple.org/a/b.bin', 'refus de https://exemple.org/a/b.bin'), (r"'C:\Users\L'Abbé\a.bin' -> 'D:\jeanne\b.bin'", "'…/a.bin' -> '…/b.bin'"), ('C:/Users/jeanne.martin', '…'),
                                          (r'copie de C:\Users\jeanne\a.txt vers D:\jeanne\b.txt, puis E:/jeanne', 'copie de …/a.txt vers …/b.txt, puis …'), (r"'\\NAS\jeanne\a.txt' et 'C:\Users\jeanne\x y\z'", "'…/a.txt' et '…")])
def test_le_detail_ne_dit_rien_de_la_machine(texte, propre):
    assert ed.refus(SystemExit(texte)).detail == propre


COUPE = 'titres_00.bin est coupé là d\'où il vient : 5 octets sur 9. La même commande reprendra ici.'


@pytest.mark.parametrize('erreur, code', [
    (SystemExit(json.dumps({'erreur': COUPE}, ensure_ascii=False)), 'incomplete'), (P.InstallationImpossible('panne', COUPE), 'incomplete'),
    (P.InstallationImpossible('place', 'il faut 5.6 Go, il reste 1.2 Go sur ce disque : rien n\'a été téléchargé', 5_600_000_000, 1_200_000_000), 'disque'),
    (P.InstallationImpossible('édition', 'racine.txt trop grosse : ce n\'est pas une édition du cosmos. Rien n\'a été installé.'), 'illisible'),
    (P.InstallationImpossible('édition', 'empreinte différente de celle attendue : ce dépôt contient une autre édition (ab). Rien n\'a été installé.'), 'autre'),
    (P.InstallationImpossible('édition', 'édition refusée : racine incomplète. Rien n\'a été installé.'), 'illisible'),
    (P.InstallationImpossible('déjà', 'une autre édition « petite » est déjà dans E:\\x : la déplacer d\'abord. Rien n\'a été installé.'), 'deja'),
    (P.InstallationImpossible('demande', 'un dossier ne se lit pas de loin : ajouter --tout'), 'incomplete')])
def test_les_pannes_de_portable_se_reconnaissent(erreur, code):
    r = ed.refus(erreur)
    assert r.code == code and r.nombres == {'disque': {'faut': 5.6, 'reste': 1.2}, 'deja': {'nom': 'petite'}}.get(code, {})


def test_disque_plein(tmp_path, juste, monkeypatch, petits_morceaux):
    monkeypatch.setattr(P.shutil, 'disk_usage', lambda d: type('D', (), {'free': 5})())
    with Depot(juste) as d:
        c = refusee(tmp_path, d.adresse, 'disque')
        assert 'faut' in c and 'reste' in c and not [f for f in os.listdir(tmp_path / 'donnees' / 'portable' / 'petite') if f.endswith('.bin')]


def test_un_fichier_change_en_route_puis_repris(tmp_path, juste, petits_morceaux):
    """Un fichier faux sur le disque : refusé, mis de côté, redemandé ; les autres ne sont pas rechargés."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse)
        L.rendre_les_fichiers()
        f = os.path.join(L.editions, 'petite', 'publications_00.bin')
        with open(f, 'rb') as x:
            o = x.read()
        with open(f, 'wb') as x:
            x.write(o[:-1] + bytes([o[-1] ^ 1]))
        L.preparer()
        assert (L.etat['cosmos']['phase'], L.etat['cosmos']['code'], L.etat['cosmos']['abime']) == ('refus', 'empreinte', True)
        d.demandes.clear()
        L.reparer()
        assert L.etat['cosmos']['phase'] == 'pret' and open(f, 'rb').read() == o and os.path.exists(f + '.ecarte')
        assert not {n for n, _ in d.demandes} & {'table_socle.bin', 'pieces_octets_00.bin'}


def test_une_autre_edition_que_celle_attendue(tmp_path, juste):
    assert refusee(tmp_path, juste, 'autre', empreinte='0' * 32)
    assert not os.path.exists(tmp_path / 'donnees' / 'portable' / 'petite' / 'racine.txt')


def test_sans_edition_en_ligne(tmp_path):
    L = ouvrir(tmp_path)
    assert L.etat['cosmos'] == {'phase': 'absent'}
    with Fenetre(L) as f:                                      # la carte s'ouvre quand même, sur les sujets du wiki
        assert json.loads(f.carte('tuiles/carte.json')[1])['vide'] is True and f.carte('wiki/index.json')[0] == 200


# ================================================================ la porte : qui a le droit de parler au lanceur
class Fenetre:
    """Le serveur du lanceur, et une fenêtre entrée avec son billet."""

    def __init__(self, L):
        self.L, self.s = L, la.Serveur(L, False)
        self.port = self.s.server_address[1]
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.jeton = json.loads(self.demander('POST', '/api/entrer', json.dumps({'billet': L.billet()}), Content_Type='application/json')[1])['jeton']

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.L.arreter()
        self.s.shutdown()

    def demander(self, methode, chemin, corps=None, **entetes):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        c.request(methode, chemin, body=corps, headers={k.replace('_', '-'): v for k, v in entetes.items()})
        r = c.getresponse()
        o = r.read(), dict(r.getheaders())
        c.close()
        return r.status, *o

    def agir(self, o, **k):
        return self.demander('POST', '/api/agir', o if isinstance(o, (str, bytes)) else json.dumps(o), **{'Content_Type': 'application/json', 'X_Cosmos_Jeton': self.jeton, **k})

    def carte(self, nom, corps=None, **k):
        return self.demander('POST' if corps is not None else 'GET', self.L.etat['carte'] + nom, corps, **k)

    def brut(self, texte):
        with socket.create_connection(('127.0.0.1', self.port), timeout=10) as s:
            s.sendall(texte if isinstance(texte, bytes) else texte.encode('latin-1'))
            s.shutdown(socket.SHUT_WR)
            r = b''
            while x := s.recv(65536):
                r += x
        return r


@pytest.fixture(scope='module')
def f(tmp_path_factory, juste):
    d = tmp_path_factory.mktemp('fenetre')
    L = la.Lanceur(str(d / 'donnees'), juste)
    L.preparer()
    with Fenetre(L) as x:
        yield x


def test_n_ecoute_que_cette_machine(f):
    assert f.s.server_address[0] == '127.0.0.1' and f.s.socket.getsockname()[0] == '127.0.0.1'


def test_le_jeton_et_le_billet(f):
    entrer = lambda b: f.demander('POST', '/api/entrer', json.dumps({'billet': b}), Content_Type='application/json')
    b = f.L.billet()
    assert entrer(b)[0] == 200 and entrer(b)[0] == 401          # une fois, pas deux
    f.L.billets['vieux'] = time.monotonic() - 1
    for faux_billet in ('vieux', '', None, 3, [], {}, 'x' * 50):
        assert entrer(faux_billet)[0] == 401
    for jeton in ({}, {'X_Cosmos_Jeton': ''}, {'X_Cosmos_Jeton': 'x'}, {'X_Cosmos_Jeton': f.jeton[:-1]}, {'X_Cosmos_Jeton': f.jeton + 'a'}, {'X_Cosmos_Jeton': '\xe9'}, {'Cookie': 'jeton=' + f.jeton}):
        for chemin in ('/api/etat', '/api/ciel', '/api/etat?jeton=' + f.jeton):
            assert f.demander('GET', chemin, **jeton)[0] == 401
    for chemin in ('/', '/lanceur.js', '/mots.js', '/pixels.js', '/lanceur.css'):
        code, corps, _ = f.demander('GET', chemin)
        assert code == 200 and not any(x.encode() in corps for x in (f.jeton, f.L.cle_carte, f.L.cle_ici))


@pytest.mark.parametrize('jeton', [None, '', 'x', 'presque', 'un de trop', 'celui de la carte'])
def test_sans_le_jeton_rien_n_agit(f, jeton):
    """Donner des jetons, envoyer, quitter : un programme de la machine qui trouve la porte n'a pas la clé."""
    k = {} if jeton is None else {'X_Cosmos_Jeton': {'presque': f.jeton[:-1], 'un de trop': f.jeton + 'a', 'celui de la carte': f.L.cle_carte}.get(jeton, jeton)}
    faits, vrai = [], f.L.agir
    f.L.agir = lambda *a: faits.append(a)
    try:
        for o in ({'action': 'regler', 'cle': 'theme', 'valeur': 'clair'}, {'action': 'quitter'}, {'action': 'preparer_envoi'}):
            code, corps, _ = f.demander('POST', '/api/agir', json.dumps(o), Content_Type='application/json', **k)
            assert code == 401 and corps == b'{"erreur":401}' and not faits
        assert f.agir({'action': 'regler', 'cle': 'theme', 'valeur': 'clair'})[0] == 200 and len(faits) == 1
    finally:
        f.L.agir = vrai


def test_une_page_ouverte_a_cote_ne_peut_rien(f):
    ici = '127.0.0.1:%d' % f.port
    bon = {'X_Cosmos_Jeton': f.jeton}
    assert f.demander('GET', '/api/etat?vu=0', **bon)[0] == 200
    for mauvais in ({'Origin': 'https://exemple.org'}, {'Origin': 'null'}, {'Origin': 'http://127.0.0.1:%d' % (f.port + 1)}, {'Origin': 'http://localhost:%d' % f.port}, {'Origin': 'https://' + ici},
                    {'Sec_Fetch_Site': 'cross-site'}, {'Sec_Fetch_Site': 'same-site'}, {'Host': 'exemple.org'}, {'Host': 'localhost:%d' % f.port}, {'Host': '127.0.0.1'}, {'Host': ici + '.'}, {'Host': 'exemple.org:%d' % f.port}):
        for methode, chemin in (('GET', '/'), ('GET', '/api/etat'), ('POST', '/api/agir'), ('POST', '/api/entrer'), ('POST', '/api/rouvrir'), ('GET', f.L.etat['carte'])):
            code, corps, e = f.demander(methode, chemin, **{**bon, **mauvais})
            assert code == 403 and corps == b'{"erreur":403}' and 'Access-Control-Allow-Origin' not in e
    for debut in ('GET / HTTP/1.1\r\n\r\n', 'GET / HTTP/1.1\r\nHost: %s\r\nHost: %s\r\n\r\n' % (ici, ici), 'GET / HTTP/1.1\r\nHost: %s\r\nHost: exemple.org\r\n\r\n' % ici, 'GET / HTTP/1.0\r\n\r\n'):
        assert b' 403 ' in f.brut(debut).split(b'\r\n')[0]
    for methode in ('OPTIONS', 'PUT', 'DELETE', 'PATCH', 'TRACE', 'CONNECT'):
        assert f.demander(methode, '/api/agir', **bon)[0] == 501      # donc aucune permission donnée à une autre page
    for t in ('text/plain', 'application/x-www-form-urlencoded', 'multipart/form-data', 'application/jsonp'):       # ce qu'un formulaire sait envoyer sans permission
        assert f.agir({'action': 'quitter'}, Content_Type=t)[0] == 404
    assert not f.L.fini.is_set()


def test_les_entetes(f):
    for chemin in ('/', '/absent', '/api/etat', f.L.etat['carte'], f.L.etat['carte'] + 'tuiles/carte.json'):
        e = f.demander('GET', chemin)[2]
        assert e['X-Content-Type-Options'] == 'nosniff' and e['X-Frame-Options'] == 'DENY' and e['Referrer-Policy'] == 'no-referrer' and e['Cross-Origin-Resource-Policy'] == 'same-origin'
        assert "script-src 'self';" in e['Content-Security-Policy'] and "frame-ancestors 'none'" in e['Content-Security-Policy'] and 'python' not in e['Server'].lower() and e['Cache-Control'] == 'no-store'


CHEMINS = ['../lanceur.py', '..%2flanceur.py', '%2e%2e/lanceur.py', '..\\lanceur.py', '..%5clanceur.py', 'lanceur.py', 'page/index.html', 'C:/Windows/win.ini', '/etc/passwd', '//etc/passwd', 'index.html%00', 'index.html%00.js', '.', '..', './index.html',
           'edition.json', 'reglages.json', 'serveur.py', 'interface.js/', 'interface.js::$DATA', 'INTERFACE.JS', 'nul', 'con.js', 'wiki/../cosmos/portable.py', 'wiki/outils/wiki.py', 'wiki/..%2f..%2fREADME.md', 'wiki/.git/config', 'wiki//index.json',
           'wiki/index.json%00.md', 'wiki/nul.md', 'wiki/' + 'a/' * 30 + 'x.md', 'tuiles/../reglages.json', 'tuiles/oa', 'tuiles/oa/', 'tuiles/oa/titres.bin', 'tuiles/absent.json', 'tuiles/', '%', '%zz', 'é', 'a' * 5000]


def test_aucune_adresse_ne_devient_un_chemin(f):
    for c in CHEMINS:
        for debut in ('/', f.L.etat['carte']):
            r = f.brut(('GET %s%s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\n\r\n' % (debut, c, f.port)).encode('utf-8'))
            assert re.match(rb'HTTP/1.[01] (404|400)', r), (c, r[:80])
    for cle in ('', 'x', f.L.cle_carte[:-1], f.L.cle_carte + '/..', '..', f.L.cle_carte.swapcase()):
        assert f.demander('GET', '/carte/%s/index.html' % cle)[0] == 404
    assert f.demander('GET', '/carte/' + f.L.cle_carte)[0] == 404


@pytest.mark.parametrize('corps', [b'', b'[]', b'3', b'null', b'"x"', b'{', b'\xff\xfe', b'[' * 60000, b'{"action":[]}', b'{"action":"x"}', b'{"action":"regler"}', b'{"a":' * 9000, b'{"action":"regler","cle":"jeton","valeur":"x"}'], ids=range(13))
def test_un_corps_hostile(f, corps):
    avant = f.L.reglages
    code, rendu, _ = f.agir(corps)
    assert code == 400 or rendu == b'{"refuse":true}'
    assert f.L.reglages == avant and f.demander('GET', '/api/ciel', X_Cosmos_Jeton=f.jeton)[0] == 200


def test_des_longueurs_hostiles(f):
    tete = 'POST /api/agir HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nX-Cosmos-Jeton: %s\r\nContent-Type: application/json\r\n' % (f.port, f.jeton)
    for suite in ('Content-Length: 99999999999\r\n\r\n', 'Content-Length: -1\r\n\r\n', 'Content-Length: abc\r\n\r\n', 'Content-Length: ' + '9' * 5000 + '\r\n\r\n', 'Content-Length: +5\r\n\r\n{"a":', 'Content-Length: ٣\r\n\r\n'.encode().decode('latin-1'), '\r\n', 'Content-Length: 2\r\nContent-Length: 3\r\n\r\n{}',
                  'Transfer-Encoding: chunked\r\n\r\n2\r\n{}\r\n0\r\n\r\n', 'Transfer-Encoding: chunked\r\nContent-Length: 2\r\n\r\n{}', 'Content-Length: 65537\r\n\r\n' + 'x' * 65537):
        assert re.match(rb'HTTP/1.1 (413|400)', f.brut(tete + suite)), suite[:60]
    for methode in ('GET', 'POST'):
        assert b' 400 ' in f.brut('%s http://[ HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n' % (methode, f.port)).split(b'\r\n')[0]


def test_les_reglages(f):
    for cle, v in [('depot', x) for x in ('', 'a', 'a/', '/b', 'a/..', 'a/.', 'a/b/c', '../b', 'a/b c', 'a/b\n', 'https://github.com/a/b', 'a/' + 'b' * 101, '-a/b', 3, None, ['a/b'])] + [('agent', 'autre'), ('agent', 'claude\n'), ('agent', 'autre:../x'), ('agent', 'autre:'), ('payer', 'rien'), ('payer', None), ('modele', 3), ('modele', 'a\nb'), ('modele', 'x' * 500), ('theme', 'rose'), ('averti', 'oui'), ('averti', True), ('averti', ['x']), ('averti', [3]), ('x', 1), (None, None), ([], 1)]:
        assert f.agir({'action': 'regler', 'cle': cle, 'valeur': v})[1] in (b'{"refuse":true}', b'{"erreur":400}'), (cle, v)
    assert f.agir({'action': 'regler', 'cle': 'depot', 'valeur': 'une-personne/son.depot'})[1] == b'{}'
    garde = json.load(open(os.path.join(f.L.a_moi, 'reglages.json'), encoding='utf-8'))
    assert garde == {'depot': 'une-personne/son.depot', 'agent': None, 'modele': None, 'payer': 'abonnement', 'theme': 'auto', 'averti': [], 'nom_au_tableau': None, 'langue': 'auto', 'puissance': {'mode': 'adaptatif'}, 'envoi': 'auto'}


@pytest.mark.parametrize('corps', [{'action': 'partir'}, {'action': 'partir', 'travail': 'chercher', 'sujets': [], 'don': {'genre': None, 'valeur': 3}, 'accord': None}, {'action': 'partir', 'travail': 'chercher', 'sujets': [], 'don': [1]}, {'action': 'partir', 'travail': 'chercher', 'sujets': [[]], 'don': {}},
                                   {'action': 'envoyer', 'colis': []}, {'action': 'site', 'colis': {}}, {'action': []}, {'action': 'averti', 'agent': []}])
def test_une_demande_de_travers_recoit_toujours_une_reponse(f, corps):
    assert f.agir(corps)[1] in (b'{"erreur":400}', b'{}') and not f.L.fil


def test_ou_partent_les_trouvailles(tmp_path, monkeypatch):
    """L'adresse du wiki vient de l'édition publiée, ou de la personne ; sans elle, rien ne part."""
    assert la.REGLAGES['depot'] is None and la.Lanceur(str(tmp_path / 'd')).reglages['depot'] is None
    monkeypatch.setattr(la, 'EPINGLE', str(tmp_path / 'publiee.json'))
    for ecrit, lu in (('une-personne/wiki', 'une-personne/wiki'), ('../..', None), (3, None)):
        (tmp_path / 'publiee.json').write_text(json.dumps({'depot': ecrit, 'origine': 'https://exemple.org/e', 'empreinte': 'ab' * 16}), encoding='utf-8')
        L = la.Lanceur(str(tmp_path / 'd'))
        assert (L.reglages['depot'], L.origine, L.empreinte) == (lu, 'https://exemple.org/e', 'ab' * 16)


def test_l_edition_livree_se_tient():
    """Avant la publication comme après : le wiki est « compte/nom » ou rien ; une adresse sûre vient toujours avec l'empreinte de sa racine, et l'inverse."""
    e = json.loads(open(os.path.join(la.ICI, 'edition.json'), encoding='utf-8').read())
    assert set(e) == {'lire', 'origine', 'empreinte', 'depot'} and (e['depot'] is None or la.PERMIS['depot'].fullmatch(e['depot']))
    assert (e['origine'] is None) == (e['empreinte'] is None), 'origine et empreinte se remplissent ensemble'
    assert e['origine'] is None or e['origine'].startswith('https://') and re.fullmatch('[0-9a-f]{32}', e['empreinte'])


@pytest.mark.parametrize('texte', ['', '[]', '{"depot": "../..", "theme": 3, "autre": 1, "averti": "oui"}', '\x00', '[' * 100000, '{"depot": null}'], ids=range(6))
def test_des_reglages_abimes_ne_genent_pas(tmp_path, texte):
    os.makedirs(tmp_path / 'donnees' / 'lanceur')
    for n in ('reglages.json', 'recus.jsonl', 'ouvert.json'):
        (tmp_path / 'donnees' / 'lanceur' / n).write_text(texte, encoding='utf-8')
    L = ouvrir(tmp_path)
    assert L.reglages == la.REGLAGES and L.etat['don'] == {'sessions': 0, 'jetons': 0, 'calage': {}, 'couts': {}} and not la.deja_ouvert(os.path.join(L.a_moi, 'ouvert.json'))


# ================================================================ la carte, nourrie par l'édition
def test_les_tuiles_faites_de_l_edition(f):
    import struct
    m, infos = monde(), json.loads(f.carte('tuiles/oa/cellules.json')[1])
    base, points = f.carte('tuiles/oa/base.bin')[1], f.carte('tuiles/oa/points.bin')[1]
    n = infos['n']
    assert n == 300 == sum(c[1] for c in infos['cellules']) and len(points) == 16 * n and len(base) == 16 * sum(min(16, c[1]) for c in infos['cellules'])
    vus, k = set(), 0
    for num, nb, _ in infos['cellules']:
        for _ in range(nb):
            x, y, z, d, bas, c, t, an, ex = struct.unpack_from('<hhhHIBBBB', points, 16 * k)
            numero, i = bas | (c >> 3) << 32, None
            i = m['numeros'][3][0].index(numero)
            assert ciel.cellule(x, y, z, d / 65535) == num and [x % 65536, y % 65536, z % 65536] == m['directions'][3][0][3 * i:3 * i + 3]
            assert (d, c & 7, t) == tuple(m['reperes'][3][j][i] for j in (0, 1, 3)) and an == {1999: 129, 2026: 156}.get(m['publications'][3][0][i], 0)
            vus.add(i)
            k += 1
    assert len(vus) == n
    idx = struct.unpack('<%dI' % (n + len(infos['cellules'])), f.carte('tuiles/oa/textes_idx.bin')[1])
    k = p = 0
    for num, nb, debut in infos['cellules'][:40]:              # comme couche.texte (couches.js)
        code, o, e = f.carte('tuiles/oa/textes.bin', Range='bytes=%d-%d' % (debut + idx[p], debut + idx[p + 1] - 1))
        titre, theme, cites = o.decode('utf-8').split('\t')[:3]
        i = f.L.ciel.ordre[k]
        attendu = m['titres'][3][0][i]
        assert code == 206 and titre == ' '.join((attendu or b'').decode().split()) and int(theme) == m['reperes'][3][4][i] and int(cites) == m['publications'][3][1][i]
        k, p = k + nb, p + nb + 1
    assert 'extrait' not in json.loads(f.carte('tuiles/carte.json')[1])
    noms = {(e['niveau'], e['nom']) for e in json.loads(f.carte('tuiles/etiquettes.json')[1])}
    assert noms == {(0, 'Énergie'), (1, 'Air'), (1, 'Eau'), (2, 'Vent'), (2, 'Marées')} or noms == {(0, 'Energy'), (1, 'Air'), (1, 'Eau'), (2, 'Vent'), (2, 'Marées')}


def grand_monde(n=300, m=90, rangs=True, noms=None):
    """Le même petit monde avec ce que porte la petite base d'une grande édition : un échantillon, dans un autre ordre que l'édition, et des groupes de cinquante publications."""
    t, G = monde(n), 50
    d, cat, _, _, theme, _ = t['reperes'][3]
    an, cites, sens = *t['publications'][3], [x - 65536 if x > 32767 else x for x in t['directions'][3][0]]
    ou = random.Random(4).sample(range(n), m)
    groupes, axes = [], []
    for a in range(0, n, G):
        s = [sum(sens[3 * i + j] for i in range(a, a + G)) for j in range(3)]
        axes += [round(x / (sum(y * y for y in s) ** .5 or 1) * 32767) % 65536 for x in s]
        principal = max((1, 2), key=theme[a:a + G].count)
        groupes.append([G, 0, sum(d[a:a + G]) // G, principal, 255 * theme[a:a + G].count(principal) // G, 0, 0, 0] + [cat[a:a + G].count(j) for j in range(8)] + [0] * 8)
    t.update({
        'echantillon': (1, 64, ['d:u16', 'an:u8', 'cat:u8', 'cites:u8'], [[d[i] for i in ou], [an[i] - 1870 if 0 < an[i] - 1870 < 256 else 0 for i in ou], [cat[i] for i in ou], [0] * m]),
        'echantillon_directions': (1, 96, ['axe:u16'], [[t['directions'][3][0][3 * i + j] for i in ou for j in range(3)]]),
        'groupes': (1, 4, ['n:u32', 'nq:u32', 'd:u16', 'theme:u16', 'part:u8', 'an1:u8', 'an2:u8', 'an3:u8'] + ['%s%d:u32' % (x, j) for x in ('cat', 'cat_q') for j in range(8)], [list(c) for c in zip(*groupes)]),
        'groupes_directions': (1, 96, ['axe:u16'], [axes])})
    if noms is not None:                                       # la liste de la carte complète, dernier des petits fichiers
        o = json.dumps(noms, ensure_ascii=False).encode()
        t['pieces'][3][0].append(b'etiquettes.json')
        t['pieces'][3][1].append(len(o))
        t['pieces_octets'][3][0].extend(o)
    if rangs:
        t['echantillon_rangs'] = (1, 64, ['rang:u32'], [ou])
    return t


@pytest.fixture
def grande(monkeypatch):
    monkeypatch.setattr(ciel, 'POINTS_MAX', 200)               # une édition de 300 publications est alors une grande


NOMS = [{'nom': 'Énergie', 'niveau': 0, 'dir': [0.6, 0.8, 0.0], 'd': 0.25, 'n': 300, 'cat': 2}, {'nom': 'Marées', 'niveau': 2, 'dir': [0, 0, -1], 'd': 0.5, 'n': 1000, 'cat': 1}]


def test_une_grande_edition_se_dessine_avec_sa_petite_base(tmp_path, grande):
    """Seuls des points de l'échantillon sont montrés, la page le sait, et chacun dit le titre, le thème, les citations et le numéro de sa publication."""
    import struct
    t = grand_monde(noms=NOMS)
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', t))) as f:
        assert f.L.etat['cosmos']['phase'] == 'pret' and f.L.etat['cosmos']['ciel'] and 60 < len(json.loads(f.demander('GET', '/api/ciel', X_Cosmos_Jeton=f.jeton)[1])) <= 90
        c, infos, points = json.loads(f.carte('tuiles/carte.json')[1]), json.loads(f.carte('tuiles/oa/cellules.json')[1]), f.carte('tuiles/oa/points.bin')[1]
        assert c['extrait'] == {'points': 90, 'sur': 300, 'fin': ''} and c['couches'][0]['n'] == infos['n'] == 300 and sum(x[1] for x in infos['cellules']) == 90 and len(points) == 90 * 16
        assert c['couches'][0]['par_constellation'] == [t['reperes'][3][1].count(j) for j in range(8)]
        vus = set()
        for k in range(90):
            x, y, z, d, bas, cat, type_, an, ex = struct.unpack_from('<hhhHIBBBB', points, 16 * k)
            code, o, _ = f.carte('tuiles/oa/textes.bin', Range='bytes=%d-%d' % (k * ciel.FENTE, (k + 1) * ciel.FENTE - 1))
            titre, theme, cites, numero = o.decode('utf-8').split('\t')[:4]
            i = t['numeros'][3][0].index(int(numero))
            assert code == 206 and titre == ' '.join((t['titres'][3][0][i] or b'').decode().split()) and int(theme) == t['reperes'][3][4][i] and int(cites) == t['publications'][3][1][i]
            assert [v % 65536 for v in (x, y, z)] == t['directions'][3][0][3 * i:3 * i + 3] and (d, cat) == (t['reperes'][3][0][i], t['reperes'][3][1][i]) and (bas, type_, ex) == (0, 255, 0)
            assert an == {1999: 129, 2026: 156}.get(t['publications'][3][0][i], 0)
            vus.add(i)
        assert vus == set(t['echantillon_rangs'][3][0])
        assert json.loads(f.carte('tuiles/etiquettes.json')[1]) == NOMS      # la liste de la carte complète, telle quelle


def test_sans_les_rangs_les_points_n_ont_pas_de_titre_et_la_page_le_dit(tmp_path, grande):
    """La table des rangs est facultative : sans elle le ciel se dessine, rien ne tombe, et aucun point ne prétend être une publication précise."""
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', grand_monde(rangs=False, noms=NOMS)))) as f:
        assert json.loads(f.carte('tuiles/carte.json')[1])['extrait'] == {'points': 90, 'sur': 300, 'fin': 'Points sans titre avec cette édition.'}
        for k in range(90):
            code, o, _ = f.carte('tuiles/oa/textes.bin', Range='bytes=%d-%d' % (k * ciel.FENTE, (k + 1) * ciel.FENTE - 1))
            assert code == 206 and o.decode('utf-8').split('\t')[:4] == ['Points sans titre avec cette édition', '', '', '']
        assert f.L.etat['cosmos']['phase'] == 'pret' and f.L.etat['cosmos']['ciel']


def test_sans_la_liste_des_noms_seuls_les_champs_en_ont(tmp_path, grande):
    """Déduite des groupes, la place d'un thème tombait jusqu'à 79 degrés de la vraie ; celle d'un champ, 6 au pire. La page dit qu'il en manque."""
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', grand_monde()))) as f:
        noms = json.loads(f.carte('tuiles/etiquettes.json')[1])
        assert [(e['niveau'], e['n']) for e in noms] == [(0, 300)] and json.loads(f.carte('tuiles/carte.json')[1])['extrait']['fin'] == ciel.PEU_DE_NOMS


@pytest.mark.parametrize('faux', [{'d': 1.5}, {'d': float('nan')}, {'niveau': 3}, {'dir': [1, 0]}, {'dir': [0, 0, 'x']}, {'cat': 8}, {'n': 0}, {'n': 1 << 60}, {'n': 2.5}, {'nom': None}, None], ids=repr)
def test_une_liste_de_noms_fausse(tmp_path, grande, faux):
    noms = [dict(NOMS[0], **faux), NOMS[1]] if faux else NOMS * 10_001
    if faux == {'nom': None}:                                  # sans nom : rien n'est posé, et rien ne tombe
        assert [e['nom'] for e in ciel_de(tmp_path, noms)] == ['Marées']
    else:
        refusee(tmp_path, fabriquer(tmp_path / 'e', grand_monde(noms=noms)), 'illisible')


def ciel_de(tmp_path, noms):
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', grand_monde(noms=noms)))) as f:
        return json.loads(f.carte('tuiles/etiquettes.json')[1])


def test_les_autres_petits_fichiers_ne_sont_pas_lus(tmp_path, grande, monkeypatch):
    """Dans une vraie édition ils font 65 Mo à eux tous ; le ciel n'a besoin que des noms des thèmes."""
    t, vus, vrai = grand_monde(), [], ed.Lecteur.bloc
    themes = bytes(t['pieces_octets'][3][0][3:])
    t['pieces'][3][:] = [[b'a.npz', b'themes.json', b'b.npz'], [1000, len(themes), 1000]]
    t['pieces_octets'][3][0][:] = list(bytes(1000) + themes + bytes(1000))
    monkeypatch.setattr(ed.Lecteur, 'bloc', lambda self, table, b: vus.append((table, b)) or vrai(self, table, b))
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', t))) as f:
        assert f.L.ciel.themes == ['', 'Vent', 'Marées']
    assert [b for table, b in vus if table == 'pieces_octets'] == list(range(1000 // 64, (1000 + len(themes) - 1) // 64 + 1))


def test_une_grande_edition_d_avant_n_a_pas_de_ciel(tmp_path, grande):
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', monde()))) as f:
        assert f.L.etat['cosmos']['phase'] == 'pret' and not f.L.etat['cosmos']['ciel'] and json.loads(f.carte('tuiles/carte.json')[1])['vide'] is True


def poser_faux(table, champ, i, valeur):
    def faire(t):
        t[table][3][champ][i] = valeur
    return faire


@pytest.mark.parametrize('faire', [
    poser_faux('echantillon_rangs', 0, 5, 300), poser_faux('echantillon', 2, 5, 8), poser_faux('groupes', 3, 2, 3), lambda t: t['echantillon_rangs'][3][0].pop(), lambda t: t['echantillon_directions'][3][0].pop(),
    lambda t: t['groupes_directions'][3][0].pop(), lambda t: t['groupes'][2].__setitem__(2, 'd:u64') or poser_faux('groupes', 2, 2, 1 << 50)(t), poser_faux('groupes', 0, 2, 1 << 30), poser_faux('groupes', 8, 2, 1 << 30),
    lambda t: [t[x][3][0].extend(t[x][3][0] * 3) for x in ('echantillon_rangs', 'echantillon_directions')] and [c.extend(c * 3) for c in t['echantillon'][3]]],
    ids=['rang hors des publications', 'constellation', 'thème', 'un rang de moins', 'une direction de moins', 'un groupe sans direction', 'un groupe trop loin', 'un groupe plus peuplé que l\'édition', 'une constellation aussi',
         'plus de points que de publications'])
def test_une_petite_base_qui_ment(tmp_path, grande, faire):
    t = grand_monde()
    faire(t)
    refusee(tmp_path, fabriquer(tmp_path / 'e', t), 'illisible')


def test_un_point_qui_n_est_pas_sa_publication(tmp_path, grande):
    """Des rangs mélangés donneraient à chaque point le titre d'un autre : la distance et la constellation de la publication sont comparées à celles du point."""
    t = grand_monde()
    t['echantillon_rangs'][3][0].reverse()
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', t))) as f:
        assert f.carte('tuiles/oa/textes.bin', Range='bytes=0-2047')[0] == 500
        assert f.L.etat['cosmos']['phase'] == 'refus' and f.L.etat['cosmos']['code'] == 'illisible'


@pytest.mark.parametrize('dit', ['dépôt injoignable : timed out', 'le dépôt demande d\'attendre'])
def test_une_coupure_en_lisant_un_titre_ne_ferme_pas_le_cosmos(tmp_path, grande, dit):
    """Les titres d'une grande édition se lisent de loin : une coupure du réseau n'est pas une édition abîmée."""
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', grand_monde()))) as f:
        s = f.L.ciel.lecteur.source
        vrai, s.lire = s.lire, lambda *a: sys.exit(dit)
        assert f.carte('tuiles/oa/textes.bin', Range='bytes=0-2047')[0] == 503 and f.L.etat['cosmos']['phase'] == 'pret'
        s.lire = vrai
        assert f.carte('tuiles/oa/textes.bin', Range='bytes=0-2047')[0] == 206


def test_les_plages(f):
    tout = f.carte('tuiles/oa/points.bin')[1]
    assert f.carte('tuiles/oa/points.bin', b'16-48,0-3,5-5')[1] == tout[16:48] + tout[:3]
    for corps in (b'', b'5', b'4-0', b'0-4801', b'a-b', b'-1-4', b'0-4,', b'\xff', b'0-4\n', b'0-1 ', '٣-٤'.encode()):
        assert f.carte('tuiles/oa/points.bin', corps)[0] in (400, 413), corps
    for r, code in (('bytes=0-9', 206), ('bytes=4790-9999', 206), ('bytes=4800-', 416), ('bytes=5-2', 416), ('bytes=-5', 200), ('n importe quoi', 200), ('bytes=0-1,3-4', 200)):
        assert f.carte('tuiles/oa/points.bin', Range=r)[0] == code, r
    assert f.carte('tuiles/oa/textes.bin')[0] == 404 and f.carte('tuiles/oa/textes.bin', b'0-2048')[0] == 400 and f.carte('tuiles/oa/textes.bin', Range='bytes=0-99999999')[0] == 416
    assert f.carte('moteur', b'{"commande":"centre"}')[1] == b'{"erreur":"moteur absent","eteint":true}' and f.carte('interface.js', b'x')[0] == 404
    for x in ('', 'index.html', 'interface.js', 'style.css', 'lieux.json', 'wiki/index.json'):
        assert f.carte(x)[0] == 200


# ================================================================ l'agent et GitHub
FIN = 1798542000


def regarder(tmp_path, monkeypatch, **roles):
    monkeypatch.setenv('PATH', str(tmp_path / 'faux'))
    monkeypatch.setenv('COSMOS_LOCAUX', '')
    faux.poser(str(tmp_path / 'faux'), roles)
    if sys.platform == 'win32':
        monkeypatch.setenv('PATH', str(tmp_path / 'faux') + ';' + os.path.join(os.environ['SYSTEMROOT'], 'System32'))
    L = ouvrir(tmp_path, jusque=None)
    L.regarder_agents()
    L.regarder_github()
    assert 'secret' not in L.attendre(0).decode()              # ni courriel, ni numéro de compte
    return L.etat


def test_un_abonnement_claude(tmp_path, monkeypatch):
    e = regarder(tmp_path, monkeypatch, claude={'offre': 'max', 'palier': 'max_20x', 'limites': [['session', 12, '2026-12-23T20:00:00Z'], ['weekly_all', 52, FIN], ['weekly_scoped', 37, None]]}, gh={'compte': 'une-personne'})
    assert (e['agent']['phase'], e['agent']['connecte'], e['agent']['mode'], e['agent']['offre']) == ('trouve', True, 'abonnement', 'ultra') and e['limites']['payant'] is False
    assert [(x['genre'], x['pris'], x['fin']) for x in e['limites']['fenetres']] == [('cinq_heures', 12, 1798056000), ('semaine', 52, FIN), ('modele', 37, None)]
    assert e['github'] == {'phase': 'relie', 'compte': 'une-personne'}
    appels = [json.loads(l) for l in open(tmp_path / 'faux' / 'appels.txt', encoding='utf-8')]
    assert all(os.path.realpath(a[1]) == os.path.realpath(tmp_path / 'donnees' / 'lanceur' / 'vide') for a in appels) and not any('token' in x for a in appels for x in a[2:])
    assert ['--version'] in [a[2:] for a in appels] and [a[2:4] for a in appels if a[0] == 'claude' and a[2] == '-p'] == [['-p', '/usage']]       # rien d'autre que /usage n'est demandé au modèle


def test_un_abonnement_chatgpt(tmp_path, monkeypatch):
    e = regarder(tmp_path, monkeypatch, codex={'cinq_heures': [7, FIN], 'semaine': [63, FIN], 'credits': True}, gh={'compte': 'une-personne', 'ancien': True})
    assert [(x['genre'], x['pris']) for x in e['limites']['fenetres']] == [('cinq_heures', 7), ('semaine', 63)] and e['limites']['payant'] is True and e['agent']['offre'] == 'plus'
    assert e['github'] == {'phase': 'relie', 'compte': None}


def test_payer_a_l_usage_se_dit(tmp_path, monkeypatch):
    assert regarder(tmp_path, monkeypatch, claude={'methode': 'api_key'})['agent']['mode'] == 'cle'
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'x')                 # présente, mais pas choisie dans les réglages : l'outil ne la reçoit pas
    e = regarder(tmp_path / 'b', monkeypatch, claude={'limites': [['weekly_all', 1, FIN]]})
    assert e['agent']['mode'] == 'abonnement' and e['agent']['cle_presente'] is True and (e['limites']['phase'], e['limites']['silence']) == ('illisible', 'cle')       # et on ne lit rien


def test_ni_agent_ni_github(tmp_path, monkeypatch):
    e = regarder(tmp_path, monkeypatch, gh={})
    assert e['agent']['phase'] == 'absent' and e['limites'] == {'phase': 'sans'} and e['github']['phase'] == 'pas_relie'
    assert regarder(tmp_path / 'b', monkeypatch)['github']['phase'] == 'absent'


def test_un_agent_casse_puis_un_bon(tmp_path, monkeypatch):
    """Le premier « claude » du chemin est un raccourci mort : le suivant est essayé (vu pour de vrai)."""
    assert regarder(tmp_path, monkeypatch, claude={'casse': True})['agent'] == {'phase': 'casse', 'casses': ['Claude Code'], 'choix': [], 'modeles': [], 'dossier': 'donnees/lanceur/agents'}
    faux.poser(str(tmp_path / 'bon'), {'claude': {'version': '9.9.9'}})
    monkeypatch.setenv('PATH', os.environ['PATH'] + os.pathsep + str(tmp_path / 'bon'))
    assert agents.trouver(str(tmp_path))[0][0]['version'] == '9.9.9'


def test_pas_connecte(tmp_path, monkeypatch):
    e = regarder(tmp_path, monkeypatch, claude={'connecte': False}, codex={'connecte': False})
    assert e['agent']['connecte'] is False and len(e['agent']['choix']) == 2 and e['limites']['phase'] == 'illisible'
    assert agents.limites({'cle': 'codex', 'chemin': agents.places('codex')[0]}, str(tmp_path))['connecte'] is False


@pytest.mark.parametrize('reponse', ['', 'pas du json "usage_report"', '{"usage_report": 3}', '{"usage_report": {"rate_limits": {"limits": [{"kind": "weekly_all", "percent": "beaucoup"}]}}}',
                                     '{"usage_report": {"rate_limits": {"limits": [{"kind": "weekly_all", "percent": -5}]}}}', '{"usage_report": {"rate_limits": {"limits": [{"kind": [], "percent": 5}]}}}',
                                     '{"usage_report": {"rate_limits": {"limits": [{"percent": NaN, "kind": "weekly_all"}]}}}', '{"usage_report": {"rate_limits": null}}'])
def test_un_agent_qui_repond_autrement(tmp_path, monkeypatch, reponse):
    """L'outil a changé : on ne sait pas, on le dit ; jamais un pourcentage inventé."""
    e = regarder(tmp_path, monkeypatch, claude={'abime': reponse})
    assert e['limites']['phase'] == 'illisible' and e['limites']['fenetres'] == [] and e['agent']['phase'] == 'trouve'


def test_un_programme_muet_est_arrete(tmp_path):
    t = time.monotonic()
    assert agents.demander([sys.executable, '-c', 'import time; print("x", flush=True); time.sleep(60)'], str(tmp_path), 1) == (None, 'x' + os.linesep)
    assert time.monotonic() - t < 15 and agents.demander([str(tmp_path / 'absent')], str(tmp_path), 1) == (None, '')


# ================================================================ le wiki, et la vie du programme
@pytest.mark.parametrize('index', [None, '[]', '{"problematiques": 3}', '{"problematiques": [3, null, {}, {"id": 5, "titre": "x", "etat": "admise"}, {"id": "a", "titre": "candidate", "etat": "candidate"}]}'])
def test_un_index_du_wiki_hostile(tmp_path, monkeypatch, index):
    (tmp_path / 'wiki').mkdir()
    if index:
        (tmp_path / 'wiki' / 'index.json').write_text(index, encoding='utf-8')
    monkeypatch.setattr(la, 'DEPOT', str(tmp_path))
    assert ouvrir(tmp_path, jusque=None).etat['wiki'] == {'sujets': []}


def test_seuls_les_sujets_verifies_sont_montres(tmp_path, monkeypatch):
    (tmp_path / 'wiki').mkdir()
    (tmp_path / 'wiki' / 'index.json').write_text(json.dumps({'problematiques': [{'id': 'p%d' % i, 'titre': '<b>t</b>' * 100, 'etat': e, 'autre': 'x'} for i, e in enumerate(['admise', 'candidate', 'tentée', 'résolue', 'réfutée'])]}), encoding='utf-8')
    monkeypatch.setattr(la, 'DEPOT', str(tmp_path))
    s = ouvrir(tmp_path, jusque=None).etat['wiki']['sujets']
    assert [x['id'] for x in s] == ['p0', 'p2'] and all(len(x['titre']) == 300 and set(x) == {'id', 'titre', 'etat'} for x in s)


def test_le_programme_entier(tmp_path, juste):
    """Le vrai programme : un seul à la fois, il s'arrête quand on le lui dit, et ne laisse ni port ouvert ni clé derrière lui."""
    c = [sys.executable, '-B', os.path.join(LANCEUR, 'lanceur.py'), '--sans-fenetre', '--donnees', str(tmp_path / 'd'), '--edition', juste]
    systeme = os.path.join(os.environ['SYSTEMROOT'], 'System32') if sys.platform == 'win32' else '/usr/bin' + os.pathsep + '/bin'
    env = dict(os.environ, PATH=systeme, COSMOS_LOCAUX='')     # aucun agent ni « gh » de cette machine : le lanceur les interrogerait
    p = subprocess.Popen(c, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        port, billet = re.fullmatch(r'http://127\.0\.0\.1:(\d+)/\?billet=(\S+)\n', p.stdout.readline()).groups()
        second = subprocess.run(c, capture_output=True, text=True, timeout=30, env=env)
        assert (second.returncode, second.stdout, second.stderr) == (0, '', '')
        assert p.stdout.readline().startswith('http://127.0.0.1:' + port)                                  # le premier a rouvert sa fenêtre
        h = lambda chemin, o, **k: (lambda x: (x.request('POST', chemin, json.dumps(o), {'Content-Type': 'application/json', **k}), x.getresponse().read())[1])(http.client.HTTPConnection('127.0.0.1', int(port), timeout=10))
        jeton = json.loads(h('/api/entrer', {'billet': billet}))['jeton']
        assert h('/api/agir', {'action': 'quitter'}, **{'X-Cosmos-Jeton': jeton}) == b'{}'
        assert p.wait(20) == 0 and p.stderr.read() == ''
        with pytest.raises(OSError):
            socket.create_connection(('127.0.0.1', int(port)), timeout=2)
        assert sorted(os.listdir(tmp_path / 'd' / 'lanceur')) == ['agents', 'vide']
    finally:
        p.kill()
        p.stdout.close()
        p.stderr.close()


def test_sans_rien_installer():
    """Le lanceur ne demande que Python : aucun module d'ailleurs n'est chargé, même pour lire une édition."""
    r = subprocess.run([sys.executable, '-B', '-S', '-c', 'import sys; sys.path.insert(0, %r); import lanceur; print([m for m in ("numpy", "duckdb", "pyarrow", "torch") if m in sys.modules])' % LANCEUR], capture_output=True, text=True)
    assert r.stdout.strip() == '[]', r.stderr

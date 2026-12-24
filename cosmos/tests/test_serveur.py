# -*- coding: utf-8 -*-
"""Le serveur de la page (cosmos/serveur.py) : ce qu'il sert, ce qu'il refuse, lectures par plages, lecture groupée, relais vers le moteur."""
import http.client
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


def demarrer(classe):
    s = ThreadingHTTPServer(('127.0.0.1', 0), classe)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, s.server_address[1]


@pytest.fixture(scope='module')
def site(chantier):
    """Un petit site : une page, des tuiles, et des fichiers qui ne doivent jamais sortir."""
    for chemin, contenu in {'cosmos/index.html': b'<p>page</p>', 'cosmos/_venv/x.json': b'{}', 'cosmos/.cache/x.json': b'{}', 'cle.json': b'{"cle": 1}',
                            'brut/_cosmos/tuiles/oa/points.bin': bytes(range(100)), 'brut/_cosmos/tuiles/oa/vide.bin': b'',
                            'brut/_cosmos/tuiles/notes.txt': b'x', 'brut/_cosmos/tuiles/_travail.json': b'{}'}.items():
        with open(chantier.chemin(*chemin.split('/')), 'wb') as f:
            f.write(contenu)
    S = chantier.importer('serveur')
    s, port = demarrer(S.Reponse)

    def demander(methode, chemin, corps=None, **entetes):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        c.request(methode, chemin, body=corps, headers={k.replace('_', '-'): v for k, v in entetes.items()})
        r = c.getresponse()
        return r.status, r.read(), dict(r.getheaders())
    demander.module, demander.port = S, port
    yield demander
    s.shutdown()


def test_ce_qui_est_servi(site):
    assert site('GET', '/')[:2] == (200, b'<p>page</p>') and site('GET', '/?x=1')[1] == b'<p>page</p>'
    code, corps, e = site('GET', '/tuiles/oa/points.bin')
    assert (code, corps, e['Content-Type'], e['Accept-Ranges']) == (200, bytes(range(100)), 'application/octet-stream', 'bytes')
    assert site('HEAD', '/tuiles/oa/points.bin')[1] == b'' and site('GET', '/tuiles/oa/vide.bin')[:2] == (200, b'')


@pytest.mark.parametrize('chemin', ['/serveur.py', '/../cle.json', '/..%2fcle.json', '/%2e%2e/cle.json', '/tuiles/../../../cle.json', '/tuiles/..%5c..%5c..%5ccle.json',
                                    '/_venv/x.json', '/.cache/x.json', '/tuiles/notes.txt', '/tuiles/_travail.json', '/a%00.json', '/C:/Windows/win.ini', '/tuiles/oa', '/absent.json'])
def test_ce_qui_ne_sort_pas(site, chemin):
    assert site('GET', chemin)[0] == 404


def test_un_site_ouvert_a_cote_ne_lit_rien(site, moteur, monkeypatch, tmp_path):
    """Un site peut faire pointer son propre nom vers 127.0.0.1 : sa page est alors « chez elle » ici. Le nom demandé la trahit."""
    for hote in ('espion.example:%d' % site.port, 'localhost.espion.example', '127.0.0.1.espion.example', 'espion.example', '[', ''):
        assert site('GET', '/', Host=hote)[0] == 403 and site('GET', '/tuiles/oa/points.bin', Host=hote)[0] == 403, hote
    code, corps, e = site('POST', '/moteur', b'{"commande": "centre"}', Host='espion.example', Origin='http://espion.example')
    assert code == 403 and moteur == []
    for hote in ('localhost:%d' % site.port, 'LOCALHOST', '192.168.1.20:8787', '[::1]:8787', site.module.socket.gethostname() + ':8787'):
        assert site('GET', '/', Host=hote)[0] == 200, hote


@pytest.mark.parametrize('chemin', ['/', '/tuiles/oa/points.bin', '/absent.json', '/tuiles/carte.json'])
def test_chaque_reponse_porte_les_regles(site, chemin):
    e = site('GET', chemin)[2]
    assert e['X-Content-Type-Options'] == 'nosniff' and e['X-Frame-Options'] == 'DENY' and e['X-DNS-Prefetch-Control'] == 'off'
    assert "default-src 'none'" in e['Content-Security-Policy'] and "img-src 'self' data:;" in e['Content-Security-Policy'] and "frame-ancestors 'none'" in e['Content-Security-Policy']


def test_les_brouillons_du_wiki_ne_sortent_pas(site, monkeypatch, tmp_path):
    for f in ('index.json', 'problematiques/p1.md', 'suivi/prob-1/essai.md', 'brouillon/sujets/p2.md', 'brouillon/notes.json', 'README.md'):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text('x', encoding='utf-8')
    monkeypatch.setattr(site.module, 'WIKI', str(tmp_path))
    assert [site('GET', '/wiki/' + f)[0] for f in ('index.json', 'problematiques/p1.md', 'suivi/prob-1/essai.md')] == [200] * 3
    assert [site('GET', '/wiki/' + f)[0] for f in ('brouillon/sujets/p2.md', 'problematiques/../brouillon/sujets/p2.md', 'suivi/%2e%2e/brouillon/notes.json', 'brouillon/notes.json', 'README.md')] == [404] * 5


@pytest.mark.parametrize('plage, code, attendu', [('bytes=0-9', 206, (0, 10)), ('bytes=95-', 206, (95, 100)), ('bytes=-3', 206, (97, 100)), ('bytes=90-1000', 206, (90, 100)),
                                                  ('bytes=-1000', 206, (0, 100)), ('bytes=100-', 416, (0, 0)), ('bytes=5-2', 416, (0, 0)), ('bytes=-0', 416, (0, 0)),
                                                  ('bytes=0-1,4-5', 200, (0, 100)), ('n importe quoi', 200, (0, 100))])
def test_plages(site, plage, code, attendu):
    c, corps, e = site('GET', '/tuiles/oa/points.bin', Range=plage)
    assert (c, corps) == (code, bytes(range(*attendu)))
    if code == 206:
        assert e['Content-Range'] == 'bytes %d-%d/100' % (attendu[0], attendu[1] - 1)


def test_lecture_groupee(site):
    assert site('POST', '/tuiles/oa/points.bin', b'10-12,0-3,50-50')[:2] == (200, bytes([10, 11, 0, 1, 2]))
    for corps in (b'', b'5', b'4-0', b'0-101', b'a-b', b'-1-4', b'0-4,', b'\xff'):
        assert site('POST', '/tuiles/oa/points.bin', corps)[0] == 400, corps
    assert site('POST', '/index.html', b'0-4')[0] == 400 and site('POST', '/tuiles/oa/absent.bin', b'0-4')[0] == 400


@pytest.fixture
def moteur(site, monkeypatch):
    """Un faux moteur, à l'adresse où le relais l'attend."""
    recues = []

    class Moteur(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            recues.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            corps = b'{"vecteur": [1]}'
            self.send_response(200); self.send_header('Content-Length', str(len(corps))); self.end_headers(); self.wfile.write(corps)
    s, port = demarrer(Moteur)
    monkeypatch.setattr(site.module, 'MOTEUR_PORT', port)
    yield recues
    s.shutdown()


def test_relais_vers_le_moteur(site, moteur):
    demande = {'commande': 'centre', 'texte': 'prix é'}
    assert site('POST', '/moteur', json.dumps(demande).encode())[:2] == (200, b'{"vecteur": [1]}') and moteur == [demande]
    assert site('POST', '/moteur', json.dumps(demande).encode(), Origin='http://127.0.0.1:%d' % site.port)[0] == 200


@pytest.mark.parametrize('corps', [b'{"commande": "codes"}', b'{"commande": ["centre"]}', b'{"commande": {"a": 1}}', b'{}', b'[1]', b'\xff', b'[' * 100000, b'x' * (256 * 1024 + 1)],
                         ids=['autre', 'liste', 'objet', 'vide', 'tableau', 'binaire', 'crochets', 'trop_gros'])
def test_le_relais_refuse_tout_le_reste(site, moteur, corps):
    """« ["centre"] », « {"a": 1} » et les crochets sans fin coupaient la connexion sans réponse, avec une trace dans la console."""
    assert site('POST', '/moteur', corps)[0] == 400 and moteur == []


def test_le_relais_refuse_une_page_d_un_autre_site(site, moteur):
    r = site('POST', '/moteur', b'{"commande": "centre"}', Origin='http://ailleurs.example', Content_Type='text/plain')
    assert r[0] == 403 and moteur == []


def test_moteur_eteint(site, monkeypatch):
    monkeypatch.setattr(site.module, 'MOTEUR_PORT', 1)
    code, corps, _ = site('POST', '/moteur', b'{"commande": "centre"}')
    assert code == 200 and json.loads(corps)['eteint'] is True

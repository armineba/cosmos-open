# -*- coding: utf-8 -*-
"""Serveur local du cosmos : sert l'application (dossier cosmos/), les données découpées
(brut/_cosmos/tuiles/, sous l'adresse /tuiles/), avec lecture par plages d'octets et lecture groupée, et les
problématiques du wiki (dossier wiki/, sous l'adresse /wiki/ : index.json et les pages .md, en texte brut).
Lecture seule. Aucune dépendance. Une demande adressée à un autre nom que cet ordinateur est refusée (voir chez_nous).

Relais vers le moteur (la page ne peut pas appeler un autre port) : POST /moteur, corps JSON d'au plus 256 Ko,
seulement {"commande": "centre", …}, transmis tel quel à http://127.0.0.1:8788/ (cosmos/moteur.py servir) ; la
réponse revient telle quelle. Service éteint : réponse 200 {"erreur": …, "eteint": true}. Rien d'autre ne passe.

Usage, depuis la racine du dépôt (Python seul, rien à installer) :
  python cosmos/serveur.py --ouvrir   -> la carte s'ouvre dans le navigateur
  python cosmos/serveur.py            -> http://localhost:8787  (cet ordinateur seulement)
  python cosmos/serveur.py --reseau   -> aussi joignable depuis le téléphone, sur le même Wi-Fi
  python cosmos/serveur.py 9000       -> autre port (sinon : le premier libre à partir de 8787)

Ce que la page montre dépend de ce qui est sur cette machine :
  la carte complète       si ses données sont dans brut/_cosmos/tuiles
  la carte allégée        sinon, si les siennes sont dans brut/_cosmos/tuiles_legeres ; avec --legere, même si la complète est là
  sans les publications   sinon, donc avec le dépôt seul : les grands domaines et les sujets vérifiés du wiki, sur un fond vide
Données rangées ailleurs : donner leur dossier dans la variable d'environnement COSMOS_TUILES.
Tout est expliqué dans cosmos/VITRINE.md.
"""
import http.client
import ipaddress
import json
import os
import re
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

ICI = os.path.dirname(os.path.abspath(__file__))
DONNEES = os.path.join(os.path.dirname(ICI), 'brut', '_cosmos')
WIKI = os.path.join(os.path.dirname(ICI), 'wiki')


def choisir_tuiles(legere=False):
    """Dossier des tuiles à servir (voir en tête)."""
    if os.environ.get('COSMOS_TUILES'):
        return os.path.abspath(os.environ['COSMOS_TUILES'])
    completes, legeres = os.path.join(DONNEES, 'tuiles'), os.path.join(DONNEES, 'tuiles_legeres')
    la = lambda d: os.path.isfile(os.path.join(d, 'carte.json'))
    return legeres if legere or (la(legeres) and not la(completes)) else completes


def carte_vide():
    """Le carte.json d'une machine sans les publications : les réglages du dépôt, aucune couche de points (« vide », lu par interface.js)."""
    with open(os.path.join(ICI, 'reglages.json'), encoding='utf-8') as f:
        r = json.load(f)
    return dict({k: r[k] for k in ('titre', 'sous_titre', 'aplatissement', 'constellations')}, centre=r['centre']['nom'], couches=[], vide=True)


TUILES = choisir_tuiles()
MOTEUR_PORT = int(os.environ.get('COSMOS_MOTEUR_PORT') or 8788)  # autre port : essais avec un faux service
RELAIS_MAX, RELAIS_REPONSE_MAX, RELAIS_COMMANDES = 256 << 10, 4 << 20, {'centre'}
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
         '.json': 'application/json; charset=utf-8', '.bin': 'application/octet-stream', '.png': 'image/png', '.svg': 'image/svg+xml'}
SERVIS = set(TYPES)                                            # seuls ces genres de fichiers sortent d'ici
TYPES['.md'] = 'text/plain; charset=utf-8'                     # pages du wiki seulement (voir chemin)
WIKI_LU = re.compile(r'index\.json|(?:problematiques|suivi)/.+\.md')      # ce que la page lit du wiki ; ni les brouillons de la personne, ni le reste
ENTETES = {'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'Cross-Origin-Resource-Policy': 'same-origin', 'X-Frame-Options': 'DENY', 'X-DNS-Prefetch-Control': 'off',
           'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}
DEMANDE_MAX, REPONSE_MAX = 1 << 20, 256 << 20                  # lecture groupée : taille maximale de la liste, de la réponse


def chez_nous(hote):
    """L'en-tête Host désigne-t-il cet ordinateur : « localhost », une adresse chiffrée, ou son nom ? Un site ouvert à côté peut faire
    pointer son propre nom vers 127.0.0.1 : sans ce contrôle, sa page lirait tout ce qui est servi ici."""
    try:
        nom = (urlsplit('//' + (hote or '')).hostname or '').rstrip('.')
        if nom in ('localhost', socket.gethostname().lower(), socket.gethostname().lower() + '.local'):
            return True
        return bool(ipaddress.ip_address(nom))
    except ValueError:
        return False


class Reponse(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def parse_request(self):
        if not super().parse_request():
            return False
        if len(self.headers.get_all('Host') or ()) == 1 and chez_nous(self.headers['Host']):
            return True
        self.jeter_le_corps()
        self.repondre_json(403, {'erreur': 'adresse refusée : ouvrir http://localhost suivi du port, ou l\'adresse chiffrée de cet ordinateur'})
        return False

    def end_headers(self):
        for nom, valeur in ENTETES.items():
            self.send_header(nom, valeur)
        super().end_headers()

    def log_message(self, *a):                                 # silencieux : des milliers de petites lectures
        pass

    def chemin(self):
        p = unquote(urlsplit(self.path).path)
        racine, reste, genres = ICI, p.lstrip('/') or 'index.html', SERVIS
        if p.startswith('/tuiles/'):
            racine, reste = TUILES, p[len('/tuiles/'):]
        elif p.startswith('/wiki/'):
            racine, reste, genres = WIKI, p[len('/wiki/'):], {'.json', '.md'}
        if '\0' in p:                                         # sous Linux, realpath s'arrête en erreur sur ce caractère
            return None
        cible = os.path.realpath(os.path.join(racine, reste))
        if not cible.startswith(os.path.realpath(racine) + os.sep) or os.path.splitext(cible)[1] not in genres:
            return None
        if any(m.startswith('_') or m.startswith('.') for m in reste.replace('\\', '/').split('/')):
            return None                                        # ni dossiers de travail, ni fichiers cachés
        if racine == WIKI and not WIKI_LU.fullmatch(os.path.relpath(cible, os.path.realpath(WIKI)).replace(os.sep, '/')):
            return None
        return cible if os.path.isfile(cible) else None

    def repondre_json(self, code, objet):
        corps = json.dumps(objet, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(corps)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(corps)

    def jeter_le_corps(self):
        """À appeler avant de refuser une demande dont le corps n'est pas lu : sinon Windows coupe parfois la connexion avant
        que la réponse soit arrivée. 1 Mo au plus ; la connexion est fermée ensuite."""
        self.close_connection = True
        longueur = self.headers.get('Content-Length', '')
        if longueur.isdigit():
            self.rfile.read(min(int(longueur), 1 << 20))

    def relais(self):
        """POST /moteur : une demande JSON vérifiée, transmise au service du moteur sur cet ordinateur."""
        origine = self.headers.get('Origin')                   # une page d'un autre site ne doit pas faire travailler le moteur
        if origine and urlsplit(origine).netloc != self.headers.get('Host'):
            self.jeter_le_corps()
            self.repondre_json(403, {'erreur': 'demande venue d\'une autre page'})
            return
        longueur = self.headers.get('Content-Length', '')
        if not longueur.isdigit() or not 0 < int(longueur) <= RELAIS_MAX:
            self.jeter_le_corps()
            self.repondre_json(400, {'erreur': 'demande vide ou trop grosse (256 Ko au plus)'})
            return
        corps = self.rfile.read(int(longueur))
        try:
            demande = json.loads(corps.decode('utf-8'))
            commande = demande.get('commande') if isinstance(demande, dict) else None
            if not isinstance(commande, str) or commande not in RELAIS_COMMANDES:
                raise ValueError
        except (ValueError, RecursionError):                   # pas du JSON, une autre commande, ou des crochets sans fin
            self.repondre_json(400, {'erreur': 'seule la commande « centre » passe par ce relais'})
            return
        try:
            liaison = http.client.HTTPConnection('127.0.0.1', MOTEUR_PORT, timeout=120)
            liaison.request('POST', '/', body=json.dumps(demande).encode('utf-8'), headers={'Content-Type': 'application/json'})
            r = liaison.getresponse()
            reponse = r.read(RELAIS_REPONSE_MAX + 1)
            liaison.close()
        except (OSError, http.client.HTTPException):            # réponse 200 : un service éteint est un état normal (la page le dit)
            self.repondre_json(200, {'erreur': 'service du moteur éteint', 'eteint': True,
                                     'conseil': 'lancer : cosmos\\_venv\\Scripts\\python.exe cosmos\\moteur.py servir'})
            return
        if len(reponse) > RELAIS_REPONSE_MAX:
            self.repondre_json(502, {'erreur': 'réponse du moteur trop grosse'})
            return
        self.send_response(r.status if 200 <= r.status < 600 else 502)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(reponse)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(reponse)

    def do_POST(self):
        """Lecture groupée d'un fichier .bin : le corps liste des plages « début-fin,début-fin,… » (octets, fin exclue) ;
        la réponse est la suite de ces morceaux, dans l'ordre demandé. Rien n'est écrit sur le disque."""
        if urlsplit(self.path).path == '/moteur':
            try:
                self.relais()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            return
        cible = self.chemin()
        longueur = self.headers.get('Content-Length', '')
        if not cible or not cible.endswith('.bin') or not longueur.isdigit() or not 0 < int(longueur) <= DEMANDE_MAX:
            self.jeter_le_corps()
            self.send_error(400)
            return
        taille = os.path.getsize(cible)
        try:
            plages = [[int(v) for v in p.split('-')] for p in self.rfile.read(int(longueur)).decode('ascii').split(',')]
            total = sum(f - d for d, f in plages)
            if any(d < 0 or f < d or f > taille for d, f in plages) or total > REPONSE_MAX:
                raise ValueError
        except ValueError:                                     # demande mal formée, hors du fichier ou trop grosse
            self.send_error(400)
            return
        bloc, o = memoryview(bytearray(total)), 0
        with open(cible, 'rb') as f:
            for d, fin in plages:
                f.seek(d)
                f.readinto(bloc[o:o + fin - d])
                o += fin - d
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Length', str(total))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(bloc)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_HEAD(self):
        self.do_GET(corps=False)

    def do_GET(self, corps=True):
        cible = self.chemin()
        if not cible and corps and urlsplit(self.path).path == '/tuiles/carte.json':
            self.repondre_json(200, carte_vide())
            return
        if not cible:
            self.send_error(404)
            return
        taille = os.path.getsize(cible)
        debut, fin, code = 0, taille - 1, 200
        m = re.match(r'bytes=(\d*)-(\d*)$', self.headers.get('Range', ''))
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                debut, fin = int(m.group(1)), min(int(m.group(2)) if m.group(2) else taille - 1, taille - 1)
            else:
                debut = max(0, taille - int(m.group(2)))
            if debut > fin or debut >= taille:
                self.send_response(416)
                self.send_header('Content-Range', 'bytes */%d' % taille)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            code = 206
        self.send_response(code)
        self.send_header('Content-Type', TYPES[os.path.splitext(cible)[1]])
        self.send_header('Content-Length', str(fin - debut + 1))
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Cache-Control', 'no-cache')
        if code == 206:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (debut, fin, taille))
        self.end_headers()
        if not corps:
            return
        try:
            with open(cible, 'rb') as f:
                f.seek(debut)
                reste = fin - debut + 1
                while reste > 0:
                    bloc = f.read(min(1 << 20, reste))
                    if not bloc:
                        break
                    self.wfile.write(bloc)
                    reste -= len(bloc)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass                                               # le navigateur a annulé la lecture : sans gravité


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != 'nt'                      # Windows : sinon deux serveurs prennent le même port sans rien dire


def ouvrir_port(adresse, port):
    """Le serveur sur ce port, ou (port non demandé) sur le premier libre à partir de 8787."""
    for p in [port] if port else range(8787, 8807):
        try:
            return Serveur((adresse, p), Reponse), p
        except OSError:
            continue
    sys.exit('port %s déjà pris : en donner un autre, par exemple « python cosmos/serveur.py 9000 »' % (port or '8787 à 8806'))


if __name__ == '__main__':
    if {'-h', '--help'} & set(sys.argv):
        print(__doc__[__doc__.index('Usage'):].strip())
        sys.exit()
    inconnues = [a for a in sys.argv[1:] if not a.isdigit() and a not in ('--ouvrir', '--reseau', '--legere')]
    if inconnues:
        sys.exit('option inconnue : %s (aide : python cosmos/serveur.py --help)' % inconnues[0])
    TUILES = choisir_tuiles('--legere' in sys.argv)
    la = os.path.isfile(os.path.join(TUILES, 'carte.json'))
    if not la and os.environ.get('COSMOS_TUILES'):             # dossier demandé exprès : une faute de frappe ne doit pas ouvrir une carte vide
        sys.exit('COSMOS_TUILES : pas de carte dans ce dossier (%s)' % TUILES)
    reseau = '--reseau' in sys.argv
    serveur, port = ouvrir_port('0.0.0.0' if reseau else '127.0.0.1', next((int(a) for a in sys.argv[1:] if a.isdigit()), 0))
    genre = 'sans les publications' if not la else 'édition légère' if 'extrait' in json.load(open(os.path.join(TUILES, 'carte.json'), encoding='utf-8')) else 'carte complète'
    print('Cosmos servi sur http://localhost:%d (%s) — Ctrl+C pour arrêter' % (port, genre), flush=True)
    if not la:
        print('Les publications ne sont pas sur cette machine : la page montre les grands domaines et les sujets vérifiés du wiki, s\'il y en a.\n'
              'Détails : cosmos/VITRINE.md', flush=True)
    if '--ouvrir' in sys.argv:
        ouvrir = lambda: webbrowser.open('http://localhost:%d' % port) or print('Aucun navigateur trouvé ici : ouvrir l\'adresse à la main.', flush=True)
        threading.Timer(0.3, ouvrir).start()
    if reseau:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(('10.255.255.255', 1))                   # aucune donnée envoyée : sert à connaître l'adresse locale
            print('Depuis le téléphone (même Wi-Fi) : http://%s:%d' % (s.getsockname()[0], port), flush=True)
            s.close()
        except OSError:
            pass
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass

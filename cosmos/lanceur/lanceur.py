# -*- coding: utf-8 -*-
"""Le lanceur du cosmos : une fenêtre pour voir ce qui est prêt, choisir ce qu'on donne, et ouvrir la carte.

  python cosmos/lanceur/lanceur.py                     ouvre la fenêtre (Python seul, rien à installer)
     --edition DOSSIER|ADRESSE [--empreinte E]         une autre édition que celle de edition.json (essais)
     --donnees DOSSIER                                 où ranger le cosmos et les réglages (sinon brut/_cosmos)
     --sans-fenetre                                    écrit l'adresse au lieu d'ouvrir une fenêtre (essais)

Ce qui protège la personne :
  - on n'écoute que 127.0.0.1, sur un port au hasard ; l'en-tête Host doit être exactement le nôtre ;
  - la fenêtre s'ouvre avec un billet qui ne sert qu'une fois ; elle l'échange contre un jeton, exigé à chaque demande ;
  - une demande venue d'une autre page est refusée ; aucune réponse n'est lisible ni encadrable par une autre page ;
  - une adresse ne devient jamais un chemin de fichier : chaque nom servi est dans une liste ;
  - la carte a son adresse secrète à elle, en lecture seule : elle ne peut pas commander le lanceur.
Ni clé ni jeton ne sont lus, écrits ou envoyés ; le nom du compte GitHub est demandé à « gh » pour être montré, et n'est pas gardé.
Quand la fenêtre se ferme, tout s'arrête, l'agent aussi. Ce qui peut coûter de l'argent est refusé ici, pas seulement dans la page, sans l'accord donné pour cette somme.
"""
import argparse
import datetime
import hmac
import http.client
import json
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
import _thread
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

ICI = os.path.dirname(os.path.abspath(__file__))
COSMOS = os.path.dirname(ICI)
DEPOT = os.path.dirname(COSMOS)
sys.path.insert(0, ICI)


def deux(fr, en):
    """Avant que la page s'ouvre, on ne connaît pas la langue de la personne : les deux, l'une sous l'autre. Ensuite, les mots sont dans page/mots.js."""
    return fr + '\n\n' + en


def crier(texte):
    """Ouvert par le raccourci, le programme n'a pas de console : sans cette boîte, une panne au départ ne se verrait nulle part."""
    if (sys.stderr is None or os.path.basename(sys.executable).lower() == 'pythonw.exe') and '--sans-fenetre' not in sys.argv:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, texte, 'Cosmos', 0x10)


try:
    import agents  # noqa: E402
    import ciel  # noqa: E402
    import communaute  # noqa: E402
    import conduite  # noqa: E402
    import droits  # noqa: E402
    import edition  # noqa: E402
    import envoi  # noqa: E402
    import local  # noqa: E402
    import locaux  # noqa: E402
    import maj  # noqa: E402
    import processeur  # noqa: E402
    import reseau  # noqa: E402
    import ressources  # noqa: E402
    import session  # noqa: E402
except (ImportError, FileNotFoundError, SyntaxError) as e:     # un antivirus, une copie coupée, un fichier retouché
    if __name__ == '__main__':
        lequel, abime = getattr(e, 'name', None) or os.path.basename(getattr(e, 'filename', None) or '?'), isinstance(e, SyntaxError)
        crier(deux('%s : %s. Reprends le dossier entier.' % ('Un fichier du cosmos est abîmé' if abime else 'Il manque un fichier du cosmos', lequel),
                   '%s: %s. Get the whole folder again.' % ('A cosmos file is damaged' if abime else 'A cosmos file is missing', lequel)))
    raise

UNE_EMPREINTE = re.compile('[0-9a-fA-F]{32}')
EPINGLE = os.path.join(ICI, 'edition.json')                      # l'édition publiée et le wiki où envoyer : rempli à la publication
REGLAGES = {'depot': None, 'agent': None, 'modele': None, 'payer': 'abonnement', 'theme': 'auto', 'averti': [], 'nom_au_tableau': None, 'langue': 'auto', 'puissance': {'mode': 'adaptatif'}, 'envoi': 'auto'}      # et rien d'autre n'est gardé. nom_au_tableau : None tant que la personne n'a pas touché la case ; puissance : la part de l'ordinateur donnée (ressources.py)
PERMIS = {'depot': re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/(?!\.\.?$)[A-Za-z0-9._-]{1,100}'), 'agent': re.compile(r'claude|codex|local|autre:[\w-]{1,40}', re.ASCII), 'modele': re.compile(r'\d{1,5}/' + locaux.MODELE.pattern, re.ASCII), 'payer': re.compile('abonnement|cle'), 'theme': re.compile('auto|clair|sombre'), 'nom_au_tableau': re.compile('oui|non'), 'langue': re.compile('auto|fr|en'), 'envoi': re.compile('auto|main')}
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8',
         '.bin': 'application/octet-stream', '.md': 'text/plain; charset=utf-8'}
PAGE = {'': 'index.html', **{x: x for x in ('lanceur.css', 'lanceur.js', 'mots.js', 'pixels.js')}}
CARTE = {'': 'index.html', **{x: x for x in ('index.html', 'style.css', 'espace.js', 'rendu.js', 'couches.js', 'calque.js', 'problematiques.js', 'interface.js', 'lieux.json')}}
WIKI = re.compile(r'index\.json|(?:problematiques|suivi)/(?:[a-z0-9-]{1,100}/){0,3}[A-Za-z0-9-]{1,120}\.md', re.ASCII)      # ce que la carte lit du wiki (PAGE, dans problematiques.js) ; pas les brouillons de la personne
EXEMPLE = {'nom': 'Mon agent', 'lancer': ['mon-agent', '--fichier', '{ordre}'], 'ecoute': False, 'payant': False}      # à copier sous un autre nom ; tout est dans BRANCHER.md
FAUTES_SITES = (('pas_ferme', r'(\S+) n\'est pas fermé sur la parole d\'un agent'),      # ce que répond nouveaute.py quand un site ne se rouvre pas -> un code (conduite.code_de)
                ('occupe', r'compte des requêtes occupé|pas demandé : .+ ne peut pas être verrouillé'),
                ('abimee', r'.*illisible.*réparer : (.+)'))
EMPREINTE = re.compile('[0-9a-f]{64}')                          # d'un modèle local, donnée par son serveur
RETOURNE = re.compile('[\u202a-\u202e\u2066-\u2069]')           # des signes qui se lisent à l'envers : un texte venu d'ailleurs montrerait autre chose que ce qu'il dit
RANG = {'non': 0, 'peut_etre': 1, 'oui': 2}                      # est-ce que ça peut coûter de l'argent ?
DEHORS = re.compile(r"https?://([A-Za-z0-9._-]{1,253})(?::[0-9]{1,5})?(?:[/?#][A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]{0,2000})?")      # ni compte devant une arobase, ni espace, ni guillemet
CORPS_MAX, PLAGES_MAX, REPONSE_MAX = 64 << 10, 1 << 20, 64 << 20
TROIS_HEURES = 3 * 3600                                        # secondes entre deux questions à GitHub, « y a-t-il une version plus récente ? », tant que le lanceur est ouvert
EN_COURS = ('prepare', 'travaille', 'arrete')                  # une session qui n'est pas finie
ENVOIS_JOUR, PAUSE_ENVOI = 20, 2.0                             # le dépôt n'accepte que 20 tickets par compte en 24 heures (juge/juger.yml) : le lanceur n'en envoie pas un de plus, travaux et réservations ensemble ; 2 secondes entre deux envois
PARTI = (re.compile(r'colis-[0-9a-f]{4,64}'), re.compile(r'https://github\.com/[\w.-]{1,40}/[\w.-]{1,100}/issues/\d{1,9}', re.ASCII))
DU = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,120}')            # l'identifiant d'un travail déposé, tel qu'il nomme son fichier dans un colis
PRETE = ('prete', 'refus', 'faite')                            # une mise à jour peut partir
RATEE = ('panne', 'erreur')                                    # ces raisons-là, l'écran de fin les détaille, et lui seul
AU_PLUS = 40                                                   # secondes, du signal d'arrêt à la sortie, quoi qu'il arrive
PASSAGER = ('reseau', 'certificat', 'relais', 'attendre', 'depot', 'ferme')             # des pannes du chemin, pas de l'édition ; « ferme » : elle se rouvre
ENTETES = {'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'Cross-Origin-Resource-Policy': 'same-origin', 'Cross-Origin-Opener-Policy': 'same-origin',
           'X-Frame-Options': 'DENY', 'Cache-Control': 'no-store', 'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
           'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'%s; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}


def lire_json(chemin, defaut=None):
    try:
        with open(chemin, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return defaut


class Lanceur:
    """Ce que l'écran montre (etat), et les travaux qui le changent. Tout changement avance « version » et réveille la page."""
    plus = ()                                                  # des options de plus pour l'agent, pour les essais seulement

    def __init__(self, donnees, origine=None, empreinte=None):
        epingle = lire_json(EPINGLE, {})
        if not origine and UNE_EMPREINTE.fullmatch(str(epingle.get('empreinte'))):      # sans elle, n'importe qui pourrait avoir fabriqué cette édition : c'est comme si rien n'était publié
            origine, empreinte = epingle.get('origine'), epingle['empreinte']
        self.origine, self.empreinte = origine, empreinte or None
        if self.origine and '://' not in self.origine:
            self.origine = os.path.abspath(self.origine)       # un chemin entier se reconnaît dans une panne, et n'y est pas montré
        self.donnees, self.a_moi = os.path.abspath(donnees), os.path.join(os.path.abspath(donnees), 'lanceur')
        self.editions, self.vide = os.path.join(self.donnees, 'portable'), os.path.join(self.a_moi, 'vide')
        agents.HORS[:] = [os.path.join(DEPOT, 'wiki'), os.path.join(DEPOT, 'atelier'), self.editions]      # ce que d'autres ont écrit : aucun programme n'y est pris
        agents.FERME.clear()
        os.makedirs(self.a_moi, 0o700, exist_ok=True)          # réglages, reçus et journaux : à la personne seule, dès sa création
        if os.name == 'posix':
            try:
                os.chmod(self.a_moi, 0o700)
            except OSError:                                    # une clé USB, certains partages : ces disques n'ont pas de droits par compte, et y écrire marche
                pass
        os.makedirs(self.vide, exist_ok=True)                  # un dossier sans rien : un agent interrogé là n'y trouve aucun réglage
        os.makedirs(os.path.join(self.a_moi, 'agents'), exist_ok=True)
        with open(os.path.join(self.a_moi, 'agents', 'exemple.json'), 'w', encoding='utf-8') as f:
            json.dump(EXEMPLE, f, ensure_ascii=False, indent=1)
        lus = lire_json(os.path.join(self.a_moi, 'reglages.json'), {})
        self.source = epingle.get('depot') if self._permis('depot', epingle.get('depot')) else None      # d'où vient cette copie : les mises à jour ne viennent que de là, quoi que disent les réglages
        self.reglages = dict(REGLAGES, depot=self.source) | {k: v for k, v in (lus if isinstance(lus, dict) else {}).items() if self._permis(k, v)}
        with open(os.path.join(COSMOS, 'reglages.json'), encoding='utf-8') as f:
            self.monde = json.load(f)
        self.jeton, self.cle_carte, self.cle_ici = (secrets.token_urlsafe(32) for _ in range(3))
        self.billets, self.entre = {}, False                   # entre : la page s'est déjà ouverte une fois
        for x in ('COSMOS_BAC', 'COSMOS_CONFIE'):              # elles disent à nos outils « un agent te lance » ; ici, c'est la personne
            os.environ.pop(x, None)
        agents.oublier_la_session()                            # ici, avant toute ouverture : la recherche de l'agent, ses limites, sa session et l'envoi partent tous de os.environ
        self.cond, self.version, self.pause, self.travail = threading.Condition(), 1, threading.Event(), None
        self.ciel, self.vu, self.pages, self.fini = None, time.monotonic(), 0, threading.Event()
        self.choisi, self.session, self.colis, self.fil, self.stop, self.stop_essai = None, None, {}, None, threading.Event(), threading.Event()
        self.relectures, self.age, self.verrou_maj = 0, 900, os.path.join(self.a_moi, 'maj.verrou')
        self.tout, self.partis = False, self.lire_partis()     # un envoi de tout est en route ; les colis déjà partis de cet ordinateur
        self.rates, self.dus = self.lire_suivi()               # les colis dont l'envoi est douteux : seul un clic les renvoie ; les travaux déposés par les sessions d'ici, pas encore partis
        self.seul, self.encore, self.seuls, self.vus = False, False, 0, 0      # l'envoi fait par le lanceur : en route, à refaire après, combien dans cette session, combien de dépôts vus
        self.en_vol, self.tickets, self.sujets = set(), {}, set()      # les colis dont l'envoi est en route ; les tickets créés dont la suite manque ; les sujets déjà partis pendant cette session
        self.clic = False                                      # la personne a demandé la liste pendant un tour sans clic : elle l'aura juste après
        self.a_la_fin, self.apres_tout = False, False          # la session est finie : tout ce qui est dû part ; un dépôt est arrivé pendant un « tout envoyer » au clic
        self.question, self.refusee, self.tour_maj = threading.RLock(), False, 0      # une demande à GitHub par git à la fois, avec ou sans clic : jamais attendu en tenant « cond » ou « plume » ; plus aucune question sans clic après un refus ; combien de mises à jour depuis l'ouverture
        self.relance, self.suite, self.mot = False, None, None      # relance : ce programme sait ouvrir le nouveau après une mise à jour ; suite : de quoi le nouveau reprendra cette page ; mot : ce qu'il lui dira pour qu'elle le reconnaisse
        self.essais, self.essaye = lire_json(os.path.join(self.a_moi, 'essais.json'), {}), None      # l'examen de chaque modèle local ; celui qui est en cours
        self.essais = {k: r for k, r in self.essais.items() if EMPREINTE.fullmatch(k)} if isinstance(self.essais, dict) else {}      # rangé sous l'empreinte du modèle : sous son nom, un autre pourrait prendre sa place
        repos = communaute.Repos(self.a_moi, lambda: self.refusee)      # un seul, pour les actifs, le tableau et les envois
        self.memoire = communaute.Memoire(os.path.join(self.a_moi, 'communaute.json'), repos)
        self.reseau = reseau.Reseau(os.path.join(self.a_moi, 'reseau.json'), lambda **k: self.poser('reseau', **k), self.travaux_du_jour, repos)      # ce que font les autres sessions, ailleurs
        self.machine, self.vue, self.regard = ressources.Machine(), None, threading.Event()      # ce que cet ordinateur a de libre ; sa dernière mesure ; de quoi la refaire tout de suite
        self.plume = threading.Lock()                          # un réglage à la fois : deux écrits ensemble, l'un effacerait l'autre
        self.etat = {'cosmos': {'phase': 'cherche'}, 'agent': {'phase': 'cherche'}, 'limites': {'phase': 'lecture'}, 'github': {'phase': 'cherche'},
                     'wiki': self.lire_wiki(), 'reglages': self.reglages, 'carte': '/carte/%s/' % self.cle_carte,
                     'equivalences': lire_json(os.path.join(ICI, 'equivalences.json'), {}), 'don': self.lire_recus(), 'session': {'phase': 'aucune'}, 'envoi': {'phase': 'aucun'},
                     'preuves': processeur.peut_prouver(), 'sites': {'liste': [], 'faute': None, 'site': None, 'reste': None}, 'maj': {'phase': 'sans'},
                     'neuf': {'la': False, 'armee': False, 'retour': None},      # la : une version plus récente existe ; armee : la personne l'a demandée pour la fin de la session ; retour : ce lanceur-ci s'est ouvert après une mise à jour
                     'communaute': {'phase': 'aucune'}, 'actifs': {}, 'machine': {'phase': 'lecture'}, 'reseau': self.reseau.etat()}

    # ------------------------------------------------------------ l'état
    def poser(self, partie, _neuf=False, **champs):
        with self.cond:
            self.etat[partie] = champs if _neuf else dict(self.etat[partie], **champs)
            self.version += 1
            self.cond.notify_all()

    def attendre(self, vu, duree=20):
        """L'état, dès qu'il a changé depuis la version vue (ou au bout de la durée)."""
        with self.cond:
            self.cond.wait_for(lambda: self.version != vu or self.fini.is_set(), duree)
            return RETOURNE.sub('\ufffd', json.dumps(dict(self.etat, version=self.version), ensure_ascii=False)).encode('utf-8')

    @staticmethod
    def _permis(cle, v):
        if cle == 'averti':                                    # les agents pour lesquels l'avertissement a été lu et accepté
            return isinstance(v, list) and len(v) < 50 and all(isinstance(x, str) and PERMIS['agent'].fullmatch(x) for x in v)
        if cle == 'puissance':
            return ressources.juste(v)
        return cle in PERMIS and (v is None and cle in ('agent', 'modele') or isinstance(v, str) and bool(PERMIS[cle].fullmatch(v)))

    def regler(self, cle, v):
        if not self._permis(cle, v):
            raise ValueError('réglage refusé')
        with self.plume:
            f, neufs = os.path.join(self.a_moi, 'reglages.json'), dict(self.reglages, **{cle: v})
            with open(f + '.neuf', 'w', encoding='utf-8') as x:
                json.dump(neufs, x, ensure_ascii=False, indent=1)
            os.replace(f + '.neuf', f)
            with self.cond:                                    # une fois sur le disque, pas avant : un antivirus tient le fichier, rien n'a changé, ni ici, ni à l'écran
                self.reglages = self.etat['reglages'] = neufs
                self.version += 1
                self.cond.notify_all()
        if cle in ('agent', 'modele', 'payer'):
            self.lancer(self.regarder_agents)
        s = self.session                                       # lue une fois : elle finit peut-être entre deux lectures
        if cle == 'puissance' and s:
            s.reveiller()

    @staticmethod
    def argent(famille, limites=None, payant=None):
        """Est-ce que ça peut coûter ? 'oui', 'non', ou 'peut_etre' quand personne ne l'a dit : on ne le devine pas, et il faudra un oui."""
        if famille != 'officiel':
            return 'non' if famille == 'local' or payant is False else 'oui' if payant is True else 'peut_etre'
        mode, payant = limites['mode'], limites['payant']
        return 'oui' if mode == 'cle' or mode == 'abonnement' and payant is True else 'non' if mode == 'abonnement' and payant is False else 'peut_etre'

    def lire_limites(self, agent, age=0):
        cle = self.reglages['payer'] == 'cle'
        return agents.limites(agent, self.vide, conduite.environnement(cle, self.a_moi), os.path.join(self.a_moi, 'usage.json') if agent['cle'] == 'claude' else None, age)

    def lire_recus(self):
        """Le total donné depuis le début : la somme des reçus de cette machine (une ligne par session)."""
        t, vus, self.siens, self.deja, self.lues, self.couts = {'sessions': 0, 'jetons': 0}, [], set(), set(), set(), {}
        try:
            with open(os.path.join(self.a_moi, 'recus.jsonl'), encoding='utf-8') as f:
                for ligne in f:
                    try:
                        r = json.loads(ligne)
                        t = {'sessions': t['sessions'] + 1, 'jetons': t['jetons'] + max(0, int(r['jetons']))}
                        vus.append(r)
                        self.siens |= {str(d['id']) for d in r.get('deposes') or []}
                        (self.lues if r.get('agent') == 'local' else self.deja).update(str(x) for x in r.get('faites') or [])      # lu par un modèle local sans rien trouver : un agent plus fort peut encore le prendre
                        self.couts.setdefault(str(r.get('unite')), {}).update({str(m): int(n) for m, n, bien in r.get('couts') or [] if bien})
                    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
                        pass                                   # une ligne coupée : ce reçu-là est perdu, pas les autres
        except OSError:
            pass
        self.deja |= self.siens
        return dict(t, calage=self.caler(vus), couts=self.couts.get('jetons', {}))

    @staticmethod
    def caler(recus):
        """Combien de jetons fait un point, mesuré sur les sessions de cette machine : {agent: {offre, fenetre, jetons par point, points}}. Moins de trois points : trop peu pour le dire."""
        r = {}
        for x in reversed(recus):
            c = r.setdefault(x.get('agent'), {'offre': x.get('offre'), 'fenetre': x.get('fenetre'), 'jetons': 0, 'points': 0.0})
            if x.get('points') and x.get('offre') == c['offre'] and x.get('fenetre') == c['fenetre'] and c['points'] < 50:       # le passé lointain ne compte plus
                c['jetons'], c['points'] = c['jetons'] + int(x['jetons']), c['points'] + float(x['points'])
        return {a: dict(c, par_point=int(c['jetons'] / c['points'])) for a, c in r.items() if c['points'] >= 3}

    def lire_wiki(self):
        """Les sujets vérifiés du wiki, et eux seuls ; une donnée, montrée telle quelle."""
        o = lire_json(os.path.join(DEPOT, 'wiki', 'index.json'), {})
        texte = lambda x, n: x[:n] if isinstance(x, str) else ''
        liste = o.get('problematiques') if isinstance(o, dict) else None
        sujets = [{'id': texte(p.get('id'), 60), 'titre': texte(p.get('titre'), 300), 'etat': texte(p.get('etat'), 20)}
                  for p in (liste if isinstance(liste, list) else []) if isinstance(p, dict) and p.get('etat') in ('admise', 'tentée')]
        return {'sujets': [s for s in sujets if s['id'] and s['titre']][:5000]}

    # ------------------------------------------------------------ les travaux
    def lancer(self, travail, *a):
        threading.Thread(target=self._proteger, args=(travail, *a), daemon=True).start()

    def _proteger(self, travail, *a):
        try:
            travail(*a)
        except Exception as e:                                 # rien ne doit laisser l'écran bloqué sur « en cours »
            r = edition.refus(e)
            self.poser({self.regarder_agents: 'agent', self.regarder_github: 'github', self.donner: 'session', self.preparer_envoi: 'envoi', self.envoyer: 'envoi', self.envoyer_tout: 'envoi', self.envoyer_seul: 'envoi', self.regarder_sites: 'sites', self.rouvrir: 'sites', self.regarder_maj: 'maj', self.mettre_a_jour: 'maj', self.regarder_communaute: 'communaute', self.regarder_actifs: 'actifs', self.suivre_la_machine: 'machine'}.get(travail, 'cosmos'),
                       phase='refus', code=r.code, detail=r.detail)
        if travail == self.donner:
            self.apres_la_session()

    def demarrer(self):
        for t in (self.preparer, self.regarder_agents, self.regarder_github, self.regarder_sites, self.regarder_maj, self.chercher_du_neuf):
            self.lancer(t)
        threading.Thread(target=self.guetter, daemon=True).start()
        threading.Thread(target=self._proteger, args=(self.suivre_la_machine,), name='machine', daemon=True).start()      # à part, avec son nom : il dure autant que le lanceur, les autres finissent

    def suivre_la_machine(self):
        """Ce que l'accueil montre de cet ordinateur. Il est relu tant qu'une page est ouverte, et quand l'agent change ; la session, elle, le mesure elle-même avant chaque tâche.
        La carte graphique vient après, à part, une seule fois : son programme peut se taire sans retenir personne."""
        programmes, lue = ressources.nvidia(), []
        a_part = threading.Thread(target=self.regarder_la_carte, args=(programmes, lue), name='carte', daemon=True)
        while not self.fini.is_set():
            self.regard.clear()
            carte = lue[0] if lue else None                    # après « clear » : lue entre les deux, elle attendrait le regard suivant
            if self.pages or self.vue is None or self.vue.get('carte') != carte:
                self.regarder_machine(carte)
            if programmes and a_part.ident is None and not self.fini.is_set():
                a_part.start()
            self.regard.wait(ressources.RELIRE)

    def regarder_la_carte(self, programmes, lue):
        """Montrée, et rien d'autre : illisible, l'accueil s'en passe."""
        try:
            carte = ressources.carte(programmes, lambda c: ressources.demander_la_carte(c, self.vide))
        except Exception:
            return
        if carte:
            lue.append(carte)
            self.regard.set()

    def regarder_machine(self, carte=None):
        """Pour chaque réglage possible, combien d'agents cela ferait maintenant s'il n'y en avait aucun. Rien n'a bougé pour l'œil : la page n'est pas réveillée."""
        agent, m = self.choisi or {}, self.machine.mesurer()
        reglages = [{'mode': 'un'}, *({'mode': 'part', 'part': k / 10} for k in range(1, 11)), {'mode': 'adaptatif'}]
        choix = [dict(r, **dict(zip(('agents', 'limite'), ressources.combien(r, m, (), agent)))) for r in reglages]
        go = lambda n: round(n / ressources.GO, 1)
        dit = {'phase': 'lu', 'coeurs': m['coeurs'], 'memoire': go(m['memoire']), 'libre': go(m['libre'])} if m else {'phase': 'inconnu', 'coeurs': ressources.coeurs(), 'memoire': None, 'libre': None}
        dit.update(carte=carte, un_seul=ressources.un_seul(agent), choix=choix)
        avant, self.vue = self.vue, dit
        if avant is None or dict(avant, libre=0) != dict(dit, libre=0) or abs((avant['libre'] or 0) - (dit['libre'] or 0)) >= 0.5:
            self.poser('machine', True, **dit)
        else:
            self.vue = avant                                   # comparer à ce qui est montré, pas à la mesure d'avant : une lente dérive finit par se voir

    def regarder_agents(self, age=900):
        """Ce qui peut travailler ici : les outils officiels, les modèles locaux, les commandes de la personne. Puis ce qu'il reste à celui qui est choisi ;
        age : une lecture plus jeune, en secondes, sert encore. Deux de ces relectures se croisent parfois (un clic sur l'un, puis sur l'autre) : seule la dernière partie écrit, et tout d'un
        coup, sinon l'écran montrerait un agent et la session partirait avec l'autre."""
        with self.cond:
            self.relectures += 1
            tour, self.age = self.relectures, min(age, self.age)      # celle qu'on dépasse voulait peut-être du plus frais
            self.poser('agent', True, phase='cherche')
            self.poser('limites', True, phase='lecture')

        def montrer(agent, choisi=None, **limites):
            with self.cond:
                if tour == self.relectures:
                    self.choisi = choisi
                    self.poser('agent', True, **agent)
                    self.poser('limites', True, **limites)
                    self.regard.set()                          # un autre agent ne prend pas la même place
                    return True
        agents.completer()
        bons, casses = agents.trouver(self.vide)
        ici, autres = locaux.serveurs(), self.adaptateurs()
        choix = [dict(cle=a['cle'], nom=a['nom'], version=a['version'], famille='officiel', reserve=a['cle'] == 'codex' and sys.platform != 'win32') for a in bons]      # reserve : pas encore essayé sur ce système (BRANCHER.md)
        modeles = [{'cle': '%d/%s' % (s['port'], m), 'nom': m, 'serveur': s['nom'], 'empreinte': e} for s in ici for m, e in s['modeles'].items()]
        if modeles:
            voulu = next((m for m in modeles if m['cle'] == self.reglages['modele']), modeles[0])
            choix.append({'cle': 'local', 'nom': voulu['nom'], 'famille': 'local', 'modele': voulu['cle'], 'serveur': voulu['serveur'], 'empreinte': voulu['empreinte'], 'essai': self.essai(voulu)})
        choix += [{k: v for k, v in x.items() if k != 'fichier'} for x in autres]
        a = next((x for x in choix if x['cle'] == self.reglages['agent']), choix[0] if choix else None)
        dit = {'choix': choix, 'modeles': modeles, 'casses': casses, 'dossier': (os.path.relpath(self.donnees, DEPOT).replace(os.sep, '/') if agents._dans(self.donnees, DEPOT) else os.path.basename(self.donnees)) + '/lanceur/agents'}
        choisi = next((b for b in bons + autres if a and b['cle'] == a['cle']), a)
        if a and a['famille'] == 'autre':
            choisi = dict(lire_json(choisi['fichier'], {}), cle=a['cle'], famille='autre')
        elif a and a['famille'] == 'local':
            port, _, nom = a['modele'].partition('/')
            choisi = {'cle': 'local', 'famille': 'local', 'ecoute': True, 'metiers': ('controle',), 'lancer': ['{python}', '-B', os.path.join(ICI, 'local.py'), port, nom, '{metier}', '{vise}', '{dossier}']}
        if not a:
            return montrer(dict(dit, phase='casse' if casses else 'absent'), phase='sans')
        if a['famille'] != 'officiel':                         # ni abonnement ni facture à lire : on donne du temps
            return montrer(dict(a, **dit, phase='trouve', connecte=True, mode='temps', offre=None, argent=self.argent(a['famille'], payant=choisi.get('payant'))), choisi, phase='sans')
        if not montrer(dict(a, **dit, phase='trouve', connecte=None, mode='inconnu', offre=None, argent='peut_etre'), choisi, phase='lecture'):
            return
        l = self.lire_limites(choisi, self.age)
        if montrer(dict(a, **dit, phase='trouve', connecte=l['connecte'], mode=l['mode'], offre=l['offre'], cle_presente=l['cle_presente'], argent=self.argent('officiel', l)), choisi,
                   phase='lu' if l['fenetres'] else 'illisible', fenetres=l['fenetres'], payant=l['payant'], silence=l['silence'], lu_a=int(time.time())):
            self.age = 900

    def essai(self, m):
        """Ce qu'on sait de ce modèle : 'aucun', 'cours', ou le résultat de son examen."""
        r = self.essais.get(m['empreinte'])
        if self.essaye == m.get('modele', m['cle']):
            return {'phase': 'cours', 'fait': 0, 'sur': 0}
        return dict(r, phase='fini') if isinstance(r, dict) and r.get('version') == local.lire_epreuve()['version'] else {'phase': 'aucun'}

    def essayer(self):
        """L'examen du modèle local choisi : sur cet ordinateur, sans rien envoyer ni déposer."""
        a = self.etat['agent']
        with self.cond:
            if a.get('famille') != 'local' or self.essaye or self.fil and self.fil.is_alive():
                return
            modele = self.essaye = a['modele']
        self.stop_essai.clear()
        port, _, nom = modele.partition('/')

        def dire(**k):
            with self.cond:
                if self.etat['agent'].get('modele') == modele:
                    self.poser('agent', essai=dict(k, phase='cours'))
        dire(fait=0, sur=0)
        faute, lui = None, locaux.empreinte(modele)
        try:
            r = lui and local.epreuve(int(port), nom, dire, self.stop_essai)
            if locaux.empreinte(modele) != lui or not lui:
                raise local.Panne('Ce modèle a changé pendant son examen.', 'change')
            if r:
                self.essais[lui] = r
                f = os.path.join(self.a_moi, 'essais.json')
                with open(f + '.neuf', 'w', encoding='utf-8') as x:      # personne n'attend ce fil à la fermeture : coupé ici, il ne doit pas emporter les examens déjà passés
                    json.dump({k: e for k, e in self.essais.items() if EMPREINTE.fullmatch(k)}, x, ensure_ascii=False, indent=1)
                os.replace(f + '.neuf', f)
        except local.Panne as e:
            faute = {'phase': 'panne', 'detail': str(e), 'code': e.code, 'mots': list(e.mots)}
        finally:
            self.essaye = None
        with self.cond:
            if self.etat['agent'].get('modele') == modele:
                self.poser('agent', empreinte=lui, essai=faute or self.essai({'cle': modele, 'empreinte': lui}))

    def adaptateurs(self):
        """Les commandes que la personne a branchées elle-même : un petit fichier chacune, dans son dossier de données. La page les choisit par leur nom, elle ne les écrit jamais."""
        d, r = os.path.join(self.a_moi, 'agents'), []
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            nom, ext = os.path.splitext(f)
            o = lire_json(os.path.join(d, f)) if ext == '.json' and nom != 'exemple' and PERMIS['agent'].fullmatch('autre:' + nom) else None
            if isinstance(o, dict) and isinstance(o.get('lancer'), list) and o['lancer'] and all(isinstance(x, str) for x in o['lancer']):
                r.append({'cle': 'autre:' + nom, 'nom': str(o.get('nom') or nom)[:60], 'famille': 'autre', 'fichier': os.path.join(d, f)})
        return r

    def regarder_github(self):
        self.poser('github', True, phase='cherche')
        self.poser('github', True, **agents.github(self.vide))

    # ------------------------------------------------------------ les sites fermés sur la parole d'un agent
    def regarder_sites(self, geste=None, site=None):
        """Un site qui refuse un agent est fermé pour tous ceux de cet ordinateur. L'agent a pu se tromper, ou être trompé par un texte : la personne voit la liste, et décide. geste : le faire
        d'abord ; ce qu'il rend est dit à l'écran. fin : le site se rouvre seul à cette heure. Un outil plus ancien ne sait pas le dire : la liste reste vide."""
        try:
            N = session.wiki(DEPOT, ('cosmos', 'nouveaute.py'))
        except OSError:
            N = None
        if not hasattr(N, 'declarees') or not hasattr(N, 'rouvrir'):
            return
        faute, reste, code = None, None, {}
        try:
            if geste:
                reste = geste(N)
        except (N.Faute, N.Refus, OSError) as e:
            faute = edition.sans_chemin(str(e))[:300]
            code = {'code': 'ecrire', 'mots': []} if isinstance(e, OSError) else conduite.code_de(faute, FAUTES_SITES)
        try:
            liste = [{'site': str(x['site'])[:200], 'raison': str(x['raison'])[:120], 'quand': self._heure(x.get('quand')), 'fin': self._fin(x.get('fin'))} for x in N.declarees()][:200]
        except (N.Faute, N.Refus, OSError) as e:
            liste, faute, site = [], edition.sans_chemin(str(e))[:300], None
        self.poser('sites', True, liste=liste, faute=faute, site=faute and site, reste=reste, **code)

    @staticmethod
    def _heure(t):
        try:
            return int(datetime.datetime.strptime(str(t), '%Y-%m-%dT%H:%M:%S%z').timestamp())
        except (ValueError, OverflowError, OSError):
            return None

    @staticmethod
    def _fin(t):
        """L'heure de fin, ou None : sans terme, ou si loin que c'est pareil."""
        return int(t) if type(t) in (int, float) and 0 < t < time.time() + 366 * 86400 else None

    def rouvrir(self, site):
        def geste(N):
            x = N.rouvrir(site)
            avant = x.get('remplace') if isinstance(x, dict) else None      # ce que l'outil, ou une personne, avait écrit avant l'agent : cela revient
            if hasattr(N, 'encore_ferme'):                     # une autre ligne peut le fermer aussi : un sous-domaine, la récolte
                avant = N.encore_ferme(site)
            fin = avant.get('fin') if isinstance(avant, dict) else None
            return {'site': site, 'fin': self._fin(fin)} if avant and not (type(fin) in (int, float) and fin <= time.time()) else None
        self.regarder_sites(geste, site)

    # ------------------------------------------------------------ la page Communauté
    def regarder_communaute(self):
        """Elle vient de s'ouvrir : ce qui se calcule ici, sans rien demander à personne. Les panneaux d'avant restent à l'écran pendant ce temps."""
        self.poser('communaute', phase='cherche')
        a = self.choisi or {'cle': None}
        S = session.Session(DEPOT, self.a_moi, self.selon_la_machine(a), None, 'chercher', (), None, {}, deja=self.deja | (self.lues if a['cle'] == 'local' else set()))
        index, atelier = (lire_json(os.path.join(DEPOT, ou, 'index.json')) for ou in ('wiki', 'atelier'))
        titres = dict(communaute.titres_en_chemin(atelier), **{s['id']: s['titre'] for s in self.etat['wiki']['sujets']})
        r = communaute.panneaux(S, index, titres, self.siens, self.etat['github'].get('compte'), self.memoire.avant.get('lignes'))
        lignes, numero = r.pop('lignes'), r.pop('numero')
        tableau = communaute.tableau(DEPOT, communaute.titres(atelier, 'deja_faits', 'a_verifier', 'pistes'), communaute.titres(index, 'problematiques'), numero, time.time())      # à montrer, et rien d'autre : aucune tâche ne se choisit d'après lui
        self.poser('communaute', True, phase='pret', depuis=self.memoire.avant.get('visite'), tableau=tableau, **r)
        if lignes is not None:
            self.memoire.garder(lignes=lignes, visite=int(time.time()))

    def regarder_actifs(self):
        """La page le demande tant qu'elle est ouverte, et elle seule : page fermée, rien n'est lu. Si c'est trop tôt, rien n'est lu non plus. Le dépôt est celui d'edition.json, jamais celui des réglages."""
        vu = {}
        if self.source and self.etat['github']['phase'] == 'relie':
            communaute.lire_actifs(self.memoire, session.wiki(DEPOT), self.source, self.vide)
            vu = self.memoire.actifs(int(time.time()))
        if vu != self.etat['actifs']:
            self.poser('actifs', True, **vu)

    def selon_la_machine(self, agent):
        """L'agent, sans les métiers qui calculent si ce processeur ne sait pas prouver un calcul. relit : s'il savait refaire le travail d'un autre, il peut encore relire un contrôle."""
        metiers = agent.get('metiers') or session.MINUTES
        return agent if self.etat['preuves'] else dict(agent, metiers=tuple(m for m in metiers if m not in session.CALCULENT), relit='rejeu' in metiers)

    # ------------------------------------------------------------ mettre à jour cette copie
    def regarder_maj(self):
        avant, sujets = maj.en_cours(self.verrou_maj) and maj.tete(DEPOT), {s['id'] for s in self.etat['wiki']['sujets']}
        if not avant:
            return self.poser('maj', True, **maj.regarder(DEPOT, self.source))
        self.poser('maj', True, phase='cours')                 # lancée d'ici, puis la fenêtre a été fermée : elle va au bout toute seule. D'ici là, ni session, ni seconde mise à jour
        while maj.en_cours(self.verrou_maj):
            if self.fini.wait(0.5):
                return
        apres = maj.tete(DEPOT)
        if apres == avant:                                     # refusée, ou rien de neuf : personne n'est plus là pour le savoir
            return self.poser('maj', True, **maj.regarder(DEPOT, self.source))
        self.mise_a_jour(maj.venu(DEPOT, avant, apres), sujets)

    def guetter(self):
        while not self.fini.wait(TROIS_HEURES):
            self.chercher_du_neuf()

    def chercher_du_neuf(self, attendre=0):
        """Y a-t-il une version plus récente ? Demandé à l'ouverture, toutes les trois heures, et à la fin de chaque session ; jamais plus souvent. Ce n'est qu'une question : aucun fichier ne change, et
        une réponse qui manque ne se voit pas. Pas après un refus de GitHub (au_repos). Git est déjà en ligne pour autre chose : à l'ouverture et aux trois heures, elle passe son tour ;
        à la fin d'une session, où un envoi part souvent au même moment, elle attend qu'il ait fini, « attendre » secondes au plus."""
        if not self.question.acquire(timeout=attendre):
            return
        try:
            if self.fini.is_set() or self.au_repos():          # regardé une fois son tour pris : pendant l'attente, GitHub a pu refuser, ou le lanceur se fermer
                return
            sait, numero = maj.du_neuf(DEPOT, self.source, self.vide)
            if sait == 'refus':
                self.refuser(git=True)
            if sait not in ('dit', 'ailleurs'):                # rien appris : l'écran reste comme il est, et la prochaine fois viendra
                return
            while not self.fini.is_set():
                tour = self.tour_maj
                deja = sait != 'dit' or maj.deja_la(DEPOT, numero)
                if deja is None:
                    return
                with self.cond:
                    if tour == self.tour_maj:                  # sinon une mise à jour a fini pendant qu'on comparait : comparer encore, à ce qui est là maintenant
                        if deja == self.etat['neuf']['la']:
                            self.poser('neuf', la=not deja, armee=not deja and self.etat['neuf']['armee'])
                        return
        except Exception:                                      # personne n'a rien demandé : une panne d'ici ne s'affiche pas
            pass
        finally:
            self.question.release()

    def en_ligne(self, faire, *a, seul=False):
        """Mettre à jour ou préparer l'envoi : git va chez GitHub. Jamais en même temps que la question sans clic : si elle est en route, on attend qu'elle finisse ; elle, pendant ce temps-là, passe son tour, ou l'attend à la fin d'une session.
        GitHub refuse : elle ne sera plus posée avant la prochaine ouverture, ni dans l'heure. Un clic de la personne, lui, reste permis. seul : personne n'a cliqué ; si GitHub a refusé pendant l'attente, rien ne lui est demandé."""
        with self.question:
            if seul and self.au_repos():
                raise envoi.Envoi('GitHub ne répond pas : il vient de refuser une autre demande')
            try:
                return faire(*a)
            except Exception as e:
                if maj.NON.search(str(e)):
                    self.refuser(git=True)
                raise

    def depots(self):
        """Ceux à qui ce lanceur parle : le dépôt de cette copie, et celui des envois. Presque toujours le même."""
        return {d.lower() for d in (self.source, self.reglages['depot']) if d}

    def refuser(self, git=False):
        """GitHub vient de refuser, avec ou sans clic : une heure sans rien lui demander sans clic, écrite pour un lanceur rouvert. git : et rien non plus tant que ce lanceur reste ouvert."""
        self.refusee = self.refusee or git
        for d in self.depots():
            self.reseau.repos.refuser(d)

    def au_repos(self):
        """Après un refus de GitHub, d'où qu'il vienne, rien ne lui est demandé sans un clic. Jamais appelé en tenant « cond » : une demande en route garde le fichier du repos jusqu'à sa réponse."""
        return self.refusee or any(self.reseau.repos.jusqu_a(d) for d in self.depots())

    def armer(self, oui):
        """Un clic pendant une session : la mise à jour partira quand elle sera bien finie, et pas avant ; un second clic l'annule. L'accord ne vaut que pour cette session, et n'est écrit nulle part."""
        with self.cond:
            if not isinstance(oui, bool) or oui and not (self.etat['neuf']['la'] and self.etat['session']['phase'] in EN_COURS and self.etat['maj']['phase'] in PRETE):
                raise ValueError('pas maintenant')
            self.poser('neuf', armee=oui)

    def apres_la_session(self):
        """Dans le fil de la session, une fois qu'elle est finie : tant qu'il vit, aucune autre ne s'ouvre. La mise à jour demandée pendant qu'elle travaillait ; sinon, la question à GitHub.
        Refusée ou en panne, rien ne part : le lanceur qui se rouvre emporterait l'écran qui dit pourquoi. Le bouton revient, et la personne décide."""
        with self.cond:
            finie, armee = self.etat['session']['phase'] == 'finie', self.etat['neuf']['armee']
        if finie and armee:                                    # une mise à jour attend : ce qui est fini part d'abord, ici même
            self._proteger(self.envoyer_seul, True)
        elif finie:                                            # sinon dans un fil à part : LANCER et ARRÊTER restent libres pendant l'envoi
            self.lancer(self.envoyer_seul, True)
        with self.cond:
            s = self.etat['session']                           # maintenant : pendant l'attente, la personne peut quitter cet écran
            bien = s['phase'] == 'finie' and s.get('raison') not in RATEE
            while bien and self.etat['neuf']['armee'] and not self.fini.is_set() and (self.essaye or self.tout or self.seul or self.etat['envoi']['phase'] in ('prepare', 'envoie')):      # un examen, un envoi : eux aussi se servent des outils
                self.cond.wait(0.5)
            part = bien and self.etat['neuf']['armee'] and not self.fini.is_set() and self.etat['maj']['phase'] in PRETE
            if self.etat['neuf']['armee']:
                self.poser('neuf', armee=False)
            if part:
                self.poser('maj', phase='cours')
        if part:
            self._proteger(self.mettre_a_jour)
        elif self.etat['session']['phase'] == 'finie' and not self.fini.is_set():
            self.lancer(self.chercher_du_neuf, 150)            # préparer un envoi prend 120 secondes au plus (envoi.preparer)

    def mettre_a_jour(self):
        avant = {s['id'] for s in self.lire_wiki()['sujets']}
        try:
            r = self.en_ligne(maj.recevoir, DEPOT, self.source, self.verrou_maj)
        except edition.Refus as e:
            return self.poser('maj', True, **dict(maj.regarder(DEPOT, self.source), phase='refus', code=e.code, detail=e.detail, **e.nombres))
        self.mise_a_jour(r, avant)

    def mise_a_jour(self, r, avant):
        wiki, dit = self.lire_wiki(), maj.regarder(DEPOT, self.source)
        suite = {'billet': secrets.token_urlsafe(32), 'mot': secrets.token_urlsafe(32)} if r['outils'] and self.relance else None
        with self.cond:
            self.tour_maj += 1
            self.poser('wiki', True, **wiki)
            self.poser('neuf', True, la=False, armee=False, retour=None)
            self.poser('maj', True, **dict(dit, phase='faite', neufs=len({s['id'] for s in wiki['sujets']} - avant), **r, **({'suite': suite} if suite else {})))
        if r['outils']:                                        # ce programme-ci est l'ancien : il s'en va, sinon le raccourci rouvrirait sa fenêtre à la place du nouveau
            s = self.etat['session']
            if not self.fini.wait(3):                          # le temps que la page lise la nouvelle ; arrêté entre-temps par la personne, il ne rouvre rien
                self.suite = suite and dict(suite, session=len(s.get('deposes') or []) if s['phase'] == 'finie' else None)
            self.arreter()

    def installee(self):
        """Le dossier d'une édition déjà là : celle qui est voulue, sinon la première."""
        for nom in sorted(os.listdir(self.editions)) if os.path.isdir(self.editions) else []:
            f = os.path.join(self.editions, nom, 'racine.txt')
            if os.path.isfile(f) and (not self.empreinte or edition.P.empreinte_fichier(f)[:32] == self.empreinte.lower()):
                return os.path.dirname(f)

    def preparer(self, recharger=False):
        """Du disque à l'écran : chercher l'édition, la charger s'il le faut, tout comparer, puis ouvrir le ciel. Un seul de ces travaux à la fois."""
        with self.cond:
            if self.travail and self.travail.is_alive() and self.travail is not threading.current_thread():
                return
            self.travail = threading.current_thread()
        self.pause.clear()
        self.rendre_les_fichiers()
        d = self.installee()
        if (recharger or not d) and not self.origine:
            return self.poser('cosmos', True, phase='absent')
        t0, dernier, debut = time.monotonic(), [0.0], {}       # debut : les derniers nombres, et ce qui était déjà là au premier (« la »), qui ne compte pas dans le débit

        def dire(**k):
            debut.update(k)
            if time.monotonic() - dernier[0] > 0.15 or k.get('total') is not None:
                dernier[0], s = time.monotonic(), time.monotonic() - t0
                self.poser('cosmos', **k, debit=int((debut['fait'] - debut.setdefault('la', debut['fait'])) / s) if s > 1 else None)
        try:
            if recharger or not d:
                self.poser('cosmos', True, phase='chargement', fait=0, total=0)
                d = edition.charger(self.origine, self.editions, dire, self.pause, self.empreinte)
            self.poser('cosmos', True, phase='controle', fait=0, total=0)
            t0 = time.monotonic()
            debut.clear()
            edition.suivre_origine(d, self.origine)
            r = edition.controler(d, self.empreinte, dire, self.pause)
            self.poser('cosmos', True, phase='ouverture')
            absents = [x for x in edition.P.LOTS if x not in r.lots]
            dit = {'nom': r.nom, 'empreinte': r.empreinte, 'publications': r.tables['publications'].nombre if 'publications' in r.tables else 0, 'manquent': absents, 'verifie': self.empreinte is not None}
            try:
                self.ciel = ciel.Ciel(edition.Lecteur(d, r, self.pause), self.monde)
                dit['ciel'] = True
            except edition.Refus as e:
                if e.code != 'ciel_absent':
                    raise
                self.ciel, dit['ciel'] = None, False
            self.poser('cosmos', True, phase='pret', **dit)
        except edition.Refus as e:
            if e.code == 'arret':
                return self.poser('cosmos', True, phase='pause')
            self.poser('cosmos', True, phase='refus', code=e.code, detail=e.detail, abime=bool(self.origine) and e.code in ('empreinte', 'incomplete', 'illisible', 'trop_grande', 'deja'), **e.nombres)

    def rendre_les_fichiers(self):
        c, self.ciel = self.ciel, None
        if c:
            c.lecteur.fermer()

    def reparer(self):
        """L'édition du disque est abîmée : ce qui est faux est mis de côté (jamais effacé), puis redemandé. La racine d'abord, s'il le faut : les fichiers se jugent ensuite d'après la bonne."""
        s = self.etat['cosmos']
        autre = os.path.join(self.editions, s['nom']) if s.get('code') == 'deja' and s.get('nom') else None      # sa racine n'est pas celle qu'on attend : fausse, ou d'une autre édition du même nom
        self.rendre_les_fichiers()
        for _ in range(2):
            d = autre or self.installee()
            faux = edition.ecarter(d, self.empreinte, bool(autre)) if d and self.origine else []
            self.preparer(recharger=True)
            if 'racine.txt' not in faux or self.etat['cosmos'].get('code') != 'empreinte':
                return
            autre = None

    def dehors(self, adresse):
        """Un lien vers le web s'ouvre dans le navigateur habituel de la personne : notre fenêtre a éteint ce qui prévient des faux sites (DISCRET), et ces liens viennent d'inconnus.
        La page a déjà jugé celui-ci (« adresseMontree », espace.js) : ici, jamais plus large."""
        a = quote(adresse, safe="%:/?#[]@!$&'()*+,;=") if isinstance(adresse, str) else ''
        m = DEHORS.fullmatch(a)
        if not m or not droits._DU_WEB.fullmatch(m[1].lower()) or not webbrowser.open(a):
            raise ValueError('adresse refusée')

    # ------------------------------------------------------------ ce que la page peut demander
    def agir(self, action, o):
        if action == 'reessayer':
            self.lancer(self.preparer)
        elif action == 'reparer':
            self.lancer(self.reparer)
        elif action == 'pause':
            self.pause.set()
        elif action == 'agent':
            self.lancer(self.regarder_agents, 60)
        elif action == 'essayer':
            self.lancer(self.essayer)
        elif action == 'averti':                               # l'avertissement, lu et accepté pour cet agent-là, pas pour les autres
            if o.get('agent') != self.etat['agent'].get('cle') or not o.get('agent'):
                raise ValueError('un autre agent')
            self.regler('averti', sorted({*self.reglages['averti'], o['agent']}))
        elif action == 'github':
            self.lancer(self.regarder_github)
        elif action == 'communaute':
            self.lancer(self.regarder_actifs)
            self.lancer(self.regarder_communaute)
        elif action == 'reseau':                               # la personne accepte, ou non, que ses tâches en cours se voient sur GitHub : des tickets publics, sous son compte
            self.reseau.accorder(o.get('accord'))
        elif action == 'actifs':
            self.lancer(self.regarder_actifs)
        elif action == 'rouvrir':
            if o.get('site') not in [x['site'] for x in self.etat['sites']['liste']]:
                raise ValueError('ce site n\'est pas dans la liste')
            self.lancer(self.rouvrir, o['site'])
        elif action == 'maj':
            with self.cond:                                    # le même fil que les sessions : l'un ou l'autre, jamais les deux
                if maj.en_cours(self.verrou_maj) or self.fil and self.fil.is_alive() or self.essaye or self.tout or self.seul or self.etat['envoi']['phase'] in ('prepare', 'envoie') or self.etat['maj']['phase'] not in PRETE:
                    raise ValueError('pas maintenant')
                self.fil = threading.Thread(target=self._proteger, args=(self.mettre_a_jour,), daemon=True)
                self.poser('maj', phase='cours')
                self.fil.start()
        elif action == 'armer':
            self.armer(o.get('oui'))
        elif action == 'regler':
            self.regler(o.get('cle'), o.get('valeur'))
        elif action == 'partir':
            self.partir(o)
        elif action == 'arreter':
            self.stop_essai.set()
            if self.fil and self.fil.is_alive() and self.etat['maj']['phase'] != 'cours':      # même pendant la préparation : l'agent n'est alors pas ouvert du tout
                self.stop.set()
                self.poser('session', phase='arrete')
                if self.session:
                    self.session.arreter()
        elif action == 'ranger':
            if self.etat['session']['phase'] in ('finie', 'refus'):
                self.poser('session', True, phase='aucune')
                if not (self.tout or self.seul):               # un envoi est en route : il finit, et son compte reste à lire
                    self.poser('envoi', True, phase='aucun')
        elif action == 'preparer_envoi':
            with self.cond:                                    # la page dit déjà « Je prépare… » : tout ce qui suit la fait redessiner
                if self.etat['maj']['phase'] == 'cours' or maj.en_cours(self.verrou_maj):
                    self.poser('envoi')
                    self.pas_de_maj()
                if self.seul:                                  # un tour sans clic : s'il ne prépare rien, la liste vient juste après lui
                    self.clic = True
                    self.poser('envoi', **{'clic': True} if self.etat['envoi']['phase'] == 'aucun' else {})
                elif self.tout:                                # pendant un envoi, la liste à l'écran est celle qui part
                    self.poser('envoi')
                else:
                    self.lancer(self.preparer_envoi)
        elif action == 'site':                                 # sans « gh » : le formulaire s'ouvre dans le navigateur de la personne, où elle est déjà connectée ; elle colle le texte
            c = self.colis.get(o.get('colis'))
            if c and self.reglages['depot']:
                with self.cond:
                    self.rates.add(c['nom'])                   # parti peut-être par le navigateur : le lanceur ne le renverra pas de lui-même
                self.noter_suivi()
                webbrowser.open('https://github.com/%s/issues/new?title=%s' % (self.reglages['depot'], quote(c['titre'])))
        elif action == 'dehors':
            self.dehors(o.get('adresse'))
        elif action == 'envoyer':
            self.pas_de_maj()
            self.lancer(self.envoyer, o.get('colis'))
        elif action == 'envoyer_tout':
            self.pas_de_maj()
            self.lancer(self.envoyer_tout)
        elif action == 'quitter':
            self.arreter()
        else:
            raise ValueError('action inconnue')

    # ------------------------------------------------------------ donner
    def pas_de_maj(self):
        """Pendant une mise à jour, les outils changent. Le verrou dit aussi celle d'un lanceur refermé depuis."""
        if self.etat['maj']['phase'] == 'cours' or maj.en_cours(self.verrou_maj):
            raise ValueError('une mise à jour est en cours')

    def partir(self, o):
        """Vérifie la demande, puis ouvre la session dans son fil. Tout ce qui coûte exige l'accord donné à l'écran, redemandé à chaque fois si c'est de l'argent."""
        sujets, don = o.get('sujets') or [], o.get('don') or {}
        with self.cond:                                        # d'un seul coup : un fil relit peut-être l'agent, et la session part avec celui qu'on vérifie ici
            a, choisi, voulu = self.etat['agent'], self.choisi, self.genre_du_don()
        if not choisi or a.get('cle') != choisi.get('cle') or o.get('agent', a.get('cle')) != a.get('cle'):      # celui de l'écran, celui qu'on juge et celui qu'on lance : un seul
            raise ValueError('un autre agent')
        self.pas_de_maj()
        connus = {s['id'] for s in self.etat['wiki']['sujets']}
        v, genre, metier = don.get('valeur'), don.get('genre'), o.get('metier')      # metier : ce que J'Y VAIS a préparé, ou None
        annonce = o.get('agents', 1)                           # le nombre d'agents que l'écran montrait au clic : la session n'en ouvre jamais plus. Une page d'avant ne le dit pas : un seul
        if o.get('travail') not in ('chercher', 'resoudre') or not isinstance(sujets, list) or not set(sujets) <= connus or voulu is None or genre != voulu \
                or isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= {'part': 100, 'dollars': 1000, 'jetons': 1e9, 'minutes': 1440}.get(genre, 0) \
                or metier is not None and metier not in session.PREMIERS[o['travail']] \
                or type(annonce) is not int or not 1 <= annonce <= ressources.PLAFOND:
            raise ValueError('demande de session illisible')
        if a.get('famille') == 'local' and (o['travail'] != 'chercher' or not a['essai'].get('sait')):
            raise ValueError('ce modèle n\'a pas réussi son examen')
        if o['travail'] == 'resoudre' and not self.etat['preuves']:
            raise ValueError('cet ordinateur ne fait pas de preuve (processeur.py)')
        argent = a.get('argent', 'peut_etre')
        if a['cle'] not in self.reglages['averti'] or argent != 'non' and o.get('accord') != {'agent': a['cle'], 'argent': argent, 'genre': genre, 'valeur': v}:
            raise ValueError('il manque un accord')            # un oui vaut pour cet agent, cette façon de payer et cette somme ; tout changement en demande un autre
        with self.cond:
            if self.fil and self.fil.is_alive():
                return
            self.stop.clear()
            self.fil = threading.Thread(target=self._proteger, args=(self.donner, o['travail'], sujets, metier, genre, float(v), argent, a, choisi, annonce), daemon=True)
            if not (self.tout or self.seul or self.en_vol):    # un envoi est en route : il finit, son compte reste à lire
                self.poser('envoi', True, phase='aucun')
            self.poser('neuf', armee=False, retour=None)
            self.poser('session', True, phase='prepare', travail=o['travail'], genre=genre, valeur=v, annonce=annonce)
            self.fil.start()                                   # avant de rendre le verrou : sinon une seconde demande, au même instant, ouvrirait une seconde session

    def genre_du_don(self):
        """Ce que la jauge règle, d'après l'agent choisi. La page montre la même chose ; c'est ici que ça se décide."""
        a, l = self.etat['agent'], self.etat['limites']
        if a['phase'] != 'trouve' or a.get('connecte') is False or l['phase'] == 'lecture':
            return None
        if a['mode'] == 'temps':
            return 'minutes'
        if a['mode'] == 'cle':
            return 'dollars' if a['cle'] == 'claude' else 'jetons'
        return 'part' if l.get('fenetres') else 'jetons'

    def donner(self, travail, sujets, metier, genre, valeur, argent, a, choisi, annonce=1):
        """metier : à faire d'abord, ou None. a, choisi : l'agent tel qu'il était quand la personne a dit oui, à l'écran et ici. annonce : le nombre d'agents qu'elle a vu."""
        agent, cle, eq = self.selon_la_machine(dict(choisi, offre=a.get('offre'))), self.reglages['payer'] == 'cle', self.etat['equivalences']
        fenetre = pris = par_point = None
        if agent['cle'] == 'local' and locaux.empreinte(a['modele']) != a['empreinte']:      # même nom, autre modèle : son examen ne vaut plus
            self.lancer(self.regarder_agents)
            raise edition.Refus('modele', '')
        if a['famille'] == 'officiel':                         # relu juste avant : la personne a pu travailler, ou changer de façon de payer, entre-temps
            l = self.lire_limites(agent, 0 if genre == 'part' else 900)
            if RANG[self.argent('officiel', l)] > RANG[argent] or l['connecte'] is False:
                self.lancer(self.regarder_agents)
                raise edition.Refus('argent' if l['connecte'] is not False else 'deconnecte', '')
        if genre == 'part':
            f = next((x for g in ('semaine', 'cinq_heures', 'modele') for x in l['fenetres'] if x['genre'] == g), None)
            if not f:
                raise edition.Refus('limites', 'le pourcentage n\'est plus lisible')
            fenetre, pris = f['genre'], f['pris']
            valeur = min(valeur, 100 - pris)
            par_point = self.par_point(agent, fenetre)
            if valeur <= 0:
                raise edition.Refus('plein', '')
        self.seuls, self.vus, self.sujets, self.a_la_fin = 0, 0, set(), False
        self.poser('envoi', repos=False)                       # celui d'avant est peut-être fini : le premier travail déposé le dira
        s = self.session = session.Session(DEPOT, self.a_moi, agent, session.Don(genre, valeur, eq['compter'], fenetre, pris, par_point), travail, sujets,
                                           self.dire_session, eq, argent != 'non', cle, self.deja | (self.lues if agent['cle'] == 'local' else set()), self.couts.get('secondes' if genre == 'minutes' else 'jetons'), self.plus,
                                           minutes={'controle': min(480, max(60, 2 * a['essai']['minutes']))} if agent['cle'] == 'local' else None,
                                           relire=lambda: {f['genre']: f['pris'] for f in self.lire_limites(agent)['fenetres']}, premier=metier, parmi=lambda: self.memoire.parmi(int(time.time())), nom=lambda: self.reglages['nom_au_tableau'],
                                           places=lambda ages: self.machine.permis(self.reglages['puissance'], ages, agent), annonce=annonce, reseau=self.reseau)
        if self.fini.is_set() or self.stop.is_set():
            s.arreter('fermee' if self.fini.is_set() else 'personne')
        try:
            relie, force = self.etat['github']['phase'] == 'relie', lambda: reseau.ordinateur(self.reglages['puissance'], self.machine.mesurer(), agent)
            with self.reseau.autour(s, self.source if relie else None, self.vide, self.etat['github'].get('compte'), force):      # le dépôt d'edition.json, jamais celui des réglages
                r = s.faire()
        finally:
            self.session = None
        session.noter(self.a_moi, r)
        with self.cond:
            self.etat['don'], self.etat['wiki'] = self.lire_recus(), self.lire_wiki()
        self.poser('session', phase='finie', **{k: r[k] for k in ('raison', 'secondes', 'jetons', 'dollars', 'points', 'taches', 'ensemble', 'deposes', 'journal')}, panne=edition.sans_chemin((r['pannes'] or [''])[-1]) or None)
        self.lancer(self.regarder_agents, 0)
        self.lancer(self.regarder_sites)

    def par_point(self, agent, fenetre):
        """Jetons comptés pour un point, d'après les sessions de cette machine, ou None. La personne a changé d'offre : les rapports publiés font le pont."""
        c = self.etat['don']['calage'].get(agent['cle'])
        if not c or c['fenetre'] != fenetre:
            return None
        r = self.etat['equivalences'].get('offres', {}).get(agent['cle'], {})
        return c['par_point'] if c['offre'] == agent['offre'] else c['par_point'] * r[agent['offre']] / r[c['offre']] if agent['offre'] in r and c['offre'] in r else None

    def preparer_envoi(self, seul=False):
        self.poser('envoi', True, phase='prepare')
        try:
            colis, restent = self.en_ligne(envoi.preparer, DEPOT, self.reglages['nom_au_tableau'], seul=seul)
        except envoi.Envoi as e:
            if not re.search('clone git|git clone|ne répond pas|ownership|unsafe repository', str(e)):
                r = edition.Refus('inconnue', str(e))
            elif self.etat['maj']['phase'] == 'zip' or not os.path.exists(os.path.join(DEPOT, '.git')):
                r = edition.Refus('zip', str(e))
            else:
                r = maj.illisible(DEPOT) or edition.Refus('ecrire' if maj.panne(str(e)) == 'ecrire' else 'reseau', str(e)) if agents.places('git') else edition.Refus('sans_git', str(e))
            return self.poser('envoi', True, phase='refus', code=r.code, detail=r.detail, **r.nombres)
        if not self.etat['preuves']:                           # même un calcul fait à côté du lanceur : personne ne pourrait savoir s'il se rejoue
            calculs = [c for c in colis if envoi.calcule(session.wiki(DEPOT), c)]
            colis = [c for c in colis if c not in calculs]
            restent = restent + [{'id': c['titre'].rsplit(', ', 1)[-1], 'pourquoi': 'un calcul fait ici ne se rejoue peut-être pas ailleurs. Il faut un processeur Intel ou AMD, sous Windows ou Linux.', 'code': 'calcul', 'mots': []} for c in calculs]
        with self.cond:
            self.colis = {c['nom']: c for c in colis if not self.adresse_partie(c['nom'])}      # déjà parti d'ici vers ce wiki : montré avec son ticket, et plus jamais proposé
            self.poser('envoi', True, phase='pret', colis=[dict(c, adresse=self.adresse_partie(c['nom'])) for c in colis], restent=restent)
            for nom, c in self.colis.items():                  # un ticket déjà créé dont la suite n'est pas partie : il est gardé, un nouvel essai n'envoie qu'elle
                if nom in self.tickets:
                    c['ticket'] = self.tickets[nom]

    def envoyer(self, nom):
        """Un colis. Le ticket est public dès sa création : la page l'a dit avant, au clic sur ce colis ou, pour un envoi fait par le lanceur, avant le départ de la session.
        Rend vrai s'il est parti, faux s'il a raté, None si rien n'a été demandé à GitHub."""
        with self.cond:
            c = self.colis.get(nom)
            if not c or nom in self.en_vol or not self.reglages['depot'] or self.etat['github']['phase'] != 'relie' or self.etat['envoi']['phase'] != 'pret':
                return                                         # en_vol : ce colis est déjà en train de partir, même si l'écran a été refait entre-temps
            if self.du_jour() >= ENVOIS_JOUR:                  # le plafond du wiki vaut aussi pour un clic : un ticket de plus serait refusé là-bas
                self.poser('envoi', plein=True)
                return
            self.en_vol.add(nom)
            self.rates.add(nom)                                # douteux tant que GitHub n'a pas répondu, et écrit avant de partir : un lanceur coupé en plein envoi ne le renverra pas de lui-même
            self.poser('envoi', phase='envoie')
        self.noter_suivi()
        faute, adresse = None, None
        try:
            adresse = envoi.deposer(c, self.reglages['depot'], self.vide)
            self.noter_parti(nom, adresse)
        except envoi.Envoi as e:
            faute = edition.sans_chemin(str(e))[:300]
            self.refuser()                                     # au clic aussi, et avant de rendre la main : un tour sans clic attend peut-être juste derrière
        finally:
            with self.cond:
                self.en_vol.discard(nom)
                if adresse is None:                            # pas parti, ou parti sans le dire : il reste douteux, seul un clic le renvoie
                    if c.get('ticket'):
                        self.tickets[nom] = c['ticket']
                else:
                    self.colis.pop(nom, None)
                    self.rates.discard(nom)
                    self.tickets.pop(nom, None)
                    self.dus -= self.portes(c)
                    self.sujets.add(c['titre'].rsplit(', ', 1)[-1])
            self.noter_suivi()
        self.poser('envoi', phase='pret', faute=faute, colis=[dict(x, adresse=adresse) if x['nom'] == nom else x for x in self.etat['envoi'].get('colis') or []],
                   repos=bool(self.dus) and (adresse is None or bool(self.etat['envoi'].get('repos'))))      # la ligne du repos s'en va avec le dernier travail dû
        return adresse is not None

    def envoyer_sans_clic(self, nom):
        """Un colis que le lanceur envoie de lui-même. Jamais pendant le repos de ce dépôt, commun avec le tableau et la page Communauté : le colis n'est alors pas touché. Le repos est noté avant la demande,
        et seul un envoi réussi le lève : un refus, une panne ou un lanceur fermé au milieu le laissent."""
        with self.reseau.repos.demande(self.reglages['depot'] or '') as bon:
            if bon and (nom in self.rates or self.envoyer(nom) is not False):      # devenu douteux depuis le début du tour, par un clic : seul un clic le renvoie
                bon()

    def lire_partis(self):
        """Les colis déjà déposés depuis cet ordinateur, et leur ticket. Le nom d'un colis est l'empreinte de son texte : le même texte ne part donc jamais deux fois."""
        lus = lire_json(os.path.join(self.a_moi, 'envoyes.json'), {})
        return {k: [v[0], int(v[1])] for k, v in (lus if isinstance(lus, dict) else {}).items()
                if isinstance(k, str) and PARTI[0].fullmatch(k) and isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and PARTI[1].fullmatch(v[0]) and type(v[1]) in (int, float) and 0 <= v[1] < 1e11}

    def lire_suivi(self):
        """Ce dont le lanceur doute, et ce qu'il doit encore au wiki. douteux : les colis dont l'envoi a raté, a été coupé, ou est passé par le navigateur ; GitHub a peut-être créé le ticket,
        seul un clic les renvoie. dus : les travaux déposés par les sessions de ce lanceur et pas encore partis ; de lui-même, il n'envoie que les colis qui en portent un."""
        lu = lire_json(os.path.join(self.a_moi, 'envois_suivi.json'), {})
        lu = lu if isinstance(lu, dict) else {}
        return tuple({x for x in (lu.get(cle) if isinstance(lu.get(cle), list) else [])[-2000:] if isinstance(x, str) and forme.fullmatch(x)} for cle, forme in (('douteux', PARTI[0]), ('dus', DU)))

    def noter_suivi(self):
        with self.cond:
            suivi = {'dus': sorted(self.dus)[-2000:], 'douteux': sorted(self.rates)[-2000:]}
        with self.plume:
            try:
                f = os.path.join(self.a_moi, 'envois_suivi.json')
                with open(f + '.neuf', 'w', encoding='utf-8') as x:
                    json.dump(suivi, x, ensure_ascii=False, indent=1)
                os.replace(f + '.neuf', f)
            except OSError:
                pass                                           # pas écrit : retenu jusqu'à la fermeture du lanceur

    @staticmethod
    def portes(c):
        """Les travaux qu'un colis porte : ses fichiers, sans dossier ni extension."""
        return {str(f[0]).replace('\\', '/').rsplit('/', 1)[-1].rsplit('.', 1)[0] for f in c.get('fichiers') or []}

    def adresse_partie(self, nom):
        """Le ticket de ce colis, s'il est déjà parti d'ici vers le wiki réglé aujourd'hui."""
        a, ou = (self.partis.get(nom) or [None])[0], self.reglages['depot']
        return a if a and ou and a.lower().startswith('https://github.com/%s/issues/' % ou.lower()) else None

    def du_jour(self):
        """Combien de tickets sont partis de cet ordinateur depuis 24 heures : les travaux finis, et les réservations du tableau. Le dépôt les compte ensemble."""
        return self.travaux_du_jour() + self.reseau.du_jour()

    def travaux_du_jour(self):
        """Les travaux finis seulement. Le tableau s'en sert, et ne rappelle jamais du_jour, qui l'appelle."""
        return sum(1 for _, quand in list(self.partis.values()) if 0 <= time.time() - quand < 86400)

    def noter_parti(self, nom, adresse):
        with self.plume:
            self.partis = dict(list(self.partis.items())[-1999:], **{nom: [adresse, int(time.time())]})
            try:
                f = os.path.join(self.a_moi, 'envoyes.json')
                with open(f + '.neuf', 'w', encoding='utf-8') as x:
                    json.dump(self.partis, x, ensure_ascii=False, indent=1)
                os.replace(f + '.neuf', f)
            except OSError:
                pass                                           # pas écrit : retenu jusqu'à la fermeture du lanceur, c'est déjà ça

    def envoyer_tout(self, seul=False, voulus=None):
        """Les colis prêts, l'un après l'autre, dans l'ordre de l'écran, jusqu'au plafond du jour. Au premier qui ne part pas, on s'arrête : la raison est à l'écran,
        et le reste attend. Un seul de ces envois à la fois. Au clic, tous partent. seul : c'est le lanceur qui envoie ; il ne prend que les colis voulus, et s'arrête si la case est décochée, ou si GitHub refuse."""
        with self.cond:
            e = self.etat['envoi']
            tous = [c['nom'] for c in e.get('colis') or [] if not c.get('adresse') and (voulus is None or c['nom'] in voulus)]
            if self.tout or e['phase'] != 'pret' or not tous or not self.reglages['depot'] or self.etat['github']['phase'] != 'relie':
                return
            noms = tous[:max(0, ENVOIS_JOUR - self.du_jour())]
            if len(noms) < len(tous):                          # le reste partira demain : dit à l'écran
                self.poser('envoi', plein=True)
            if not noms:
                return
            self.tout = True
            self.poser('envoi', tout=True, envoyes=0, a_envoyer=len(noms))
        try:
            for i, nom in enumerate(noms):
                if i and self.fini.wait(PAUSE_ENVOI) or self.fini.is_set() or seul and (self.reglages['envoi'] != 'auto' or self.au_repos()):
                    break
                (self.envoyer_sans_clic if seul else self.envoyer)(nom)
                e = self.etat['envoi']
                if e.get('phase') != 'pret' or e.get('faute') or not any(c['nom'] == nom and c.get('adresse') for c in e.get('colis') or []):
                    break
                self.poser('envoi', envoyes=i + 1)
        finally:
            with self.cond:
                self.tout = False
                if self.etat['envoi'].get('tout'):
                    self.poser('envoi', tout=False)
                encore, self.apres_tout = self.apres_tout and not seul, self.apres_tout and seul
            if encore:                                         # un travail a été déposé pendant ce « tout envoyer » au clic : son tour vient maintenant
                self.lancer(self.envoyer_seul)

    def dire_session(self, **k):
        """Ce que la session dit d'elle-même, pour l'écran. Un travail de plus vient d'être déposé : il est dû au wiki, et il part tout de suite, dans un fil à part, sans retenir les agents."""
        self.poser('session', **k)
        d = k.get('deposes') or ()
        if len(d) > self.vus:
            with self.cond:
                neufs, self.vus = {x['id'] for x in d[self.vus:] if isinstance(x, dict) and isinstance(x.get('id'), str) and DU.fullmatch(x['id'])}, len(d)
                self.dus |= neufs
            self.noter_suivi()
            self.lancer(self.envoyer_seul)

    def envoyer_seul(self, fin=False):
        """L'envoi fait par le lanceur, si la personne l'a laissé réglé ainsi (la page le dit avant le départ, une case de PARAMÈTRES l'enlève) : dès qu'un travail est déposé,
        puis une dernière fois à la fin de la session (fin). Un seul à la fois : un dépôt arrivé pendant un envoi vaut un tour de plus, juste après."""
        with self.cond:
            self.a_la_fin = self.a_la_fin or fin
            if self.seul:
                self.encore = True
                return
            self.seul = True
        fait = False
        try:
            while True:
                self.encore = False
                fait = self._envoyer_seul()
                with self.cond:
                    if not self.encore or self.fini.is_set():
                        return self.finir_le_tour(fait)
        except BaseException:
            self.finir_le_tour(fait)
            raise

    def finir_le_tour(self, fait):
        """La personne a demandé la liste pendant ce tour, et il n'en a pas préparé : c'est son clic, il part maintenant."""
        with self.cond:
            self.seul, clic, self.clic = False, self.clic and not fait and not self.fini.is_set(), False
            if clic:
                self.poser('envoi', True, phase='prepare')     # tout de suite : un autre tour attendra son tour
                self.lancer(self.preparer_envoi)

    def _envoyer_seul(self):
        """Un tour : le lanceur prépare, puis envoie lui-même, jusqu'au plafond du jour, les colis qui portent un travail déposé par ses sessions. Jamais un colis douteux, jamais un colis d'avant :
        ceux-là attendent un clic. Pendant la session, un sujet ne part qu'une fois ; ce qui s'y ajoute ensuite part avec lui à la fin. Ce qui part est ce que l'outil du wiki a mis en colis.
        GitHub a refusé, ou se repose : rien ne lui est demandé, les travaux restent dus, et l'écran le dit (repos). Rend vrai si la liste a été préparée."""
        if self.reglages['envoi'] != 'auto' or self.fini.is_set() or not self.dus or not self.reglages['depot'] or self.etat['github']['phase'] != 'relie':
            return
        if self.tout:                                          # un « tout envoyer » au clic est en route : ce tour sera refait après lui
            self.apres_tout = True
            return
        if self.etat['maj']['phase'] == 'cours' or maj.en_cours(self.verrou_maj):      # une mise à jour : les outils changent, rien ne part
            return
        if self.du_jour() >= ENVOIS_JOUR and self.etat['envoi'].get('plein'):      # le plafond du jour est atteint, et l'écran le dit déjà : inutile de tout repréparer à chaque dépôt
            return
        with self.cond:                                        # un envoi au clic ou une préparation est en route : il finit d'abord, pour que le même colis ne parte pas deux fois
            fin = time.monotonic() + 150
            while (self.en_vol or self.etat['envoi']['phase'] in ('prepare', 'envoie')) and not self.fini.is_set() and time.monotonic() < fin:
                self.cond.wait(0.5)
            if self.en_vol or self.etat['envoi']['phase'] in ('prepare', 'envoie') or self.fini.is_set():
                return
        if self.au_repos():                                    # regardé après l'attente : le clic qu'on a laissé finir a pu être refusé
            self.poser('envoi', repos=True)
            return
        self.preparer_envoi(True)
        fait = self.etat['envoi']['phase'] == 'pret'
        if fait:
            with self.cond:
                voulus = {n for n, c in self.colis.items() if n not in self.rates and self.portes(c) & self.dus and (self.a_la_fin or c['titre'].rsplit(', ', 1)[-1] not in self.sujets)}
            self.poser('envoi', seul=True, envoyes=0, a_envoyer=0, total=self.seuls)
            self.envoyer_tout(True, voulus)
            self.seuls += self.etat['envoi'].get('envoyes') or 0
            self.poser('envoi', total=self.seuls)
        self.poser('envoi', repos=bool(self.dus) and self.au_repos())
        return fait

    def billet(self):
        """De quoi ouvrir une fenêtre : sert une fois, pendant deux minutes."""
        b = secrets.token_urlsafe(24)
        self.billets[b] = time.monotonic() + 120
        return b

    def entrer(self, b):
        bon = isinstance(b, str) and self.billets.pop(b, 0) > time.monotonic()
        self.entre = self.entre or bon
        return self.jeton if bon else None

    def arreter(self):
        self.pause.set()
        self.stop_essai.set()
        self.fini.set()
        self.regard.set()
        s = self.session                                       # lue une fois : elle finit peut-être entre deux lectures
        if s:
            s.arreter('fermee')
        with self.cond:
            self.cond.notify_all()


def autre_compte(lui, ici, lieux=('/proc/net/tcp', '/proc/net/tcp6')):
    """Linux : cette liaison, de « lui » à « ici » (adresse, port), vient-elle d'un autre compte de la machine ? Le billet est dans la ligne de commande du navigateur, que tous les comptes
    peuvent lire. Le système ne le dit pas, ou c'est root (qui peut déjà tout, et par qui passe le navigateur de Windows quand le lanceur tourne dans WSL) : non. Une liaison qui n'est plus
    ouverte (état autre que 01) est notée au compte de root, à qui qu'elle ait été : elle ne prouve rien, et personne n'attend plus la réponse."""
    if not hasattr(os, 'getuid'):
        return False
    a, b = ('%08X:%04X' % (int.from_bytes(socket.inet_aton(ip), sys.byteorder), port) for ip, port in (lui, ici))
    for f in lieux:
        try:
            with open(f, encoding='ascii') as x:
                for m in (l.split() for l in x):
                    if len(m) > 7 and m[1].endswith(a) and m[2].endswith(b) and (m[3] != '01' or m[7] not in ('0', str(os.getuid()))):
                        return True
        except (OSError, ValueError):
            pass
    return False


class Reponse(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version, timeout = 'HTTP/1.1', 'cosmos', '', 60

    def log_message(self, *a):
        pass

    # ------------------------------------------------------------ répondre
    def rendre(self, code, corps=b'', type_='application/json; charset=utf-8', carte=False, **entetes):
        self.send_response(code)
        for k, v in ENTETES.items():                           # la page de la carte pose des styles dans ses éléments : permis pour elle seule
            self.send_header(k, v % (" 'unsafe-inline'" if carte else '') if '%s' in v else v)
        for k, v in entetes.items():
            self.send_header(k.replace('_', '-'), v)
        self.send_header('Content-Type', type_)
        self.send_header('Content-Length', str(len(corps)))
        if self.close_connection:
            self.send_header('Connection', 'close')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(corps)

    def refuser(self, code):
        self.close_connection = True                           # le corps, s'il y en a un, n'a pas été lu
        n = self.headers.get('Content-Length', '')
        if re.fullmatch('[0-9]{1,15}', n, re.ASCII):
            self.rfile.read(min(int(n), 1 << 20))              # sinon Windows coupe parfois avant que la réponse arrive
        self.rendre(code, b'{"erreur":%d}' % code)

    def corps(self, au_plus):
        n = self.headers.get_all('Content-Length') or []
        if self.headers.get('Transfer-Encoding') or len(n) != 1 or not re.fullmatch('[0-9]{1,8}', n[0], re.ASCII) or int(n[0]) > au_plus:
            return None
        return self.rfile.read(int(n[0]))

    def de_chez_nous(self):
        """Vrai si la demande vise cette adresse exacte et ne vient pas d'une autre page (contre les pages ouvertes à côté, et contre un nom de site qui viserait 127.0.0.1)."""
        hote = '127.0.0.1:%d' % self.server.server_address[1]
        return (self.headers.get_all('Host') == [hote] and self.headers.get('Origin') in (None, 'http://' + hote)
                and self.headers.get('Sec-Fetch-Site') in (None, 'same-origin', 'none'))

    def adresse(self):
        try:
            return urlsplit(self.path)
        except ValueError:
            return None

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        L = self.server.lanceur
        if not self.de_chez_nous():
            return self.refuser(403)
        L.vu = time.monotonic()
        u = self.adresse()
        if u is None:
            return self.refuser(400)
        chemin = u.path[1:]
        if chemin in PAGE:
            return self.fichier(os.path.join(ICI, 'page', PAGE[chemin]))
        if chemin.startswith('carte/'):
            return self.carte(L, chemin)
        if chemin.startswith('api/'):
            if not self.jeton_juste(L):
                return self.refuser(401)
            if chemin == 'api/etat':
                vu = parse_qs(u.query).get('vu', ['0'])[0]
                L.pages += 1
                try:
                    return self.rendre(200, L.attendre(int(vu) if re.fullmatch('[0-9]{1,15}', vu, re.ASCII) else 0))
                finally:
                    L.pages, L.vu = L.pages - 1, time.monotonic()
            if chemin == 'api/ciel':
                return self.rendre(200, json.dumps(L.ciel.vignette if L.ciel else []).encode())
        self.refuser(404)

    def jeton_juste(self, L):
        return hmac.compare_digest((self.headers.get('X-Cosmos-Jeton') or '').encode('utf-8', 'replace'), L.jeton.encode())

    def do_POST(self):
        L = self.server.lanceur
        if not self.de_chez_nous():
            return self.refuser(403)
        L.vu = time.monotonic()
        u = self.adresse()
        if u is None:
            return self.refuser(400)
        chemin = u.path[1:]
        if chemin.startswith('carte/'):
            return self.carte(L, chemin)
        if chemin == 'api/rouvrir':                            # un second lancement, sur la même machine, qui a lu la clé dans notre dossier
            if not hmac.compare_digest((self.headers.get('X-Cosmos-Cle') or '').encode('utf-8', 'replace'), preuve(L.cle_ici, 'ouvre').encode()):
                return self.refuser(401)
            self.rendre(200, json.dumps({'preuve': preuve(L.cle_ici, 'ouvert')}).encode())
            return self.server.ouvrir()
        if chemin not in ('api/entrer', 'api/agir') or self.headers.get_content_type() != 'application/json':
            return self.refuser(404)
        if chemin == 'api/agir' and not self.jeton_juste(L):
            return self.refuser(401)
        if chemin == 'api/entrer' and autre_compte(self.client_address[:2], self.server.server_address[:2]):
            return self.refuser(403)                           # avant de regarder le billet : il reste bon pour la personne
        corps = self.corps(CORPS_MAX)
        if corps is None:
            return self.refuser(413)
        try:
            o = json.loads(corps.decode('utf-8'))
            if not isinstance(o, dict):
                raise ValueError
            if chemin == 'api/entrer':
                j = L.entrer(o.get('billet'))
                return self.rendre(200 if j else 401, json.dumps({'jeton': j, **({'mot': L.mot} if j and L.mot else {})}).encode())
            if o.get('action') == 'regler' and not L._permis(o.get('cle'), o.get('valeur')):
                return self.rendre(200, b'{"refuse":true}')    # une faute de frappe de la personne : la page le lui dit
            if o.get('action') == 'quitter':                   # répondre d'abord : le programme s'arrête aussitôt, et la réponse restait parfois en route
                try:
                    return self.rendre(200, b'{}')
                finally:                                       # la page est déjà partie : on ferme quand même
                    L.agir('quitter', o)
            L.agir(o.get('action'), o)
            self.rendre(200, b'{}')
        except (ValueError, RecursionError, TypeError, LookupError, AttributeError):
            self.rendre(400, b'{"erreur":400}')

    def fichier(self, chemin, carte=False):
        try:
            with open(chemin, 'rb') as f:
                corps = f.read()
        except OSError:
            return self.refuser(404)
        self.rendre(200, corps, TYPES[os.path.splitext(chemin)[1]], carte)

    # ------------------------------------------------------------ la carte : la page du dépôt, inchangée, nourrie par l'édition
    def carte(self, L, chemin):
        _, cle, *reste = chemin.split('/', 2)
        if not hmac.compare_digest(unquote(cle).encode('utf-8', 'replace'), L.cle_carte.encode()) or not reste:
            return self.refuser(404)
        nom, ecrit = reste[0], self.command == 'POST'
        if nom == 'moteur' and ecrit:                          # la page sait dire que la recherche par le sens est éteinte
            return self.rendre(200, b'{"erreur":"moteur absent","eteint":true}') if self.corps(256 << 10) is not None else self.refuser(413)
        if nom == 'dehors' and ecrit:
            corps = self.corps(8192)
            if corps is None:
                return self.refuser(413)
            try:
                L.dehors(corps.decode('utf-8'))
            except ValueError:
                return self.rendre(400, b'{"erreur":400}')
            return self.rendre(200)
        if nom.startswith('tuiles/'):
            return self.tuile(L, nom[7:])
        if ecrit:
            return self.refuser(404)
        if nom in CARTE:
            return self.fichier(os.path.join(COSMOS, CARTE[nom]), True)
        if nom.startswith('wiki/') and WIKI.fullmatch(nom[5:]):
            racine = os.path.realpath(os.path.join(DEPOT, 'wiki'))
            cible = os.path.realpath(os.path.join(racine, *nom[5:].split('/')))
            if cible.startswith(racine + os.sep) and WIKI.fullmatch(cible[len(racine) + 1:].replace(os.sep, '/')):      # un lien rangé dans le wiki peut mener à un brouillon
                return self.fichier(cible, True)
        self.refuser(404)

    def tuile(self, L, nom):
        c = L.ciel
        fichiers = c.fichiers if c else ciel.ciel_vide(L.monde)
        titres = c and nom == 'oa/textes.bin'
        if nom not in fichiers and not titres:
            return self.refuser(404)
        total = c.n * ciel.FENTE if titres else len(fichiers[nom])
        lire = (lambda a, b: b''.join(c.texte(k) for k in range(a // ciel.FENTE, -(-b // ciel.FENTE)))[a % ciel.FENTE:][:b - a]) if titres else lambda a, b: fichiers[nom][a:b]
        type_ = TYPES[os.path.splitext(nom)[1]]
        try:
            if self.command == 'POST':                         # lecture groupée : « début-fin,début-fin… », bout à bout
                corps = self.corps(PLAGES_MAX)
                if corps is None:
                    return self.refuser(413)
                if titres or not re.fullmatch(rb'[0-9]{1,12}-[0-9]{1,12}(?:,[0-9]{1,12}-[0-9]{1,12})*', corps):
                    return self.rendre(400)
                plages = [tuple(map(int, x.split(b'-'))) for x in corps.split(b',')]
                if any(not a <= b <= total for a, b in plages) or sum(b - a for a, b in plages) > REPONSE_MAX:
                    return self.rendre(400)
                return self.rendre(200, b''.join(lire(a, b) for a, b in plages), type_, True)
            m = re.fullmatch(r'bytes=([0-9]{1,12})-([0-9]{1,12})?', self.headers.get('Range') or '', re.ASCII)
            if not m:
                return self.rendre(404) if titres else self.rendre(200, lire(0, total), type_, True)     # les titres ne se lisent que par morceaux
            a, b = int(m[1]), min(total, int(m[2]) + 1 if m[2] else total)
            if not a < b or titres and b - a > 64 * ciel.FENTE:
                return self.rendre(416, Content_Range='bytes */%d' % total)
            self.rendre(206, lire(a, b), type_, True, Content_Range='bytes %d-%d/%d' % (a, b - 1, total))
        except edition.Refus as e:
            if e.code in PASSAGER:                             # le titre d'un point se lit de loin : la page dit « texte indisponible », et le suivant se lira peut-être
                return self.rendre(503)
            # un bloc faux, découvert à la lecture : rien n'est montré, et l'accueil le dit, si cette édition est toujours celle qui est ouverte
            if L.ciel is c:
                L.poser('cosmos', True, phase='refus', code=e.code, detail=e.detail, abime=bool(L.origine))
            self.rendre(500)


# ================================================================ la fenêtre
# Le navigateur parle à son éditeur de lui-même (mises à jour, compte, suggestions). Tout ce qui se coupe par une option est coupé ; en une minute, il reste trois
# adresses de Google (accounts, www, gstatic) avec Chrome, et trois de Microsoft (edge.microsoft.com, www.bing.com, edge-consumer-static) avec Edge : rien du cosmos n'y part.
DISCRET = ('--no-first-run', '--no-default-browser-check', '--disable-background-mode', '--disable-sync', '--disable-background-networking', '--disable-component-update', '--disable-domain-reliability',
           '--disable-client-side-phishing-detection', '--disable-breakpad', '--no-pings', '--disable-extensions', '--disable-default-apps', '--allow-browser-signin=false',
           '--disable-features=OptimizationHints,OptimizationGuideModelDownloading,MediaRouter,Translate,AutofillServerCommunication,CertificateTransparencyComponentUpdater,NetworkTimeServiceQuerying,msSmartScreenProtection,msEdgeShoppingAssistant')


def navigateur():
    """Un navigateur qui sait ouvrir une fenêtre sans barre d'adresse (Edge, Chrome, Chromium), ou None."""
    e = os.environ.get
    if sys.platform == 'win32':
        lieux = [os.path.join(d, f) for f in (r'Microsoft\Edge\Application\msedge.exe', r'Google\Chrome\Application\chrome.exe')
                 for d in (e('PROGRAMFILES(X86)'), e('PROGRAMFILES'), e('LOCALAPPDATA')) if d]
    elif sys.platform == 'darwin':
        lieux = [d + '/Applications/%s.app/Contents/MacOS/%s' % (n, n) for n in ('Google Chrome', 'Microsoft Edge', 'Chromium', 'Brave Browser') for d in ('', e('HOME') or '')]
    else:
        lieux = [x for n in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge', 'brave-browser') for x in agents.places(n)]
    return next((x for x in lieux if x and os.path.isfile(x)), None)


class DejaLa:
    """Sous Windows : la fenêtre ouverte par le lanceur d'avant. Ce programme-ci ne l'a pas lancée ; il ne peut que voir si elle tourne encore."""
    def __init__(self, pid):
        import ctypes
        from ctypes import wintypes as w
        k = ctypes.WinDLL('kernel32')
        k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)
        k.WaitForSingleObject.restype, k.WaitForSingleObject.argtypes = w.DWORD, (w.HANDLE, w.DWORD)
        self.pid, self.k, self.lien = pid, k, k.OpenProcess(0x100000, False, pid)      # SYNCHRONIZE, et rien d'autre : ni la lire, ni l'arrêter

    def poll(self):
        return None if self.lien and self.k.WaitForSingleObject(self.lien, 0) == 0x102 else 0


class Serveur(ThreadingHTTPServer):
    daemon_threads, allow_reuse_address = True, False

    def __init__(self, lanceur, fenetre=True, prise=None):
        """prise : celle du lanceur d'avant, encore ouverte (prendre_la_suite). Sa page attend à cette adresse, qui n'a jamais été libre : personne n'a pu s'y mettre entre-temps, ni recevoir le billet."""
        super().__init__(('127.0.0.1', 0), Reponse, prise is None)
        if prise:
            self.socket.close()
            self.socket, self.server_address = prise, prise.getsockname()
            self.server_name, self.server_port = self.server_address
        self.lanceur, self.fenetre, self.programme, self.heritee = lanceur, fenetre, None, prise is not None

    def handle_error(self, demande, adresse):                  # une page fermée au milieu d'une réponse n'est pas une panne
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(demande, adresse)

    def adresse(self):
        return 'http://127.0.0.1:%d/?billet=%s' % (self.server_address[1], self.lanceur.billet())

    def ouvrir(self):
        if not self.fenetre:
            return print(self.adresse(), flush=True)
        n = navigateur()
        if n:
            try:                                               # un profil à part : ni les extensions ni les sites de la personne ne voient cette fenêtre
                p = subprocess.Popen([n, '--app=' + self.adresse(), '--user-data-dir=' + os.path.join(self.lanceur.a_moi, 'fenetre'), *DISCRET, '--window-size=940,860'],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if not self.programme or self.programme.poll() is not None:      # celui d'avant est fini : c'est la nouvelle fenêtre qu'on surveille
                    self.programme = p
                return
            except OSError:
                pass
        self.ailleurs()

    def ailleurs(self):
        """Le navigateur ordinaire de la personne ; s'il n'y en a pas, l'adresse, dans le terminal."""
        a = self.adresse()
        if not webbrowser.open(a):
            print(deux('Aucun navigateur ne s\'est ouvert. Ouvre cette adresse dans le tien : ' + a, 'No browser opened. Open the address above in yours.'), flush=True)

    def reprendre(self, suite, secondes=30):
        """Après une mise à jour : la page de l'ancien lanceur est encore à l'écran, et revient d'elle-même avec le billet qu'il lui avait laissé. Vrai si elle est revenue, ou si la personne a fermé la fenêtre
        entre-temps : comme d'habitude, tout s'arrête alors."""
        L, fin = self.lanceur, time.monotonic() + secondes
        L.poser('neuf', retour={'session': suite['session']})
        self.programme = DejaLa(suite['fenetre']) if suite['fenetre'] else None
        if self.heritee:                                       # sinon son adresse a été libre : un autre programme a pu s'y mettre et recevoir ce billet, qui ne vaut alors plus rien
            L.mot, L.billets[suite['billet']] = suite['mot'], fin
            while not L.entre and time.monotonic() < fin and not L.fini.wait(0.1):
                if self.programme and self.programme.poll() is not None:
                    L.fini.set()
            L.billets.pop(suite['billet'], None)
        return L.entre or L.fini.is_set()

    def veiller(self):
        """Rend la main quand il n'y a plus de fenêtre : le navigateur s'est fermé, ou plus rien n'a été demandé depuis longtemps."""
        while not self.lanceur.fini.wait(0.5):
            L, silence = self.lanceur, time.monotonic() - self.lanceur.vu
            if self.programme and self.programme.poll() is not None and not L.pages and silence > 5:
                if L.entre:
                    return
                self.programme = None                          # éteint sans avoir ouvert la page : pas d'écran, ou un navigateur qui refuse de partir
                self.ailleurs()
            if not self.programme and self.fenetre and not L.pages and silence > 1800:
                return


def preuve(cle, mot):
    return hmac.new(str(cle).encode('utf-8', 'replace'), mot.encode(), 'sha256').hexdigest()


def deja_ouvert(f):
    """Un lanceur tourne déjà : il rouvre sa fenêtre, et celui-ci s'en va. Il doit prouver que c'est lui : après un arrêt brutal, un autre programme a pu prendre son port."""
    o = lire_json(f, {})
    try:
        c = http.client.HTTPConnection('127.0.0.1', int(o['port']), timeout=3)
        c.request('POST', '/api/rouvrir', headers={'X-Cosmos-Cle': preuve(o['cle'], 'ouvre')})
        r = c.getresponse()
        return r.status == 200 and hmac.compare_digest(str(json.loads(r.read(1000))['preuve']).encode('utf-8', 'replace'), preuve(o['cle'], 'ouvert').encode())
    except (OSError, http.client.HTTPException, KeyError, ValueError, TypeError, RecursionError):
        return False


def prendre_place(f, patience=10):
    """La place de ce dossier, tenue jusqu'à la fin ; None : un autre lanceur l'a, et il a rouvert sa fenêtre. Deux départs au même instant (un double-clic pendant qu'une mise à jour rouvre le lanceur) : le
    second attend que le premier réponde. Un lanceur qui la tient sans jamais répondre est bloqué : on ouvre quand même."""
    fin = time.monotonic() + patience
    while not deja_ouvert(f):
        place = maj._tenir(f + '.verrou')
        if place or time.monotonic() > fin:
            return place or open(os.devnull, 'rb')
        time.sleep(0.2)


def rendre_place(place):
    place.close()
    if place.name != os.devnull:
        try:
            os.remove(place.name)
        except OSError:                                        # un autre lanceur vient de la prendre
            pass


def laisser_la_place(suite):
    """Après une mise à jour : ouvre le nouveau lanceur, puis ce programme-ci s'arrête aussitôt. La commande est celle du raccourci (demarrer.ps1), avec les mots que la personne avait elle-même donnés à celui-ci :
    rien n'y vient de la page ni du réseau. Le reste passe par un tuyau : les autres comptes de l'ordinateur lisent une ligne de commande, pas lui. Il reste ouvert tant que nous vivons, et le nouveau attend qu'il se ferme.
    La prise où la page nous parle est donnée au nouveau encore ouverte, à lui seul : relâchée, un autre programme de l'ordinateur prendrait sa place un instant, et la page lui donnerait le billet."""
    for prise in dict.fromkeys((suite['prise'], None)):        # elle ne se donne pas (un pare-feu qui remplace les prises de Windows) : sans elle, le nouveau ouvre une fenêtre à une autre adresse
        try:
            p = _ouvrir_le_nouveau(prise)
        except OSError:
            continue
        try:
            p.stdin.write(json.dumps(dict(suite, prise=prise)).encode())
            p.stdin.flush()
            return p                                           # à garder : oublié, son tuyau se fermerait avant nous
        except OSError:                                        # déjà mort
            return None
    return None                                                # la page, elle, dit au bout d'un moment de fermer et de rouvrir


def _ouvrir_le_nouveau(prise):
    avec = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL} if sys.stdout is None else {}
    if prise is not None:
        os.set_handle_inheritable(prise, True)
        avec['startupinfo'] = subprocess.STARTUPINFO(lpAttributeList={'handle_list': [prise]})      # elle, et rien d'autre de ce que nous avons d'ouvert
    try:
        return subprocess.Popen([sys.executable, '-E', '-s', '-B', os.path.join(ICI, 'lanceur.py'), *sys.argv[1:]], stdin=subprocess.PIPE, env=dict(os.environ, COSMOS_SUITE='1'), **avec)
    finally:
        if prise is not None:
            _a_nous_seuls(prise)


def _a_nous_seuls(prise):
    """Cette prise ne passe à aucun programme ouvert ensuite, ni l'agent, ni git, ni le navigateur : il garderait l'adresse après nous, et recevrait ce que la page nous dit. Faux : ce n'est pas une prise à nous."""
    try:
        os.set_handle_inheritable(prise, False)
        return True
    except (OSError, TypeError, ValueError, OverflowError):
        return False


def _prise(n):
    """La prise que le lanceur d'avant nous a donnée, encore ouverte ; None : elle n'est pas arrivée."""
    if not _a_nous_seuls(n):
        return None
    try:
        s = socket.socket(fileno=n)
    except (OSError, ValueError):                              # un numéro qui désigne autre chose ici
        return None
    try:
        if s.getsockname()[0] == '127.0.0.1' and s.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN):
            return s
    except OSError:
        pass
    s.close()
    return None


def prendre_la_suite():
    """Ce que le lanceur d'avant a laissé (laisser_la_place), ou None : c'est la personne qui ouvre. Lire jusqu'au bout, c'est attendre qu'il soit fini : jamais deux lanceurs à la fois sur le même dossier."""
    if not os.environ.pop('COSMOS_SUITE', None) or sys.platform != 'win32':
        return None
    try:
        o = json.loads(sys.stdin.buffer.read(10_000))
        juste = len(o['billet']) == len(o['mot']) == 43 and isinstance(o['fenetre'], (int, type(None))) and isinstance(o['session'], (int, type(None)))
        return dict(o, prise=_prise(o['prise'])) if juste else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def une_seule_fin(faire=None):
    """Ctrl-C, terminal fermé, ordinateur qui s'éteint : la même fin, l'agent s'arrête et le reçu s'écrit. Rend de quoi remettre les choses en place. Ce que la personne a choisi
    d'ignorer (« nohup », cosmos.sh) le reste.
    faire : lancé dans un fil à part, et le fil principal continue là où il en était. Une exception levée ici tomberait au milieu de n'importe quoi : dans « fini.wait » elle laissait un verrou pris
    pour toujours, dans un « __del__ » elle disparaissait, et le lanceur restait, sourd, avec l'agent au travail. Sans faire : KeyboardInterrupt, comme Python."""
    connus = (signal.SIG_DFL, signal.default_int_handler)
    avant = {s: signal.getsignal(s) for s in (getattr(signal, n, None) for n in ('SIGINT', 'SIGTERM', 'SIGHUP')) if s and signal.getsignal(s) in connus}

    def partir(*_):
        taire(avant)
        if not faire:
            raise KeyboardInterrupt
        _thread.start_new_thread(faire, ())                    # et pas threading.Thread, qui prend des verrous : le fil principal tient peut-être l'un d'eux
    for s in avant:
        signal.signal(s, partir)
    return avant


def taire(signes):
    """Une fois suffit : l'arrêt commencé va au bout, il est borné."""
    for s in signes:
        signal.signal(s, signal.SIG_IGN)


def principal(argv):
    p = argparse.ArgumentParser(description='Le lanceur du cosmos')
    p.add_argument('--edition')
    p.add_argument('--empreinte')
    p.add_argument('--donnees', default=os.path.join(DEPOT, 'brut', '_cosmos'))
    p.add_argument('--sans-fenetre', action='store_true')
    a = p.parse_args(argv)
    if a.empreinte is not None and not UNE_EMPREINTE.fullmatch(a.empreinte):      # vide aussi : une variable oubliée ne veut pas dire « sans »
        p.error('une empreinte a 32 signes, de 0 à 9 et de a à f')
    if '://' in (a.edition or '') and not a.empreinte:
        p.error('une édition en ligne se donne avec son empreinte : --empreinte')
    suite = prendre_la_suite()
    try:
        L = Lanceur(a.donnees, a.edition, a.empreinte)
    except OSError as e:
        if isinstance(e, FileNotFoundError) and str(e.filename).startswith(COSMOS):
            lequel = os.path.relpath(e.filename, DEPOT)
            sys.exit(deux('Il manque un fichier du cosmos : %s. Reprendre le dossier entier.' % lequel, 'A cosmos file is missing: %s. Get the whole folder again.' % lequel))
        ici = a.donnees == p.get_default('donnees')
        sys.exit(deux('Impossible d\'écrire dans %s (%s). %s, puis recommence.' % (a.donnees, e.strerror, 'Déplace le dossier du cosmos dans tes Documents' if ici else 'Donne un autre dossier avec --donnees'),
                      '%s, then start again. Cannot write to %s (%s).' % ('Move the cosmos folder to your Documents' if ici else 'Give another folder with --donnees', a.donnees, e.strerror)))      # le chemin à la fin : la boîte le cache, et ce qui le suit avec
    edition.P.note = lambda *a: None                           # portable.py raconte chaque fichier en console ; ici, c'est l'écran qui parle
    f = os.path.join(L.a_moi, 'ouvert.json')
    place = prendre_place(f)
    if not place:
        return
    L.relance = __name__ == '__main__' and sys.platform == 'win32'      # ailleurs, l'écran dit de fermer et de rouvrir : un programme rouvert là-bas quitterait son terminal, et Ctrl-C ne l'arrêterait plus
    s = Serveur(L, not a.sans_fenetre, suite['prise'] if suite else None)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def arreter():
        L.fini.set()                                           # d'abord : c'est ce que regarde le fil principal (veiller)
        L.arreter()
        agents.couper_courtes()

    def au_plus_tard():
        time.sleep(AU_PLUS)
        os._exit(0)

    def par_un_signal():
        """L'agent d'abord. Le fil principal range pendant ce temps. Il est retenu ailleurs, par un navigateur qui garde la main ? Le programme s'en va quand même : AU_PLUS secondes après le signal,
        même si l'arrêt lui-même se bloque ou tombe en panne."""
        if __name__ == '__main__':
            _thread.start_new_thread(au_plus_tard, ())
        arreter()
        if __name__ == '__main__':
            if L.fil:
                L.fil.join(30)
            time.sleep(10)
            os._exit(0)
    avant = une_seule_fin(par_un_signal)
    try:
        fd, neuf = tempfile.mkstemp(dir=L.a_moi)               # lisible par la personne seule
        with os.fdopen(fd, 'w') as x:
            json.dump({'port': s.server_address[1], 'cle': L.cle_ici}, x)
        os.replace(neuf, f)
        L.demarrer()
        if not suite or not s.reprendre(suite):
            s.ouvrir()
        if s.fenetre and os.name == 'posix' and sys.stdout and sys.stdout.isatty():
            print(deux('Pour arrêter : ferme la fenêtre du lanceur, ou Ctrl-C ici. Fermer ce terminal ne l\'arrête pas.', 'To stop: close the launcher window, or press Ctrl-C here. Closing this terminal does not stop it.'), flush=True)
        s.veiller()
    finally:                                                   # même après une panne d'ici : l'agent ne reste pas seul
        arreter()
        if L.travail:
            L.travail.join(5)                                  # un chargement s'arrête tout de suite, et reprendra où il en était
        if L.fil:
            L.fil.join(30)                                     # l'agent rend son compte final, puis le reçu s'écrit
        if lire_json(f, {}).get('cle') == L.cle_ici:
            os.remove(f)
        s.shutdown()
        rendre_place(place)
        if __name__ != '__main__':                             # le programme, lui, sort aussitôt : un signal de plus ne doit rien y lever
            for signe, faire in avant.items():
                signal.signal(signe, faire)
    if L.suite and not (s.programme and s.programme.poll() is not None):      # la fenêtre s'est fermée : la personne est partie, rien ne se rouvre
        return dict(L.suite, prise=s.socket.detach(), fenetre=s.programme.pid if s.programme else None)      # detach : encore ouverte quand « s » n'est plus là


if __name__ == '__main__':
    try:
        suite = principal(sys.argv[1:])
        nouveau = suite and laisser_la_place(suite)
    except KeyboardInterrupt:                                  # avant même l'ouverture : rien à ranger
        sys.exit(130)
    except (Exception, SystemExit) as e:
        if getattr(e, 'code', 1):
            crier(edition.sans_chemin(str(e) or type(e).__name__))
        raise
    if sys.stdout:
        sys.stdout.flush()
    os._exit(0)                                                # une demande restée en l'air vers un site lent ne retient pas le programme

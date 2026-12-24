# -*- coding: utf-8 -*-
"""La règle des refus pour les programmes qui interrogent des sites.

exiger(adresse) : à appeler avant toute demande. Lit le robots.txt de l'hôte, une fois par programme : 200 = ses règles, 404 = il n'y en a pas ;
toute autre réponse, une page HTML ou un délai dépassé = illisible, on ne lit pas le site. Site fermé, adresse interdite à tous ou à un robot de
Claude : le programme s'arrête sans rien demander. Sans robots.txt, 5 secondes au moins entre deux appels. La pause se compte depuis la fin de la
réponse d'avant pour ce que ce module demande lui-même (robots.txt, sonder, lire_json), depuis le tour pris ici pour ce que l'appelant demande.
sonder(adresse) : demande les quatre premiers octets d'un fichier Parquet, avant de le donner à DuckDB ou à pyarrow. DuckDB, lui, redemande de
lui-même après un refus (HEAD puis GET, mesuré le 23/12/2026) et ne montre pas une page HTML rendue à la place du fichier.
lire_json(adresse, entetes) : la demande elle-même, pour une interface qui rend du JSON ; elle appelle exiger et sur_erreur, rien d'autre à faire.
sur_erreur(adresse, e) : à appeler quand une demande échoue. Un refus (401, 403, 429, ou autre chose que le fichier) ferme le site et arrête le
programme. Rend vrai si la panne est passagère : seule raison de réessayer.
Sites fermés : brut/_sites_fermes.jsonl, gardé d'un lancement à l'autre ; la liste de nouveaute.py est lue aussi, jamais écrite. Sites interdits par leurs conditions : sites_interdits.json. Journal : brut/_journal_refus.txt."""
import datetime
import email.utils
import functools
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

CLIENT = 'research-mapper/1.0'
PAUSE_MIN, PAUSE_SANS_ROBOTS = 1, 5                                # secondes entre deux demandes à un site : jamais moins, et sans robots.txt
JOUR = 24 * 3600
DERNIERE = datetime.datetime(9999, 12, 31, tzinfo=datetime.timezone.utc)   # une fin plus lointaine s'écrit ainsi (même règle dans oai_commun.js)
DATE = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)', re.A)    # la seule forme de date lue dans une liste (la même dans oai_commun.js)
CONTROLE = re.compile(r'captcha|not a (?:robot|bot)|are you (?:a )?(?:human|robot)|unusual traffic|too many requests|(?:access|request) (?:denied|blocked)', re.I)

_verrou = threading.RLock()
_lus = {}                                                          # hôte → règles
_tours = {}                                                        # site → [pause, instant d'où elle se compte (perf_counter : time.time() retarde de 15 ms)]
_pour_ce_lancement = {}                                            # site → raison, durée en secondes (0 : ce lancement ; inf : jusqu'à réouverture)


def _brut(nom):
    return os.path.join(os.environ.get('MOISSON_BRUT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'brut'), nom)


def _ecrire(nom, texte):
    os.makedirs(os.path.dirname(_brut(nom)), exist_ok=True)
    with open(_brut(nom), 'a', encoding='utf-8', newline='\n') as f:
        f.write(texte)


def _maintenant():
    return datetime.datetime.now(datetime.timezone.utc)


def _date(d):
    return d.strftime('%Y-%m-%dT%H:%M:%S.000Z')


def _programme():
    return os.path.basename(sys.argv[0] or 'python')


def noter(adresse, texte):
    ligne = '[%sZ] %s : %s : %s' % (_date(_maintenant())[:19], _programme(), urllib.parse.urlsplit(adresse).hostname, texte)   # jamais l'adresse complète
    print(ligne, flush=True)
    _ecrire('_journal_refus.txt', ligne + '\n')


_SECOND = '(?:ac|co|com|edu|gov|gob|gouv|gub|govt|go|or|org|net|ne|nic|mil|sch|res|web|info|asso|id|gen|nom|name|biz|firm|ltd|plc|nhs|police|lg|re|pe|art|blog|eco|jus|leg|mp|k12|in|my|me)'
_REGIONS = {'ua': '(?:kiev|kyiv|kharkov|kharkiv|kh|lviv|lv|odessa|odesa|od|dp|dn|zp|zt|vn|pl|te|if|ck|cv|cn|km|ks|mk|rv|sm|sumy|uz|crimea)',
            'pl': '(?:waw|krakow|lublin|poznan|wroc|torun|gda|lodz|rzeszow|krosno)', 'ru': '(?:msk|spb)'}
_PARTAGES = (r'(?:.*\.)?(?:github\.io|gitlab\.io|blogspot\.[a-z.]+|wordpress\.com|weebly\.com|wixsite\.com|netlify\.app|vercel\.app|herokuapp\.com|azurewebsites\.net|windows\.net|cloudfront\.net|'
             r'amazonaws\.com|googleapis\.com|readthedocs\.io|hypotheses\.org|dspacedirect\.org|openrepository\.com|worktribe\.com|elsevierpure\.com|exlibrisgroup\.com|bepress\.com)')


def site(adresse):
    """Le site d'une adresse."""
    u = urllib.parse.urlsplit(adresse)
    h = re.sub(r'\.s3[.-][a-z0-9-]+\.amazonaws\.com$', '.s3.amazonaws.com', u.hostname.rstrip('.'))
    if re.fullmatch(r'[\d.]+', h) or ':' in h:
        return u.netloc.split('@')[-1].lower()
    m = h.split('.')
    if re.fullmatch(_PARTAGES, h) or len(m) < 3:
        return h
    long = h.endswith('.europa.eu') or len(m[-1]) == 2 and (re.fullmatch(_SECOND, m[-2]) or re.fullmatch(_REGIONS.get(m[-1], '(?!)'), m[-2]))
    return '.'.join(m[-3 if long else -2:])


def _noms(x):
    """Les noms d'une fermeture : le site écrit, et celui que site() donne aujourd'hui à son hôte."""
    try:
        return {x['site'], site('https://' + x['hote'])}
    except (KeyError, TypeError, ValueError, AttributeError):
        return {x['site']}


def _lire_liste(fichier):
    """Le texte d'une liste, ou None si elle n'a jamais été écrite : son dossier, ou le premier au-dessus qui existe, s'ouvre et ne la contient pas. Tout
    le reste lève une erreur (dossier interdit, lien cassé ou en rond, disque débranché) : une liste qu'on ne sait pas lire n'est jamais prise pour une
    liste vide. os.path.exists, lui, répond « non » dans tous ces cas. Même règle que lireListe, dans oai_commun.js."""
    try:
        with open(fichier, encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        chemin = os.path.abspath(fichier)
    while True:
        try:
            os.lstat(chemin)                                        # le nom lui-même, pas ce qu'il montre : un lien cassé existe
            break
        except FileNotFoundError:
            if os.path.dirname(chemin) == chemin:                   # même le disque manque
                raise
            chemin = os.path.dirname(chemin)
    if not os.path.isdir(chemin):
        raise OSError('lien cassé, ou pas un dossier')
    return None


def _fermeture(fichier, nom):
    """La dernière fermeture de ce site écrite dans cette liste (raison, fin en secondes, noms), ou None. Une liste ou une ligne illisible ferme tout."""
    trouvee = None
    try:
        texte = _lire_liste(fichier) or ''
    except (OSError, ValueError) as e:
        dit = getattr(e, 'strerror', None) or e                     # sans le chemin du disque : nouveaute.py rend cette phrase aux agents
        return '%s illisible (%s) : à réparer' % (os.path.basename(fichier), dit), float('inf'), set()
    for n, ligne in enumerate(texte.split('\n'), 1):
        if not ligne.strip():
            continue
        try:
            x = json.loads(ligne)
            if not isinstance(x['site'], str) or not x['site']:
                raise ValueError
            noms = _noms(x)
        except (ValueError, KeyError, TypeError):
            return '%s, ligne %d illisible : à réparer' % (os.path.basename(fichier), n), float('inf'), set()   # elle cache peut-être un site fermé
        if x.get('rouvert'):
            if trouvee and x['site'] in {nom, *trouvee[2]}:
                trouvee = None
            continue
        if nom not in noms:
            continue
        try:
            fin = datetime.datetime.fromisoformat(DATE.fullmatch(x['jusqua'])[0].replace('Z', '+00:00')).timestamp()
        except (KeyError, AttributeError, ValueError, TypeError):
            fin = float('inf')                                                            # sans date de fin, ou écrite autrement : jusqu'à réouverture
        if not trouvee or fin >= trouvee[1]:
            trouvee = 'fermé depuis le %s (%s)' % (str(x.get('le'))[:10], x.get('raison')), fin, noms
    return trouvee


def _brut_du_projet():
    """Vrai si brut/ est celui du projet, pas un dossier donné par la variable MOISSON_BRUT."""
    try:
        return os.path.samefile(_brut('.'), os.path.join(os.path.dirname(os.path.abspath(__file__)), 'brut'))
    except OSError:
        return False


def _fermee_par_nouveaute(adresse):
    """La même chose dans la liste de nouveaute.py : la raison, ou None. Une attente demandée
    par le site ferme aussi, jusqu'à son terme : ici, on n'attend pas. « sauf » : les hôtes rouverts à la main dans cette entrée."""
    fichier, nom, hote, trouvee = _brut(os.path.join('_cosmos', 'nouveaute', 'sites_fermes.json')), site(adresse), urllib.parse.urlsplit(adresse).hostname.rstrip('.'), None
    try:
        texte = _lire_liste(fichier)
        if texte is None:
            return None
        tout = json.loads(texte)
        exact, projet = urllib.parse.urlsplit(adresse).netloc.lower(), _brut_du_projet()
        for h, x in tout.items():
            sauf = x.get('sauf', [])
            if not isinstance(sauf, list) or not all(isinstance(s, str) and s.endswith('.' + h) for s in sauf):
                raise ValueError(h)
            if 'sauf' in x and not (isinstance(x.get('sauf_decide'), str) and x['sauf_decide'].strip()):   # personne ne dit l'avoir décidé
                raise ValueError(h)
            fin, nomme = x['fin'], x['etat'] == 'fermé' and str(x.get('raison')).startswith('robots.txt : refus nommé')
            if x['etat'] not in ('fermé', 'attente') or not (fin is None and x['etat'] == 'fermé' or type(fin) in (int, float) and abs(fin) <= sys.float_info.max):    # ni NaN ni l'infini
                raise ValueError(h)
            if h.endswith(':sens'):
                if x['etat'] == 'fermé':                                                              # la recherche par le sens seule ; une attente vaut pour tout le site
                    continue
                h = h[:-5]
            if x['etat'] == 'fermé' and projet and exact in sauf:                                         # rouvert ici ; une autre entrée peut encore le fermer
                continue
            if (fin is None or fin > time.time()) and (hote == h or hote.endswith('.' + h) if nomme else site('https://' + h) == nom):
                trouvee = trouvee or '%s depuis le %s (%s, liste de nouveaute.py)' % (x['etat'], str(x.get('quand'))[:10], x.get('raison'))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 'nouveaute/sites_fermes.json illisible : à réparer'                                  # elle cache peut-être un site fermé
    return trouvee


@functools.lru_cache(None)                                          # une table illisible n'est pas gardée : elle est relue à la demande suivante
def _interdits():
    """sites_interdits.json, à côté de ce fichier : {site: {raison, lu_le, source}} (règle et contrôles dans oai_commun.js, sitesInterdits). Lève une
    erreur si elle est illisible. nouveaute.py l'appelle aussi : garder ce nom et cette forme."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sites_interdits.json'), encoding='utf-8') as f:
        tout = json.load(f)
    for nom, x in tout.items():                                     # urlsplit, plus large que JavaScript, laisse passer une espace ou un accent
        if not re.fullmatch(r'[a-z0-9_.-]+', nom) or site('https://' + nom) != nom or not all(isinstance(x[k], str) and x[k].strip() for k in ('raison', 'lu_le', 'source')):
            raise ValueError(nom)
    if not tout:
        raise ValueError('aucun site')
    return tout


def ferme(adresse):
    """Pourquoi le site de cette adresse est fermé, ou None. Les trois listes sont relues à chaque fois : un autre programme a pu y écrire."""
    nom = site(adresse)
    try:
        interdit = _interdits().get(nom)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 'sites_interdits.json illisible : à réparer'                                         # elle ferme peut-être ce site
    if interdit:
        return 'fermé depuis le %s (%s)' % (interdit['lu_le'], interdit['raison'])
    if nom in _pour_ce_lancement:
        return _pour_ce_lancement[nom][0]
    for fichier in (_brut('_sites_fermes.jsonl'), _brut(os.path.join('_sources_monde', 'sites_fermes.jsonl'))):
        trouvee = _fermeture(fichier, nom)
        if trouvee and trouvee[1] > time.time():
            return trouvee[0]
    return _fermee_par_nouveaute(adresse)


def fermer(adresse, motif, duree=None):
    """duree en secondes ; None : jusqu'à réouverture par l'utilisateur ; 0 : pour ce lancement. Une fermeture ne cède qu'à une plus longue : deux
    demandes parties ensemble peuvent revenir l'une avec un 429, l'autre avec un 403, dans n'importe quel ordre."""
    nom, longueur = site(adresse), float('inf') if duree is None else duree
    with _verrou:
        if nom in _pour_ce_lancement and _pour_ce_lancement[nom][1] >= longueur:
            return
        _pour_ce_lancement[nom] = motif, longueur
        jusqua = None if duree is None else _date(_maintenant() + datetime.timedelta(seconds=min(duree, (DERNIERE - _maintenant()).total_seconds())))
        noter(adresse, 'site %s fermé %s : %s' % (nom, "jusqu'à réouverture" if duree is None else "jusqu'au " + jusqua if duree else 'pour ce lancement', motif))
        if duree != 0:
            _ecrire('_sites_fermes.jsonl', '\n' + json.dumps({'site': nom, 'hote': urllib.parse.urlsplit(adresse).netloc, 'raison': motif, 'le': _date(_maintenant()), 'jusqua': jusqua, 'programme': _programme()}, ensure_ascii=False) + '\n')


class _SansRenvoi(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _demander_robots(adresse):
    """(code, texte, en-têtes) ; code None : panne, dite dans texte."""
    try:
        demande = urllib.request.Request(adresse, headers={'User-Agent': CLIENT})
        with urllib.request.build_opener(_SansRenvoi).open(demande, timeout=30) as r:
            return r.status, r.read(1_000_000).decode('utf-8', 'replace'), r.headers
    except urllib.error.HTTPError as e:
        e.close()
        return e.code, '', e.headers
    except OSError as e:
        muet = isinstance(e, TimeoutError) or isinstance(getattr(e, 'reason', None), TimeoutError)
        return None, 'délai dépassé' if muet else 'coupure', {}


def attente_demandee(entetes):
    """Retry-After, en secondes ou en date → secondes."""
    v = (entetes.get('Retry-After') or '').strip()
    if v.isdigit():
        return int(v)
    try:
        return max(0, email.utils.parsedate_to_datetime(v).timestamp() - time.time())
    except (TypeError, ValueError):
        return 0


def _son_tour(adresse):
    """Attend le tour du site, tous ses hôtes réunis et robots.txt compris, puis le prend."""
    t = _tours.setdefault(site(adresse), [PAUSE_MIN, float('-inf')])
    attente = t[0] + t[1] - time.perf_counter()
    if attente > 0:
        time.sleep(attente)
    t[1] = time.perf_counter()


def _tour_fini(adresse):
    """La réponse est lue, ou la demande a échoué : la pause du site part d'ici."""
    _tours.setdefault(site(adresse), [PAUSE_MIN, 0])[1] = time.perf_counter()


def _lire_robots(hote):
    """Les règles de l'hôte (texte, '' s'il n'y en a pas) et la pause imposée ; ferme le site si le robots.txt est illisible."""
    adresse, essai, sauts = hote + '/robots.txt', 1, 0
    while True:
        _son_tour(adresse)
        code, texte, entetes = _demander_robots(adresse)
        _tour_fini(adresse)
        anti_robot = bool(entetes.get('cf-mitigated') or entetes.get('x-amzn-waf-action'))
        html = code == 200 and (texte.lstrip('\ufeff \t\r\n').startswith('<') or len(texte) < 600 and CONTROLE.search(texte))
        if code == 200 and not html and not anti_robot:
            delais = [float(d.replace(',', '.')) for d in re.findall(r'(?im)^\s*crawl-delay\s*:\s*([\d.,]*\d)', texte)]
            return texte, max(delais, default=0)
        if code == 404 and not anti_robot:
            return '', PAUSE_SANS_ROBOTS
        attente = attente_demandee(entetes)
        dit = 'page HTML ou contrôle anti-robot' if html else texte if code is None else 'HTTP %d' % code
        if attente:
            dit += ', attente demandée : %d s' % attente
        noter(adresse, 'robots.txt : ' + dit)
        if code in (301, 302, 303, 307, 308) and entetes.get('Location') and sauts < 5:
            suite = urllib.parse.urljoin(adresse, entetes['Location'])
            if suite.startswith(('http://', 'https://')) and not ferme(suite):
                adresse, sauts = suite, sauts + 1
                continue
        if (code is None or code >= 500 and not attente and not anti_robot) and essai < 3:   # panne passagère : trois essais
            time.sleep(3 * essai)
            essai += 1
            continue
        duree = None if html or anti_robot or code in (401, 403) else max(JOUR, attente) if code == 429 else 0
        for a in (adresse, hote):
            fermer(a, 'robots.txt illisible (%s)' % dit, duree)
        return None, 0


def refus(adresse):
    """Pourquoi on ne peut pas lire cette adresse, ou None si c'est permis."""
    hote = '/'.join(adresse.split('/')[:3])
    raison = ferme(adresse)
    if raison:
        return raison
    if hote not in _lus:
        texte, pause = _lire_robots(hote)
        if texte is None:
            return ferme(adresse)
        t = _tours[site(adresse)]
        t[0] = max(t[0], pause)
        _lus[hote] = texte
    texte = _lus[hote]
    if re.search(r'(?im)^\s*disallow\s*:[^#\n]*[*$]', texte):
        return 'robots.txt avec des jokers, que Python ne sait pas lire : à lire à la main'
    regles = urllib.robotparser.RobotFileParser()
    regles.parse(texte.splitlines())
    noms = [n for n in re.findall(r'(?im)^\s*user-agent\s*:\s*([^\s#]+)', texte) if re.match('(?i)claude|anthropic', n)]
    return None if all(regles.can_fetch(n, adresse) for n in [CLIENT, *noms]) else 'interdit par le robots.txt'


def exiger(*adresses):
    with _verrou:
        for adresse in adresses:
            motif = refus(adresse)
            if motif:
                sys.exit('%s : %s ; rien demandé' % (adresse, motif))
        for adresse in {site(a): a for a in adresses}.values():                           # un site, un tour
            _son_tour(adresse)


class AutreChose(Exception):
    """La réponse n'est pas le fichier demandé."""


def sonder(adresse):
    demande = urllib.request.Request(adresse, headers={'User-Agent': CLIENT, 'Range': 'bytes=0-3'})
    try:
        with urllib.request.build_opener(_SansRenvoi).open(demande, timeout=60) as r:
            if r.read(4) != b'PAR1':
                raise AutreChose('réponse HTTP %d qui n\'est pas du Parquet' % r.status)
    finally:
        _tour_fini(adresse)



RENVOIS = (301, 302, 303, 307, 308)


def _json_ou_refus(corps):
    """L'objet JSON d'une réponse 200 ; AutreChose si c'est une page HTML, un contrôle anti-robot ou un refus dit en JSON. Un résumé d'article qui parle
    de captchas est une donnée : dans un JSON, seul un message d'erreur est jugé sur ses mots."""
    texte = corps.decode('utf-8', 'replace')
    try:
        objet = json.loads(texte)
    except ValueError:
        if texte.lstrip('\ufeff \t\r\n').startswith('<') or len(texte) < 600 and CONTROLE.search(texte):
            raise AutreChose('page HTML ou contrôle anti-robot à la place des données') from None
        raise                                                                             # réponse coupée : une panne
    if isinstance(objet, dict) and {'error', 'message'} & set(objet) and len(texte) < 600 and CONTROLE.search(texte):
        raise AutreChose('contrôle anti-robot à la place des données')
    return objet


def lire_json(adresse, entetes=None, delai=60):
    """(objet, en-têtes) d'une demande, à son tour (exiger). Un renvoi n'est suivi que sur le même hôte, et à son tour lui aussi : ailleurs, une clé
    partirait vers un site dont on n'a pas lu le robots.txt. Un refus ferme le site et arrête le programme (sur_erreur) ; toute autre erreur remonte."""
    for _ in range(6):
        exiger(adresse)
        demande = urllib.request.Request(adresse, headers={**(entetes or {}), 'User-Agent': CLIENT})
        try:
            with urllib.request.build_opener(_SansRenvoi).open(demande, timeout=delai) as r:
                if r.headers.get('cf-mitigated') or r.headers.get('x-amzn-waf-action'):
                    raise AutreChose('contrôle anti-robot (HTTP %d)' % r.status)
                return _json_ou_refus(r.read()), r.headers
        except AutreChose as e:
            sur_erreur(adresse, e)
        except urllib.error.HTTPError as e:
            e.close()
            robot = e.headers.get('cf-mitigated') or e.headers.get('x-amzn-waf-action')
            sur_erreur(adresse, AutreChose('contrôle anti-robot (HTTP %d)' % e.code) if robot else e)
            if e.code not in RENVOIS or not e.headers.get('Location'):
                raise
            suite = urllib.parse.urljoin(adresse, e.headers['Location'])
            if suite.split('/')[:3] != adresse.split('/')[:3]:
                raise urllib.error.HTTPError(adresse, e.code, 'renvoi vers un autre hôte, pas suivi : ' + urllib.parse.urlsplit(suite).netloc, e.headers, None) from None
            renvoi = suite
        finally:
            _tour_fini(adresse)
        adresse = renvoi
    raise urllib.error.HTTPError(adresse, 508, 'renvois sans fin', {}, None)


def code_http(e):
    """Le code HTTP que porte une erreur d'urllib ou de DuckDB (attribut), ou de pyarrow (dans la phrase) ; None s'il n'y en a pas."""
    code = getattr(e, 'status_code', None) or getattr(e, 'code', None)
    m = None if code else re.search(r'(?i)\bhttp\b[^\d]{0,60}\b([345]\d\d)\b', str(e))
    return int(code or m[1]) if code or m else 403 if 'ACCESS_DENIED' in str(e) else None


def sur_erreur(adresse, e):
    code = code_http(e)
    if code in (401, 403):
        fermer(adresse, 'HTTP %d' % code)
    elif code == 429:                                                                     # ici, pas d'attente : arrêt tout de suite
        attente = attente_demandee(getattr(e, 'headers', None) or {})
        noter(adresse, 'HTTP 429, attente demandée : ' + ('%d s' % attente if attente else 'non dite'))
        fermer(adresse, 'HTTP 429', max(JOUR, attente))
    elif isinstance(e, AutreChose):
        fermer(adresse, str(e))
    else:
        return code is None or code >= 500
    sys.exit('%s : refusé par le site, arrêt' % adresse)

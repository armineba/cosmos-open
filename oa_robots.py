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
import ipaddress
import json
import os
import re
import stat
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
DERNIERE = datetime.datetime(9999, 12, 31, tzinfo=datetime.timezone.utc)   # une fin plus lointaine s'écrit ainsi
DATE = re.compile(r'(?!0000)\d{4}-\d\d-\d\dT([01]\d|2[0-3]):[0-5]\d:[0-5]\d(\.\d+)?(Z|[+-]([01]\d|2[0-3]):[0-5]\d)', re.A)    # la seule forme de date lue dans une liste
CONTROLE = re.compile(r'captcha|not a (?:robot|bot)|are you (?:a )?(?:human|robot)|unusual traffic|too many requests|(?:access|request) (?:denied|blocked)', re.I)

_verrou = threading.RLock()
_lus = {}                                                          # hôte → règles
_tours = {}                                                        # site → [pause, instant d'où elle se compte (perf_counter : time.time() retarde de 15 ms)]
_journal_perdu = ''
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
    global _journal_perdu
    ligne = '[%sZ] %s : %s : %s' % (_date(_maintenant())[:19], _programme(), urllib.parse.urlsplit(adresse).hostname, texte)   # jamais l'adresse complète
    print(ligne, flush=True)
    try:
        _ecrire('_journal_refus.txt', ligne + '\n')
    except OSError as e:                                            # la fermeture qui suit s'écrit quand même ; plus rien n'est demandé après
        _journal_perdu = "le journal des refus ne s'écrit pas (%s)" % e.strerror
        print(_journal_perdu, flush=True)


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
        return re.sub(':80$' if u.scheme == 'http' else ':443$', '', u.netloc.split('@')[-1].lower())    # le port d'office ne s'écrit pas, comme en JavaScript
    m = h.split('.')
    if re.fullmatch(_PARTAGES, h) or len(m) < 3:
        return h
    long = h.endswith('.europa.eu') or len(m[-1]) == 2 and (re.fullmatch(_SECOND, m[-2]) or re.fullmatch(_REGIONS.get(m[-1], '(?!)'), m[-2]))
    return '.'.join(m[-3 if long else -2:])


NOM = re.compile(r'([a-z0-9_-]+(\.[a-z0-9_-]+)*\.?|\[[0-9a-f:]+\])(:[1-9][0-9]*)?', re.I | re.A)    # un nom écrit dans une liste : autre chose ne fermerait rien


def _jumeaux(nom):
    """Ce nom, et le même avec ou sans « www. » quand site() en fait deux noms : fermé sous l'un, « gov.br » l'est sous l'autre. nouveaute.py nomme ses lignes avec site() : elle ne change pas."""
    if nom.startswith('www.'):
        return {nom, nom[4:]}
    return {nom, 'www.' + nom} if re.search('[a-z]$', nom) and site('https://www.' + nom) == 'www.' + nom else {nom}


def _est_un_nom(nom):
    """Vrai pour un nom de site ou d'hôte. Un port ou une adresse IP impossibles ne fermeraient rien."""
    adresse = 'https://' + nom
    return bool(NOM.fullmatch(nom)) and not _deguisee(adresse) and (urllib.parse.urlsplit(adresse).port or 0) < 65536    # au-delà, port lève ValueError


@functools.lru_cache(4096)
def _noms_ecrits(nom):
    """Un nom écrit à la main se lit comme une adresse : « A.ORG », « a.org. », « a.org:443 », « sous.a.org » ferment a.org, et « 127.0.0.1:80 » ferme 127.0.0.1."""
    return frozenset().union(*map(_jumeaux, (nom, site('https://' + nom), site('http://' + nom))))


def _noms(x):
    """Les noms d'une fermeture : le site écrit, celui que site() lui donne aujourd'hui, à lui et à son hôte, et leurs jumeaux."""
    if not _est_un_nom(x['site']) or x.get('hote') is not None and not _est_un_nom(x['hote']):
        raise ValueError
    return _noms_ecrits(x['site']) | (_noms_ecrits(x['hote']) if x.get('hote') is not None else set())


def _json(texte):
    """Le JSON que JavaScript lit aussi : ni NaN ni Infinity, que Python accepte. Une liste se lit pareil dans les deux portes."""
    def refuse(mot):
        raise ValueError(mot)
    try:
        return json.loads(texte, parse_constant=refuse)
    except RecursionError:
        raise ValueError('trop emboîté') from None


TAILLE_MAX = 64_000_000                                             # octets, mille fois la plus longue de nos listes
_vues = {}                                                          # liste → vrai : lue par ce lancement ; faux : cherchée, jamais écrite


def _texte(fichier):
    """Le texte d'un fichier ordinaire : un tube nommé bloquerait le programme, /dev/zero remplirait la mémoire. Zéro octet : une écriture coupée ; nos
    programmes ne créent jamais une liste vide."""
    with open(fichier, 'rb', opener=lambda f, mode: os.open(f, mode | getattr(os, 'O_NONBLOCK', 0))) as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode):
            raise OSError('pas un fichier ordinaire')
        if not 0 < s.st_size <= TAILLE_MAX:
            raise OSError('démesurée' if s.st_size else 'vide, zéro octet')
        return f.read().decode('utf-8')


def _ecrit(t):
    """Une raison, une signature : au moins une lettre ou un chiffre, pas un signe invisible."""
    return isinstance(t, str) and any(c.isalnum() for c in t)


def _lire_liste(fichier):
    """Le texte d'une liste, ou None si elle n'a jamais été écrite : son dossier, ou le premier au-dessus qui existe, s'ouvre et ne la contient pas. Tout
    le reste lève une erreur (dossier interdit, lien cassé ou en rond, disque débranché) : une liste qu'on ne sait pas lire n'est jamais prise pour une
    liste vide. os.path.exists, lui, répond « non » dans tous ces cas. Une liste déjà lue ne disparaît pas :
    quelqu'un l'a déplacée. La première fois, on regarde deux fois : un éditeur qui enregistre l'enlève un instant."""
    try:
        texte = _texte(fichier)
        if texte.strip():
            _vues[fichier] = True
        elif _vues.get(fichier):
            raise ValueError('vidée depuis sa dernière lecture')
        return texte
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
    if _vues.get(fichier):
        raise OSError('disparue depuis sa dernière lecture')
    if fichier in _vues:
        return None
    _vues[fichier] = False
    threading.Event().wait(0.05)
    return _lire_liste(fichier)


def _ecrivable(fichier):
    """Vrai si cette liste s'ouvre en écriture (rien n'y est mis) ; pas encore là, le premier dossier au-dessus qui existe. Un refus qui ne peut pas s'écrire
    serait redemandé au lancement suivant."""
    chemin = os.path.abspath(fichier)
    try:
        open(chemin, 'r+b').close()
        return True
    except FileNotFoundError:
        while not os.path.exists(chemin) and os.path.dirname(chemin) != chemin:
            chemin = os.path.dirname(chemin)
        return os.access(chemin, os.W_OK)
    except OSError:
        return False


def _fermeture(fichier, nom):
    """La dernière fermeture de ce site écrite dans cette liste (raison, fin en secondes, noms), ou None. Une liste ou une ligne illisible ferme tout."""
    trouvee = None
    try:
        texte = _lire_liste(fichier) or ''
    except (OSError, ValueError) as e:
        dit = getattr(e, 'strerror', None) or e                     # sans le chemin du disque : nouveaute.py rend cette phrase aux agents
        return '%s illisible (%s) : à réparer' % (os.path.basename(fichier), dit), float('inf'), set()
    for n, ligne in enumerate(texte.split('\n'), 1):
        if not ligne.strip(' \t\r'):
            continue
        try:
            x = _json(ligne)
            noms = _noms(x)
        except (ValueError, KeyError, TypeError, AttributeError):
            return '%s, ligne %d illisible : à réparer' % (os.path.basename(fichier), n), float('inf'), set()   # elle cache peut-être un site fermé
        if _ecrit(x.get('rouvert')):                                # un texte, une date ; sinon la ligne se lit comme si le mot n'y était pas : elle ferme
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
        tout = _json(texte)
        exact, projet = urllib.parse.urlsplit(adresse).netloc.lower(), _brut_du_projet()
        for h, x in tout.items():
            sauf = x.get('sauf', [])
            if not isinstance(sauf, list) or not all(isinstance(s, str) and s.endswith('.' + h) for s in sauf):
                raise ValueError(h)
            if 'sauf' in x and not _ecrit(x.get('sauf_decide')):   # personne ne dit l'avoir décidé
                raise ValueError(h)
            if not _est_un_nom(h.removesuffix(':sens')):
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
            nu = urllib.parse.urlsplit('https://' + h).hostname.rstrip('.')                              # « A.ORG:443 » nomme a.org
            if (fin is None or fin > time.time()) and (hote == nu or hote.endswith('.' + nu) or 'www.' + hote == nu if nomme else nom in _noms_ecrits(h)):
                trouvee = trouvee or '%s depuis le %s (%s, liste de nouveaute.py)' % (x['etat'], str(x.get('quand'))[:10], x.get('raison'))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 'nouveaute/sites_fermes.json illisible : à réparer'                                  # elle cache peut-être un site fermé
    return trouvee


def _deguisee(adresse):
    """Vrai si le nom d'hôte n'est pas écrit en clair. urllib lit « b%2Eorg » ou « ｂ.org » comme b.org, et 1572394766 comme une adresse IP : la demande partait
    vers un site fermé que ce nom ne montrait pas. JavaScript remet lui-même ces noms en clair ; ici, ils sont refusés. Un nom accentué s'écrit en « xn-- ».
    Une barre oblique inverse aussi : dans « https://a.org\\@b.org/ », JavaScript lit a.org et Python b.org."""
    if '\\' in re.split('[?#]', adresse, maxsplit=1)[0]:
        return True
    u = urllib.parse.urlsplit(adresse)
    h = u.hostname or ''
    if re.search(r':(?![1-9][0-9]*$)[^\]]*$', u.netloc.split('@')[-1], re.A):       # un port vide, « 0443 », « +443 » : le site d'une adresse IP porte son port
        return True
    if ':' in h or re.search(r'(^|\.)(\d+|0x[0-9a-f]*)\.*$', h, re.A):    # une adresse IP n'a qu'une écriture, sans point final ni zone « % »
        try:
            ip = ipaddress.ip_address(h)
        except ValueError:
            return True
        v4 = getattr(ip, 'ipv4_mapped', None)                       # JavaScript écrit [::ffff:c000:207] ; Python 3.13 et après, ::ffff:192.0.2.7
        return h != ('::ffff:%x:%x' % divmod(int(v4), 65536) if v4 else str(ip)) or '%' in h
    return not re.fullmatch(r'[a-z0-9_-]+(\.[a-z0-9_-]+)*\.?', h)


def _fin_commune(nom):
    """« gouv.fr », « github.io », « org » : la fin de beaucoup d'adresses, pas un site."""
    dessus = nom.split('.', 1)[-1]
    return re.search('[a-z]$', nom) and site('https://x.' + nom) == 'x.' + nom and site('https://x.y.' + dessus) != 'x.y.' + dessus


@functools.lru_cache(None)                                          # une table illisible n'est pas gardée : elle est relue à la demande suivante
def _interdits():
    """sites_interdits.json, à côté de ce fichier : {site: {raison, lu_le, source}}. Lève une
    erreur si elle est illisible. nouveaute.py s'en servira (sa livraison 18) : garder ce nom et cette forme."""
    tout = _json(_texte(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sites_interdits.json')))
    for nom, x in tout.items():
        if not re.fullmatch(r'[a-z0-9_-]+(\.[a-z0-9_-]+)*', nom) or _deguisee('https://' + nom) or site('https://' + nom) != nom or _fin_commune(nom) or not all(_ecrit(x[k]) for k in ('raison', 'lu_le', 'source')):
            raise ValueError(nom)
    if not tout:
        raise ValueError('aucun site')
    return tout


def ferme(adresse):
    """Pourquoi le site de cette adresse est fermé, ou None. Les trois listes sont relues à chaque fois : un autre programme a pu y écrire."""
    if _journal_perdu:
        return _journal_perdu + ' : un refus serait perdu'
    if _deguisee(adresse):
        return "nom d'hôte déguisé, à écrire en clair"
    nom = site(adresse)
    try:
        interdit = next((x for x in map(_interdits().get, _jumeaux(nom)) if x), None)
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
        if duree != 0:                                              # la liste avant le journal : si l'un des deux ne s'écrit pas, que ce ne soit pas elle
            ligne = json.dumps({'site': nom, 'hote': urllib.parse.urlsplit(adresse).netloc, 'raison': motif, 'le': _date(_maintenant()), 'jusqua': jusqua, 'programme': _programme()}, ensure_ascii=False)
            try:
                _ecrire('_sites_fermes.jsonl', '\n' + ligne + '\n')
            except OSError as e:
                sys.exit("un refus n'a pas pu s'écrire (%s), plus rien n'est demandé. À ajouter à la main à _sites_fermes.jsonl : %s" % (e.strerror, ligne))
        noter(adresse, 'site %s fermé %s : %s' % (nom, "jusqu'à réouverture" if duree is None else "jusqu'au " + jusqua if duree else 'pour ce lancement', motif))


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
    """Retry-After, en secondes ou en date → secondes. « 7200s » est lu ; plusieurs durées ou dates (deux en-têtes) : la plus longue, sans compter ce qui ne se
    lit pas. Une date sans fuseau est à l'heure universelle, comme dans toute réponse HTTP."""
    tous, dites = entetes.get_all('Retry-After') if hasattr(entetes, 'get_all') else [entetes.get('Retry-After')], [0]
    for x in (m.strip() for v in tous or [] for m in re.split(r',(?!\s*\d\d?[ -][a-z]{3})', v or '', flags=re.I | re.A)):    # la virgule de « Thu, 24 Dec » reste
        if re.fullmatch(r'\d+\s*s?', x, re.I | re.A):                                       # pas isdigit() : « ² » en est un pour lui, pas pour float()
            dites.append(int(min(float(re.match(r'\d+', x, re.A)[0]), 1e12)))              # int() refuse plus de 4 300 chiffres ; fermer() écrira le 31/12/9999
        elif re.search(r'\d:\d\d', x, re.A):
            try:
                d = datetime.datetime.fromisoformat(x.replace('Z', '+00:00')) if re.match(r'\d{4}-', x, re.A) else email.utils.parsedate_to_datetime(x)
                dites.append((d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)).timestamp() - time.time())
            except (TypeError, ValueError, OverflowError, OSError):
                pass
    return max(dites)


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
        if ferme(adresse):                                                                # fermé par un autre programme pendant l'attente
            if not ferme(hote):
                fermer(hote, 'robots.txt illisible (renvoi vers un site fermé)', 0)
            return None, 0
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
    if not _ecrivable(_brut('_sites_fermes.jsonl')):
        return '_sites_fermes.jsonl ne peut pas être écrite : un refus serait perdu'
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
        for adresse in adresses:                                                          # un autre programme a pu fermer le site pendant l'attente
            motif = ferme(adresse)
            if motif:
                sys.exit('%s : %s ; rien demandé' % (adresse, motif))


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

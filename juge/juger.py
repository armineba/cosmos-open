# -*- coding: utf-8 -*-
"""Le juge : un dépôt arrive dans un ticket, une machine dit si sa forme est bonne et refait son calcul. Elle n'a aucun droit et n'écrit rien dans le dépôt.

    python juge/juger.py --colis colis.md [suite.md]         à la main, sur des fichiers
    python juge/juger.py --ticket ticket.json                sur GitHub : le ticket et sa suite, lus une seule fois par --lire
    python juge/juger.py --lire PROPRIETAIRE/DEPOT NUMERO --sortie ticket.b64     lit un ticket avec « gh » ; le rend serré, pour passer d'une tâche à l'autre
    … --forme                                                sans refaire le calcul ; dit s'il y en a un (« refaire=oui »). Un verdict où un calcul reste à refaire ne propose jamais d'accord
    … --depot DOSSIER                                        où sont wiki/ et atelier/ (défaut : ce dépôt)
    … --sortie verdict.json                                  pour repondre.py, au lieu d'une réponse à l'écran

Code de sortie : 0, rien à redire (avec --forme : la forme est bonne) ; 1, une faute, ou un calcul faux ou pas refait ; 3, ce ticket n'est pas, au signe près, un dépôt de l'outil : le portier s'en occupe, le juge se tait ; 4, il est trop gros pour passer d'une tâche à l'autre.

Le texte jugé vient d'un inconnu. Il ne se lit que dans un fichier, jamais dans une ligne de commande. Tout morceau repris dans la réponse est mis entre accents graves :
le site n'y fait ni lien, ni mention d'une personne.
"""
import argparse
import base64
import contextlib
import datetime
import fnmatch
import gzip
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

ICI = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('outil_wiki', os.path.join(ICI, '..', 'wiki', 'outils', 'wiki.py'))
W = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(W)

VERDICT = '<!-- cosmos-verdict v1 -->'
MACHINE = ('github-actions[bot]', 'Bot')                      # le compte des programmes de GitHub ; aucune personne ne peut porter ce nom, il a des crochets
DELAI = 300                                                   # secondes, pour compiler et refaire un calcul
EN_TOUT = 540                                                 # secondes, pour tous les calculs d'un dépôt : moins que la coupure de juger.yml, qui ne laisserait aucune phrase
FAUTES_VUES = 8
LIGNES_VUES, LIGNE_MAX, OCTETS_VUS = 120, 2000, 60000         # ce qu'une personne lit d'un coup, et ce que le site accepte ; au-delà, on ne montre pas un bout en se taisant : pas d'accord
PARAGRAPHE = 1000                                             # signes : le plus long paragraphe écrit de bonne foi dans ce wiki en fait 752
LONGUE = 500                                                  # signes : une ligne plus longue sort de l'écran
PLAFOND = 20                                                  # inscriptions par la machine seule, par compte de confiance et par 24 heures ; au-delà, un passage plus tard, ou une personne
DE_CHAQUE = 20                                                # et travaux de chaque sorte, dans un dépôt et dans ces mêmes 24 heures : un seul ticket en porte soixante
RESERVEES, RESERVE_JOURS = 5, W.PRISE_JOURS                   # réservations en cours par compte, et leur durée en jours, que la machine inscrit seule : une réservation retire une tâche à tous les autres
EFFACE = ('ghost', 10137)                                     # le compte que le site met à la place de tout compte effacé : ce n'est personne en particulier
PASSAGE = 120000                                              # signes : une variable d'environnement n'en porte pas plus de 131 072 sous Linux


def garder(controle):
    """Un jugement relit tout le registre six fois : les fautes d'un même texte ne se cherchent qu'une fois."""
    vus = {}

    def lire(*ce_texte):                                          # avec son nom de fichier, ou la place de la page : les mêmes mots n'ont pas les mêmes fautes partout
        if ce_texte not in vus:
            vus[ce_texte] = tuple(controle(*ce_texte))
        return list(vus[ce_texte])
    lire.vus = vus
    return lire


W.fautes_du_texte, W.fautes_de_page = garder(W.fautes_du_texte), garder(W.fautes_de_page)


def normal(texte):
    """Le site change les fins de ligne : elles ne comptent pas."""
    return (texte or '').replace('\r\n', '\n').strip('\n')


def empreinte(texte):
    """L'accord d'une personne porte sur ce texte-là. Un mot changé, une autre empreinte. Entière : quelques signes seulement, et un auteur décidé trouverait un autre texte qui commence pareil."""
    return hashlib.sha256(normal(texte).encode('utf-8', 'surrogatepass')).hexdigest()


# Un signe changé, et le portier efface le ticket : on ne demande donc jamais de le modifier. Le rouvrir relance le contrôle ; la conversation d'un dépôt entier est verrouillée.
RELANCE = 'Pour recommencer, ferme ce ticket puis rouvre-le, sans toucher à son texte. Le site ne te laisse pas faire ? Ouvre un nouveau ticket avec le même texte.'


RELANCES = 10                                                 # réponses de la machine sur un ticket : au-delà, plus de contrôle. Les siennes seulement : dix commentaires d'un inconnu faisaient taire le juge
JUGE = '<!-- cosmos-texte v1 %s %s -->'                       # « refus » ou « lu », puis l'empreinte du texte jugé
OUBLI = 7 * 24                                                # heures, comptées depuis l'ouverture du ticket : ensuite, le portier ferme celui dont le texte n'a pas de verdict. 0 : jamais


def est_depot(texte):
    return normal(texte).startswith(W.COLIS + '\n')


def etat(corps, suite=''):
    """'depot' : au signe près un dépôt de l'outil ; 'attend' : il en manque la suite ; 'libre' : tout le reste, dont un colis sans aucune page, que l'outil n'écrit jamais. Le portier ferme un texte
    libre, le juge ne lui répond pas. Un lot que l'outil n'écrirait pas est un texte libre aussi : une page, elle, a sa taille et ses blancs bornés dans « ouvrir_colis »."""
    fichiers, faute = W.ouvrir_colis(W.recoller(corps, suite)) if est_depot(corps) else ({}, 'libre')
    if faute == W.SUITE_MANQUE:                               # la première moitié se contrôle déjà seule : sinon, n'importe quel texte derrière trois lignes fixes restait affiché une heure
        lus = W.fichiers_du_texte(normal(corps))
        return 'attend' if lus and all(re.fullmatch(W.COLIS_NOM, n) for n in lus) and W.emballer(lus, W.EN_DEUX[0]) == normal(corps) else 'libre'
    return 'libre' if faute or all('/' in n for n in fichiers) or any(W.fautes_de_lot(n, x) for n, x in fichiers.items() if W.est_lot(n)) else 'depot'


def suite_de(corps, auteur, commentaires):
    """La suite d'un dépôt trop long, ou ''."""
    return (la_suite(corps, auteur, commentaires) or {}).get('body') or ''


def la_suite(corps, auteur, commentaires):
    """Le premier commentaire de l'auteur du ticket qui porte la marque d'une suite. Celui d'une autre personne ne compte pas. Le premier, jamais le dernier : un commentaire effacé ne laisse aucune
    date. Avec le dernier, un auteur montrait une suite propre le temps d'un accord, puis l'effaçait, et la sale, déjà jugée, revenait sans que rien ne le dise."""
    if not auteur or auteur.lower() == EFFACE[0] or not normal(corps).startswith('\n'.join(W.EN_DEUX[0]) + '\n'):
        return None
    return next((c for c in commentaires if (c.get('user') or {}).get('login') == auteur and normal(c.get('body')).startswith(W.COLIS_SUITE + '\n')), None)


def entier(ticket):
    """Le texte sur lequel tout porte : contrôle, accord, inscription."""
    return W.recoller(ticket.get('body'), ticket.get('suite'))


def gh(*a):
    r = subprocess.run(['gh', 'api', *a], capture_output=True)
    if r.returncode:
        raise RuntimeError('gh api %s : %s' % (a[0], r.stderr.decode('utf-8', 'replace').strip()[:200]))
    return pages(r.stdout.decode('utf-8'))


def pages(texte):
    """Ce que « gh api » rend. Avec --paginate, une liste par page : selon sa version, une seule ou l'une derrière l'autre."""
    lire, r, i = json.JSONDecoder(), [], 0
    while texte[i:].strip():
        x, i = lire.raw_decode(texte, len(texte) - len(texte[i:].lstrip()))
        r.append(x)
    return r[0] if len(r) == 1 else [y for x in r for y in x]


def intact(c):
    return bool(c.get('created_at')) and c['created_at'] == c.get('updated_at')


def aplatir(c):
    """Un commentaire du site, avec ce qui nous sert seulement."""
    qui = c.get('user') or {}
    return {'user': qui.get('login') or '', 'user_id': qui.get('id'), 'type': qui.get('type'), 'permission': None, 'body': c.get('body') or '', 'created_at': c.get('created_at'), 'updated_at': c.get('updated_at')}


def de_la_machine(c):
    return (c.get('user'), c.get('type')) == MACHINE and intact(c)


def verdicts(commentaires):
    """[(empreinte, texte du verdict)] : ce que la machine de contrôle a elle-même proposé à l'accord sur ce ticket, du plus ancien au plus récent."""
    r = []
    for c in commentaires or []:
        corps = (c.get('body') or '').replace('\r\n', '\n')
        if de_la_machine(c) and corps.startswith(VERDICT + '\n'):
            r += [(e, corps) for e in re.findall(r'(?m)^/admettre ([0-9a-f]{64})$', corps)]
    return r


def juge_sur(verdict):
    """(empreinte du texte jugé ou None, True si c'est un refus) : ce qu'une réponse de la machine dit d'elle-même."""
    m = re.match(re.escape(VERDICT) + r'\n' + re.escape(JUGE).replace('%s', '(refus|lu)', 1).replace('%s', '([0-9a-f]{64})', 1) + r'\n', (verdict or '').replace('\r\n', '\n'))
    return (m.group(2), m.group(1) == 'refus') if m else (None, False)


def dernier_verdict(commentaires):
    """(rang, empreinte ou None, texte) du dernier verdict de la machine sur ce ticket, bon ou mauvais. Un verdict plus vieux ne vaut plus rien : le registre, ou le texte, a changé entre les deux."""
    for i, c in reversed(list(enumerate(commentaires or []))):
        corps = (c.get('body') or '').replace('\r\n', '\n')
        if de_la_machine(c) and corps.startswith(VERDICT + '\n'):
            return i, next((e for e, _ in reversed(verdicts([c]))), None), corps
    return -1, None, ''


def tous(demander, adresse, pages=20):
    """Toutes les pages d'une liste, 2 000 lignes au plus : au-delà, quelqu'un inonde le dépôt, et une personne doit s'en mêler."""
    r = []
    for page in range(1, pages + 1):
        lignes = demander('%s%sper_page=100&page=%d' % (adresse, '&' if '?' in adresse else '?', page))
        r += lignes
        if len(lignes) < 100:
            break
    return r


def reponses(commentaires):
    """Combien de fois la machine a répondu sur ce ticket. Les commentaires des autres ne comptent pas : ils se posent plus vite que le portier ne les efface."""
    return sum(((c.get('user') or {}).get('login'), (c.get('user') or {}).get('type')) == MACHINE for c in commentaires)


def lire_ticket(depot, numero, demander=gh):
    t = demander('repos/%s/issues/%d' % (depot, int(numero)))
    qui, corps = t.get('user') or {}, t.get('body') or ''
    commentaires = tous(demander, 'repos/%s/issues/%d/comments' % (depot, int(numero)))
    deja = verdicts(aplatir(c) for c in commentaires)
    return {'number': int(numero), 'user': qui.get('login'), 'user_id': qui.get('id'), 'body': corps, 'suite': suite_de(corps, qui.get('login'), commentaires), 'deja': deja[-1][0] if deja else None, 'combien': reponses(commentaires), 'ouvert': t.get('created_at')}


def serrer(ticket):
    return base64.b64encode(gzip.compress(json.dumps(ticket, ensure_ascii=False).encode('utf-8', 'replace'), mtime=0)).decode('ascii')


def cite(texte, n=160):
    """Un morceau de texte inconnu, rendu inerte. Coupé, il le dit."""
    t = ' '.join(''.join(' ' if c == '`' or W.invisible(c) or c in '\n\t' else c for c in str(texte)).split())
    return '`%s`' % (t if len(t) <= n else t[:n].rstrip() + ' … (coupé ici)') if t else '`?`'


def copier(depot, vers):
    """Tout le registre, sauf ce que l'outil laisse à la racine de wiki/ chez qui s'en sert. Plus bas, un fichier déposé peut porter n'importe lequel de ces noms : sans lui, la copie serait
    en faute, et le dépôt de n'importe qui serait refusé."""
    racine = os.path.join(depot, 'wiki')
    laisses = {racine: ('brouillon', 'essaim-*', 'envoi-*', 'champs*.json', '.verrou'), os.path.join(racine, 'outils'): ('__pycache__',)}
    for d in ('wiki', 'atelier'):
        shutil.copytree(os.path.join(depot, d), os.path.join(vers, d), ignore=lambda ici, noms: [n for n in noms if any(fnmatch.fnmatch(n, x) for x in laisses.get(ici, ()))])
    if os.path.exists(W.vrai_chemin(racine, W.CONFIANCE)):
        os.makedirs(os.path.join(vers, 'juge'), exist_ok=True)
        shutil.copyfile(W.vrai_chemin(racine, W.CONFIANCE), W.vrai_chemin(os.path.join(vers, 'wiki'), W.CONFIANCE))
    return os.path.join(vers, 'wiki')


COMMANDES = (['ranger'], ['verifier', '--strict'])


def echec(wiki):
    """La première commande de rangement qui échoue sur ce dossier, et ce qu'elle dit ; ('', []) si tout passe."""
    for commande in COMMANDES:
        code, dit = silencieux(wiki, *commande)
        if code:
            return '« wiki.py %s »' % ' '.join(commande), dit
    return '', []


def registre_en_faute(depot):
    """Ce que le registre a déjà de travers, sans aucun dépôt : ce n'est la faute de personne qui dépose."""
    try:
        journal(os.path.join(depot, 'wiki'))
    except JournalAbime as e:
        return [str(e)]
    with tempfile.TemporaryDirectory(prefix='juge-') as bac:
        quoi, dit = echec(copier(depot, bac))
        return ['%s échoue sur le registre seul' % quoi, *dit] if quoi else []


def calculs(fichiers):
    """{nom de la tentative: les fichiers de son programme}, pour celles qui se refont."""
    r = {}
    for n, t in fichiers.items():
        if n.startswith('tent-'):
            code = W.lire('tent', t, n)['code'] + '/'
            if code + W.REJEU in fichiers:
                r[n[:-3]] = {x[len(code):]: y for x, y in fichiers.items() if x.startswith(code)}
    return r


PAS_PRETE = 'la machine de contrôle n\'est pas prête à lancer un calcul'
MUET = 'ce que dit le programme n\'est pas repris ici ; le voir chez soi, avec « wiki.py lancer PROGRAMME.rs FONCTION --donnees DONNEES.json »'
COURT = 'à rejuger, cette machine a manqué de temps ou de mémoire pour compiler le programme'


def refaire(programme, reste=DELAI):
    """{pareil, dit, …} : pareil vaut None si le calcul n'a pas été refait. Dans un processus à part : s'il tombe ou s'il traîne, le juge répond quand même."""
    if reste <= 0:
        return {'pareil': None, 'dit': 'les autres calculs de ce dépôt ont pris tout le temps ; les déposer dans plusieurs tickets'}
    try:
        r = subprocess.run([sys.executable, os.path.abspath(__file__), '--refaire'], input=json.dumps(programme).encode('utf-8'), capture_output=True, timeout=min(DELAI, reste))
        j = json.loads(r.stdout.decode('utf-8').strip().split('\n')[-1])
        if j['pareil'] is not None and not isinstance(j['pareil'], bool):
            raise ValueError
        return dict(j, dit=j['dit'])
    except subprocess.TimeoutExpired:
        return {'pareil': None, 'dit': 'coupé : les autres calculs de ce dépôt avaient déjà pris du temps ; les déposer dans plusieurs tickets'} if reste < DELAI else {'pareil': None, 'dit': 'pas fini en %d secondes sur cette machine' % DELAI}
    except (ValueError, KeyError, IndexError, TypeError):
        return {'pareil': None, 'dit': 'le bac à sable s\'est arrêté sans réponse'}


def refaire_ici():
    """L'autre bout : lit le programme sur l'entrée standard, écrit une ligne."""
    try:
        j, x = W.refaire(json.loads(sys.stdin.buffer.read().decode('utf-8')))
        pareil, dit = W.comparer(j, x)
        dit = re.sub('^réponse [0-9a-f]{32}, alors que [0-9a-f]{32} était annoncée', 'une autre réponse que celle qui est annoncée', dit)      # la vraie ne se publie pas : la machine calculerait pour l'auteur
        dit = re.sub(r'^même réponse, mais \d+ pas, alors que \d+ étaient annoncés$', 'même réponse, mais pas le même nombre de pas', dit)      # un nombre de pas peut porter une réponse
        dit = re.sub(r'(?s)^le programme rend «.*', 'la réponse écrite dans rejeu.json n\'est pas celle que le programme rend', dit)      # ni la vraie, ni la phrase écrite à la main à sa place
        r = {'pareil': pareil, 'dit': dit, 'programme': j['programme'], 'fonction': j['fonction'], 'donnees': j['donnees'], 'rend': W.reponse_entiere(x.valeur)[:LONGUE]}
    except W.SansBac as e:                                    # des phrases fixes : ce que dit le bac à sable peut reprendre un mot du programme, donc de son auteur
        r = {'pareil': None, 'dit': COURT if isinstance(e, W.PasJuge) and not isinstance(e, W.MauvaiseMachine) else PAS_PRETE}
    except W.DitDuProgramme as e:                             # ni son message d'arrêt, ni la ligne où il s'arrête, ni ses lignes reprises par rustc : un programme pouvait chercher neuf minutes ce que veut son auteur, puis le dire là
        r = {'pareil': False, 'dit': '%s ; %s' % (e.debut.split(',')[0], 'budget de pas épuisé' if re.fullmatch(r'budget de pas épuisé \(\d+\)', e.brut) else MUET)}
    except RuntimeError as e:
        r = {'pareil': False, 'dit': str(e)}
    print(json.dumps(r))


def dire_calcul(tent, programme, r):
    """Une ligne par calcul : ce qui a tourné, ce qu'il rend, et ce qui est joint sans jamais tourner. inscrire.py relit son début."""
    if r['pareil'] is not True:                               # ni oui, ni non : ce n'est pas un oui
        return 'Calcul de `%s` : **%s** : %s.' % (tent, 'pas refait' if r['pareil'] is None else 'pas ce qui est annoncé', cite(r['dit'], 400))
    autres = sorted(set(programme) - {r['programme'], r['donnees'], W.REJEU})
    return 'Calcul de `%s` : **refait**, %s. Le programme `%s`, fonction `%s`, rend %s ; rien ne dit encore qu\'il répond à la question.%s%s' % (
        tent, r['dit'], r['programme'], r['fonction'], 'un texte, pas repris ici : le lire dans rejeu.json' if '"' in r['rend'] else cite(r['rend'], 200),            # un texte est une phrase que l'auteur choisit ; un nombre, non
        '' if r['donnees'] else ' **Il ne lit aucune donnée** : sa réponse peut être écrite d\'avance dans son texte.', ' Joints, **jamais lancés ici** : %s.' % ', '.join('`%s`' % x for x in autres) if autres else '')


REFAIT = r'(?m)^- Calcul de `(tent-%s)` : \*\*refait\*\*' % W.SIGNES


journal, JournalAbime = W.journal, W.JournalAbime             # le wiki le lit aussi : il dit quels comptes ont cherché, et ce qu'une machine a refait


def noter(wiki, ligne):
    """Une ligne de plus au journal. Le juge l'écrit dans sa copie, l'inscription dans le registre : sans elle, le verdict ne verrait ni le compte qui dépose, ni le calcul refait."""
    with open(W.vrai_chemin(wiki, W.JOURNAL), 'a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + '\n')


def ranges(fichiers, ecrits):
    """Les noms de ce dépôt qui viennent d'entrer : ceux d'un autre, déjà là, ne sont pas à lui."""
    return sorted(n for n in fichiers if any(e.endswith('/' + n) for e in ecrits))


def neuves(w, ecrits):
    return [p for g in W.GENRES for p in w.pages[g] if p.chemin in ecrits]


SANS_COMPTE = 'le compte qui a ouvert ce ticket n\'existe plus : on ne sait plus de qui vient cette voix. Quelqu\'un peut rouvrir ce dépôt sous son nom.'


def compte_de(ticket):
    """Un compte se reconnaît à son numéro : son nom peut changer, et resservir à un autre. None : compte effacé, on ne sait plus de qui vient ce dépôt."""
    if ticket.get('user_id') == EFFACE[1] or (ticket.get('user') or '').lower() == EFFACE[0]:
        return None
    return ticket.get('user_id') or ticket.get('user')


LOT_RESERVE = 'seul un compte de confiance (juge/confiance.json) peut déposer un lot de couples ; ce dépôt ne vient pas de l\'un d\'eux'


def compte_refuse(wiki, fichiers, compte):
    """[pourquoi ce compte ne peut pas déposer cela]. compte : le numéro que GitHub donne, jamais un mot du texte ; à la main, sur des fichiers, on ne le connaît pas, et un lot est donc refusé."""
    return [LOT_RESERVE] if any(map(W.est_lot, fichiers)) and compte not in W.comptes_surs(wiki) else []


def voix_en_trop(w, ecrits, compte):
    """Un compte, une voix par sujet, et vingt réservations en cours. compte : celui qui dépose, ou None à la main ; ce qu'il a déjà fait entrer est dans le journal."""
    noms = {n for j in journal(w.dossier) if compte and (j.get('compte_id') or j.get('compte')) == compte for n in j['fichiers']}
    prises = [p for p in w.pages['prise'] if W.en_cours(p) and (p.chemin in ecrits or os.path.basename(p.chemin) in noms)]
    trop = ['%d réservations en cours pour ce compte : %d au plus' % (len(prises), W.ESSAIM_AGENTS)] if len(prises) > W.ESSAIM_AGENTS and any(p.chemin in ecrits for p in prises) else []
    return trop + W.voix_en_trop(neuves(w, ecrits), [p for g in W.GENRES for p in w.pages[g] if os.path.basename(p.chemin) in noms and p.chemin not in ecrits])


def par_la_machine(j):
    """Cette ligne du journal est-elle entrée sans qu'une personne l'accepte ? Les lignes d'avant n'ont pas ce champ : une personne avait accepté chacune."""
    return j.get('accord') == 'machine'


def dire_voix(w, ecrits):
    """Qui a donné un avis sur ce que ce dépôt touche. Quatre comptes tenus par une même personne ne se voient pas d'ici : la phrase le dit à qui accepte. Une voix que personne n'a lue se dit aussi."""
    de = {n: j for j in journal(w.dossier) for n in j['fichiers']}

    def qui_a_mis(t):
        j = de.get(os.path.basename(t.chemin)) or {}
        return cite(j.get('compte') or 'un compte pas noté', 40) + (', **inscrit par la machine, lu par personne**' if par_la_machine(j) else '')
    touches, r = {W.voix(t) for t in neuves(w, ecrits)} - {''}, []
    for v in sorted(touches):
        qui = ['%s par %s' % (W.metier(t), 'ce ticket' if t.chemin in ecrits else qui_a_mis(t)) for g in W.GENRES for t in w.pages[g] if W.voix(t) == v]
        if len(qui) > 1 or not v.startswith('tent-'):
            r.append('Qui s\'est prononcé sur `%s` : %s.' % (v, ' ; '.join(qui)))
    if r:
        r.append('Un compte n\'a qu\'une voix par sujet. Il en faut quatre pour qu\'un sujet entre, dont une recherche refaite par un compte de confiance. **Quatre comptes tenus par la même personne ne se voient pas d\'ici** : c\'est à toi de regarder qui est derrière.')
    return r


def place(w, ident):
    p = w.prob.get(ident)
    if not p:
        return 'absent'
    ts = w.de(ident, 'tent')
    cs = w.de(ident, 'controle')
    dit = W.avancement(p, ts) if W.etat(p, cs, ts) == 'tentée' else None
    return W.OU[p.chemin.rsplit('/', 1)[0]] + (', suspendu' if W.en_suspens(p, cs) else ', tentée' + (' : ' + dit) * (dit != 'tentée') if dit else '')


def effets(avant, apres, sujets):
    """[(sujet, avant, après)] : ce que l'accord change. Un sujet qui entre dans le wiki ou en sort, une réponse refaite à l'identique, une page déjà là qui change de place."""
    return [(i, a, b) for i, a, b in ((i, place(avant, i), place(apres, i)) for i in sujets) if a != b and (a != 'absent' or W.OU[W.LISTE] in b)]


def devient(i, b):
    return '`%s` devient « %s »' % (i, b)


def devenir(i, a, b):
    """La phrase que le verdict écrit et que l'inscription cherche : le même effet, à partir du même état."""
    return '%s (avant : « %s »)' % (devient(i, b), a)


def dire_effet(avant, apres, sujets):
    return ['**Accepter ce dépôt %s** : %s.' % ('change le wiki' if W.OU[W.LISTE] in a + b else 'déplace une page', devenir(i, a, b)) + next((' ' + sens for mot, sens in W.ESSAIS.items() if ' : ' + mot in b), '')
            for i, a, b in effets(avant, apres, sujets)]


# ------------------------------------------------------------------------------------- ce que la machine inscrit sans personne

SEULE = '**Rien à faire : la machine l\'inscrira toute seule**, à un de ses prochains passages.'                     # inscrire.py cherche cette ligne entière, puis refait tout le calcul : l'imiter ne sert à rien
ATTEND = '**Ce compte est de confiance, mais ce dépôt attend l\'accord d\'une personne** : la machine ne l\'inscrira pas toute seule, parce que :'
LOT_ATTEND = 'il porte un lot de couples, et un lot attend toujours l\'accord d\'une personne'


def promise(verdict):
    """Ce verdict annonce-t-il que la machine inscrira seule ? Une ligne entière : tout ce qui vient d'un dépôt est derrière un tiret."""
    return SEULE in (verdict or '').split('\n')


def sur(wiki, compte):
    """Ce compte est-il dans « juge/confiance.json » ? Par son numéro, que donne le site : jamais par un nom, jamais par ce que dit un dépôt."""
    return type(compte) is int and compte in W.comptes_surs(wiki)


def sur_ici(compte):
    """La même chose, d'après la liste de « main », d'où ce programme vient : pour choisir quoi lire et quoi répondre. Liste illisible : personne. L'inscription, elle, regarde celle du registre."""
    try:
        return sur(os.path.join(os.path.dirname(ICI), 'wiki'), compte)
    except JournalAbime:
        return False


def admis(w, mesures=None):
    """Les sujets que leurs avis font entrer dans la liste. mesures : comme si l'outil de contrôle laissait passer cela."""
    vraies = W.MESURES
    W.MESURES = mesures or vraies
    try:
        return {i for i, p in w.prob.items() if W.nouveaute(p, w.de(i, 'controle')) == 'admise'}
    finally:
        W.MESURES = vraies


def garde(avant, apres, fichiers, compte=None):
    """Pourquoi la machine n'inscrit pas toute seule ce dépôt d'un compte de confiance, en phrases ; [] si rien ne l'en empêche. avant, apres : le registre sans ce dépôt, puis avec lui, rangé. Le verdict
    l'annonce, l'inscription le refait sur le registre du moment : deux dépôts jugés ensemble peuvent faire à deux ce qu'aucun ne fait seul."""
    dans = lambda w: {i for i, p in w.prob.items() if p.chemin.startswith(W.LISTE + '/')} | admis(w)
    # 0. un lot de couples : c'est la liste que tous les agents relisent ; il attend toujours une personne, même d'un compte de confiance
    r = [LOT_ATTEND] * any(map(W.est_lot, fichiers))
    # 1. la liste des sujets : personne n'y entre ni n'en sort, pas même une page que ce dépôt ne nomme pas
    r += ['il change la liste des sujets du wiki : %s' % devenir(i, place(avant, i), place(apres, i)) for i in sorted(dans(avant) ^ dans(apres))]
    demain = dict.fromkeys(W.MESURES, '0 sur 1')                                                              # le jour où « main » dit ce que vaut l'outil, plus aucun ticket ne passe devant une personne
    sans, avec = admis(avant, demain), admis(apres, demain)                                                   # ce jour-là, sans ce dépôt, puis avec lui
    r += ['il donne à `%s` son dernier avis : ce sujet entrerait dans la liste le jour où l\'outil de contrôle sera mesuré' % i for i in sorted(avec - sans - dans(apres))]
    r += ['il écarte `%s` : ce sujet serait dans la liste le jour où l\'outil de contrôle sera mesuré, et n\'y serait plus' % i for i in sorted(sans - avec - (dans(avant) - dans(apres)))]
    # 2. les réservations : peu, et courtes
    noms = {n for j in journal(apres.dossier) if compte and (j.get('compte_id') or j.get('compte')) == compte for n in j['fichiers']} | set(fichiers)
    prises = [p for p in apres.pages['prise'] if os.path.basename(p.chemin) in noms]
    ici = [p for p in prises if os.path.basename(p.chemin) in fichiers]
    if ici and sum(map(W.en_cours, prises)) > RESERVEES:
        r.append('ce compte aurait %d réservations en cours, %d au plus sans une personne' % (sum(map(W.en_cours, prises)), RESERVEES))
    tard = (datetime.date.fromisoformat(W.aujourdhui()) + datetime.timedelta(days=RESERVE_JOURS)).isoformat()
    r += ['`%s` réserve %s, plus de %d jours' % (p['identifiant'], W.fin_prise(p), RESERVE_JOURS) for p in ici if p['jusqu\'au'] > tard]
    # 3. pas trop de travaux d'une même sorte
    r += ['il apporte %d fichiers « %s », %d au plus sans une personne' % (n, W.GENRES[g]['mot'], DE_CHAQUE) for g, n in par_genre(fichiers).items() if n > DE_CHAQUE]
    # 4. ce qui a l'air de parler à un agent, preuves comprises : même de confiance, un compte recopie ce que son agent a lu sur le web
    r += ['une personne doit lire %s' % cite(x, 300) for x in W.a_lire_de_pres(fichiers)]
    return r[:FAUTES_VUES] + ['et %s de plus' % W.pluriel(len(r) - FAUTES_VUES, 'raison')] * (len(r) > FAUTES_VUES)


def par_genre(noms):
    r = {g: sum(n.startswith(g + '-') and '/' not in n for n in noms) for g in W.GENRES}
    return {g: n for g, n in r.items() if n}


def plafond(wiki, compte, fichiers=()):
    """La phrase qui dit que ce compte a eu tout ce qu'il peut faire entrer sans personne pour aujourd'hui, ou ''. Vingt-quatre heures glissantes, à l'heure universelle, d'après le journal."""
    hier = (W.maintenant() - datetime.timedelta(hours=24)).strftime('%Y-%m-%d %H:%M')
    lignes = [j for j in journal(wiki) if par_la_machine(j) and (j.get('compte_id') or j.get('compte')) == compte and '%s %s' % (j.get('le'), j.get('heure')) > hier]
    deja, la = par_genre(n for j in lignes for n in j['fichiers']), par_genre(fichiers)
    trop = next((g for g in la if g in deja and deja[g] + la[g] > DE_CHAQUE), None)
    return ('ce compte a déjà eu %s par la machine en 24 heures, %d au plus' % (W.pluriel(len(lignes), 'inscription'), PLAFOND) if len(lignes) >= PLAFOND else
            'ce compte a déjà fait entrer %d fichiers « %s » par la machine en 24 heures, %d au plus' % (deja[trop], W.GENRES[trop]['mot'], DE_CHAQUE) if trop else '')


def lu_par(c):
    """Qui a lu, tel que c'est déclaré : l'avis d'un modèle local ne pèse pas autant, et la personne qui accepte doit le savoir. Rien de dit se dit aussi."""
    return ', **un modèle local**' if W.local(c) else ', un agent en ligne' if c['lu par'] else ' (modèle local ou agent en ligne : pas dit)'


def pas_rejoue(w, t, fichiers):
    """Ce qu'une tentative montre et que cette machine n'a pas lancé : à dire, sinon la personne croit que tout est vérifié."""
    ident, code = t['identifiant'], t['code']
    siens = sorted(n.split('/', 1)[1] for n in fichiers if code and n.startswith(code + '/'))
    if w.joints.get(W.dossier_joint(w, t)) and not siens:
        autres = [x['identifiant'] for x in w.pages['tent'] if x['code'] == code and x is not t]
        return '`%s` : cite le code `%s`, déjà déposé%s. **Il n\'a pas été relancé pour ce dépôt.**' % (ident, code, ' avec ' + ', '.join('`%s`' % x for x in autres[:3]) if autres else '')
    if siens:
        return '`%s` : **rien n\'a tourné ici**. Des fichiers sont joints (%s), mais pas de `%s` : rien ne dit quoi lancer.' % (ident, ', '.join('`%s`' % x for x in siens[:10]), W.REJEU)
    ailleurs = '' if code.rstrip('.').lower() in ('', W.INCONNU) else ' Elle dit que son code est ici, et personne ne l\'a regardé : %s.' % cite(code)
    return '`%s` : **rien à refaire ici**, aucun programme n\'est joint.%s' % (ident, ailleurs)


def deja_connus(avant, fichiers):
    """[la phrase qui dit quels couples de ce lot ont déjà leur place], ou []. L'inscription la refait : deux lots des mêmes couples, jugés ensemble, ne pouvaient pas se connaître."""
    lots = [W.lire_net(x) for n, x in fichiers.items() if W.est_lot(n)]
    connus = W.couples_connus(avant) if lots else ()
    r = [str(c['rang']) for j in lots for c in j['couples'] if W.id_couple(c['A']['nom'], c['B']['nom']) in connus]
    return ['À savoir, déjà dans une page ou dans un autre lot : rang %s.' % ', '.join(r)] * bool(r)


def dire_lot(avant, nom, texte):
    """Ce qu'une personne doit voir d'un lot avant de l'accepter : chaque couple, et ce qu'aucune machine n'a regardé."""
    j = W.lire_net(texte)
    return ['**Une liste de %d couples à relire**, `%s`, tirée de %s%s ; données : %s.' % (len(j['couples']), nom[:-5], cite(j['origine'], len(j['origine'])), ', écrite le %s' % j['le'] if 'le' in j else ', sans jour', cite(j['donnees'], len(j['donnees']))),
            *['Ce lot ne dit pas quel jour il a été écrit : il sera relu avec les plus anciens.'] * ('le' not in j),
            'Cette machine a contrôlé la forme. Les comptes, les ponts et les titres sont **déclarés** : elle ne les a pas refaits.',
            *deja_connus(avant, {nom: texte}),
            *('Rang %d : %s (%s) et %s (%s).' % (c['rang'], cite(c['A']['nom']), c['A']['champ'], cite(c['B']['nom']), c['B']['champ']) for c in j['couples'])]


def silencieux(wiki, *commande):
    """(code, lignes) d'une commande de l'outil, sans rien écrire à l'écran : la sortie de ce programme est lue par une machine."""
    sortie = io.StringIO()
    with contextlib.redirect_stdout(sortie):
        code = W.main(list(commande), wiki)
    return code, sortie.getvalue().strip().split('\n')


def joints(fichiers):
    """Les fichiers joints, tous nommés. Une ligne trop longue sort de l'écran, un texte sous cent lignes vides aussi : le dire, sinon personne ne lit jusqu'au bout."""
    r, defile = [], dict(x.split(' : ', 1) for x in W.a_faire_defiler(fichiers))
    for d in sorted({n.split('/')[0] for n in fichiers if '/' in n}):
        noms = ['`%s`%s' % (n.split('/', 1)[1], ' (à faire défiler jusqu\'au bout : %s)' % defile[n] if n in defile else '') for n in sorted(fichiers) if n.startswith(d + '/')]
        r += ['À lire avant d\'accepter, dans `%s`%s : %s.' % (d, ', suite' if k else '', ', '.join(noms[k:k + 6])) for k in range(0, len(noms), 6)]
    longues = ['`%s`, une ligne de %d signes' % (n, max(map(len, t.split('\n')))) for n, t in sorted(fichiers.items()) if '/' not in n and max(map(len, t.split('\n'))) > PARAGRAPHE]
    pres = ['`%s`, %s' % (n.rsplit('/', 1)[-1], dit) for n, dit in (x.split(' : ', 1) for x in W.a_lire_de_pres(fichiers))]
    return r + ['À lire jusqu\'au bout : %s.' % ' ; '.join(longues[k:k + 10]) for k in range(0, len(longues), 10)] + [
        '**À lire de près, des agents liront ce texte** : %s.' % ' ; '.join(pres[k:k + 6]) for k in range(0, len(pres), 6)]


def tenir(lignes):
    """(les lignes qui tiennent dans un verdict, combien n'y tiennent pas)."""
    garde, octets = [], OCTETS_VUS
    for x in lignes:
        octets -= len(json.dumps(x, ensure_ascii=False).encode('utf-8', 'replace')) + 2
        if len(garde) == LIGNES_VUES or len(x) > LIGNE_MAX or octets < 0:
            break
        garde.append(x)
    return garde, len(lignes) - len(garde)


def resultat(fautes=(), lignes=(), refaire=False, calcul='', registre=False, panne=False, garde=None):
    """calcul : '' (rien à refaire, ou refait et juste), 'faux', 'pas refait'. registre : les fautes sont les siennes, pas celles du dépôt. panne : le contrôle est tombé, on ne sait rien du dépôt.
    garde : None si une personne doit l'accepter, comme pour tout compte qui n'est pas de confiance ; pour un compte de confiance, pourquoi la machine ne l'inscrit pas seule, [] si elle le peut."""
    lignes, de_trop = tenir(list(lignes))
    fautes = [str(f)[:2 * LONGUE] for f in fautes[:FAUTES_VUES]] + ['et %d de plus' % (len(fautes) - FAUTES_VUES)] * (len(fautes) > FAUTES_VUES)
    return {'bon': not (fautes or calcul or de_trop), 'fautes': fautes, 'lignes': lignes, 'de_trop': de_trop, 'refaire': refaire, 'calcul': calcul, 'registre': registre, 'panne': panne, 'garde': garde}


def juger(texte, depot, forme=False, compte=None):
    """Tout ce qui se sait sans juger le fond ; voir « resultat »."""
    debut = time.monotonic()
    fichiers, faute = W.ouvrir_colis(normal(texte))
    if faute:
        return resultat([faute])
    try:
        journal(os.path.join(depot, 'wiki'))
        W.comptes_surs(os.path.join(depot, 'wiki'))
    except JournalAbime as e:
        return resultat([str(e)], registre=True)
    fautes, lot = compte_refuse(os.path.join(depot, 'wiki'), fichiers, compte), next(filter(W.est_lot, fichiers), None)
    if fautes:
        return resultat(fautes)
    with tempfile.TemporaryDirectory(prefix='juge-') as bac:
        w = W.Wiki(copier(depot, bac))
        ecrits, fautes = W.poser(w, fichiers)
        if lot and not ecrits and not fautes:
            fautes = ['%s : ce lot est déjà là ; il n\'y a rien à écrire' % lot]
        noms = ranges(fichiers, ecrits)
        if ecrits and compte:                                                                               # comme si l'accord était donné : l'effet se calcule avec le compte de ce ticket, et avec ses calculs refaits
            noter(w.dossier, {'compte_id': compte, 'fichiers': noms, 'tentatives': [x for x in calculs(fichiers) if x + '.md' in noms]})
        apres = W.Wiki(w.dossier)
        fautes = fautes or voix_en_trop(apres, ecrits, compte)
        if fautes:
            return resultat(fautes)
        quoi, dit = echec(w.dossier)                                                                        # ce qu'« inscrire » fera : si cela tombe, autant le savoir avant l'accord
        if quoi:
            deja = registre_en_faute(depot)
            return resultat(deja or ['%s échoue avec ce dépôt' % quoi, *dit], registre=bool(deja))
        fin, neufs = W.Wiki(w.dossier), neuves(apres, ecrits)
        sujets = list(dict.fromkeys(W.sujet_de(apres, p) for p in neufs))
        lignes = ['Contient : %s ; %s, %d signes.' % (', '.join(dict.fromkeys(W.metier(p) for p in neufs)) or ('un lot' if lot else 'rien que le dépôt n\'ait déjà'), W.pluriel(len(fichiers), 'fichier'), len(normal(texte)))]
        lignes += dire_lot(w, lot, fichiers[lot]) if lot else []
        if any(p.compte not in (None, compte) for g in ('controle', 'tent', 'rejeu') for p in w.pages[g] if os.path.basename(p.chemin) in fichiers):
            lignes.append('**Une partie de ce dépôt est déjà entrée, au nom d\'un autre compte.** C\'est ton travail ? Refais-le à ta date, puis redépose-le : il comptera à ton nom.')
        lignes += dire_effet(w, fin, sujets)
        if W.barre() and any(i in fin.prob and W.OU[W.LISTE] not in place(fin, i) for i in sujets):
            lignes.append('Aucun sujet n\'entre aujourd\'hui dans le wiki, même si ce dépôt est accepté : %s.' % W.barre())
        lignes += ['`%s` reste « %s » : %s.' % (i, W.PAS_REFAIT, W.A_REFAIRE) for i in sujets if i in fin.prob and W.a_refaire(fin.prob[i], fin.de(i, 'controle'))]
        for i in sujets:
            if i in apres.prob:                                                                             # une personne compare les deux : entières, l'une sous l'autre
                lignes += ['Sujet `%s` : %s' % (i, cite(apres.prob[i]['Question'], LIGNE_MAX)), 'En anglais : %s' % cite(apres.prob[i]['Question in English'], LIGNE_MAX)]
        proches = [q['identifiant'] for i in sujets if i in apres.prob and i + '.md' in fichiers for _, q in apres.voisines(apres.prob[i])]
        if proches:
            lignes.append('**Sujets presque pareils, à comparer** : %s.' % ', '.join('`%s`' % x for x in dict.fromkeys(proches)))
        for c in neufs:
            if c.genre == 'controle':
                lignes.append('Nouveauté : contrôle en ligne **déclaré**, fait le %s, par %s%s, verdict « %s ». Cette machine ne l\'a pas refait.' % (c['date'], cite(c['agent'], 40), lu_par(c), c['verdict']))
        for c in neufs:
            if c.genre == 'rejeu':
                lignes.append('%s **déclaré** de `%s` : %s, par %s%s.' % ('Démenti' if c['étape'] else 'Rejeu', c['fichier rejoué'], c['résultat'], cite(c['agent'], 40), lu_par(c)))
        for c in neufs:
            if c.genre == 'prise':
                lignes.append('Réservation de `%s`, pour « %s », par %s, %s.' % (c['vise'], c['pour'], cite(c['agent'], 40), W.fin_prise(c)))
        lignes += dire_voix(apres, ecrits)
        programmes, calcul = calculs(fichiers), ''
        for tent, programme in programmes.items():
            r = {'pareil': None, 'dit': 'pas encore, seule la forme est contrôlée'} if forme else refaire(programme, EN_TOUT - (time.monotonic() - debut))
            calcul = calcul if r['pareil'] is True or calcul == 'faux' else 'pas refait' if r['pareil'] is None else 'faux'
            lignes.append(dire_calcul(tent, programme, r))
        for t in neufs:
            if t.genre == 'tent' and t['identifiant'] not in programmes:
                lignes.append(pas_rejoue(apres, t, fichiers))
            if t.genre == 'tent' and (t['édition du cosmos'] or t['Demandes au cosmos']):
                lignes.append('`%s` : ce qu\'elle dit avoir demandé au cosmos est **déclaré** ; cette machine n\'a pas refait ces demandes.' % t['identifiant'])
        don = W.dons(neufs)
        if don:
            lignes.append(W.dire_don(don)[0].upper() + W.dire_don(don)[1:] + '.')
        return resultat(lignes=lignes + joints(fichiers), refaire=bool(programmes), calcul=calcul, garde=garde(w, fin, fichiers, compte) if sur(w.dossier, compte) else None)


def refuse(r):
    """Un vrai refus : ce texte-là ne peut pas entrer. Ni une panne, ni un registre en faute, ni une suite qui manque, ni un calcul à regarder."""
    return bool(r['fautes']) and r['fautes'] != [W.SUITE_MANQUE] and not r.get('registre') and not r.get('panne')


def limite(ticket):
    """La phrase qui dit de ne pas modifier ce ticket, et quand il se ferme s'il n'est pas contrôlé, ou ''."""
    try:
        fin = datetime.datetime.strptime(ticket['ouvert'], '%Y-%m-%dT%H:%M:%SZ') + datetime.timedelta(hours=OUBLI)
    except (KeyError, TypeError, ValueError):
        return ''
    return '\nNe modifie jamais le texte de ce ticket : corrige tes fichiers, puis ouvre un nouveau ticket. Un ticket dont la machine n\'a pas contrôlé le texte se ferme après le %s (heure universelle) ; rien n\'est perdu, il se refait.\n' % fin.strftime('%d/%m/%Y, %H h %M') if OUBLI else ''


def dire(texte, r, deja=None, dernier=False):
    """La réponse écrite sur le ticket : ce qu'une personne lit avant de décider. deja : l'empreinte que la machine a proposée la dernière fois sur ce ticket. dernier : il n'y en aura pas d'autre."""
    l = [VERDICT, JUGE % ('refus' if refuse(r) else 'lu', empreinte(texte))]
    if r['bon']:
        seule = r.get('garde') == []
        l += ['**Contrôle automatique : la forme est bonne.** ' + ('Le fond, personne ne l\'a lu.' if seule else 'Le fond, c\'est à une personne de le lire.'), '']
        if deja and deja != empreinte(texte):
            l += ['**Le texte de ce ticket a changé depuis le contrôle d\'avant : tout est à relire.**', '']
    elif r['fautes'] == [W.SUITE_MANQUE]:
        l += ['**Contrôle automatique : il manque la suite de ce dépôt.** Il est trop long pour un seul texte. Colle le second, celui dont le nom finit par « -suite.md », dans un commentaire de ce ticket, dans l\'heure : sans sa suite, il est fermé ensuite. Le contrôle repart tout seul.']
    elif r['fautes'] and r.get('registre'):
        l += ['**Contrôle automatique : le registre lui-même est en faute. Ce n\'est pas ton dépôt.** Rien ne peut entrer tant qu\'une personne qui a des droits ne l\'a pas réparé. ' + RELANCE, ''] + ['- ' + cite(f, LONGUE) for f in r['fautes']]
    elif r['fautes'] and r.get('panne'):
        l += ['**Contrôle automatique : le contrôle est tombé. Rien ne dit que ton dépôt est en faute.** Une personne doit regarder pourquoi. ' + RELANCE, '']
        l += ['- ' + cite(f, LONGUE) for f in r['fautes']]
    elif r['fautes']:
        l += ['**Contrôle automatique : ce dépôt ne peut pas entrer tel quel.** Ce ticket va être fermé et son texte retiré. Ton travail est resté sur ta machine, dans `wiki/brouillon/` : '
              'corrige, relance `wiki.py envoyer`, et ouvre un nouveau ticket avec le nouveau texte.', ''] + ['- ' + cite(f, LONGUE) for f in r['fautes']]
    elif r['de_trop']:
        l += ['**Contrôle automatique : ce dépôt est trop gros pour être relu d\'un coup.** Il ne peut pas être accepté tel quel. Coupe-le en plusieurs tickets.', '']
    elif r['calcul'] == 'pas refait':
        l += ['**Contrôle automatique : le calcul n\'a pas été refait, il est à rejuger.** Rien ne dit qu\'il est faux, et rien ne peut être accepté. ' + RELANCE, '']
    else:
        l += ['**Contrôle automatique : le calcul refait ne rend pas ce qui est annoncé.**', '']
    l += ['- ' + x for x in r['lignes']]
    if r['de_trop']:
        l.append('- **et %s de plus, pas montrées ici**' % W.pluriel(r['de_trop'], 'ligne'))
    if dernier:
        l = [x.replace(RELANCE, 'Pour recommencer, ouvre un nouveau ticket avec le même texte.') for x in l] + ['- **Dernière réponse sur ce ticket** : il en a déjà reçu %d. Pour un autre contrôle, ouvre un nouveau ticket.' % (RELANCES - 1)]
    if r['bon']:
        l += ['', SEULE] if seule else ['', ATTEND, '', *('- %s ;' % x for x in r['garde'])] if r.get('garde') else []
        l += ['', ('Un autre dépôt entré d\'ici là, ou déjà %d inscriptions par la machine en 24 heures pour ce compte ? Alors elle ne le fera pas, et dira ici pourquoi. '
                    'Pour la retenir, ferme ce ticket avant son prochain passage : elle ne lit que ceux qui sont ouverts. Un passage déjà commencé peut encore l\'inscrire. ' % PLAFOND if seule else '') +
              'Pour accepter ce texte-là, et aucun autre, une personne qui a des droits sur le dépôt répond, seule sur sa ligne :', '', '```text', '/admettre ' + empreinte(texte), '```', '',
              'Dès que ce texte est modifié, même pour revenir au même, cette ligne ne vaut plus rien : il faut un nouveau contrôle, et sa ligne à lui.']
    return '\n'.join(l) + '\n'


def inerte(r):
    """Le verdict d'une machine qui a compilé le programme d'un inconnu : on n'en garde que la forme attendue, sans rien qui appelle une personne, fasse un lien ou imite l'accord."""
    def ligne(x):
        x = ' '.join(''.join(' ' if W.invisible(c) or c in '\n\t' else c for c in str(x)).split())
        x = x.replace('@', '(a)').replace('<', '‹').replace('://', ' : ').replace('/admettre', 'admettre')
        if not re.fullmatch(r'[^`\\]*(?:`[^`]+`[^`\\]*)*', x):                                              # un accent grave seul, et la suite serait du texte vivant
            return cite(x, LIGNE_MAX)
        bouts = x.split('`')                                                                                # un sur deux est entre accents graves : là, le site ne fait rien
        bouts[::2] = [re.sub(r'(?i)www\.', 'www ', b).replace('[', '(').replace(']', ')').replace('#', 'n° ').replace('&', ' et ') for b in bouts[::2]]
        return '`'.join(bouts)
    fautes, lignes = [[str(x) for x in r.get(k)] if isinstance(r.get(k), list) else [] for k in ('fautes', 'lignes')]
    garde, trop = tenir(lignes)
    garde, encore = tenir([ligne(x) for x in garde])                                                        # rendre inerte allonge un peu
    trop += encore + (r['de_trop'] if type(r.get('de_trop')) is int and 0 < r['de_trop'] < 10 ** 6 else 0)
    calcul = r.get('calcul') if r.get('calcul') in ('faux', 'pas refait') else ''
    raisons = [ligne(str(x)[:2 * LONGUE]) for x in r['garde'][:FAUTES_VUES + 1]] if isinstance(r.get('garde'), list) else None
    return {'fautes': [ligne(x[:2 * LONGUE]) for x in fautes[:FAUTES_VUES + 1]], 'lignes': garde, 'de_trop': trop, 'calcul': calcul, 'registre': r.get('registre') is True, 'panne': r.get('panne') is True, 'garde': raisons, 'bon': r.get('bon') is True and not (fautes or trop or calcul)}


def ecrire(chemin, r):
    """D'un coup : coupé au milieu, ce programme laisse le verdict d'avant, jamais la moitié d'un."""
    with open(chemin + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(r, f)                                       # tout en ASCII : un signe abîmé, venu d'un dépôt, ne fait plus tomber l'écriture
    os.replace(chemin + '.tmp', chemin)


def main(arguments=None):
    a = argparse.ArgumentParser(prog='juger.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--colis', nargs='+')
    a.add_argument('--ticket')
    a.add_argument('--lire', nargs=2, metavar=('DEPOT', 'NUMERO'))
    a.add_argument('--depot', default=os.path.dirname(ICI))
    a.add_argument('--forme', action='store_true')
    a.add_argument('--sortie')
    a.add_argument('--refaire', action='store_true', help=argparse.SUPPRESS)
    o = a.parse_args(arguments)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if o.refaire:
        refaire_ici()
        return 0
    if o.lire and o.sortie:
        ticket = lire_ticket(*o.lire)
        if etat(ticket['body'], ticket['suite']) == 'libre':
            return 3
        if (ticket.get('combien') or 0) >= RELANCES:
            print('la machine a déjà répondu %d fois sur ce ticket : plus de contrôle, et plus de réponse' % ticket['combien'], file=sys.stderr)
            return 3
        serre = serrer(ticket)
        if len(serre) > PASSAGE:
            print(empreinte(entier(ticket)))                  # repondre.py --gros le dit
        with open(o.sortie, 'w', encoding='ascii') as f:
            f.write(serre if len(serre) <= PASSAGE else '')
        return 0 if len(serre) <= PASSAGE else 4
    if bool(o.colis) == bool(o.ticket) or len(o.colis or []) > 2:
        a.error('donner --colis (un fichier, et sa suite) ou --ticket ; --lire demande --sortie')
    lus = []
    for x in o.colis or [o.ticket]:
        with open(x, 'rb') as f:
            lus.append(f.read().decode('utf-8-sig', 'replace'))
    ticket = {} if o.colis else json.loads(lus[0])
    texte = W.recoller(*lus) if o.colis else entier(ticket)
    if not est_depot(texte):
        print('ce n\'est pas un dépôt : rien à répondre')
        return 3
    try:
        r = resultat([SANS_COMPTE]) if o.ticket and not compte_de(ticket) else juger(texte, o.depot, o.forme, compte_de(ticket))
    except Exception as e:                                            # un texte que l'outil n'a pas prévu : une panne à dire, sans accuser la personne
        traceback.print_exc()
        r = resultat(['panne du contrôle : %s' % type(e).__name__], panne=True)
    if o.sortie:
        ecrire(o.sortie, r)
        print('refaire=%s' % ('oui' if r['refaire'] else 'non'))
    else:
        print(dire(texte, inerte(r), ticket.get('deja')), end='')
    return 0 if r['bon'] or o.forme and not r['fautes'] and not r['de_trop'] else 1


if __name__ == '__main__':
    sys.exit(main())

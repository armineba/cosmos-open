# -*- coding: utf-8 -*-
"""Mettre à jour cette copie du cosmos : un clic de la personne, à chaque fois. Aucun fichier ne change avant ce clic. Sans clic, une seule chose est demandée à GitHub : y a-t-il une version plus récente ?

  regarder(depot, vers)            ce qui se dit sans réseau : d'où vient cette copie, et de quand elle est
  du_neuf(depot, vers, vide)       la question à GitHub : un seul numéro. Rien n'est téléchargé, rien n'est écrit, rien de la personne ne part
  deja_la(depot, numero)           ce numéro est-il déjà dans cette copie ? Sans réseau
  recevoir(depot, vers, verrou)    la mise à jour, par « wiki.py recevoir » : une avance simple, ou rien ; jamais de mélange, jamais de force
  en_cours(verrou)                 une mise à jour tourne-t-elle, même lancée par un lanceur refermé depuis ?

vers : le dépôt écrit dans edition.json, et lui seul. Son adresse est comparée avant, et git n'a droit qu'à « https », certificat vérifié : ni un autre dépôt, ni un autre chemin. Il ne demande jamais
de mot de passe.
"""
import errno
import os
import re
import subprocess
import sys
import time

import agents
import conduite
import edition

ADRESSE, CHEMIN = 'https://github.com/%s', 'https'               # les essais y mettent un dossier de cette machine
PAS_ECRIT = re.compile(r'Permission denied(?! \()|insufficient permission|read-only file system|no space left|unable to (?:create|write|unlink)|(?:cannot|could not) (?:open|lock|create|write)|failed to write|remove the file manually', re.I)      # « (publickey) » : c'est le site qui refuse
UN_NUMERO = re.compile(r'([0-9a-f]{40}|[0-9a-f]{64})\t(\S+)')
NON = re.compile(r'(?:returned error:|\bHTTP) (?:401|403|429)\b|could not read Username|Authentication failed|gh auth login|rate limit', re.I)      # dit par git ou par « gh » : le site refuse de répondre, ou veut savoir qui demande : on n'insiste pas
QUESTION, REPONSE = 20, 4096                                     # secondes et octets : personne n'attend cette réponse, et elle tient en une ligne
DE_LA_MACHINE = ('GIT_CONFIG_SYSTEM', 'GIT_CONFIG_NOSYSTEM', 'GIT_EXEC_PATH', 'GIT_SSL_CAINFO', 'GIT_SSL_CAPATH')      # où git est posé, et à qui il fait confiance
SANS_OUTIL = re.compile(r'(?:wiki|atelier)/(?!outils/|consignes/).*|[^/]*\.md', re.S)       # les textes ; tout le reste compte comme un outil, et demande de relancer


def _env(url='', base=None):
    """L'environnement de git, et ce qu'on lui impose, quels que soient les réglages de la personne. url : l'adresse écrite dans cette copie. Le certificat est vérifié : un réglage donné pour une
    adresse l'emporte sur le réglage général, on pose donc les deux. L'adresse est suivie telle quelle : beaucoup de gens font remplacer github.com par « ssh », auquel git n'a pas droit ici.
    Un fichier changé des deux côtés fait refuser, au lieu de recevoir des marques de conflit. LC_ALL : git parle anglais, et « panne » le comprend."""
    e = {k: v for k, v in conduite.au_tableau(conduite.sans_python(os.environ if base is None else base)).items() if k.upper() not in ('GIT_SSL_NO_VERIFY', 'GIT_CONFIG_PARAMETERS')}
    impose = [('merge.autoStash', 'false'), ('http.sslVerify', 'true')] + ([('http.%s.sslVerify' % url, 'true'), ('url.%s.insteadOf' % url, url)] if url else [])
    deja = int(e['GIT_CONFIG_COUNT']) if re.fullmatch('[0-9]{1,4}', e.get('GIT_CONFIG_COUNT', ''), re.ASCII) else 0      # ceux de la personne restent, avant les nôtres : le dernier l'emporte
    for n, (cle, valeur) in enumerate(impose, deja):
        e['GIT_CONFIG_KEY_%d' % n], e['GIT_CONFIG_VALUE_%d' % n] = cle, valeur
    return dict(e, GIT_CONFIG_COUNT=str(deja + len(impose)), LC_ALL='C', PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1', GIT_ALLOW_PROTOCOL=CHEMIN, GIT_TERMINAL_PROMPT='0', GIT_ASKPASS='', GCM_INTERACTIVE='never',
                GIT_HTTP_LOW_SPEED_LIMIT='1000', GIT_HTTP_LOW_SPEED_TIME='60')      # un site muet pendant une minute : git abandonne de lui-même


def _personne(vide):
    """L'environnement d'une question que personne n'a posée : git n'y trouve que les réglages de la machine, posés avec lui (les certificats). Ni les réglages de la personne, où une adresse peut porter un jeton,
    ni son « .netrc », ni ses variables « GIT_… », ni les réglages de cette copie. vide : un dossier sans rien. Derrière un relais réglé dans ses seuls réglages à elle, la question reste donc sans réponse."""
    e = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_') and k.upper() not in ('HOMEDRIVE', 'HOMEPATH') or k.upper() in DE_LA_MACHINE}
    return dict(e, HOME=vide, USERPROFILE=vide, XDG_CONFIG_HOME=vide, GIT_CONFIG_GLOBAL=os.devnull, GIT_DIR=vide)      # GIT_DIR : sans lui, git remonterait de ce dossier jusqu'à la copie


def _lancer(commande, dossier, duree=60, url='', erreurs=False):
    """(code de sortie, texte), ou (None, ''). duree None : jusqu'au bout. erreurs : aussi ce que git dit sur sa seconde sortie."""
    try:
        r = subprocess.run(commande, cwd=dossier, env=_env(url), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT if erreurs else subprocess.DEVNULL, timeout=duree, **agents._SANS_FENETRE)
    except (OSError, subprocess.TimeoutExpired):
        return None, ''
    return r.returncode, r.stdout.decode('utf-8', 'replace')


def panne(dit):
    """Ce qui a arrêté git, d'après sa propre phrase : 'certificat' ; 'ecrire', c'est ici qu'il n'a pas pu (dossier protégé, disque plein, un autre git au travail) ; 'reseau' pour tout le reste."""
    if re.search('certificat|CertGet|SEC_E_(?:UNTRUSTED|WRONG|CERT)|CERT_', dit, re.I):
        return 'certificat'
    return 'ecrire' if PAS_ECRIT.search(dit) and not re.search('https?://', dit) else 'reseau'      # une adresse dans la phrase : c'est la liaison qui a échoué, même si le système dit « denied »


# ================================================================ une seule à la fois
def _tenir(verrou):
    """Le verrou, tenu tant que ce fichier reste ouvert et que ce programme vit ; None : un autre le tient. Un disque qui ne sait pas verrouiller ne bloque rien."""
    f = open(verrou, 'a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            f.close()
            return None
    return f


def _essayer(verrou, fois):
    for n in range(fois):
        f = _tenir(verrou)
        if f:
            return f
        time.sleep(0.05)                                         # quelqu'un d'autre regarde peut-être, lui aussi


def en_cours(verrou):
    try:
        f = os.path.exists(verrou) and _essayer(verrou, 3)
    except OSError:
        return False
    if f:
        f.close()
    return f is None


def principal(verrou, *commande):
    """Un programme à part tient le verrou et mène la mise à jour jusqu'au bout, même si la fenêtre du lanceur se ferme : un mélange interrompu laisserait la copie à moitié changée."""
    f = _essayer(verrou, 40)
    if not f:
        print('rien n\'est changé : une autre mise à jour est en cours')
        return 1
    r = subprocess.run(commande, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    f.close()
    sys.stdout.buffer.write(r.stdout)
    return r.returncode


# ================================================================ cette copie
def _git(depot, *mots, url=''):
    """Ce que dit git de cette copie, ou None. Aucune de ces questions ne va en ligne."""
    g = agents.places('git')
    code, texte = _lancer([g[0], *mots], depot, url=url) if g else (None, '')
    return texte.rstrip('\n') if code == 0 else None


def illisible(depot):
    """Pourquoi git ne veut pas lire cette copie, ou None. Un dossier fait par un autre compte de l'ordinateur, ou rangé sur une clé : git donne lui-même la commande qui l'accepte."""
    g = agents.places('git')
    code, texte = _lancer([g[0], 'rev-parse', '--git-dir'], depot, erreurs=True) if g else (0, '')
    if code != 0:
        m = re.search('dubious ownership|unsafe repository', texte) and re.search(r'git config --global --add safe\.directory \S.*', texte)
        return edition.Refus('compte', texte, faire=m[0].strip()) if m else edition.Refus('inconnue', texte or 'git ne répond pas')


def regarder(depot, vers):
    if not os.path.exists(os.path.join(depot, '.git')):          # un ZIP : ni mise à jour, ni envoi
        return {'phase': 'zip'}
    if not vers:
        return {'phase': 'sans'}
    t = _git(depot, 'log', '-1', '--format=%ct') or ''
    return {'phase': 'prete', 'vers': vers, 'du': int(t) if re.fullmatch('[0-9]{1,12}', t, re.ASCII) else None}


def tete(depot):
    return _git(depot, 'rev-parse', 'HEAD')


def venu(depot, avant, apres):
    """Ce qui a changé entre deux états de cette copie. Git ne le dit plus : on fait comme si du code était venu."""
    bouges = [f for f in (_git(depot, 'diff', '--name-only', '--no-renames', '-z', avant, apres) or '\0?').split('\0') if f] if avant != apres else []
    return {'fichiers': len(bouges), 'outils': any(not SANS_OUTIL.fullmatch(f) for f in bouges)}


def _le_depot(depot, vers):
    """(le nom que git lui donne ici, son adresse telle qu'elle est écrite). Refus : ce que git irait chercher sous ce nom n'est pas la branche ordinaire de ce dépôt-là, et d'aucun autre."""
    lire, voulue = lambda *cle: (_git(depot, 'config', '--get-all', '.'.join(cle)) or '').splitlines(), ADRESSE % vers
    pareil = lambda url: re.sub(r'(?:\.git)?/?$', '', url or '').lower() == voulue.lower()
    la = 'upstream' if 'upstream' in (_git(depot, 'remote') or '').split() else 'origin'      # dans une copie de copie, le dépôt d'origine est « upstream » : c'est aussi la règle de wiki.py
    url = next(iter(lire('remote', la, 'url')), '')
    if not pareil(url):
        raise edition.Refus('autre', faire='git remote %s upstream %s' % ('set-url' if la == 'upstream' else 'add', voulue))
    suivie = _git(depot, 'remote', 'get-url', la, url=url)
    detours = ['%s -> %s' % (url, suivie or '?')] if not pareil(suivie) else []
    detours += ['remotes.%s = %s' % (la, x) for x in lire('remotes', la)]      # un groupe du même nom : git irait aussi chez les autres
    detours += ['remote.%s.fetch = %s' % (la, x) for x in lire('remote', la, 'fetch') or ['?'] if not re.fullmatch(r'\+?refs/heads/(\*|[^:*]+):refs/remotes/%s/\1' % la, x)]      # la proposition d'un inconnu, prise pour la branche du dépôt
    if detours:
        raise edition.Refus('detour', phrases=[edition.sans_chemin(x)[:400] for x in detours[:5]])
    if _git(depot, 'config', '--bool', '--get-urlmatch', 'http.sslVerify', url, url=url) == 'false':      # un vieux git n'écoute pas ce que _env lui impose
        raise edition.Refus('sans_controle', faire='git config --global http.sslVerify true')
    return la, url


RAISONS = (('branche', r'se placer d\'abord sur la branche « ([^»]+) » \((git switch .+)\)'),      # pourquoi « wiki.py recevoir » n'a rien changé -> un code (conduite.code_de)
           ('registre', r'la branche « ([^»]+) » ne devrait porter que des travaux, et elle change \d+ autres? fichiers? : (.+?)(?:\. Le dire|$)'),
           ('recule', r'la branche « ([^»]+) » ramène le cosmos'),
           ('courte', r'ta copie ne garde que la fin de l\'histoire du dépôt : « (git fetch [^»]+) »'),
           ('etrangere', r'ta copie et le dépôt « ([^»]+) » n\'ont aucun passé commun'),
           ('commits', r'ta branche « ([^»]+) » a ses propres commits'),
           ('fichier', r'(.+) : changé ici et là-bas'),
           ('autre_maj', r'une autre mise à jour est en cours'))


def _courte(depot, *mots, url='', base=None, **env):
    """(code, texte) d'une question de git, sans clic : bornée en secondes et en octets, et coupée avec tout ce qu'elle a ouvert quand le lanceur se ferme."""
    g = agents.places('git')
    return agents.demander([g[0], *mots], depot, QUESTION, dict(_env(url, base), **env), au_plus=REPONSE, erreurs=True) if g else (None, '')


def du_neuf(depot, vers, vide):
    """Où en est, là-bas, la branche que suit cette copie : (ce qu'on sait, son numéro). Les gardes sont celles de « recevoir », et git ne lit en plus rien de la personne (_personne) : il demande à l'adresse
    elle-même, depuis un dossier vide, sans mot de passe gardé ni en-tête à ajouter. Un agent peut travailler pendant ce temps : rien n'est écrit ici.
      'dit'       le numéro est là
      'refus'     GitHub ne veut pas répondre
      'muet'      pas de réseau, ou une réponse qui n'en est pas une
      'ailleurs'  cette copie ne suit pas ce dépôt, ou rien ne permet de le savoir : la question n'est pas posée"""
    if not vers or not os.path.exists(os.path.join(depot, '.git')) or not agents.places('git') or illisible(depot):
        return 'ailleurs', None
    try:
        _, url = _le_depot(depot, vers)
    except edition.Refus:
        return 'ailleurs', None
    branche = _git(depot, 'symbolic-ref', '-q', 'HEAD') or ''
    if not re.fullmatch(r'refs/heads/\S+', branche):
        return 'ailleurs', None
    code, texte = _courte(vide, '-c', 'credential.helper=', '-c', 'http.extraHeader=', '-c', 'http.%s.extraHeader=' % url, 'ls-remote', '--heads', '--', url, branche, url=url, base=_personne(vide))
    if code != 0:
        return 'refus' if NON.search(texte) else 'muet', None
    lus = [m[1] for m in map(UN_NUMERO.fullmatch, texte.splitlines()) if m and m[2] == branche]      # git rend aussi une branche dont le nom finit pareil
    return ('dit', lus[0]) if len(lus) == 1 else ('muet', None)


def deja_la(depot, numero):
    """Ce numéro est-il dans l'histoire de cette copie ? None : git ne répond pas. Sans réseau, même dans une copie prise à moitié (« git clone --filter »), où git irait chercher de lui-même ce qui manque."""
    code, _ = _courte(depot, 'merge-base', '--is-ancestor', numero, 'HEAD', GIT_ALLOW_PROTOCOL='aucun', GIT_NO_LAZY_FETCH='1')
    return None if code is None else code == 0


def recevoir(depot, vers, verrou):
    """{fichiers : combien ont changé, outils : est-ce que du code est venu}. Refus : rien n'est changé."""
    if not agents.places('git'):
        raise edition.Refus('sans_git')
    pourquoi = illisible(depot)
    if pourquoi:
        raise pourquoi
    la, url = _le_depot(depot, vers)
    avant = tete(depot)
    code, texte = _lancer([agents.python(), '-B', os.path.abspath(__file__), verrou, agents.python(), os.path.join('outils', 'wiki.py'), 'recevoir', '--vers', la], os.path.join(depot, 'wiki'), None, url)
    apres = tete(depot)
    if avant and apres and (avant != apres or code == 0):
        return venu(depot, avant, apres)
    lignes = [x for x in texte.splitlines() if x.strip()]
    dit = lignes[-1] if lignes else ''
    if re.match(r'mise à jour impossible (?:\(git (?:fetch|ls-remote) :|: le dépôt « [^»]*» ne répond pas )', dit):
        raise edition.Refus(panne(dit), dit)
    if dit.startswith('mise à jour impossible (git merge :'):
        a_toi = [f for f in (_git(depot, 'diff', '--name-only', '-z', 'HEAD') or '').split('\0') if f and not SANS_OUTIL.fullmatch(f)]
        if a_toi:
            raise edition.Refus('a_toi', dit, a_toi=[f[:200] for f in a_toi[:5]])
    if dit.startswith('mise à jour impossible') and panne(dit) == 'ecrire':
        raise edition.Refus('ecrire', dit)
    if dit.startswith('rien n\'est changé : ') or dit.endswith('mettre ta version de côté, puis relancer'):
        phrases = [x[len('rien n\'est changé : '):][:400] if x.startswith('rien n\'est changé : ') else x[:400] for x in lignes[:5]]
        raise edition.Refus('refuse', phrases=phrases, raisons=[conduite.code_de(x, RAISONS) for x in phrases])
    raise edition.Refus('inconnue', dit or 'réponse inattendue (%s)' % code)


if __name__ == '__main__':
    sys.exit(principal(*sys.argv[1:]))

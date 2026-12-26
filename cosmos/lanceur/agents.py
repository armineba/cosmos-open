# -*- coding: utf-8 -*-
"""Ce qui est déjà sur la machine de la personne : son agent, ce qui reste de son abonnement, sa liaison avec GitHub.

On ne lit jamais une clé, un jeton ni un fichier de connexion : on demande à l'outil officiel, déjà connecté par la personne, et on ne
garde de sa réponse que ce qui est à l'écran. Aucune de ces demandes ne consomme de jetons (mesuré le 23/12/2026) ; celle qui passe par la porte des
questions est bornée, et son compte est relu à chaque fois (_usage).

  trouver()      les agents qui marchent, et ceux qui sont là mais cassés
  limites(a)     le pourcentage d'usage que donne l'outil lui-même, et comment il est payé
  github()       relié ou non, et sous quel nom de compte
"""
import json
import os
import re
import subprocess
import sys
import threading
import time

CONNUS = {'claude': 'Claude Code', 'codex': 'Codex'}
CLES = {'claude': ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN'), 'codex': ('CODEX_API_KEY', 'OPENAI_API_KEY')}       # présentes : l'outil peut payer à l'usage
TOUTES_LES_CLES = {x for l in CLES.values() for x in l}
DETOUR = re.compile(r'CLAUDE_CODE_USE_(BEDROCK|VERTEX|FOUNDRY|MANTLE|GATEWAY|ANTHROPIC_AWS)|(ANTHROPIC|OPENAI|CODEX)\w*_BASE_URL')      # un autre service que celui de l'éditeur
DE_SESSION = re.compile(r'CLAUDECODE|CLAUDE_PID|CLAUDE_EFFORT|CLAUDE_CODE_(?!(GIT_BASH_PATH|OAUTH_TOKEN)\Z).*')      # ce qu'une session de Claude Code pose dans son terminal ; pas la place de bash, ni la connexion par abonnement
SORTIE_MAX, LECTURE = 4_000_000, 25                            # octets gardés d'une réponse ; secondes laissées à la lecture du pourcentage
FINS = ('.exe', '.cmd', '.bat', '.com') if sys.platform == 'win32' else ('',)
HORS = []                                                      # les dossiers où aucun programme n'est pris : le wiki, et ce qui est téléchargé (posés par lanceur.py)
COURTES, FERME = set(), threading.Event()                       # les demandes courtes en cours ; posé : le lanceur s'en va, plus aucune ne s'ouvre
os.environ['NoDefaultCurrentDirectoryInExePath'] = '1'         # la même règle pour Windows et pour tout ce que nous ouvrons : jamais un programme du dossier courant
_SANS_FENETRE = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {'start_new_session': True}


def oublier_la_session():
    """Ouvert depuis le terminal de Claude Code, le lanceur a reçu les variables de cette session : un jeton de messagerie, un compte. Rien de ce que nous ouvrons n'a à les avoir. Sans CLAUDECODE,
    ce sont des réglages de la personne : ils restent. Un autre service (DETOUR) reste toujours : l'écran doit le dire."""
    noms = {k: k.upper() for k in os.environ}
    if 'CLAUDECODE' in noms.values():
        for k, nom in noms.items():
            if DE_SESSION.fullmatch(nom) and not DETOUR.fullmatch(nom):
                os.environ.pop(k, None)


def python():
    """Le Python de nos propres outils. Ouvert par le raccourci, le lanceur tourne sans console ; ses outils en gardent une, cachée, sinon chaque « git » ouvrirait la sienne."""
    dossier, nom = os.path.split(sys.executable)
    c = os.path.join(dossier, 'python.exe')
    return c if nom.lower() == 'pythonw.exe' and os.path.isfile(c) else sys.executable


def ouvrir(commande, dossier, avec_nous=False, jusqu_au_bout=False, erreurs=False, **k):
    """p.lien tient ensemble ce programme et tout ce qu'il ouvrira. avec_nous : si le lanceur meurt, même tué, tout s'arrête avec lui ; si ce lien ne tient pas, OSError, et sous Windows
    le programme n'a rien fait : il dort encore. Sans avec_nous, c'est une demande courte : quand le lanceur s'en va, plus aucune ne s'ouvre, et celles qui tournent sont coupées, sauf jusqu_au_bout."""
    if FERME.is_set() and not avec_nous:
        raise OSError('le lanceur se ferme')
    windows = sys.platform == 'win32'
    comment = {'creationflags': subprocess.CREATE_NO_WINDOW | 4} if windows else _SANS_FENETRE      # 4 : créé endormi. Lié d'abord, réveillé ensuite : rien de ce qu'il ouvre ne naît hors du lien
    p = subprocess.Popen(commande, cwd=dossier, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE if erreurs == 'a_part' else subprocess.STDOUT if erreurs else subprocess.DEVNULL, **comment, **k)
    try:
        p.lien = _lier(p, avec_nous) if windows else _Groupe(p.pid, avec_nous)
        if avec_nous and not p.lien.tient:
            arreter(p)
            raise OSError('lien refusé')
        if not avec_nous and not jusqu_au_bout:
            COURTES.add(p)
            if FERME.is_set():                                 # regardé après l'avoir notée : ou bien couper_courtes la voit, ou bien c'est ici. Sous Windows elle dort encore : elle n'a rien demandé
                fermer(p)
                raise OSError('le lanceur se ferme')
        if windows and _reveiller(p):
            raise OSError('programme pas réveillé')
    except BaseException:
        COURTES.discard(p)
        p.kill()
        raise
    return p


def _reveiller(p):
    """0 s'il part. Le fil principal que Windows vient de créer n'est plus à notre portée : on réveille le programme entier."""
    import ctypes
    from ctypes import wintypes
    f = ctypes.WinDLL('ntdll').NtResumeProcess
    f.argtypes, f.restype = (wintypes.HANDLE,), ctypes.c_long
    return f(int(p._handle))


class _Groupe:
    """Ailleurs que sous Windows. Le programme a son propre groupe dès son départ. avec_nous : un gardien attend à côté, relié au lanceur par un tuyau ; si le lanceur meurt, le tuyau
    se ferme, et le gardien arrête tout."""
    tient = True

    def __init__(self, pid, avec_nous):
        self.garde = None
        if avec_nous:
            try:
                self.garde = subprocess.Popen([sys.executable, '-I', '-B', os.path.abspath(__file__), str(pid)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            except OSError:
                self.tient = False

    def lacher(self):
        """Tout est arrêté : le gardien s'en va sans rien faire."""
        g, self.garde = self.garde, None
        if g:
            try:
                g.stdin.write(b'x')
                g.stdin.close()
                g.wait(5)
            except (OSError, subprocess.TimeoutExpired):
                pass


def _programmes():
    """[(numéro, parent, groupe, session)] de ce qui tourne : /proc sous Linux, « ps » ailleurs (sans la session). Vide si rien ne répond."""
    r = []
    if os.path.isdir('/proc/self'):
        for x in filter(str.isdigit, os.listdir('/proc')):
            try:
                with open('/proc/%s/stat' % x, 'rb') as f:
                    r.append((int(x), *map(int, f.read().rsplit(b')', 1)[1].split()[1:4])))
            except (OSError, IndexError, ValueError):          # fini entre-temps
                pass
        return r
    try:
        t = subprocess.run(['/bin/ps', '-A', '-o', 'pid=,ppid=,pgid='], stdin=subprocess.DEVNULL, capture_output=True, timeout=5).stdout
        return [tuple(map(int, l.split())) for l in t.splitlines()]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return r


def _groupes(pid, tous):
    """Les groupes de tout ce que ce programme a ouvert, même de ce qui s'est mis à part."""
    a_lui = {pid}
    while True:
        plus = {n for n, *liens in tous if n not in a_lui and a_lui & set(liens)}
        if not plus:
            return {pid} | {l[2] for l in tous if l[0] in a_lui}
        a_lui |= plus


def _signer(groupe, signe):
    try:
        os.killpg(groupe, signe)
        return True
    except OSError:                                            # plus personne dans ce groupe
        return False


def _arreter_tout(pid, ramasser=lambda: None):
    """Ce programme et tout ce qu'il a ouvert : d'abord poliment ; puis sans demander."""
    groupes = set()
    for signe, patience in ((15, 2), (9, 0)):
        groupes = {g for g in groupes | _groupes(pid, _programmes()) if _signer(g, signe)}      # relu à chaque fois : en s'arrêtant, il peut en ouvrir d'autres
        fin = time.monotonic() + patience
        while groupes and time.monotonic() < fin:
            time.sleep(0.05)
            ramasser()
            groupes = {g for g in groupes if _signer(g, 0)}
        if not groupes:
            break


def _lier(p, avec_nous):
    import ctypes
    from ctypes import wintypes as w

    class Limites(ctypes.Structure):                           # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [('temps', ctypes.c_int64 * 2), ('drapeaux', w.DWORD), ('memoires', ctypes.c_size_t * 2), ('actifs', w.DWORD), ('affinite', ctypes.c_size_t),
                    ('classes', w.DWORD * 2), ('octets', ctypes.c_uint64 * 6), ('plafonds', ctypes.c_size_t * 4)]
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = w.HANDLE, (w.LPVOID, w.LPCWSTR)
    k.SetInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD)
    k.AssignProcessToJobObject.argtypes = (w.HANDLE, w.HANDLE)
    k.TerminateJobObject.argtypes = (w.HANDLE, w.UINT)
    k.CloseHandle.argtypes = (w.HANDLE,)

    class Lien:
        def __init__(self):
            self.objet = k.CreateJobObjectW(None, None)
            l = Limites(drapeaux=0x2000 if avec_nous else 0)   # 0x2000 : tout s'arrête quand le dernier lien se ferme
            self.tient = bool(self.objet and k.SetInformationJobObject(self.objet, 9, ctypes.byref(l), ctypes.sizeof(l)) and k.AssignProcessToJobObject(self.objet, int(p._handle)))

        def arreter(self):
            return self.tient and bool(k.TerminateJobObject(self.objet, 1))

        def __del__(self):
            if self.objet:
                k.CloseHandle(self.objet)
                self.objet = None
    return Lien()


def arreter(p):
    """Arrête un programme lancé ici et tout ce qu'il a ouvert, même s'il est lui-même déjà fini. Ne touche pas à ses flux : un autre fil peut être en train de les lire."""
    if sys.platform == 'win32':
        if not p.lien.arreter() and p.poll() is None:
            subprocess.run([du_systeme('taskkill.exe'), '/PID', str(p.pid), '/T', '/F'], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        _arreter_tout(p.pid, p.poll)
        p.lien.lacher()
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        p.kill()


def fermer(p):
    """Fin d'une demande courte. Un programme fini de lui-même peut avoir laissé un travail à lui, sa mise à jour par exemple : on n'y touche pas."""
    COURTES.discard(p)
    if p.poll() is None:
        arreter(p)
    for flux in (p.stdin, p.stdout):
        try:
            flux.close()
        except OSError:
            pass


def couper_courtes():
    """Le lanceur s'en va. Ces demandes ont leur propre groupe, que Ctrl-C n'atteint pas, et c'est lui qui comptait leurs secondes : sans lui, l'outil de la personne resterait seul."""
    FERME.set()
    for p in list(COURTES):
        if p.poll() is None:                                   # finie d'elle-même : la règle de « fermer »
            arreter(p)


def demander(commande, dossier, duree, env=None, entree='', au_plus=SORTIE_MAX, jusqu_au_bout=False, erreurs=False):
    """(code de sortie, texte) d'une commande courte, lancée dans un dossier vide ; (None, '') si elle ne part pas ou dure trop. « entree » : ce qu'elle lit. au_plus : octets gardés de sa réponse ;
    si elle en dit beaucoup plus, elle est arrêtée. jusqu_au_bout : la fermeture du lanceur ne la coupe pas. erreurs : aussi ce qu'elle dit sur sa seconde sortie ; 'a_part' : si elle rate, la fin de ce qu'elle y dit,
    et rien d'autre : sa réponse, elle, peut porter le texte de quelqu'un."""
    try:
        p = ouvrir(commande, dossier, jusqu_au_bout=jusqu_au_bout, erreurs=erreurs, env=env)
    except (OSError, ValueError):
        return None, ''
    trop, dit = threading.Event(), []

    def ecouter():
        with p.stderr:                                         # jusqu'au bout : une sortie que personne ne vide bloque le programme
            for x in iter(lambda: p.stderr.read(4096), b''):
                dit[:] = dit[-1:] + [x]
    fil = threading.Thread(target=ecouter, daemon=True) if p.stderr else None
    if fil:
        fil.start()
    garde = threading.Timer(duree, lambda: (trop.set(), arreter(p)))
    garde.start()
    try:
        p.stdin.write(entree.encode('utf-8'))
        p.stdin.close()
        texte = p.stdout.read(au_plus)
        code = p.wait(5)
        if code and fil:
            fil.join(5)
            texte = b''.join(dit)
        return (None if trop.is_set() else code), texte.decode('utf-8', 'replace')
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None, ''
    finally:
        garde.cancel()
        fermer(p)


def entier(d):
    """Ce dossier du chemin est-il écrit en entier ? Ni vide, ni « . », ni relatif : sinon, c'est là où l'on est qu'un programme serait cherché."""
    d = d.strip('"')
    return os.path.isabs(d) and (sys.platform != 'win32' or bool(os.path.splitdrive(d)[0]))


def places(nom, chemin=None):
    """Tous les programmes de ce nom dans le chemin, pas seulement le premier : le premier peut être un raccourci mort. On cherche nous-mêmes : Windows, lui,
    regarde d'abord le dossier courant, où n'importe quel fichier téléchargé peut porter le nom d'un agent."""
    vus = []
    for d in (os.environ.get('PATH', '') if chemin is None else chemin).split(os.pathsep):
        d = d.strip('"')
        if os.path.basename(nom) != nom or not entier(d) or any(_dans(d, h) for h in HORS):
            continue
        for fin in FINS:
            c = os.path.join(d, nom + fin)
            if os.path.isfile(c) and os.access(c, os.X_OK) and os.path.normcase(c) not in map(os.path.normcase, vus):
                vus.append(c)
    return vus


def completer():
    """Un agent installé pendant que le lanceur est ouvert, ou rangé hors du chemin. Windows ne dit le nouveau chemin qu'aux programmes ouverts ensuite : on le relit là où il le garde. Puis les
    dossiers où les installeurs officiels rangent leur programme. Tout s'ajoute à la fin : ce qui était trouvé le reste. COSMOS_LOCAUX posée (un essai) : rien de plus que le chemin donné."""
    e, plus = os.environ.get, []
    if 'COSMOS_LOCAUX' in os.environ:
        return
    if sys.platform == 'win32':
        import winreg
        for racine, cle in ((winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'), (winreg.HKEY_CURRENT_USER, 'Environment')):
            try:
                with winreg.OpenKey(racine, cle) as k:
                    plus += winreg.ExpandEnvironmentStrings(str(winreg.QueryValueEx(k, 'Path')[0])).split(os.pathsep)
            except OSError:
                pass
        plus += [os.path.join(d, *x) for d, x in ((e('USERPROFILE'), ('.local', 'bin')), (e('APPDATA'), ('npm',))) if d]
    else:
        plus += [os.path.join(e('HOME') or '/', '.local', 'bin'), '/usr/local/bin', '/opt/homebrew/bin']
    pareil = lambda d: os.path.normcase(d.strip('"').rstrip('\\/'))
    la = e('PATH', '').split(os.pathsep)
    deja = set(map(pareil, la))
    for d in plus:
        if pareil(d) not in deja and os.path.isdir(d):
            deja.add(pareil(d))
            la.append(d)
    os.environ['PATH'] = os.pathsep.join(la)


def _dans(d, dossier):
    a, b = (os.path.normcase(os.path.realpath(x)) for x in (d, dossier))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def du_systeme(nom):
    """Un programme de Windows lui-même, par son adresse entière."""
    import ctypes
    t = ctypes.create_unicode_buffer(300)
    ctypes.windll.kernel32.GetSystemDirectoryW(t, 300)
    return os.path.join(t.value, nom)


def trouver(dossier):
    """[{cle, nom, chemin, version}] des agents qui répondent, et les noms de ceux qui sont là sans marcher."""
    bons, casses = [], []
    for cle, nom in CONNUS.items():
        la = places(cle)
        for c in la:
            code, texte = demander([c, '--version'], dossier, 45)
            v = re.search(r'\d+\.\d+[\w.-]*', texte)
            if code == 0 and v:
                bons.append({'cle': cle, 'nom': nom, 'chemin': c, 'version': v[0][:20]})
                break
        else:
            if la:
                casses.append(nom)
    return bons, casses


def _instant(x):
    """Un instant donné en secondes ou en ISO 8601 -> secondes, ou None."""
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return int(x)
    try:
        import datetime
        t = datetime.datetime.fromisoformat(str(x).replace('Z', '+00:00'))
        return int(t.timestamp()) if t.tzinfo else None
    except (ValueError, OverflowError):
        return None


def _fenetre(genre, pris, fin):
    pris = float(pris)
    if not 0 <= pris <= 1000:
        raise ValueError('pourcentage impossible')
    return {'genre': genre, 'pris': min(100.0, pris), 'fin': _instant(fin)}


def limites(agent, dossier, env=None, garde=None, age=0):
    """{connecte, mode, offre, fenetres: [{genre, pris (%), fin}], payant, silence}. mode : 'abonnement', 'cle' (payé à l'usage) ou 'inconnu'.
    genre : 'semaine', 'cinq_heures' ou 'modele' (une limite propre à un modèle). Un champ que l'outil ne donne pas est None, jamais deviné.

    Le pourcentage n'est demandé que si l'outil a dit qu'il marche par abonnement, et si aucune clé d'API n'est sur cet ordinateur ; sinon, silence dit pourquoi :
    'cle', 'inconnu', 'compte' (cette lecture a consommé : on ne la fait plus) ou 'muet'. garde : le fichier où la dernière lecture est gardée ; age : les secondes
    pendant lesquelles elle sert encore."""
    donne, siennes = os.environ if env is None else env, CLES[agent['cle']]
    r = {'connecte': None, 'mode': 'inconnu', 'offre': None, 'fenetres': [], 'payant': None, 'silence': None, 'cle_presente': any(os.environ.get(x) for x in siennes)}

    def libre():
        """Une fois le compte connu : a-t-on le droit de demander le pourcentage ?"""
        if any(donne.get(x) for x in siennes):                 # donnée à l'outil, elle passe avant l'abonnement
            r['mode'] = 'cle'
        elif any(DETOUR.fullmatch(k.upper()) and v.strip().lower() not in ('', '0', 'false') for k, v in donne.items()):      # un autre service répond à la place : qui paie, on ne sait pas
            r['mode'] = 'inconnu'
        r['silence'] = 'cle' if r['mode'] == 'cle' or r['cle_presente'] else 'inconnu' if r['mode'] != 'abonnement' else None
        return r['connecte'] is True and not r['silence']
    try:
        (_claude if agent['cle'] == 'claude' else _codex)(agent, dossier, r, env, libre, garde, age)
    except (ValueError, TypeError, AttributeError, KeyError, OSError):     # l'outil a changé de forme : on ne sait pas, on le dit
        r.update(fenetres=[], payant=None, silence=r['silence'] or 'muet')
    return r


def _claude(agent, dossier, r, env, libre, garde, age):
    _, texte = demander([agent['chemin'], 'auth', 'status', '--json'], dossier, 20, env)
    try:
        o = json.loads(texte)
        facon = str(o.get('authMethod'))
        r['connecte'] = bool(o['loggedIn'])
        r['mode'] = 'inconnu' if o.get('apiProvider', 'firstParty') != 'firstParty' else 'abonnement' if facon == 'claude.ai' else 'cle' if re.search('api_?key|console', facon, re.I) else 'inconnu'
        nom = '%s %s' % (o.get('subscriptionType') or '', o.get('planTier') or '')
        r['offre'] = 'ultra' if re.search('ultra|20x', nom) else 'max' if 'max' in nom else 'pro' if 'pro' in nom else None
    except (ValueError, AttributeError, KeyError, TypeError):
        pass
    if libre():
        u = _usage(agent, dossier, env, garde, age, r['offre'])
        r.update(fenetres=u['fenetres'], payant=u['payant'], silence=u['silence'])


def _usage(agent, dossier, env, garde, age, offre):
    """« /usage » est une commande de l'outil lui-même : elle ne va pas au modèle. Mais elle passe par la porte des questions : un outil qui ne la connaîtrait pas pourrait
    l'envoyer comme une question. Donc : aucun outil, un centime au plus, vingt-cinq secondes, coupé au premier signe, et le compte relu après. S'il n'est pas à zéro, on ne recommence plus."""
    qui, g = [agent['version'], offre], {}
    try:
        with open(garde, encoding='utf-8') as f:
            g = json.load(f)
        assert g['arret'] is None or isinstance(g['arret'], str)
        if g['arret'] == agent['version']:
            return {'fenetres': [], 'payant': None, 'silence': 'compte'}
        if g['qui'] == qui and 0 <= time.time() - g['a'] < (age if g['fenetres'] else max(age, 600)):       # une lecture ratée ne se retente pas tout de suite non plus
            return {'fenetres': [_fenetre(x['genre'], x['pris'], x['fin']) for x in g['fenetres']], 'payant': g['payant'] if isinstance(g['payant'], bool) else None, 'silence': None if g['fenetres'] else 'muet'}
    except (OSError, ValueError, TypeError, KeyError, AssertionError, RecursionError):
        pass
    lu, compte = {'fenetres': [], 'payant': None, 'silence': 'muet'}, None
    p = ouvrir([agent['chemin'], '-p', '/usage', '--output-format', 'stream-json', '--verbose', '--no-session-persistence', '--strict-mcp-config', '--safe-mode', '--tools', '', '--max-budget-usd', '0.01'], dossier, env=env)
    fin = threading.Timer(LECTURE, arreter, [p])
    fin.start()
    try:
        p.stdin.close()
        for ligne in iter(lambda: p.stdout.readline(SORTIE_MAX), b''):
            o = json.loads(ligne) if ligne.startswith(b'{') else {}
            connues = o.get('slash_commands')
            if isinstance(connues, list) and 'usage' not in connues or o.get('apiKeySource') not in (None, 'none'):
                break                                          # il ne connaît pas cette commande, ou il paie avec une clé : coupé avant toute réponse
            if 'usage_report' in o:
                u = o['usage_report'].get('rate_limits') or {}
                lu['fenetres'] = [_fenetre({'session': 'cinq_heures', 'weekly_all': 'semaine'}.get(l['kind'], 'modele'), l['percent'], l.get('resets_at')) for l in u.get('limits') or []]
                oui = (u.get('extra_usage') or {}).get('is_enabled')
                lu['payant'] = oui if isinstance(oui, bool) else None
            if o.get('type') == 'assistant' and _consomme(o['message'].get('usage')):
                compte = True
                break
            if o.get('type') == 'result':
                compte = bool(o['total_cost_usd']) or _consomme(o['usage']) or any(map(_consomme, o['modelUsage'].values()))
                break
    except (ValueError, TypeError, AttributeError, KeyError, OSError):
        pass
    finally:
        fin.cancel()
        fermer(p)
    lu = dict(lu, silence=None) if lu['fenetres'] and compte is False else {'fenetres': [], 'payant': None, 'silence': 'compte' if compte else 'muet'}       # sans compte final, on ne sait pas : on ne s'en sert pas
    if garde:
        with open(garde + '.neuf', 'w', encoding='utf-8') as f:
            json.dump({'qui': qui, 'a': int(time.time()), 'arret': agent['version'] if compte else None, 'fenetres': lu['fenetres'], 'payant': lu['payant']}, f)
        os.replace(garde + '.neuf', garde)
    return lu


def _consomme(u):
    """Un compte de jetons où quelque chose n'est pas à zéro, quel que soit le nom que l'outil lui donne."""
    return any(isinstance(n, (int, float)) and n > 0 and re.match('(?!max).*(tokens|cost)', k, re.I) for k, n in u.items()) if isinstance(u, dict) else False


def _codex(agent, dossier, r, env, libre, garde, age):
    """Par le serveur de l'outil : des demandes de lecture, sans modèle au bout."""
    p = ouvrir([agent['chemin'], 'app-server'], dossier, env=env)
    fin = threading.Timer(40, arreter, [p])
    fin.start()

    def dire(**m):
        p.stdin.write((json.dumps(m) + '\n').encode())
        p.stdin.flush()

    def reponse(numero):
        for ligne in iter(lambda: p.stdout.readline(SORTIE_MAX), b''):
            o = json.loads(ligne) if ligne.strip().startswith(b'{') else {}
            if o.get('id') == numero and 'method' not in o:
                return o
        return {}
    try:
        dire(id=1, method='initialize', params={'clientInfo': {'name': 'lanceur', 'title': 'lanceur', 'version': '1'}})
        dire(method='initialized')
        dire(id=2, method='account/read', params={})
        o = reponse(2).get('result')
        if isinstance(o, dict) and 'account' in o:
            c = o['account']
            if c is None:                                      # personne n'est connecté ; ou bien l'outil parle à un autre service, qui n'en demande pas
                r['connecte'] = False if o.get('requiresOpenaiAuth') else None
            else:
                r.update(connecte=True, mode={'chatgpt': 'abonnement', 'apiKey': 'cle', 'amazonBedrock': 'cle', 'gcp': 'cle'}.get(c.get('type'), 'inconnu'), offre=str(c['planType'])[:20] if c.get('planType') else None)
        if not libre():
            return
        dire(id=3, method='account/rateLimits/read')
        l = (reponse(3).get('result') or {}).get('rateLimits') or {}
        r['silence'] = None if l else 'muet'
        for x in (l.get('primary'), l.get('secondary')):
            if x:
                r['fenetres'].append(_fenetre({300: 'cinq_heures', 10080: 'semaine'}.get(x.get('windowDurationMins'), 'modele'), x['usedPercent'], x.get('resetsAt')))
        c = l.get('credits')
        oui = c.get('hasCredits') if isinstance(c, dict) else None
        r['payant'] = True if re.search('usage_based|consumption', r['offre'] or '') else oui if isinstance(oui, bool) else None
    finally:
        fin.cancel()
        fermer(p)


def github(dossier):
    """{phase: 'absent' | 'pas_relie' | 'relie', compte}. Le jeton n'est jamais demandé."""
    la = places('gh')
    if not la:
        return {'phase': 'absent', 'compte': None}
    code, texte = demander([la[0], 'auth', 'status', '--hostname', 'github.com', '--active', '--json', 'hosts', '--jq', '.hosts["github.com"][] | [.state, .login] | @tsv'], dossier, 20)
    m = re.search(r'^success\t([A-Za-z0-9-]{1,39})\s*$', texte, re.M)
    if code == 0 and m:
        return {'phase': 'relie', 'compte': m[1]}
    code, _ = demander([la[0], 'auth', 'status', '--hostname', 'github.com'], dossier, 20)     # version de gh sans --json : relié ou non, sans le nom
    return {'phase': 'relie' if code == 0 else 'pas_relie', 'compte': None}


def montrer():
    """« python agents.py », à la main : ce que le lanceur verrait ici, sans les chemins ni le compte."""
    sys.stdout.reconfigure(encoding='utf-8')
    oublier_la_session()
    t = time.time()
    bons, casses = trouver(os.getcwd())
    for a in bons:
        print(a['nom'], a['version'], limites(a, os.getcwd()), '%.1f s' % (time.time() - t))
    print('cassés :', casses, '· GitHub :', github(os.getcwd())['phase'], '%.1f s' % (time.time() - t))


def garder(pid):
    """Le gardien (_Groupe), « agents.py NUMÉRO » : le lanceur lui écrit quand tout est arrêté ; s'il meurt avant, il ne vient rien. Il attend, et ne fait rien d'autre : ce qu'il ferait avant
    retarderait l'arrêt, et ce qu'il ouvrirait n'aurait ni l'environnement ni le dossier que la personne a choisis."""
    if not sys.stdin.buffer.read(1):
        _arreter_tout(pid)


if __name__ == '__main__':                                     # l'un ou l'autre, jamais les deux
    if len(sys.argv) > 1:
        garder(int(sys.argv[1]))
    else:
        montrer()

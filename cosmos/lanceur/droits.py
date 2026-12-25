# -*- coding: utf-8 -*-
"""Ce qu'un agent a le droit de faire ici : un seul juge, pour tous les agents.

Une commande n'est permise que si elle se lit en entier, mot par mot, d'une seule façon, quel que soit l'interprète qui la lancera. Dans le doute, c'est non : l'agent
la redemande autrement, et rien n'est perdu.

  juger(commande, metier, bac, wiki)     '' si c'est non ; sinon la commande à lancer, refaite par nous : l'outil et chaque fichier par leur adresse entière
  chez_lui(chemin, bac, wiki)            ce fichier est-il dans le dossier de l'agent, liens suivis ?
  lisible(chemin, bac, wiki)             peut-il le lire ? le wiki, l'atelier, le code de nos outils et son dossier ; rien d'autre
  a_la_personne(wiki, vise, bac)         les questions de brouillon/ qui ne sont ni celle de sa tâche, ni les siennes : à donner aux deux d'avant (« fermees »)
  adresse(texte, vues)                   une adresse qu'il peut ouvrir ? vues : ce que chaque site a déjà reçu de lui pendant cette tâche
  sites(wiki)                            le tour de chaque site et les refus, communs à tous les agents et à nouveaute.py : quand il peut l'ouvrir (Sites)

Claude lance la commande refaite. Codex ne sait pas en changer : il lance la sienne, si elle est permise et si elle tourne dans wiki/ (conduite.py).
bac : le dossier de l'agent dans wiki/, « essaim-…/métier-… ». Tout fichier joint à une page devient public : l'agent ne joint et n'écrit que ce qui est dans son dossier.
"""
import importlib.util
import os
import re
import shlex
import threading
import time
import urllib.parse

import agents

# Une sous-commande ou une option absente de ces tables est refusée : une version suivante des outils n'ouvre rien sans que quelqu'un l'ait décidé ici (un essai le rappelle).
# Ce que désigne chaque mot, et pourquoi il est sans danger :
TEXTE = 'texte'                                                # l'outil le cherche en ligne ou l'écrit dans une page : il n'en fait ni un fichier, ni un programme
NOMBRE, NOM, LISTE = r'\d{1,9}', r'[\w-]{1,80}', r'[\w ,.-]{1,400}'      # une quantité ; un identifiant, un métier, un nom d'agent ou de fonction ; des noms : aucun ne peut être un chemin
SIEN, DOSSIER = 'fichier à lui', 'dossier à lui'               # lu, joint ou écrit : dans le dossier de l'agent, et nulle part ailleurs
FICHE, ADRESSE = 'fiche .json à lui', 'adresse'               # nouveaute.py range ses autres fichiers sous ce nom, sans ses cinq derniers signes
PREUVE, CALCUL = 'preuve déposée', 'programme ou tentative'    # une preuve jointe à une page, jamais un fichier à lui ; un programme Rust à lui, ou une tentative du wiki, qui tourne dans le bac à sable
SIGNES = '[0-9a-f]{10}(?:[0-9a-f]{22})?'                      # la fin d'un identifiant du wiki : dix signes, ou trente-deux pour les nouveaux
SUJET, MOI = 'question ou lot', 'son nom'                      # jamais une question que la personne garde pour elle ; le nom de son dossier : sous un autre, il parlerait pour deux
_modele = {'--modele': None}                                   # None : une option seule, sans valeur
WIKI = {
    'prendre': ([NOM], {'--agent': MOI, '--vise': SUJET, '--minutes': NOMBRE}), 'rendre': ([NOM], {}), 'taches': ([NOM], {}), 'verifier': ([], {'--strict': None}),
    'lire': ([NOM], {'--rang': NOMBRE}), 'trouver': ([TEXTE], {'--combien': NOMBRE}), 'compter': ([TEXTE], {}),
    'nouvelle': ([SIEN], dict(_modele, **{'--lot': NOM, '--rang': NOMBRE, '--resserre': SUJET, '--autre': SUJET})), 'controle': ([SIEN], dict(_modele, **{'--preuve': SIEN})),
    'relecture': ([SIEN], _modele), 'plan': ([SIEN], _modele), 'rejeu': ([SIEN], _modele), 'dementi': ([SIEN], _modele), 'tentative': ([SIEN], dict(_modele, **{'--code': SIEN})),
    'lancer': ([CALCUL, NOM], {'--donnees': SIEN, '--pas': NOMBRE, '--megas': NOMBRE})}
NOUVEAUTE = {
    'controler': ([FICHE], {'--seulement': LISTE, '--sources': LISTE, '--jusqua': NOMBRE, '--depuis': NOMBRE, '--sans-relance': None, '--dossiers': DOSSIER}),
    'lire': ([FICHE], {'--n': NOMBRE, '--partie': NOMBRE, '--tout': None, '--voir': LISTE, '--relance': NOMBRE}), 'relancer': ([FICHE], {'--mots': TEXTE, '--phrase': TEXTE}),
    'ajouter': ([FICHE], {'--requete': TEXTE, '--adresse': ADRESSE, '--titre': TEXTE, '--passage': TEXTE, '--annee': NOMBRE}), 'retirer': ([FICHE, NOM], {}),
    'web': ([FICHE], {'--requete': TEXTE, '--vus': NOMBRE, '--moteur': TEXTE, '--famille': TEXTE}), 'juger': ([FICHE], {}), 'conclure': ([FICHE], {}), 'second': ([FICHE], {}), 'refaire': ([FICHE], {}),
    'champs': ([FICHE], {'--sortie': FICHE}), 'court': ([FICHE], {'--sortie': FICHE}), 'relire': ([PREUVE], {'--dossiers': DOSSIER}),
    'site': ([ADRESSE], {}), 'fermer': ([ADRESSE], {'--raison': TEXTE, '--dossier': FICHE}), 'etat': ([], {}), 'bases': ([], {}), 'modele': ([], {})}
# N'y sont pas : « essaim », qui lance d'autres programmes ; « envoyer » et « recevoir », c'est à la personne ;
# « fermer » (nouveaute.py) est permis : l'outil refuse lui-même une base qu'il interroge ; au-delà de quelques sites, il ne ferme plus que 24 heures. Aucune commande ne pose de variable d'environnement : COSMOS_BRUT ou COSMOS_NOUVEAUTE
# déplaceraient le dossier où l'outil a le droit d'écrire.
DEPOSE = {'controle': ('controle', 'nouvelle'), 'relecture': ('relecture', 'nouvelle', 'controle'), 'resserrement': ('nouvelle', 'controle'), 'plan': ('plan',), 'tentative': ('tentative', 'lancer'),
          'rejeu': ('rejeu', 'lancer'), 'dementi': ('dementi',)}      # ce que chaque métier peut écrire dans le wiki, ou calculer : ce que dit sa consigne, rien de plus
# « relire » ouvre toutes les adresses d'une preuve, et le compte de adresse() ne les voit pas : écrite par l'agent, une preuve ferait sortir ce qu'il veut. Seul le métier qui en a besoin s'en
# sert, sur une preuve déjà déposée, et ce métier n'en dépose pas.


def outils(metier):
    """{(outil, sous-commande): ce qu'elle prend} pour ce métier."""
    a_part = {c for l in DEPOSE.values() for c in l}
    return {**{('outils/wiki.py', c): x for c, x in WIKI.items() if c not in a_part or c in DEPOSE[metier]},
            **{('../cosmos/nouveaute.py', c): x for c, x in NOUVEAUTE.items() if (metier == 'rejeu' if c == 'relire' else metier not in ('tentative', 'plan') or c in ('site', 'fermer'))}}


# ================================================================ lire une commande
# Un mot nu ne porte que des signes sans pouvoir. Entre apostrophes ou guillemets, rien qui puisse les fermer : PowerShell les ferme aussi avec les signes courbes. La virgule et
# l'arobase, nues, y changent les mots ; la barre inverse, sous bash, change le signe d'après : elle n'est admise que sous PowerShell, jamais en fin de mot.
# Et il coupe « -x.y » en deux : une option nue ne porte que des lettres et des tirets.
_BASH = re.compile(r"""(?!--%|-[\w-]*[^\w -])(?:([\w./:=+%*-]+)|"([^"$`\\\u201c-\u201f]+)"|'([^'"\\\u2018-\u201b]+)')(?= |$)""")
_POWERSHELL = re.compile(r"""(?!--%|-[\w-]*[^\w -])(?:([\w./:=+%*-][\w./:=+%*\\-]*)|"([^"$`\u201c-\u201f]+)"|'([^'"\u2018-\u201b]+)')(?= |$)""")
_CACHES = re.compile(r'[\x00-\x1f\x7f-\x9f\u2028\u2029\ufeff]')


def mots(texte, powershell=False):
    """[(mot, nu ?)] d'une commande simple, et le fichier où va sa sortie, ou None ; (None, None) si un signe pourrait être lu autrement que nous."""
    if _CACHES.search(texte):
        return None, None
    corps, fleche, sortie = texte.strip(' ').partition(' > ')
    r = []
    for t in (corps, sortie):
        r.append([])
        t = t.strip(' ')
        while t:
            m = (_POWERSHELL if powershell else _BASH).match(t)
            if not m or m[0].strip('"\'').endswith('\\'):
                return None, None
            r[-1].append((next(x for x in m.groups() if x), bool(m[1])))
            t = t[m.end():].lstrip(' ')
    if not r[0] or fleche and len(r[1]) != 1:
        return None, None
    return r[0], r[1][0][0] if fleche else None


def _deciter(t):
    """Les mots d'une ligne citée à la façon de bash, celle dont Codex se sert pour montrer un programme et ses arguments ; None si elle n'est pas citée jusqu'au bout."""
    r, mot, i = [], None, 0
    while i < len(t):
        c = t[i]
        if c == ' ':
            r += [mot] if mot is not None else []
            mot = None
        elif c == "'":
            j = t.find("'", i + 1)
            if j < 0:
                return None
            mot, i = (mot or '') + t[i + 1:j], j
        elif c == '"':
            mot, i = mot or '', i + 1
            while i < len(t) and t[i] != '"':
                if t[i] == '\\' and t[i + 1:i + 2] in ('$', '`', '"', '\\'):
                    i += 1
                elif t[i] in '$`':
                    return None
                mot, i = mot + t[i], i + 1
            if i >= len(t):
                return None
        elif re.match(r'[\w@%+=:,./-]', c, re.ASCII):
            mot = (mot or '') + c
        else:                                                  # « ; », « | », « & », une barre inverse… : ce n'est pas un seul programme
            return None
        i += 1
    return r + ([mot] if mot is not None else [])


def deballer(commande, wiki):
    """(ce que l'interprète lira, est-ce PowerShell ?). « powershell.exe -Command '…' » ou « bash -lc '…' » : l'enveloppe est décitée pour de bon, et rien ne la précède ni ne la suit.
    L'interprète est nommé par son seul nom, ou par une adresse hors du dépôt : l'agent n'en apporte pas un à lui. (None, False) : on ne sait pas la lire."""
    m = _deciter(commande.strip(' '))
    if m and re.search(r'(?:^|[\\/])(?:pwsh|powershell|bash|zsh|sh|cmd)(?:\.exe)?$', m[0], re.I):
        nom = re.split(r'[\\/]', m[0])[-1].lower().removesuffix('.exe')
        depot = os.path.dirname(wiki)                          # /proc/self/cwd : le dossier de celui qui le lit, donc le nôtre si c'est nous qui regardons ; un lien, lui, se suit
        if re.search(r'[\\/]', m[0]) and not (re.match(r'/(?!/|(?:\./+)*(?:proc|dev)/)|[A-Za-z]:[\\/]', m[0]) and '..' not in m[0] and not _dans(m[0], depot) and not _loge(m[0], depot)):
            return None, False
        if nom in ('pwsh', 'powershell') and len(m) > 2 and m[-2].lower() == '-command' and all(x.lower() in ('-noprofile', '-nologo', '-noninteractive') for x in m[1:-2]):
            return m[-1], True
        return (m[2], False) if nom in ('bash', 'zsh', 'sh') and len(m) == 3 and m[1] in ('-lc', '-c') else (None, False)
    return commande, False


# ================================================================ les fichiers
def _dans(chemin, dossier):
    a, b = (os.path.normcase(os.path.abspath(x)) for x in (chemin, dossier))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def _loge(chemin, dossier):
    """Ce programme est-il dans ce dossier, d'après le disque et non d'après son nom ? Un même dossier en a parfois plusieurs : majuscules et minuscules (macOS, /mnt/c), « /System/Volumes/Data »
    devant, « /mnt/wslg/distro » devant."""
    p, haut = None, os.path.realpath(chemin)
    while haut != p:
        p, haut = haut, os.path.dirname(haut)
        try:
            if os.path.samefile(p, dossier):
                return True
        except OSError:
            pass                                               # pas encore là, ou fermé : ses parents répondent
    return False


def fichier(nom, dossiers, wiki):
    """L'adresse entière de ce fichier s'il est dans un de ces dossiers, sinon None. Le texte d'abord : une adresse qui mène à une autre machine n'est même pas interrogée ; puis le
    disque, liens suivis. Refusé aussi : ce que Windows lit autrement que ce qui est écrit (« x:y », « x. », « ~1 », jokers)."""
    t = nom.replace('\\', '/') if os.name == 'nt' else nom
    depot = os.path.dirname(os.path.abspath(wiki)).replace(os.sep, '/')
    lettre = re.match('[A-Za-z]:/(?!/)', t) if os.name == 'nt' else None
    suite = t[len(depot):] if os.path.normcase(t).startswith(os.path.normcase(depot + '/')) else t[2:] if lettre else t      # le dossier où Cosmos est rangé porte le nom que la personne veut
    if not t or suite.startswith('//') or re.search(r'[\\:*?"<>|~]', suite) or _CACHES.search(suite) or any(x.strip('.') and x[-1] in '. ' or len(x) > 2 and not x.strip('. ') for x in suite.split('/')):
        return None
    p = os.path.abspath(os.path.join(wiki, t))
    return p if any(_dans(p, d) and _dans(os.path.realpath(p), os.path.realpath(d)) for d in dossiers) else None


# Ce qu'un agent lit, par n'importe quel outil : une liste de ce qui est permis, pas de ce qui est fermé. wiki/brouillon/ est à la personne, sauf la question qu'on lui confie ; les autres « essaim-… », la racine du dépôt,
# brut/ et un dossier inconnu posé dans wiki/ sont fermés aussi. Les pages déposées ici et pas encore envoyées sont lisibles : elles sont faites pour partir, et l'agent qui les contrôle en a besoin.
LIEUX = ('wiki/consignes', 'wiki/lots', 'wiki/outils', 'wiki/problematiques', 'wiki/suivi', 'atelier', 'cosmos/noyau')
PAGES = re.compile(r'wiki/(?:(?:README|CHERCHER|RESOUDRE|ESSAIM|CARTE|FORMAT|INDEX)\.md|index\.json)|cosmos/[A-Za-z_]+\.(?:py|md)')


class a_la_personne:
    """Une question neuve attend son premier contrôle dans brouillon/sujets/. L'agent lit celle qu'on lui confie, et celles qu'il y a mises : wiki.py les note à côté de son dossier,
    là où il n'écrit pas (« .sujets »). Toutes les autres sont à la personne, même écrites pendant qu'il travaille : la liste est donc relue à chaque demande."""

    def __init__(self, wiki, vise, bac):
        self.confiee, self.siennes = vise, os.path.join(wiki, bac) + '.sujets'

    def __contains__(self, nom):
        try:
            with open(self.siennes, encoding='utf-8') as f:
                siennes = f.read().split()
        except (OSError, ValueError):
            siennes = []
        return nom not in [x + '.md' for x in (self.confiee, *siennes)]


def gardee(ident, wiki, fermees):
    """Une question que la personne garde pour elle : nos propres outils la rendraient aussi, dès qu'on la leur nomme."""
    return os.path.lexists(os.path.join(wiki, 'brouillon', 'sujets', ident + '.md')) and (fermees is None or ident + '.md' in fermees)


def lisible(nom, bac, wiki, noms=False, fermees=None):
    """L'adresse entière de ce fichier ou de ce dossier si l'agent peut le lire, sinon None. noms : il ne demande que les noms de ce qui est là. fermees : voir a_la_personne ; None, toutes le sont."""
    depot = os.path.dirname(os.path.abspath(wiki))
    p = fichier(nom, [os.path.join(wiki, bac), *(os.path.join(depot, *x.split('/')) for x in LIEUX)], wiki)
    if p:
        return p
    p = fichier(nom, [depot], wiki)
    court = p and os.path.relpath(p, depot).replace(os.sep, '/')
    droit = p and os.path.normcase(os.path.realpath(p)) == os.path.normcase(os.path.join(os.path.realpath(depot), os.path.normpath(court)))      # pas un lien
    question = droit and fermees is not None and re.fullmatch(r'wiki/brouillon/sujets/(prob-%s\.md)' % SIGNES, court)
    return p if droit and (PAGES.fullmatch(court) or noms and court == 'wiki' or question and question[1] not in fermees) else None


SITES, PAR_SITE = 30, 500                                      # pendant une tâche : sites différents ; signes qu'un même site reçoit en tout, son propre nom non compté
_FIN_DOUBLE = re.compile(r'(?:ac|co|com|edu|go|gob|gouv|gov|gv|mil|ne|net|nom|or|org|res|sch)\.[a-z]{2}')


def site(hote):
    """« a.b.exemple.co.uk » → « exemple.co.uk » : ce qu'une seule personne peut tenir. Une fin de cette sorte qui manquerait ici compterait plusieurs sites pour un : plus strict, jamais moins."""
    l = hote.lower().strip('.').split('.')
    return '.'.join(l[-3 if _FIN_DOUBLE.fullmatch('.'.join(l[-2:])) else -2:])


# Le nom d'un site du web : ni un numéro, ni un nom de cet ordinateur ou du réseau de la maison. Le lanceur, un modèle local, une box y répondent.
_DU_WEB = re.compile(r'(?:[\w-]+\.)+(?!(?:local|localhost|localdomain|internal|intranet|private|lan|home|corp|arpa)\.?\Z)[a-z][a-z0-9-]*\.?')


def adresse(t, vues=None):
    """Une adresse qu'il peut ouvrir, ou le nom d'un site. Un texte glissé dedans partirait chez un inconnu sans que personne le voie : par ce qui suit « ? », par le chemin, par le nom de
    l'hôte, ou par morceaux. Tout est donc compté, site par site (vues). La même adresse redemandée ne compte qu'une fois. Ce n'est que la seconde barrière, et elle ne fait que
    borner : la première est qu'il ne lit rien de privé."""
    try:
        u = urllib.parse.urlsplit('https://' + t if re.fullmatch(r'[\w-]+(?:\.[\w-]+)+', t) else t)
        if u.scheme not in ('http', 'https') or len(t) > 400 or len(u.query + u.fragment) > 150:
            return None
        if re.search(r'[\s\\]', t) or '@' in u.netloc or not _DU_WEB.fullmatch(u.hostname or ''):      # « \ » et « @ » : un navigateur y lirait un autre site que nous
            return None
    except ValueError:
        return None
    if vues is not None:
        s = site(u.hostname)
        recues = vues.get(s, set()) | {t}
        if sum(len(x.split('://')[-1]) - len(s) for x in recues) > PAR_SITE or s not in vues and len(vues) >= SITES:
            return None
        vues[s] = recues
    return t


class Sites:
    """Les pages que les agents ouvrent eux-mêmes. Un site n'est lu que par un seul à la fois, et un refus vaut pour tous, que la demande parte d'un agent ou de nouveaute.py. C'est cet outil qui
    le tient, par sa seule porte vers le réseau (Reseau._demander) : le tour du site, un verrou du système ; la liste des sites fermés, relue juste avant de partir ; une seconde au moins après la
    demande d'avant. Rien ne part d'ici : là où l'outil ouvrirait une connexion, on dit oui à l'agent, et le tour est gardé jusqu'à ce qu'il ait lu.
    refus : les sites qui ont refusé un agent de ce lanceur. L'agent met des secondes à le déclarer, et l'outil à l'écrire : les autres le savent avant. Ce que le lanceur a vu lui-même
    s'écrit aussi dans la liste (ecrire) : nouveaute.py et le lanceur suivant le savent."""

    def __init__(self, outil):
        self.outil, self.verrou, self.N, self.refus = outil, threading.Lock(), None, {}

    def _charger(self):
        with self.verrou:
            if not self.N:
                s = importlib.util.spec_from_file_location('cosmos_tour_des_sites', self.outil)
                m = importlib.util.module_from_spec(s)
                s.loader.exec_module(m)
                for d in (m.TOURS, os.path.join(m.SORTIE, 'tours')):
                    os.makedirs(d, exist_ok=True)              # d'avance : créé pendant qu'un autre fil le regarde, Windows lui donne un instant deux noms, et l'outil attend alors son propre verrou
                self.N = m
            return self.N

    def refuse(self, adresse, vu=True):
        """Ce site a refusé un agent : aucun autre n'y va, dès cet instant. vu : faux si ce n'est que la parole d'un agent (« fermer ») ; elle ne ferme pas ce que l'outil refuse lui-même de fermer
        sur sa parole, une base ou une fin d'adresse commune à beaucoup de sites."""
        try:
            N = self._charger()
            hote = urllib.parse.urlsplit(adresse if '://' in adresse else 'https://' + adresse).netloc.lower()
            if vu or not (any(N.couvre(N.site(hote), b) for b in N.bases_interrogees()) or N.fin_commune(N.site(hote))):
                self.refus[N.tour_de(hote)] = time.time()
        except Exception:                                      # l'outil ne se charge pas : lire() ne laisse alors ouvrir aucune page
            pass

    def ecrire(self, adresse, code):
        """Un refus vu dans le résultat d'une lecture, écrit dans la liste commune par l'outil lui-même, comme s'il l'avait reçu : sans terme pour un 401 ou un 403, 24 heures pour un 429. Écrit, c'est la
        liste qui fait foi : le site rouvre quand elle le dit. Pas écrit : il reste refusé ici. Le site d'une base n'est pas écrit : une page lue là fermerait la base à l'outil, qui voit ses refus seul."""
        try:
            N = self._charger()
            u = urllib.parse.urlsplit(adresse if '://' in adresse else 'https://' + adresse)
            hote = u.netloc.lower()
            if N.site_de_base(hote):
                return
            r = N.Reseau()
            r.venue, r.demandee = 'une page ouverte par un agent', u._replace(query='', fragment='').geturl()[:200]
            r.fermer(hote, 'trop sollicitée (code 429)' if code == 429 else 'code %d' % code, N.FERME_429 if code == 429 else None)
            if r._fermeture(N.fermes(N.SORTIE), hote):
                self.refus.pop(N.tour_de(hote), None)
        except Exception:                                      # liste tenue, abîmée ou en lecture seule : le refus reste en mémoire
            pass

    def _a_refuse(self, N, hote):
        """Sauf si la personne l'a rouvert depuis (le bouton du lanceur)."""
        s = N.tour_de(hote)
        return s in self.refus and not any(N.tour_de(x['site']) == s and N.instant(x['rouvert_le']) >= self.refus[s] for x in N.rouverts().values())

    def lire(self, adresse, partir, arrete, dormir):
        """Attend le tour de ce site, puis appelle partir(), qui ne revient qu'une fois la page lue. → None, ou la phrase qui dit pourquoi elle ne s'ouvre pas : le site est fermé, il demande d'attendre
        plus d'une minute, son tour n'est pas venu en dix (TOUR_MAX), ou un fichier commun ne se lit pas. arrete() : l'agent est arrêté, rien ne part plus ;
        dormir(secondes) : l'arrêt le réveille."""
        try:
            N = self._charger()
            u = urllib.parse.urlsplit(adresse if '://' in adresse else 'https://' + adresse)
            N.adresse_sure(u)
            hote, entiere = u.netloc.lower(), urllib.parse.urlunsplit(u)

            def avant():
                if arrete():
                    raise N.Refus('pas demandé : arrêté')
                if self._a_refuse(N, hote):
                    raise N.Refus('pas demandé : ce site vient de refuser un agent')
            r = N.Reseau(ouvrir=lambda *_: partir() or (200, b'', {}), attendre=dormir)
            avant()
            r._ferme(N.canal(entiere))                         # déjà fermé : pas la peine d'attendre son tour pour l'apprendre
            r._demander(entiere, {}, N.canal(entiere), avant)
        except Exception as e:                                 # dans le doute, c'est non : jamais « on passe quand même »
            return str(e) if type(e).__name__ == 'Refus' else 'pas demandé : %s' % type(e).__name__


_SITES = {}


def sites(wiki):
    """Le même pour tous les agents de ce lanceur. None : ce dépôt n'a pas l'outil, donc ni liste ni tour."""
    f = os.path.join(os.path.dirname(os.path.realpath(wiki)), 'cosmos', 'nouveaute.py')
    return _SITES.setdefault(os.path.normcase(f), Sites(f)) if os.path.exists(f) else None


def declare_ferme(commande):
    """L'adresse que ferme cette commande, déjà refaite par juger(), ou None."""
    try:
        m = shlex.split(commande)
    except ValueError:
        return None
    if len(m) < 4 or not m[1].endswith('/cosmos/nouveaute.py') or m[2] != 'fermer':
        return None
    return next((x for avant, x in zip(m[2:], m[3:]) if avant not in NOUVEAUTE['fermer'][1] and not x.startswith('-')), None)


def chez_lui(nom, bac, wiki, lui_meme=False):
    ici = os.path.abspath(os.path.join(wiki, bac))
    p = fichier(nom, [ici], wiki)
    return p if p and (lui_meme or os.path.normcase(p) != os.path.normcase(ici)) else None


# ================================================================ juger
_LISTER = {'ls', 'dir', 'gci', 'get-childitem'}
_LIRE = _LISTER | {'cat', 'gc', 'type', 'get-content', 'head', 'tail'}
_FOUILLER = {'rg', 'sls', 'select-string'}
_LONGUES = {'-path', '-literalpath', '-raw', '-encoding', '-totalcount', '-head', '-tail', '-first', '-last', '-skip', '-name', '-recurse', '-file', '-directory', '-pattern', '-simplematch', '-context'}
_COURTES = {'-n', '-i', '-l', '-F', '-S', '-w', '-c', '-A', '-B', '-C', '-m'}
_COMMANDES = {'gc', 'get-content', 'gci', 'get-childitem', 'sls', 'select-string'}      # elles n'existent que sous PowerShell
_COUPE = re.compile(r' *\| *select-object(?: +-(?:first|skip|last) +[0-9]+)+\Z', re.I)


def _connues(outil, powershell):
    """Les options longues sont celles de PowerShell. « rg » lirait « -encoding x » comme « -e ncoding », puis x comme un dossier à fouiller ; et il reste lui-même sous PowerShell.
    Une courte y est l'abrégé d'une autre : « ls -S » y descend dans tous les dossiers, « gc -c » y demande un mot de passe. Seule « -l » reste, pour « ls -l » : elle y annonce un lieu."""
    if outil == 'rg':
        return _COURTES | {'--files'}
    if powershell and outil not in ('head', 'tail') or outil in _COMMANDES:
        return _LONGUES | {'-l'}
    return _COURTES - {'-S'}


def _valeur(option, outil):
    """Ce qui suit cette option et n'est pas un fichier."""
    if option == '-pattern':
        return r'(?s).+'
    if option == '-encoding':
        return r'[\w-]+'
    nombres = {'-A', '-B', '-C', '-m', '-context'} if outil in _FOUILLER else {'-totalcount', '-head', '-tail', '-first', '-last', '-skip'} | ({'-n', '-c'} if outil in ('head', 'tail') else set())
    return '[0-9]{1,7}' if option in nombres else None


def _lieu(m, bac, wiki, noms, fermees):
    """Une étoile, dans le dernier nom seulement : c'est son dossier qui compte. « .* » non plus : un vieux bash y met « .. »."""
    if '*' not in m:
        return lisible(m, bac, wiki, noms, fermees)
    ou, _, nom = m.replace('\\', '/').rpartition('/')
    return '*' not in ou and not nom.startswith('.') and lisible(ou or '.', bac, wiki)


def lecture(texte, bac, wiki, powershell=False, fermees=None):
    """Lire ou fouiller ce qui est lisible : une seule commande, et chaque mot qui n'est ni une option connue ni sa valeur désigne un lieu permis. Codex, sous Windows, demande même
    pour lire. Fouiller sans dire où, ce serait fouiller tout wiki/, donc aussi le brouillon de la personne : non."""
    l, sortie = mots(_COUPE.sub('', texte), powershell)
    outil = l[0][0].lower() if l else ''
    if sortie is not None or outil not in _LIRE | _FOUILLER:
        return False
    options = {m if len(m) < 4 else m.lower() for m, _ in l[1:] if m.startswith('-')}
    if not options <= _connues(outil, powershell):
        return False
    noms = outil in _LISTER and '-recurse' not in options
    cherche = outil in _FOUILLER and not options & {'--files', '-pattern'}      # son premier mot est ce qu'on cherche, pas un lieu
    lieux, valeur, avant = 0, None, ''
    for m, _ in l[1:]:
        attendue, valeur, nomme, avant = valeur, None, avant.lower() in ('-path', '-literalpath'), m
        if attendue:
            if not re.fullmatch(attendue, m):                  # « rg -A +5 consignes » : rg prend « +5 » pour le nombre et « consignes » pour ce qu'il cherche, partout
                return False
            continue
        if m.startswith('-'):
            valeur = _valeur(m if len(m) < 4 else m.lower(), outil)
        elif cherche and not nomme:
            cherche = False
        elif _lieu(m, bac, wiki, noms, fermees):
            lieux += 1
        else:
            return False
    return valeur is None and (lieux > 0 or noms)


def _outil(nom, wiki):
    """Notre outil, écrit comme dans la consigne ou par son adresse entière, telle que « wiki.py » la recopie dans ses réponses."""
    depot = os.path.dirname(os.path.abspath(wiki))
    for x, place in (('outils/wiki.py', ('wiki', 'outils', 'wiki.py')), ('../cosmos/nouveaute.py', ('cosmos', 'nouveaute.py'))):
        entier = os.path.join(depot, *place)
        if nom == x or os.path.normcase(nom) == os.path.normcase(entier.replace(os.sep, '/')):
            juste = os.path.normcase(os.path.realpath(entier)) == os.path.normcase(os.path.join(os.path.realpath(depot), *place))
            return (x, entier) if juste else (None, None)      # un lien posé à la place d'un dossier du dépôt : ce ne serait plus notre outil
    return None, None


def _arguments(l, prend, bac, wiki, fermees, vues):
    """Ce qui suit la sous-commande, chaque fichier par son adresse entière ; None si un mot n'a rien à faire là."""
    (places, options), r, k, attend = prend, [], 0, None
    for m, nu in l:
        if attend is None and m.startswith('-'):
            if m not in options:
                return None
            r.append(m)
            attend = options[m]
            continue
        if attend is not None:
            sorte, attend = attend, None
        elif places:
            sorte, k = places[min(k, len(places) - 1)], k + 1
        else:
            return None
        if not m or m.startswith('-') or nu and '*' in m:      # l'outil y verrait une option ; bash y mettrait des noms de fichiers
            return None
        if sorte == PREUVE:
            m = not chez_lui(m, bac, wiki) and lisible(m, bac, wiki)
        elif sorte == ADRESSE:
            m = adresse(m, vues)
        elif sorte == SUJET:
            m = re.fullmatch(NOM, m) and not gardee(m, wiki, fermees) and m
        elif sorte == MOI:
            m = m == bac.rsplit('/', 1)[-1] and m
        elif sorte == FICHE:
            m = m.endswith('.json') and chez_lui(m, bac, wiki)
        elif sorte in (SIEN, DOSSIER) or sorte == CALCUL and not re.fullmatch('tent-' + SIGNES, m):
            m = chez_lui(m, bac, wiki, sorte == DOSSIER)
        elif sorte in (NOMBRE, NOM, LISTE) and not re.fullmatch(sorte, m):
            return None
        if not m:
            return None
        r.append(m)
    return None if attend is not None else r


def juger(commande, metier, bac, wiki, fermees=None, vues=None, calcul=True):
    """'' : non. Sinon, la commande à lancer. Une seule, dans la liste de son métier, sans rien autour ; sa sortie peut aller dans un fichier du dossier de l'agent. calcul : faux, cette machine
    ne sait pas prouver un calcul, et il n'en lance aucun."""
    texte, powershell = deballer(commande, wiki)
    if texte and lecture(texte, bac, wiki, powershell, fermees):
        return texte
    l, sortie = mots(texte, powershell) if texte else (None, None)
    if not l:
        return ''
    vers = chez_lui(sortie, bac, wiki) if sortie is not None else None
    if sortie is not None and not vers:
        return ''
    if l[0][0] in ('python', 'python3') and len(l) > 2:
        nom, entier = _outil(l[1][0], wiki)
        prend = outils(metier).get((nom, l[2][0])) if calcul or l[2][0] != 'lancer' else None
        r = _arguments(l[3:], prend, bac, wiki, fermees, vues) if prend else None
        return '' if r is None else refaire([agents.python(), entier, l[2][0], *r]) + (' > ' + refaire([vers]) if vers else '')
    if l[0][0] == 'mkdir' and not vers:
        d = [m for m, _ in l[1:] if m != '-p']
        p = chez_lui(d[0], bac, wiki) if len(d) == 1 and len(l) < 4 else None
        return refaire(['mkdir', '-p', p]) if p else ''
    return ''


def refaire(l):
    """La commande, citée par nous pour bash. Sous Windows, une adresse y prend des barres droites."""
    def citer(x):
        x = x.replace('\\', '/') if os.name == 'nt' and os.path.isabs(x) else x
        return x if re.fullmatch(r'[\w./:=+%-]+', x) else shlex.quote(x) if re.search(r'["$`\\\u201c-\u201f]', x) or not re.search('[\'\u2018-\u201b]', x) else '"%s"' % x
    return ' '.join(map(citer, l))

# -*- coding: utf-8 -*-
"""Le portier : il ferme les tickets écrits à la main, et efface les commentaires libres. Il n'exécute rien de ce qu'il lit et n'en recopie rien, ni dans un message, ni dans son journal.

    python juge/portier.py --github PROPRIETAIRE/DEPOT              un passage, avec « gh »
    … --montrer                                                     dit ce qu'il ferait, ne touche à rien
    … --heures N                                                    regarde ce qui a changé depuis N heures (72 par défaut ; 0 : tout, après un arrêt). portier.yml en passe un par jour avec 336, quatorze jours : sans lui, rien
                                                                    ne fermerait un dépôt resté sept jours sans verdict
    … --repetition                                                  essayer la porte avec un seul compte : nos propres textes sont traités comme ceux d'un inconnu, sauf un accord « /admettre … ».
                                                                    Sur un dépôt privé seulement ; sur un dépôt public, c'est refusé : le passage est l'ordinaire, et finit rouge

Un passage relit tout ce qui a changé et finit le travail : il ne dépend pas de l'événement qui l'a lancé. Il y en a un par heure : il fait ce qu'une exécution perdue ou annulée n'a pas fait.

Ce qu'il fait :
  - un ticket dont le texte n'est pas, au signe près, un dépôt de l'outil : une phrase fixe remplace son titre et son texte ; fermé, verrouillé. Une demande de fusion d'un inconnu : pareil ;
  - un dépôt entier : la conversation est verrouillée, et le titre est remis s'il n'est pas celui de l'outil ;
  - un dépôt que le juge refuse (« ne peut pas entrer ») : fermé, et son texte remplacé, au passage qui suit. Seulement si ce refus est de la machine et porte sur le texte d'aujourd'hui. Jamais après
    une panne, un registre en faute ou un contrôle pas fini : la personne n'y est pour rien ;
  - un dépôt changé après sa dernière réponse, quand la machine n'en donnera plus (juger.py, RELANCES) : pareil ;
  - un dépôt que la machine avait lu, et que l'outil d'aujourd'hui ne reconnaît plus : fermé, en disant que l'outil a changé ;
  - un dépôt qui attend sa suite, si sa première moitié est exacte : ouvert une heure (ATTENTE), puis fermé comme les autres ;
  - un dépôt de plus de sept jours (OUBLI) dont le texte d'aujourd'hui n'a pas de verdict : fermé aussi. Sinon, un texte jamais contrôlé restait affiché pour toujours. Les sept jours partent de
    l'ouverture, jamais du dernier changement : un auteur qui retouchait son titre toutes les heures n'était jamais fermé. Un dépôt ne se corrige pas, il se refait ;
  - un dépôt ouvert auquel la machine n'a pas répondu trois heures après (MUETTE) : un mot, une seule fois, qui dit de le fermer puis de le rouvrir. Une panne, ou les demandes de l'heure épuisées par
    d'autres, laissaient son auteur sans rien jusqu'au septième jour ;
  - un commentaire qui n'est ni la suite exacte d'un dépôt, ni d'un compte qui peut écrire, ni de la machine : effacé.
Un texte modifié est relu comme un texte neuf. Avant chaque geste, le journal note l'auteur, l'heure, la longueur et l'empreinte du texte : jamais le texte. Un second passage sur le même état ne fait
aucun geste, et un ticket jamais traité passe avant ceux qui l'ont déjà été : personne ne peut donc l'occuper sans fin avec les mêmes tickets.

Ce qui reste affiché, et qu'une personne doit regarder. Il contrôle l'emballage, pas les mots :
  - un texte bien emballé, entre son dépôt et le verdict du juge ;
  - une page que le juge trouve bien faite, et qui ment ou insulte ;
  - un dépôt que le juge n'a pas refusé, mais pas jugé jusqu'au bout : calcul faux ou pas refait, trop long pour être relu d'un coup ;
  - de courts morceaux d'un texte refusé, entre accents graves, dans la réponse du juge ;
  - les remarques posées sur une ligne d'une demande de fusion, et les avis de relecture : il ne les lit pas ;
  - l'ancien texte d'un ticket, dans son historique, que le site montre à tous ;
  - si un inconnu arrive à ouvrir une demande de fusion : la fermer et remplacer son texte n'efface ni ses fichiers, ni les messages de ses commits, ni le nom de sa branche.

Ce qu'il ne touche jamais : les tickets et les commentaires d'un compte qui a le droit d'écrire, et ceux de la machine.

Code de sortie : 0 ; 1, un geste a échoué, ou il y en a trop pour un passage : une personne doit regarder, et le journal dit quoi faire.
"""
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
import time
import types

import juger as J

W = J.W
ECRIVENT = ('OWNER', 'MEMBER', 'COLLABORATOR')                # le lien que le site donne avec chaque texte. Sur le dépôt d'une personne, tout collaborateur peut écrire : aucune demande de plus
ATTENTE = 1                                                   # heure laissée à la suite d'un dépôt : l'outil donne les deux commandes à la fois
GESTES = 300                                                  # par passage : le reste au passage suivant, et l'exécution finit rouge
OUBLI = J.OUBLI                                               # heures laissées à la machine pour rendre un verdict : bien moins que les 336 que regarde le passage de la nuit, sinon ce ticket ne serait plus jamais lu
MUETTE = 3                                                    # heures sans réponse de la machine avant de dire à l'auteur comment recommencer. 0 : jamais
ECHECS = 5                                                    # gestes ratés de suite : le site refuse tout, insister l'aggrave
LECTURES = 20                                                 # par passage, en plus des deux listes : les tickets dont la liste n'a pas donné tous les commentaires
RESTE = 400                                                   # demandes laissées au juge et à l'inscription sur les 1 000 que le site permet par heure : en dessous, le portier ne lit même pas
VERROU = True                                                 # à mettre à False si, à l'ouverture, la machine ne peut plus répondre dans un ticket verrouillé : la documentation ne le dit pas
FERME = 'Fermé : ce n\'est pas un dépôt de l\'outil'
PHRASE = '''Ce ticket est fermé, et son texte a été remplacé par celui-ci. Seuls les dépôts préparés par l'outil du wiki restent affichés ici, tels que l'outil les écrit, au signe près.

Pour contribuer, depuis le dossier `wiki/` de ta copie :

1. `python outils/wiki.py recevoir`, pour avoir l'outil d'aujourd'hui ;
2. `python outils/wiki.py envoyer`, qui prépare le texte et donne la commande à lancer ;
3. un nouveau ticket, avec ce titre et ce texte, sans rien y changer. S'il y a une suite, elle se colle en commentaire dans l'heure : après, le ticket est fermé.

Ton travail est toujours sur ta machine, dans `wiki/brouillon/`.'''
REDEPOSER = '''Rien n'est perdu : ton travail est resté sur ta machine, dans `wiki/brouillon/`. Pour le redéposer, depuis le dossier `wiki/` de ta copie :

1. %s ;
2. `python outils/wiki.py recevoir`, puis `python outils/wiki.py envoyer`, qui refait le texte et donne la commande à lancer ;
3. un nouveau ticket, avec ce titre et ce texte. Celui-ci ne sert plus.'''
TEXTES = {                                                    # pourquoi le ticket est fermé : (titre, texte). Rien d'autre ne s'écrit à la place du texte d'un inconnu
    'libre': (FERME, PHRASE),
    'refus': ('Fermé : ce dépôt ne pouvait pas entrer tel quel', 'Ce ticket est fermé, et son texte a été remplacé par celui-ci : la machine de contrôle a répondu que ce dépôt ne peut pas entrer tel quel. Sa réponse, '
              'plus bas, dit pourquoi.\n\n' + REDEPOSER % 'corrige ce que cette réponse nomme'),
    'fini': ('Fermé : ce ticket ne reçoit plus de réponse', 'Ce ticket est fermé, et son texte a été remplacé par celui-ci : la machine de contrôle y a déjà répondu %d fois, et son texte a changé depuis.\n\n' % J.RELANCES
             + REDEPOSER % 'relis ton travail'),
    'outil': ('Fermé : l\'outil du wiki a changé depuis ce dépôt', 'Ce ticket est fermé, et son texte a été remplacé par celui-ci : la machine de contrôle l\'avait lu, mais l\'outil du wiki a changé depuis, et ce texte '
              'ne peut plus entrer tel quel. Ton travail n\'y est pour rien.\n\n' + REDEPOSER % 'rien à corriger'),
    'oubli': ('Fermé : ce dépôt n\'a pas pu être contrôlé', 'Ce ticket est fermé, et son texte a été remplacé par celui-ci : il a plus de sept jours, et la machine de contrôle n\'a rendu aucun verdict sur ce texte. '
              'Une panne, trop de dépôts à la fois, ou un texte changé après coup : un dépôt ne se corrige pas, il se refait.\n\n' + REDEPOSER % 'relis ton travail')}
SANS_REPONSE = '''La machine de contrôle n'a pas répondu à ce dépôt, %d heures après : une panne, ou trop de demandes à la fois. Ton travail n'y est pour rien.

%s Toujours rien le lendemain ? Recommence.
''' % (MUETTE, J.RELANCE)
EN_ATTENTE = 'Wiki : dépôt en deux textes, la suite arrive'
TROP = '''TROP À FAIRE POUR UN PASSAGE. Quelqu'un inonde sans doute le dépôt. Ce qui reste sera fait aux passages suivants. Pour arrêter l'inondation, une personne lance :
  gh api -X PUT repos/%s/interaction-limits -f limit=existing_users -f expiry=one_day          les comptes créés depuis moins d'un jour n'écrivent plus
  gh api -X PUT repos/%s/interaction-limits -f limit=collaborators_only -f expiry=one_day     plus personne n'écrit, contributeurs honnêtes compris'''


def gh(methode, adresse, corps=None):
    r = subprocess.run(['gh', 'api', '-X', methode, adresse, *(['--input', '-'] if corps is not None else [])], input=None if corps is None else json.dumps(corps).encode('utf-8'), capture_output=True, timeout=60)
    if methode == 'DELETE' and r.returncode and re.search(rb'\(HTTP (?:404|410)\)\s*$', r.stderr):
        return None                                           # déjà effacé : c'est fait. Compté comme un raté, un inconnu qui effaçait lui-même cinq de ses commentaires arrêtait le passage (ECHECS)
    if r.returncode:
        raise RuntimeError('gh api -X %s %s : code %d' % (methode, adresse, r.returncode))                     # pas sa réponse : elle pourrait reprendre le texte d'un inconnu
    return json.loads(r.stdout.decode('utf-8')) if r.stdout.strip() else None


etat = J.etat                                                 # 'depot', 'attend' (il en manque la suite) ou 'libre' : le juge se tait exactement quand le portier ferme


def titre(texte):
    """Celui que l'outil donne à ce dépôt : des mots fixes, et l'identifiant d'une page."""
    fichiers = W.ouvrir_colis(texte)[0]
    pages = [*W.pages_de(fichiers).values()]
    lot = next(filter(W.est_lot, fichiers), None)
    if lot:
        return 'Wiki : lot, ' + lot[:-5]
    sujets = [s for s in (W.sujet_de(types.SimpleNamespace(suivi={}), p, pages) for p in pages) if s]
    return 'Wiki : %s, %s' % (', '.join(dict.fromkeys(map(W.metier, pages))), sujets[0] if sujets else 'réservation')


def titre_permis(t, texte=''):
    """Un titre que l'outil donne. Celui d'un lot ne va qu'au ticket qui porte ce lot, texte."""
    lot = re.fullmatch(r'Wiki : lot, (lot-[0-9a-f]{32})', t or '')
    if lot:
        return lot.group(1) + '.json' in W.fichiers_du_texte(J.normal(texte))
    mots = '|'.join(re.escape(x) for x in {g['mot'] for g in W.GENRES.values()} | {'démenti'})
    return bool(re.fullmatch(r'Wiki : (?:%s)(?:, (?:%s))*, (?:(?:prob|lot)-[0-9a-f]{10}(?:[0-9a-f]{22})?|réservation)' % (mots, mots), t or ''))


def heure(x):
    return datetime.datetime.strptime(x, '%Y-%m-%dT%H:%M:%SZ')


def intouchable(x, repetition=False):
    qui = x.get('user') or {}
    a_nous = x.get('author_association') in ECRIVENT and (not repetition or bool(re.fullmatch(r'/admettre [0-9a-f]{64}', (x.get('body') or '').strip())))
    return a_nous or (qui.get('login'), qui.get('type')) == J.MACHINE


def note(quoi, x, texte):
    """Une ligne de journal. Tout compte connecté peut lire ce journal : aucun mot de l'auteur, hors son nom de compte."""
    qui = (x.get('user') or {}).get('login') or ''
    return '%s | %s | %s | %d signes | %s' % (quoi, qui if re.fullmatch(r'[A-Za-z0-9-]{1,39}', qui) else '?', re.sub(r'[^0-9TZ:-]', '', str(x.get('updated_at') or '')), len(texte), hashlib.sha256(texte.encode('utf-8', 'surrogatepass')).hexdigest())


def sort(t, texte, commentaires, maintenant):
    """Ce que le juge a fait de ce dépôt : 'refus', sur ce texte-là ; 'fini', le texte a changé et il n'aura plus de réponse ; 'oubli', ce texte-là n'a pas de verdict et le ticket a plus de sept jours ; sinon 'depot'."""
    vu, refuse = J.juge_sur(J.dernier_verdict([J.aplatir(c) for c in commentaires])[2])
    if vu == J.empreinte(texte):
        return 'refus' if refuse else 'depot'
    if vu and J.reponses(commentaires) >= J.RELANCES:
        return 'fini'
    return 'oubli' if OUBLI and maintenant - heure(t['created_at']) > datetime.timedelta(hours=OUBLI) else 'depot'          # une panne, ou plus de vingt dépôts dans la journée : la personne n'y est peut-être pour rien


def sans_reponse(t, texte, commentaires, maintenant):
    """Ce dépôt attend encore un mot de la machine. Le dernier qu'elle a écrit est un verdict sur un autre texte, ou il n'y en a pas : tout autre mot (une panne, trop de dépôts, celui-ci) a déjà dit quoi faire."""
    if not MUETTE or t.get('state') != 'open' or maintenant - heure(t['updated_at']) <= datetime.timedelta(hours=MUETTE) or J.reponses(commentaires) >= J.RELANCES - 1:      # la dernière réponse reste au juge
        return False
    siens = [c for c in map(J.aplatir, commentaires) if (c['user'], c['type']) == J.MACHINE]
    return not siens or J.juge_sur(siens[-1]['body'])[0] not in (None, J.empreinte(texte))


def gestes(depot, t, commentaires, maintenant, repetition=False):
    """[(ligne de journal, [(méthode, adresse, corps)…], relire)] pour un ticket et ses commentaires changés. Ne demande rien au site. relire : ce texte est bien emballé, le regarder encore avant de l'effacer."""
    ici, n, corps, r = 'repos/%s/issues/' % depot, int(t['number']), t.get('body') or '', []
    qui, fusion = (t.get('user') or {}).get('login'), 'pull_request' in t
    suite = J.suite_de(corps, qui, commentaires)
    texte = W.recoller(corps, suite)
    quoi = 'libre' if fusion else etat(corps, suite)
    if quoi == 'depot':
        quoi = sort(t, texte, commentaires, maintenant)
    elif quoi == 'libre' and not fusion and J.juge_sur(J.dernier_verdict([J.aplatir(c) for c in commentaires])[2])[0] == J.empreinte(texte):
        # le juge se tait sur un texte libre : s'il a répondu sur celui-ci, c'était un dépôt ce jour-là. Déjà fermé, donc inscrit ou abandonné : il reste tel quel
        quoi = 'depot' if t.get('state') == 'closed' and titre_permis(t.get('title'), texte) else 'outil'
    relire = quoi in ('refus', 'fini', 'attend', 'oubli', 'outil')
    if intouchable(t, repetition):
        quoi = 'à nous'
    elif quoi == 'attend' and maintenant - heure(t['created_at']) > datetime.timedelta(hours=ATTENTE):
        quoi = 'libre'
    verrou = [('PUT', '%s%d/lock' % (ici, n), {})] if VERROU and not t.get('locked') else []
    if quoi in TEXTES:
        fixe = TEXTES[quoi]
        if quoi == 'libre' and J.normal(corps) in [x for _, x in TEXTES.values()]:                          # déjà fermé, pour l'une de ces raisons : la même reste
            fixe = next(x for x in TEXTES.values() if x[1] == J.normal(corps))
        if (t.get('title'), J.normal(corps), t.get('state')) != (*fixe, 'closed'):
            verrou = [('PATCH', ('repos/%s/pulls/%d' if fusion else 'repos/%s/issues/%d') % (depot, n), dict({'title': fixe[0], 'body': fixe[1], 'state': 'closed'}, **{} if fusion else {'state_reason': 'not_planned'}))] + verrou
        if verrou:
            r.append((note('ticket %d fermé' % n, t, '%s\n%s' % (t.get('title') or '', corps)), verrou, relire))
    elif quoi == 'depot':
        if not titre_permis(t.get('title'), texte):
            verrou = [('PATCH', '%s%d' % (ici, n), {'title': titre(texte)})] + verrou
        if verrou:
            r.append((note('ticket %d rangé' % n, t, t.get('title') or ''), verrou, False))
        if sans_reponse(t, texte, commentaires, maintenant):
            r.append((note('ticket %d resté sans réponse' % n, t, corps), [('POST', '%s%d/comments' % (ici, n), {'body': SANS_REPONSE + J.limite({'ouvert': t['created_at']})})], True))
    elif quoi == 'attend' and t.get('title') != EN_ATTENTE and not titre_permis(t.get('title')):
        r.append((note('ticket %d renommé' % n, t, t.get('title') or ''), [('PATCH', '%s%d' % (ici, n), {'title': EN_ATTENTE})], False))
    for c in commentaires:
        mots = c.get('body') or ''
        if not intouchable(c, repetition) and not (quoi == 'depot' and suite and mots == suite and (c.get('user') or {}).get('login') == qui):
            r.append((note('ticket %d, commentaire %d effacé' % (n, int(c['id'])), c, mots), [('DELETE', '%scomments/%d' % (ici, int(c['id'])), None)], False))
    return r


class Assez(Exception):
    """Ce passage a assez lu."""


def passer(depot, demander=gh, maintenant=None, heures=72, montrer=False, dormir=time.sleep, repetition=False):
    """Un passage. -> (gestes faits, gestes ratés, trop : il en reste)"""
    maintenant = maintenant or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    depuis = '&since=%sZ' % (maintenant - datetime.timedelta(hours=heures)).isoformat(timespec='seconds') if heures else ''
    lire = lambda adresse: demander('GET', adresse)
    pauvre = lambda: not montrer and lire('rate_limit')['resources']['core']['remaining'] < RESTE           # cette demande-là ne compte pas
    if pauvre():
        print('le site ne laisse plus que %d demandes pour cette heure, gardées au juge et à l\'inscription : ce passage ne lit rien' % RESTE)
        return 0, 0, True
    listes = [J.tous(lire, 'repos/%s/%ssort=updated&direction=desc%s' % (depot, x, depuis)) for x in ('issues?state=all&', 'issues/comments?')]
    tickets = {t['number']: t for t in listes[0]}
    rang = {n: i for i, n in enumerate(tickets)}
    par = {n: [] for n in tickets}
    for c in listes[1]:
        par.setdefault(int(c['issue_url'].rsplit('/', 1)[1]), []).append(c)
    faits = rates = lus = essais = de_suite = 0
    trop = max(map(len, listes)) >= 2000                                                                    # « tous » s'arrête là : les plus anciens n'ont pas été regardés

    def a_part(adresse):
        nonlocal lus
        if lus >= LECTURES:
            raise Assez
        lus += 1
        return lire(adresse)
    deja = lambda n: bool(tickets.get(n, {}).get('locked'))
    for n in sorted(par, key=lambda n: (deja(n), rang.get(n, 0) if deja(n) else n)):                       # jamais traités d'abord, dans l'ordre d'arrivée ; puis le dernier changé
        try:
            t, siens = tickets.get(n) or a_part('repos/%s/issues/%d' % (depot, n)), par[n]
            if J.est_depot(t.get('body')) and len(siens) < (t.get('comments') or 0):                       # sa suite, ou son verdict, plus vieux que ce que ce passage regarde
                siens = J.tous(a_part, 'repos/%s/issues/%d/comments' % (depot, n))
            a_faire = gestes(depot, t, sorted(siens, key=lambda c: (c.get('created_at') or '', c['id'])), maintenant, repetition)
        except Assez:
            trop = trop or not deja(n)                        # un ticket déjà verrouillé peut attendre : cent vieux dépôts retouchés prenaient cent demandes à chaque passage
            continue
        except Exception as e:                                # un ticket que personne n'avait prévu n'arrête pas les autres
            print('ticket %d : pas lu (%s)' % (n, type(e).__name__), flush=True)
            rates += 1
            continue
        a_faire, relu = list(a_faire), False
        while a_faire:
            ligne, demandes, relire = a_faire.pop(0)
            if de_suite >= ECHECS:
                print('%d gestes ratés de suite : le site refuse, ce passage s\'arrête' % ECHECS, flush=True)
                return faits, rates, True
            if essais >= GESTES or not essais % 50 and pauvre():
                return faits, rates, True
            print(('à faire : ' if montrer else '') + ligne, flush=True)                                   # noté d'abord : coupé ici, le geste se referait, jamais l'inverse
            essais += 1
            try:
                if relire and not montrer and not relu:
                    la, en_deux = lire('repos/%s/issues/%d' % (depot, n)), J.normal(t.get('body')).startswith('\n'.join(W.EN_DEUX[0]))
                    fil = J.tous(lire, 'repos/%s/issues/%d/comments' % (depot, n)) if en_deux else siens     # leur nombre ne dit pas tout : un commentaire collé puis effacé cachait la suite d'un autre
                    if (J.normal(la.get('body')), la.get('comments'), {c['id'] for c in fil}) != (J.normal(t.get('body')), t.get('comments'), {c['id'] for c in siens}):
                        print('  son auteur vient d\'y toucher : jugé de nouveau, une fois, sur ce qu\'il y a maintenant', flush=True)
                        siens = J.tous(lire, 'repos/%s/issues/%d/comments' % (depot, n))
                        t, relu = la, True                    # une seule fois : le laisser au passage suivant, c'était laisser affiché, pour toujours, un texte retouché sans arrêt
                        a_faire = list(gestes(depot, t, sorted(siens, key=lambda c: (c.get('created_at') or '', c['id'])), maintenant, repetition))
                        continue
                for d in demandes if not montrer else ():
                    demander(*d)
                    dormir(1)                                 # le site demande une seconde entre deux écritures
                faits, de_suite = faits + 1, 0
            except Exception as e:
                print('  raté : %s' % (str(e)[:200] if isinstance(e, RuntimeError) else type(e).__name__), flush=True)
                rates, de_suite = rates + 1, de_suite + 1
    return faits, rates, trop


def main(arguments=None):
    a = argparse.ArgumentParser(prog='portier.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--github', required=True, metavar='PROPRIETAIRE/DEPOT')
    a.add_argument('--montrer', action='store_true')
    a.add_argument('--heures', type=int, default=72)
    a.add_argument('--repetition', action='store_true')
    o = a.parse_args(arguments)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    prive = o.repetition and (gh('GET', 'repos/%s' % o.github) or {}).get('private') is True
    if o.repetition:
        print('RÉPÉTITION : nos propres textes sont traités comme ceux d\'un inconnu' if prive else 'La répétition est refusée : ce dépôt n\'est pas privé. Passage ordinaire. Retirer la variable : gh variable delete REPETITION -R %s' % o.github)
    faits, rates, trop = passer(o.github, heures=o.heures, montrer=o.montrer, repetition=prive)
    print('%d gestes%s, %d ratés' % (faits, ' à faire' if o.montrer else '', rates))
    if trop:
        print(TROP % (o.github, o.github))
    return int(bool(rates or trop or o.repetition and not prive))


if __name__ == '__main__':
    sys.exit(main())

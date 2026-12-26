# -*- coding: utf-8 -*-
"""Inscrire : ce qu'une personne a accepté entre dans le registre, et ce que la machine a le droit d'y mettre seule. Ne croit ni le ticket, ni le juge : refait seul tout le contrôle de forme, et n'exécute rien de ce qu'il lit.

    python juge/inscrire.py --tickets tickets.json --registre DOSSIER        à la main, sur des tickets fabriqués
    python juge/inscrire.py --github PROPRIETAIRE/DEPOT --registre DOSSIER   sur GitHub : lit les tickets ouverts avec « gh »
    … --premier NUMERO                                                      ce ticket-là d'abord : celui qui vient d'être accepté ne dépend pas de la file des autres
    … --reponses reponses.json                                              ce qu'il faut répondre, ticket par ticket
    … --suivre COMMIT                                                       d'abord, mettre l'outil et les consignes du registre au niveau de ce commit de « main »

La machine donne elle-même son accord, sans personne, seulement si tout ceci est vrai au moment d'inscrire, et refait ici, quoi que dise le verdict (juger.py, « sur », « garde » et « plafond ») :
  - le compte qui a ouvert le ticket est dans « juge/confiance.json », par son numéro, que donne le site : dans la liste du registre et dans celle de « main » ;
  - le dernier verdict de la machine de contrôle sur ce ticket est bon, porte sur ce texte-là, et annonce qu'elle l'inscrira seule ; le texte n'a pas été touché depuis. Un verdict modifié ne compte pas :
    c'est celui d'avant qui vaut. Pour retenir un dépôt, fermer son ticket avant le passage : celui qui est en route a déjà lu les tickets, et ne redemande pas s'ils sont ouverts ;
  - aucun sujet n'entre dans la liste ni n'en sort, ni aujourd'hui, ni le jour où l'outil de contrôle sera mesuré ; rien de ce qui est déjà dans le registre ne change, d'après git, sauf ce que l'outil range lui-même ;
  - si le dépôt réserve, pas plus de cinq réservations en cours pour ce compte, et les siennes de deux jours au plus ; pas plus de vingt inscriptions en vingt-quatre heures, ni de vingt travaux d'une même sorte ;
    un filtre, qui est une liste de mots, n'y trouve rien qui ait l'air de parler à un agent ;
  - ce n'est pas un lot de couples : un lot attend toujours une personne.
Sinon, il faut l'accord d'une personne, et la réponse dit pourquoi, une fois par contrôle : ce ticket n'est plus calculé avant un nouveau contrôle. Pour tout autre compte, il le faut toujours. Le journal dit qui a donné
l'accord : « accord » vaut « machine » ou « personne ».

Quel que soit le compte, la même réponse ne se donne pas deux fois sur le même contrôle, et se redonne après un nouveau : sinon le dernier mot du ticket serait ce que le contrôle annonçait, et non ce qui s'est passé.

L'accord d'une personne est un commentaire qui contient une seule ligne, « /admettre » et l'empreinte entière du texte jugé. Il vaut si :
  - son auteur a le droit d'écrire dans le dépôt, demandé au site à ce moment-là, et le commentaire n'a pas été modifié ;
  - le dernier verdict de la machine de contrôle sur ce ticket, sans compter ceux que quelqu'un a modifiés, donne cette empreinte et vient avant l'accord : un auteur peut imiter un verdict, pas le compte de la machine ;
  - ce verdict dit tout ce que l'inscription change dans le wiki : si un autre dépôt est entré depuis et que celui-ci en fait maintenant plus, il faut un nouveau contrôle ;
  - le texte du ticket, avec sa suite s'il en a une, est encore celui-là. Il est lu une seule fois : ce qui est contrôlé est ce qui est écrit ;
  - ce texte n'a pas été modifié depuis ce verdict, même pour revenir au même. Sinon un auteur montrait un autre texte le temps de l'accord, puis remettait le premier. Le site en garde la date ;
  - ce verdict dit de chaque calcul qu'il a été refait, et le compte qui dépose n'a pas déjà donné sa voix sur le même sujet ;
  - s'il porte un lot de couples, le compte qui dépose est un compte de confiance. Lui aussi attend un accord, et rien n'empêche que ce soit le sien :
    un compte de confiance qui a le droit d'écrire dans le dépôt peut faire entrer un lot à lui seul, comme il le peut d'une page.

Chaque passage traite d'abord le ticket qui l'a lancé, puis les autres tickets acceptés ou à inscrire seule, du plus ancien au plus récent : si une exécution se perd, la suivante fait son travail. Il y en a une tous les
quarts d'heure ; c'est le rythme visé, l'horloge du site peut en sauter. Un ticket illisible est sauté et nommé, il n'arrête pas les autres. Chaque dépôt fait un commit à part dans le registre ; l'envoi du
registre se fait ailleurs, une fois, à la fin : après sept minutes, un passage ne commence plus aucun ticket, pour que ce qui est fait parte avant que le site ne le coupe.

Le registre est une branche où seule cette machine écrit. Elle porte tout le dépôt, pour qu'un seul clone suffise : l'outil et les consignes viennent de « main », par --suivre ; les pages ne viennent
que d'ici. Sur GitHub, chaque passage demande d'abord qui a écrit dans cette branche. Quelqu'un d'autre ? Rien n'est inscrit, l'exécution finit rouge, et une personne regarde.

Suivre « main » ferait entrer un sujet dans la liste, ou en sortir un, sans qu'une personne l'ait nommé dans « juge/sujets.txt » ? Le registre reste où il est, les tickets sont traités, et l'exécution finit rouge.
Une exception : si c'est l'outil lui-même qui ferait bouger ce sujet (une mesure, une règle), aucun ticket n'est traité. L'outil qui range ici est toujours celui de « main » : il déplacerait le sujet au
premier dépôt inscrit, dans le commit d'un autre, sans que personne ne l'ait lu.
"""
import argparse
import datetime
import json
import os
import posixpath
import re
import subprocess
import sys
import time

import juger as J

W = J.W
PEUT = ('admin', 'write')
DEMANDES = 100                                                # au site, par passage, pour lire les tickets : quatre passages par heure en font 400, ce que portier.py (RESTE) garde au juge et à l'inscription sur les 1 000 que le site permet. S'y ajoutent l'histoire de la branche, le ticket qui a lancé le passage, et les réponses
PAGES = 5                                                     # 500 tickets, les derniers changés d'abord
BRANCHE = 'registre'
LES_SIENS = ('atelier', 'wiki/problematiques', 'wiki/suivi', 'wiki/INDEX.md', 'wiki/index.json')               # ce que seule l'inscription change ; tout le reste vient de « main »
SUJETS = os.path.join(J.ICI, 'sujets.txt')                    # les sujets qu'une personne laisse entrer dans la liste, ou en sortir, quand « main » change la règle ou l'outil : un identifiant par ligne, puis pourquoi
TEMPS = 420                                                   # secondes, depuis le début : le site coupe un passage à dix minutes, et ce qui n'est pas envoyé à ce moment-là est perdu
REPARATIONS = os.path.join(J.ICI, 'reparations.txt')          # les commits qu'une personne a mis à la main dans le registre, après une panne : un numéro entier par ligne, puis pourquoi
RIEN = 'Tout était déjà là : rien à ajouter.'
QUI = ' Le journal, `atelier/depots.jsonl`, dit qui a donné l\'accord : une personne, ou la machine, et alors personne n\'a lu le fond.'            # un passage coupé avant de répondre : celui-ci ne sait plus qui l'avait donné
REPONSE = '<!-- cosmos-inscription v1 %s %s -->'              # en tête de nos réponses : la même ne se donne pas deux fois sur le même contrôle
DEJA_DIT = ('attend-une-personne', 'refuse', 'modifie', 'sans-verdict')                                      # dites à un compte de confiance, elles tiennent jusqu'au contrôle suivant ; un plafond ou une panne, non


def accords(ticket):
    """[(empreinte, personne, rang du commentaire)] des accords donnés par qui en a le droit, du plus ancien au plus récent."""
    r = []
    for i, c in enumerate(ticket.get('comments') or []):
        m = re.fullmatch(r'/admettre ([0-9a-f]{64})', (c.get('body') or '').strip())
        if m and c.get('permission') in PEUT and J.intact(c):
            r.append((m.group(1), c.get('user') or '?', i))
    return r


def deja_dit(ticket, *etats):
    """La machine a-t-elle déjà répondu cela, sur ce texte, depuis son dernier verdict ? Une réponse d'avant ne compte pas : le nouveau contrôle a parlé après elle, et son « la machine l'inscrira toute seule »
    resterait le dernier mot du ticket."""
    marques = tuple(REPONSE % (e.replace(' ', '-'), J.empreinte(J.entier(ticket))) for e in etats)
    return any(J.de_la_machine(c) and c['body'].startswith(marques) for c in (ticket.get('comments') or [])[J.dernier_verdict(ticket.get('comments'))[0] + 1:])


def git(d, *a):
    r = subprocess.run(['git', *a], cwd=d, capture_output=True, timeout=300)
    if r.returncode:
        raise RuntimeError('git %s : %s' % (a[0], r.stderr.decode('utf-8', 'replace').strip()))
    return r.stdout.decode('utf-8', 'replace').strip()


def inscrire(ticket, registre):
    """(état, phrase) : 'inscrit', 'refuse', 'attend' (aucun accord qui vaille), 'attend une personne' (la machine devait l'inscrire seule, et n'en a plus le droit), 'plafond', 'change' (le texte n'est plus
    celui de l'accord), 'sans verdict'."""
    texte = J.entier(ticket)
    if not J.est_depot(texte):
        return 'attend', ''
    donnes, vrai = accords(ticket), J.empreinte(texte)
    rang, juge, verdict = J.dernier_verdict(ticket.get('comments'))
    par, ou = next(((p, x) for e, p, x in donnes if e == vrai and x > rang), (None, None))
    wiki = os.path.join(registre, 'wiki')
    seule = par is None and juge == vrai and J.promise(verdict) and J.sur(wiki, J.compte_de(ticket)) and J.sur_ici(J.compte_de(ticket))        # l'accord d'une personne passe avant : il vaut pour tout ce que dit le verdict. Les deux listes : le registre peut ne pas avoir suivi « main »
    if not donnes and not seule:
        return 'attend', ''
    if seule and deja_dit(ticket, *DEJA_DIT):
        return 'attend', ''                                                                                  # la machine a déjà dit non : le refaire à chaque passage coûterait autant à chaque fois
    if not seule and not any(e == vrai for e, _, _ in donnes):
        return 'change', 'Le texte de ce ticket a changé depuis l\'accord. Rien n\'est inscrit : il faut un accord sur le texte d\'aujourd\'hui.'
    if not seule and juge != vrai:
        return 'sans verdict', 'Un accord a été donné, mais le dernier verdict de la machine de contrôle sur ce ticket ne propose pas d\'accord sur ce texte. Rien n\'est inscrit. Un verdict écrit par quelqu\'un d\'autre ne compte pas.'
    if not seule and par is None:
        return 'a relire', 'Un nouveau verdict est arrivé après l\'accord. Rien n\'est inscrit : le relire, puis recopier sa ligne.'
    if not (ticket.get('change_le') or '9') < ticket['comments'][rang]['created_at']:                       # pas de date, ou la même seconde : on ne sait pas ce que la personne a lu
        return 'modifie', 'Le texte de ce ticket a été modifié après le dernier verdict, même s\'il est revenu au même. ' + (
            'Rien n\'est inscrit : il faut un nouveau contrôle. Pour' if seule else 'L\'accord ne vaut plus, et rien n\'est inscrit : il faut un nouveau contrôle, puis un nouvel accord. Pour') + \
                          ' un nouveau contrôle, ferme ce ticket puis rouvre-le, sans toucher à son texte.'
    if not J.compte_de(ticket):
        return 'refuse', ('Rien n\'est inscrit : ' if seule else 'Accepté, mais ') + J.SANS_COMPTE
    fichiers, faute = W.ouvrir_colis(J.normal(texte))
    refaits = sorted(J.calculs(fichiers))
    if not faute and set(refaits) - set(re.findall(J.REFAIT, verdict)):                                     # le registre n'écrit « rejeu » que si le verdict le dit
        return 'sans verdict', ('L' if seule else 'Un accord a été donné, mais l') + 'e verdict de la machine ne dit pas que chaque calcul a été refait. Rien n\'est inscrit. ' + J.RELANCE
    avant = W.Wiki(wiki)
    fautes = [faute] if faute else J.compte_refuse(wiki, fichiers, J.compte_de(ticket))
    ecrits, fautes = ([], fautes) if fautes else W.poser(avant, fichiers)
    if not fautes:
        fautes = J.voix_en_trop(W.Wiki(wiki), ecrits, J.compte_de(ticket))                                  # refait ici : un autre ticket du même compte a pu entrer depuis le verdict
        if fautes:
            defaire(registre)
    if fautes:
        return 'refuse', ('Rien n\'est inscrit, ce dépôt ne peut plus entrer : ' if seule else 'Accepté, mais le dépôt ne peut pas entrer : ') + ' ; '.join(J.cite(f, 300) for f in fautes[:3]) + ('. ' + J.RELANCE if seule else '')
    if not ecrits:
        return 'inscrit', RIEN + QUI * seule
    plein = J.plafond(wiki, J.compte_de(ticket), fichiers) if seule else ''                                 # après « déjà là » : un dépôt entré, dont la réponse s'est perdue, ne lit pas qu'il attend
    if plein:
        defaire(registre)
        return 'plafond', 'La machine n\'inscrit pas ce dépôt toute seule pour l\'instant : %s. Un passage suivant l\'inscrira, quand ce compte en aura moins. Avant, il y faut l\'accord d\'une personne : la ligne à la fin du dernier verdict.' % plein
    noms = J.ranges(fichiers, ecrits)
    refaits = [x for x in refaits if x + '.md' in noms]
    ligne = {'ticket': ticket.get('number'), 'compte': ticket.get('user'), 'compte_id': ticket.get('user_id'), 'accord': 'machine' if seule else 'personne',
             'accepte_par': J.MACHINE[0] if seule else par, 'accepte_par_id': None if seule else ticket['comments'][ou].get('user_id'),
             **dict(zip(('le', 'heure'), datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M').split())),
             'empreinte': vrai, 'fichiers': noms, **({'rejeu': 'déclaré par la machine de contrôle', 'tentatives': refaits} if refaits else {})}
    J.noter(wiki, ligne)
    quoi, dit = J.echec(wiki)
    if quoi:
        raise RuntimeError('%s échoue : %s' % (quoi, ' ; '.join(dit)[:500]))
    w = W.Wiki(wiki)
    sujets = sorted({W.sujet_de(w, p) for g in W.GENRES for p in w.pages[g] if os.path.basename(p.chemin) in fichiers})
    raisons = J.garde(avant, w, fichiers, J.compte_de(ticket)) or ['il change %s, déjà dans le registre' % J.cite(x, 200) for x in touches(registre, fichiers)[:3]] if seule else []
    if raisons:
        defaire(registre)
        return 'attend une personne', 'La machine n\'a pas inscrit ce dépôt toute seule : %s. Rien n\'est inscrit. Il y faut l\'accord d\'une personne, « /admettre », sur un contrôle d\'aujourd\'hui. %s' % (' ; '.join(raisons), J.RELANCE)
    dits = [J.devenir(*x) for x in J.effets(avant, w, sujets)] + J.deja_connus(avant, fichiers)
    tus = [x for x in dits if x not in verdict and not seule]                                             # quatre dépôts jugés ensemble : aucun verdict ne pouvait dire ce que fait le dernier ; ni, de deux lots, qu'ils portent les mêmes couples
    if tus:
        defaire(registre)
        return 'effet change', 'Un accord a été donné, mais un autre dépôt est entré depuis le verdict, et celui-ci fait maintenant autre chose que ce que le verdict disait : %s. Rien n\'est inscrit. %s' \
                               % (' ; '.join(x.rstrip('.') for x in tus), J.RELANCE)
    git(registre, 'add', '-A', '--', 'wiki', 'atelier')
    if ignores(registre):                                                                                  # bon ici, faux dans tout clone : personne ne le verrait avant le dépôt suivant
        raise RuntimeError('git laisse de côté %s : un « .gitignore » l\'écarte' % ', '.join(ignores(registre)[:5]))
    git(registre, 'commit', '-q', '-m', 'Ticket %d : %s' % (int(ticket.get('number') or 0), ', '.join(os.path.splitext(x)[0] for x in sorted(fichiers) if '/' not in x)[:180]))
    ou = {**{i: W.OU[w.prob[i].chemin.rsplit('/', 1)[0]] for i in sujets if i in w.prob}, **{x[:-5]: 'lot à relire' for x in fichiers if W.est_lot(x)}}
    return 'inscrit', ('Inscrit dans le registre par la machine : personne n\'a lu le fond. Merci.' if seule else 'Inscrit dans le registre, accepté par %s. Merci.' % J.cite(par, 40)) + ''.join(' `%s` : %s.' % x for x in ou.items())


def touches(registre, fichiers):
    """Ce que ce dépôt change dans le registre et qu'il n'a pas le droit de changer sans une personne, d'après git et non d'après nos règles. Il apporte ses fichiers, dans l'atelier ou à côté d'un sujet, mais
    jamais un lot ; l'outil refait les listes, et range une page de l'atelier dans un autre dossier de l'atelier, sans en changer un mot, sauf la ligne où il dit lui-même qu'elle est contestée. Tout le reste se voit ici."""
    lire = lambda *a: {x for x in git(registre, '-c', 'core.quotepath=false', *a, '--', 'wiki', 'atelier').split('\n') if x}
    siens = lambda x: x.startswith(('atelier/', 'wiki/suivi/')) and not x.startswith('atelier/lots/') and any(x.endswith('/' + n) for n in fichiers)
    mots = lambda texte: [l for l in texte.replace('\r\n', '\n').split('\n') if l.strip() and not re.fullmatch(W.CONTESTE_LU, l)]
    listes = {posixpath.normpath('wiki/' + x) for x in (*W.LISTES_FAITES, W.JOURNAL)}
    avant, neufs = lire('diff', '--name-only', '--no-renames', 'HEAD') - listes, {x for x in lire('ls-files', '--others', '--exclude-standard') - listes if not siens(x)}
    for a in sorted(avant):                                   # où est-elle passée ? à la même place, ou plus loin dans l'atelier
        b = a if os.path.exists(os.path.join(registre, *a.split('/'))) else next((x for x in neufs if x.startswith('atelier/') and a.startswith('atelier/') and suite_de(x) == suite_de(a)), None)
        if b:
            with open(os.path.join(registre, *b.split('/')), encoding='utf-8', errors='replace') as f:
                if mots(f.read()) == mots(git(registre, 'show', 'HEAD:' + a)):
                    avant, neufs = avant - {a}, neufs - {b}
    return sorted(avant | neufs)


def suite_de(chemin):
    """« …/suivi/prob-x/preuve-y/a.json » : la même suite, où que la page soit rangée ; pour une page, son seul nom."""
    return chemin[chemin.find('/suivi/') + 1:] if '/suivi/' in chemin else chemin.rsplit('/', 1)[-1]


def ignores(registre):
    """Ce qui est sur le disque et que git n'enregistre pas, fichier par fichier. Le cache de Python, à côté de l'outil, est le seul attendu."""
    return [x for x in git(registre, '-c', 'core.quotepath=false', 'ls-files', '--others', '--ignored', '--exclude-standard', '--', 'wiki', 'atelier').split('\n') if x and not x.startswith('wiki/outils/__pycache__/')]


def defaire(registre):
    """Un dépôt qui tombe en route ne laisse rien : wiki/ et atelier/ reviennent au dernier commit, fichiers ignorés de git compris. Ils y étaient avant de commencer, et sans aucun fichier
    ignoré, « main » l'a vérifié ; le reste du dossier n'est pas touché."""
    git(registre, 'reset', '-q', '--', 'wiki', 'atelier')
    git(registre, 'checkout', '-q', '--', 'wiki', 'atelier')
    git(registre, 'clean', '-fdqx', '--', 'wiki', 'atelier')


MODIFIE = 'query($qui:String!,$quoi:String!,$n:Int!){repository(owner:$qui,name:$quoi){issue(number:$n){lastEditedAt}}}'


def change_le(depot, ticket, suite, demander):
    """La dernière fois que ce texte a changé : celui du ticket, ou le commentaire qui porte sa suite. L'autre interface du site ne donne que « updated_at », qui bouge à chaque commentaire."""
    qui, quoi = depot.split('/')
    modifie = demander('graphql', '-f', 'query=' + MODIFIE, '-f', 'qui=' + qui, '-f', 'quoi=' + quoi, '-F', 'n=%d' % int(ticket['number']))['data']['repository']['issue']['lastEditedAt']
    return max(ticket['created_at'], modifie or '', *((suite['created_at'], suite['updated_at']) if suite else ()))


def permis(chemin, forme):
    """Ce qu'une personne a écrit dans une de nos listes de « main » : un numéro par ligne, puis pourquoi. Une ligne sans raison ne compte pas."""
    if not os.path.exists(chemin):
        return set()
    with open(chemin, encoding='utf-8') as f:
        return set(re.findall(r'(?m)^%s(?=[ \t]+\S)' % forme, f.read()))


class SujetsRetenus(RuntimeError):
    """Suivre « main » changerait la liste des sujets, et aucune personne ne l'a accepté."""


def bougent(registre):
    """Les sujets qui, dans le dossier du registre, entrent dans la liste du dernier commit (« y entrerait ») ou en sortent, et qu'aucune personne n'a nommés dans « juge/sujets.txt ». Une page seulement
    redite n'entre ni ne sort."""
    git(registre, 'add', '-A', '--', 'wiki', 'atelier')
    vus = re.findall(r'(?m)^([AD])\t.*/(prob-%s)\.md$' % W.SIGNES, git(registre, 'diff', '--cached', '--name-status', '--no-renames', '--diff-filter=AD', '--', 'wiki/' + W.LISTE))
    nommes = permis(SUJETS, 'prob-%s' % W.SIGNES)
    return ['%s (%s)' % (i, 'y entrerait' if x == 'A' else 'en sortirait') for x, i in sorted(vus, key=lambda v: v[1]) if i not in nommes]


def l_outil_en_ferait_bouger(registre):
    """Les sujets que l'outil qui tourne ici, celui de « main », déplacerait dans un registre qui n'a pas suivi « main ». Le registre est rendu tel qu'il était."""
    try:
        J.echec(os.path.join(registre, 'wiki'))
        return bougent(registre)
    finally:
        defaire(registre)


def suivre(registre, commit):
    """Le registre prend tout ce que « main » a en dehors des pages, et rien d'autre ; « .github » reste dans « main », la machine n'a pas le droit d'y toucher. Rend le nouveau commit, ou ''.
    Un sujet n'entre dans la liste ni n'en sort ainsi que si une personne l'a nommé dans « juge/sujets.txt »."""
    git(registre, 'fetch', '-q', 'origin', commit)
    git(registre, 'checkout', '-q', '--no-overlay', commit, '--', '.', *(':!' + x for x in (*LES_SIENS, '.github')))
    try:
        if not git(registre, 'diff', '--cached', '--name-only'):
            return ''
        quoi, dit = J.echec(os.path.join(registre, 'wiki'))                                                  # un outil neuf peut écrire les listes autrement
        if quoi:
            raise RuntimeError('avec l\'outil de ce commit, %s échoue sur le registre : %s' % (quoi, ' ; '.join(dit)[:500]))
        bouge = bougent(registre)
        if bouge:                                                                                             # un outil mesuré, un compte de confiance de plus, une règle changée : aucun ticket ne le montrait à personne
            raise SujetsRetenus('suivre ce commit changerait la liste des sujets, et aucune personne ne l\'a accepté : %s. Le registre reste où il est. Les relire, puis écrire dans juge/sujets.txt, sur « main », '
                                'une ligne par sujet : son identifiant, une espace, pourquoi' % ', '.join(bouge))
        git(registre, 'commit', '-q', '-m', 'Suit main %s' % commit[:12])
        return git(registre, 'rev-parse', 'HEAD')
    except Exception:
        git(registre, 'reset', '-q', '--hard')
        raise


def intrus(depot, demander=J.gh):
    """Qui, à part la machine, a écrit dans la branche du registre. Le site le note lui-même : le nom écrit dans un commit, lui, se choisit."""
    repares = permis(REPARATIONS, '[0-9a-f]{40}')
    lignes = demander('repos/%s/activity?ref=refs/heads/%s&per_page=100' % (depot, BRANCHE), '--paginate')
    return ['%s, le %s : %s, commit %s' % ((x.get('actor') or {}).get('login') or 'un compte inconnu', x.get('timestamp'), x.get('activity_type'), x.get('after')) for x in lignes
            if (x.get('actor') or {}).get('login') != J.MACHINE[0] and x.get('activity_type') != 'branch_creation' and x.get('after') not in repares]


def lire_github(depot, demander=J.gh, premier=0):
    """(tickets, avis). Les tickets ouverts qui sont des dépôts et portent l'accord d'une personne qui peut écrire, ou, d'un compte de confiance, un verdict qui annonce que la machine l'inscrira seule.
    Celui qui a lancé ce passage d'abord, puis ceux des comptes de confiance. Le droit d'écrire se demande au site, pour chaque auteur d'accord : le champ « author_association » d'un commentaire dit un lien avec le dépôt, pas un droit. Le site ne répond pas ? Alors cette personne n'a rien accepté, et le passage le dit."""
    lus, avis, droits, reste = [], [], {}, [DEMANDES]

    def sur(t):                                               # un ticket mal formé n'est à personne : il passe après les autres, et tombe dans le filet
        qui = t.get('user') if isinstance(t, dict) else None
        return isinstance(qui, dict) and J.sur_ici(qui.get('id'))

    def lire(*adresse):
        if not reste[0]:
            raise RuntimeError('assez de demandes pour ce passage (%d)' % DEMANDES)
        reste[0] -= 1
        return demander(*adresse)

    def droit(qui):
        if qui not in droits:
            try:
                droits[qui] = lire('repos/%s/collaborators/%s/permission' % (depot, qui)).get('permission')
            except Exception as e:                            # un inconnu n'est pas collaborateur ; il ne doit pas arrêter les autres dépôts
                droits[qui] = None
                if '404' not in str(e):
                    avis.append('le droit de %s n\'est pas connu (%s) : son accord ne compte pas pour ce passage' % (qui, str(e)[:200]))
        return droits[qui]

    def un(t):
        if t.get('state', 'open') != 'open' or 'pull_request' in t or not J.est_depot(t.get('body')) or not t.get('comments'):
            return
        qui, bruts = t.get('user') or {}, J.tous(lire, 'repos/%s/issues/%d/comments' % (depot, int(t['number'])))
        commentaires = [c for c in map(J.aplatir, bruts) if (c['user'], c['type']) == J.MACHINE or re.match(r'\s*/admettre ', c['body']) and re.fullmatch(r'[A-Za-z0-9-]{1,39}', c['user'])]
        for c in commentaires:
            if (c['user'], c['type']) != J.MACHINE:
                c['permission'] = droit(c['user'])
        if any(c['permission'] in PEUT for c in commentaires) or sur(t) and J.promise(J.dernier_verdict(commentaires)[2]):
            suite = J.la_suite(t['body'], qui.get('login'), bruts)
            lus.append({'number': t['number'], 'user': qui.get('login'), 'user_id': qui.get('id'), 'body': t['body'], 'suite': suite['body'] if suite else '', 'comments': commentaires,
                        'change_le': change_le(depot, t, suite, lire)})                                     # demandé après avoir lu le texte : ce qui change entre les deux se voit

    def essayer(numero, faire):
        try:
            return faire()
        except Exception as e:                                # une panne du site, ou un ticket que personne n'avait prévu : on saute, et on le dit
            avis.append('%s : pas lu (%s)' % (numero, str(e)[:200]))
    if premier:
        essayer('ticket %d' % premier, lambda: un(demander('repos/%s/issues/%d' % (depot, premier))))
    liste = essayer('la liste des tickets', lambda: J.tous(lire, 'repos/%s/issues?state=open&sort=updated&direction=desc' % depot, PAGES)) or []
    if len(liste) >= PAGES * 100:
        avis.append('plus de %d tickets ouverts : les plus anciens ne sont pas regardés' % (PAGES * 100))
    for t in sorted(liste, key=lambda t: not sur(t)):         # une foule de tickets vides ne cache pas les leurs
        numero = t.get('number') if isinstance(t, dict) else '?'
        if numero != premier:
            essayer('ticket %s' % numero, lambda: un(t))
    return lus, avis


def repondre(depot, reponses):
    """Après l'envoi du registre : une réponse par ticket, sauf si elle est déjà donnée, et le ticket inscrit se ferme. -> combien ont échoué ; une seule n'arrête pas les autres."""
    rates = 0
    for x in reponses:
        for a in (*([['issue', 'comment', str(int(x['number'])), '--repo', depot, '--body-file', '-']] if x['dit'] else []), *([['issue', 'close', str(int(x['number'])), '--repo', depot]] if x['etat'] == 'inscrit' else [])):
            try:
                fait = subprocess.run(['gh', *a], input=x['dit'].encode('utf-8'), capture_output=True, timeout=60)
                rate = fait.stderr.decode('utf-8', 'replace').strip()[:200] if fait.returncode else ''
            except (OSError, subprocess.TimeoutExpired) as e:
                fait, rate = None, str(e)[:200]
            if fait is None or fait.returncode:
                print('ticket %s : « gh issue %s » a échoué : %s' % (x['number'], a[1], rate))
                rates += 1
                break                                         # le ticket reste ouvert : le prochain passage refera ce qui manque, la réponse ou la fermeture
    return rates


def passer(tickets, registre, fin=None):
    """({numéro: (état, phrase)}, code). Un dépôt refusé est essayé une seconde fois si un autre est entré après lui : il l'attendait peut-être. fin : l'heure (time.monotonic) après laquelle aucun ticket ne
    commence ; le premier où il y a quelque chose à faire passe toujours, les autres attendent le passage suivant. Un ticket où il n'y a rien à faire (« attend ») ne prend pas cette place : le plus vieux l'aurait prise à chaque fois. Un dépôt accepté par une personne puis refusé, lui, la prend encore."""
    faits, code = {}, 0
    for tour in (1, 2):
        entres = 0
        for t in tickets if tour == 1 else [t for t in tickets if faits[t['number']][0] == 'refuse']:
            if fin is not None and time.monotonic() > fin and any(etat != 'attend' for etat, _ in faits.values()):
                print('le temps de ce passage est dépensé : la suite au prochain')
                return faits, code
            try:
                etat, dit = inscrire(t, registre)
            except Exception as e:                            # quoi qu'il arrive à un ticket, les autres passent
                etat, dit, code = 'panne', 'Une panne a empêché l\'inscription. Rien n\'est inscrit : une personne doit regarder pourquoi.', 1
                print('ticket %s : %s : %s' % (t['number'], type(e).__name__, e))
                try:
                    defaire(registre)
                except Exception as e:                        # le registre n'est plus sûr : on s'arrête là, ce qui est déjà enregistré est bon
                    print('le registre ne revient pas en arrière (%s) : passage arrêté' % e)
                    faits[t['number']] = etat, dit
                    return faits, 1
            faits[t['number']] = etat, dit
            entres += etat == 'inscrit' and not dit.startswith(RIEN)
            print('ticket %s : %s' % (t['number'], etat))
        if not entres:
            break
    return faits, code


def ecrire_reponses(chemin, reponses):
    with open(chemin, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(reponses, f, ensure_ascii=False, indent=1)


def main(arguments=None):
    debut = time.monotonic()
    a = argparse.ArgumentParser(prog='inscrire.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--tickets')
    a.add_argument('--github', metavar='PROPRIETAIRE/DEPOT')
    a.add_argument('--premier', type=int, default=0, metavar='NUMERO')
    a.add_argument('--registre')
    a.add_argument('--suivre', metavar='COMMIT')
    a.add_argument('--reponses')
    a.add_argument('--repondre', action='store_true', help='avec --github et --reponses : écrit ces réponses sur les tickets, une fois le registre envoyé')
    o = a.parse_args(arguments)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if o.repondre and o.github and o.reponses:
        with open(o.reponses, encoding='utf-8') as f:
            return int(bool(repondre(o.github, json.load(f))))
    if bool(o.tickets) == bool(o.github) or not o.registre or o.repondre:
        a.error('donner --registre, et --tickets ou --github')
    if o.tickets:
        with open(o.tickets, encoding='utf-8') as f:
            tickets = json.load(f)
        avis = []
    reponses, retenu = [], ''
    if o.reponses:                                            # jamais les réponses d'un passage d'avant
        ecrire_reponses(o.reponses, reponses)
    if o.github:
        autres = intrus(o.github)
        if autres:
            print('quelqu\'un d\'autre que la machine a écrit dans la branche « %s » : rien n\'est fait' % BRANCHE)
            print('\n'.join('  ' + x for x in autres))
            return 1
        tickets, avis = lire_github(o.github, premier=o.premier)
        for x in avis:
            print(x)
    if git(o.registre, 'status', '--porcelain', '--', 'wiki', 'atelier'):
        print('le registre a des changements pas enregistrés : rien n\'est fait')
        return 1
    if ignores(o.registre):
        print('le registre a des fichiers que git ignore (%s) : rien n\'est fait ; les ranger ailleurs, ou partir d\'un clone neuf' % ', '.join(ignores(o.registre)[:5]))
        return 1
    if o.suivre:
        try:
            print('registre au niveau de main : %s' % (suivre(o.registre, o.suivre) or 'il y était déjà'))
        except SujetsRetenus as e:                            # les tickets n'ont pas à attendre qu'une personne écrive cette ligne ; l'exécution finit rouge
            retenu = str(e)
            print(retenu)
            seul = l_outil_en_ferait_bouger(o.registre)
            if seul:                                          # l'outil de « main » range déjà autrement : le premier ticket inscrit emporterait ces sujets dans son commit, et personne ne l'aurait lu
                print('aucun ticket n\'est traité : l\'outil de « main » déplacerait lui-même %s au premier dépôt inscrit. Les accords restent valables' % ', '.join(seul))
                return 1
    fautes = J.registre_en_faute(o.registre) if tickets else []
    if fautes:                                                # les accords restent valables : un passage après la réparation les prendra
        print('le registre est déjà en faute : rien n\'est fait, aucun ticket n\'y est pour rien')
        print('\n'.join('  ' + x for x in fautes[:20]))
        return 1
    tickets = sorted(tickets, key=lambda t: (t['number'] != o.premier, t['number']))
    faits, code = passer(tickets, o.registre, debut + TEMPS)
    for t in tickets:
        etat, dit = faits.get(t['number'], ('attend', ''))
        deja = deja_dit(t, etat)
        if dit and (etat == 'inscrit' or not deja):           # « inscrit », déjà dit, et le ticket est encore ouvert : la fermeture avait échoué, il ne reste qu'elle à refaire
            reponses.append({'number': t['number'], 'etat': etat, 'dit': '' if deja else REPONSE % (etat.replace(' ', '-'), J.empreinte(J.entier(t))) + '\n' + dit})
    if o.reponses:
        ecrire_reponses(o.reponses, reponses)
    if retenu:
        print('registre pas au niveau de main : ' + retenu)
    return code or int(bool(avis or retenu))


if __name__ == '__main__':
    sys.exit(main())

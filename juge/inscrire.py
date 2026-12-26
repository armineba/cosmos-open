# -*- coding: utf-8 -*-
"""Inscrire : ce qu'une personne a accepté entre dans le registre. Ne croit ni le ticket, ni le juge : refait seul tout le contrôle de forme, et n'exécute rien de ce qu'il lit.

    python juge/inscrire.py --tickets tickets.json --registre DOSSIER        à la main, sur des tickets fabriqués
    python juge/inscrire.py --github PROPRIETAIRE/DEPOT --registre DOSSIER   sur GitHub : lit les tickets ouverts avec « gh »
    … --premier NUMERO                                                      ce ticket-là d'abord : celui qui vient d'être accepté ne dépend pas de la file des autres
    … --reponses reponses.json                                              ce qu'il faut répondre, ticket par ticket
    … --suivre COMMIT                                                       d'abord, mettre l'outil et les consignes du registre au niveau de ce commit de « main »

Un accord est un commentaire qui contient une seule ligne, « /admettre » et l'empreinte entière du texte jugé. Il vaut si :
  - son auteur a le droit d'écrire dans le dépôt, demandé au site à ce moment-là, et le commentaire n'a pas été modifié ;
  - le dernier verdict de la machine de contrôle sur ce ticket donne cette empreinte, n'a pas été modifié, et vient avant l'accord : un auteur peut imiter un verdict, pas le compte de la machine ;
  - ce verdict dit tout ce que l'inscription change dans le wiki : si un autre dépôt est entré depuis et que celui-ci en fait maintenant plus, il faut un nouveau contrôle ;
  - le texte du ticket, avec sa suite s'il en a une, est encore celui-là. Il est lu une seule fois : ce qui est contrôlé est ce qui est écrit ;
  - ce texte n'a pas été modifié depuis ce verdict, même pour revenir au même. Sinon un auteur montrait un autre texte le temps de l'accord, puis remettait le premier. Le site en garde la date ;
  - ce verdict dit de chaque calcul qu'il a été refait, et le compte qui dépose n'a pas déjà donné sa voix sur le même sujet ;
  - s'il porte un lot de couples, le compte qui dépose est un compte de confiance. Lui aussi attend un accord, et rien n'empêche que ce soit le sien :
    un compte de confiance qui a le droit d'écrire dans le dépôt peut faire entrer un lot à lui seul, comme il le peut d'une page.

Chaque passage traite d'abord le ticket qui l'a lancé, puis les autres tickets acceptés, du plus ancien au plus récent : si une exécution se perd, la suivante fait son travail, et il y en a une toutes les six heures. Un ticket
illisible est sauté et nommé, il n'arrête pas les autres. Chaque dépôt fait un commit à part dans le registre ; l'envoi du registre se fait ailleurs.

Le registre est une branche où seule cette machine écrit. Elle porte tout le dépôt, pour qu'un seul clone suffise : l'outil et les consignes viennent de « main », par --suivre ; les pages ne viennent
que d'ici. Sur GitHub, chaque passage demande d'abord qui a écrit dans cette branche. Quelqu'un d'autre ? Rien n'est inscrit, l'exécution finit rouge, et une personne regarde.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

import juger as J

W = J.W
PEUT = ('admin', 'write')
DEMANDES = 300                                                # au site, par passage : il en permet 1 000 par heure ; une file de tickets vides ne doit pas tout prendre
PAGES = 5                                                     # 500 tickets, les derniers changés d'abord
BRANCHE = 'registre'
LES_SIENS = ('atelier', 'wiki/problematiques', 'wiki/suivi', 'wiki/INDEX.md', 'wiki/index.json')               # ce que seule l'inscription change ; tout le reste vient de « main »
REPARATIONS = os.path.join(J.ICI, 'reparations.txt')          # les commits qu'une personne a mis à la main dans le registre, après une panne : un numéro entier par ligne, puis pourquoi
RIEN = 'Tout était déjà là : rien à ajouter.'
REPONSE = '<!-- cosmos-inscription v1 %s %s -->'              # en tête de nos réponses : la même ne se donne pas deux fois


def accords(ticket):
    """[(empreinte, personne, rang du commentaire)] des accords donnés par qui en a le droit, du plus ancien au plus récent."""
    r = []
    for i, c in enumerate(ticket.get('comments') or []):
        m = re.fullmatch(r'/admettre ([0-9a-f]{64})', (c.get('body') or '').strip())
        if m and c.get('permission') in PEUT and J.intact(c):
            r.append((m.group(1), c.get('user') or '?', i))
    return r


def git(d, *a):
    r = subprocess.run(['git', *a], cwd=d, capture_output=True, timeout=300)
    if r.returncode:
        raise RuntimeError('git %s : %s' % (a[0], r.stderr.decode('utf-8', 'replace').strip()))
    return r.stdout.decode('utf-8', 'replace').strip()


def inscrire(ticket, registre):
    """(état, phrase) : 'inscrit', 'refuse', 'attend' (aucun accord qui vaille), 'change' (le texte n'est plus celui de l'accord), 'sans verdict'."""
    texte = J.entier(ticket)
    if not J.est_depot(texte):
        return 'attend', ''
    donnes = accords(ticket)
    if not donnes:
        return 'attend', ''
    vrai = J.empreinte(texte)
    rang, juge, verdict = J.dernier_verdict(ticket.get('comments'))
    par = next((p for e, p, _ in donnes if e == vrai), None)
    if par is None:
        return 'change', 'Le texte de ce ticket a changé depuis l\'accord. Rien n\'est inscrit : il faut un accord sur le texte d\'aujourd\'hui.'
    if juge != vrai:
        return 'sans verdict', 'Un accord a été donné, mais le dernier verdict de la machine de contrôle sur ce ticket ne propose pas d\'accord sur ce texte. Rien n\'est inscrit. Un verdict écrit par quelqu\'un d\'autre ne compte pas.'
    par, ou = next(((p, x) for e, p, x in donnes if e == vrai and x > rang), (None, 0))
    if par is None:
        return 'a relire', 'Un nouveau verdict est arrivé après l\'accord. Rien n\'est inscrit : le relire, puis recopier sa ligne.'
    if not (ticket.get('change_le') or '9') < ticket['comments'][rang]['created_at']:                       # pas de date, ou la même seconde : on ne sait pas ce que la personne a lu
        return 'modifie', 'Le texte de ce ticket a été modifié après le dernier verdict, même s\'il est revenu au même. L\'accord ne vaut plus, et rien n\'est inscrit : il faut un nouveau contrôle, puis un nouvel ' \
                          'accord. Pour un nouveau contrôle, ferme ce ticket puis rouvre-le, sans toucher à son texte.'
    if not J.compte_de(ticket):
        return 'refuse', 'Accepté, mais ' + J.SANS_COMPTE
    fichiers, faute = W.ouvrir_colis(J.normal(texte))
    refaits = sorted(J.calculs(fichiers))
    if not faute and set(refaits) - set(re.findall(J.REFAIT, verdict)):                                     # le registre n'écrit « rejeu » que si le verdict le dit
        return 'sans verdict', 'Un accord a été donné, mais le verdict de la machine ne dit pas que chaque calcul a été refait. Rien n\'est inscrit. ' + J.RELANCE
    wiki = os.path.join(registre, 'wiki')
    avant = W.Wiki(wiki)
    fautes = [faute] if faute else J.compte_refuse(wiki, fichiers, J.compte_de(ticket))
    ecrits, fautes = ([], fautes) if fautes else W.poser(avant, fichiers)
    if not fautes:
        fautes = J.voix_en_trop(W.Wiki(wiki), ecrits, J.compte_de(ticket))                                  # refait ici : un autre ticket du même compte a pu entrer depuis le verdict
        if fautes:
            defaire(registre)
    if fautes:
        return 'refuse', 'Accepté, mais le dépôt ne peut pas entrer : ' + ' ; '.join(J.cite(f, 300) for f in fautes[:3])
    if not ecrits:
        return 'inscrit', RIEN
    noms = J.ranges(fichiers, ecrits)
    refaits = [x for x in refaits if x + '.md' in noms]
    ligne = {'ticket': ticket.get('number'), 'compte': ticket.get('user'), 'compte_id': ticket.get('user_id'), 'accepte_par': par, 'accepte_par_id': ticket['comments'][ou].get('user_id'),
             **dict(zip(('le', 'heure'), datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M').split())),
             'empreinte': vrai, 'fichiers': noms, **({'rejeu': 'déclaré par la machine de contrôle', 'tentatives': refaits} if refaits else {})}
    J.noter(wiki, ligne)
    quoi, dit = J.echec(wiki)
    if quoi:
        raise RuntimeError('%s échoue : %s' % (quoi, ' ; '.join(dit)[:500]))
    w = W.Wiki(wiki)
    sujets = sorted({W.sujet_de(w, p) for g in W.GENRES for p in w.pages[g] if os.path.basename(p.chemin) in fichiers})
    dits = [J.devenir(*x) for x in J.effets(avant, w, sujets)] + J.deja_connus(avant, fichiers)
    tus = [x for x in dits if x not in verdict]                                                           # quatre dépôts jugés ensemble : aucun verdict ne pouvait dire ce que fait le dernier ; ni, de deux lots, qu'ils portent les mêmes couples
    if tus:
        defaire(registre)
        return 'effet change', 'Un accord a été donné, mais un autre dépôt est entré depuis le verdict, et celui-ci fait maintenant autre chose que ce que le verdict disait : %s. Rien n\'est inscrit. %s' \
                               % (' ; '.join(x.rstrip('.') for x in tus), J.RELANCE)
    git(registre, 'add', '-A', '--', 'wiki', 'atelier')
    if ignores(registre):                                                                                  # bon ici, faux dans tout clone : personne ne le verrait avant le dépôt suivant
        raise RuntimeError('git laisse de côté %s : un « .gitignore » l\'écarte' % ', '.join(ignores(registre)[:5]))
    git(registre, 'commit', '-q', '-m', 'Ticket %d : %s' % (int(ticket.get('number') or 0), ', '.join(os.path.splitext(x)[0] for x in sorted(fichiers) if '/' not in x)[:180]))
    ou = {**{i: W.OU[w.prob[i].chemin.rsplit('/', 1)[0]] for i in sujets if i in w.prob}, **{x[:-5]: 'lot à relire' for x in fichiers if W.est_lot(x)}}
    return 'inscrit', 'Inscrit dans le registre. Merci.' + ''.join(' `%s` : %s.' % x for x in ou.items())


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


def suivre(registre, commit):
    """Le registre prend tout ce que « main » a en dehors des pages, et rien d'autre ; « .github » reste dans « main », la machine n'a pas le droit d'y toucher. Rend le nouveau commit, ou ''."""
    git(registre, 'fetch', '-q', 'origin', commit)
    git(registre, 'checkout', '-q', '--no-overlay', commit, '--', '.', *(':!' + x for x in (*LES_SIENS, '.github')))
    try:
        if not git(registre, 'diff', '--cached', '--name-only'):
            return ''
        quoi, dit = J.echec(os.path.join(registre, 'wiki'))                                                  # un outil neuf peut écrire les listes autrement
        if quoi:
            raise RuntimeError('avec l\'outil de ce commit, %s échoue sur le registre : %s' % (quoi, ' ; '.join(dit)[:500]))
        git(registre, 'add', '-A', '--', 'wiki', 'atelier')
        git(registre, 'commit', '-q', '-m', 'Suit main %s' % commit[:12])
        return git(registre, 'rev-parse', 'HEAD')
    except Exception:
        git(registre, 'reset', '-q', '--hard')
        raise


def intrus(depot, demander=J.gh):
    """Qui, à part la machine, a écrit dans la branche du registre. Le site le note lui-même : le nom écrit dans un commit, lui, se choisit."""
    permis = set()
    if os.path.exists(REPARATIONS):
        with open(REPARATIONS, encoding='utf-8') as f:
            permis = set(re.findall(r'(?m)^[0-9a-f]{40}(?=[ \t]+\S)', f.read()))
    lignes = demander('repos/%s/activity?ref=refs/heads/%s&per_page=100' % (depot, BRANCHE), '--paginate')
    return ['%s, le %s : %s, commit %s' % ((x.get('actor') or {}).get('login') or 'un compte inconnu', x.get('timestamp'), x.get('activity_type'), x.get('after')) for x in lignes
            if (x.get('actor') or {}).get('login') != J.MACHINE[0] and x.get('activity_type') != 'branch_creation' and x.get('after') not in permis]


def lire_github(depot, demander=J.gh, premier=0):
    """(tickets, avis). Les tickets ouverts qui sont des dépôts et portent l'accord d'une personne qui peut écrire ; celui qui a lancé ce passage d'abord. Ce droit se demande au site, pour
    chaque auteur d'accord : le champ « author_association » d'un commentaire dit un lien avec le dépôt, pas un droit. Le site ne répond pas ? Alors cette personne n'a rien accepté, et le passage le dit."""
    lus, avis, droits, reste = [], [], {}, [DEMANDES]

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
        if any(c['permission'] in PEUT for c in commentaires):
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
    for t in liste:
        if t.get('number') != premier:
            essayer('ticket %s' % t.get('number'), lambda: un(t))
    return lus, avis


def repondre(depot, reponses):
    """Après l'envoi du registre : une réponse par ticket, et le ticket inscrit se ferme. -> combien ont échoué ; une seule n'arrête pas les autres."""
    rates = 0
    for x in reponses:
        for a in (['issue', 'comment', str(int(x['number'])), '--repo', depot, '--body-file', '-'], *([['issue', 'close', str(int(x['number'])), '--repo', depot]] if x['etat'] == 'inscrit' else [])):
            try:
                fait = subprocess.run(['gh', *a], input=x['dit'].encode('utf-8'), capture_output=True, timeout=60)
                rate = fait.stderr.decode('utf-8', 'replace').strip()[:200] if fait.returncode else ''
            except (OSError, subprocess.TimeoutExpired) as e:
                fait, rate = None, str(e)[:200]
            if fait is None or fait.returncode:
                print('ticket %s : « gh issue %s » a échoué : %s' % (x['number'], a[1], rate))
                rates += 1
                break                                         # sans réponse, le ticket reste ouvert : le prochain passage la redonnera
    return rates


def passer(tickets, registre):
    """({numéro: (état, phrase)}, code). Un dépôt refusé est essayé une seconde fois si un autre est entré après lui : il l'attendait peut-être."""
    faits, code = {}, 0
    for tour in (1, 2):
        entres = 0
        for t in tickets if tour == 1 else [t for t in tickets if faits[t['number']][0] == 'refuse']:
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
            entres += etat == 'inscrit' and dit != RIEN
            print('ticket %s : %s' % (t['number'], etat))
        if not entres:
            break
    return faits, code


def ecrire_reponses(chemin, reponses):
    with open(chemin, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(reponses, f, ensure_ascii=False, indent=1)


def main(arguments=None):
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
    reponses = []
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
        print('registre au niveau de main : %s' % (suivre(o.registre, o.suivre) or 'il y était déjà'))
    fautes = J.registre_en_faute(o.registre) if tickets else []
    if fautes:                                                # les accords restent valables : un passage après la réparation les prendra
        print('le registre est déjà en faute : rien n\'est fait, aucun ticket n\'y est pour rien')
        print('\n'.join('  ' + x for x in fautes[:20]))
        return 1
    tickets = sorted(tickets, key=lambda t: (t['number'] != o.premier, t['number']))
    faits, code = passer(tickets, o.registre)
    for t in tickets:
        etat, dit = faits.get(t['number'], ('attend', ''))
        marque = REPONSE % (etat.replace(' ', '-'), J.empreinte(J.entier(t)))
        if dit and not any(J.de_la_machine(c) and c['body'].startswith(marque) for c in t.get('comments') or []):
            reponses.append({'number': t['number'], 'etat': etat, 'dit': marque + '\n' + dit})
    if o.reponses:
        ecrire_reponses(o.reponses, reponses)
    return code or int(bool(avis))


if __name__ == '__main__':
    sys.exit(main())

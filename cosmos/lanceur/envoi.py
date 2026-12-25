# -*- coding: utf-8 -*-
"""Du travail déposé sur cette machine à un ticket public : « wiki.py envoyer » prépare les textes, la personne les relit, puis décide.

  preparer(depot, nom)          les colis prêts, et ce qui reste ici avec la raison, en français et par son code ; n'envoie rien
  deposer(colis, vers, …)       un colis : un ticket, par l'outil « gh » de la personne, avec sa connexion à elle ; il lit le texte sur son entrée, pas dans un fichier
Sans « gh », la page ouvre le formulaire du site dans le navigateur, et la personne colle le texte.
"""
import os
import re
import subprocess

import agents
import conduite
import droits
import session

COMMANDE = re.compile(r'^  gh issue create --repo \S+ --title "(Wiki : [\w ,-]{1,200})" --body-file "(brouillon/colis/(colis-[0-9a-f]{4,64})\.md)"$')
RESTE = re.compile(r'^reste sur ta machine : ((?:prob|lot)-%s)(?:, \S+)? : (.{1,400})' % droits.SIGNES)      # un sujet, et parfois ce qui a été écrit dessus
REFUSE = re.compile(r'^Wiki : [\w ,-]{1,200}, ((?:prob|lot)-%s) : (.{1,400})' % droits.SIGNES)                    # un colis que l'outil n'a pas voulu faire


_FAIRE = r'(?:.*?« (wiki\.py [^»]+) »)?'                          # la commande que l'outil conseille, s'il en donne une
RAISONS = (('connue', r'(?:\S+ : )?(déjà connue|en cours ailleurs), d\'après ([^\s;]+)'),      # pourquoi un travail reste ici, tel que le dit wiki.py -> un code (conduite.code_de)
           ('seul_local', r'seul un modèle local l\'a jugée, dans ([^\s,]+)' + _FAIRE),
           ('pas_controlee', r'pas encore contrôlée' + _FAIRE),
           ('verdict', r'verdict « ([^»]+) »'),
           ('autre_question', r'il ne porte pas sur la question'),
           ('large', r'la question est trop large' + _FAIRE),
           ('bases', r'aucune base n\'a répondu'),
           ('web', r'il manque ta propre recherche sur le web'),
           ('familles', r'il manque la ligne « familles cherchées'),
           ('pas_cherche', r'pas encore cherché : (.+)'),
           ('preuve', r'il manque la preuve'),
           ('perimee', r'sa date « à refaire le » est passée'),
           ('place', r'sa relecture ne tient pas dans un ticket'),
           ('en_faute', r'pas prêt, \d+ fichiers? en faute sur ta machine : (.+?)(?: ; |$)'),
           ('voix', r'pas prêt, le dépôt le refuserait'),
           ('trop_gros', r'.+ ; alléger ce qui est joint'),
           ('bientot', r'\S+ : deux contrôles, une relecture et'),
           ('suspendu', r'\S+ : sujet suspendu' + _FAIRE),
           ('a_refaire', r'\S+ : pas encore un sujet du wiki ; tout est là, sauf'),
           ('pas_sujet', r'\S+ : pas (?:encore )?un sujet du wiki' + _FAIRE))


CALCUL = re.compile(r'\b(tentative|rejeu)\b')                   # dans le titre d'un colis : il porte peut-être un calcul


class Envoi(RuntimeError):
    pass


def preparer(depot, nom=None):
    """nom : ce que la personne a coché pour le tableau de la communauté, « oui », « non » ou rien."""
    ici = os.path.join(depot, 'wiki')
    env = dict(conduite.au_tableau(conduite.sans_python(os.environ), nom), LC_ALL='C', PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1')      # LC_ALL : git parle anglais (maj.panne)
    try:
        r = subprocess.run([agents.python(), os.path.join('outils', 'wiki.py'), 'envoyer'], cwd=ici, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, **agents._SANS_FENETRE)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Envoi(type(e).__name__)
    lignes = r.stdout.decode('utf-8', 'replace').splitlines()
    colis, restent = [], [dict(id=m[1], pourquoi=m[2], **conduite.code_de(m[2], RAISONS)) for l in lignes for m in [RESTE.match(l) or REFUSE.match(l)] if m]
    W = session.wiki(depot)
    for m in filter(None, map(COMMANDE.match, lignes)):
        textes = []
        for f in (m[2], m[2][:-3] + '-suite.md'):
            if os.path.isfile(os.path.join(ici, f)):
                with open(os.path.join(ici, f), encoding='utf-8', newline='') as x:
                    textes.append(x.read())
        fichiers, faute = W.ouvrir_colis('\n'.join(textes))
        if faute or m[3] != 'colis-' + W.empreinte('\n'.join(textes)):      # le nom d'un colis est l'empreinte de son texte : quelqu'un a retouché celui-ci depuis
            restent.append({'id': m[1].rsplit(', ', 1)[-1], 'pourquoi': 'le texte prêt à partir a été changé après coup. Mets de côté wiki/%s, puis recommence.' % m[2], 'code': 'retouche', 'mots': [m[2]]})
            continue
        colis.append({'nom': m[3], 'titre': m[1], 'textes': textes, 'fichiers': [[n, len(x.encode('utf-8'))] for n, x in sorted(fichiers.items())]})
    if not colis and not restent and 'rien à envoyer' not in lignes:
        raise Envoi(next((l for l in lignes if l.startswith('rien n\'est prêt')), '') or 'réponse inattendue')
    return colis, restent


def calcule(W, colis):
    """Ce colis porte-t-il un calcul, une réponse ou la vérification d'une réponse ? La relecture d'un contrôle s'appelle « rejeu » elle aussi, et n'est faite que de lectures : seul le texte
    les distingue. Au moindre doute, oui."""
    if not CALCUL.search(colis['titre']):
        return False
    fichiers, faute = W.ouvrir_colis('\n'.join(colis['textes']))
    if faute or 'tentative' in colis['titre'] or any(n.startswith(('tent-', 'code-')) for n in fichiers):
        return True
    rejeux = [W.lire('rejeu', x, n) for n, x in fichiers.items() if n.startswith('rejeu-')]
    return not rejeux or any(p.fautes or not re.fullmatch('controle-' + droits.SIGNES, p['fichier rejoué']) for p in rejeux)


def deposer(colis, vers, dossier):
    """L'adresse du ticket créé. Part le texte gardé en mémoire, celui que l'écran a montré : le disque a pu changer depuis. Un texte trop long a sa suite, en commentaire du même ticket ;
    si elle ne part pas, le ticket est retenu, et un nouvel essai n'envoie qu'elle."""
    la = agents.places('gh')
    if not la:
        raise Envoi('gh absent')
    if not colis.get('ticket'):
        code, texte = agents.demander([la[0], 'issue', 'create', '--repo', vers, '--title', colis['titre'], '--body-file', '-'], dossier, 60, entree=colis['textes'][0], jusqu_au_bout=True)
        m = re.search(r'https://github\.com/%s/issues/\d+' % re.escape(vers), texte, re.I)
        if code != 0 or not m:
            raise Envoi('gh a répondu %s' % code)
        colis['ticket'] = m[0]
    if len(colis['textes']) > 1:
        code, _ = agents.demander([la[0], 'issue', 'comment', colis['ticket'], '--body-file', '-'], dossier, 60, entree=colis['textes'][1], jusqu_au_bout=True)
        if code != 0:
            raise Envoi('suite non déposée : ' + colis['ticket'])
    return colis['ticket']

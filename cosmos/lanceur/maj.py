# -*- coding: utf-8 -*-
"""Mettre à jour cette copie du cosmos : un clic de la personne, à chaque fois. Rien n'est demandé à GitHub avant ce clic.

  regarder(depot, vers)     ce qui se dit sans réseau : d'où vient cette copie, et de quand elle est
  recevoir(depot, vers)     la mise à jour, par « wiki.py recevoir » : une avance simple, ou rien ; jamais de mélange, jamais de force

vers : le dépôt écrit dans edition.json, et lui seul. Son adresse est comparée avant, et git n'a droit qu'à « https » : ni un autre dépôt, ni un autre chemin. Il ne demande jamais de mot de passe.
"""
import os
import re
import subprocess

import agents
import conduite
import edition

ADRESSE, CHEMIN = 'https://github.com/%s', 'https'               # les essais y mettent un dossier de cette machine
SANS_OUTIL = re.compile(r'(?:wiki|atelier)/(?!outils/|consignes/).*|[^/]*\.md', re.S)       # les textes ; tout le reste compte comme un outil, et demande de relancer
DUREE = 1800                                                     # au-delà, on n'attend plus ; git n'est pas coupé : un mélange interrompu laisserait la copie à moitié changée


def _env():
    return dict(conduite.sans_python(os.environ), PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1', GIT_ALLOW_PROTOCOL=CHEMIN, GIT_TERMINAL_PROMPT='0', GIT_ASKPASS='', GCM_INTERACTIVE='never',
                GIT_HTTP_LOW_SPEED_LIMIT='1000', GIT_HTTP_LOW_SPEED_TIME='60')      # un site muet pendant une minute : git abandonne de lui-même


def _lancer(commande, dossier, duree):
    """(code de sortie, texte), ou (None, '')."""
    try:
        r = subprocess.run(commande, cwd=dossier, env=_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=duree, **agents._SANS_FENETRE)
    except (OSError, subprocess.TimeoutExpired):
        return None, ''
    return r.returncode, r.stdout.decode('utf-8', 'replace')


def _git(depot, *mots):
    """Ce que dit git de cette copie, ou None. Aucune de ces questions ne va en ligne."""
    g = agents.places('git')
    code, texte = _lancer([g[0], *mots], depot, 60) if g else (None, '')
    return texte.rstrip('\n') if code == 0 else None


def regarder(depot, vers):
    if not os.path.exists(os.path.join(depot, '.git')):          # un ZIP : ni mise à jour, ni envoi
        return {'phase': 'zip'}
    if not vers:
        return {'phase': 'sans'}
    t = _git(depot, 'log', '-1', '--format=%ct') or ''
    return {'phase': 'prete', 'vers': vers, 'du': int(t) if re.fullmatch('[0-9]{1,12}', t, re.ASCII) else None}


def recevoir(depot, vers):
    """{fichiers : combien ont changé, outils : est-ce que du code est venu}. Refus : rien n'est changé."""
    if not agents.places('git'):
        raise edition.Refus('sans_git')
    noms = (_git(depot, 'remote') or '').split()
    la = 'upstream' if 'upstream' in noms else 'origin'          # dans une copie de copie, le dépôt d'origine est « upstream » : c'est aussi la règle de wiki.py
    voulue = ADRESSE % vers
    if re.sub(r'(?:\.git)?/?$', '', _git(depot, 'remote', 'get-url', la) or '').lower() != voulue.lower():
        raise edition.Refus('autre', faire='git remote %s upstream %s' % ('set-url' if la == 'upstream' else 'add', voulue))
    avant = _git(depot, 'rev-parse', 'HEAD')
    code, texte = _lancer([agents.python(), os.path.join('outils', 'wiki.py'), 'recevoir', '--vers', la], os.path.join(depot, 'wiki'), DUREE)
    apres = _git(depot, 'rev-parse', 'HEAD')
    if avant and apres and avant != apres:
        bouges = [f for f in (_git(depot, 'diff', '--name-only', '--no-renames', '-z', avant, apres) or '\0?').split('\0') if f]      # si git ne le dit plus : on fait comme si du code était venu
        return {'fichiers': len(bouges), 'outils': any(not SANS_OUTIL.fullmatch(f) for f in bouges)}
    if code == 0 and avant:
        return {'fichiers': 0, 'outils': False}
    lignes = [x for x in texte.splitlines() if x.strip()]
    dit = lignes[-1] if lignes else ''
    if re.match(r'mise à jour impossible (?:\(git (?:fetch|ls-remote) :|: le dépôt « [^»]*» ne répond pas )', dit):
        raise edition.Refus('reseau', dit)
    if dit.startswith('mise à jour impossible (git merge :'):
        a_toi = [f for f in (_git(depot, 'diff', '--name-only', '-z', 'HEAD') or '').split('\0') if f and not SANS_OUTIL.fullmatch(f)]
        if a_toi:
            raise edition.Refus('a_toi', dit, a_toi=[f[:200] for f in a_toi[:5]])
    if dit.startswith('rien n\'est changé : ') or dit.endswith('mettre ta version de côté, puis relancer'):
        raise edition.Refus('refuse', phrases=[x[len('rien n\'est changé : '):][:400] if x.startswith('rien n\'est changé : ') else x[:400] for x in lignes[:5]])
    raise edition.Refus('inconnue', dit or 'réponse inattendue (%s)' % code)

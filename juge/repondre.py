# -*- coding: utf-8 -*-
"""Répondre : écrit le commentaire du juge. Se lance dans une tâche à part, qui a le droit d'écrire sur les tickets mais n'exécute rien de ce qu'elle reçoit.

    python juge/repondre.py --ticket ticket.json [--verdict verdict.json] > reponse.md
    python juge/repondre.py --gros EMPREINTE > reponse.md             ce dépôt ne passe pas d'une tâche à l'autre, même serré

Le verdict vient d'une machine qui a compilé le programme d'un inconnu : on n'en reprend que des phrases rendues inertes. La ligne « /admettre » n'est jamais reprise de lui : elle est
calculée ici, sur le texte même que la machine a reçu : le ticket et sa suite, lus une seule fois. Sans verdict (la machine est tombée, ou le temps est passé), la réponse le dit et ne propose aucun accord.
Pour un compte de confiance, on le croit quand il dit « la machine l'inscrira toute seule » : inscrire.py refait tout ce calcul, et n'inscrit pas ce qui n'en a pas le droit. Pour les autres, jamais.
"""
import argparse
import json
import re
import sys

import juger as J


def repondre(texte, verdict, deja=None, dernier=False):
    if verdict is None:
        return J.VERDICT + '\n' + J.JUGE % ('lu', J.empreinte(texte)) + '\n**Contrôle automatique : pas fini.** La machine s\'est arrêtée avant de répondre : programme trop long, ou panne. Rien n\'est accepté. ' + ('Pour recommencer, ouvre un nouveau ticket avec le même texte.' if dernier else J.RELANCE) + '\n'
    return J.dire(texte, J.inerte(verdict), deja, dernier)


def main(arguments=None):
    a = argparse.ArgumentParser(prog='repondre.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--ticket')
    a.add_argument('--gros')
    a.add_argument('--verdict')
    o = a.parse_args(arguments)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if re.fullmatch('[0-9a-f]{64}', o.gros or ''):
        print(J.VERDICT + '\n' + J.JUGE % ('refus', o.gros) + '\n**Contrôle automatique : ce dépôt ne peut pas entrer tel quel.** Même serré, son texte est trop gros pour la machine de contrôle. Ce ticket va être fermé et son '
              'texte retiré. Ton travail est resté sur ta machine, dans `wiki/brouillon/` : coupe-le en plusieurs dépôts.')
        return 0
    if not o.ticket:
        a.error('donner --ticket ou --gros')
    with open(o.ticket, encoding='utf-8') as f:
        ticket = json.load(f)
    texte = J.entier(ticket)
    if not J.est_depot(texte):
        return 3
    try:
        with open(o.verdict or '', 'rb') as f:
            verdict = json.loads(f.read(200000).decode('utf-8'))
    except (OSError, ValueError, RecursionError):
        verdict = None
    verdict = verdict if isinstance(verdict, dict) else None
    if verdict and not J.sur_ici(J.compte_de(ticket)):
        verdict['garde'] = None
    dit = repondre(texte, verdict, ticket.get('deja'), (ticket.get('combien') or 0) + 1 >= J.RELANCES)
    print(dit + ('' if J.juge_sur(dit)[1] else J.limite(ticket)), end='')                                     # un refus se ferme tout de suite
    return 0


if __name__ == '__main__':
    sys.exit(main())

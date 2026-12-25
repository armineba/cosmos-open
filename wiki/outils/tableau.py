# -*- coding: utf-8 -*-
"""Le tableau de la communauté : ce que chaque compte a fait avancer. Il se calcule d'après le registre, et rien d'autre.

    python outils/tableau.py                    l'affiche
    python outils/tableau.py --enregistrer      l'écrit dans atelier/tableau.json, avec un commit, s'il a changé : ce que fait la machine après chaque inscription

Depuis un programme :
    calculer(W, dossier)      le tableau de ce wiki ; W : l'outil, wiki.py, déjà chargé
    lire(octets)              un tableau venu d'ailleurs, ou None s'il n'a pas exactement cette forme

Rien ne lit ce tableau pour décider : ni le juge, ni « verifier », ni la porte, ni la liste de confiance. Deux copies du même registre donnent le même tableau, quels que soient le jour et la machine :
« ce mois » finit à la date du dernier dépôt entré, jamais à celle de l'horloge. Le format et les règles du compte sont dans FORMAT.md, « Le tableau de la communauté ».
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys

FORMAT, VERSION = 'cosmos-tableau', 1
COLONNES = ('réponses', 'démentis', 'sujets', 'contrôles')    # l'ordre des quatre nombres, dans « tout » et dans « mois »
PAS = ('question', 'contrôle', 'déjà fait', 'relecture', 'démenti cherché', 'contestation', 'réponse', 'calcul refait', 'plan', 'lot relu')
JOURS, SEMAINE = 30, 7
COMPTES, FIL, RELAIS, ETAPES, UNE_VOIX = 500, 30, 60, 12, 20  # au plus : le fichier reste petit, quoi qu'il entre
OCTETS = 300000
PAIRE = 3                                                     # démentis comptés, par mois, entre les deux mêmes comptes
REJOUER = 100                                                 # au-delà de tant de dépôts sur une question, on ne rejoue plus son histoire pas à pas
NOM = r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})'                    # un nom de compte du site
CLE, VISE, DATE, HEURE = '[0-9a-f]{16}', '(?:prob|lot)-(?:[0-9a-f]{10}|[0-9a-f]{32})', '[0-9]{4}-[0-9]{2}-[0-9]{2}', '(?:[01][0-9]|2[0-3]):[0-5][0-9]'
SANS_NOM = '../juge/sans_nom.json'                            # {"comptes": [123]} : jamais montrés avec leur nom, même s'ils l'ont demandé. Seul qui tient le dépôt le change, dans « main »
A_LA_MAIN = 0                                                 # une page d'avant les tickets : posée par qui tient le dépôt. Elle ne rapporte rien, mais elle a pu se tromper
ANCIEN = re.compile(r'\w+-[0-9a-f]{10}\.md')                  # leur nom : rien de neuf n'entre avec dix signes


def cle(compte):
    """De quoi se reconnaître soi-même, sans écrire le numéro. Ce n'est pas un secret : les numéros se devinent, et le journal du registre, public, nomme déjà chaque compte qui dépose."""
    return hashlib.sha256(('cosmos-tableau %d' % compte).encode()).hexdigest()[:16]


def nom_de(p):
    return p.chemin.rsplit('/', 1)[1]


def ouvrir(W, dossier):
    """Le wiki du registre, sans ce qui n'est que sur cette machine : ni brouillon, ni travail pas encore accepté. Le même calcul, chez quelqu'un qui a du travail en cours, donne donc le même tableau."""
    class Registre(W.Wiki):
        def _ranger(self, lieu, genres):
            if not lieu.startswith(W.LOCAL):
                super()._ranger(lieu, genres)

        def _comptes(self):
            entres = {n for j in W.journal(self.dossier) for n in j['fichiers']}
            for g in self.pages:
                self.pages[g] = [p for p in self.pages[g] if nom_de(p) in entres or ANCIEN.fullmatch(nom_de(p))]
            super()._comptes()
    return Registre(dossier)


def est_numero(x):
    return type(x) is int and x > 0


def accepte_seul(j):
    """Ce dépôt a-t-il été accepté par le compte qui l'a déposé ? Dans le doute, oui. Le numéro s'il est noté, le nom sinon : les premières lignes n'ont que lui."""
    if est_numero(j.get('accepte_par_id')):
        return j['accepte_par_id'] == j['compte_id']
    par = j.get('accepte_par')
    return not isinstance(par, str) or par.lower() == str(j.get('compte')).lower()


class Calcul:
    def __init__(self, W, dossier):
        self.W, self.w, self.lignes = W, ouvrir(W, dossier), []
        self.de = {}                                          # nom d'un fichier -> la ligne du journal qui l'a fait entrer
        for j in W.journal(dossier):
            if est_numero(j.get('compte_id')) and re.fullmatch(DATE, str(j.get('le'))) and W.est_date(j['le']):
                x = dict(j, rang=len(self.lignes), seul=accepte_seul(j))
                self.lignes.append(x)
                for n in j['fichiers']:
                    self.de.setdefault(n, x)
        self.page = {nom_de(p): p for g in W.GENRES for p in self.w.pages[g]}
        self.fin = max((j['le'] for j in self.lignes), default=None)
        self.gains = []                                       # (colonne, compte, sujet, rang du dépôt qui l'a rendu vrai)

    # -- qui

    def compte(self, p):
        """Le numéro du compte qui a fait entrer ce fichier ; A_LA_MAIN ; ou None s'il l'a accepté lui-même : ce travail ne compte alors pour personne, et ne confirme rien."""
        j = self.de.get(nom_de(p))
        return A_LA_MAIN if j is None else None if j['seul'] else j['compte_id']

    def rang(self, p):
        j = self.de.get(nom_de(p))
        return -1 if j is None else j['rang']

    def dans_l_ordre(self, pages):
        return sorted(pages, key=lambda p: (self.rang(p), p.genre != 'prob', p['date'], p['identifiant']))          # une page et son premier contrôle arrivent ensemble

    def gagner(self, colonne, compte, sujet, *rangs):
        """rangs : les dépôts qu'il a fallu pour que ce soit vrai. Le gain date du dernier."""
        if compte:
            self.gains.append((colonne, compte, sujet, max(rangs)))

    # -- quoi

    def cherche(self, p, c):
        """Ce contrôle a-t-il fait toute la recherche ? Quel que soit son verdict : récompenser « rien trouvé » plus que « déjà fait » pousserait à ne rien trouver. Les règles sont celles de l'outil.
        « Non contrôlable » n'a rien cherché. Un « déjà fait » n'a pas besoin de dix requêtes pour entrer dans le registre ; il lui en faut autant qu'aux autres pour valoir une recherche entière."""
        W = self.W
        version = W.OUTIL_CONTROLE.fullmatch(c['outil'])
        if c['verdict'] not in ('rien trouvé', 'voisin', *W.ARRETENT) or not version or int(version[1]) not in W.MESURES:
            return False
        if c['verdict'] in W.ARRETENT and int(version[1]) >= 3:
            j = W.dossier_de_preuve(W.lire_code(W.vrai_chemin(self.w.dossier, W.dossier_joint(self.w, c)))[0]) if c['preuve'].startswith('preuve-') else None
            faites = j['requetes'] if j and isinstance(j.get('requetes'), list) else []
            if sum(isinstance(q, dict) and 'refus' not in q for q in faites) < W.REQUETES_MIN or len(set(W.recherches_web(j))) < (W.WEB_MIN_SECOND if j.get('premier') else W.WEB_MIN):
                return False

        class Lu(dict):
            def __missing__(self, champ):
                return c[champ]
        return not W.local(c) and not W.manque(p, Lu(verdict='rien trouvé'))

    def complet(self, p, c):
        return self.W.compte(c) and self.cherche(p, c)

    def confirme(self, t, pas):
        """Le premier rejeu identique, par un compte qui n'est pas dans « pas »."""
        def pese(r):                                          # comme dans l'outil : un modèle local ne confirme rien, sauf un calcul que la machine a refait pour lui
            return not self.W.local(r) or t.genre == 'tent' and t.annonce and r['réponse retrouvée']
        return next((r for r in self.dans_l_ordre(t.rejeux) if r['résultat'] == 'identique' and not r['étape'] and pese(r) and self.compte(r) is not None and self.compte(r) not in pas), None)

    def controles(self, p, cs):
        auteur, vus = self.compte(p), set()
        for c in self.dans_l_ordre(cs):
            qui = self.compte(c)
            if qui != auteur and qui not in vus:              # celui de sa propre question est utile, et ne rapporte rien
                ouvert = self.confirme(c, {qui, auteur} - {A_LA_MAIN}) if c['verdict'] in self.W.ARRETENT and self.W.compte(c) else None
                if self.complet(p, c) or ouvert:              # qui trouve la publication s'arrête là, et il a raison : un autre l'a ouverte, cela vaut une recherche entière
                    vus.add(qui)
                    self.gagner(3, qui, p['identifiant'], self.rang(c), *([] if self.complet(p, c) else [self.rang(ouvert)]))
        return vus

    def entree(self, p, cs):
        """(rang, relecture, recherche de démenti) : quand la question est entrée, et par qui. On rejoue ses dépôts un par un : un fichier arrivé ensuite ne prend la place de personne, et ne rajeunit rien."""
        W, tous = self.W, [(c, c.rejeux) for c in cs]
        rangs = sorted({self.rang(x) for x in (p, *cs, *(r for _, rs in tous for r in rs))})

        def premier(lit, vus):                                # le premier rejeu qui a suffi, quand l'outil en trouve plusieurs
            for m in rangs:
                for c, rs in tous:
                    c.rejeux = [r for r in rs if self.rang(r) <= m]
                r = lit(p, vus)
                if r is not None:
                    return r
        if len(rangs) <= REJOUER:
            try:
                for n in rangs:
                    vus = [c for c in cs if self.rang(c) <= n]
                    for c, rs in tous:
                        c.rejeux = [r for r in rs if self.rang(r) <= n]
                    if n >= self.rang(p) and W.nouveaute(p, vus) == 'admise':
                        return n, premier(W.relu, vus), premier(W.dementi, vus)
            finally:
                for c, rs in tous:
                    c.rejeux = rs
        lu, dementi = W.relu(p, cs), W.dementi(p, cs)
        return max(map(self.rang, [p, *W.paire(p, cs), lu, dementi, W.refaite(p, cs)])), lu, dementi

    def sujet(self, p, cs, vus):
        if self.W.lieu(p, cs) != self.W.LISTE:
            return
        rang, *voix = self.entree(p, cs)
        self.gagner(2, self.compte(p), p['identifiant'], rang)
        for r in self.dans_l_ordre(voix):                     # « identique » s'écrit sans rien faire : ces deux voix ne comptent qu'une fois le sujet entré
            if self.compte(r) != self.compte(p) and self.compte(r) not in vus:
                vus.add(self.compte(r))
                self.gagner(3, self.compte(r), p['identifiant'], rang)

    def dementi(self, p, cs):
        """Une question que quelqu'un croyait neuve, et qui était déjà faite. Il faut un autre que l'auteur qui n'avait rien trouvé, celui qui trouve, et un autre encore que l'auteur qui ouvre la même
        référence. L'auteur ne confirme pas : poser une question connue, puis la faire « démentir » par un complice, serait la fraude la moins chère."""
        W, auteur, dites = self.W, self.compte(p), {}
        ecartent = W.ecartent(p, cs)
        ordre = self.dans_l_ordre([c for c in cs if c['verdict'] == 'déjà fait'])
        for c in ordre:
            qui, siennes = self.compte(c), adresses(c)
            volee = any(dites.get(a, qui) != qui for a in siennes)                                              # un autre l'avait dite avant lui, même si on l'a contesté depuis
            for a in siennes:
                dites.setdefault(a, qui)
            if not qui or qui == auteur or volee or c not in ecartent:
                continue
            avant = [x for x in cs if x['verdict'] in ('rien trouvé', 'voisin') and self.rang(x) < self.rang(c) and self.compte(x) not in (None, qui)          # contesté depuis ? c'est normal : il s'était trompé
                     and (self.compte(x) == A_LA_MAIN or self.compte(x) != auteur and self.cherche(p, x))]
            trouvent = [x for x in ordre if self.compte(x) not in (None, qui) and (self.compte(x) != auteur or auteur == A_LA_MAIN) and self.rang(x) > self.rang(c) and adresses(x) & siennes and W.compte(x)]
            preuve = self.dans_l_ordre([x for x in [self.confirme(c, {qui, auteur} - {A_LA_MAIN}), *trouvent] if x is not None])
            if avant and preuve:                              # le premier dont on a ouvert la référence : un faux « déjà fait » posé d'avance ne bloque personne
                self.gagner(1, qui, p['identifiant'], self.rang(c), self.rang(preuve[0]))
                return

    def reponses(self, p, ts):
        """Contester une réponse ne rapporte rien : la machine a déjà relancé le programme, et rien ne départage encore deux comptes. Sinon deux complices prendraient la place de n'importe qui."""
        W, dites = self.W, {}
        dit = {W.TIENT: 'tient', W.TIENT_PAS: 'ne tient pas'}.get(W.avancement(p, ts))
        for t in self.dans_l_ordre(ts):
            if dit and t['verdict'] == dit and t['portée'] == 'entière' and W.sur_la_question(p, t) and t.relancee:
                if t.annonce and dites.setdefault(t.annonce, self.compte(t)) != self.compte(t):
                    continue                                  # la même réponse qu'un autre avant lui : recopier ne rapporte rien, même tant que personne n'a refait la première
                r = self.confirme(t, {self.compte(t)}) if W.solde(t) > 0 else None
                if r is not None:                             # « ne tient pas » compte autant : c'est une réponse, et elle a tenu
                    self.gagner(0, self.compte(t), p['identifiant'], self.rang(t), self.rang(r))
                    return

    def compter(self):
        for ident, p in sorted(self.w.prob.items()):
            cs, ts = self.w.de(ident, 'controle'), self.w.de(ident, 'tent')
            self.dementi(p, cs)
            self.sujet(p, cs, self.controles(p, cs))
            self.reponses(p, ts)
        gardes, vus = [], {}
        for g in sorted(self.gains, key=lambda g: (g[3], g[0], g[2])):
            if g[0] == 1:
                sujet = self.w.prob[g[2]]
                k = (self.de[nom_de(sujet)]['compte_id'] if nom_de(sujet) in self.de else A_LA_MAIN, g[1], self.lignes[g[3]]['le'][:7])
                vus[k] = vus.get(k, 0) + 1
                if k[0] and vus[k] > PAIRE:                   # deux comptes qui se renvoient la balle
                    continue
            gardes.append(g)
        return gardes

    # -- ce qui s'affiche

    def noms(self, caches):
        """{compte: nom} de ceux qui l'ont demandé. Le dernier choix du même numéro vaut. Un nom repris par quelqu'un d'autre ne se montre que pour le plus récent."""
        noms, choix, a_qui = {}, {}, {}
        for j in self.lignes:
            c, n = j['compte_id'], j.get('compte')
            if isinstance(n, str) and re.fullmatch(NOM, n):
                noms[c] = n
                a_qui[n.lower()] = c
            dits = {self.page[f]['nom au tableau'] for f in j['fichiers'] if f in self.page}
            choix[c] = 'non' if 'non' in dits else 'oui' if 'oui' in dits else choix.get(c)                     # les deux dans le même dépôt : on se tait
        return {c: n for c, n in noms.items() if choix.get(c) == 'oui' and a_qui[n.lower()] == c and c not in caches}

    def mot(self, p):
        W = self.W
        if p.genre == 'rejeu':
            return 'contestation' if p['résultat'] == 'contesté' else 'démenti cherché' if p['étape'] else 'calcul refait' if p['fichier rejoué'].startswith('tent-') else 'relecture'
        if p.genre == 'controle':
            return 'déjà fait' if p['verdict'] in W.ARRETENT else 'contrôle'
        return {'prob': 'question', 'tent': 'réponse', 'plan': 'plan', 'relecture': 'lot relu'}.get(p.genre, '')

    def pas(self):
        """[(rang, mot, sujet, page)] de tout ce qui est entré par un ticket, dans l'ordre. Une réservation n'est pas un pas."""
        ordre = {m: i for i, m in enumerate(PAS)}
        return [x for j in self.lignes for x in sorted(((j['rang'], self.mot(p), self.W.sujet_de(self.w, p), p) for p in (self.page.get(f) for f in dict.fromkeys(j['fichiers'])) if p is not None and self.de[nom_de(p)] is j and self.mot(p)),
                                                       key=lambda x: (ordre[x[1]], x[2], x[3]['identifiant'])) if re.fullmatch(VISE, x[2])]

    def relais(self, pas):
        """Pour chaque question où quelqu'un est passé dernièrement, la suite des voix. Un pas d'avant les tickets n'a pas de compte."""
        r = {}
        for ident in list(dict.fromkeys(x[2] for x in reversed(pas) if x[2].startswith('prob-')))[:RELAIS]:
            p = self.w.prob.get(ident)
            if p is not None:
                siens = self.dans_l_ordre([p] + [t for g in ('controle', 'plan', 'tent', 'rejeu') for t in self.w.de(ident, g)])
                r[ident] = [[self.mot(t), cle(self.de[nom_de(t)]['compte_id']) if nom_de(t) in self.de else None, self.de[nom_de(t)]['le'] if nom_de(t) in self.de else t['date']] for t in siens][-ETAPES:]
        return r

    def une_voix(self):
        """Les questions à qui il ne manque qu'une des quatre voix, ou la recherche d'un compte de confiance."""
        W, r = self.W, []
        for ident, p in sorted(self.w.prob.items()):
            cs = self.w.de(ident, 'controle')
            if W.nouveaute(p, cs) == 'candidate' and not W.suspendus(p, cs):
                if 2 - min(2, len(W.admettent(p, cs))) + (not W.relu(p, cs)) + (not W.dementi(p, cs)) + (not W.refaite(p, cs)) == 1:
                    r.append(ident)
        return r

    def tableau(self, caches=()):
        W, w, gains, pas = self.W, self.w, self.compter(), self.pas()
        debut = lambda n: (datetime.date.fromisoformat(self.fin) - datetime.timedelta(days=n - 1)).isoformat() if self.fin else ''
        mois, semaine, noms = debut(JOURS), debut(SEMAINE), self.noms(set(caches))
        tiennent = {j['accepte_par_id'] for j in self.lignes if est_numero(j.get('accepte_par_id'))}            # qui accepte les dépôts des autres se montre à part, sans rang
        anciens = {str(j.get('accepte_par')).lower() for j in self.lignes if not est_numero(j.get('accepte_par_id'))}
        lignes = {}
        for j in self.lignes:
            x = lignes.setdefault(j['compte_id'], {'cle': cle(j['compte_id']), 'nom': noms.get(j['compte_id']), 'tout': [0] * 4, 'mois': [0] * 4, 'rang': [None, None], 'premier': j['le'], 'dernier': j['le'], 'hors_rang': False})
            x['premier'], x['dernier'] = min(x['premier'], j['le']), max(x['dernier'], j['le'])
            x['hors_rang'] = x['hors_rang'] or j['compte_id'] in tiennent or str(j.get('compte')).lower() in anciens
        for colonne, compte, _, rang in gains:
            for quand in ('tout', 'mois') if self.lignes[rang]['le'] >= mois else ('tout',):
                lignes[compte][quand][colonne] += 1
        for i, quand in enumerate(('tout', 'mois')):
            classes, place = sorted(((merite(x[quand]), x['cle'], x) for x in lignes.values() if any(x[quand]) and not x['hors_rang']), key=lambda y: y[:2], reverse=True), {}
            for n, (m, _, x) in enumerate(classes, 1):
                x['rang'][i] = place.setdefault(m, n)                                                         # à égalité, même rang
        ranges = sorted(lignes.values(), key=lambda x: (x['rang'][0] or 10 ** 9, x['rang'][1] or 10 ** 9, x['hors_rang'], x['cle']))
        par_jour = {}
        for j in self.lignes:
            if j['le'] >= mois:
                par_jour.setdefault(j['le'], []).append(j['compte_id'])
        etats = [(lieu, W.avancement(p, w.de(i, 'tent')) if lieu == W.LISTE else None) for i, p in w.prob.items() for lieu in [W.lieu(p, w.de(i, 'controle'))]]     # d'après ses contrôles, pas son dossier : chez quelqu'un, « ranger » regarde aussi son travail à lui
        ou = lambda x: sum(e[0] == x for e in etats)
        seules = self.une_voix()
        return {'format': FORMAT, 'version': VERSION, 'jusqu_au': self.fin, 'depots': len(self.lignes),
                'collaborent': {'tout': len(lignes), 'mois': len({c for x in par_jour.values() for c in x}), 'semaine': len({c for d, x in par_jour.items() if d >= semaine for c in x})},
                'chemin': {'pistes': ou(W.PISTES), 'a_verifier': ou(W.A_VERIFIER), 'sujets': ou(W.LISTE), 'reponses': sum(e[1] in (W.TIENT, W.TIENT_PAS) for e in etats), 'deja_faits': ou(W.DEJA_FAITS)},
                'une_voix': {'nombre': len(seules), 'questions': seules[:UNE_VOIX]}, 'jours': [[d, len(x), len(set(x))] for d, x in sorted(par_jour.items())],
                'autres': max(0, len(ranges) - COMPTES), 'comptes': ranges[:COMPTES],
                'pas': [[self.lignes[r]['le'], heure(self.lignes[r]), mot, sujet, cle(self.lignes[r]['compte_id'])] for r, mot, sujet, _ in reversed(pas[-FIL:])], 'relais': self.relais(pas)}


def adresses(c):
    """Les premières adresses qu'un contrôle dit avoir trouvées, sous une seule écriture."""
    return {re.sub(r'^https?://(?:www\.|dx\.)?', '', x.lower()).rstrip('.,;:)/') for x in re.findall(r'https?://[^\s<>«»"]+', c['Trouvé'])[:3]}


def heure(j):
    return j['heure'] if isinstance(j.get('heure'), str) and re.fullmatch(HEURE, j['heure']) else None


def merite(n):
    """Un démenti vaut autant qu'une réponse qui tient : sans lui, on croirait neuve une idée déjà faite. Puis les sujets, puis les contrôles."""
    return n[0] + n[1], n[2], n[3]


def sans_nom(W, dossier):
    f = W.vrai_chemin(dossier, SANS_NOM)
    if not os.path.exists(f):
        return []
    with open(f, encoding='utf-8') as h:
        r = json.load(h)['comptes']
    if not isinstance(r, list) or not all(map(est_numero, r)):    # mal écrit : on s'arrête, on ne montre pas un nom qu'on devait taire
        raise ValueError('juge/sans_nom.json : attendu {"comptes": [123, 456]}')
    return r


def calculer(W, dossier):
    return Calcul(W, dossier).tableau(sans_nom(W, dossier))


# ------------------------------------------------------------------------------------------------------------- écrire et lire

def ecrire(t):
    """Une ligne par compte, par jour, par pas : un petit changement fait une petite différence."""
    def serre(x):
        return json.dumps(x, ensure_ascii=False, allow_nan=False)

    def dedans(v):
        lignes = ['  ' + serre(x) for x in v] if isinstance(v, list) else ['  %s: %s' % (serre(k), serre(x)) for k, x in v.items()] if isinstance(v, dict) else []
        return serre(v) if not lignes else '%s\n%s\n %s' % ('[{'[isinstance(v, dict)], ',\n'.join(lignes), ']}'[isinstance(v, dict)])
    return '{\n%s\n}\n' % ',\n'.join(' %s: %s' % (serre(k), dedans(v)) for k, v in t.items())


def lire(octets):
    """Le tableau, ou None s'il n'a pas exactement la forme de cette version : ces mots, ces nombres, ces tailles, et rien d'autre. Ce qui passe ici peut s'afficher ; comme du texte, jamais comme une page."""
    entier = lambda x, bout=10 ** 9: type(x) is int and 0 <= x <= bout
    mot = lambda motif: lambda x: isinstance(x, str) and re.fullmatch(motif, x) is not None
    jour = lambda x: mot(DATE)(x) and vrai_jour(x)
    liste = lambda x, n, bon: isinstance(x, list) and len(x) <= n and all(map(bon, x))
    ou_rien = lambda bon: lambda x: x is None or bon(x)
    objet = lambda x, **cles: isinstance(x, dict) and set(x) == set(cles) and all(bon(x[k]) for k, bon in cles.items())
    suite = lambda *bons: lambda x: isinstance(x, list) and len(x) == len(bons) and all(b(y) for b, y in zip(bons, x))
    rang, quatre = ou_rien(lambda x: entier(x) and x > 0), suite(*[entier] * 4)
    if not isinstance(octets, bytes) or len(octets) > OCTETS:
        return None
    try:
        t = json.loads(octets.decode('utf-8'))
        bon = objet(t, format=lambda x: x == FORMAT, version=lambda x: entier(x) and x == VERSION, jusqu_au=ou_rien(jour), depots=entier, autres=entier,
                    collaborent=lambda x: objet(x, tout=entier, mois=entier, semaine=entier), chemin=lambda x: objet(x, pistes=entier, a_verifier=entier, sujets=entier, reponses=entier, deja_faits=entier),
                    une_voix=lambda x: objet(x, nombre=entier, questions=lambda y: liste(y, UNE_VOIX, mot(VISE))), jours=lambda x: liste(x, JOURS, suite(jour, entier, entier)),
                    comptes=lambda x: liste(x, COMPTES, lambda y: objet(y, cle=mot(CLE), nom=ou_rien(mot(NOM)), tout=quatre, mois=quatre, rang=suite(rang, rang), premier=jour, dernier=jour, hors_rang=lambda z: type(z) is bool)),
                    pas=lambda x: liste(x, FIL, suite(jour, ou_rien(mot(HEURE)), lambda y: y in PAS, mot(VISE), mot(CLE))),
                    relais=lambda x: isinstance(x, dict) and len(x) <= RELAIS and all(map(mot(VISE), x)) and all(liste(y, ETAPES, suite(lambda z: z in PAS, ou_rien(mot(CLE)), jour)) for y in x.values()))
        return t if bon else None
    except (ValueError, TypeError, RecursionError):
        return None


def vrai_jour(x):
    try:
        return bool(datetime.date.fromisoformat(x))
    except ValueError:
        return False


def git(racine, *a):
    r = subprocess.run(['git', *a], cwd=racine, capture_output=True, timeout=60)
    if r.returncode:
        raise RuntimeError('git %s : %s' % (a[0], r.stderr.decode('utf-8', 'replace').strip()[:300]))
    return r.stdout.decode('utf-8', 'replace').strip()


def enregistrer(W, dossier):
    """Un commit de plus dans le registre, ou rien. Ne part que d'un registre déjà envoyé et sans rien en cours : une inscription à moitié faite ne doit pas partir avec le tableau. L'envoi se fait ailleurs."""
    racine, ici = os.path.dirname(os.path.abspath(dossier)), W.vrai_chemin(dossier, W.TABLEAU)
    if git(racine, 'status', '--porcelain') or git(racine, 'rev-parse', 'HEAD') != git(racine, 'rev-parse', 'refs/remotes/origin/registre'):
        return 'le registre a du travail pas encore envoyé : le tableau attend le passage suivant', 1
    if os.path.islink(ici) or os.path.islink(os.path.dirname(ici)):
        return 'atelier/tableau.json est un lien : rien n\'est écrit', 1
    texte = ecrire(calculer(W, dossier)).encode('utf-8')
    if lire(texte) is None:                                   # ce qu'on refuserait de lire, on ne l'écrit pas
        return 'le tableau calculé n\'a pas la forme attendue (%d octets) : rien n\'est écrit' % len(texte), 1
    if os.path.exists(ici):
        with open(ici, 'rb') as f:
            if f.read(OCTETS + 1) == texte:
                return 'le tableau n\'a pas changé', 0
    with open(ici, 'wb') as f:
        f.write(texte)
    git(racine, 'add', '-f', '--', 'atelier/tableau.json')
    if git(racine, 'diff', '--cached', '--name-only') != 'atelier/tableau.json':
        return 'autre chose que le tableau allait partir : rien n\'est enregistré', 1
    git(racine, 'commit', '-q', '-m', 'Tableau de la communauté')
    return 'tableau refait : %d octets' % len(texte), 0


def main(arguments=None):
    a = argparse.ArgumentParser(prog='tableau.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--registre', metavar='DOSSIER', help='le dépôt à regarder ; celui de ce programme sinon')
    a.add_argument('--enregistrer', action='store_true')
    o = a.parse_args(arguments)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    ici = os.path.dirname(os.path.abspath(__file__))
    s = importlib.util.spec_from_file_location('outil_wiki_du_tableau', os.path.join(ici, 'wiki.py'))
    W = importlib.util.module_from_spec(s)
    s.loader.exec_module(W)
    dossier = os.path.join(o.registre, 'wiki') if o.registre else os.path.dirname(ici)
    if not o.enregistrer:
        print(ecrire(calculer(W, dossier)), end='')
        return 0
    dit, code = enregistrer(W, dossier)
    print(dit)
    return code


if __name__ == '__main__':
    sys.exit(main())

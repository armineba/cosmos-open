# -*- coding: utf-8 -*-
"""Une session : l'agent de la personne fait des tâches du wiki, une à la fois, jusqu'au don choisi.

Le lanceur n'a pas d'avis sur la recherche : il choisit une tâche libre, donne l'ordre écrit par « wiki.py essaim », et tient les comptes.

  Don        ce que la personne donne : des pour cent de son abonnement (lus chez l'éditeur), des dollars, des jetons, ou des minutes de son ordinateur
  Session    faire() enchaîne les tâches et rend le reçu ; arreter() peut venir à tout moment d'un autre fil

L'arrêt : à 85 % du don, l'agent est prié de conclure ; au don, on l'interrompt ; s'il ne répond pas, on le coupe. Une tâche ne commence pas
s'il ne reste pas de quoi la finir. La réponse en cours se termine toujours : un léger dépassement est possible, et l'écran le dit.
"""
import datetime
import importlib.util
import json
import os
import re
import secrets
import sys
import threading
import time

import conduite
import droits

CONCLURE, REPONDRE, PLEIN = 0.85, 12, 98                       # part du don ; secondes laissées à l'outil pour s'arrêter ; % des cinq heures où l'on s'arrête
CEINTURE = 15                                                  # dollars d'une tâche sur abonnement, au plus, tenus par l'outil lui-même : si nos comptes se trompent, il s'arrête quand même
SANS_NOUVELLE, SANS_COMPTE = 90, 300                          # secondes : sans pourcentage, on le redemande à l'éditeur ; sans un seul compte de jetons, on arrête
ESSAIS, PAUSE = 3, 10                                          # lectures ratées de suite avant de dire que l'éditeur ne donne plus son pourcentage ; secondes entre deux
LOCAL_LU = 'modèle local'                                     # le mot du wiki, champ « lu par » : son avis attend celui d'un agent en ligne
CALCULENT = ('tentative', 'rejeu')                             # les métiers dont le résultat est un calcul, ou la vérification d'un calcul
REFAIT = {'chercher': 'controle-', 'resoudre': 'tent-'}         # « rejeu », selon le travail : relire un contrôle, qui ne calcule rien, ou refaire une réponse
PREMIERS = {'chercher': ('dementi', 'rejeu', 'controle', 'relecture', 'resserrement'), 'resoudre': ('tentative', 'rejeu')}      # ce que la personne peut demander d'abord, avec J'Y VAIS (page Communauté)
MINUTES = {'controle': 60, 'relecture': 120, 'resserrement': 90, 'tentative': 120, 'rejeu': 60, 'dementi': 60, 'plan': 60}
DIT_CONCLURE = 'Le don de la personne est presque épuisé. Conclus maintenant : dépose ce qui est fini, selon ta consigne ; sinon, rends la place avec « python outils/wiki.py rendre prise-… ». Puis arrête-toi.'
PLUS = '''- Tu es déjà dans ce dossier, et {bac}/ existe déjà. Seules les commandes de la consigne sont permises, une par appel : pas de « cd », pas de
  « && », pas de « | ». Lire un fichier d'ici ou de ../atelier est permis aussi : avec ton outil de lecture, ou « {lire} chemin ». Pour écrire un
  fichier dans {bac}/ : avec ton outil d'écriture de fichier (Write, apply_patch), jamais par une commande. Une commande refusée ? Relance-la seule, sans rien autour. Toujours refusée : fais sans, et dis-le. Pas de détour.
- Travaille seul : n'ouvre aucun autre agent, et ne te sers que de ces outils-là. Un outil en plus, même pour regarder une image, arrête tout.
- La personne te donne une quantité limitée de travail. Va au but, et ne relis pas ce que tu as déjà lu.
'''


def wiki(depot, place=('wiki', 'outils', 'wiki.py'), _garde={}):
    """L'outil du wiki, chargé comme un module : ses tâches, son ordre, ses dépôts. place : un autre de nos outils."""
    f = os.path.join(depot, *place)
    if f not in _garde:
        s = importlib.util.spec_from_file_location('cosmos_outil_%d' % len(_garde), f)
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        _garde[f] = m
    return _garde[f]


def les_taches(W, w):
    """La liste des tâches telle que l'outil la donne à un programme : leur rang, et les voix de chaque question. None avec un outil d'avant, qui ne sait pas la donner."""
    return W.liste_des_taches(w) if hasattr(W, 'liste_des_taches') else None


def en_tete(W, w, nom, liste, qui, parmi):
    """La même liste, avec en tête la tâche que « qui » fait d'abord : deux ordinateurs qui partent du même état ne prennent pas la même. parmi : combien travaillent en ce moment, ou None. L'outil
    d'avant a lui aussi une fonction « tirer », qui fait tout autre chose : il se reconnaît à ce qu'il n'a pas de « liste_des_taches ». Avec lui, l'ordre reste le sien."""
    return W.tirer(w, nom, liste, qui, parmi) if hasattr(W, 'liste_des_taches') else liste


class Don:
    """valeur : ce qui est donné. par_point : jetons comptés pour un point, mesurés par les sessions d'avant sur cette machine, ou None."""

    def __init__(self, genre, valeur, poids, fenetre=None, pris=None, par_point=None):
        self.genre, self.valeur, self.poids, self.fenetre, self.avant, self.pris, self.par_point = genre, valeur, poids, fenetre, pris, pris, par_point
        self.vu_a, self.parle = 0, time.monotonic()            # où en étaient les jetons, et l'heure, quand l'éditeur a parlé pour la dernière fois
        self.finies, self.cours, self.dollars, self.lu, self.passages = dict.fromkeys(conduite.JETONS, 0), dict.fromkeys(conduite.JETONS, 0), 0.0, False, [(0.0, 0)]
        self.debut = time.monotonic()

    def bruts(self):
        return {k: self.finies[k] + self.cours[k] for k in conduite.JETONS}

    def jetons(self):
        return int(sum(self.poids[k] * n for k, n in self.bruts().items()))

    def solder(self, dollars):
        self.finies, self.cours, self.dollars = self.bruts(), dict.fromkeys(conduite.JETONS, 0), self.dollars + (dollars or 0)

    def points(self):
        """Ce que l'abonnement a perdu depuis le départ, d'après l'éditeur."""
        return max(0.0, self.pris - self.avant)

    def lire(self, pris):
        """Le pourcentage que dit l'éditeur. Il baisse d'un coup : la semaine est repartie de zéro, et ce qui était déjà donné reste donné."""
        p = pris.get(self.fenetre)
        if p is None:
            return
        self.lu, avant, self.vu_a, self.parle = True, self.points(), self.jetons(), time.monotonic()
        if p < self.pris - 1:
            self.avant, self.pris = p - avant, p
        elif p > self.pris:
            self.pris = p
            self.passages.append((self.points(), self.jetons()))

    def du_point(self):
        """Jetons comptés pour un point : mesurés dans cette session dès le deuxième passage, sinon par les sessions d'avant, sinon au moins ceux d'avant le premier passage."""
        (p1, j1), (p2, j2) = self.passages[min(1, len(self.passages) - 1)], self.passages[-1]
        return (j2 - j1) / (p2 - p1) if p2 > p1 and j2 > j1 else self.par_point or (j1 / p1 if p1 and j1 else None)

    def estimes(self, prix):
        return self.dollars + sum(self.poids[k] * n for k, n in self.cours.items()) * prix

    def compteur(self):
        """Ce qui sert à comparer deux tâches : des secondes si on donne du temps, des jetons comptés sinon."""
        return int(time.monotonic() - self.debut) if self.genre == 'minutes' else self.jetons()

    def part(self, prix=0):
        """Ce qui est déjà donné, de 0 à 1 et plus. C'est ce nombre qui arrête la session. Ce que l'éditeur n'a pas encore compté est estimé d'après les jetons."""
        if self.genre == 'minutes':
            return (time.monotonic() - self.debut) / (60 * self.valeur)
        n = self.du_point() if self.genre == 'part' else None
        return self.jetons() / self.valeur if self.genre == 'jetons' else self.estimes(prix) / self.valeur if self.genre == 'dollars' else (self.points() + (max(0, self.jetons() - self.vu_a) / n if n else 0)) / self.valeur

    def avance(self, prix=0):
        """La même chose, plus fine : l'éditeur ne donne que des points entiers, les jetons disent où on en est entre deux."""
        n = self.du_point() if self.genre == 'part' else None
        return self.part(prix) if not n else max(self.part(), (self.points() + min(0.95, (self.jetons() - self.passages[-1][1]) / n)) / self.valeur)

    def reste(self, prix):
        """Ce qui reste à donner, dans l'unité du compteur, ou None si on ne sait pas encore traduire."""
        un = 60 if self.genre == 'minutes' else 1 if self.genre == 'jetons' else 1 / prix if self.genre == 'dollars' and prix else self.du_point() if self.genre == 'part' else None
        return un and max(0.0, self.valeur * un * (1 - self.avance(prix)))


class Session:
    def __init__(self, depot, a_moi, agent, don, travail, sujets, dire, equivalences, payant=False, payer_avec_la_cle=False, deja=(), couts=None, plus=(), minutes=None, relire=lambda: None, premier=None, parmi=lambda: None, nom=lambda: None):
        self.depot, self.a_moi, self.agent, self.don, self.travail, self.sujets = depot, a_moi, agent, don, travail, list(sujets)
        self.dire, self.payant, self.payer, self.plus = dire, payant, payer_avec_la_cle, plus
        self.premier, self.parmi = premier, parmi              # le métier à faire d'abord, si la personne l'a dit ; combien d'ordinateurs travaillent, demandé à chaque tirage
        self.nom = nom                                         # « Mon nom au tableau », relu à chaque tâche : la personne a pu changer d'avis
        self.minutes, self.relire, self.metiers = dict(MINUTES, **(minutes or {})), relire, agent.get('metiers') or tuple(MINUTES)      # un modèle local n'a qu'un métier
        self.W, self.ici = wiki(depot), os.path.join(depot, 'wiki')
        self.couts, self.payes, self.prix = dict(couts or {}), [], float(equivalences.get('dollars_par_million') or 0) / 1e6
        self.raison, self.debut, self.conducteur = None, time.time(), None
        self.bac, self.deja, self.deposes, self.pannes = 'essaim-' + secrets.token_hex(3), set(deja), [], []
        self.ouvertes, self.faites = [], []                    # les tâches de cette session ; celles qui ne sont plus à refaire d'ici, même dans une autre session : c'est ce que garde le reçu
        self.tour, self.halte, self.presse = 0, threading.Event(), None      # presse : pourquoi l'agent n'a pas fini de lui-même, 'conclu', 'arret' ou 'temps'

    # ------------------------------------------------------------ quoi faire
    def libres(self, w, metier):
        """Les tâches libres de ce métier, sans celles que le dépôt refuserait d'ici : juger son propre travail, ou donner un second avis sur un sujet (règle du wiki, « voix »).
        « relit » : cette machine ne sait pas prouver un calcul (selon_la_machine). Le métier « rejeu » lui est retiré, sauf pour relire un contrôle : des lectures et des recherches.
        Un sujet que la personne a choisi elle-même se retente autant de fois qu'elle le veut."""
        nom = {v: k for k, v in self.W.SANS_ACCENT.items()}.get(metier, metier)
        nous = self.deja | {d['id'] for d in self.deposes}
        dites = {self.W.voix(t) for g in self.W.CREES for t in w.pages[g] if t['identifiant'] in nous} if metier in ('controle', 'rejeu', 'dementi') else ()
        local = self.agent.get('famille') == 'local'
        return [(metier, v, i) for v, i, prise in self.W.taches(w)[nom]
                if (metier in self.metiers or metier == 'rejeu' and self.agent.get('relit') and v.startswith(REFAIT['chercher'])) and not prise and v not in self.ouvertes and (v in self.sujets or v not in nous) and (v if v.startswith('tent-') else i) not in dites
                and not (local and self.W.pas_a_un_local(w, nom, v, i))]

    def tirees(self, w, metier, de='tent-'):
        """Les tâches libres de ce métier, celle à faire d'abord en tête. de : ce qu'on refait, une réponse ou un contrôle. Un contrôle, seulement si une question l'attend : il lui manque sa troisième
        voix, ou un seul avis « déjà fait » l'arrête. L'outil range ceux-là sous zéro (« rang_rejeu ») ; les autres, presque tous sur des questions closes, passeraient devant celles qui restent à contrôler."""
        nom = {v: k for k, v in self.W.SANS_ACCENT.items()}.get(metier, metier)
        liste = [(v, i, None) for _, v, i in self.libres(w, metier) if metier != 'rejeu' or v.startswith(de) and (de == 'tent-' or self.W.rang_rejeu(w, v) < 0)]
        return [(metier, v, i) for v, i, _ in en_tete(self.W, w, nom, liste, '%s-%d' % (self.bac, self.tour), self.parmi())]

    def prochaine(self):
        w = self.W.Wiki(self.ici)
        if self.travail == 'resoudre' and self.sujets:
            t = self.libres(w, 'tentative')
            suite = [x for s in self.sujets for x in t if x[1] == s]      # la personne a choisi : son ordre, et rien d'autre
        elif self.travail == 'resoudre':
            suite = self.tirees(w, 'tentative') + self.tirees(w, 'rejeu')
        else:                                                  # d'abord ce qui ferait entrer une question dans le wiki, puis une question à contrôler, puis un lot à relire, en alternance
            suite = self.tirees(w, 'dementi') + self.tirees(w, 'rejeu', REFAIT['chercher'])
            tour = ('controle', 'relecture', 'resserrement')
            for k in range(len(tour)):
                suite += self.tirees(w, tour[(self.tour + k) % len(tour)])[:1]
        if self.premier and not self.sujets:
            suite = self.tirees(w, self.premier, REFAIT[self.travail])[:1] + suite
        reste, moins = self.don.reste(self.prix), max(self.couts.values(), default=0)
        for m, v, i in suite:
            if not self.ouvertes or (self.couts.get(m, moins) <= reste if reste is not None else self.don.part(self.prix) < CONCLURE):          # la première part toujours : la personne a demandé un travail
                return m, v, w.prob[i].titre if i in w.prob else ''
        if suite:
            self.raison = self.raison or 'reste_trop_peu'

    # ------------------------------------------------------------ une tâche
    def ordre(self, nom, metier, vise):
        W, ou = self.W, '%s/%s' % (self.bac, nom)
        long = {v: k for k, v in W.SANS_ACCENT.items()}.get(metier, metier)
        n = int(self.minutes[metier])
        outil, voisin = ('python ' + droits.refaire([os.path.join(self.depot, *x)]) for x in (('wiki', 'outils', 'wiki.py'), ('cosmos', 'nouveaute.py')))
        return W.ORDRE.format(nom=nom, ici=self.ici.replace(os.sep, '/'), pour='%s --vise %s' % (metier, vise), consigne=W.CONSIGNES[long], bac=ou, minutes=n, prise=n + W.ESSAIM_MARGE,
                              outil=outil, fin=W.FINS.get(long, W.RENDS).format(bac=ou, outil=outil, voisin=voisin)) + PLUS.format(bac=ou, lire='Get-Content -Encoding utf8' if sys.platform == 'win32' else 'cat')

    def arreter(self, raison='personne'):
        self.raison = self.raison or raison
        self.halte.set()

    def _garder(self, c, fin, pret):
        """Un fil à part, car l'agent peut se taire longtemps : le don, le temps, l'arrêt demandé, l'arrêt forcé."""
        conclu = demande = relit = None
        d, debut, d.parle = self.don, time.monotonic(), time.monotonic()
        while not pret.wait(0.25):
            if not self.raison and d.part(self.prix) >= 1:
                self.raison = 'don' if d.genre != 'part' or d.points() >= d.valeur else 'estime'
            if not self.raison and d.genre == 'part' and time.monotonic() - d.parle > SANS_NOUVELLE and not (relit and relit.is_alive()):
                relit = threading.Thread(target=self._redemander, args=(pret,), daemon=True)      # l'éditeur ne dit plus rien pendant la tâche : on le lui demande, sans attendre sa réponse ici
                relit.start()
            if not self.raison and d.genre in ('jetons', 'dollars') and not c.annonce and time.monotonic() - debut > SANS_COMPTE:
                self.raison = 'illisible'
            coupe = self.raison or time.time() > fin
            if coupe and demande is None:
                demande, self.presse = time.time(), self.presse or ('arret' if self.raison else 'temps')
                c.interrompre()
                self.dire(phase='arrete')
            elif demande and time.time() - demande > REPONDRE:
                return c.couper()
            elif not conclu and not coupe and self.don.avance(self.prix) >= CONCLURE:
                conclu, self.presse = True, 'conclu'
                c.conclure(DIT_CONCLURE)
                self.dire(fait='conclut', sur='')

    def _redemander(self, pret):
        if not self._relu(pret) and not pret.is_set():         # il ne le dit plus du tout : on ne donne pas à l'aveugle
            self.arreter('illisible')

    def _relu(self, assez):
        """Le pourcentage, redemandé à l'éditeur. Une lecture ratée ne dit rien : un réseau qui tousse n'arrête pas un travail de deux heures. Faux : trois de suite n'ont rien donné."""
        for k in range(ESSAIS):
            if k and assez.wait(PAUSE):
                break
            try:
                pris = self.relire() or {}
            except (OSError, ValueError, KeyError, TypeError):
                pris = {}
            if assez.is_set():
                break
            if pris.get(self.don.fenetre) is not None:
                self.don.lire(pris)
                return True
        return False

    def une_tache(self, metier, vise, titre):
        W = self.W
        if not re.fullmatch('(?:prob|lot|tent|controle|rejeu)-' + droits.SIGNES, vise):
            raise ValueError('identifiant inattendu')
        self.tour, self.presse = self.tour + 1, None
        self.ouvertes.append(vise)
        nom = '%s-%s-%d' % (metier, self.bac[7:], self.tour)
        ou = os.path.join(self.ici, self.bac, nom)
        os.makedirs(ou)
        ordre = self.ordre(nom, metier, vise)
        with open(os.path.join(ou, 'ordre.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(ordre)
        avant, compteur = W.deposes(W.Wiki(self.ici)), self.don.compteur()
        self.dire(phase='travaille', metier=metier, titre=titre, numero=self.tour, fait='ouvre', sur='')
        reste = self.don.valeur - self.don.dollars if self.don.genre == 'dollars' else CEINTURE
        if self.payant and self.don.genre == 'jetons':         # peut-être facturé : le plafond de l'outil suit ce qui a été accepté, avec un peu de marge pour nos estimations
            reste = min(reste, 1.5 * self.prix * max(0, self.don.valeur - self.don.jetons()))
        self.don.lu = False
        panne, pret, dollars = None, threading.Event(), 0
        if self.raison:                                        # arrêtée pendant la préparation : l'agent n'est pas ouvert du tout
            return
        with open(ou + '.jsonl', 'wb', buffering=0) as journal:         # à côté de son dossier, pas dedans : l'agent n'y écrit pas
            try:
                c = self.conducteur = conduite.conducteur(self.agent)(self.agent, self.ici, conduite.environnement(self.payer or self.agent.get('famille') == 'autre', self.a_moi, ou, vise, self.nom()),
                                                                      ordre, metier, vise, self.bac + '/' + nom, reste, journal, self.plus)
            except OSError as e:
                self.raison = 'panne'
                self.pannes.append(type(e).__name__)
                return
            garde = threading.Thread(target=self._garder, args=(c, time.time() + 60 * self.minutes[metier], pret), daemon=True)
            garde.start()
            suite = c.suivre()
            try:
                for e in suite:
                    if 'jetons' in e:
                        self.don.cours = e['jetons']
                        self.dire(**self.compte())
                    if 'pris' in e:
                        self.don.lire(e['pris'])
                        if e.get('payant') and not self.payant:
                            self.arreter('payant')             # des crédits payants servent, et la personne n'a pas dit oui
                        elif e.get('refuse') or e['pris'].get('cinq_heures', 0) >= PLEIN and self.don.fenetre != 'cinq_heures':
                            self.arreter('limite')
                    if e.get('cle') and not self.payant:
                        self.arreter('payant')
                    if e.get('plafond'):
                        self.arreter('don')
                    if 'fait' in e:
                        self.dire(fait=e['fait'], sur=e['sur'])
                    if e.get('inconnu'):
                        self.arreter('panne')                  # la tâche suivante buterait au même endroit
                    if 'fin' in e:
                        panne, dollars = e['fin'], e['dollars']
                        self.don.solder(e['dollars'])
            finally:
                suite.close()                                  # même si l'erreur est de nous : l'agent ne continue pas seul
                pret.set()
                garde.join(2)
                self.don.solder(0)                             # parti sans compte final : ce qu'on a compté au fil de l'eau
                self.conducteur = None
        w = W.Wiki(self.ici)
        for x in [x for i in [*w.prob, *w.lots] for x in w.prises(i) if x['agent'] == nom]:                     # l'agent est parti sans rendre sa place
            os.remove(W.vrai_chemin(self.ici, x.chemin))
        neufs = sorted(W.deposes(w) - avant)
        if neufs or self.presse == 'temps' or not (self.presse or self.raison or panne):      # rien déposé, et arrêté par nous, par la personne ou par une panne : la tâche reste à faire. Elle a eu
            self.faites.append(vise)                           # tout son temps, ou l'agent a fini sans rien rendre : la relancer à chaque session donnerait la même chose
        self.deposes += [self.montrer(w, n) for n in neufs]
        n = self.don.compteur() - compteur
        self.payes.append([metier, n, bool(neufs)])
        if neufs:
            self.couts[metier] = max(n, self.couts.get(metier, 0))
        if self.don.genre in ('jetons', 'dollars') and not self.raison and not c.annonce and not dollars:
            self.raison = 'illisible'                          # l'outil annonce toujours zéro : la tâche suivante ne serait pas mieux comptée
        if self.don.genre == 'part' and not self.raison:       # l'éditeur n'a rien dit pendant la tâche : on le lui demande ; il ne dit toujours rien : on ne donne pas à l'aveugle
            if not self.don.lu and not self._relu(self.halte):
                self.raison = self.raison or 'illisible'
        if panne and self.raison in (None, 'panne'):
            self.pannes.append(panne)
            if len(self.pannes) > 1 or not neufs and not self.don.jetons():
                self.raison = 'panne'
        self.dire(deposes=self.deposes, **self.compte())

    def montrer(self, w, ident):
        """Ce qui a été déposé, en clair : une donnée, montrée telle quelle."""
        t = next((p for g in self.W.CREES for p in w.pages[g] if p['identifiant'] == ident), None)
        sujet = w.prob.get(self.W.sujet_de(w, t)) if t is not None else None
        verdict = t['verdict'] if t is not None else ''
        seul = self.agent.get('famille') == 'local' and bool(verdict)      # un modèle local ne suffit pas à écarter une question : un autre agent doit confirmer
        return {'id': ident, 'genre': ident.split('-')[0], 'a_confirmer': seul, 'titre': conduite.court(sujet.titre if sujet is not None else '', 200), 'verdict': conduite.court(verdict, 60)}

    # ------------------------------------------------------------ les comptes
    def compte(self):
        d = self.don
        return {'jetons': d.jetons(), 'part': round(min(1.0, d.part(self.prix)), 4), 'avance': round(min(1.0, d.avance(self.prix)), 4), 'points': round(d.points(), 1) if d.genre == 'part' else None,
                'dollars': round(d.estimes(self.prix), 4) if d.genre == 'dollars' else None}

    def faire(self):
        self.dire(phase='arrete' if self.raison else 'prepare', travail=self.travail, genre=self.don.genre, valeur=self.don.valeur, fenetre=self.don.fenetre, debut=int(self.debut), deposes=[], **self.compte())
        try:
            while not self.raison:
                t = self.prochaine()
                if not t:
                    self.raison = self.raison or 'fini'
                    break
                self.une_tache(*t)
        except Exception as e:                                 # une faute à nous. Ce qui a été donné l'a été : le reçu s'écrit quand même, et l'écran la montre
            self.pannes.append('%s : %s' % (type(e).__name__, e))
            self.raison = self.raison or 'erreur'
        return self.recu()

    def recu(self):
        d = self.don
        return {'le': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'travail': self.travail, 'agent': self.agent['cle'], 'offre': self.agent.get('offre'), 'raison': self.raison,
                'secondes': round(time.time() - self.debut), 'jetons': d.jetons(), 'bruts': d.bruts(), 'dollars': round(d.dollars, 4), 'genre': d.genre, 'valeur': d.valeur, 'fenetre': d.fenetre,
                'points': round(d.points(), 1) if d.genre == 'part' else None, 'taches': self.tour, 'couts': self.payes, 'unite': 'secondes' if d.genre == 'minutes' else 'jetons', 'faites': self.faites, 'deposes': self.deposes, 'pannes': [conduite.court(x, 200) for x in self.pannes],
                'journal': self.bac}


def noter(a_moi, recu):
    """Le reçu, sur cet ordinateur seulement : une ligne par session."""
    with open(os.path.join(a_moi, 'recus.jsonl'), 'a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(recu, ensure_ascii=False) + '\n')

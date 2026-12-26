# -*- coding: utf-8 -*-
"""Une session : les agents de la personne font des tâches du wiki, jusqu'au don choisi. Un seul à la fois, ou plusieurs ensemble si l'ordinateur a la place (ressources.py).

Le lanceur n'a pas d'avis sur la recherche : il choisit une tâche libre, donne l'ordre écrit par « wiki.py essaim », et tient les comptes.

  Don        ce que la personne donne : des pour cent de son abonnement (lus chez l'éditeur), des dollars, des jetons, ou des minutes de son ordinateur. Un seul pour tous les agents
  Poste      un agent au travail, et ce qui n'est qu'à lui
  Session    faire() enchaîne les tâches et rend le reçu ; arreter() peut venir à tout moment d'un autre fil

L'arrêt : à 85 % du don, chaque agent est prié de conclure ; au don, on les interrompt tous ; celui qui ne répond pas, on le coupe. Une tâche ne commence pas
s'il ne reste pas de quoi la finir, avec ce que les autres vont encore prendre. La réponse en cours de chacun se termine toujours : à plusieurs, elle est comptée d'avance (en_vol) ; un léger
dépassement reste possible, et l'écran le dit.

Un fil par agent. Deux verrous, pris dans cet ordre : « choix », le lent (lire le wiki, choisir une tâche, ranger ce qu'elle a rendu), puis « verrou », le court (les listes, et l'écran).
Le garde d'un agent ne prend jamais le premier : il doit pouvoir l'arrêter à la seconde.
"""
import datetime
import functools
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
import ressources

CONCLURE, REPONDRE, PLEIN = 0.85, 12, 98                       # part du don ; secondes laissées à l'outil pour s'arrêter ; % des cinq heures où l'on s'arrête
CEINTURE = 15                                                  # dollars d'une tâche sur abonnement, au plus, tenus par l'outil lui-même : si nos comptes se trompent, il s'arrête quand même
CENTIME = 0.01                                                 # dollars : le plus petit plafond que l'outil accepte (conduite.py)
SANS_NOUVELLE, SANS_COMPTE = 90, 300                          # secondes : sans pourcentage, on le redemande à l'éditeur ; sans un seul compte de jetons, on arrête
ESSAIS, PAUSE = 3, 10                                          # lectures ratées de suite avant de dire que l'éditeur ne donne plus son pourcentage ; secondes entre deux
INCONNU = 600_000                                              # jetons comptés d'une tâche, tant qu'aucune n'a été mesurée sur cet ordinateur. Une estimation : 60 tours qui relisent 80 000 jetons, 150 000 mis en mémoire, 12 000 écrits. Ne sert qu'à faire partir le deuxième agent, et les suivants
VOIX = ('controle', 'rejeu', 'dementi')                        # les métiers qui donnent un avis : un compte n'en a qu'un par question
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


def _un_fil_a_la_fois(f):
    """Plusieurs agents comptent en même temps : une tâche soldée à moitié compterait deux fois, ou pas du tout."""
    @functools.wraps(f)
    def g(self, *a, **k):
        with self.verrou:
            return f(self, *a, **k)
    return g


class Don:
    """valeur : ce qui est donné, une fois, pour tous les agents. par_point : jetons comptés pour un point, mesurés par les sessions d'avant sur cette machine, ou None.
    « qui » : le numéro d'un agent. Les minutes sont celles de l'horloge : une heure donnée finit une heure plus tard, qu'un agent travaille ou dix."""

    def __init__(self, genre, valeur, poids, fenetre=None, pris=None, par_point=None):
        self.verrou, self.guichet = threading.RLock(), threading.Lock()      # guichet : une seule question à la fois à l'éditeur
        self.genre, self.valeur, self.poids, self.fenetre, self.avant, self.pris, self.par_point = genre, valeur, poids, fenetre, pris, pris, par_point
        self.vu_a, self.parle = 0, time.monotonic()            # où en étaient les jetons, et l'heure, quand l'éditeur a parlé pour la dernière fois
        self.finies, self.en_route, self.dollars, self.lu, self.lectures, self.passages = dict.fromkeys(conduite.JETONS, 0), {}, 0.0, False, 0, [(0.0, 0)]      # en_route : ce que la tâche de chacun a pris jusqu'ici ; lectures : combien de fois l'éditeur a parlé
        self.lue, self.neuve, self.basse = float('-inf'), float('-inf'), None      # quand la question de la dernière lecture prise en compte est partie ; celle de la semaine neuve ; une grande baisse, à confirmer : (pourcentage, départ de la question, arrivée)
        self.grosse, self.sauts = 0, {}                        # la plus grosse réponse vue, en jetons comptés ; et, pour chaque agent au travail : (la plus grosse avant son dernier compte, son dernier compte)
        self.doute = 0.0                                       # dollars que des agents partis sans compte final ont peut-être pris en plus de ce qu'on a vu : promis à personne
        self.debut = time.monotonic()

    @property
    def cours(self):
        """Ce que les tâches en route ont pris, toutes ensemble."""
        with self.verrou:
            return {k: sum(j[k] for j in self.en_route.values()) for k in conduite.JETONS}

    @cours.setter
    def cours(self, jetons):
        self.compter(jetons)

    @_un_fil_a_la_fois
    def compter(self, jetons, qui=None):
        avant, saut = self.de(qui), self.sauts.get(qui, (0, 0))
        self.en_route[qui] = jetons
        self.sauts[qui] = max(saut), max(0, self.de(qui) - avant)

    @_un_fil_a_la_fois
    def reponse(self):
        """La plus grosse réponse vue dans cette session, en jetons comptés : ce qu'un agent a pris entre deux de ses comptes."""
        return max([self.grosse, *(max(s) for s in self.sauts.values())])

    @_un_fil_a_la_fois
    def en_vol(self, n, prix=0):
        """La part du don que vont encore prendre n agents qu'on arrête maintenant : chacun finit sa réponse, déjà prise chez l'éditeur, et que personne n'a comptée. La plus grosse vue, pour chacun.
        En dollars aussi (prix : celui d'un jeton compté) : l'outil de chacun a son plafond, mais il ne le regarde qu'entre deux réponses. En minutes, rien : c'est l'horloge. Un seul agent : rien ; il peut
        dépasser d'une réponse, l'écran le dit."""
        un = self.valeur if self.genre == 'jetons' else self.valeur / prix if self.genre == 'dollars' and prix else self.valeur * (self.du_point() or self.vu_a) if self.genre == 'part' else 0
        return n * self.reponse() / un if un and n > 1 else 0.0

    def pese(self, bruts):
        return int(sum(self.poids[k] * n for k, n in bruts.items()))

    @_un_fil_a_la_fois
    def de(self, qui):
        """Les jetons comptés de la tâche en route de cet agent."""
        return self.pese(self.en_route.get(qui, {}))

    @_un_fil_a_la_fois
    def bruts(self):
        cours = self.cours
        return {k: self.finies[k] + cours[k] for k in conduite.JETONS}

    def jetons(self):
        return self.pese(self.bruts())

    @_un_fil_a_la_fois
    def solder(self, dollars, qui=None, prix=0, plafond=0):
        """La tâche de cet agent est finie : ce qu'elle a pris passe au compte de la session. Rend ces jetons-là. dollars : son compte final, ou None s'il est parti sans le donner (planté, ou coupé).
        Un don en dollars garde alors ce qu'on avait estimé ; on n'avait rien vu : tout son plafond. Et ce qui manque pour aller à ce plafond, il l'a peut-être pris : « doute ».
        Un compte de zéro, après des jetons, n'en est pas un."""
        siens = self.en_route.pop(qui, {})
        jetons = self.pese(siens)
        self.grosse = max(self.grosse, self.sauts.pop(qui, (0, 0))[0])      # sans le dernier compte : l'outil y ajoute ce qu'il n'avait pas dit en route, ce n'est pas une réponse
        if self.genre == 'dollars' and (dollars is None or jetons and not dollars):
            dollars = jetons * prix or plafond
            self.doute += max(0.0, plafond - dollars)
        self.finies, self.dollars = {k: n + siens.get(k, 0) for k, n in self.finies.items()}, self.dollars + (dollars or 0)
        return jetons

    @_un_fil_a_la_fois
    def points(self):
        """Ce que l'abonnement a perdu depuis le départ, d'après l'éditeur."""
        return max(0.0, self.pris - self.avant)

    @_un_fil_a_la_fois
    def lire(self, pris, quand=None):
        """Le pourcentage que dit l'éditeur, à l'un ou à l'autre des agents : c'est le même compte. quand : l'heure où la question est partie, ou None : à l'instant.
        Les réponses se croisent : une lente rapporte un nombre d'avant. Une baisse de plus d'un point est donc une de ces trois choses.
          - Sa question est partie avant celle de la dernière lecture prise en compte : elle est ignorée.
          - Sinon, elle est mise de côté. La lecture suivante ne baisse pas : elle est oubliée.
          - Une seconde baisse, demandée après l'arrivée de la première : la semaine est repartie de zéro. Ce qui était donné reste donné, et la suite se compte depuis la plus basse des deux.
        Une réponse d'avant la semaine neuve, arrivée après, est ignorée aussi : elle ferait bondir le compte."""
        p, ici = pris.get(self.fenetre), time.perf_counter()      # la plus fine : l'autre avance par bonds de seize millièmes sous Windows, et deux lectures s'y confondent
        quand = ici if quand is None else quand
        baisse = p is not None and p < self.pris - 1
        if p is None or quand < self.neuve or baisse and quand < self.lue:
            return
        self.lu, self.lectures, self.parle = True, self.lectures + 1, time.monotonic()
        if baisse and not (self.basse and quand >= self.basse[2]):
            self.basse = self.basse or (p, quand, ici)
            return
        if baisse:
            bas, self.neuve = min(p, self.basse[0]), self.basse[1]
            self.avant, self.pris = bas - self.points(), bas
        self.basse = None
        if p > self.pris or quand >= self.lue:
            self.lue, self.vu_a = max(self.lue, quand), self.jetons()
        if p > self.pris:
            self.pris = p
            self.passages.append((self.points(), self.jetons()))

    @_un_fil_a_la_fois
    def du_point(self):
        """Jetons comptés pour un point : mesurés dans cette session dès le deuxième passage, sinon par les sessions d'avant, sinon au moins ceux d'avant le premier passage."""
        (p1, j1), (p2, j2) = self.passages[min(1, len(self.passages) - 1)], self.passages[-1]
        return (j2 - j1) / (p2 - p1) if p2 > p1 and j2 > j1 else self.par_point or (j1 / p1 if p1 and j1 else None)

    @_un_fil_a_la_fois
    def estimes(self, prix):
        return self.dollars + sum(self.poids[k] * n for k, n in self.cours.items()) * prix

    def compteur(self):
        """Ce qui sert à comparer deux tâches : des secondes si on donne du temps, des jetons comptés sinon."""
        return int(time.monotonic() - self.debut) if self.genre == 'minutes' else self.jetons()

    @_un_fil_a_la_fois
    def part(self, prix=0):
        """Ce qui est déjà donné, de 0 à 1 et plus. C'est ce nombre qui arrête la session. Ce que l'éditeur n'a pas encore compté est estimé d'après les jetons."""
        if self.genre == 'minutes':
            return (time.monotonic() - self.debut) / (60 * self.valeur)
        n = self.du_point() if self.genre == 'part' else None
        return self.jetons() / self.valeur if self.genre == 'jetons' else self.estimes(prix) / self.valeur if self.genre == 'dollars' else (self.points() + (max(0, self.jetons() - self.vu_a) / n if n else 0)) / self.valeur

    @_un_fil_a_la_fois
    def avance(self, prix=0):
        """La même chose, plus fine : l'éditeur ne donne que des points entiers, les jetons disent où on en est entre deux."""
        n = self.du_point() if self.genre == 'part' else None
        return self.part(prix) if not n else max(self.part(), (self.points() + min(0.95, (self.jetons() - self.passages[-1][1]) / n)) / self.valeur)

    def reste(self, prix):
        """Ce qui reste à donner, dans l'unité du compteur, ou None si on ne sait pas encore traduire."""
        un = 60 if self.genre == 'minutes' else 1 if self.genre == 'jetons' else 1 / prix if self.genre == 'dollars' and prix else self.du_point() if self.genre == 'part' else None
        return un and max(0.0, self.valeur * un * (1 - self.avance(prix)))

    def reste_au_moins(self, prix):
        """La même chose, sans « je ne sais pas » : c'est ce qui laisse partir un agent de plus. Aucun point n'est encore passé ? Il en vaut donc au moins tout ce qui a été pris jusqu'à la dernière lecture, et
        le premier est peut-être presque fini : la place s'ouvre à mesure que la première tâche avance."""
        r = self.reste(prix)
        return r if r is not None else max(0.0, (self.valeur - 1) * self.vu_a) if self.genre == 'part' else 0.0


class Poste:
    """Un agent au travail : ce qui n'est qu'à lui. question : celle dont parle sa tâche, ou son lot."""

    def __init__(self, numero, nom, metier, vise, question, titre):
        self.numero, self.nom, self.metier, self.vise, self.question, self.titre, self.fait, self.sur = numero, nom, metier, vise, question, titre, 'ouvre', ''
        self.debut, self.choisie = time.monotonic(), time.perf_counter()      # choisie : l'heure la plus fine, pour ne pas prendre le wiki d'avant pour celui d'après
        self.conducteur = self.presse = None                   # presse : pourquoi l'agent n'a pas fini de lui-même, 'conclu', 'arret', 'temps', ou 'part' (il a pris toute sa part des dollars)
        self.pris, self.plafond, self.partage, self.fautif = 0, 0.0, False, False      # jetons soldés ; dollars que son outil ne dépassera pas ; d'autres ont eu leur part ; c'est sa panne qui arrête la session

    def dit(self):
        return {k: getattr(self, k) for k in ('numero', 'metier', 'titre', 'fait', 'sur')}


class Session:
    def __init__(self, depot, a_moi, agent, don, travail, sujets, dire, equivalences, payant=False, payer_avec_la_cle=False, deja=(), couts=None, plus=(), minutes=None, relire=lambda: None, premier=None, parmi=lambda: None, nom=lambda: None,
                 places=lambda ages: (1, 'reglage'), annonce=1, reseau=None):
        self.depot, self.a_moi, self.agent, self.don, self.travail, self.sujets = depot, a_moi, agent, don, travail, list(sujets)
        self.dire, self.payant, self.payer, self.plus = dire, payant, payer_avec_la_cle, plus
        self.premier, self.parmi = premier, parmi              # le métier à faire d'abord, si la personne l'a dit ; combien d'ordinateurs travaillent, demandé à chaque tirage
        self.nom = nom                                         # « Mon nom au tableau », relu à chaque tâche : la personne a pu changer d'avis
        self.places = places                                   # (combien d'agents l'ordinateur permet maintenant, ce qui limite), d'après l'âge de ceux qui travaillent (ressources.py). Sans rien dire : un à la fois
        self.annonce = annonce                                 # le nombre d'agents que l'écran a montré quand la personne a cliqué : jamais plus, du début à la fin, quoi que dise l'ordinateur ensuite
        self.reseau = reseau                                   # ce que font les autres sessions (reseau.py), ou None : elle travaille alors comme si elle était seule
        self.minutes, self.relire, self.metiers = dict(MINUTES, **(minutes or {})), relire, agent.get('metiers') or tuple(MINUTES)      # un modèle local n'a qu'un métier
        self.W, self.ici = wiki(depot), os.path.join(depot, 'wiki')
        self.couts, self.payes, self.prix = dict(couts or {}), [], float(equivalences.get('dollars_par_million') or 0) / 1e6
        self.raison, self.debut = None, time.time()
        self.bac, self.deja, self.deposes, self.pannes = 'essaim-' + secrets.token_hex(3), set(deja), [], []
        self.ouvertes, self.faites = [], []                    # les tâches de cette session ; celles qui ne sont plus à refaire d'ici, même dans une autre session : c'est ce que garde le reçu
        self.tour, self.halte, self.presse = 0, threading.Event(), None      # presse : comme celle d'un poste, pour qui est gardé hors d'une tâche
        self.postes, self.questions, self.ensemble = {}, {}, 0      # les agents au travail, par ce que vise leur tâche ; de quelle question parle chaque tâche choisie ; le plus d'agents ouverts en même temps
        self.permis, self.manque, self.lu, self.relit = (1, 'reglage'), None, (0.0, None), None      # le dernier mot de l'ordinateur ; ce qui a manqué au dernier choix, 'don' ou 'taches' ; le wiki, et l'heure de sa lecture ; le fil qui redemande le pourcentage
        self.choix, self.verrou, self.bouge, self.dites = threading.RLock(), threading.RLock(), threading.Event(), None      # dites : la dernière place dite à l'écran ; bouge : un agent a fini, ou la personne a changé un réglage

    # ------------------------------------------------------------ quoi faire
    def _lire(self, depuis=None):
        """Le wiki, lu après l'instant « depuis », ou maintenant. Dix agents arrêtés ensemble se partagent une lecture. Un autre agent efface sa réservation pendant qu'on lit : on relit."""
        with self.choix:
            if depuis is None or self.lu[0] <= depuis:
                for k in range(5):
                    quand = time.perf_counter()
                    try:
                        self.lu = quand, self.W.Wiki(self.ici)
                        break
                    except OSError:
                        if k == 4:
                            raise
                        time.sleep(0.1)
            return self.lu[1]

    def _cle(self, nom):
        """Un nom d'agent, comme l'outil les compare."""
        return tuple(self.W.cle_mot(nom))

    def libres(self, w, metier):
        """Les tâches libres de ce métier, sans celles que le dépôt refuserait d'ici : juger son propre travail, ou donner un second avis sur un sujet (règle du wiki, « voix »).
        « relit » : cette machine ne sait pas prouver un calcul (selon_la_machine). Le métier « rejeu » lui est retiré, sauf pour relire un contrôle : des lectures et des recherches.
        Un sujet que la personne a choisi elle-même se retente autant de fois qu'elle le veut.
        Tous les agents déposent sous le même compte : une question où l'un d'eux travaille est déjà prise pour qui donnerait un avis, et ce qu'il vient d'écrire est à nous, même s'il n'a pas fini."""
        nom = {v: k for k, v in self.W.SANS_ACCENT.items()}.get(metier, metier)
        nous = self.deja | {d['id'] for d in self.deposes}
        if self.postes:
            noms = {self._cle(p.nom) for p in self.postes.values()}
            nous |= {t['identifiant'] for g in self.W.CREES for t in w.pages[g] if self._cle(t['agent']) in noms}
        dites = {self.W.voix(t) for g in self.W.CREES for t in w.pages[g] if t['identifiant'] in nous} if metier in VOIX else ()
        occupees = {p.question for p in self.postes.values()} if metier in VOIX else ()
        local = self.agent.get('famille') == 'local'
        return [(metier, v, i) for v, i, prise in self.W.taches(w)[nom]
                if (metier in self.metiers or metier == 'rejeu' and self.agent.get('relit') and v.startswith(REFAIT['chercher'])) and not prise and v not in self.ouvertes and (v in self.sujets or v not in nous) and (v if v.startswith('tent-') else i) not in dites
                and i not in occupees and not (local and self.W.pas_a_un_local(w, nom, v, i))]

    def _conseil(self, demander, sinon):
        """Ce que le tableau du réseau en pense, ou « sinon » : une faute chez lui n'arrête pas la session, qui choisit alors comme si elle était seule. La page en reçoit le code."""
        try:
            return demander()
        except Exception:
            self.reseau.en_faute('choix')
            return sinon

    def tirees(self, w, metier, de='tent-'):
        """Les tâches libres de ce métier, celle à faire d'abord en tête. de : ce qu'on refait, une réponse ou un contrôle. Un contrôle, seulement si une question l'attend : il lui manque sa troisième
        voix, ou un seul avis « déjà fait » l'arrête. L'outil range ceux-là sous zéro (« rang_rejeu ») ; les autres, presque tous sur des questions closes, passeraient devant celles qui restent à contrôler.
        Le tirage se fait entre les tâches que personne d'autre n'a prises ; celles des autres viennent après, et ne se tirent que s'il ne reste qu'elles (reseau.py)."""
        nom = {v: k for k, v in self.W.SANS_ACCENT.items()}.get(metier, metier)
        liste = [(v, i, None) for _, v, i in self.libres(w, metier) if metier != 'rejeu' or v.startswith(de) and (de == 'tent-' or self.W.rang_rejeu(w, v) < 0)]
        a_eux, parmi = [], self.parmi()
        if self.reseau:
            (liste, a_eux), parmi = self._conseil(lambda: (self.reseau.separer(metier, liste, self.bac), self.reseau.parmi(parmi, self.W, w, self.bac)), ((liste, []), parmi))
            liste, a_eux = (liste, a_eux) if liste else (a_eux, [])
        return [(metier, v, i) for v, i, _ in en_tete(self.W, w, nom, liste, '%s-%d' % (self.bac, self.tour), parmi) + a_eux]

    def prochaine(self):
        w = self._lire()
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
        if self.reseau and not self.sujets:                    # ce que d'autres ont pris à la fin, ce qui manque le plus d'abord, puis selon la force de cet ordinateur et du don. Un sujet choisi par la personne ne bouge pas
            suite = self._conseil(lambda: self.reseau.ordonner(self, w, suite), suite)
        if self.premier and not self.sujets:
            suite = self.tirees(w, self.premier, REFAIT[self.travail])[:1] + suite
        for m, v, i in suite:
            if not self.ouvertes or self._assez(m):            # la première part toujours : la personne a demandé un travail
                self.questions[v] = i
                return m, v, w.prob[i].titre if i in w.prob else ''
        self.manque = 'don' if suite else 'taches'
        if suite and not self.postes:                          # d'autres travaillent encore ? Ils prendront peut-être moins que prévu : ce n'est pas fini
            self.raison = self.raison or ('panne' if self.don.doute > max(0, self._disponible()) else 'reste_trop_peu')      # panne : il reste peut-être de l'argent, mais un agent est parti sans dire ce qu'il a pris

    def _attendu(self, metier):
        """Ce qu'une tâche de ce métier va prendre, en jetons comptés : le plus cher vu ici ; un métier jamais mesuré est tenu pour le plus cher des autres."""
        return self.couts.get(metier) or max(self.couts.values(), default=0) or INCONNU

    def _assez(self, metier):
        """Reste-t-il de quoi finir cette tâche, en comptant ce que celles des autres agents vont encore prendre ? Une tâche qui a déjà dépassé son prix en prendra bien encore un quart."""
        d, moins = self.don, max(self.couts.values(), default=0)
        reste = d.reste(self.prix)
        if not self.postes:
            cout = self.couts.get(metier, moins)
            return (cout <= reste if reste is not None else d.part(self.prix) < CONCLURE) and (d.genre != 'dollars' or self._payable(cout))
        if d.avance(self.prix) + d.en_vol(len(self.postes), self.prix) >= CONCLURE:      # les autres sont priés de conclure : ce n'est pas le moment de commencer
            return False
        if d.genre == 'minutes':                               # l'horloge est la même pour tous : une tâche de plus n'enlève rien aux autres
            return self.couts.get(metier, moins) <= reste
        cout = self._attendu(metier)
        encore = sum(max(self._attendu(p.metier) - p.pris - d.de(p.numero), self._attendu(p.metier) / 4) for p in self.postes.values())
        vol = (len(self.postes) + 1) * d.reponse() if d.genre != 'dollars' else 0      # à l'arrêt, chacun finit sa réponse, lui compris
        return cout + encore + vol <= d.reste_au_moins(self.prix) and (not self._facture() or self._payable(cout))

    def _facture(self):
        """Ce don peut-il devenir une facture ?"""
        return self.don.genre == 'dollars' or self.payant and self.don.genre == 'jetons'

    def _payable(self, jetons):
        """Ce qui n'est promis à personne paie-t-il une tâche de ce prix ?"""
        return max(CENTIME, jetons * self.prix) <= self._disponible()

    def _disponible(self):
        """Les dollars pas encore promis : ce qui reste du don, moins le plafond donné à l'outil de chaque agent au travail, et moins le doute laissé par ceux qui sont partis sans compte final : chacun d'eux
        compte donc pour son plafond entier. Leur somme ne dépasse jamais le don, même si nos comptes se trompent.
        En jetons peut-être facturés : une fois et demie leur prix, un peu de marge pour nos estimations. Là, le don est en jetons, et ceux qu'on a vus restent comptés."""
        d = self.don
        return (d.valeur - d.dollars - d.doute if d.genre == 'dollars' else 1.5 * self.prix * max(0, d.valeur - d.pese(d.finies))) - sum(p.plafond for p in self.postes.values())

    def _plafonner(self, metier):
        """(ce que l'outil de cet agent ne dépassera pas de lui-même, en dollars ; d'autres ont-ils, ou auront-ils, le leur ?). Seul, il a tout ; à plusieurs, chacun sa part, et au moins deux fois ce que sa tâche doit coûter."""
        if not self._facture():
            return CEINTURE, False
        libre = self._disponible()
        part = min(libre, max(2 * self._attendu(metier) * self.prix, libre / max(1, self.permis[0] - len(self.postes))))
        au_centime = int(100 * part + 1e-6) / 100                # l'outil arrondit : vers le bas, sinon six parts de 1,67 dépassent 10 dollars
        return au_centime if self.don.genre == 'dollars' else min(CEINTURE, au_centime), part < libre or bool(self.postes)

    # ------------------------------------------------------------ les postes
    def _inscrire(self, metier, vise, titre):
        """La tâche est à un agent dès cet instant : le choix suivant ne la voit plus, ni sa question, ni les dollars promis à son outil."""
        with self.choix, self.verrou:
            self.tour += 1
            self.ouvertes.append(vise)
            p = Poste(self.tour, '%s-%s-%d' % (metier, self.bac[7:], self.tour), metier, vise, self.questions.get(vise, vise), titre)
            p.plafond, p.partage = self._plafonner(metier)
            self.postes[vise] = p
            return p

    def _retirer(self, vise):
        with self.choix, self.verrou:
            if self.postes.pop(vise, None):
                self.dire(agents=self.equipe(), **(list(self.postes.values())[-1].dit() if self.postes else {}))
        self.bouge.set()

    def equipe(self):
        """Une ligne par agent au travail, pour l'écran."""
        with self.verrou:
            return [p.dit() for p in sorted(self.postes.values(), key=lambda p: p.numero)]

    def ages(self):
        return [time.monotonic() - p.debut for p in list(self.postes.values())]

    def reveiller(self):
        """La personne a changé le réglage de l'ordinateur : il compte tout de suite, pas au prochain regard."""
        self.bouge.set()

    def _dit(self, moi, fait, sur='', **k):
        """Ce que fait un agent : sur sa ligne, et dans les champs d'une session à un seul, où l'on voit celui qui a parlé en dernier."""
        with self.verrou:
            if moi is not self:
                moi.fait, moi.sur = fait, sur
                k = dict(k, **moi.dit())
            self.dire(**dict(k, fait=fait, sur=sur, agents=self.equipe()))

    # ------------------------------------------------------------ une tâche
    def ordre(self, nom, metier, vise):
        W, ou = self.W, '%s/%s' % (self.bac, nom)
        long = {v: k for k, v in W.SANS_ACCENT.items()}.get(metier, metier)
        n = int(self.minutes[metier])
        outil, voisin = ('python ' + droits.refaire([os.path.join(self.depot, *x)]) for x in (('wiki', 'outils', 'wiki.py'), ('cosmos', 'nouveaute.py')))
        return W.ORDRE.format(nom=nom, ici=self.ici.replace(os.sep, '/'), pour='%s --vise %s' % (metier, vise), consigne=W.CONSIGNES[long], bac=ou, minutes=n, prise=n + W.ESSAIM_MARGE,
                              outil=outil, fin=W.FINS.get(long, W.RENDS).format(bac=ou, outil=outil, voisin=voisin)) + PLUS.format(bac=ou, lire='Get-Content -Encoding utf8' if sys.platform == 'win32' else 'cat') + (self.reseau.accueillir(self, nom) if self.reseau else '')

    def arreter(self, raison='personne'):
        """Tous les agents : le garde de chacun regarde « raison ». Sans verrou : un signal peut passer par ici."""
        self.raison = self.raison or raison
        self.halte.set()

    def _garder(self, c, fin, pret):
        """Un fil à part pour chaque agent, car il peut se taire longtemps : le don, le temps, l'arrêt demandé, l'arrêt forcé."""
        moi = next((p for p in list(self.postes.values()) if p.conducteur is c), self)
        conclu = demande = None
        d, debut = self.don, time.monotonic()
        while not pret.wait(0.25):
            vol = d.en_vol(len(self.postes), self.prix)
            if not self.raison and d.part(self.prix) + vol >= 1:
                self.raison = 'don' if d.genre != 'part' or d.points() >= d.valeur else 'estime'
            if not self.raison and d.genre == 'part' and time.monotonic() - max(d.parle, debut) > SANS_NOUVELLE:
                with self.verrou:                              # l'éditeur ne dit plus rien, à aucun agent : on le lui demande, une fois pour tous, sans attendre sa réponse ici
                    if not (self.relit and self.relit.is_alive()):
                        self.relit = threading.Thread(target=self._redemander, args=(pret,), daemon=True)
                        self.relit.start()
            if not self.raison and d.genre in ('jetons', 'dollars') and not c.annonce and time.monotonic() - debut > SANS_COMPTE:
                self.raison = 'illisible'
            coupe = self.raison or time.time() > fin
            if coupe and demande is None:
                demande, moi.presse = time.time(), moi.presse or ('arret' if self.raison else 'temps')
                c.interrompre()
                if self.raison or len(self.postes) < 2:        # le temps d'une seule tâche est fini : l'écran ne dit pas que toutes s'arrêtent
                    self.dire(phase='arrete')
            elif demande and time.time() - demande > REPONDRE:
                return c.couper()
            elif not conclu and not coupe and d.avance(self.prix) + vol >= CONCLURE:
                conclu, moi.presse = True, 'conclu'
                c.conclure(DIT_CONCLURE)
                self._dit(moi, 'conclut')

    def _redemander(self, pret):
        if not self._relu(pret) and not pret.is_set():         # il ne le dit plus du tout : on ne donne pas à l'aveugle
            self.arreter('illisible')

    def _relu(self, assez):
        """Le pourcentage, redemandé à l'éditeur. Une lecture ratée ne dit rien : un réseau qui tousse n'arrête pas un travail de deux heures. Faux : trois de suite n'ont rien donné.
        Un seul agent demande à la fois ; ce qu'il apprend, ou ce que l'éditeur dit entre-temps à un autre, vaut pour tous."""
        vues, guichet = self.don.lectures, self.don.guichet
        while not guichet.acquire(timeout=0.2):
            if assez.is_set():
                return False
        try:
            for k in range(ESSAIS):
                if self.don.lectures != vues:
                    return True
                if k and assez.wait(PAUSE):
                    break
                quand = time.perf_counter()
                try:
                    pris = self.relire() or {}
                except (OSError, ValueError, KeyError, TypeError):
                    pris = {}
                if assez.is_set():
                    break
                if pris.get(self.don.fenetre) is not None:
                    self.don.lire(pris, quand)
                    return True
            return self.don.lectures != vues
        finally:
            guichet.release()

    def une_tache(self, metier, vise, titre):
        """Une tâche, du choix au dépôt, dans le fil de son agent. faire() l'a déjà inscrite, et rendra sa place quand tout sera fini ; sinon, c'est ici."""
        if not re.fullmatch('(?:prob|lot|tent|controle|rejeu)-' + droits.SIGNES, vise):
            raise ValueError('identifiant inattendu')
        inscrite = self.postes.get(vise)
        try:
            self._mener(inscrite or self._inscrire(metier, vise, titre))
        finally:
            if not inscrite:
                self._retirer(vise)

    def _mener(self, moi):
        W, metier, vise, nom, d = self.W, moi.metier, moi.vise, moi.nom, self.don
        ou = os.path.join(self.ici, self.bac, nom)
        os.makedirs(ou)
        ordre = self.ordre(nom, metier, vise)
        with open(os.path.join(ou, 'ordre.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(ordre)
        avant, lectures = W.deposes(self._lire(moi.choisie)), d.lectures
        if not self.raison:
            self._dit(moi, 'ouvre', phase='travaille')
        panne, pret, dollars, solde = None, threading.Event(), 0, False
        if self.raison:                                        # arrêtée pendant la préparation : l'agent n'est pas ouvert du tout
            return
        with open(ou + '.jsonl', 'wb', buffering=0) as journal:         # à côté de son dossier, pas dedans : l'agent n'y écrit pas
            try:
                c = conduite.conducteur(self.agent)(self.agent, self.ici, conduite.environnement(self.payer or self.agent.get('famille') == 'autre', self.a_moi, ou, vise, self.nom()),
                                                    ordre, metier, vise, self.bac + '/' + nom, moi.plafond, journal, self.plus)
            except OSError as e:
                self.raison = self.raison or 'panne'
                self.pannes.append(type(e).__name__)
                return
            if self.raison:                                    # arrêtée pendant que le programme s'ouvrait : coupé avant d'avoir rien fait, sans attendre le garde. Rien vu, rien compté
                return c.couper()
            with self.verrou:
                moi.conducteur = c
                self.ensemble = max(self.ensemble, sum(p.conducteur is not None for p in self.postes.values()))
            garde = threading.Thread(target=self._garder, args=(c, time.time() + 60 * self.minutes[metier], pret), daemon=True)
            garde.start()
            suite = c.suivre()
            partie, dernier = [time.perf_counter()] * 2           # partie : l'heure où la question de la réponse en cours est partie, ou un peu avant. Un outil dit le pourcentage avant les jetons de sa réponse, l'autre après : l'avant-dernier compte vaut pour les deux
            try:
                for e in suite:
                    if 'jetons' in e:
                        d.compter(e['jetons'], moi.numero)
                        partie, dernier = dernier, time.perf_counter()
                        with self.verrou:
                            self.dire(**self.compte())
                    if 'pris' in e:
                        d.lire(e['pris'], partie)
                        if e.get('payant') and not self.payant:
                            self.arreter('payant')             # des crédits payants servent, et la personne n'a pas dit oui
                        elif e.get('refuse') or e['pris'].get('cinq_heures', 0) >= PLEIN and d.fenetre != 'cinq_heures':
                            self.arreter('limite')
                    if e.get('cle') and not self.payant:
                        self.arreter('payant')
                    if e.get('plafond'):
                        if moi.partage:                        # sa part à lui, pas le don : les autres continuent
                            moi.presse = 'part'
                        else:
                            self.arreter('don')
                    if 'fait' in e:
                        self._dit(moi, e['fait'], e['sur'])
                    if e.get('inconnu'):
                        moi.fautif = not self.raison
                        self.arreter('panne')                  # la tâche suivante buterait au même endroit
                    if 'fin' in e:
                        panne, dollars, solde = e['fin'], e['dollars'], True
                        moi.pris += d.solder(e['dollars'], moi.numero, self.prix, moi.plafond)
            finally:
                suite.close()                                  # même si l'erreur est de nous : l'agent ne continue pas seul
                pret.set()
                garde.join(2)
                moi.pris += d.solder(0 if solde else None, moi.numero, self.prix, moi.plafond)      # parti sans compte final : ce qu'on a compté au fil de l'eau
        parti = time.perf_counter()                            # avant le verrou : ceux qui l'attendaient ensemble se partagent la lecture du premier
        with self.choix:                                       # d'un seul tenant : entre le dépôt d'un agent et sa ligne dans « deposes », personne ne choisit
            w = self._lire(parti)
            restes = [W.vrai_chemin(self.ici, x.chemin) for i in [*w.prob, *w.lots] for x in w.prises(i) if x['agent'] == nom]      # l'agent est parti sans rendre sa place
            neufs = self._de_lui(w, W.deposes(w) - avant, moi)
            presse = moi.presse or self.presse
            if neufs or presse == 'temps' or not (presse or self.raison or panne):      # rien déposé, et arrêté par nous, par la personne ou par une panne : la tâche reste à faire. Elle a eu
                self.faites.append(vise)                       # tout son temps, ou l'agent a fini sans rien rendre : la relancer à chaque session donnerait la même chose
            self.deposes += [self.montrer(w, n) for n in neufs]
            n = int(time.monotonic() - moi.debut) if d.genre == 'minutes' else moi.pris
            self.payes.append([metier, n, bool(neufs)])
            if neufs or presse == 'part':
                self.couts[metier] = max(n, self.couts.get(metier, 0))
        self._rendre(restes)
        if d.genre in ('jetons', 'dollars') and not self.raison and not c.annonce and not dollars:
            self.raison = 'illisible'                          # l'outil annonce toujours zéro : la tâche suivante ne serait pas mieux comptée
        if d.genre == 'part' and not self.raison:              # l'éditeur n'a rien dit pendant la tâche, à personne : on le lui demande ; il ne dit toujours rien : on ne donne pas à l'aveugle
            if d.lectures == lectures and not self._relu(self.halte):
                self.raison = self.raison or 'illisible'
        with self.verrou:
            if panne and (not self.raison or moi.fautif):      # celle d'un agent que nous avons arrêté n'en est pas une
                self.pannes.append(panne)
                if len(self.pannes) > 1 or not neufs and not d.jetons():
                    self.raison = 'panne'
            self.dire(deposes=list(self.deposes), **self.compte())

    @staticmethod
    def _rendre(places):
        """Efface les réservations d'un agent parti. Windows refuse tant qu'un autre programme en lit une : on réessaie deux secondes, puis on la laisse finir seule, elle porte son heure de fin.
        Jamais une session arrêtée pour ça."""
        for f in places:
            for _ in range(20):
                try:
                    os.remove(f)
                except FileNotFoundError:
                    break
                except OSError:
                    time.sleep(0.1)
                else:
                    break

    def _de_lui(self, w, neufs, moi):
        """Parmi ce qui est arrivé pendant sa tâche, ce que cet agent a déposé : chaque page dit le nom de son auteur, et l'outil n'en laisse pas prendre un autre."""
        siens, autres = {d['id'] for d in self.deposes}, {self._cle(p.nom) for p in self.postes.values() if p is not moi}
        auteurs = {t['identifiant']: self._cle(t['agent']) for g in self.W.CREES for t in w.pages[g]} if autres else {}
        return sorted(x for x in neufs if x and x not in siens and auteurs.get(x) not in autres)      # sans nom : une page qu'un autre est en train d'écrire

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

    # ------------------------------------------------------------ plusieurs à la fois
    def faire(self):
        """Tant qu'il y a de la place, du travail et de quoi le finir : un agent de plus, chacun dans son fil. Le choix, lui, se fait ici : un à la fois. Rend le reçu quand tous ont fini."""
        self.dire(phase='arrete' if self.raison else 'prepare', travail=self.travail, genre=self.don.genre, valeur=self.don.valeur, fenetre=self.don.fenetre, debut=int(self.debut), deposes=[], agents=[], annonce=self.annonce, permis=None, limite=None, **self.compte())
        fils = []
        try:
            while not self.raison:
                permis, limite = self._place()
                if len(self.postes) < permis:
                    t, seul = self._choisir()
                    if t:
                        self._annoncer(permis, limite)
                        fils.append(threading.Thread(target=self._travailler, args=t, daemon=True))
                        fils[-1].start()
                        continue
                    if seul:                                   # rien à prendre, et personne au travail qui pourrait en apporter
                        self.raison = self.raison or 'fini'
                        break
                    permis, limite = len(self.postes), self.manque
                self._annoncer(permis, limite)
                self._attendre()
        except Exception as e:
            self._faute(e)
        for f in fils:
            f.join()
        return self.recu()

    def _place(self):
        """(combien d'agents l'ordinateur permet maintenant, ce qui limite). Jamais moins d'un : la personne l'a demandé, et un seul tient partout. L'attente ne vaut que pour le deuxième et les suivants :
        quelqu'un joue ; rien n'est coupé, ils attendent. La session, elle, n'attend jamais à vide. Et jamais plus que ce que l'écran a annoncé : pour plus, la personne arrête et relance."""
        n, limite = self.places(self.ages())
        self.permis = (self.annonce, 'annonce') if self.annonce < n else (max(1, n), limite)
        return self.permis

    def _choisir(self):
        """(la tâche choisie, déjà inscrite, ou None ; personne d'autre ne travaillait-il ?)"""
        with self.choix:
            seul, t0 = not self.postes, time.perf_counter()
            t = self.prochaine()
            if t:
                self._inscrire(*t).choisie = t0                # le wiki lu pour choisir sert aussi à dire ce qui était là avant elle
            return t, seul

    def _travailler(self, metier, vise, titre):
        try:
            self.une_tache(metier, vise, titre)
        except Exception as e:                                 # une faute à nous. Ce qui a été donné l'a été : le reçu s'écrit quand même, et l'écran la montre
            self._faute(e)
        finally:
            self._retirer(vise)

    def _faute(self, e):
        with self.verrou:
            self.pannes.append('%s : %s' % (type(e).__name__, e))
            self.arreter('erreur')

    def _annoncer(self, permis, limite):
        if self.dites != (permis, limite, bool(self.postes)):
            self.dites = permis, limite, bool(self.postes)
            self.dire(permis=permis, limite=limite, **({} if self.postes or self.raison else {'phase': 'prepare'}))      # personne au travail : le suivant se choisit

    def _attendre(self):
        """Jusqu'à ce qu'un agent finisse, qu'on arrête, ou qu'il soit temps de regarder encore l'ordinateur et la liste des tâches."""
        fin = time.monotonic() + ressources.RELIRE
        while not self.raison and time.monotonic() < fin and not self.bouge.wait(0.25):
            pass
        self.bouge.clear()

    def recu(self):
        d = self.don
        return {'le': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'travail': self.travail, 'agent': self.agent['cle'], 'offre': self.agent.get('offre'), 'raison': self.raison,
                'secondes': round(time.time() - self.debut), 'jetons': d.jetons(), 'bruts': d.bruts(), 'dollars': round(d.dollars, 4), 'genre': d.genre, 'valeur': d.valeur, 'fenetre': d.fenetre,
                'points': round(d.points(), 1) if d.genre == 'part' else None, 'taches': self.tour, 'ensemble': self.ensemble, 'couts': self.payes, 'unite': 'secondes' if d.genre == 'minutes' else 'jetons', 'faites': self.faites, 'deposes': self.deposes, 'pannes': [conduite.court(x, 200) for x in self.pannes],
                'journal': self.bac}


def noter(a_moi, recu):
    """Le reçu, sur cet ordinateur seulement : une ligne par session."""
    with open(os.path.join(a_moi, 'recus.jsonl'), 'a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(recu, ensure_ascii=False) + '\n')

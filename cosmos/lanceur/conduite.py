# -*- coding: utf-8 -*-
"""Conduire l'agent de la personne : l'ouvrir avec des droits étroits, suivre ce qu'il fait et ce qu'il consomme, lui dire de conclure, l'arrêter.

Un conducteur par sorte d'agent, la même forme pour tous (pour brancher le sien : BRANCHER.md) :
  suivre()       les événements, un par un, jusqu'à la fin de la tâche :
                   {'jetons': {neuf, relu, mis_en_memoire, ecrit_par_l_agent}}    tout ce que la tâche a consommé jusqu'ici
                   {'pris': {semaine: %, cinq_heures: %}, 'payant': booléen}      ce que l'éditeur dit de l'abonnement
                   {'fait': mot, 'sur': texte}                                    ce que l'agent est en train de faire
                   {'cle': booléen}                                               l'outil paie avec une clé d'API
                   {'fin': None | texte de la panne, 'dollars': nombre ou None}
  conclure(t)    un mot glissé à l'agent pendant qu'il travaille
  interrompre()  arrêt demandé : l'outil rend son compte final
  couper()       arrêt forcé

L'ordre de la tâche passe par l'entrée du programme, ou par un fichier. Rien de ce qui vient du wiki ou d'une édition n'entre dans une ligne de commande :
seulement un métier, un identifiant et un nom de dossier, contrôlés signe par signe.
"""
import json
import os
import queue
import re
import shlex
import sys
import threading
import urllib.parse

import agents
import droits

JETONS = ('neuf', 'relu', 'mis_en_memoire', 'ecrit_par_l_agent')
FENETRES = {'seven_day': 'semaine', 'five_hour': 'cinq_heures'}
SIGNES_PAR_JETON = 3.5                                         # pour estimer ce que l'agent écrit, en attendant le compte exact de la fin

# Ce que Codex met dans une demande d'accord, d'après le schéma que son serveur publie lui-même, version 0.179 (« codex app-server generate-json-schema »), et « availableDecisions »,
# vu en vrai. Une version suivante ajoute un champ ? On ne sait pas ce qu'il demande : la réponse est non, et la session s'arrête en le disant.
DEMANDE_CODEX = {'item/commandExecution/requestApproval': {'approvalId', 'command', 'commandActions', 'cwd', 'environmentId', 'itemId', 'kind', 'networkApprovalContext', 'proposedExecpolicyAmendment',
                                                           'proposedNetworkPolicyAmendments', 'reason', 'startedAtMs', 'threadId', 'turnId', 'availableDecisions'},
                 'item/fileChange/requestApproval': {'grantRoot', 'itemId', 'reason', 'startedAtMs', 'threadId', 'turnId', 'availableDecisions'}}
# Ce que Codex peut faire ou dire dans une session, d'après le même schéma. Une commande et une écriture passent par nous ; le reste de la liste ne touche à rien d'ici. Tout autre genre arrête
# la session : l'outil d'un serveur que la personne a branché, une image lue, un autre agent, ou un genre d'une version suivante.
JUGES, SANS_EFFET = ('commandExecution', 'fileChange'), ('userMessage', 'hookPrompt', 'agentMessage', 'reasoning', 'plan', 'webSearch', 'contextCompaction', 'sleep')
# Les refus de Claude Code lui-même, avant d'avoir rien lancé : son enveloppe pour une demande mal faite ; un lieu hors de son dossier, une permission refusée (les deux vus en vrai, 23 et 24/12/2026).
REFUS_DE_CLAUDE = re.compile(r'<tool_use_error>.*</tool_use_error>|[^\n]+ is outside [^\n]+; --restricted confines [^\n]+|Permission to use \w+\b.*? has been denied\b.*', re.S)
LIGNE_MAX, JOURNAL_MAX = 8 << 20, 64 << 20                      # octets : une ligne plus longue arrête l'agent ; au-delà, le journal n'est plus écrit
REFUS = 'Refusé. Une commande de ta consigne à la fois, seule : pas de « cd », pas de « && », pas de « | ». Tes fichiers sont dans %s/, nulle part ailleurs. Pour lire ou chercher, nomme le lieu : consignes, problematiques, lots, suivi, outils ou ../atelier. « --agent » : le nom de ton dossier. Un même site ne s\'ouvre qu\'un petit nombre de fois par tâche.'
LIT_LE_WEB = ('relecture', 'tentative', 'plan', 'dementi')     # les autres métiers lisent les pages par nouveaute.py, qui respecte les refus des sites
LECTURE_MAX = 120                                              # secondes : une page dont on n'a pas vu la fin rend son site. L'outil attend dix minutes qu'un tour se libère : bien moins
PAGE = 'Page pas ouverte : %s. Pas de détour, pas d\'autre nom de client : continue sans elle, ou redemande-la plus tard si c\'est son tour qui n\'est pas venu.'
SITE_REFUSE = re.compile(r'\b(?:status code|code|HTTP|error)\W{1,3}(401|403|429)\b|\b(401|403|429)\W{1,3}(?:unauthorized|forbidden|too many requests)\b', re.I)      # la lecture ratée d'un site qui a dit non, ou « trop de demandes »

MOTS = {'prendre': 'prend', 'rendre': 'rend', 'verifier': 'verifie', 'lancer': 'calcule', **{x: 'depose' for x in ('nouvelle', 'controle', 'relecture', 'plan', 'tentative', 'rejeu', 'dementi')},
        **{x: 'bases' for x in ('controler', 'relancer', 'refaire', 'relire', 'bases', 'compter', 'second')}, **{x: 'page' for x in ('ajouter', 'site')}, 'web': 'note', **{x: 'juge' for x in ('juger', 'conclure', 'champs', 'court', 'retirer')}}


DITS = {*MOTS.values(), 'lit', 'ecrit', 'cherche', 'travaille', 'ouvre', 'conclut'}


def ce_qu_il_fait(commande):
    """Une commande du dépôt -> (mot, sur quoi) ; un mot connu de l'écran, jamais la commande."""
    m = re.search(r'(wiki|nouveaute)\.py\s+(\w+)', commande)
    return (MOTS.get(m[2], 'lit') if m else 'lit' if re.search(r'''(?:^|[\s'"])(?:get-content|cat|rg|select-string|get-childitem) ''', commande, re.I) else 'travaille'), ''


def court(t, n=120):
    t = ' '.join(str(t).split())
    return t if len(t) <= n else t[:n - 1] + '…'


def code_de(phrase, table):
    """Une phrase d'un autre de nos outils -> {code, mots}, pour qu'une page dans une autre langue sache la dire ; {} si on ne la reconnaît pas : la page la montre telle quelle. table : (code, son début) ;
    mots : ce que la phrase a de propre, un nom, un nombre, une commande."""
    return next(({'code': code, 'mots': list(m.groups())} for code, debut in table for m in [re.match(debut, phrase)] if m), {})


PATIENCE = '1200000'                                           # millisecondes, vingt minutes : nouveaute.py peut attendre son tour dix minutes sans rien dire, puis chercher ; Claude Code coupe à deux


def sans_python(env):
    """L'environnement de nos outils : aucune variable « PYTHON… » qui changerait l'interprète ou les modules qu'il charge ; et le chemin nettoyé comme le fait cosmos.sh. « wiki.py » appelle git par
    son seul nom : avec « . » dans le chemin de la personne, c'est un « git » posé dans la copie qui partait."""
    e = {k: v for k, v in env.items() if not k.upper().startswith('PYTHON') or k in ('PYTHONIOENCODING', 'PYTHONDONTWRITEBYTECODE')}
    chemin = os.pathsep.join(filter(agents.entier, e.pop('PATH', '').split(os.pathsep)))
    return dict(e, PATH=chemin) if chemin else e               # vide, il voudrait dire « là où l'on est » ; absent, c'est celui du système


NOM_AU_TABLEAU = 'WIKI_NOM_AU_TABLEAU'                          # l'outil du wiki la lit à chaque dépôt : montrer le nom du compte dans le tableau de la communauté, ou non


def au_tableau(env, choix=None):
    """Le même environnement, où cette variable dit ce que la personne a coché dans PARAMÈTRES, « oui » ou « non ». Jamais touché : elle n'y est pas, même si elle y était avant nous."""
    e = {k: v for k, v in env.items() if k.upper() != NOM_AU_TABLEAU}
    return dict(e, **{NOM_AU_TABLEAU: choix}) if choix in ('oui', 'non') else e


def hote(adresse):
    try:
        return court(urllib.parse.urlsplit(str(adresse)).hostname or '', 60)
    except ValueError:
        return ''


def permission(demande, r, non):
    """Notre réponse à Claude Code : ce qu'il lance ou ouvre (r), ou pourquoi c'est non."""
    return {'type': 'control_response', 'response': {'subtype': 'success', 'request_id': demande, 'response': {'behavior': 'allow', 'updatedInput': r} if r else {'behavior': 'deny', 'message': non}}}


def resultats(m):
    """Les gestes finis que rapporte un message de Claude Code : (numéro, erreur ?, texte)."""
    for b in m.get('content') if isinstance(m.get('content'), list) else ():
        if isinstance(b, dict) and b.get('type') == 'tool_result' and b.get('tool_use_id') is not None:
            c = b.get('content')
            yield b['tool_use_id'], b.get('is_error'), c if isinstance(c, str) else '\n'.join(str(x.get('text') or '') for x in c if isinstance(x, dict)) if isinstance(c, list) else ''


class SansFin(Exception):
    """Une ligne que l'agent ne finit pas."""


class Conducteur:
    """Un fil lit ce que dit l'agent, un autre lui parle : quoi qu'il fasse de son entrée et de sa sortie, l'arrêt n'attend jamais."""

    def __init__(self, commande, dossier, env, journal=None):
        self.journal, self.coupe, self.annonce = journal, threading.Event(), False      # annonce : l'outil a dit au moins une fois un nombre de jetons
        self.recues, self.a_dire = queue.Queue(16), queue.SimpleQueue()
        self.p = agents.ouvrir(commande, dossier, avec_nous=True, env=env)
        for t in (self._lire, self._ecrire):
            threading.Thread(target=t, daemon=True).start()

    def dire(self, o):
        self.a_dire.put((json.dumps(o, ensure_ascii=False) + '\n').encode('utf-8'))

    def _ecrire(self):
        try:
            for b in iter(self.a_dire.get, None):
                self.p.stdin.write(b)
                self.p.stdin.flush()
        except (OSError, ValueError):                          # l'agent est déjà parti, ou il ne lit pas son entrée
            pass
        try:
            self.p.stdin.close()                               # ici aussi : sinon Python s'en plaint tout seul, bien plus tard, avec ce qui n'a pas pu partir
        except (OSError, ValueError):
            pass

    def _lire(self):
        ecrit = 0
        try:
            for ligne in iter(lambda: self.p.stdout.readline(LIGNE_MAX), b''):
                if self.journal and ecrit < JOURNAL_MAX:
                    self.journal.write(ligne)
                ecrit += len(ligne)
                longue = len(ligne) >= LIGNE_MAX and not ligne.endswith(b'\n')
                self._ranger(SansFin() if longue else ligne)
                if longue:
                    break
        except (OSError, ValueError):
            pass
        self._ranger(None)

    def _ranger(self, x):
        while not self.coupe.is_set():
            try:
                return self.recues.put(x, timeout=0.2)
            except queue.Full:
                pass

    def lignes(self):
        while True:
            try:
                ligne = self.recues.get(timeout=0.2)
            except queue.Empty:
                if self.coupe.is_set():
                    return
                continue
            if ligne is None:
                return
            if isinstance(ligne, SansFin):
                raise ligne
            try:
                o = json.loads(ligne)
            except (ValueError, RecursionError):
                continue
            if isinstance(o, dict):
                yield o

    def compte(self, neuf=0, relu=0, mis=0, ecrit=0):
        self.annonce = self.annonce or any((neuf, relu, mis, ecrit))
        return {'jetons': dict(zip(JETONS, (neuf, relu, mis, ecrit)))}

    def suivre(self):
        fini = False
        try:
            for e in self._suivre():
                fini = fini or 'fin' in e
                yield e
        except SansFin:
            fini = True
            yield {'fin': 'une ligne sans fin', 'dollars': None}
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            fini = True
            yield {'fin': 'reponse %s' % type(e).__name__, 'dollars': None}      # l'outil a changé de forme : on s'arrête, on ne devine pas un compte
        finally:
            self.couper()
        if not fini:
            yield {'fin': 'parti', 'dollars': None}

    def couper(self):
        self.coupe.set()
        agents.arreter(self.p)
        self.a_dire.put(None)


class Claude(Conducteur):
    """Il cherche seul sur le web. Pour tout le reste, lire compris, il nous demande : droits.py répond, et ce qui part est ce que nous avons refait, pas ce qu'il a écrit. Il faut l'exiger
    outil par outil (REGLES) : de lui-même, il lit dans son dossier, et y lance « cat », sans rien demander (vu en vrai, 24/12/2026, version 2.1.357).
    Un outil qui se servirait de quelque chose sans demander arrête la session (_sans_demander)."""
    REGLES = json.dumps({'permissions': {'ask': ['Bash', 'Read', 'Grep', 'Write', 'Edit', 'WebFetch']}})
    LIBRES = ('WebSearch',)
    attendent = ()                                             # les pages qui attendent leur tour : à chaque agent les siennes, dès qu'il s'ouvre

    def __init__(self, agent, dossier, env, ordre, metier, vise, bac, dollars, journal=None, plus=()):
        self.metier, self.bac, self.dossier, self.fermees, self.calcul = metier, bac, dossier, droits.a_la_personne(dossier, vise, bac), not agent.get('relit')
        self.demandes, self.gestes, self.vues, self.prie = set(), {}, {}, False      # vues : les adresses ouvertes, site par site ; prie : on lui a demandé de s'arrêter
        self.attendent, self.lectures, self.refusees = set(), {}, {}      # lectures : toutes les pages qu'on suit, celles qui attendent aussi : (demande, adresse, lue) ; refusees : le code reçu, pas encore écrit dans la liste
        # « --restricted » : ses outils ne sortent pas de ce dossier et de l'atelier, avant même notre réponse ; un « cd » ne dure pas : sinon il lancerait un programme à lui sous le nom du nôtre
        super().__init__([agent['chemin'], '-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose', '--no-session-persistence',
                          '--restricted', '--safe-mode', '--strict-mcp-config', '--permission-mode', 'default', '--permission-prompt-tool', 'stdio', '--settings', self.REGLES,
                          '--max-budget-usd', '%.2f' % max(dollars, 0.01), '--add-dir', '../atelier',
                          '--tools', ','.join(['Bash', 'Read', 'Write', 'Edit', 'Grep', *self.LIBRES, *['WebFetch'] * (metier in LIT_LE_WEB)]), '--allowedTools', *self.LIBRES, *plus],
                         dossier, dict(sans_python(env), CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR='1', BASH_DEFAULT_TIMEOUT_MS=PATIENCE, BASH_MAX_TIMEOUT_MS=PATIENCE), journal)
        self.dire({'type': 'control_request', 'request_id': 'ouvrir', 'request': {'subtype': 'initialize'}})
        self.conclure(ordre)

    def repondre(self, o):
        q = o.get('request') or {}
        if q.get('subtype') != 'can_use_tool':
            return self.dire({'type': 'control_response', 'response': {'subtype': 'error', 'request_id': o.get('request_id'), 'error': 'refusé'}})
        nom, i, r = q.get('tool_name'), q.get('input') or {}, None
        self.demandes.add(q.get('tool_use_id'))
        if nom == 'Bash':
            c = droits.juger(str(i.get('command') or ''), self.metier, self.bac, self.dossier, self.fermees, self.vues, self.calcul)
            ferme = droits.declare_ferme(c)
            if ferme and droits.sites(self.dossier):           # il le déclare : c'est vrai pour tous dès maintenant, pas quand l'outil l'aura écrit
                droits.sites(self.dossier).refuse(ferme, vu=False)
            r = c and dict({k: i[k] for k in ('description',) if k in i}, command='cd %s && %s' % (droits.refaire([os.path.abspath(self.dossier)]), c))      # le dossier et la patience, c'est nous qui les fixons
        elif nom in ('Write', 'Edit'):
            c = droits.chez_lui(str(i.get('file_path') or ''), self.bac, self.dossier)
            r = c and dict(i, file_path=c)
        elif nom in ('Read', 'Grep'):
            k = 'file_path' if nom == 'Read' else 'path'       # Grep sans lieu fouillerait tout wiki/, brouillon compris
            c = droits.lisible(str(i.get(k) or ''), self.bac, self.dossier, fermees=self.fermees)
            r = c and dict(i, **{k: c})
        elif nom == 'WebFetch' and self.metier in LIT_LE_WEB:
            r = droits.adresse(str(i.get('url') or ''), self.vues) and i
            sites = r and droits.sites(self.dossier)
            if sites:                                          # la réponse part d'un autre fil, quand c'est son tour
                return self._a_son_tour(sites, o.get('request_id'), q.get('tool_use_id') or o.get('request_id'), i)
        self.dire(permission(o.get('request_id'), r, REFUS % self.bac))

    def _a_son_tour(self, sites, demande, geste, i):
        """Une page qu'il ouvre lui-même. L'attente a son fil : pendant ce temps on écoute l'agent, car c'est lui qui dit qu'une page est lue. Elle finit quand le résultat du geste arrive (_lues),
        quand l'agent est coupé, ou au bout de LECTURE_MAX."""
        adresse, lue = str(i['url']), threading.Event()
        self.attendent.add(demande)
        self.lectures[geste] = demande, adresse, lue

        def ecrire():
            code = self.refusees.pop(geste, None)
            if code:
                sites.ecrire(adresse, code)

        def partir():
            if not lue.is_set() and self._ouvrir(demande, i):
                lue.wait(LECTURE_MAX)
                ecrire()                                       # le tour encore en main : l'outil qui l'attend lira la liste en le prenant

        def attendre():
            non = sites.lire(adresse, partir, lambda: self.prie or self.coupe.is_set(), self.coupe.wait)
            if non:
                self.lectures.pop(geste, None)                 # avant de répondre : notre refus n'est pas celui d'un site
            self._ouvrir(demande, None, PAGE % court((non or 'arrêté').removeprefix('pas demandé : '), 400))      # sans effet si la réponse est partie
            if not non:
                lue.wait()                                     # la fin est venue après LECTURE_MAX : ce qu'elle dit s'écrit quand même
                ecrire()
        threading.Thread(target=attendre, daemon=True).start()

    def _ouvrir(self, demande, r, non=''):
        """Une seule réponse par demande, quel que soit le fil qui la donne. → est-ce celle-ci ?"""
        try:
            self.attendent.remove(demande)
        except KeyError:
            return False
        self.dire(permission(demande, r, non))
        return True

    def _lues(self, m):
        """Les pages dont ce message rapporte la fin : leur site est rendu. Il a refusé ? Les autres agents le savent avant d'avoir leur tour."""
        for geste, erreur, texte in resultats(m):
            _, adresse, lue = self.lectures.pop(geste, (None, None, None))
            if lue:
                dit = erreur and SITE_REFUSE.search(texte)
                if dit:
                    droits.sites(self.dossier).refuse(adresse)
                    self.refusees[geste] = int(dit[1] or dit[2])
                lue.set()

    def _rendre(self, toutes=True):
        for demande, _, lue in list(self.lectures.values()):
            if toutes or demande not in self.attendent:
                lue.set()

    def _sans_demander(self, m):
        """Le nom d'un outil qui a servi sans qu'on nous l'ait demandé, ou None. Une erreur aussi : « cat x; false » a lu x. Seul un refus de l'outil lui-même n'a rien fait."""
        for i, erreur, dit in resultats(m):
            if i in self.demandes or self.gestes.get(i) in self.LIBRES:
                continue
            if not erreur or not self.prie and not REFUS_DE_CLAUDE.fullmatch(dit.strip()):      # arrêté en plein geste, il le rend en erreur : c'est nous qui l'avons demandé
                return self.gestes.get(i) or 'inconnu'

    def conclure(self, texte):
        self.dire({'type': 'user', 'message': {'role': 'user', 'content': texte}})

    def interrompre(self):
        self.prie = True
        self.dire({'type': 'control_request', 'request_id': 'arret', 'request': {'subtype': 'interrupt'}})
        for demande in list(self.attendent):                   # il n'attend plus son tour : il peut s'arrêter tout de suite
            self._ouvrir(demande, None, PAGE % 'arrêté')

    def couper(self):
        super().couper()
        self._rendre()                                         # après : tant que le programme vit, il lit peut-être encore

    def _suivre(self):
        tours, signes, pense = {}, {}, 0
        for o in self.lignes():
            genre = o.get('type')
            if genre == 'control_request':
                if not self.gestes:                            # il n'annonce pas ses gestes, donc pas leur fin non plus : le suivant dit que celui d'avant est fini. Le vrai les annonce, et peut en faire plusieurs ensemble
                    self._rendre(toutes=False)
                self.repondre(o)
            elif genre == 'system' and o.get('subtype') == 'init':
                yield {'cle': o.get('apiKeySource') not in (None, 'none')}
            elif genre == 'system' and o.get('subtype') == 'thinking_tokens':
                pense += max(0, int(o.get('estimated_tokens_delta') or 0))
            elif genre == 'rate_limit_event':
                i = o['rate_limit_info']
                yield {'pris': {FENETRES[k]: 100 * float(v['utilization']) for k, v in (i.get('unifiedWindows') or {}).items() if k in FENETRES and v.get('utilization') is not None},
                       'payant': bool(i.get('isUsingOverage')), 'refuse': i.get('status') == 'rejected'}
            elif genre == 'assistant':
                m = o['message']
                u, i = m['usage'], m['id']
                tours[i] = (int(u.get('input_tokens') or 0), int(u.get('cache_read_input_tokens') or 0), int(u.get('cache_creation_input_tokens') or 0), int(u.get('output_tokens') or 0))
                for b in m.get('content') or []:
                    signes[i] = signes.get(i, 0) + len(b.get('text') or '') + (len(json.dumps(b.get('input'))) if b.get('type') == 'tool_use' else 0)
                    if b.get('type') == 'tool_use':
                        self.gestes[b.get('id')] = b.get('name')
                        mot, sur = self._geste(b.get('name'), b.get('input') or {})
                        yield {'fait': mot, 'sur': sur}
                e = self.compte(*(sum(t[k] for t in tours.values()) for k in range(4)))
                e['jetons']['ecrit_par_l_agent'] = pense + sum(max(t[3], int(signes.get(k, 0) / SIGNES_PAR_JETON)) for k, t in tours.items())
                yield e
            elif genre == 'user':
                self._lues(o.get('message') or {})
                sans = self._sans_demander(o.get('message') or {})
                if sans:
                    yield {'fin': 'cette version de Claude Code se sert d\'un outil sans demander : ' + court(sans, 40), 'dollars': None, 'inconnu': True}
                    return
            elif genre == 'result':
                t = [0, 0, 0, 0]
                for m in (o.get('modelUsage') or {}).values():
                    for k, nom in enumerate(('inputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens', 'outputTokens')):
                        t[k] += int(m.get(nom) or 0)
                if any(t):                                     # le compte exact, tous modèles compris
                    yield self.compte(*t)
                plafond = o.get('subtype') == 'error_max_budget_usd'
                panne = not plafond and (o.get('is_error') or o.get('subtype') != 'success')
                yield {'fin': court(o.get('result') or o.get('subtype') or 'panne', 300) if panne else None, 'dollars': float(o.get('total_cost_usd') or 0), 'plafond': plafond, 'refus': len(o.get('permission_denials') or [])}
                return

    @staticmethod
    def _geste(nom, i):
        if nom == 'Bash':
            return ce_qu_il_fait(str(i.get('command') or ''))
        if nom == 'WebSearch':
            return 'cherche', court(i.get('query') or '')
        if nom == 'WebFetch':
            return 'page', hote(i.get('url') or '')
        return ('ecrit' if nom in ('Write', 'Edit') else 'lit'), court(os.path.basename(str(i.get('file_path') or '').replace('\\', '/')), 60)


class Codex(Conducteur):
    """Le serveur de l'outil, sur son entrée et sa sortie. Il nous soumet chaque commande et chaque écriture : droits.py répond. Il ne sait pas lancer une commande refaite par nous :
    la sienne doit donc tourner dans wiki/, là où « outils/wiki.py » est bien le nôtre. Les serveurs MCP que la personne a branchés à son Codex sont coupés pour cette session : on lui
    demande ses réglages, puis le fil s'ouvre avec chacun d'eux éteint. L'un d'eux sert quand même ? La session s'arrête (SANS_EFFET)."""

    def __init__(self, agent, dossier, env, ordre, metier, vise, bac, dollars, journal=None, plus=()):
        super().__init__([agent['chemin'], 'app-server'], dossier, sans_python(env), journal)
        self.metier, self.bac, self.dossier, self.ordre, self.options = metier, bac, dossier, ordre, dict(plus)
        self.fil = self.tour = None
        self.numero, self.fichiers, self.demandes, self.vues = 3, {}, set(), {}
        self.fermees, self.calcul = droits.a_la_personne(dossier, vise, bac), not agent.get('relit')
        self.dire({'id': 1, 'method': 'initialize', 'params': {'clientInfo': {'name': 'lanceur', 'title': 'lanceur', 'version': '1'}}})
        self.dire({'method': 'initialized'})
        self.dire({'id': 2, 'method': 'config/read', 'params': {'cwd': dossier}})

    def demander(self, methode, **p):
        self.numero += 1
        self.dire({'id': self.numero, 'method': methode, 'params': dict(p, threadId=self.fil)})

    def conclure(self, texte):
        if self.fil and self.tour:
            self.demander('turn/steer', expectedTurnId=self.tour, input=[{'type': 'text', 'text': texte}])

    def interrompre(self):
        if self.fil and self.tour:
            self.demander('turn/interrupt', turnId=self.tour)
        else:
            self.couper()

    def _suivre(self):
        for o in self.lignes():
            m, p = o.get('method'), o.get('params') or {}
            if o.get('id') == 2 and m is None:                 # une version qui ne sait pas dire ses réglages : on part quand même, et la garde reste
                l = (o.get('result') or {}).get('config') or {}
                eteints = {'mcp_servers.%s.enabled' % nom: False for nom in l.get('mcp_servers') or {}}
                self.dire({'id': 3, 'method': 'thread/start', 'params': dict({'cwd': self.dossier, 'approvalPolicy': 'untrusted', 'sandbox': 'workspace-write', 'ephemeral': True,
                                                                              'config': dict(eteints, **{'apps._default.enabled': False})}, **self.options)})
            elif o.get('id') == 3 and m is None:
                if 'error' in o:
                    yield {'fin': court(o['error'].get('message') or 'refus', 300), 'dollars': None}
                    return
                self.fil = o['result']['thread']['id']
                self.demander('turn/start', input=[{'type': 'text', 'text': self.ordre}], sandboxPolicy={'type': 'workspaceWrite', 'networkAccess': True, 'writableRoots': [os.path.abspath(os.path.join(self.dossier, '..', 'atelier'))]})
            elif 'id' in o and m:                              # une question de l'outil : personne n'est là pour répondre, la liste répond
                self.demandes.add(p.get('itemId'))
                inconnus = sorted(k for k, v in p.items() if v is not None and k not in DEMANDE_CODEX.get(m, p))
                if inconnus:
                    self.dire({'id': o['id'], 'result': {'decision': 'decline'}})
                    yield {'fin': 'cette version de Codex demande une chose que je ne connais pas : ' + court(', '.join(inconnus), 80), 'dollars': None, 'inconnu': True}
                    return
                if m == 'item/commandExecution/requestApproval':
                    oui = self.simple(p) and droits.juger(str(p.get('command') or ''), self.metier, self.bac, self.dossier, self.fermees, self.vues, self.calcul)
                elif m == 'item/fileChange/requestApproval':
                    f = self.fichiers.get(p.get('itemId'))
                    oui = f and not p.get('grantRoot') and all(droits.chez_lui(c, self.bac, self.dossier) for c in f)
                else:
                    self.dire({'id': o['id'], 'error': {'code': -32601, 'message': 'refusé'}})
                    continue
                self.dire({'id': o['id'], 'result': {'decision': 'accept' if oui else 'decline'}})
            elif m == 'turn/started':
                self.tour = p['turn']['id']
            elif m in ('item/started', 'item/completed') and p['item'].get('type') not in JUGES + SANS_EFFET:
                yield {'fin': 'Codex se sert d\'une chose que je ne sais pas surveiller : ' + court(p['item'].get('type'), 40), 'dollars': None, 'inconnu': True}
                return
            elif m == 'item/started':
                i = p['item']
                genre = i.get('type')
                if genre == 'commandExecution':
                    yield dict(zip(('fait', 'sur'), ce_qu_il_fait(str(i.get('command') or ''))))
                elif genre == 'webSearch':
                    yield {'fait': 'cherche', 'sur': court(i.get('query') or '')}
                elif genre == 'fileChange':
                    self.noter(i.get('id'), i.get('changes'))
                    yield {'fait': 'ecrit', 'sur': ''}
            elif m == 'item/completed' and p['item'].get('type') in JUGES and p['item'].get('status') != 'declined' and p['item'].get('id') not in self.demandes:
                yield {'fin': 'cette version de Codex, sur cet ordinateur, agit sans demander', 'dollars': None, 'inconnu': True}      # sous Linux et macOS, il pourrait lire ainsi : jamais essayé
                return
            elif m == 'item/fileChange/patchUpdated':          # il change d'avis avant qu'on ait répondu : tout ce qu'il a nommé compte
                self.noter(p.get('itemId'), p.get('changes'))
            elif m == 'thread/tokenUsage/updated':
                t = p['tokenUsage']['total']
                yield self.compte(max(0, int(t['inputTokens']) - int(t['cachedInputTokens'])), int(t['cachedInputTokens']), int(t.get('cacheWriteInputTokens') or 0), int(t['outputTokens']))
            elif m == 'account/rateLimits/updated':
                l, pris = p['rateLimits'], {}
                for f in (l.get('primary'), l.get('secondary')):
                    if f:
                        pris[{300: 'cinq_heures', 10080: 'semaine'}.get(f.get('windowDurationMins'), 'modele')] = float(f['usedPercent'])
                c = l.get('credits')
                yield {'pris': pris, 'payant': isinstance(c, dict) and bool(c.get('hasCredits')) and max(pris.values(), default=0) >= 100, 'refuse': False}
            elif m == 'turn/completed':
                t = p['turn']
                yield {'fin': None if t.get('status') in ('completed', 'interrupted') else court((t.get('error') or {}).get('message') or t.get('status'), 300), 'dollars': None}
                return

    def simple(self, p):
        """Une commande ordinaire, dans wiki/, sans rien de plus : ni autre dossier, ni autre machine, ni site à ouvrir, ni droit en supplément."""
        ou = p.get('cwd')
        return p.get('kind', 'command') == 'command' and p.get('environmentId') in (None, 'local') and not p.get('networkApprovalContext') \
            and isinstance(ou, str) and os.path.normcase(os.path.realpath(ou)) == os.path.normcase(os.path.realpath(self.dossier))

    def noter(self, ident, changes):
        """Chaque fichier qu'il veut toucher : celui qu'il nomme, et celui où il le déplace."""
        l = self.fichiers.setdefault(ident, [])
        for c in changes or []:
            genre = c.get('kind')
            vers = genre.get('move_path') if isinstance(genre, dict) else None
            l += [str(c.get('path') or '')] + ([str(vers)] if vers else [])


class Commande(Conducteur):
    """L'agent que la personne a branché elle-même. Il lit son ordre sur son entrée, ou dans le fichier {ordre} ; il écrit ce qu'il veut. Une ligne qui est un objet JSON
    avec « jetons », « fait » ou « fin » est comprise ; « lire » dit où trouver les jetons quand l'outil a sa propre forme. S'il « ecoute », on lui parle en cours de route."""

    def __init__(self, agent, dossier, env, ordre, metier, vise, bac, dollars, journal=None, plus=()):
        noms = {'{ordre}': os.path.join(dossier, bac, 'ordre.txt'), '{metier}': metier, '{vise}': vise, '{dossier}': bac, '{python}': agents.python()}
        commande = [noms.get(x, x) for x in agent['lancer']]
        trouve = commande[0] if os.path.isabs(commande[0]) else next(iter(agents.places(commande[0], env.get('PATH'))), None)
        if not trouve:
            raise FileNotFoundError(commande[0])
        self.lire, self.ecoute, self.total = agent.get('lire') or {}, bool(agent.get('ecoute')), dict.fromkeys(JETONS, 0)
        super().__init__([trouve, *commande[1:], *plus], dossier, sans_python(env) if agent.get('famille') == 'local' else env, journal)      # l'agent de la personne garde ses variables
        if self.ecoute:
            self.dire({'ordre': ordre})
        else:
            self.a_dire.put(ordre.encode('utf-8'))
            self.a_dire.put(None)

    def conclure(self, texte):
        if self.ecoute:
            self.dire({'conclure': texte})

    def interrompre(self):
        if self.ecoute:
            self.dire({'interrompre': True})
        else:
            self.couper()

    @staticmethod
    def _au_bout(o, chemin):
        for k in str(chemin).split('.'):
            o = o.get(k) if isinstance(o, dict) else None
        return max(0, int(o)) if isinstance(o, (int, float)) and not isinstance(o, bool) else 0

    def _suivre(self):
        for o in self.lignes():
            if self.lire:                                      # chaque ligne qui porte des jetons s'ajoute aux autres, sauf si l'outil donne déjà un total
                vus = {k: self._au_bout(o, self.lire[k]) for k in JETONS if self.lire.get(k)}
                if any(vus.values()):
                    self.annonce = True
                    self.total = {k: vus.get(k, 0) + (0 if self.lire.get('total') else self.total[k]) for k in JETONS}
                    yield {'jetons': dict(self.total)}
            elif isinstance(o.get('jetons'), (int, dict)):
                j = o['jetons']
                yield self.compte(*((self._au_bout(j, k) for k in JETONS) if isinstance(j, dict) else (max(0, int(j)),)))
            if isinstance(o.get('fait'), str):
                yield {'fait': o['fait'] if o['fait'] in DITS else 'travaille', 'sur': court(o.get('sur') or '')}
            if 'fin' in o:
                yield {'fin': court(o['fin'], 300) if o['fin'] else None, 'dollars': None}
                return
        code = self.p.wait()
        yield {'fin': None if code == 0 else 'code %d' % code, 'dollars': None}


def conducteur(agent):
    return {'claude': Claude, 'codex': Codex}.get(agent['cle'], Commande)


def environnement(payer_avec_la_cle, a_moi, bac=None, vise='', nom=None):
    """L'environnement de l'agent. bac : son dossier ; nouveaute.py n'écrit alors que là, et ne lit pas le brouillon des autres. vise : sa tâche ; si c'est une question, wiki.py ne lui montre
    qu'elle dans le brouillon de la personne. nom : son choix pour le tableau (au_tableau). Sans l'accord de la personne, une clé d'API oubliée sur l'ordinateur n'est pas donnée à l'agent : il prend l'abonnement."""
    env = {k: v for k, v in os.environ.items() if payer_avec_la_cle or k.upper() not in agents.TOUTES_LES_CLES}
    ici = os.path.dirname(sys.executable)
    if not os.path.exists(os.path.join(ici, 'python.exe')):    # l'ordre dit « python » : il faut que ce mot marche, et lui seul ; à côté de Python peut être rangé un « node » trop vieux pour l'agent
        ici = os.path.join(a_moi, 'python')
        os.makedirs(ici, exist_ok=True)
        f = os.path.join(ici, 'python')
        neuf = '%s.%d.%d' % (f, os.getpid(), threading.get_ident())      # le fil aussi : deux agents s'ouvrent parfois au même instant
        with open(neuf, 'w', encoding='utf-8') as x:
            x.write('#!/bin/sh\nexec %s "$@"\n' % shlex.quote(sys.executable))
        os.chmod(neuf, 0o700)
        os.replace(neuf, f)
    env = au_tableau(env, nom)
    env.update(PATH=ici + os.pathsep + env.get('PATH', ''), PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1', **({'COSMOS_BAC': os.path.abspath(bac), 'COSMOS_CONFIE': vise if vise.startswith('prob-') else ''} if bac else {}))
    return env

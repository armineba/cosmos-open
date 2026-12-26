# -*- coding: utf-8 -*-
"""Un faux « claude », un faux « codex », un faux « gh », un faux serveur de modèles, pour les essais : aucun compte, aucun réseau, aucun jeton.

  python faux.py poser DOSSIER '{"claude": {…}, "codex": {…}, "gh": {…}}'     pose les programmes voulus dans DOSSIER ; les autres n'existent pas
  python faux.py depot DOSSIER                                               un petit wiki de travail, copié du vrai : les agents d'essai n'écrivent jamais dans le vrai
  python faux.py modele PORT COMPORTEMENT [TITRE]                              un serveur de modèles sur 127.0.0.1 (PORT 0 : au hasard, il le dit) ; TITRE : le début d'un titre à qui il dit oui

modele : bon (sait la clé de l'examen), oui, non, invente (dit oui sans pouvoir le montrer), bavard (jamais de JSON), pense (pense tout haut d'abord), vieux (refuse les options qu'il ne connaît pas), lent, tombe
claude : version, connecte, methode, offre, palier, limites [[genre, %, remise]], payant, casse, muet, abime, auth (réponse illisible) ; pour « /usage » : commandes (celles qu'il dit connaître), compte (jetons
         que la lecture consomme), lent (s)
codex  : version, connecte, offre, cinq_heures, semaine, credits, casse, compte (sorte de compte), ancien, serveurs [les noms de ses serveurs MCP]      gh : compte (null : pas connecté), ancien, refuse
gh api : tickets, reponses (tels que GitHub les donne ; « age » : nés il y a tant de secondes ; « touche » : changés depuis), api (un refus : 403, 429… ; geant, abime, coupe, lent ; ou un par adresse : {"issues": …, "issues/comments": …})
seance (claude, codex) : ce que fait l'agent quand on lui donne une tâche : tours, par_tour [neuf, relu, mis en mémoire, écrit], pause (s), monte (points par tour), sans_demander [outil ou genre, en erreur ou état, texte rendu],
         sourd (n'entend pas l'arrêt), prend (réserve sa tâche), depose (rend une vraie page), veut [ce qu'il demande : une commande, ou {tool_name, input} pour claude, {command, cwd…} ou {changes} pour codex ; la réponse va dans
         reponses.txt], tait (ne dit aucun pourcentage), sans_reglages (codex : ne sait pas les dire), cle, credit, plante, forme (réponse inconnue), muet
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def poser(dossier, roles):
    os.makedirs(dossier, exist_ok=True)
    with open(os.path.join(dossier, 'faux.json'), 'w', encoding='utf-8') as f:
        json.dump(roles, f)
    moi = os.path.abspath(__file__)
    for nom in roles:
        if os.name == 'nt':
            with open(os.path.join(dossier, nom + '.cmd'), 'w') as f:
                f.write('@"%s" -B "%s" jouer "%s" %s %%*\n' % (sys.executable, moi, dossier, nom))
        else:
            c = os.path.join(dossier, nom)
            with open(c, 'w') as f:
                f.write('#!/bin/sh\nexec "%s" -B "%s" jouer "%s" %s "$@"\n' % (sys.executable, moi, dossier, nom))
            os.chmod(c, os.stat(c).st_mode | stat.S_IXUSR)


def petit_depot(vers):
    """Sept questions et trois lots suffisent, et se lisent dix fois plus vite."""
    ici = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    pages = {x[:-3] for x in sorted(os.listdir(os.path.join(ici, 'atelier', 'pistes')))[:7]}

    def trop(dossier, noms):
        n = os.path.basename(dossier)
        return [x for x in noms if x in ('__pycache__', 'brouillon') or x.startswith('essaim-') or n in ('pistes', 'suivi', 'deja-faits') and x.startswith('prob-') and x.split('.')[0] not in pages
                or n == 'suivi' and x.startswith('lot-') or n == 'lots' and x not in sorted(noms)[:3]]
    for x in ('wiki', 'atelier'):
        shutil.copytree(os.path.join(ici, x), os.path.join(vers, x), ignore=trop)
    os.makedirs(os.path.join(vers, 'wiki', 'brouillon'), exist_ok=True)


class Modeles(ThreadingHTTPServer):
    """Un serveur « compatible OpenAI » qui répond d'après son comportement. vus : ce qu'on lui a demandé."""
    daemon_threads = True

    def __init__(self, port=0, comportement='bon', titre=None, attente=0.0):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'epreuve.json'), encoding='utf-8') as f:
            self.cle = {c['titre']: c['reponse'] for q in json.load(f)['questions'] for c in q['cas']}
        self.comportement, self.titre, self.attente, self.vus = comportement, titre, attente, []
        self.modeles, self.poids, self.signe = {'essai-petit': {}, 'essai-grand:8b': {}, 'nomic-embed': {}}, 'a', 'library'      # « poids » : d'autres poids sous le même nom
        super().__init__(('127.0.0.1', port), Reponses)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def remplir(self, o):
        consigne, texte = (m['content'] for m in o['messages'])
        m = re.search(r'PUBLICATION : (.*)\n?((?s:.*))', texte)
        titre, resume = m.groups() if m else ('', '')
        oui = {'oui': True, 'non': False}.get(self.comportement, self.cle.get(titre, bool(self.titre) and titre.startswith(self.titre)))
        extrait = 'une phrase que personne n\'a écrite' if self.comportement == 'invente' else ' '.join(resume.split()[:12]) if len(resume) > 40 else titre
        if 'titres_metier' in consigne:
            return {'mecanisme': 'La même mesure sert deux fois.', 'titres': ['First title about it', 'Second title about it', 'Third title about it'], 'titres_metier': ['A plain trade title'],
                    'titres_francais': ['Un titre en français'], 'mots_a': ['wind turbine', 'wind farm', 'curtailment'], 'mots_b': ['bird migration', 'bird radar', 'avian radar'],
                    'mots_a_francais': ['éolienne', 'parc éolien'], 'mots_b_francais': ['radar à oiseaux', 'migration']}
        if 'plus étroite' in consigne:
            return {'question': 'Que devient cette idée quand la mesure manque pendant une semaine ?'}
        if 'recette :' in consigne:
            return {'methode': 'Elle compare deux séries de mesures.', 'recette': False}
        return {'constat': 'Elle fait la même chose.', 'manque': 'rien' if oui else 'Le but est autre.', 'note': 8 if oui else 6, 'extrait': extrait}


class Reponses(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def rendre(self, code, o):
        c = json.dumps(o, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(c)))
        self.end_headers()
        self.wfile.write(c)

    def do_GET(self):
        s = self.server
        if self.path == '/api/tags':                           # comme Ollama : ceux d'ici, et ceux qui tournent chez lui, en ligne
            return self.rendre(200, {'models': [dict({'name': n, 'model': n, 'digest': hashlib.sha256((n + s.poids).encode()).hexdigest(), 'size': 5}, **k) for n, k in s.modeles.items()]})
        self.rendre(200, {'object': 'list', 'data': [{'id': n, 'object': 'model', 'created': int(time.time() * 1000), 'owned_by': s.signe, 'meta': {'size': s.poids}} for n in s.modeles]})

    def do_POST(self):
        s, o = self.server, json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        s.vus.append(o)
        if s.comportement == 'vieux' and ('response_format' in o or 'reasoning_effort' in o):
            return self.rendre(400, {'error': {'message': 'unknown field'}})
        if s.comportement == 'tombe':
            return self.connection.close()
        time.sleep(3600 if s.comportement == 'lent' else s.attente)
        t = 'Bien sûr ! Voici ce que je pense de cette publication.' if s.comportement == 'bavard' else json.dumps(s.remplir(o), ensure_ascii=False)
        if s.comportement == 'pense':
            t = '<think>Je me demande {si} c\'est pareil…</think>\n```json\n' + t + '\n```'
        self.rendre(200, {'choices': [{'message': {'role': 'assistant', 'content': t}, 'finish_reason': 'stop'}], 'usage': {'prompt_tokens': 700, 'completion_tokens': 60}})


def jq(filtre):
    """Un tout petit « jq » : les mots de nos filtres, et aucun autre. Il lit le vrai texte du filtre : une parenthèse de trop se voit ici, pas chez la personne. Rend la fonction x -> [ce qui sort]."""
    mots = re.findall(r'\.[a-z_]+|\.\[\]|==|\d+|@?[a-z]+|\S', filtre) + ['']

    def suivant(voulu=None):
        m = mots.pop(0)
        if voulu not in (None, m):
            raise SyntaxError('jq : « %s » au lieu de « %s »' % (m, voulu))
        return m

    def suite():
        f = virgules()
        if mots[0] != '|':
            return f
        suivant()
        g = suite()
        return lambda x: [z for y in f(x) for z in g(y)]

    def virgules():
        l = [et()]
        while mots[0] == ',':
            suivant()
            l.append(et())
        return lambda x: [y for f in l for y in f(x)]

    def et():
        l = [egal()]
        while mots[0] == 'and':
            suivant()
            l.append(egal())
        return l[0] if len(l) == 1 else lambda x: [all(f(x)[0] for f in l)]

    def egal():
        f = terme()
        if mots[0] != '==':
            return f
        suivant()
        g = terme()
        return lambda x: [f(x)[0] == g(x)[0]]

    def champ(nom):
        return lambda x: [None if x is None else x.get(nom)]      # sur un texte ou une liste : une panne, comme le vrai

    def terme():
        m = suivant()
        if m == '(':
            f = suite()
            suivant(')')
        elif m == '[':
            g = suite()
            suivant(']')
            f = lambda x: [g(x)]
        elif m == '.[]':
            return list
        elif re.fullmatch(r'\.[a-z_]+', m):
            f = champ(m[1:])
        elif m.isdigit() or m == 'null':
            return lambda x: [int(m) if m.isdigit() else None]
        elif m == 'limit':                                     # limit(20; f) : les vingt premiers de f
            suivant('(')
            n = int(suivant())
            suivant(';')
            g = suite()
            suivant(')')
            return lambda x: g(x)[:n]
        elif m == 'scan':                                      # chaque morceau trouvé, l'un après l'autre
            suivant('(')
            g = suite()
            suivant(')')
            return lambda x: re.findall(g(x)[0], x)
        elif m in ('test', 'startswith', 'split', 'join'):
            suivant('(')
            g = suite()
            suivant(')')
            return lambda x: [{'test': lambda t: re.search(t, x) is not None, 'startswith': lambda t: x.startswith(t), 'split': lambda t: x.split(t), 'join': lambda t: t.join(x)}[m](g(x)[0])]
        else:
            simple = lambda y: '' if y is None else str(y).lower() if isinstance(y, bool) else str(y).replace('\\', '\\\\').replace('\t', '\\t').replace('\n', '\\n').replace('\r', '\\r')
            faire = {'length': len, 'last': lambda x: x[-1], 'implode': lambda x: ''.join(map(chr, x)), 'tostring': lambda x: x if isinstance(x, str) else json.dumps(x), '@tsv': lambda x: '\t'.join(map(simple, x))}[m]
            return lambda x: [faire(x)]
        while re.fullmatch(r'\.[a-z_]+', mots[0]):
            g, h = f, champ(suivant()[1:])
            f = lambda x, g=g, h=h: [z for y in g(x) for z in h(y)]
        return f
    f = suite()
    suivant('')
    return f


def gh_api(r, a):
    """Deux listes de GitHub, triées et coupées comme les siennes. Des champs sans « --method GET », et le vrai « gh » enverrait un ticket : ici, c'est une faute."""
    options, champs, adresses, a = {}, {}, [], a[1:]
    while a:
        x = a.pop(0)
        if x == '-f':
            k, _, v = a.pop(0).partition('=')
            champs[k] = v
        elif x.startswith('-'):
            options[x] = a.pop(0)
        else:
            adresses.append(x)
    m = re.fullmatch(r'repos/[\w.-]+/[\w.-]+/(issues(?:/comments)?)', ' '.join(adresses))
    if not m or options.pop('--method', 'POST') != 'GET' or options.pop('--hostname', '') != 'github.com' or set(options) != {'--jq'}:
        sys.exit('appel inattendu')
    mode = r.get('api').get(m[1]) if isinstance(r.get('api'), dict) else r.get('api')
    if isinstance(mode, int):
        print(json.dumps({'message': 'API rate limit exceeded for user ID 1.', 'status': str(mode)}))
        sys.exit('gh: HTTP %d' % mode)
    if mode == 'lent':
        time.sleep(3600)
    quand = lambda age: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - age))
    l = [dict(x, created_at=x.get('created_at') or quand(x['age'])) for x in r.get('tickets' if m[1] == 'issues' else 'reponses') or []]
    l = [x for x in l if (quand(x['touche']) if 'touche' in x else x['created_at']) >= champs.get('since', '')]
    l.sort(key=lambda x: x[{'created': 'created_at'}[champs['sort']]], reverse=champs['direction'] == 'desc')
    t = ''.join('%s\n' % y for y in jq(options['--jq'])(l[:int(champs['per_page'])]))
    print({'geant': t + 'x' * 5_000_000, 'abime': t.replace('true', 'vrai'), 'coupe': t[:-9]}.get(mode, t), end='')


def dit(o):
    sys.stdout.write(json.dumps(o, ensure_ascii=True) + '\n')
    sys.stdout.flush()


def ecouter():
    """Ce qu'on nous dit pendant que l'on travaille."""
    recu = []

    def lire():
        for ligne in sys.stdin:
            recu.append(json.loads(ligne))
        recu.append({'fini': True})
    threading.Thread(target=lire, daemon=True).start()
    return recu


def noter_entendu(dossier, entendu):
    with open(os.path.join(dossier, 'entendu.txt'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(entendu, ensure_ascii=False) + '\n')


def attendre(entendu, voulu):
    while not any(map(voulu, entendu)):
        time.sleep(0.01)
    return next(filter(voulu, entendu))


def noter_reponse(dossier, r):
    with open(os.path.join(dossier, 'reponses.txt'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')


def travailler(s, ordre):
    """Suit l'ordre comme un agent : sa première commande telle quelle, puis un vrai dépôt."""
    c = re.search(r'commande : python (.*wiki\.py\S? prendre .+)', ordre)
    if s.get('prend') or s.get('depose'):
        r = subprocess.run([sys.executable, '-B', *shlex.split(c[1])], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stdout + r.stderr
    if s.get('depose'):                                        # une page sur un couple d'un lot : le plus petit dépôt que l'outil accepte sans réseau
        lot = sorted(f for f in os.listdir('../atelier/lots') if f.startswith('lot-'))[0]
        with open('../atelier/lots/' + lot, encoding='utf-8') as f:
            rang = json.load(f)['couples'][int(c[1].split('--agent ')[1].split()[0].rsplit('-', 1)[1]) - 1]['rang']
        r = subprocess.run([sys.executable, '-B', 'outils/wiki.py', 'nouvelle', '--modele', '--lot', lot[:-5], '--rang', str(rang)], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stdout + r.stderr
        page = {k: v for k, v in json.loads(r.stdout).items() if k not in ('date', 'édition du cosmos', 'modèle', 'jetons lus', 'jetons écrits', 'durée', 'Demandes au cosmos')}
        page.update({'titre': 'Une page d\'essai', 'tri': '1', 'agent': c[1].split('--agent ')[1].split()[0], 'Question': 'Est-ce une question d\'essai ?', 'Question in English': 'Is this a test question?', 'Pourquoi': 'Pour essayer.', 'Réserve': 'Ce n\'est qu\'un essai.', 'Comment tester': 'inconnu', 'Déjà connu': 'inconnu'})
        r = subprocess.run([sys.executable, '-B', 'outils/wiki.py', 'nouvelle', '-'], input=json.dumps(page), capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stdout + r.stderr


def seance_claude(r, s, a):
    ordre = next(m for m in map(json.loads, sys.stdin) if m['type'] == 'user')['message']['content']      # avant elle, « initialize »
    entendu, total, dollars = ecouter(), [0, 0, 0, 0], 0.0
    semaine = next((x[1] for x in r.get('limites', []) if x[0] == 'weekly_all'), 0)
    dit({'type': 'system', 'subtype': 'init', 'apiKeySource': s['cle'] or 'none'})
    if s.get('muet'):
        time.sleep(s['muet'])

    def finir(erreur=None):
        noter_entendu(os.path.dirname(os.path.abspath(sys.argv[2] + '/x')), entendu)
        dit({'type': 'result', 'subtype': 'error' if erreur else 'success', 'is_error': bool(erreur), 'result': erreur or 'fini', 'total_cost_usd': dollars, 'permission_denials': [],
             'modelUsage': {'m': dict(zip(('inputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens', 'outputTokens'), total))}})
        for _ in range(200):                                   # comme le vrai : il attend la suite tant que son entrée est ouverte
            if {'fini': True} in entendu:
                break
            time.sleep(0.05)
    for k, c in enumerate(s.get('veut', [])):                  # comme le vrai (essayé le 23/12/2026) : il demande, et lance la commande qu'on lui rend
        q = dict({'subtype': 'can_use_tool'}, **(c if isinstance(c, dict) else {'tool_name': 'Bash', 'input': {'command': c, 'description': 'essai', 'dangerouslyDisableSandbox': True}}))
        dit({'type': 'control_request', 'request_id': 'q%d' % k, 'request': q})
        noter_reponse(sys.argv[2], attendre(entendu, lambda x: x.get('type') == 'control_response' and x['response']['request_id'] == 'q%d' % k)['response'])
    if s.get('sans_demander'):
        nom, erreur, texte = (*s['sans_demander'], 'x')[:3]
        dit({'type': 'assistant', 'message': {'id': 'm', 'usage': {}, 'content': [{'type': 'tool_use', 'id': 'seul', 'name': nom, 'input': {'command': 'cat brouillon/x', 'file_path': 'x', 'query': 'x'}}]}})
        dit({'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 'seul', 'content': texte, 'is_error': erreur}]}})
    for i in range(s.get('tours', 3)):
        u = s.get('par_tour', [100, 1000, 200, 50])
        total, dollars = [x + y for x, y in zip(total, u)], dollars + s.get('dollars', 0.01)
        if s.get('forme'):
            return dit(s['forme'])
        dit({'type': 'assistant', 'message': {'id': 'm%d' % i, 'usage': dict(zip(('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens', 'output_tokens'), u)),
                                              'content': [{'type': 'tool_use', 'name': 'WebSearch', 'input': {'query': 'question %d' % i}}]}})
        semaine += s.get('monte', 0)
        s.get('tait') or dit({'type': 'rate_limit_event', 'rate_limit_info': {'status': 'allowed', 'isUsingOverage': bool(s.get('credit')), 'unifiedWindows': {'seven_day': {'utilization': int(semaine) / 100}, 'five_hour': {'utilization': s.get('cinq', 10) / 100}}}})
        time.sleep(s.get('pause', 0.02))
        if any((x.get('request') or {}).get('subtype') == 'interrupt' for x in entendu) and not s.get('sourd'):
            return finir()
        if s.get('plante') and i == 1:
            sys.exit(3)
    if s.get('panne'):
        return finir(s['panne'])
    travailler(s, ordre)
    finir()


def seance_codex(r, s, m, dossier):
    dit({'id': m['id'], 'result': {'thread': {'id': 'fil'}}})
    ouvert, m = m, json.loads(sys.stdin.readline())
    with open(os.path.join(dossier, 'demandes.txt'), 'a', encoding='utf-8') as f:
        f.write(json.dumps([ouvert, m]) + '\n')
    ordre, entendu, total, semaine = m['params']['input'][0]['text'], ecouter(), [0, 0, 0], (r.get('semaine') or [0])[0]
    dit({'id': m['id'], 'result': {}})
    dit({'method': 'turn/started', 'params': {'turn': {'id': 'tour'}}})
    fin = lambda etat: noter_entendu(dossier, entendu) or dit({'method': 'turn/completed', 'params': {'turn': {'status': etat, 'error': s.get('panne') and {'message': s['panne']}}}})
    if s.get('sans_demander'):
        dit({'method': 'item/completed', 'params': {'item': {'type': s['sans_demander'][0], 'id': 'seul', 'status': s['sans_demander'][1], 'command': 'cat x', 'exitCode': 0}}})
    for k, c in enumerate(s.get('veut', [])):
        c = c if isinstance(c, dict) else {'command': c}
        p = {'itemId': 'c%d' % k, 'threadId': 'fil', 'turnId': 'tour', 'startedAtMs': 1, **({} if 'changes' in c else {'kind': 'command', 'environmentId': 'local', 'cwd': os.getcwd(), 'availableDecisions': ['accept']}),
             **{x: v for x, v in c.items() if x not in ('changes', 'puis', 'methode')}}
        if 'changes' in c:
            dit({'method': 'item/started', 'params': {'item': {'type': 'fileChange', 'id': 'c%d' % k, 'changes': c['changes']}}})
            'puis' in c and dit({'method': 'item/fileChange/patchUpdated', 'params': {'itemId': 'c%d' % k, 'changes': c['puis']}})
        else:
            dit({'method': 'item/started', 'params': {'item': dict(p, type='commandExecution', id='c%d' % k, command=str(p.get('command')))}})
        dit({'id': 'q%d' % k, 'method': c.get('methode') or 'item/%s/requestApproval' % ('fileChange' if 'changes' in c else 'commandExecution'), 'params': p})
        r = attendre(entendu, lambda x: x.get('id') == 'q%d' % k and 'method' not in x)
        noter_reponse(dossier, r)
        oui = (r.get('result') or {}).get('decision') == 'accept'
        dit({'method': 'item/completed', 'params': {'item': {'type': 'fileChange' if 'changes' in c else 'commandExecution', 'id': 'c%d' % k, 'status': 'completed' if oui else 'declined'}}})
    for i in range(s.get('tours', 3)):
        total = [x + y for x, y in zip(total, s.get('par_tour', [1100, 1000, 50]))]
        t = {'inputTokens': total[0], 'cachedInputTokens': total[1], 'outputTokens': total[2], 'reasoningOutputTokens': 0, 'totalTokens': total[0] + total[2]}
        dit({'method': 'thread/tokenUsage/updated', 'params': {'threadId': 'fil', 'turnId': 'tour', 'tokenUsage': {'total': t, 'last': t}}})
        semaine += s.get('monte', 0)
        s.get('tait') or dit({'method': 'account/rateLimits/updated', 'params': {'rateLimits': {'primary': {'usedPercent': 5, 'windowDurationMins': 300}, 'secondary': {'usedPercent': int(semaine), 'windowDurationMins': 10080}}}})
        time.sleep(s.get('pause', 0.02))
        if any(x.get('method') == 'turn/interrupt' for x in entendu) and not s.get('sourd'):
            return fin('interrupted')
    travailler(s, ordre)
    fin('failed' if s.get('panne') else 'completed')


def jouer(dossier, nom, a):
    with open(os.path.join(dossier, 'faux.json'), encoding='utf-8') as f:
        r = json.load(f)[nom]
    with open(os.path.join(dossier, 'appels.txt'), 'a', encoding='utf-8') as f:
        f.write(json.dumps([nom, os.getcwd(), *a]) + '\n')
    if '--input-format' in a or a == ['app-server'] or nom == 'mien':
        with open(os.path.join(dossier, 'agents.txt'), 'a', encoding='utf-8') as f:
            f.write('%d %s\n' % (os.getpid(), any(k.endswith('_API_KEY') for k in os.environ)))
        with open(os.path.join(dossier, 'bacs.txt'), 'a', encoding='utf-8') as f:
            f.write('%s\n' % os.environ.get('COSMOS_BAC'))
        with open(os.path.join(dossier, 'noms.txt'), 'a', encoding='utf-8') as f:
            f.write(json.dumps(os.environ.get('WIKI_NOM_AU_TABLEAU')) + '\n')
    if r.get('muet'):
        time.sleep(r['muet'])
    if r.get('casse'):
        sys.exit('Le chemin d\'accès spécifié est introuvable.')
    if a == ['--version']:
        return print(r.get('version', '2.0.0'))
    if nom == 'claude' and '--input-format' in a:
        return seance_claude(r, dict({'cle': None}, **r.get('seance', {})), a)
    if nom == 'claude' and a[:2] == ['auth', 'status']:
        if r.get('auth'):
            return print(r['auth'])
        return dit({'loggedIn': r.get('connecte', True), 'authMethod': r['methode'] if 'methode' in r else 'api_key' if os.environ.get('ANTHROPIC_API_KEY') else 'claude.ai', 'email': 'secret@exemple.org', 'subscriptionType': r.get('offre', 'max'), 'planTier': r.get('palier')})
    if nom == 'claude' and a[:2] == ['-p', '/usage']:
        if r.get('abime'):
            return print(r['abime'])
        n = r.get('compte', 0)
        dit({'type': 'system', 'subtype': 'init', 'apiKeySource': 'none', 'slash_commands': r.get('commandes', ['compact', 'usage'])})
        time.sleep(r.get('lent', 0))
        with open(os.path.join(dossier, 'repondu.txt'), 'a') as f:       # arrivé ici, un vrai outil aurait déjà interrogé son modèle
            f.write('%d\n' % n)
        dit({'type': 'assistant', 'message': {'id': 'x', 'usage': {'input_tokens': n, 'output_tokens': n}}, 'usage_report': {'rate_limits': {
            'limits': [{'kind': k, 'percent': p, 'resets_at': t} for k, p, t in r.get('limites', [])], **({} if r.get('payant', False) is None else {'extra_usage': {'is_enabled': r.get('payant', False)}})}}})
        return dit({'type': 'result', 'subtype': 'success', 'total_cost_usd': n / 1e5, 'usage': {'input_tokens': n, 'output_tokens': n}, 'modelUsage': {'m': {'inputTokens': n}} if n else {}})
    if nom == 'codex' and a == ['app-server']:
        for ligne in sys.stdin:
            m = json.loads(ligne)
            if m.get('method') == 'initialize':
                dit({'id': m['id'], 'result': {}})
            if m.get('method') == 'config/read':               # les réglages de la personne, dont les serveurs qu'elle a branchés
                dit({'id': m['id'], 'error': {'code': -32601, 'message': 'method not found'}} if r.get('seance', {}).get('sans_reglages') else {'id': m['id'], 'result': {'config': {'model': None, 'mcp_servers': {x: {'command': 'x'} for x in r.get('serveurs', [])}}, 'origins': {}}})
            if m.get('method') == 'thread/start':
                return seance_codex(r, r.get('seance', {}), m, dossier)
            if m.get('method') == 'account/read':
                genre = r.get('compte', 'chatgpt')
                dit({'id': m['id'], 'error': {'code': -32601, 'message': 'method not found'}} if r.get('ancien') else {'id': m['id'], 'result': {'requiresOpenaiAuth': True, 'account': None if not r.get('connecte', True)
                     else {'type': genre, **({'email': 'secret@exemple.org', 'planType': r.get('offre', 'plus')} if genre == 'chatgpt' else {})}}})
            if m.get('method') == 'account/rateLimits/read':
                if not r.get('connecte', True):
                    dit({'id': m['id'], 'error': {'code': -32600, 'message': 'codex account authentication required'}})
                else:
                    f = lambda p, d: p is not None and {'usedPercent': p[0], 'windowDurationMins': d, 'resetsAt': p[1]} or None
                    dit({'id': m['id'], 'result': {'accountId': 'secret', 'rateLimits': {'planType': r.get('offre', 'plus'), 'primary': f(r.get('cinq_heures'), 300), 'secondary': f(r.get('semaine'), 10080),
                                                                                         'credits': {'hasCredits': r.get('credits', False)} if r.get('credits', False) is not None else None}}})
        return
    if nom == 'gh' and a[:2] == ['auth', 'status']:
        if '--json' in a and r.get('ancien'):
            sys.exit('unknown flag: --json')
        if not r.get('compte'):
            sys.exit(0 if '--json' in a else 1)
        return print('success\t' + r['compte'])
    if nom == 'gh' and a[:1] == ['api']:
        return gh_api(r, a)
    if nom == 'gh' and a[:2] in (['issue', 'create'], ['issue', 'comment']):
        corps = sys.stdin.buffer.read().decode('utf-8') if a[a.index('--body-file') + 1] == '-' else open(a[a.index('--body-file') + 1], encoding='utf-8').read()
        with open(os.path.join(dossier, 'corps.txt'), 'a', encoding='utf-8') as f:
            f.write(json.dumps([a[1], corps]) + '\n')
        if r.get('refuse') in (True, a[1]):
            print('https://github.com/%s/issues/7' % (a[a.index('--repo') + 1] if '--repo' in a else 'x'))      # une adresse à l'écran ne veut pas dire que c'est fait
            sys.exit('HTTP 403')
        return print('https://github.com/%s/issues/7' % a[a.index('--repo') + 1] if a[1] == 'create' else a[2] + '#c1')
    if nom == 'gh' and a[:2] == ['issue', 'close']:
        return sys.exit('HTTP 403') if r.get('refuse') in (True, 'close') else None
    if nom == 'mien':
        s = r.get('seance', {})
        ordre = json.loads(sys.stdin.readline())['ordre'] if r.get('ecoute') else sys.stdin.read()
        entendu = ecouter() if r.get('ecoute') else []
        for i in range(s.get('tours', 3)):
            dit({'fait': 'cherche', 'sur': 'tour %d' % i, 'jetons': 1000 * (i + 1)} if not r.get('forme') else {'usage': {'entree': 1000, 'sortie': 100}})
            time.sleep(s.get('pause', 0.02))
            if any('interrompre' in x for x in entendu) and not s.get('sourd'):
                return dit({'fin': None})
        travailler(s, ordre)
        return dit({'fin': s.get('plante')}) if not r.get('forme') else None
    sys.exit('appel inattendu : %s' % a)


if __name__ == '__main__':
    if sys.argv[1] == 'poser':
        poser(sys.argv[2], json.loads(sys.argv[3]))
    elif sys.argv[1] == 'depot':
        petit_depot(sys.argv[2])
    elif sys.argv[1] == 'modele':
        print(Modeles(int(sys.argv[2]), *sys.argv[3:5], attente=0.05).server_port, flush=True)
        threading.Event().wait()
    else:
        jouer(sys.argv[2], sys.argv[3], sys.argv[4:])

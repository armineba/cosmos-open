# -*- coding: utf-8 -*-
"""Les modèles qui tournent déjà sur l'ordinateur de la personne : un serveur « compatible OpenAI », sur 127.0.0.1 et nulle part ailleurs.

  serveurs()       [{nom, port, modeles: {nom: empreinte}}] de ceux qui répondent ; rien n'est lancé, rien n'est installé
"""
import concurrent.futures
import hashlib
import http.client
import json
import os
import re

CONNUS = (('Ollama', 11434), ('LM Studio', 1234), ('llama.cpp', 8080))
MODELE = re.compile(r'[A-Za-z0-9][\w./:@+-]{0,119}', re.ASCII)
REPONSE_MAX = 1_000_000


def connus():
    """Les ports habituels. COSMOS_LOCAUX=« nom:port,… » les remplace, pour les essais et pour un port choisi par la personne."""
    v = os.environ.get('COSMOS_LOCAUX')
    if v is None:
        return CONNUS
    return tuple((n[:40], int(p)) for n, _, p in (x.rpartition(':') for x in v.split(',') if x) if p.isdigit() and 0 < int(p) < 65536)


def lire(port, chemin):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=1.5)
    try:
        c.request('GET', chemin, headers={'Accept': 'application/json'})
        r = c.getresponse()
        o = json.loads(r.read(REPONSE_MAX)) if r.status == 200 else {}
        return o if isinstance(o, dict) else {}
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        return {}
    finally:
        c.close()


def d_ollama(o):
    """{nom: empreinte}. Il répond aussi pour des modèles qui tournent chez lui, en ligne : ceux-là disent « remote_… », et leur nom finit d'ordinaire par « cloud ». Écartés : ils ne tournent pas ici."""
    r = {}
    for m in o.get('models') or []:
        d = re.fullmatch('(?:sha256:)?([0-9a-f]{64})', str(m.get('digest')))
        if d and not any(k.startswith('remote') and v for k, v in m.items()) and not re.search('[:-]cloud$', str(m.get('name')), re.I):
            r[m.get('name')] = d[1]
    return r


def des_autres(o, qui=None):
    """{nom: empreinte}. Ces serveurs ne donnent pas l'empreinte du fichier : « ~ » veut dire que celle-ci ne vaut que tant que le lanceur est ouvert."""
    return {m.get('id'): '~' + hashlib.sha256(json.dumps({k: v for k, v in m.items() if k != 'created'}, sort_keys=True).encode('utf-8')).hexdigest()
            for m in o.get('data') or [] if qui in (None, m.get('owned_by'))}


def un(nom, port):
    try:
        if nom == 'Ollama':
            vus = d_ollama(lire(port, '/api/tags'))
        else:                                                  # 8080 sert à tout, même à des relais vers des modèles en ligne : llama.cpp signe ses réponses
            vus = des_autres(lire(port, '/v1/models'), 'llamacpp' if nom == 'llama.cpp' else None)
    except (AttributeError, TypeError, ValueError):
        return None
    vus = {m: e for m, e in list(vus.items())[:200] if isinstance(m, str) and MODELE.fullmatch(m) and 'embed' not in m.lower()}      # un modèle « embed » ne sait pas répondre
    return {'nom': nom, 'port': port, 'modeles': vus} if vus else None


def empreinte(cle):
    """L'empreinte, relue à l'instant, du modèle « port/nom » ; None s'il n'est plus là."""
    port, _, modele = cle.partition('/')
    return next((s['modeles'].get(modele) for s in serveurs() if s['port'] == int(port)), None)


def serveurs():
    with concurrent.futures.ThreadPoolExecutor(4) as f:
        return [x for x in f.map(lambda c: un(*c), connus()) if x]

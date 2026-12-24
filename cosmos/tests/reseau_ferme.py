# -*- coding: utf-8 -*-
"""Réseau fermé pendant un essai des moissons : ce que le garde du dépôt (conftest.py et garde_reseau/) ne voit pas seul, compté par lui.

En tête d'un fichier d'essais : « from reseau_ferme import reseau_ferme  # noqa: F401 » (s'applique à tous ses essais).

Le garde du dépôt refuse et compte déjà toute sortie de Python et de node, programmes lancés compris. Trois voies lui échappent :
- ce qui obéit à un relais (DuckDB, qui sort hors de Python ; urllib) : HTTP_PROXY et HTTPS_PROXY mènent à un relais de cette machine, qui note l'hôte
  demandé et raccroche ;
- S3FileSystem de pyarrow, qui n'obéit à aucun relais : garde_s3/ ;
- un Python lancé avec -I, qui ne lit pas PYTHONPATH : le lancer par « isole ».
Ce que le relais ou S3 refuse dans l'essai, ou le relais dans un programme lancé, fait échouer l'essai ; le reste fait finir pytest en échec avec la liste.
test_reseau_ferme.py essaie chaque voie ; test_refus.py vérifie que les essais des moissons emploient tous ce fichier."""
import importlib.util
import os
import re
import socketserver
import sys
import threading
from urllib.parse import urlsplit

import pytest

try:
    import pyarrow.fs as pfs
except ImportError:
    pfs = None

TESTS = os.path.dirname(os.path.abspath(__file__))
GARDE, GARDE_S3 = os.path.join(TESTS, 'garde_reseau'), os.path.join(TESTS, 'garde_s3')
_spec = importlib.util.spec_from_file_location('garde_s3', os.path.join(GARDE_S3, 'sitecustomize.py'))
garde_s3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(garde_s3)


def _relais(garde, _fait=[]):
    """L'adresse du relais, ouvert une fois pour tous les essais. Il compte avant de raccrocher : quand l'appelant voit l'erreur, le compte est fait."""
    if not _fait:
        class Refus(socketserver.StreamRequestHandler):
            timeout = 10

            def handle(self):
                try:
                    cible = self.rfile.readline(9999).decode('latin-1').split()[1]           # « GET http://hôte/… » ou « CONNECT hôte:443 »
                    hote = urlsplit(cible if '://' in cible else '//' + cible).hostname
                except (IndexError, ValueError, OSError):
                    hote = 'demande illisible au relais'
                if not garde.ici(hote):
                    garde._compter('connexion', hote)

        class Relais(socketserver.ThreadingTCPServer):
            daemon_threads, request_queue_size = True, 128
        s = Relais(('127.0.0.1', 0), Refus)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        _fait.append('http://127.0.0.1:%d' % s.server_address[1])
    return _fait[0]


@pytest.fixture(autouse=True)
def reseau_ferme(monkeypatch, garde):
    for v in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'):
        monkeypatch.setenv(v, _relais(garde))
        monkeypatch.setenv(v.lower(), _relais(garde))
    for v in ('NO_PROXY', 'no_proxy'):
        monkeypatch.setenv(v, '127.0.0.1,localhost')
    monkeypatch.setenv('PYTHONPATH', os.pathsep.join([GARDE, GARDE_S3] + [p for p in os.environ['PYTHONPATH'].split(os.pathsep) if p != GARDE]))
    if pfs:
        monkeypatch.setattr(pfs, 'S3FileSystem', garde_s3.ferme(pfs.S3FileSystem, garde))


def isole(*commande):
    """« python -I programme arguments… », avec les gardes : -I écarte PYTHONPATH, donc un petit départ les charge puis s'efface."""
    depart = ('import runpy, sys; sys.path[:0] = %r; sys.modules.pop("sitecustomize", None); import sitecustomize; del sys.path[:2], sys.argv[0]; '
              'runpy.run_path(sys.argv[0], run_name="__main__")' % [GARDE, GARDE_S3])
    return [sys.executable, '-I', '-c', depart, *map(str, commande)]


# Seuls des blancs et des commentaires devant, et rien d'autre dans la même instruction.
_GARDE = re.compile(r"\A\ufeff?(?:\s|//[^\n]*\n|/\*.*?\*/)*(?:(?:const|let|var)\s+\w+\s*=\s*)?require\('\./sources_monde/garde_essais\.js'\)\s*;", re.S)


def garde_en_tete(nom, texte):
    """Vrai pour un fichier d'essais JavaScript de la racine dont la première instruction charge sources_monde/garde_essais.js : aucune connexion ne sort
    alors de cette machine, et il peut appeler fetch, par exemple pour montrer que le garde refuse."""
    return nom.lower().startswith('essai') and nom.endswith('.js') and bool(_GARDE.match(texte))

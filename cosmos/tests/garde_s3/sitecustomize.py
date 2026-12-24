# -*- coding: utf-8 -*-
"""S3FileSystem de pyarrow, refusé et compté hors de cette machine : cette bibliothèque compilée échappe au garde du dépôt (garde_reseau/) et n'obéit
à aucun relais. reseau_ferme.py l'emploie dans l'essai lui-même, et met ce dossier juste derrière garde_reseau/ dans PYTHONPATH pour les programmes Python
que l'essai lance. Importer pyarrow n'est pas une sortie : seul un S3FileSystem créé pour une autre machine est refusé.
Pas vu : une adresse « s3://… » donnée telle quelle à pyarrow (FileSystem.from_uri, read_table), qui ouvre S3 sans passer par cette classe."""
import importlib.machinery
import importlib.util
import os
import sys
from urllib.parse import urlsplit


def ferme(S3FileSystem, garde):
    class Ferme(S3FileSystem):
        def __init__(self, *a, **k):
            hote = urlsplit('//' + (k.get('endpoint_override') or 's3.amazonaws.com').split('://')[-1]).hostname
            if not garde.ici(hote):
                raise OSError(garde._compter('connexion', hote))
            super().__init__(*a, **k)
    return Ferme


class _Apres:
    """Le module compilé de pyarrow, chargé comme d'habitude, puis sa classe remplacée avant que quiconque la lise."""
    def find_spec(self, nom, chemin=None, cible=None):
        if nom != 'pyarrow._s3fs':
            return None
        sys.meta_path.remove(self)
        spec = importlib.util.find_spec(nom)
        charger = spec and spec.loader.exec_module

        def exec_module(module):
            charger(module)
            module.S3FileSystem = ferme(module.S3FileSystem, sys.modules['sitecustomize'])
        if spec:
            spec.loader.exec_module = exec_module
        return spec


if __name__ == 'sitecustomize':                        # au démarrage d'un programme lancé par un essai ; garde_reseau/ est déjà là
    sys.meta_path.insert(0, _Apres())
    suite = importlib.machinery.PathFinder.find_spec(__name__, [p for p in sys.path if os.path.basename(os.path.abspath(p)) not in ('garde_reseau', 'garde_s3')])
    if suite and suite.loader:                         # celui de la personne, que ce dossier cacherait
        suite.loader.exec_module(importlib.util.module_from_spec(suite))

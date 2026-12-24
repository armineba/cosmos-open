# -*- coding: utf-8 -*-
"""Le moteur (recherche par le sens, par les mots, par les titres) lu à travers le réseau, chez un miroir honnête puis chez un menteur. test_portable.py lit cette
partie d'une édition entière sur le disque ; ici, la petite base seulement est installée."""
import json
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from miroir_hostile import MAL, Miroir  # noqa: E402
from test_portable import Horloge, S, W, po  # noqa: E402,F401

DEMANDES = [dict(commande='centre'), dict(commande='chercher', textes=['price', 'wind'], k=5), dict(commande='chercher', textes=['price'], couche=['moissons'], k=5),
            dict(commande='titre', textes=['wind helpline price']), dict(commande='voisins', id=20, graphe=True, k=3), dict(commande='mesurer', ids=[3], n=12), dict(commande='point', id=5)]
FAUTES = ['bloc : un octet changé', 'bloc : celui d\'un autre fichier', 'Content-Range juste, octets d\'ailleurs', 'plus d\'octets que demandé', 'moins d\'octets que demandé', 'réponse 200 entière',
          'coupure au milieu du morceau', '403 partout', '429 Retry-After 3600', 'renvoi vers https://192.168.1.1', 'première ligne avec des signes de contrôle']


@pytest.fixture(scope='module')
def loin(S, tmp_path_factory):  # noqa: F811
    """L'édition « sens », sa petite base installée depuis le miroir ; le reste est lu chez lui."""
    entiere, base = os.path.dirname(S.dossiers['édition'][0]), tmp_path_factory.mktemp('loin')
    vitrine = base / 'vitrine'
    shutil.copytree(entiere, vitrine, ignore=shutil.ignore_patterns('moteur'))
    with Miroir(str(vitrine)) as m, pytest.MonkeyPatch.context() as mp:
        mp.setattr(po, 'EDITIONS', str(base / 'installees'))
        mp.setattr(po, 'note', lambda *a: None)
        mp.setattr(po, 'time', Horloge())                        # les pauses entre deux essais ne durent rien
        d = po.installer(m.adresse, po.lire_racine(entiere).empreinte)
        assert os.path.exists(os.path.join(d, 'origine.json'))
        neuf = str(base / 'neuf')
        shutil.copytree(d, neuf)
        yield m, neuf, base


def poser_tout(S):  # noqa: F811
    out = []
    for x in DEMANDES:
        x = {k: W(S, v) if k == 'id' else [W(S, i) for i in v] if k == 'ids' else v for k, v in x.items()}
        try:
            r = S.demander('édition', **x)
        except SystemExit as e:
            r = {'erreur': json.loads(str(e))['erreur'] if str(e).startswith('{') else str(e)}
        r.pop('edition', None)
        out.append(r)
    return out


def lire(S, loin, nom, faute):  # noqa: F811
    """Un programme neuf, un dossier neuf."""
    m, neuf, base = loin
    d = str(base / nom)
    if not os.path.exists(d):
        shutil.copytree(neuf, d)
    ici = S.dossiers['édition'], S.m.pop('édition')
    S.dossiers['édition'] = (os.path.join(d, 'moteur'),) * 2     # « demander » ne connaît que ce nom-là
    m.remettre(MAL[faute] if faute else None)
    try:
        return poser_tout(S), len(m.journal)
    finally:
        m.remettre(None)
        S.dossiers['édition'], S.m['édition'] = ici


def test_sens_miroir_honnete(S, loin):  # noqa: F811
    ici, (la, demandes) = poser_tout(S), lire(S, loin, 'honnete', None)
    assert demandes and not [x for x in ici if 'erreur' in x] and la == ici


@pytest.mark.parametrize('faute', FAUTES)
def test_sens_miroir_menteur(S, loin, faute):  # noqa: F811
    """Jamais une réponse différente de la vraie : la vraie, ou une phrase. Puis, le miroir redevenu honnête et le temps d'un refus passé, la vraie."""
    ici, nom = poser_tout(S), 'menteur %d' % FAUTES.index(faute)
    la, _ = lire(S, loin, nom, faute)
    dites = [x['erreur'] for x in la if set(x) == {'erreur'}]
    assert dites and all(a == b or set(a) == {'erreur'} for a, b in zip(la, ici)) and all(x.isprintable() for x in dites)
    assert os.path.exists(loin[2] / 'refus.json') == faute.startswith('4')
    po.retirer(str(loin[2] / 'refus.json'))
    assert lire(S, loin, nom, None)[0] == ici

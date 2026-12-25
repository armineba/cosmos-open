# -*- coding: utf-8 -*-
"""reseau_ferme.py, un garde de plus pour les essais : chaque voie de sortie est refusée ET comptée, même si l'essai avale l'erreur.

Un seul pytest est lancé, sur un petit dépôt d'une dizaine de fichiers ; chaque voie y est un essai qui tente de sortir et n'en dit rien.
Les adresses visées ne mènent nulle part : 192.0.2.1 est réservée aux documentations, « .test » n'existe pas."""
import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import RACINE, TESTS

DEBUT = '''import os, re, socket, subprocess, sys, urllib.request
import pytest
from reseau_ferme import reseau_ferme

def avale(f, *a, **k):
    try:
        f(*a, **k)
    except Exception as e:
        print(type(e), e)
    else:
        print('SORTI')

def enfant(code, commande=(sys.executable, '-c')):
    r = subprocess.run([*commande, code], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=100, env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    assert r.returncode == 0, r.stderr
    return r.stdout

def isole(tmp_path, code):
    from reseau_ferme import isole
    (tmp_path / 'p.py').write_text(code, encoding='utf-8')
    r = subprocess.run(isole(tmp_path / 'p.py', 'un', 'deux'), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=100)
    assert r.returncode == 0, r.stderr
    return r.stdout

def au_relais(demande):
    with socket.create_connection(('127.0.0.1', int(os.environ['HTTP_PROXY'].rsplit(':', 1)[1])), 20) as s:
        s.sendall(demande)
        assert s.recv(9) == b''

AVALE = "def avale(f, *a, **k):\\n    try:\\n        f(*a, **k)\\n    except Exception as e:\\n        print(type(e))\\n    else:\\n        print('SORTI')\\n"
DUCKDB = """import duckdb
c = duckdb.connect(config={'autoinstall_known_extensions': 'false'})
try:
    c.execute('LOAD httpfs')
except duckdb.Error:
    print('ABSENT')
else:
    c.execute('SET http_retries=0')
    for ou in ('http://192.0.2.1', 'https://duckdb.test'):
        avale(c.execute, "select * from read_parquet('%s/a.parquet')" % ou)
"""
S3 = "from pyarrow.fs import S3FileSystem\\navale(S3FileSystem, anonymous=True, region='us-east-1')\\n"
'''

# nom → (l'essai, ce que le garde doit avoir compté) ; d'abord ce qui fait échouer l'essai lui-même…
DANS_L_ESSAI = {
    'adresse': ("avale(socket.create_connection, ('192.0.2.1', 80), 2)", ['connexion 192.0.2.1']),
    'nom': ("avale(socket.getaddrinfo, 'nom.test', 80)", ['recherche de nom nom.test']),
    'urllib_http': ("avale(urllib.request.urlopen, 'http://192.0.2.1/', timeout=20)", ['connexion 192.0.2.1']),
    'urllib_https': ("avale(urllib.request.urlopen, 'https://urllib.test/', timeout=20)", ['connexion urllib.test']),
    'relais_illisible': ("au_relais(b'bonjour\\n')", ['connexion demande illisible au relais']),
    'duckdb': ("exec(DUCKDB, dict(avale=avale))", ['connexion 192.0.2.1', 'connexion duckdb.test']),
    'pyarrow': ("pytest.importorskip('pyarrow'); exec(S3, dict(avale=avale))", ['connexion s3.amazonaws.com']),
    'urllib_dans_un_programme': ("""enfant(AVALE + "import urllib.request; avale(urllib.request.urlopen, 'https://urllib.test/', timeout=20)")""", ['connexion urllib.test']),
    'duckdb_dans_un_programme': ('print(enfant(AVALE + DUCKDB))', ['connexion 192.0.2.1', 'connexion duckdb.test']),
}
# … puis ce que pytest ne peut que lister à la fin : l'essai reste vert, pytest finit en échec.
DANS_UN_PROGRAMME = {
    'python': ("""enfant(AVALE + "import socket; avale(socket.create_connection, ('192.0.2.1', 80), 2); avale(socket.getaddrinfo, 'nom.test', 80)")""", ['connexion 192.0.2.1', 'recherche de nom nom.test']),
    'python_pyarrow': ("pytest.importorskip('pyarrow'); enfant(AVALE + S3)", ['connexion s3.amazonaws.com']),
    'python_isole': ("""assert 'un deux' in isole(tmp_path, AVALE + "import socket, sys; print(*sys.argv[1:]); assert sys.flags.isolated and __name__ == '__main__' and __file__ == sys.argv[0]; avale(socket.create_connection, ('192.0.2.1', 80), 2)")""", ['connexion 192.0.2.1']),
    'python_isole_pyarrow': ("pytest.importorskip('pyarrow'); isole(tmp_path, AVALE + S3)", ['connexion s3.amazonaws.com']),
    'node': ("""enfant("fetch('http://192.0.2.1/').catch(() => fetch('https://node.test/')).catch(() => require('tls').connect({ port: 443, host: '192.0.2.1' }).on('error', () => 0))", ('node', '-e'))""",
             ['192.0.2.1', 'node.test', '192.0.2.1']),
}
# Rien ici ne sort : rien ne doit être compté.
SAGES = {
    'pyarrow_importe': """pytest.importorskip('pyarrow'); enfant("import pyarrow.parquet, pyarrow.fs, pyarrow.dataset")""",
    'pyarrow_ici': """pytest.importorskip('pyarrow'); enfant("import pyarrow.fs as f; f.S3FileSystem(anonymous=True, region='us-east-1', scheme='http', endpoint_override='127.0.0.1:9')")""",
    'relais_pour_cette_machine': "au_relais(b'GET http://127.0.0.1:9/ HTTP/1.1\\n')",
    'erreur_visible': "with pytest.raises(OSError): urllib.request.urlopen('http://127.0.0.1:9/', timeout=20)",
    'le_garde_de_la_personne_sert_aussi': "assert 'PERSONNE' in enfant('import sys; print(sys.PERSONNE)')",
}


@pytest.fixture(scope='module')
def bilan(tmp_path_factory):
    """Ce que pytest a dit du petit dépôt."""
    d = tmp_path_factory.mktemp('moissons') / 'le dépôt cloné'
    tests = d / 'cosmos' / 'tests'
    for nom in ('garde_reseau', 'garde_s3'):
        shutil.copytree(os.path.join(TESTS, nom), str(tests / nom), ignore=shutil.ignore_patterns('__pycache__'))
    for nom in ('conftest.py', 'reseau_ferme.py'):
        shutil.copy(os.path.join(TESTS, nom), str(tests))
    (d / 'sources_monde').mkdir()
    shutil.copy(os.path.join(RACINE, 'sources_monde', 'garde_essais.js'), str(d / 'sources_monde'))
    (d / 'a_moi').mkdir()
    (d / 'a_moi' / 'sitecustomize.py').write_text("import sys\nsys.PERSONNE = 'PERSONNE'\n", encoding='utf-8')
    essais = {**{n: e for n, (e, _) in {**DANS_L_ESSAI, **DANS_UN_PROGRAMME}.items()}, **SAGES}
    (tests / 'test_x.py').write_text(DEBUT + ''.join('\ndef test_%s(tmp_path):\n    %s\n' % c for c in essais.items()), encoding='utf-8')
    env = {k: v for k, v in os.environ.items() if k not in ('GARDE_RESEAU_JOURNAL', 'GARDE_ESSAIS', 'PYTEST_ADDOPTS', 'PYTEST_CURRENT_TEST', 'NODE_OPTIONS')}
    env.update(PYTHONPATH=str(d / 'a_moi'), RESEAU_JOURNAL=str(d / 'journal.txt'), PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1', PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    r = subprocess.run([sys.executable, '-m', 'pytest', 'cosmos/tests', '-q', '-rA', '-p', 'no:cacheprovider', '--basetemp', str(d / 'tmp')], cwd=str(d), env=env,
                       capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    return r.returncode, r.stdout + r.stderr


def fin(bilan, nom):
    """Comment cet essai a fini, et ce qu'il a affiché."""
    m = re.search(r'^(PASSED|FAILED|SKIPPED|ERROR) \S+::test_%s\b' % nom, bilan[1], re.M)
    affiche = re.search(r'^_+ test_%s _+\n(.*?)(?=^_+ test_|^=+ )' % nom, bilan[1], re.M | re.S)
    if 'ABSENT' in (affiche[1] if affiche else ''):
        pytest.skip("l'extension httpfs de DuckDB n'est pas installée sur cette machine")
    assert m, bilan[1][-3000:]
    return m[1], affiche[1] if affiche else ''


@pytest.mark.parametrize('nom', DANS_L_ESSAI)
def test_une_sortie_avalee_fait_echouer_l_essai(bilan, nom):
    comment, affiche = fin(bilan, nom)
    assert comment == 'FAILED' and 'SORTI' not in affiche, bilan[1][-3000:]
    assert 'cet essai a voulu sortir de cette machine (%s)' % ' ; '.join(DANS_L_ESSAI[nom][1]) in affiche, affiche


@pytest.mark.parametrize('nom', DANS_UN_PROGRAMME)
def test_une_sortie_avalee_par_un_programme_est_listee(bilan, nom):
    if nom == 'node' and not shutil.which('node'):
        pytest.skip('node absent')
    comment, affiche = fin(bilan, nom)
    vus = re.findall(r'^programme lancé par un essai : \S+::test_%s : (.*?) \((?:python|node)' % nom, bilan[1], re.M)
    assert comment == 'PASSED' and 'SORTI' not in affiche and bilan[0] == 1, affiche
    assert [v.replace('connexion ou recherche de nom ', '') for v in vus] == DANS_UN_PROGRAMME[nom][1], bilan[1][-3000:]


@pytest.mark.parametrize('nom', SAGES)
def test_ce_qui_ne_sort_pas_n_est_pas_compte(bilan, nom):
    assert fin(bilan, nom)[0] == 'PASSED' and '::test_%s : ' % nom not in bilan[1], bilan[1][-3000:]

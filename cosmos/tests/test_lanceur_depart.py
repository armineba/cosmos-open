# -*- coding: utf-8 -*-
"""Le premier démarrage : Cosmos.cmd, demarrer.ps1, et le lanceur ouvert sans console.

COSMOS_PYTHON_ZIP=…\\python-3.14.11-embed-amd64.zip : le vrai fichier de python.org, déjà pris ; sans lui, l'essai entier est sauté (aucun essai ne va sur le réseau).
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LANCEUR = os.path.join(RACINE, 'cosmos', 'lanceur')
sys.path[0:0] = [LANCEUR]
import agents  # noqa: E402

windows = pytest.mark.skipif(sys.platform != 'win32', reason='seulement sous Windows')


def lire(*p):
    with open(os.path.join(*p), 'rb') as f:
        return f.read()


def test_les_deux_fichiers_de_depart_se_lisent_partout():
    """Un .cmd avec un accent, ou un .ps1 sans marque UTF-8, se lit de travers sur un Windows français."""
    cmd, ps = lire(RACINE, 'Cosmos.cmd'), lire(LANCEUR, 'demarrer.ps1')
    assert cmd.isascii() and ps.startswith(b'\xef\xbb\xbf')
    for t in (cmd, ps):
        assert t.count(b'\n') == t.count(b'\r\n') > 5
    assert b'NoDefaultCurrentDirectoryInExePath=1' in cmd and b'%SystemRoot%\\System32\\WindowsPowerShell' in cmd
    assert b'exit 3' in ps and b'"%CODE%"=="3"' in cmd
    assert re.findall(rb'https?://([^/"]+)', ps) == [b'www.python.org'] and len(re.findall(rb"'[0-9a-f]{64}'", ps)) == 2


def test_l_accueil_dit_quoi_verifier_avant_le_premier_double_clic():
    """L'adresse du vrai dépôt, et tout ce que le lanceur prend en ligne, dans les deux langues. Dans l'arbre public, les deux langues ne sont pas séparées par un titre : le fichier entier sert alors pour chacune."""
    accueil = lire(RACINE, 'README.md').decode('utf-8')
    if "Vérifie l'adresse" not in accueil:
        pytest.skip('la section « Avant d\'ouvrir le lanceur » n\'est pas encore dans README.md')      # à retirer dès qu'elle y est
    fr, _, en = accueil.partition('\n# The cosmos\n')
    sites = {x.decode() for x in re.findall(rb'https?://([^/"]+)', lire(LANCEUR, 'demarrer.ps1'))}
    for t, phrase in ((fr, "Vérifie l'adresse"), (en or fr, 'Check the address')):
        assert phrase in t and re.search(r'https://github\.com/[\w-]+/cosmos-ouvert\b', t)
        assert [x for x in ('Cosmos.cmd', 'cosmos.sh', 'cosmos/lanceur/edition.json', '`claude`', '`codex`', '`gh`', *sites) if x not in t] == []


@pytest.mark.parametrize('range_', ['true', 'false', 'input'])
def test_git_rend_ces_fichiers_a_l_octet_pres(tmp_path, monkeypatch, range_):
    """Quel que soit le réglage de git chez celui qui enregistre et chez celui qui prend. Sans .gitattributes, un clone fait sous Linux abîmait Cosmos.cmd (vu le 24/12/2026)."""
    git = shutil.which('git')
    if not git:
        pytest.skip('git absent')
    for k, v in {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_AUTHOR_NAME': 'a', 'GIT_AUTHOR_EMAIL': 'a@exemple.org', 'GIT_COMMITTER_NAME': 'a', 'GIT_COMMITTER_EMAIL': 'a@exemple.org'}.items():
        monkeypatch.setenv(k, v)
    ici = tmp_path / 'ici'
    noms = ['.gitattributes', 'Cosmos.cmd', 'cosmos.sh', 'cosmos/lanceur/demarrer.ps1', 'cosmos/lanceur/lanceur.py', 'cosmos/lanceur/cosmos.ico']
    vrais = {n: lire(RACINE, *n.split('/')) for n in noms}
    for n, t in vrais.items():
        os.makedirs(os.path.dirname(ici / n), exist_ok=True)
        (ici / n).write_bytes(t)
    for a in (['init', '-q', '-b', 'main'], ['config', 'core.autocrlf', range_], ['config', 'core.safecrlf', 'false'], ['add', '-A'], ['commit', '-qm', 'x'], ['archive', '--format=zip', '-o', str(tmp_path / 'a.zip'), 'HEAD']):
        subprocess.run([git, *a], cwd=ici, check=True, capture_output=True)
    with zipfile.ZipFile(tmp_path / 'a.zip') as z:
        assert {n: z.read(n) for n in noms} == vrais
    for prend in ('true', 'false', 'input'):
        subprocess.run([git, '-c', 'core.autocrlf=' + prend, 'clone', '-q', str(ici), str(tmp_path / prend)], check=True, capture_output=True)
        assert {n: (tmp_path / prend / n).read_bytes() for n in noms} == vrais, prend


def test_l_icone_est_une_icone():
    t = lire(LANCEUR, 'cosmos.ico')
    n = struct.unpack('<HHH', t[:6])
    assert n == (0, 1, 5)
    for i in range(5):
        l, h, _, _, _, bits, taille, debut = struct.unpack('<BBBBHHII', t[6 + 16 * i:22 + 16 * i])
        assert l == h and bits == 32 and t[debut:debut + 8] == b'\x89PNG\r\n\x1a\n' and debut + taille <= len(t)
        assert struct.unpack('>II', t[debut + 16:debut + 24]) == ((l or 256),) * 2


@pytest.fixture
def dossier(tmp_path):
    """Le lanceur, dans un dossier au nom pénible."""
    d = tmp_path / "Le cosmos d'été [1] & co"
    shutil.copytree(LANCEUR, d / 'cosmos' / 'lanceur', ignore=shutil.ignore_patterns('__pycache__'))
    for f in ('portable.py', 'reglages.json'):
        shutil.copy(os.path.join(RACINE, 'cosmos', f), d / 'cosmos')
    shutil.copy(os.path.join(RACINE, 'Cosmos.cmd'), d)
    return d


def ouvrir(d, zip_, *mots):
    """(code, ce qui est écrit). Vers un fichier, pas un tuyau : le lanceur qui reste ouvert le garderait, et l'essai attendrait sa fin. Toujours avec « --edition » : sans elle, il chercherait en ligne celle que nous avons publiée."""
    piege = d.parent / 'piege'                                 # ce qu'un autre logiciel a pu laisser : l'une arrête un Python ordinaire, l'autre met son json.py à la place du vrai
    piege.mkdir(exist_ok=True)
    (piege / 'json.py').write_text('raise SystemExit(1)')
    chemin = os.pathsep.join(os.path.join(os.environ['SystemRoot'], 'System32', x) for x in ('', r'WindowsPowerShell\v1.0'))      # ni « claude » ni « gh » de cette machine : le lanceur leur demanderait où ils en sont
    env = dict(os.environ, PATH=chemin, COSMOS_LOCAUX='', COSMOS_SANS_QUESTION='1', COSMOS_PYTHON_ZIP=str(zip_), PYTHONHOME='C:\\nulle\\part', PYTHONPATH=str(piege))
    with open(str(d) + '.txt', 'wb') as f:
        code = subprocess.run('cmd /d /c ""%s" %s"' % (d / 'Cosmos.cmd', subprocess.list2cmdline([*mots, '--edition', str(d.parent / 'aucune')])), cwd=os.environ['SystemRoot'], env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=f,
                              timeout=60, creationflags=subprocess.CREATE_NO_WINDOW).returncode
    return code, lire(str(d) + '.txt')


@windows
@pytest.mark.parametrize('contenu', [b'PK pas le bon fichier', None])
def test_un_autre_fichier_n_est_jamais_ouvert(dossier, tmp_path, contenu):
    faux = tmp_path / 'python.zip'
    if contenu:
        faux.write_bytes(contenu)
    code, dit = ouvrir(dossier, faux)
    assert code == 1 and (b'attendu' in dit) is bool(contenu)
    assert sorted(os.listdir(dossier)) == ['Cosmos.cmd', 'cosmos']                                        # rien de laissé derrière


@windows
@pytest.mark.parametrize('dedans', [(), ('pythonw.exe', 'python314.zip')])
def test_un_dossier_python_incomplet_ne_bloque_pas(dossier, tmp_path, dedans):
    """Vide, ou à moitié rempli : mis de côté sans rien effacer, et dit ; le départ continue (ici, jusqu'au paquet, qui n'est pas le bon)."""
    (dossier / 'python').mkdir()
    for f in dedans:
        (dossier / 'python' / f).write_bytes(b'x')
    faux = tmp_path / 'faux.zip'
    faux.write_bytes(b'x')
    code, dit = ouvrir(dossier, faux)
    dit = dit.decode('cp850', 'replace') + dit.decode('utf-8', 'replace')
    cote = [x for x in os.listdir(dossier) if x.startswith('python')]
    assert code == 1 and len(cote) == 1 and re.fullmatch('python.incomplet-[0-9a-f]{8}', cote[0]) and cote[0] in dit and 'fichier attendu' in dit and sorted(os.listdir(dossier / cote[0])) == sorted(dedans)


@windows
def test_un_dossier_python_incomplet_et_pris_dit_quoi_faire(dossier, tmp_path):
    (dossier / 'python').mkdir()
    pris = subprocess.Popen([sys.executable, '-c', 'import time; print(1, flush=True); time.sleep(60)'], cwd=dossier / 'python', stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        pris.stdout.readline()
        code, dit = ouvrir(dossier, 'rien')
    finally:
        pris.kill()
        pris.wait()
        pris.stdout.close()
    assert code == 1 and b'efface-le, puis recommence' in dit and os.listdir(dossier / 'python') == []


@windows
@pytest.mark.skipif(not os.environ.get('COSMOS_PYTHON_ZIP'), reason='COSMOS_PYTHON_ZIP absent')
def test_du_double_clic_a_la_fenetre(dossier, tmp_path):
    """Un ordinateur sans Python : un double-clic le range dans le dossier, fait le raccourci et ouvre le lanceur ; le second double-clic retrouve le même."""
    zip_ = os.environ['COSMOS_PYTHON_ZIP']
    assert hashlib.sha256(lire(zip_)).hexdigest().encode() in lire(LANCEUR, 'demarrer.ps1')
    donnees = tmp_path / 'données de moi'
    f = donnees / 'lanceur' / 'ouvert.json'
    code, dit = ouvrir(dossier, zip_, '--sans-fenetre', '--donnees', str(donnees))
    assert code == 0, dit
    assert sorted(os.listdir(dossier)) == ['Cosmos.cmd', 'Cosmos.lnk', 'cosmos', 'python'] and not [x for x in os.listdir(dossier / 'python') if x.endswith('._pth')]
    pids = []
    try:
        o = _attendre(f)
        pid = _qui_ecoute(o['port'])
        pids.append(pid)
        lien = "$r = (New-Object -ComObject WScript.Shell).CreateShortcut('%s'); $r.Arguments; $r.WorkingDirectory" % str(dossier / 'Cosmos.lnk').replace("'", "''")
        vu = subprocess.run([agents.du_systeme(r'WindowsPowerShell\v1.0\powershell.exe'), '-NoProfile', '-Command', lien], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout.splitlines()
        assert vu[0] == rb'-E -s -B cosmos\lanceur\lanceur.py' and len(vu) == 2      # rien de l'ancienne adresse : un dossier déplacé garde un raccourci qui marche, Windows retrouve le reste
        assert ouvrir(dossier, 'rien', '--sans-fenetre', '--donnees', str(donnees))[0] == 0
        time.sleep(2)
        assert json.loads(f.read_text()) == o and _qui_ecoute(o['port']) == pid                          # toujours le premier
        nom = subprocess.run([agents.du_systeme('tasklist.exe'), '/FI', 'PID eq %d' % pid, '/FO', 'CSV', '/NH'], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        assert nom.startswith(b'"pythonw.exe"')                                                          # donc sans fenêtre noire
        ailleurs = tmp_path / 'autres données'                 # Python est déjà rangé : cette fois, c'est Cosmos.cmd qui ouvre le lanceur lui-même
        assert ouvrir(dossier, 'rien', '--sans-fenetre', '--donnees', str(ailleurs))[0] == 0
        pids.append(_qui_ecoute(_attendre(ailleurs / 'lanceur' / 'ouvert.json')['port']))
        assert pids[1] != pid
    finally:
        for pid in pids:
            subprocess.run([agents.du_systeme('taskkill.exe'), '/PID', str(pid), '/T', '/F'], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def _attendre(f):
    for _ in range(150):
        if f.exists():
            return json.loads(f.read_text())
        time.sleep(0.2)
    raise AssertionError('le lanceur ne s\'est pas ouvert')


def _qui_ecoute(port):
    t = subprocess.run([agents.du_systeme('netstat.exe'), '-ano', '-p', 'TCP'], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout.decode('ascii', 'replace')
    l = [x.split() for x in t.splitlines() if ':%d ' % port in x and x.split()[2].endswith(':0')]
    assert [x[1] for x in l] == ['127.0.0.1:%d' % port]                                                   # cet ordinateur seulement
    return int(l[0][-1])


@windows
@pytest.mark.parametrize('console', [False, True])
def test_une_panne_au_depart_se_voit(tmp_path, console):
    """Sans console, le message part dans une boîte ; avec une console, il reste dans la console."""
    (tmp_path / 'fichier').write_text('')
    code = '''import ctypes, runpy, sys
vus = []
class U:
    def MessageBoxW(self, a, texte, titre, c): open(%r, "w", encoding="utf-8").write(titre + "|" + texte)
class W: user32 = U()
W.kernel32 = ctypes.windll.kernel32
ctypes.windll = W()
sys.argv = ["lanceur.py", "--donnees", %r]
sys.path.insert(0, %r)
if not %r: sys.stderr = sys.stdout = None
runpy.run_path(%r, run_name="__main__")''' % (str(tmp_path / 'boite'), str(tmp_path / 'fichier' / 'd'), LANCEUR, console, os.path.join(LANCEUR, 'lanceur.py'))
    r = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    assert r.returncode == 1
    if console:
        assert b"Impossible d'" in r.stderr and not (tmp_path / 'boite').exists()
    else:
        assert (tmp_path / 'boite').read_text(encoding='utf-8').startswith("Cosmos|Impossible d'écrire dans ")


def test_un_dossier_incomplet_dit_quoi(tmp_path):
    shutil.copytree(LANCEUR, tmp_path / 'c' / 'cosmos' / 'lanceur', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy(os.path.join(RACINE, 'cosmos', 'portable.py'), tmp_path / 'c' / 'cosmos')
    r = subprocess.run([sys.executable, '-B', str(tmp_path / 'c' / 'cosmos' / 'lanceur' / 'lanceur.py'), '--sans-fenetre', '--donnees', str(tmp_path / 'd')], capture_output=True, timeout=30,
                       env=dict(os.environ, PYTHONIOENCODING='utf-8'), **agents._SANS_FENETRE)
    assert r.returncode == 1 and r.stderr.decode().startswith('Il manque un fichier du cosmos : %s.' % os.path.join('cosmos', 'reglages.json'))


def test_les_outils_gardent_leur_console_cachee(tmp_path, monkeypatch):
    for n in ('pythonw.exe', 'python.exe'):
        (tmp_path / n).write_text('')
    monkeypatch.setattr(sys, 'executable', str(tmp_path / 'pythonw.exe'))
    assert agents.python() == str(tmp_path / 'python.exe')
    os.remove(tmp_path / 'python.exe')
    assert agents.python() == sys.executable


@windows
@pytest.mark.parametrize('reste, dit, pas', [([], b'Extraire tout', b'python.org'), (['cosmos/lanceur/demarrer.ps1'], b"n'a pas permis", b'Extraire')])
def test_cmd_ne_se_ferme_pas_sans_un_mot(tmp_path, reste, dit, pas):
    """Ouvert dans le ZIP sans l'extraire, ou PowerShell refusé par Windows : la fenêtre se fermait en 0,2 s, avant qu'on puisse lire. Ici, un demarrer.ps1 qui échoue tout seul tient lieu de refus."""
    d = tmp_path / 'un zip'
    d.mkdir()
    shutil.copy(os.path.join(RACINE, 'Cosmos.cmd'), d)
    for f in reste:
        os.makedirs(os.path.dirname(d / f), exist_ok=True)
        (d / f).write_text('throw "non"')
    code, vu = ouvrir(d, 'rien')
    assert code == 1 and dit in vu and pas not in vu


@windows
def test_windows_ne_permet_pas_et_ca_se_voit(dossier, tmp_path, monkeypatch):
    """PowerShell refuse de lire notre fichier : c'est Cosmos.cmd qui le dit. Une variable nommée ERRORLEVEL cachait ce refus, et la fenêtre se fermait sans un mot."""
    monkeypatch.setenv('ERRORLEVEL', '0')
    (dossier / 'cosmos' / 'lanceur' / 'demarrer.ps1').write_text('exit 1\r\n')
    code, vu = ouvrir(dossier, 'rien')
    assert code == 1 and b"n'a pas permis" in vu


@windows
def test_une_panne_deja_dite_ne_l_est_pas_deux_fois(dossier, tmp_path):
    (tmp_path / 'faux.zip').write_bytes(b'x')
    code, vu = ouvrir(dossier, tmp_path / 'faux.zip')
    assert code == 1 and b'attendu' in vu and b"n'a pas permis" not in vu


@windows
@pytest.mark.parametrize('casse, dit', [('', 'Il manque un fichier du cosmos : portable'), ('<<<<<<< ici\n', 'Un fichier du cosmos est abîmé : maj.py')], ids=['manque', 'abime'])
def test_un_programme_manque_et_ca_se_voit(tmp_path, casse, dit):
    """Un antivirus a pris portable.py, ou des marques de conflit sont restées dans un fichier : sans console, rien ne s'affichait."""
    shutil.copytree(LANCEUR, tmp_path / 'c' / 'cosmos' / 'lanceur', ignore=shutil.ignore_patterns('__pycache__'))
    if casse:
        shutil.copy(os.path.join(RACINE, 'cosmos', 'portable.py'), tmp_path / 'c' / 'cosmos')
        (tmp_path / 'c' / 'cosmos' / 'lanceur' / 'maj.py').write_text(casse, encoding='utf-8')
    f = str(tmp_path / 'c' / 'cosmos' / 'lanceur' / 'lanceur.py')
    code = '''import ctypes, runpy, sys
class U:
    def MessageBoxW(self, a, texte, titre, c): open(%r, "w", encoding="utf-8").write(titre + "|" + texte)
class W: user32 = U()
W.kernel32 = ctypes.windll.kernel32
ctypes.windll = W()
sys.argv = ["lanceur.py"]
sys.stderr = sys.stdout = None
runpy.run_path(%r, run_name="__main__")''' % (str(tmp_path / 'boite'), f)
    assert subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW).returncode == 1
    assert (tmp_path / 'boite').read_text(encoding='utf-8') == 'Cosmos|%s. Reprends le dossier entier.' % dit

# -*- coding: utf-8 -*-
"""Ce que la relecture du premier démarrage a trouvé (24/12/2026) : les liens écrits par des inconnus, un autre compte de l'ordinateur, un programme posé à côté de cosmos.sh.
Et ce que la relecture des essais instables a trouvé le même jour : « quitter » qui ferme avant de répondre."""
import json
import os
import re
import shutil
import subprocess
import sys
import time

import pytest

from test_lanceur import Fenetre, f, juste, la, ouvrir, sans_agent  # noqa: F401

NODE = shutil.which('node')                                    # avant qu'un essai change le chemin
RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ================================================================ un lien du dehors
def test_un_lien_part_dans_le_navigateur_habituel(f, monkeypatch):  # noqa: F811
    """La fenêtre du lanceur a éteint l'alerte des faux sites. Rien d'autre qu'une adresse du web ne passe : sous Windows, l'ouvrir lancerait un programme."""
    ouvertes = []
    monkeypatch.setattr(la.webbrowser, 'open', lambda a: ouvertes.append(a) or 'muet' not in a)
    for demander in (lambda u: f.carte('dehors', u.encode('utf-8'))[0], lambda u: f.agir({'action': 'dehors', 'adresse': u})[0]):
        for bon, parti in (('https://doi.org/10.1000/x(1)?a=b&c=%20#d', None), ('http://exemple.org:8080', None), ('https://medium.com/@nom', None), ('https://a_b.exemple.org/', None), ('https://a.org/x|y"z d', 'https://a.org/x%7Cy%22z%20d')):
            assert demander(bon) == 200 and ouvertes.pop() == (parti or bon)
        for mauvais in ('', 'C:\\Windows\\System32\\calc.exe', 'file:///etc/passwd', 'calc.exe', 'javascript:alert(1)', '-n https://a.org', ' https://a.org', 'ms-settings:x', 'https://a.org/' + 'x' * 2100, 'https://é.org/', 'https://doi.org@a.org/', 'https://a.org\\@b.org/', 'https:/a.org', 'https://', 'http://127.0.0.1:8787/', 'http://2130706433/', 'http://[::1]/', 'http://localhost/a', 'http://box.lan/', 'http://routeur/'):
            assert demander(mauvais) == 400 and not ouvertes, mauvais
        assert demander('https://muet.org') == 400 and ouvertes.pop()      # aucun navigateur ne s'est ouvert
    assert f.demander('POST', '/carte/faux/dehors', 'https://a.org')[0] == 404 and f.carte('dehors', b'https://a.org', Origin='https://exemple.org')[0] == 403 and f.carte('dehors')[0] == 404
    assert f.demander('POST', '/api/agir', json.dumps({'action': 'dehors', 'adresse': 'https://a.org'}), Content_Type='application/json')[0] == 401 and f.carte('dehors', b'x' * 9000)[0] == 413 and not ouvertes


PAGE = r"""const lire = require('fs').readFileSync, [carte, page] = process.argv.slice(1).map((f) => lire(f, 'utf8'));
const suite = [], poser = (genre, faire) => suite.push([genre, faire]);
const clic = async (genre, a, button = 0) => { let tenu = false; for (const [g, f] of suite) if (g === genre) f({ button, target: { closest: () => a }, preventDefault: () => { tenu = true; } }); await 0; await 0; return tenu; };
const lien = (origin) => ({ origin, href: origin + '/x', textContent: 'lire', replaceWith(t) { this.devenu = t; } });
(async () => {
  for (const [texte, debut, ou] of [[carte, '  if (/^\\/carte', '/carte/cle/'], [carte, '  if (/^\\/carte', '/index.html'], [page, "  for (const genre of ['click'", '/']]) {
    suite.length = 0; const partis = [], i = texte.indexOf(debut), bloc = texte.slice(i, texte.indexOf('\n  });\n', i) + 6);
    new Function('location', 'document', 'addEventListener', 'fetch', 'agir', bloc)({ pathname: ou, origin: 'http://127.0.0.1:5' }, { addEventListener: poser }, poser, (u, o) => { partis.push([u, o.method, o.body]); return Promise.resolve({ ok: partis.length < 2 }); }, (x, o) => partis.push([x, o.adresse]));
    const l = lien('https://a.org'), r = [await clic('click', l), await clic('auxclick', l, 1), await clic('auxclick', l, 2), await clic('click', lien('http://127.0.0.1:5')), await clic('click', null)];
    console.log(JSON.stringify([r, partis, l.devenu || null]));
  }
})();"""


@pytest.mark.skipif(not NODE, reason='node absent')
def test_un_clic_sur_un_lien_ne_change_pas_de_page():
    """La carte (ouverte par le lanceur seulement) et l'écran du lanceur : clic ordinaire et clic du milieu. Une adresse refusée redevient du texte."""
    r = subprocess.run([NODE, '-e', PAGE, os.path.join(RACINE, 'cosmos', 'interface.js'), os.path.join(RACINE, 'cosmos', 'lanceur', 'page', 'lanceur.js')], capture_output=True, encoding='utf-8')
    carte, seule, page = map(json.loads, r.stdout.splitlines())
    clics, rien = [True, True, False, False, False], [False] * 5
    assert carte == [clics, [['dehors', 'POST', 'https://a.org/x']] * 2, 'lire (adresse refusée)'], r.stderr
    assert seule == [rien, [], None] and page == [clics, [['dehors', 'https://a.org/x']] * 2, None]


# ================================================================ quitter
def test_quitter_repond_puis_ferme(tmp_path, monkeypatch):
    """Le programme s'arrête dès qu'on ferme : la page recevait parfois une liaison coupée au lieu d'une réponse. Et une page déjà partie n'empêche pas de fermer."""
    with Fenetre(la.Lanceur(str(tmp_path / 'd'))) as x:
        ordre, rendre, quitter = [], la.Reponse.rendre, lambda: x.agir({'action': 'quitter'})
        monkeypatch.setattr(x.L, 'arreter', lambda: ordre.append('ferme'))
        monkeypatch.setattr(la.Reponse, 'rendre', lambda *a, **k: (rendre(*a, **k), ordre.append('répond')))
        fin = time.time() + 5
        assert quitter()[1] == b'{}'
        while len(ordre) < 2 and time.time() < fin:
            time.sleep(0.01)
        assert ordre == ['répond', 'ferme']

        def coupee(*a, **k):
            raise ConnectionResetError
        monkeypatch.setattr(la.Reponse, 'rendre', coupee)
        with pytest.raises(OSError):
            quitter()
        assert ordre == ['répond', 'ferme', 'ferme']


# ================================================================ un autre compte de l'ordinateur
VOLEUR = """import http.client, json, sys
c = http.client.HTTPConnection('127.0.0.1', int(sys.argv[1]), timeout=10)
c.request('POST', '/api/entrer', json.dumps({'billet': sys.argv[2]}), {'Content-Type': 'application/json'})
print(c.getresponse().status)"""


@pytest.mark.skipif(not sys.platform.startswith('linux') or os.getuid() != 0, reason='il faut un deuxième compte : Linux, en root')
def test_un_autre_compte_n_entre_pas_avec_le_billet(tmp_path, juste, monkeypatch):  # noqa: F811
    """Le billet se lit dans « ps » : un autre compte entrait avant le navigateur, et réglait le lanceur à la place de la personne. Ici le lanceur est à 12345, le voleur à 65534."""
    monkeypatch.setattr(os, 'getuid', lambda: 12345)
    with Fenetre(ouvrir(tmp_path, juste)) as x:
        b = x.L.billet()
        entrer = lambda uid: subprocess.run([sys.executable, '-I', '-c', VOLEUR, str(x.port), b], user=uid, capture_output=True, text=True, timeout=30, cwd='/').stdout.strip()
        assert entrer(65534) == '403' and entrer(12345) == '200' and entrer(12345) == '401'      # refusé au voleur, le billet sert encore à la personne


def test_qui_appelle_se_lit_dans_le_systeme(tmp_path, monkeypatch):
    """Une liaison finie est notée au compte de root. Un autre compte en ouvrait depuis 127.0.0.2, au même port que la sienne : lue d'abord, elle le faisait entrer."""
    monkeypatch.setattr(os, 'getuid', lambda: 1000, raising=False)
    monkeypatch.setattr(sys, 'byteorder', 'little')
    tete = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n'
    ligne = lambda a, b, uid, etat='01': '   0: %s %s %s 00000000:00000000 00:00000000 00000000 %5d        0 1 1 0 20 4 30 10 -1\n' % (a, b, etat, uid)
    v4, v6, nous, un = tmp_path / 'tcp', tmp_path / 'tcp6', '0100007F:1F90', '0000000000000000FFFF00000100007F'
    leurre = ligne('0200007F:A006', nous, 0, '06') + ligne('0200007F:A006', nous, 0)
    v4.write_text(tete + ligne(nous, '0100007F:A001', 1000) + ligne('0100007F:A001', nous, 1001) + ligne('0100007F:A002', nous, 1000) + ligne('0100007F:A003', nous, 0) + leurre + ligne('0100007F:A006', nous, 1001)
                  + ligne('0200007F:A007', nous, 1001) + ligne('0100007F:A008', nous, 0, '05'))
    v6.write_text(tete + ligne(un + ':A004', un + ':1F90', 1001) + 'ligne coupee')       # Firefox passe par une adresse IPv6 pour joindre 127.0.0.1
    qui = lambda p, *f: la.autre_compte(('127.0.0.1', p), ('127.0.0.1', 0x1F90), f or (str(v4), str(v6)))
    assert [p for p in range(0xA001, 0xA009) if qui(p)] == [0xA001, 0xA004, 0xA006, 0xA008]      # 7 : quelqu'un d'autre, d'une autre adresse ; 8 : personne n'attend plus la réponse
    assert not qui(0xA001, str(tmp_path / 'absent')) and la.autre_compte(('127.0.0.2', 0xA007), ('127.0.0.1', 0x1F90), (str(v4),))


# ================================================================ une clé USB
def test_un_disque_sans_droits_par_compte(tmp_path, monkeypatch):
    """Y écrire marche, mais le système refuse d'en changer les droits : le lanceur ne s'ouvrait plus."""
    vus = []

    def refuse(f, *a, **k):
        vus.append(f)
        raise PermissionError(1, 'Operation not permitted')
    d = str(tmp_path / 'd')
    la.Lanceur(d)
    monkeypatch.setattr(la.os, 'name', 'posix')                # le dossier existe déjà : rien d'autre ne dépend de ce nom ici
    monkeypatch.setattr(la.os, 'chmod', refuse)
    assert la.Lanceur(d).etat['cosmos'] == {'phase': 'cherche'} and vus == [os.path.join(d, 'lanceur')]


# ================================================================ cosmos.sh
@pytest.mark.skipif(sys.platform == 'win32', reason='cosmos.sh est pour Linux et macOS')
@pytest.mark.parametrize('avant', ['', '.:', ':', 'cosmos:'], ids=['ordinaire', 'point', 'vide', 'relatif'])
def test_cosmos_sh_ne_lance_rien_de_pose_a_cote(tmp_path, avant):
    """Un « python3 » dans le dossier où l'on est (un téléchargement, par exemple) partait à la place du vrai dès que PATH contenait « . » ou une entrée vide."""
    d = tmp_path / 'le cosmos'
    shutil.copytree(os.path.join(RACINE, 'cosmos', 'lanceur'), d / 'cosmos' / 'lanceur', ignore=shutil.ignore_patterns('__pycache__'))
    for x in ('portable.py', 'index.html', 'reglages.json'):
        shutil.copy(os.path.join(RACINE, 'cosmos', x), d / 'cosmos')
    shutil.copy(os.path.join(RACINE, 'cosmos.sh'), d)
    for ou in (d, d / 'cosmos'):
        for n in ('python3', 'python', 'dirname', 'uname', 'git'):
            (ou / n).write_text('#!/bin/sh\necho joue >> "%s"\n' % (tmp_path / 'joue'))
            (ou / n).chmod(0o755)
    p = subprocess.Popen(['/bin/sh', 'cosmos.sh', '--sans-fenetre', '--edition', str(tmp_path / 'aucune'), '--donnees', str(tmp_path / 'd')], cwd=d, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         env={'PATH': avant + os.path.dirname(sys.executable) + ':/usr/bin:/bin', 'HOME': str(tmp_path), 'LANG': 'C.UTF-8', 'COSMOS_LOCAUX': ''})
    try:
        dit = p.stdout.readline()
    finally:
        p.terminate()
        reste = p.communicate(timeout=30)
    assert re.match(r'http://127\.0\.0\.1:\d+/\?billet=', dit) and not (tmp_path / 'joue').exists(), (dit, reste)

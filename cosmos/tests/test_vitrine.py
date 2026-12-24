# -*- coding: utf-8 -*-
"""L'édition légère (cosmos/vitrine.py) : un petit jeu de tuiles complètes est fabriqué, l'extrait en est tiré, puis la
page tourne dans node sur le dossier « site », avec un hébergement qui ne sait que donner des fichiers entiers."""
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import zipfile

import numpy as np
import pytest

COSMOS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPTES = [1, 4, 5, 12, 13, 48, 49, 192, 193, 700]              # autour de chaque palier
PRIVE = ['Porteuse Secrète', 'NICHE-INTERNE', 'IDEE-DE-LIEN', 'contact@labo.example.org']
# La page dans node, servie depuis un dossier : fichiers entiers seulement. page_factice ne donne pas de quoi décompresser
# à la page : on l'ajoute au moment où elle crée son contexte.
JS = r'''const vm = require('vm'), fs = require('fs'), path = require('path'), creer = vm.createContext;
vm.createContext = (w) => creer(Object.assign(w, { DecompressionStream, Blob, Response }));
const P = require(%s), D = %s, E = JSON.parse(process.argv[1]), vus = [];
let panne = '';
const servir = (u, o) => { vus.push([u, o.method || 'GET', !!(o.headers && o.headers.Range)]); if (panne && u.includes(panne)) { panne = ''; return { statut: 500, corps: '' }; }
  const f = path.join(E.site, u); return fs.existsSync(f) ? fs.readFileSync(f) : undefined; };
const nue = async (cle) => { const w = P.charger(D, ['espace.js'], { fetch: async (u, o) => { const c = servir(u, o || {}), ok = c instanceof Buffer; return { ok, status: ok ? 200 : 500, arrayBuffer: async () => c.buffer.slice(c.byteOffset, c.byteOffset + c.length) }; }, console: { warn: () => {} } });
  w.Cosmos.rendu = { K: 32, creerCouche() {}, cellules() {}, ecrire() {} }; w.lire('couches.js'); const a = 'tuiles/' + cle + '/', infos = JSON.parse(fs.readFileSync(path.join(E.site, a, 'cellules.json')));
  return { C: w.Cosmos, k: new w.Cosmos.Couche(cle, infos, await w.Cosmos.lireBase(infos, a), 1e6, a) }; };
(async () => { %s })().then((r) => process.stdout.write(JSON.stringify(r), () => process.exit(0)), (e) => { console.error(e); process.exit(1); });'''


def fabriquer(V, dossier):
    """Tuiles complètes d'essai : 40 cellules d'une couche « oa » (comptes de part et d'autre des paliers), une de « sujets »."""
    rng = np.random.default_rng(4)
    carte = {'titre': 'ESSAI', 'sous_titre': '', 'centre': 'Origine', 'aplatissement': 0.36, 'echelle': [0.004] * 48, 'couches': [],
             'constellations': [{'cle': c, 'nom': c, 'couleur': '#338ced'} for c in ['energie', 'finance', 'formel', 'ia', 'matiere', 'terre', 'vivant', 'humain']]}
    for couche, comptes, champs in (('sujets', [3], ['nom', 'sous', 'resume', 'methode', 'lien', 'porteur', 'date', 'niche', 'sources', 'id']), ('oa', COMPTES * 4, ['titre', 'theme', 'citations'])):
        os.makedirs(os.path.join(dossier, couche))
        nums = np.sort(rng.choice(6 * 32 * 32 * 16, len(comptes), replace=False))
        points, base, textes, idx, cellules, pos, ident = [], [], [], [], [], 0, 0
        for num, n in zip(nums.tolist(), comptes):
            e = rng.integers(0, 256, (n, 48), dtype=np.uint8)
            e[:, 8:12] = (np.arange(n) + ident).astype('<u4').view(np.uint8).reshape(n, 4)
            e[:, 12] = 3                                          # constellation 3, identifiant de moins de 32 bits
            t = [('Titre é%d\t0\t%d' % (ident + r, r) if couche == 'oa' else '\t'.join(['Nom %d' % r, 'S', 'écrire à ' + PRIVE[3], 'M', PRIVE[2], PRIVE[0], '2026', PRIVE[1], 'https://ok.org/a', 'c1-%d' % r])).encode() for r in range(n)]
            points.append(e); base.append(e[:16]); textes += t
            idx += [0] + np.cumsum([len(x) for x in t]).tolist()
            cellules.append([num, n, pos]); pos += sum(map(len, t)); ident += n
        for nom, o in {'points': np.concatenate(points).tobytes(), 'base': np.concatenate(base).tobytes(), 'textes': b''.join(textes), 'textes_idx': np.array(idx, '<u4').tobytes()}.items():
            with open(os.path.join(dossier, couche, nom + '.bin'), 'wb') as f:
                f.write(o)
        infos = {'nom': couche, 'champs': champs, 'types': ['article'], 'themes': [''], 'n': sum(comptes), 'base': 16, 'n_face': 32, 'n_couches': 16, 'octets': 48, 'code': 32,
                 'par_constellation': [0, 0, 0, sum(comptes), 0, 0, 0, 0], 'cellules': cellules}
        V.ecrire_json(os.path.join(dossier, couche, 'cellules.json'), infos)
        carte['couches'].append({'cle': couche, 'nom': couche, 'n': infos['n'], 'par_constellation': infos['par_constellation'], 'code': 32})
    V.ecrire_json(os.path.join(dossier, 'carte.json'), carte)
    V.ecrire_json(os.path.join(dossier, 'etiquettes.json'), [])


@pytest.fixture
def V(chantier, tmp_path, monkeypatch):
    """vitrine.py, réglé sur un jeu d'essai, l'extrait déjà construit."""
    V = chantier.importer('vitrine')
    monkeypatch.setattr(V, 'COMPLETES', str(tmp_path / 'completes'))
    monkeypatch.setattr(V, 'LEGERES', str(tmp_path / 'legeres'))
    fabriquer(V, V.COMPLETES)
    V.construire()
    return V


@pytest.fixture
def page(node):
    def lancer(corps, site, **donnees):
        source = JS % (json.dumps(os.path.join(COSMOS, 'tests', 'page_factice.js')), json.dumps(COSMOS), corps)
        return json.loads(node(source, json.dumps(dict(donnees, site=str(site)))))
    return lancer


def tout_ouvrir(dossier):
    """Tout ce que contient un dossier, décompressé, en un seul texte."""
    morceaux = []
    for r, _, fs in os.walk(dossier):
        for f in fs:
            with open(os.path.join(r, f), 'rb') as g:
                o = g.read()
            morceaux.append(gzip.decompress(o) if o[:2] == b'\x1f\x8b' else o)
    return b'\n'.join(morceaux)


def test_extrait_fidele_et_compte(V):
    V.verifier(10 ** 6)                                         # tous les fichiers, contre les tuiles complètes
    l = V.lire_json(V.LEGERES, 'oa', 'cellules.json')
    assert l['legere']['points'] == [4 * sum(min(c, n) for c in COMPTES) for n in (4, 12, 48, 192)]
    assert sum(n for _, n in l['cellules']) == l['n'] == 4 * sum(COMPTES)          # le poids : le vrai nombre de points
    assert V.lire_json(V.LEGERES, 'carte.json')['extrait'] == {'points': l['legere']['points'][-1] + 3, 'sur': l['n'] + 3, 'paliers': 4}


def test_rien_de_prive(V):
    tout = tout_ouvrir(V.LEGERES)
    assert [p for p in PRIVE if p.encode() in tout] == [] and '[adresse retirée]'.encode() in tout
    assert all(p.encode() in tout_ouvrir(V.COMPLETES) for p in PRIVE)              # le témoin : ils étaient bien dans la source


def test_reprise(V):
    f = os.path.join(V.LEGERES, 'oa', V.fichiers(V.LEGERES, 'oa', 4)[1][-1])
    with open(f, 'rb') as g:
        avant = g.read()
    os.utime(f, (1, 1))
    V.construire()
    assert os.path.getmtime(f) == 1                             # déjà fait, source inchangée : pas réécrit
    p = os.path.join(V.COMPLETES, 'oa', 'points.bin')
    os.utime(p, (5, 5))
    V.construire()
    assert os.path.getmtime(f) > 1                              # source refaite depuis : tout est réécrit, à l'identique
    with open(f, 'rb') as g:
        assert g.read() == avant


@pytest.mark.parametrize('genre', ['p', 't'])
def test_un_fichier_faux_est_vu(V, genre):
    f = os.path.join(V.LEGERES, 'oa', next(x for x in V.fichiers(V.LEGERES, 'oa', 4)[1] if x[0] == genre))
    with open(f, 'rb') as g:
        o = bytearray(gzip.decompress(g.read()))
    o[-1] ^= 1
    with open(f, 'wb') as g:
        g.write(gzip.compress(bytes(o)))
    with pytest.raises(AssertionError, match='différents'):
        V.verifier(10 ** 6)


def test_ne_s_ecrit_pas_dans_les_tuiles_completes(V, monkeypatch):
    monkeypatch.setattr(V, 'LEGERES', V.COMPLETES)
    with pytest.raises(AssertionError):
        V.construire()


def test_site(V, tmp_path, monkeypatch):
    monkeypatch.setattr(V, 'ICI', COSMOS)
    V.site(str(tmp_path / 'site'), 2)
    l = V.lire_json(str(tmp_path), 'site', 'tuiles', 'oa', 'cellules.json')['legere']
    assert l['niveaux'] == [4, 12] and len(l['points']) == len(l['cotes']) == len(l['octets']) == 2
    noms = {f for _, _, fs in os.walk(tmp_path / 'site') for f in fs}
    assert set(V.PAGE) <= noms and not [f for f in noms if f.startswith('_') or f.endswith(('.py', '.tmp'))]
    assert not os.path.exists(tmp_path / 'site' / 'tuiles' / 'oa' / 'p2')
    V.site(str(tmp_path / 'site'), 2)                           # refaire par-dessus : permis
    autre = tmp_path / 'autre'
    autre.mkdir()
    (autre / 'a_moi.txt').write_text('x')
    with pytest.raises(SystemExit):
        V.site(str(autre), 1)
    assert os.listdir(autre) == ['a_moi.txt']


def test_meme_paquet_en_python_et_en_javascript(V, page, tmp_path, monkeypatch):
    monkeypatch.setattr(V, 'ICI', COSMOS)
    V.site(str(tmp_path / 'site'), 4)
    r = page('''const { k } = await nue('oa'), f = k.extrait.constructor.paquet, s = []; for (const cote of [4, 2]) for (let n = 0; n < 98304; n += 7) s.push(f(n, cote)); return s;''', tmp_path / 'site')
    n = np.arange(0, 98304, 7)
    assert r == V.paquet_de(n, 4).tolist() + V.paquet_de(n, 2).tolist()


def test_couche_lue_sur_un_hebergement_statique(V, page, tmp_path, monkeypatch):
    """Tous les points et tous les textes de l'extrait, relus par couches.js, sont ceux des tuiles complètes ; un fichier
    qui n'arrive pas laisse l'affichage intact et est redemandé."""
    monkeypatch.setattr(V, 'ICI', COSMOS)
    V.site(str(tmp_path / 'site'), 4)
    r = page('''const { k, C } = await nue('oa'), ids = [], titres = [];
        const lointain = (await k.pointLointain(k.dispo.indexOf(192), 191)).id;
        panne = 'oa/p1/'; const etapes = [], vise = async () => { k.viser({ cam: C.camera({ az: 0, el: 0, dist: 9, cible: [0, 0, 0], angle: 0.75 }, 800, 600), e: 0, k: 0.36, pxParPoint: 1e-6, part: 1, foyer: 2, tranche: 1e9 }); for (let j = 0; j < 200 && k.lectures; j++) await P.dort(2); etapes.push(k.charges); };
        for (let j = 0; j < 60 && (k.charges < k.nDispo); j++) await vise();
        for (let i = 0; i < k.nc; i++) for (let q = 0; q < k.dispo[i]; q++) { ids.push((k.point(i, q) || {}).id); titres.push((await k.texte(i, q)).titre); }
        const i = k.dispo.indexOf(192), p = k.point(i, 150); C.cellule = () => k.num[i];      // (directions d'essai tirées au hasard : on impose la cellule)
        const t = await k.retrouver(p);
        return { ids, titres, lointain, monte: etapes.every((x, j) => !j || x >= etapes[j - 1]), poids: [...k.compte].map((n, j) => [k.tex[k.num[j] * 2], k.tex[k.num[j] * 2 + 1]]), retrouve: [t.r, t.ecart], autres: vus.filter((v) => v[1] !== 'GET' || v[2]).length };''', tmp_path / 'site')
    comptes = [n for _, n in V.lire_json(V.LEGERES, 'oa', 'cellules.json')['cellules']]
    debut = np.concatenate([[0], np.cumsum(comptes)]).tolist()
    attendus = [debut[i] + q for i, n in enumerate(comptes) for q in range(min(n, 192))]
    assert r['ids'] == attendus and r['titres'] == ['Titre é%d' % x for x in attendus]
    assert r['poids'] == [[min(n, 192), n] for n in comptes]
    assert r['lointain'] == debut[comptes.index(192)] + 191
    assert r['retrouve'] == [150, 0] and r['monte'] and r['autres'] == 0           # ni plage d'octets, ni lecture groupée


def test_la_page_dit_qu_elle_montre_un_extrait(V, page, tmp_path, monkeypatch):
    monkeypatch.setattr(V, 'ICI', COSMOS)
    V.site(str(tmp_path / 'site'), 2)
    r = page('''const p = await P.ouvrir(D, { adresse: '#fige=1&centre=texte:essai&sel=oa.' + E.num + '.500', reponse: servir }); await p.images(3); await P.dort(20);
        return { etat: p.corps.dataset.etat, erreurs: p.erreurs, titre: p.el('#extrait-titre').textContent, detail: p.el('#extrait-detail').textContent, cache: p.el('#extrait').hidden,
          sel: p.w.cosmos.choix.sel, message: p.el('#centre-message').textContent, moteur: vus.filter((v) => v[0] === 'moteur').length };''', tmp_path / 'site',
             num=next(c for c, n in V.lire_json(V.LEGERES, 'oa', 'cellules.json')['cellules'] if n == 700))
    montres, tous = 4 * sum(min(c, 12) for c in COMPTES) + 3, 4 * sum(COMPTES) + 3
    assert (r['etat'], r['erreurs'], r['cache'], r['sel'], r['moteur']) == ('ok', [], False, None, 0)
    chiffres = lambda t: [int(x) for x in ''.join(c if c.isdigit() else '' if c in '\u202f\xa0' else ' ' for c in t).split()]
    assert chiffres(r['titre']) == [montres, tous] and 'tuiles complètes' in r['detail']
    assert r['message']                                         # le texte libre et le point hors de l'extrait sont dits, pas ignorés
    f = page('''const p = await P.ouvrir(D, { adresse: '#fige=1&sel=sujets.' + E.num + '.0', reponse: servir }); await p.images(3); await P.dort(30); return [p.el('#fiche').textContent, p.erreurs];''', tmp_path / 'site',
             num=V.lire_json(V.LEGERES, 'sujets', 'cellules.json')['cellules'][0][0])
    assert f[1] == [] and 'Date2026' in f[0] and 'Porteur' not in f[0]             # le porteur n'est pas donné : l'année ne prend pas sa place


def test_choix_des_tuiles(chantier, monkeypatch, tmp_path):
    S = chantier.importer('serveur')
    monkeypatch.delenv('COSMOS_TUILES', raising=False)
    monkeypatch.setattr(S, 'DONNEES', str(tmp_path))
    nom = lambda **k: os.path.basename(S.choisir_tuiles(**k))
    assert nom() == 'tuiles'                                    # rien : le message dira où les mettre
    for d in ('tuiles_legeres', 'tuiles'):
        (tmp_path / d).mkdir()
        (tmp_path / d / 'carte.json').write_text('{}')
        assert nom() == d                                       # l'édition légère seule, puis les complètes dès qu'elles sont là
    assert nom(legere=True) == 'tuiles_legeres'
    monkeypatch.setenv('COSMOS_TUILES', str(tmp_path / 'x'))
    assert nom(legere=True) == 'x'


def test_archive_puis_installation(V, tmp_path, monkeypatch, capsys):
    zip1, zip2 = str(tmp_path / 'a.zip'), str(tmp_path / 'b.zip')
    V.archive(zip1, 0)
    V.archive(zip2, 1)
    assert V.empreinte(zip1) == V.empreinte(zip2) in capsys.readouterr().out   # un palier par défaut ; mêmes données, même empreinte
    monkeypatch.setattr(V, 'LEGERES', str(tmp_path / 'recu'))
    with pytest.raises(SystemExit):
        V.installer(zip1, '0' * 64)
    assert not os.path.exists(V.LEGERES)
    V.installer(zip1, V.empreinte(zip1).upper())
    carte = V.lire_json(V.LEGERES, 'carte.json')
    assert carte['extrait'] == {'points': 4 * sum(min(c, 4) for c in COMPTES) + 3, 'sur': 4 * sum(COMPTES) + 3, 'paliers': 1}
    for c in carte['couches']:                                  # tout ce que la page demandera est là
        assert all(os.path.exists(os.path.join(V.LEGERES, c['cle'], f)) for f in V.fichiers(V.LEGERES, c['cle'], 9)[1])


@pytest.mark.parametrize('nom', ['../ailleurs.json', 'tuiles_legeres/../../ailleurs.json', 'tuiles_legeres/oa/x.exe', '/tuiles_legeres/oa/base.bin', 'tuiles_legeres/oa/p1/0001.bin/../../../../a.json'])
def test_archive_piegee_refusee(V, tmp_path, monkeypatch, nom):
    piege = str(tmp_path / 'piege.zip')
    with zipfile.ZipFile(piege, 'w') as z:
        z.writestr('tuiles_legeres/carte.json', '{}')
        z.writestr(nom, 'x')
    monkeypatch.setattr(V, 'LEGERES', str(tmp_path / 'dessous' / 'recu'))
    with pytest.raises(SystemExit):
        V.installer(piege)
    assert not os.path.exists(tmp_path / 'dessous') and not os.path.exists(tmp_path / 'ailleurs.json')


@pytest.mark.parametrize('noms, zeros', [(['oa/base.bin'], 5), (['oa/p1/%04d.bin' % i for i in range(5)], 4)], ids=['un gros fichier', 'beaucoup de fichiers'])
def test_une_archive_qui_gonfle_est_refusee_sans_etre_lue(V, tmp_path, monkeypatch, noms, zeros):
    """700 Ko dépliés en 700 Mo : la mémoire et le disque se remplissaient, sans un mot (relecture du premier démarrage)."""
    assert V.FICHIER_MAX <= 256 << 20 and V.ARCHIVE_MAX <= 1 << 30
    monkeypatch.setattr(V, 'FICHIER_MAX', 4 << 20)
    monkeypatch.setattr(V, 'ARCHIVE_MAX', 16 << 20)
    bombe = str(tmp_path / 'bombe.zip')
    with zipfile.ZipFile(bombe, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        z.writestr('tuiles_legeres/carte.json', '{}')
        for n in noms:
            z.writestr('tuiles_legeres/' + n, bytes(zeros << 20))
    monkeypatch.setattr(V, 'LEGERES', str(tmp_path / 'recu'))
    monkeypatch.setattr(zipfile.ZipFile, 'testzip', lambda self: pytest.fail('dépliée avant d\'être jugée'))
    with pytest.raises(SystemExit, match='se déplierait en'):
        V.installer(bombe)
    assert not os.path.exists(V.LEGERES)


@pytest.mark.parametrize('nom', ['nul.json', 'CON.json', 'aux/base.bin', 'com1/cellules.json'])
def test_une_archive_au_nom_reserve_est_refusee(V, tmp_path, monkeypatch, nom):
    piege = str(tmp_path / 'piege.zip')
    with zipfile.ZipFile(piege, 'w') as z:
        z.writestr('tuiles_legeres/carte.json', '{}')
        z.writestr('tuiles_legeres/' + nom, 'x')
    monkeypatch.setattr(V, 'LEGERES', str(tmp_path / 'recu'))
    with pytest.raises(SystemExit, match='pas une édition légère'):
        V.installer(piege)
    assert not os.path.exists(V.LEGERES)


@pytest.mark.filterwarnings('ignore:Duplicate name')
@pytest.mark.parametrize('nom', ['oa/base.bin', 'OA/base.bin'])
def test_une_archive_au_nom_en_double_est_refusee(V, tmp_path, monkeypatch, nom):
    piege = str(tmp_path / 'piege.zip')
    with zipfile.ZipFile(piege, 'w') as z:
        for n in ('carte.json', 'oa/base.bin', nom):
            z.writestr('tuiles_legeres/' + n, '{}')
    monkeypatch.setattr(V, 'LEGERES', str(tmp_path / 'recu'))
    with pytest.raises(SystemExit, match='deux fois le même nom'):
        V.installer(piege)
    assert not os.path.exists(V.LEGERES)


# ---------------------------------------------------------------- problématiques du wiki
def ctrl(ident, verdict='rien trouvé', **plus):
    return dict({'id': ident, 'agent': 'agent-' + ident, 'date': '2026-12-22', 'verdict': verdict, 'sur_la_question': True, 'reste_neuf': 'tout', 'plus_proche': None, 'references': [],
                 'manquees': [2, 24], 'sans_poids': None, 'web_propre': True, 'fichier': 'suivi/p/%s.md' % ident, 'rejeux': []}, **plus)


def prob(ident, etat, a='alpha', b='beta', **plus):
    """Une page comme dans l'index du wiki (version 2), avec les deux contrôles c1 et c2, dont l'un refait par un compte de confiance, la relecture et le démenti cherché en vain qui l'ont fait admettre."""
    return dict({'id': ident, 'titre': 'Titre ' + ident, 'etat': etat, 'avancement': None, 'fichier': 'problematiques/%s.md' % ident, 'question': 'Question de %s ?' % ident,
                 'cible_A': {'nom': a, 'cle': None}, 'source_B': {'nom': b, 'cle': 'K9'}, 'intermediaires': [{'nom': 'gamma', 'cle': 'K3'}], 'publications_communes': 0,
                 'attendues_au_hasard': 0.02, 'controles': [ctrl('c1'), ctrl('c2')], 'admise_par': ['c1', 'c2'], 'refaite_par': 'c2', 'suspendu_par': [],
                 'relecture': {'id': 'rejeu-r', 'agent': 'agent-relecteur', 'date': '2026-12-24', 'fichier': 'suivi/p/rejeu-r.md'}, 'tentatives': [],
                 'dementi': {'id': 'rejeu-d', 'agent': 'agent-quatre', 'date': '2026-12-25', 'fichier': 'suivi/p/rejeu-d.md'},
                 'constat': 'Constat du wiki sur %s.' % ident}, **plus)


def faire_wiki(V, dossier, liste, atelier=None, **entete):
    V.ecrire_json(os.path.join(dossier, 'index.json'), {'format': 'cosmos-wiki', 'version': 2, 'problematiques': liste, 'atelier': atelier or {'a_verifier': 0, 'pistes': 67, 'deja_faits': 32}, **entete})


def faire_mesures(V, tmp_path, monkeypatch, noms, posts, orienter=lambda direction, ligne: None):
    """Ce que « lieux » lit (liens réels, codes du moteur), en petit : 400 publications au hasard ; rend les tableaux écrits."""
    pa = pytest.importorskip('pyarrow', reason='placer les sujets demande pyarrow (pip install pyarrow)')
    pq = pytest.importorskip('pyarrow.parquet')
    N, rng = 400, np.random.default_rng(2)
    liens, moteur = tmp_path / 'cache' / 'liens_reels', tmp_path / 'cache' / 'moteur' / 'oa'
    liens.mkdir(parents=True)
    moteur.mkdir(parents=True)
    pq.write_table(pa.table({'nom': noms}), str(liens / 'noeuds.parquet'))
    rang, ligne = rng.permutation(N).astype(np.uint32), (rng.permutation(N) + 1).astype(np.uint32)
    direction, d = rng.integers(-32767, 32767, (N, 3)).astype(np.int16), rng.integers(0, 65535, N).astype(np.uint16)
    code = rng.integers(-127, 127, (N, 48)).astype(np.int8)
    orienter(direction, ligne[rang].astype(int) - 1)
    ligne[rang[100]] = 0                                        # une publication absente du moteur
    for dos, tab in ((liens, {'places_gidx': rang, 'post': np.concatenate(posts).astype(np.uint32), 'post_ptr': np.cumsum([0] + [len(p) for p in posts])}),
                     (moteur, {'dir': direction, 'd': d, 'code': code, 'gardes_rang': ligne})):
        for n, x in tab.items():
            np.save(str(dos / (n + '.npy')), x)
    monkeypatch.setattr(V, 'CACHE', str(tmp_path / 'cache'))
    monkeypatch.setattr(V, 'WIKI', str(tmp_path / 'wiki'))
    monkeypatch.setattr(V, 'LIEUX', str(tmp_path / 'lieux.json'))
    return N, rang, ligne, direction, d, code


def test_lieux(V, tmp_path, monkeypatch):
    """Chaque sujet est au milieu de ses publications ; un homonyme prend le plus fourni ; seul ce qui manque est calculé."""
    posts = [np.arange(5), np.arange(100, 130), np.array([7, 9]), np.arange(200, 260), np.arange(0)]
    N, rang, ligne, direction, d, code = faire_mesures(V, tmp_path, monkeypatch, ['beta', 'alpha', 'gamma', 'beta', 'vide'], posts)
    faire_wiki(V, V.WIKI, [prob('p1', 'admise'), prob('p2', 'admise', a='vide', b='inconnu')])
    V.lieux()
    j = V.lire_json(V.LIEUX)
    assert j['points'] == N and sorted(j['lieux']) == ['alpha', 'beta', 'gamma'] and [j['lieux'][n]['n'] for n in ('alpha', 'beta', 'gamma')] == [30, 60, 2]
    for nom, places in (('alpha', posts[1][1:]), ('beta', posts[3]), ('gamma', posts[2])):
        l, v = ligne[rang[places]].astype(int) - 1, j['lieux'][nom]
        m = (direction[l] / 32767).mean(0)
        assert np.allclose(v['dir'], m / np.linalg.norm(m), atol=2e-3) and abs(v['d'] - d[l].mean() / 65535) < 1e-3
        assert abs(v['serre'] - np.linalg.norm(m)) < 0.01 and np.allclose(v['code'], code[l][:, :32].mean(0), atol=0.06)
    j['lieux']['alpha']['d'] = 0.123                            # marque : ce qui est déjà là n'est pas recalculé
    V.ecrire_json(V.LIEUX, j)
    faire_wiki(V, V.WIKI, [prob('p1', 'admise', b='gamma')])
    V.lieux()
    assert V.lire_json(V.LIEUX)['lieux'].keys() == {'alpha', 'gamma'} and V.lire_json(V.LIEUX)['lieux']['alpha']['d'] == 0.123
    V.lieux(tout=True)
    assert V.lire_json(V.LIEUX)['lieux']['alpha']['d'] != 0.123
    grand = {'nom': 'Énergie', 'niveau': 0, 'dir': [1, 0, 0], 'd': 0.2, 'n': 7, 'cat': 0, 'code': [1.5] * 32}
    V.ecrire_json(os.path.join(V.COMPLETES, 'etiquettes.json'), [grand, dict(grand, nom='Petit', niveau=1)])
    faire_wiki(V, V.WIKI, [])                                   # aucun sujet vérifié : un fichier sans lieux, mais avec les grands domaines
    for _ in range(2):
        V.lieux()
        j = V.lire_json(V.LIEUX)
        assert j['lieux'] == {} and j['introuvables'] == [] and j['domaines'] == {'Énergie': {k: grand[k] for k in ('dir', 'd', 'n', 'cat', 'code')}} and V.retard() == []
        os.remove(os.path.join(V.COMPLETES, 'etiquettes.json')) if _ == 0 else None   # sans les tuiles, ceux d'avant sont gardés


def test_lieux_noms_libres_et_retard(V, tmp_path, monkeypatch, capsys):
    """Un nom qui n'est pas un mot de la carte prend la place de la plus longue suite de mots connue qu'il contient, la plus publiée
    s'il y en a plusieurs, et c'est écrit ; un mot seul ou trop rare ne sert pas de repère ; le retard sur le wiki se voit."""
    noms = ['flux', 'flux lents', 'lent dehors', 'vers midi', 'alpha', 'of flux']
    posts = [np.arange(60), np.arange(100, 140), np.arange(200, 235), np.arange(300, 329), np.arange(5), np.arange(90)]
    def orienter(direction, l):
        direction[l[posts[1]]] = [32767, 0, 0]                  # « flux lents » : tout au même endroit
    N, rang, ligne, direction, d, code = faire_mesures(V, tmp_path, monkeypatch, noms, posts, orienter)
    faire_wiki(V, V.WIKI, [prob('p1', 'admise', a='Le flux lent dehors vers midi', b='of flux de nuit', intermediaires=[{'nom': 'alpha'}, {'nom': 'encore vers midi'}])])
    assert V.retard() == sorted(['Le flux lent dehors vers midi', 'of flux de nuit', 'alpha', 'encore vers midi'])
    V.lieux()
    j = V.lire_json(V.LIEUX)
    assert j['lieux']['Le flux lent dehors vers midi']['comme'] == 'flux lents' and j['lieux']['Le flux lent dehors vers midi']['dir'] == [1, 0, 0]
    assert 'comme' not in j['lieux']['alpha'] and sorted(j['lieux']) == ['Le flux lent dehors vers midi', 'alpha']
    assert j['introuvables'] == ['encore vers midi', 'of flux de nuit'] and '1 par un mot contenu' in capsys.readouterr().out
    assert V.retard() == []                                     # cherché sans succès n'est pas du retard
    faire_wiki(V, V.WIKI, [prob('p1', 'admise', a='tout neuf', b='alpha', intermediaires=[])])
    assert V.retard() == ['tout neuf']


def test_lieux_du_depot_suivent_le_wiki():
    """cosmos/lieux.json doit connaître tous les sujets de wiki/index.json : sinon leurs questions s'affichent sans trait."""
    if not os.path.exists(os.path.join(os.path.dirname(COSMOS), 'wiki', 'index.json')):
        pytest.skip('pas de wiki à côté de cosmos/')
    r = subprocess.run([sys.executable, '-B', os.path.join(COSMOS, 'vitrine.py'), 'lieux', '--retard'], capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    assert r.returncode == 0, r.stderr


@pytest.fixture
def lire_wiki(V, page, tmp_path, monkeypatch):
    """Ouvre la page sur un petit wiki. page_factice ne charge pas problematiques.js : une copie de la page le met à la suite de calque.js."""
    def lancer(corps, liste, adresse='#fige=1', points=None, pages=None, vide=None, sans3d=False, atelier=None, entete=None, **donnees):
        P, site = tmp_path / 'page', tmp_path / 'site'
        monkeypatch.setattr(V, 'ICI', COSMOS)
        monkeypatch.setattr(V, 'WIKI', str(tmp_path / 'wiki'))
        monkeypatch.setattr(V, 'LIEUX', str(tmp_path / 'lieux.json'))
        faire_wiki(V, V.WIKI, liste, atelier, **{'regle': 'Règle du wiki.', **(entete or {})})
        for f, texte in (pages or {}).items():
            V.ecrire(os.path.join(V.WIKI, *f.split('/')), texte.encode('utf-8'))
        code = [1.0] * 32
        V.ecrire_json(V.LIEUX, {'format': 'cosmos-lieux', 'version': 1, 'points': 4 * sum(COMPTES) if points is None else points, 'lieux': {
            'alpha': {'dir': [1, 0, 0], 'd': 0.3, 'n': 1234, 'serre': 0.9, 'code': code}, 'beta': {'dir': [0, 0.3, 0.95], 'd': 0.8, 'n': 55, 'serre': 0.3, 'code': code},
            'gamma': {'dir': [0.7, 0, 0.7], 'd': 0.5, 'n': 9, 'serre': 0.9, 'code': code}, 'nom libre': {'dir': [0, 0.3, 0.95], 'd': 0.8, 'n': 77, 'serre': 0.8, 'code': code, 'comme': 'mot connu'}},
            'introuvables': ['perdu'], 'domaines': {'Énergie': {'dir': [0.6, 0.8, 0], 'd': 0.4, 'n': 5, 'cat': 0, 'code': code}, 'Médecine': {'dir': [-0.6, 0.3, 0.7], 'd': 0.8, 'n': 9, 'cat': 6, 'code': code}}})
        V.site(str(site), 1)
        P.mkdir(exist_ok=True)
        for f in V.PAGE:
            shutil.copyfile(os.path.join(COSMOS, f), str(P / f))
        with open(P / 'calque.js', 'a', encoding='utf-8') as f, open(os.path.join(COSMOS, 'problematiques.js'), encoding='utf-8') as g:
            f.write('\n' + g.read() + ('\nwindow.Cosmos.rendu = { init: () => false, K: 32 };\n' if sans3d else ''))
        if vide:                                                # machine sans les publications : la carte que donne serveur.py
            shutil.rmtree(site / 'tuiles')
            V.ecrire_json(str(site / 'tuiles' / 'carte.json'), vide)
        debut = """const p = await P.ouvrir(E.page, { adresse: E.adresse, reponse: servir }), c = p.w.cosmos, pb = c.problematiques; await P.dort(30); await p.images(3);
            const txt = (s) => p.el(s).textContent, titres = () => p.el('#problemes-liste').querySelectorAll('button').map((b) => b.textContent), rangs = () => p.el('#problemes-liste').querySelectorAll('li').filter((l) => l.className === 'rang').map((l) => l.textContent), ecrits = () => p.el('#calque').getContext().ecrits.map((e) => e[0]);
            const filtre = (n) => p.el('#problemes-filtres').querySelectorAll('button').find((b) => b.textContent.startsWith(n));
            const visible = () => { const r = new Set(); for (let y = 0; y < 900; y += 9) for (let x = 0; x < 1600; x += 9) { const q = pb.sous(x, y, 7); if (q) r.add(q.id); } return [...r].sort(); };
            """
        return page(debut + corps, site, page=str(P), adresse=adresse, **donnees)
    return lancer


def test_problematiques_liste_et_filtres(lire_wiki):
    liste = [prob('p1', 'admise'), prob('p2', 'tentée'), prob('p3', 'admise'), prob('p4', 'tentée', avancement='ne tient pas, fond pas relu'), prob('p5', 'tentée', avancement='tient, fond pas relu'),
             prob('p6', 'tentée', avancement='réponse proposée, rien de rejoué'), prob('p7', 'tentée', avancement='réponse proposée, programme rejoué une fois')]
    r = lire_wiki("""const r = { erreurs: p.erreurs, etat: p.corps.dataset.etat, nombres: p.el('#problemes-filtres').querySelectorAll('button').map((b) => b.textContent), toutes: titres(), vus: visible(), rangs: rangs(),
          ronds: p.el('#problemes-filtres').querySelectorAll('button').map((b) => b.querySelectorAll('span').map((e) => e.className)[0]), nombre: txt('#problemes-nombre'), note: txt('#problemes-note') };
        for (const n of ['À résoudre', 'Déjà essayés']) { filtre(n).click(); p.w.cosmos.marquerSale(); await p.images(2); r[n] = [titres(), visible()]; } return r;""", liste)
    assert (r['erreurs'], r['etat']) == ([], 'ok')
    assert r['nombres'] == ['Tous 7', 'À résoudre 2', 'Déjà essayés 5'] and r['nombre'] == '7'
    assert r['ronds'] == ['nb', 'etat ouverte', 'etat tentee']                    # les filtres servent de légende aux ronds de la liste
    assert r['rangs'] == ['À résoudre · 2', 'Déjà essayés, pas tranchés · 1', 'Réponse proposée, rien de rejoué · 1', 'Réponse proposée, programme rejoué une fois · 1', 'Tient, fond pas relu · 1', 'Ne tient pas, fond pas relu · 1']
    assert r['toutes'] == ['Titre p1', 'Titre p3', 'Titre p2', 'Titre p6', 'Titre p7', 'Titre p5', 'Titre p4']
    assert r['À résoudre'][0] == ['Titre p1', 'Titre p3'] and r['Déjà essayés'][0] == ['Titre p2', 'Titre p6', 'Titre p7', 'Titre p5', 'Titre p4']
    assert r['vus'] and len(r['Déjà essayés'][1]) == 1 and set(r['Déjà essayés'][1]) <= {'p2', 'p4', 'p5', 'p6', 'p7'}   # traits superposés (mêmes bouts) : l'un d'eux répond
    assert '67 pistes attendent d\'être vérifiées, 32 sont écartées' in r['note'] and 'Aucun sujet' not in r['note']


def test_une_seule_question_allumee(lire_wiki):
    """Après un clic la liste défile : la ligne qui arrive sous la souris immobile ne s'allume pas. Et pendant qu'on lit une question, survoler une autre ne montre pas ses noms."""
    r = lire_wiki("""const lignes = () => p.el('#problemes-liste').querySelectorAll('button'), noms = async () => { const e = p.el('#calque').getContext().ecrits; e.length = 0; c.marquerSale(); await p.images(2); return ['alpha', 'beta', 'nom libre'].filter((n) => e.some((x) => x[0] === n)); };
        const r = { rien: await noms() }; lignes()[1].onmousemove({ movementX: 0, movementY: 0 }); r.immobile = await noms();
        lignes()[1].onmousemove({ movementX: 0, movementY: 2 }); r.survol = await noms(); lignes()[0].click(); r.clic = await noms(); r.traits = [];
        const encres = async () => { const x = p.el('#calque').getContext(), l = []; x.stroke = () => l.push([x.strokeStyle, x.lineWidth]); await noms(); return l.filter((e) => e[0].startsWith('rgba(2') && !e[0].endsWith(',0.4)')).slice(0, 2); };
        r.traits.push(await encres()); lignes()[1].onmousemove({ movementX: 3, movementY: 0 }); r.deux = await noms(); r.traits.push(await encres());
        lignes()[1].onmouseleave(); r.traits.push(await encres()); r.erreurs = p.erreurs; return r;""", [prob('p1', 'admise'), prob('p2', 'admise', a='gamma', b='nom libre', intermediaires=[])])
    assert (r['erreurs'], r['rien'], r['immobile'], r['survol']) == ([], [], [], ['nom libre'])
    assert r['clic'] == r['deux'] == ['alpha', 'beta']                          # jamais les noms de deux questions
    forces = [[float(e[0].split(',')[3].rstrip(')')) for e in l] for l in r['traits']]
    assert forces == [[0.95, 0.09], [0.95, 0.75], [0.95, 0.09]] and all(l[0][1] == 2 and l[1][1] == 1 for l in r['traits'])


def test_noms_lisibles_sur_un_telephone(page, tmp_path):
    """Les noms des deux bouts restent dans l'écran, hors des panneaux et l'un à côté de l'autre, même quand les bouts se touchent ou sont au bord ; sans aucune place, pas de nom."""
    r = page("""const w = P.charger(D, ['espace.js', 'calque.js']), t = (await P.ouvrir(D, { adresse: '', reponse: () => undefined })).el('#x'), x = t.getContext('2d'); w.Cosmos.calque.init(t);
        const cam_de = (l, az, dist) => w.Cosmos.camera({ az, el: 0.3, dist, cible: [0, 0, 0], angle: 0.75 }, l, 844), sorties = [];
        for (const [zones, bouts, l, az] of [...E.cas, ...Array.from({ length: 40 }, (v, i) => [[], [], 390, i * 0.1])]) { const cam = az === undefined ? cam_de(l || 390, 0.4, 3) : cam_de(l, az, 2.7); x.ecrits.length = 0; w.Cosmos.calque.dessiner({ cam, dpr: 1, e: 0, k: 0.36, zones, soleil: '', rayon_soleil: 5, anneaux: E.anneaux, regions: [], niveau: 0, couleurs: [], cats: new Set(), max_regions: 9, marques: [], survol: null, selection: null,
          problemes: { liens: [], noms: bouts.map(([x, y], i) => ({ x, y, nom: E.noms[i], r: 6, fort: true })) } }); sorties.push(x.ecrits.filter((e, i) => i % 2)); }
        return sorties;""", tmp_path, anneaux=[0.25, 0.5, 0.75, 1], noms=['large-scale load forecasting of households', 'electricity privacy of smart meters'],
             cas=[[[], [[200, 300], [206, 303]]], [[], [[2, 300], [388, 300]]], [[[0, 0, 390, 280], [0, 330, 390, 514]], [[200, 300], [204, 306]]], [[[0, 0, 390, 844]], [[200, 300], [300, 400]]], [[], [], 1600]])
    bouts = [[[200, 300], [206, 303]], [[2, 300], [388, 300]], [[200, 300], [204, 306]], None]
    for zones, ronds, ecrits in zip([[], [], [[0, 0, 390, 280], [0, 330, 390, 514]], None], bouts, r):
        noms = [e for e in ecrits if '0' not in e[0] and e[0] != 'distance']
        if zones is None:
            assert ecrits == []
            continue
        assert len(noms) == (0 if zones else 2)                     # bande de 50 points de haut, prise par les cercles : aucun nom plutôt qu'un nom illisible
        cadres = [(x, y - 9, x + 6 * len(t), y + 9) for t, x, y in noms]
        assert all(a >= 4 and b >= 4 and c <= 386 and d <= 840 for a, b, c, d in cadres)
        for i, a in enumerate(cadres):
            for b in cadres[:i] + [(z[0], z[1], z[0] + z[2], z[1] + z[3]) for z in zones] + [(x - 6, y - 6, x + 6, y + 6) for x, y in ronds]:
                assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
    assert [[e[0] for e in ecrits].count('distance') for ecrits in r[5:]] == [1] * 40   # quel que soit le côté d'où l'on regarde (à un arrondi près, les deux lignes se gênaient)
    assert [e[0] for e in r[4]].count('distance') == 1 and len(r[4]) == 5      # grand écran : la place ne manque pas, et le mot n'est pas répété
    assert [e[0] for e in r[0]].count('distance') == 1 and {'0,25', '0,50'} <= {e[0] for e in r[0]}   # ce que mesurent les nombres est dit une fois, là où cela tient


def test_seuls_les_sujets_verifies_sont_montres(lire_wiki):
    """Règle de l'utilisateur (22/12/2026) : rien de ce qui n'a pas passé deux contrôles, une relecture et un démenti n'est montré, ni dans la liste, ni en trait, ni par l'adresse, même si l'index le donnait."""
    corps = """return { etat: p.corps.dataset.etat, erreurs: p.erreurs, titres: titres(), rangs: rangs(), vus: visible(), filtres: p.el('#problemes-filtres').hidden, panneau: p.el('#problemes').hidden,
        nombre: txt('#problemes-nombre'), note: txt('#problemes-note'), fiche: p.el('#fiche').hidden };"""
    autres = [prob('p%d' % i, e) for i, e in enumerate(['candidate', 'en cours ailleurs', 'déjà connue', 'un état à venir', None, 'constructor'])]
    autres += [prob('q1', 'admise', admise_par=['c1']), prob('q2', 'admise', admise_par=None), prob('q3', 'tentée', admise_par=['c1', 'perdu']), prob('q4', 'admise', controles=[]),
               prob('q5', 'admise', relecture=None), prob('q6', 'tentée', avancement='tient, fond pas relu', relecture={'id': None}), prob('qb', 'résolue'), prob('qc', 'réfutée'),      # ces deux mots n'existent plus : rien n'est dit acquis
               prob('q7', 'admise', constat=None), prob('q8', 'admise', constat=''),
               prob('q9', 'admise', dementi=None), prob('qa', 'tentée', dementi={'agent': 'x'}),
               prob('qd', 'admise', refaite_par=None), prob('qe', 'admise', refaite_par=''), prob('qf', 'tentée', refaite_par=['c2']), prob('qg', 'admise', suspendu_par=['c9'])]   # admises, mais pas refaites par un compte de confiance, suspendues, ou sans leurs deux contrôles, leur relecture, leur démenti, ou sans rien qui dise ce qui a été cherché
    for liste in ([], autres):
        r = lire_wiki(corps, liste, adresse='#fige=1&prob=p0', atelier={'a_verifier': 3, 'pistes': 1067, 'deja_faits': 32})
        assert (r['etat'], r['erreurs'], r['titres'], r['rangs'], r['vus']) == ('ok', [], [], [], []) and r['filtres'] and not r['panneau'] and r['fiche']
        assert r['nombre'] == 'aucun pour l\'instant' and r['note'].startswith('Aucun sujet vérifié pour l\'instant.')
        assert re.search(r'1.067 pistes attendent d\'être vérifiées, 3 sont en cours de vérification, 32 sont écartées', r['note']) and 'demandée par l\'adresse n\'est pas dans la liste' in r['note']
    r = lire_wiki(corps, [prob('p9', 'admise'), *autres], atelier={'a_verifier': 'x', 'pistes': None, 'deja_faits': 0})
    assert lire_wiki(corps, [], atelier={'a_verifier': 1, 'pistes': 1, 'deja_faits': 1})['note'].endswith('1 piste attend d\'être vérifiée, 1 est en cours de vérification, 1 est écartée, déjà faite ou en cours ailleurs.')
    assert r['titres'] == ['Titre p9'] and r['vus'] == ['p9'] and r['note'] == 'Règle du wiki.' and r['nombre'] == '1' and not r['filtres']


def test_ce_que_vaut_la_verification(lire_wiki):
    """La phrase est celle du wiki, telle quelle (champ « vaut ») : la page n'ajoute rien, surtout pas un compte quand rien n'est mesuré ; déplié tant qu'il n'y a aucun sujet, replié ensuite."""
    corps = "const d = p.el('#problemes-note').querySelectorAll('details'); return [p.erreurs, d.map((x) => [x.open, x.textContent])];"
    vaut = 'On n\'a pas encore mesuré <b>combien</b> d\'idées déjà faites le contrôle laisse passer.'
    for liste in ([], [prob('p1', 'admise')]):
        assert lire_wiki(corps, liste, entete={'vaut': vaut, 'reserve': None, 'mesure': 'pas encore mesuré'}) == [[], [[not liste, 'Ce que vaut cette vérification' + vaut]]]
    for absent in (None, '', 3):                                # pas de phrase du wiki : rien, plutôt qu'une phrase inventée
        assert lire_wiki(corps, [], entete={'vaut': absent, 'mesure': '2 sur 24'}) == [[], []]


def test_problematique_lue_depuis_la_carte(lire_wiki):
    """Un clic sur le lien ouvre la question ; les textes du wiki restent du texte ; l'adresse suit ; Échap referme."""
    mechant = '<img src=x onerror=alert(1)>'
    p1 = prob('p1', 'admise', titre=mechant, question=mechant + ' ?', prises=[{'agent': 'ancien', 'jusqu_au': '2000-01-01'}, {'agent': 'bidule', 'jusqu_au': '2999-12-31', 'pour': 'essai'}],
              tentatives=[{'verdict': 'ne tient pas', 'portee': 'partie', 'agent': 'x', 'date': '2026-12-22', 'rejouee': False, 'fichier': 'suivi/p1/tent-1.md'}])
    r = lire_wiki("""let ou = null; for (let y = 100; y < 700 && !ou; y += 2) for (let x = 300; x < 1200; x += 2) if (pb.sous(x, y, 3)) { ou = [x, y]; break; }
        const clic = () => { for (const n of ['pointerdown', 'pointerup']) p.el('#calque').emettre(n, { pointerId: 1, pointerType: 'mouse', clientX: ou[0], clientY: ou[1], type: n }); };
        clic(); await p.images(2); await P.dort(400);
        const r = { fiche: txt('#fiche'), cache: p.el('#fiche').hidden, noms: ecrits(), adresse: p.w.adresse };
        p.el('#fiche').querySelectorAll('button').find((b) => b.textContent === '×').click(); await P.dort(400);
        return Object.assign(r, { apres: p.el('#fiche').hidden, adresse2: p.w.adresse, erreurs: p.erreurs });""", [p1])
    assert r['erreurs'] == [] and not r['cache'] and r['apres']
    assert '<img src=x onerror=alert(1)> ?' in r['fiche'] and 'ne prouve rien' in r['fiche']
    assert 'bidule' in r['fiche'] and '31/12/2999' in r['fiche'] and 'ancien' not in r['fiche']    # une réservation passée ne compte plus
    assert 'ne tient pas (partie)' in r['fiche'] and '« beta »' in r['fiche']                      # place approximative : beta est éparpillé
    assert {'alpha', 'beta', 'gamma'} <= set(r['noms'])
    assert r['fiche'].index('Constat du wiki sur p1.') < r['fiche'].index('onerror=alert(1)> ?')         # ce qui a été vérifié avant la question : en bas, un téléphone le couperait
    assert 'prob=p1' in r['adresse'] and 'prob=' not in r['adresse2']


@pytest.mark.parametrize('sans3d', [False, True])
def test_page_sans_les_publications(lire_wiki, chantier, sans3d):
    """Un clone seul : la page le dit, montre les questions et leurs traits (même liste fermée, même sans 3D), et prend les grands domaines comme repères."""
    vide = chantier.importer('serveur').carte_vide()
    r = lire_wiki("""const r = { etat: p.corps.dataset.etat, erreurs: p.erreurs, alerte: p.el('#alerte').hidden, titres: titres(), extrait: [p.el('#extrait').hidden, txt('#extrait-titre')],
          caches: ['#centre', '#legende', '#compte'].map((s) => p.el(s).hidden), vus: visible(), noms: ecrits(), demandes: vus.map((v) => v[0]) };
        pb.fermerListe(); c.marquerSale(); await p.images(2); r.fermee = visible(); pb.choisir(pb.trouver('p1')); await p.images(2); r.fiche = txt('#fiche'); return r;""", [prob('p1', 'admise'), prob('p2', 'admise', b='nom libre')], points=99, vide=vide, sans3d=sans3d)
    assert (r['etat'], r['erreurs'], r['alerte'], r['caches']) == ('ok', [], True, [True] * 3)
    assert r['extrait'] == [False, 'Les publications ne sont pas sur cette machine'] and r['titres'] == ['Titre p1', 'Titre p2']
    assert r['vus'] and r['fermee'] == r['vus'] and 'Question de p1' in r['fiche']
    assert {'Énergie', 'Médecine'} <= set(r['noms']) and not {'alpha', 'beta', 'nom libre'} & set(r['noms'])
    assert [u for u in r['demandes'] if u.startswith('tuiles/')] == ['tuiles/carte.json']


def test_navigateur_trouve_sur_chaque_systeme(node):
    """verifier.js : la variable CHROME d'abord ; sinon les places habituelles de Windows, macOS et Linux ; Edge en dernier."""
    source = """const { trouverNavigateur: t } = require(%s), la = (...l) => (p) => l.includes(p);
        const W = { PROGRAMFILES: 'C:\\\\Program Files', 'PROGRAMFILES(X86)': 'C:\\\\Program Files (x86)' }, E = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', G = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
        const M = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', L = { PATH: '/opt/outils:/usr/local/bin' };
        process.stdout.write(JSON.stringify([t(W, 'win32', la(E, G)) === G, t(W, 'win32', la(E)) === E, t({ HOME: '/Users/a' }, 'darwin', la('/Users/a' + M)) === '/Users/a' + M, t({}, 'darwin', la(M)) === M,
          t(L, 'linux', la('/usr/local/bin/chromium')), t({}, 'linux', la('/snap/bin/chromium', '/usr/bin/microsoft-edge')), t(L, 'linux', la()), t({ CHROME: '/a/b', ...L }, 'linux', la('/a/b', '/usr/bin/chromium')), t({ CHROME: '/faux', ...L }, 'linux', la('/usr/bin/chromium'))]));"""
    assert json.loads(node(source % json.dumps(os.path.join(COSMOS, 'verifier.js')), '')) == [True] * 4 + ['/usr/local/bin/chromium', '/snap/bin/chromium', '', '/a/b', '']


def test_vues_sautees_sans_les_publications(node):
    """verifier.js sans nom de vue, sur un clone seul : ce qui demande les publications ou un sujet est sauté et dit pourquoi ; avec tout, rien n'est sauté."""
    r = json.loads(node('''const { VUES, empechement: e } = require(%s), l = (a, b) => Object.fromEntries(Object.entries(VUES).map(([n, v]) => [n, e(v, a, b)]).filter((x) => x[1]));
        process.stdout.write(JSON.stringify([l('', ''), l('', 'prob-x'), l('oa.1.0', ''), l('oa.1.0', 'prob-x'), Object.keys(VUES), e({ reglages: 'centre=nom:x' }, '', '')]));''' % json.dumps(os.path.join(COSMOS, 'verifier.js')), ''))
    rien, sans_publications, sans_sujet, tout, noms, sur_mesure = r
    demandent = {n for n in noms if n.startswith('centre_')} | {'banc_centre', 'fiche', 'probleme_centre'}
    assert set(sans_publications) == demandent and all('demande les publications' in v for v in sans_publications.values()) and 'demande les publications' in sur_mesure
    assert set(sans_sujet) == {n for n in noms if n.startswith('probleme')} and set(sans_sujet.values()) == {'aucun sujet vérifié dans le wiki'}
    assert set(rien) == demandent | set(sans_sujet) and tout == {} and {'ensemble', 'telephone', 'liste_telephone'} <= set(noms) - set(rien)


def test_mots_du_curseur(lire_wiki):
    """« distances mesurées » n'est écrit qu'une fois : le bouton pour y revenir n'apparaît que si on les a déformées."""
    r = lire_wiki("""const l = () => [txt('#lecture'), p.el('#zero').style.visibility], r = [l()]; p.el('#expansion').value = -60; p.el('#expansion').emettre('input', {}); r.push(l()); p.el('#zero').click(); r.push(l()); return r;""", [])
    assert r[0] == r[2] == ['telles que mesurées', 'hidden'] and r[1][0].startswith('le lointain à ') and r[1][1] == ''


def test_serveur_sans_les_publications(tmp_path):
    """La commande d'un clone seul : le serveur part, dit ce qui manque et donne une carte sans couche ; un dossier imposé qui n'existe pas reste une erreur."""
    for f in ('serveur.py', 'reglages.json', 'index.html'):
        (tmp_path / 'cosmos').mkdir(exist_ok=True)
        shutil.copyfile(os.path.join(COSMOS, f), str(tmp_path / 'cosmos' / f))
    env = {k: v for k, v in os.environ.items() if k != 'COSMOS_TUILES'}
    env['PYTHONIOENCODING'] = 'utf-8'
    ordre = [sys.executable, '-B', str(tmp_path / 'cosmos' / 'serveur.py')]
    p = subprocess.Popen(ordre, stdout=subprocess.PIPE, text=True, encoding='utf-8', env=env)
    try:
        dit = p.stdout.readline() + p.stdout.readline() + p.stdout.readline()
        port = re.search(r'localhost:(\d+)', dit).group(1)
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with direct.open('http://127.0.0.1:%s/tuiles/carte.json' % port) as r:
            carte = json.load(r)
        with pytest.raises(urllib.error.HTTPError, match='404'):
            direct.open('http://127.0.0.1:%s/tuiles/etiquettes.json' % port)
    finally:
        p.kill()
        p.communicate()
    assert 'sans les publications' in dit and 'VITRINE.md' in dit
    assert carte['vide'] is True and carte['couches'] == [] and carte['centre'] and len(carte['constellations']) == 8 and 0 < carte['aplatissement'] < 1
    r = subprocess.run(ordre, capture_output=True, text=True, encoding='utf-8', env=dict(env, COSMOS_TUILES=str(tmp_path / 'faute')), timeout=20)
    assert r.returncode == 1 and 'COSMOS_TUILES' in r.stderr


def test_les_grands_domaines_ne_sont_pas_des_sujets(lire_wiki, chantier):
    """Condition mise à leur ajout dans lieux.json : des repères écrits sur la carte vide, jamais comptés, listés ni reliés comme un sujet, et la page le dit."""
    vide = chantier.importer('serveur').carte_vide()
    corps = """return { erreurs: p.erreurs, titres: titres(), nombre: txt('#problemes-nombre'), panneau: txt('#problemes'), vus: visible(), noms: ecrits(), dit: txt('#extrait-detail'), aide: txt('#aide'), fiche: txt('#fiche') };"""
    r = lire_wiki(corps, [], vide=vide)
    assert r['erreurs'] == [] and {'Énergie', 'Médecine'} <= set(r['noms']) and 'des repères, pas des sujets' in r['dit']
    assert (r['titres'], r['vus'], r['nombre']) == ([], [], 'aucun pour l\'instant') and not any(n in r['panneau'] for n in ('Énergie', 'Médecine')) and 'trait' not in r['aide']
    r = lire_wiki(corps, [prob('p1', 'admise', a='Énergie')], vide=vide, adresse='#fige=1&prob=p1')   # un sujet qui porte le nom d'un domaine ne prend pas sa place
    assert r['erreurs'] == [] and (r['titres'], r['vus'], r['nombre']) == (['Titre p1'], [], '1') and 'ne sait pas où mettre « Énergie »' in r['fiche'] and 'trait' in r['aide']


def test_commandes_sans_les_publications(tmp_path):
    """Un clone seul : chaque commande qui a besoin des données le dit en deux lignes et n'écrit rien ; --help montre l'aide."""
    env = dict({k: v for k, v in os.environ.items() if k != 'COSMOS_TUILES'}, PYTHONIOENCODING='utf-8', COSMOS_LEGERES=str(tmp_path / 'absent'))
    def lancer(programme, *args, **plus):
        r = subprocess.run([sys.executable, '-B', os.path.join(COSMOS, programme), *args], capture_output=True, text=True, encoding='utf-8', env=dict(env, **plus), timeout=30)
        return r.returncode, r.stdout, r.stderr
    for args in (['tailles'], ['verifier'], ['site', str(tmp_path / 'site')], ['archive', str(tmp_path / 'a.zip')]):
        code, dit, erreur = lancer('vitrine.py', *args)
        assert (code, dit) == (1, '') and erreur.startswith('Les publications ne sont pas sur cette machine (') and 'VITRINE.md' in erreur and len(erreur.splitlines()) == 2, args
    assert not os.listdir(str(tmp_path))
    (tmp_path / 'absent').mkdir()
    (tmp_path / 'absent' / 'carte.json').write_text('{}')                          # l'extrait est là, pas la carte complète
    assert lancer('vitrine.py', 'verifier', COSMOS_TUILES=str(tmp_path / 'faute'))[2].startswith('La carte complète n\'est pas sur cette machine (')
    for programme in ('vitrine.py', 'serveur.py'):
        for aide in ('-h', '--help'):
            code, dit, erreur = lancer(programme, aide)
            assert (code, erreur) == (0, '') and dit.startswith('Usage') and 'COSMOS_TUILES' in dit
    code, dit, erreur = lancer('serveur.py', '--ouvri')
    assert (code, dit) == (1, '') and 'option inconnue : --ouvri' in erreur


def test_page_du_wiki_affichee_sans_danger(lire_wiki):
    texte = '# Titre\n\n- format : 1\n- identifiant : p1\n\n## Question\n\nVoir [clique](javascript:alert(1)) et https://exemple.org/a?b=1, W1234567.\nSuite <b>gras</b>.\n\n## Comment tester\n\n- un `code`\n- deux\n\n```\nx < 1\n```\n'
    corps = """c.problematiques.choisir(pb.trouver('%s')); const q = p.el('#fiche').querySelectorAll('button').find((b) => b.textContent.includes('page du wiki')); q.click(); await P.dort(30);
        const f = p.el('#fiche'); return { texte: f.textContent, liens: f.querySelectorAll('a').map((a) => [a.href, a.rel]), h3: f.querySelectorAll('h3').map((x) => x.textContent), pre: f.querySelectorAll('pre').map((x) => x.textContent),
          dernier: f.querySelectorAll('details').map((x) => x.textContent), demandes: vus.map((v) => v[0]).filter((u) => u.startsWith('wiki/')), erreurs: p.erreurs };"""
    r = lire_wiki(corps % 'p1', [prob('p1', 'admise')], pages={'problematiques/p1.md': texte})
    assert r['erreurs'] == [] and r['h3'] == ['Question', 'Comment tester'] and r['pre'] == ['x < 1']
    assert r['liens'] == [['https://exemple.org/a?b=1', 'noopener noreferrer'], ['https://openalex.org/W1234567', 'noopener noreferrer']]
    assert 'Voir clique et ' in r['texte'] and 'Suite <b>gras</b>.' in r['texte'] and 'javascript' not in r['texte']
    assert len(r['dernier']) == 1 and 'format : 1' in r['dernier'][0]
    for fichier in ('../../CLAUDE.md', 'https://ailleurs.example/x.md', 'problematiques/../../x.md', 'outils/wiki.py', None):
        r = lire_wiki(corps % 'p1', [prob('p1', 'admise', fichier=fichier)])
        assert r['demandes'] == ['wiki/index.json'] and 'adresse refusée' in r['texte'] and r['erreurs'] == []


def test_un_lien_du_wiki_dit_ou_il_mene(lire_wiki):
    """Un compte devant le site, un nom de site dans un autre alphabet, une écriture retournée : le libellé dit le vrai site, ou il n'y a pas de lien."""
    texte = '## Question\n\nVoir https://openalex.org@ailleurs.test/W1 puis https://\u043epenalex.org/W2 puis https://ailleurs.test/\u202e1W/gro puis http://127.0.0.1:9/x et 10.1234/\u202eab, W1234567.\n'
    r = lire_wiki("""c.problematiques.choisir(pb.trouver('p1')); p.el('#fiche').querySelectorAll('button').find((b) => b.textContent.includes('page du wiki')).click(); await P.dort(30);
        const f = p.el('#fiche'); return { liens: f.querySelectorAll('a').map((a) => a.textContent), texte: f.textContent, erreurs: p.erreurs };""", [prob('p1', 'admise')], pages={'problematiques/p1.md': texte})
    assert r['erreurs'] == [] and r['liens'] == ['https://xn--penalex-8ig.org/W2', 'https://ailleurs.test/%E2%80%AE1W/gro', 'https://doi.org/10.1234/%E2%80%AEab', 'W1234567']
    assert 'Voir https://openalex.org@ailleurs.test/W1 puis ' in r['texte'] and 'puis http://127.0.0.1:9/x et ' in r['texte']


def test_avis_et_liens_d_une_page_du_wiki(lire_wiki):
    """Un avis « À savoir » écrit sous l'en-tête reste en haut, pas replié avec les champs. Un lien vers le suivi de ce sujet ou vers un autre sujet montré s'ouvre dans la page ; tout autre lien n'est que du texte."""
    texte = ('# Titre\n\n- format : 1\n\nÉtat du moment : voir [la liste](README.md).\n\nÀ savoir : un contrôle disait « déjà fait » ; il ne compte plus. **[Le lire](../suivi/p1/controle-9.md)**, 10.1000/xyz.\n\n'
             '## Question\n\nVoir [la sœur](p2.md), [l\'autre sujet](../problematiques/p2.md), [le voisin](../suivi/p2/controle-1.md), [la cachée](../problematiques/p9.md), [dehors](../suivi/../../secret.md).\n')
    corps = """c.problematiques.choisir(pb.trouver('p1')); const f = p.el('#fiche'), clic = async (n) => { f.querySelectorAll('button').find((b) => b.textContent.includes(n)).click(); await P.dort(30); }, r = {};
        await clic('page du wiki'); r.boutons = f.querySelectorAll('button').map((b) => b.textContent); r.texte = f.textContent; r.replie = f.querySelectorAll('details').map((x) => x.textContent); r.liens = f.querySelectorAll('a').map((a) => a.href);
        await clic('Le lire'); r.suivi = f.textContent; await clic('La question'); await clic('page du wiki'); await clic('autre sujet'); r.autre = pb.choisie.id;
        pb.choisir(pb.trouver('p1')); const lire = f.querySelectorAll('button').filter((b) => b.textContent === 'lire'); lire[1].click(); await P.dort(30); r.dementi = f.textContent; r.erreurs = p.erreurs; return r;"""
    r = lire_wiki(corps, [prob('p1', 'admise'), prob('p2', 'admise')], pages={'problematiques/p1.md': texte, 'suivi/p1/controle-9.md': '# Contrôle\n\nTexte sans section.\n', 'suivi/p/rejeu-d.md': '# Recherche de démenti : <b>rien</b> trouvé\n\nDémenti cherché en vain.\n'})
    assert r['erreurs'] == [] and r['boutons'] == ['×', '◂ La question', 'Le lire', 'l\'autre sujet'] and r['liens'] == ['https://doi.org/10.1000/xyz']
    assert r['texte'].index('À savoir : un contrôle') < r['texte'].index('Voir la sœur, l\'autre sujet, le voisin, la cachée, dehors.') < r['texte'].index('Champs de la page')
    assert r['replie'] == ['Champs de la pageformat : 1État du moment : voir la liste.']
    assert 'Contrôlewiki/suivi/p1/controle-9.mdTexte sans section.' in r['suivi'] and r['autre'] == 'p2'
    assert 'Recherche de démenti : <b>rien</b> trouvéwiki/suivi/p/rejeu-d.mdDémenti cherché en vain.' in r['dementi'] and '◂ La questionwiki/problematiques/p1.md' in r['texte']   # une page de suivi dit son titre


def test_un_sujet_mal_forme_ne_cache_pas_les_autres(lire_wiki):
    """Un seul sujet dont « intermediaires » n'était pas une liste d'objets faisait disparaître toute la liste, sans un mot."""
    liste = [prob('p1', 'admise', intermediaires='beta'), prob('p2', 'admise', intermediaires=[None, 'beta', {'nom': 3}, {'nom': 'beta'}]), prob('p3', 'admise')]
    r = lire_wiki("c.problematiques.choisir(pb.trouver('p2')); return { titres: titres(), fiche: txt('#fiche'), erreurs: p.erreurs, avertis: p.avertis.filter((x) => String(x).includes('illisibles')) };", liste)
    assert len(r['titres']) == 3 and 'Reliés chacun àbeta' in r['fiche'] and r['erreurs'] == [] and r['avertis'] == []


def test_ce_que_dit_la_fiche_d_un_sujet_verifie(lire_wiki):
    """Ce qui a été cherché est dit avec la phrase du wiki ; un « voisin » trouvé par l'un des deux contrôles qui comptent est dit, pas celui d'un autre ; jamais « neuf » ; les questions voisines s'ouvrent d'un clic."""
    autre = ctrl('c3', 'voisin', date='2026-11-01', reste_neuf='Le seul cas des nuits sans vent.')
    liste = [prob('p1', 'admise', controles=[autre, ctrl('c1'), ctrl('c2')], a_recontroler_le='2027-06-22'),
             prob('p2', 'tentée', controles=[ctrl('c1', date='2026-12-24'), autre, ctrl('c2')], admise_par=['c1', 'c3'], plus_etroites=['p1', 'absente'], autres_questions=['p3']),
             prob('p3', 'tentée', avancement='ne tient pas, fond pas relu', controles=[ctrl('c1', date='<b>'), ctrl('c2', date=None)], plus_etroite_que='p2', autre_question_que='p2',
                  tentatives=[dict(ctrl('t1', 'ne tient pas', sur_la_question=False), portee='entière', avant_la_regle=True)])]
    r = lire_wiki("""const r = {}; for (const q of ['p1', 'p2', 'p3']) { c.problematiques.choisir(pb.trouver(q)); r[q] = txt('#fiche'); }
        c.problematiques.choisir(pb.trouver('p2')); p.el('#fiche').querySelectorAll('button').find((b) => b.textContent === 'Titre p1').click(); r.suite = pb.choisie.id; r.erreurs = p.erreurs; return r;""", liste)
    assert [r[q].split('×')[0] for q in ('p1', 'p2', 'p3')] == ['Sujet du wiki · ' + m for m in ('à résoudre', 'déjà essayé', 'ne tient pas, fond pas relu')]
    assert 'un autre agent dit trouver pareil. Personne n\'a encore relu si ce calcul répond à la question. Le sujet reste ouvert.' in r['p3'] and 'Personne n\'a encore relu' not in r['p2']
    assert r['erreurs'] == [] and r['suite'] == 'p1' and not any(' neuf' in r[q] or 'neuve' in r[q] for q in ('p1', 'p2', 'p3'))
    assert 'Constat du wiki sur p1. À revérifier le 22/06/2027.' in r['p1'] and 'Des travaux proches' not in r['p1']
    assert 'Constat du wiki sur p2. Des travaux proches existent.' in r['p2'] and 'Quelqu\'un a essayé' in r['p2'] and 'À revérifier' not in r['p2']
    assert r['p2'].count('Ce qui reste ouvert') == 1 and 'Ce qui reste ouvertLe seul cas des nuits sans vent.' in r['p2'] and 'Questions plus étroitesTitre p1' in r['p2'] and 'Autre question sur les mêmes sujetsTitre p3' in r['p2']
    assert 'Constat du wiki sur p3.' in r['p3'] and 'Question plus largeTitre p2' in r['p3'] and 'sur une ancienne question · fait avant la règle du double contrôle' in r['p3']
    assert all('Relecture par un troisième agentlire · agent-relecteur · 2026-12-24' in r[q] and 'Démenti cherché par un quatrième agentlire · agent-quatre · 2026-12-25' in r[q] for q in ('p1', 'p2', 'p3'))


def test_ce_que_les_controles_ont_trouve(lire_wiki):
    """Les références d'un contrôle sont cliquables si ce sont des adresses http(s), des DOI ou des numéros OpenAlex, du texte sinon ; un contrôle sans poids dit pourquoi, un contrôle contesté le dit."""
    refs = ['https://exemple.org/a(1).pdf', '10.1038/s41467-020-15393-8', 'W4414486832', 'javascript:alert(1)', '<b>x</b>', 'https://exemple.org/sixieme']
    faibles = [ctrl('c3', references=refs[:1], manquees=None, web_propre=False, sans_poids='on ne sait pas combien d\'idées déjà faites cet outil manque'),
               ctrl('c4', 'voisin', references=refs[:1], plus_proche='Dupont, 10.1000/xyz, 2024', manquees='3 sur 40 (mesuré)', sans_poids='il manque la version de l\'outil (« nom version 2 »)', web_propre=None)]
    contre = [{'agent': 'un', 'resultat': 'contesté'}, {'agent': 'deux', 'resultat': 'contesté'}, {'agent': 'deux', 'resultat': 'contesté'}, {'agent': 'trois', 'resultat': 'identique'}, None]
    liste = [prob('p1', 'admise', controles=[ctrl('c1'), ctrl('c2'), ctrl('c3', 'déjà fait', references=refs, sans_poids='verdict « déjà fait »', reste_neuf='Le cas de nuit.', manquees=None, rejeux=contre)], tentatives=[dict(ctrl('t1', 'tient', rejeux=contre[:1]), portee='partie')]),
             prob('p2', 'admise', controles=[ctrl('c1'), ctrl('c2'), *faibles])]
    r = lire_wiki("""const r = {}; for (const q of ['p1', 'p2']) { c.problematiques.choisir(pb.trouver(q)); r[q] = [txt('#fiche'), p.el('#fiche').querySelectorAll('a').map((a) => a.href)]; } r.erreurs = p.erreurs; return r;""", liste, entete={'reserve': 'RÉSERVE du wiki.'})
    assert r['erreurs'] == []
    assert r['p1'][1] == ['https://exemple.org/a(1).pdf', 'https://doi.org/10.1038/s41467-020-15393-8', 'https://openalex.org/W4414486832']
    assert 'javascript:alert(1) · <b>x</b>' in r['p1'][0] and 'sixieme' not in r['p1'][0] and 'Ce contrôle ne suffit pas' not in r['p1'][0] and 'Ce qui reste ouvertLe cas de nuit.' in r['p1'][0]
    assert r['p2'][1] == ['https://doi.org/10.1000/xyz'] and r['p2'][0].count('pas fait sa propre recherche') == 1
    assert all(r[q][0].count('RÉSERVE du wiki.') == 1 for q in ('p1', 'p2'))   # le compte ne va jamais sans ses réserves, dites par le wiki
    assert 'laisse passer : 2 sur 24.RÉSERVE du wiki.déjà fait · agent-c3 · 2026-12-22 · contesté par 2 agentsTrouvé' in r['p1'][0] and 'tient (partie) · agent-t1 · 2026-12-22 · contesté par 1 agent' in r['p1'][0] and 'contesté' not in r['p2'][0]
    assert 'laisse passer : 2 sur 24.' in r['p2'][0] and '3 sur 40 (mesuré)' in r['p2'][0] and 'Ce contrôle ne suffit pas à lui seul : il ne dit pas quelle version de l\'outil a servi.' in r['p2'][0] and 'à lui seul : on ne sait pas combien' in r['p2'][0]


def test_places_approchees_dites(lire_wiki):
    """Un nom mis à la place d'un autre, un intermédiaire éparpillé, un intermédiaire sans place : la fiche le dit."""
    corps = "c.problematiques.choisir(pb.trouver('p1')); return { fiche: txt('#fiche'), erreurs: p.erreurs, vus: visible() };"
    r = lire_wiki(corps, [prob('p1', 'admise', a='alpha', b='nom libre', intermediaires=[{'nom': 'beta'}, {'nom': 'gamma'}, {'nom': 'perdu'}])])
    f = r['fiche']
    assert r['erreurs'] == [] and r['vus'] == ['p1'] and '« nom libre » est mis à la place de « mot connu »' in f and '77 publications sur « mot connu »' in f
    assert 'les publications sur « beta » sont éparpillées' in f and 'pas dessinés, faute de place connue : « perdu »' in f and 'Pas de trait' not in f
    f = lire_wiki(corps, [prob('p1', 'admise', b='gamma', intermediaires=[])])['fiche']
    assert 'Place' not in f and 'pas dessinés' not in f and 'Pas de trait' not in f


def test_carte_au_milieu_de_la_place_libre(lire_wiki):
    """Téléphone : la carte se centre entre les panneaux du haut et la fiche ; sur grand écran elle ne bouge pas."""
    r = lire_wiki("""const mettre = (s, haut, bas) => { p.el(s).getBoundingClientRect = () => ({ left: 0, top: haut, right: 390, bottom: bas, width: 390, height: bas - haut }); };
        const lire = async () => { c.problematiques.choisir(pb.trouver('p1')); const e = p.el('#calque').getContext().ecrits; e.length = 0; await p.images(3); const n = e.filter((x) => x[0] === 'alpha').pop(); return [c.vue.monteVoulu, c.vue.monte, n && n[2]]; };
        mettre('#gauche', 0, 90); mettre('#fiche', 450, 900); mettre('#problemes', 860, 880); mettre('#bas', 840, 900);
        const vraie = p.w.Cosmos.camera, angles = []; p.w.Cosmos.camera = (a, ...b) => { angles.push(Math.tan(a.angle / 2)); return vraie(a, ...b); };
        const r = { large: await lire(), ouverte: null, reculs: [c.vue.recul], angles }; p.w.innerWidth = 390; r.etroit = await lire(); r.reculs.push(c.vue.recul); r.classe = p.corps.classList.toggle('fiche-ouverte');   // page_factice : vrai si la classe y était
       
        c.problematiques.choisir(null); await p.images(3); r.ferme = c.vue.monte; r.reculs.push(c.vue.recul);
        const K = p.w.Cosmos, voir = (monte) => K.projeter(K.camera({ az: 0.4, el: 0.3, dist: 3, cible: [0, 0, 0], angle: 0.75, monte }, 1600, 900), 0.3, 0.2, -0.1).slice(0, 2);
        r.points = [voir(0), voir(0.4), voir()]; r.erreurs = p.erreurs; return r;""", [prob('p1', 'admise')])
    assert r['erreurs'] == [] and r['large'][:2] == [0, 0]
    assert r['etroit'][0] == pytest.approx(1 - (90 + 450) / 900) and r['etroit'][1] == pytest.approx(r['etroit'][0])
    assert max(r['angles']) / min(r['angles']) == pytest.approx(390 / 360) and r['angles'][0] == r['angles'][-1] == min(r['angles'])
    assert r['reculs'] == [1, pytest.approx(390 / 360), 1]                    # bande moins haute que large : la carte rapetisse juste assez pour y tenir
    assert r['large'][2] - r['etroit'][2] == pytest.approx(r['etroit'][0] * 450, abs=30)     # le nom est monté avec son point (il peut passer dessus ou dessous)
    assert r['points'][0] == r['points'][2] and r['points'][1] == pytest.approx([r['points'][0][0], r['points'][0][1] - 0.4 * 450], abs=1e-3)
    assert r['classe'] and r['ferme'] == pytest.approx(1 - (90 + 840) / 900, abs=1e-6)       # fiche refermée : milieu entre le haut et le bas


def test_problematiques_sans_place_ou_sans_wiki(lire_wiki, V, page, tmp_path):
    corps = """return { vus: visible(), titres: titres(), fiche: txt('#fiche'), note: txt('#problemes-note'), erreurs: p.erreurs, etat: p.corps.dataset.etat };"""
    r = lire_wiki(corps, [prob('p1', 'admise', b='jamais vu')], adresse='#fige=1&prob=p1')
    assert (r['vus'], r['titres'], r['erreurs'], r['etat']) == ([], ['Titre p1'], [], 'ok') and 'Pas de trait sur la carte, qui ne sait pas où mettre « jamais vu »' in r['fiche']
    r = lire_wiki(corps, [prob('p1', 'admise')], points=12)                    # positions d'une autre carte : dites, pas dessinées
    assert r['vus'] == [] and 'autre version' in r['note']
    shutil.rmtree(tmp_path / 'site' / 'wiki')
    r = page("""const p = await P.ouvrir(E.page, { adresse: '#fige=1&prob=p1', reponse: servir }); await P.dort(30); await p.images(3); return { etat: p.corps.dataset.etat, erreurs: p.erreurs, repos: p.w.cosmos.centre.attente };""", tmp_path / 'site', page=str(tmp_path / 'page'))
    assert r == {'etat': 'ok', 'erreurs': [], 'repos': 0}


def test_serveur_donne_le_wiki_et_rien_d_autre(chantier, monkeypatch, tmp_path):
    S = chantier.importer('serveur')
    for f in ('index.json', 'problematiques/p1.md', 'outils/wiki.py', '_brouillon.md'):
        (tmp_path / 'wiki' / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / 'wiki' / f).write_text('é' + f, encoding='utf-8')
    (tmp_path / 'secret.md').write_text('x')
    monkeypatch.setattr(S, 'WIKI', str(tmp_path / 'wiki'))
    vrai = os.path.realpath

    def comme_sous_linux(p, **k):                               # Windows laisse passer ce caractère, Linux s'arrête en erreur : même essai sur les deux
        if '\0' in p:
            raise ValueError('embedded null character in path')
        return vrai(p, **k)
    monkeypatch.setattr(os.path, 'realpath', comme_sous_linux)
    serveur, port = S.ouvrir_port('127.0.0.1', 0)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()

    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # notre propre serveur : jamais par un relais réseau (HTTP_PROXY)

    def lire(u):
        try:
            with direct.open('http://127.0.0.1:%d/%s' % (port, u)) as r:
                return r.status, r.headers['Content-Type'], r.read().decode('utf-8')
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert lire('wiki/problematiques/p1.md') == (200, 'text/plain; charset=utf-8', 'éproblematiques/p1.md') and lire('wiki/index.json')[0] == 200
        assert [lire(u) for u in ('wiki/outils/wiki.py', 'wiki/_brouillon.md', 'wiki/../secret.md', 'wiki/%2e%2e/secret.md', 'VITRINE.md', 'wiki/', 'a%00.json', 'wiki/index%00.json', 'tuiles/%00carte.json')] == [404] * 9
    finally:
        serveur.shutdown()
        serveur.server_close()

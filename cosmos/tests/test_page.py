# -*- coding: utf-8 -*-
"""La page d'affichage (espace.js, rendu.js, couches.js, calque.js, interface.js), lancée dans node sans navigateur.

page_factice.js fournit la page (document, fetch, petites tuiles fabriquées). Le programme de sommets (GLSL) est lu dans
rendu.js, traduit ligne à ligne en JavaScript et comparé à espace.js : si une des deux formules change seule, le test tombe.
"""
import itertools
import json
import math
import os
import re
import struct

import numpy as np
import pytest

COSMOS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTICE = os.path.join(COSMOS, 'tests', 'page_factice.js')
UTILES = r'''
const texteGlsl = () => P.nuanceurs(D).sources.find((s) => s.includes('ressemblanceA'));
// une fonction du programme de sommets, traduite : types effacés, le reste tel quel
const fonctionGlsl = (vs, nom) => { const i = vs.indexOf('float ' + nom + '('), t = vs.slice(i, vs.indexOf('\n}', i) + 2);
  if (i < 0) throw new Error('fonction absente du GLSL : ' + nom);
  return t.replace(/^float (\w+)\(([^)]*)\)/, (m, n, a) => 'function ' + n + '(' + a.replace(/\b(float|vec4) /g, '') + ')').replace(/\b(float|int) (?=\w+ =)/g, 'let '); };
const OUTILS = `const {asinh, sinh, min, abs, atan, max} = Math, int = Math.trunc, float = Number, dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0),
  clamp = (x, a, b) => Math.min(b, Math.max(a, x)), mix = (a, b, t) => a * (1 - t) + b * t, ivec2 = (x, y) => [x, y];`;
// un point d'une cellule remplie : tous voisins (même cellule)
const voisins = (n) => Array.from({ length: n }, (_, i) => ({ x: 32000 + (i % 100), y: 3300 + i, z: 5300 + i, d: 17000 + i, id: 100 + i, code: [i % 100, 50 - (i % 100), 7] }));
'''


@pytest.fixture
def js(node):
    """js(corps, donnees) : lance le corps (P = page_factice, D = dossier cosmos/, E = données) ; rend ce qu'il retourne."""
    def lancer(corps, donnees=None):
        source = ('const P=require(%s),D=%s,E=JSON.parse(process.argv[1]);%s\n(async()=>{%s})().then((r)=>{process.stdout.write(JSON.stringify(r),()=>process.exit(0))},'
                  '(e)=>{console.error(e);process.exit(1)});' % (json.dumps(FACTICE), json.dumps(COSMOS), UTILES, corps))
        return json.loads(node(source, json.dumps(donnees)))
    return lancer


# ---------------------------------------------------------------- numéro de cellule
def directions():
    """Hasard, axes, arêtes, diagonales, et bords exacts de toutes les cases de chaque face."""
    rng = np.random.default_rng(7)
    a = rng.normal(size=(4000, 3))
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    axes = np.array([v for v in itertools.product([-1, 0, 1], repeat=3)], float)          # le point nul compris
    b = np.tan((np.arange(33) / 32 * 2 - 1) * np.pi / 4)
    u, v = (x.ravel() for x in np.meshgrid(b, b))
    bords = []
    for signe, axe in itertools.product((-1.0, 1.0), range(3)):
        p = [u, v]
        p.insert(axe, np.full(u.size, signe))
        bords.append(np.stack(p, 1))
    t = np.concatenate([a, axes, axes / math.sqrt(3), *bords])
    return t, np.concatenate([rng.random(4000), np.resize([0, 1, 0.5, 1 / 16, 15 / 16, 1 - 1e-9], len(t) - 4000)])


def test_cellules_python_et_javascript(js, chantier, tmp_path):
    if not os.path.exists(os.path.join(COSMOS, 'outils.py')):
        pytest.skip('cosmos/outils.py n\'est pas dans ce dépôt')
    t, d = directions()
    f = tmp_path / 'directions.bin'
    np.concatenate([t, d[:, None]], 1).astype('<f8').tofile(f)
    rendu = js(r'''const b = require('fs').readFileSync(E), v = new Float64Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.length)), C = P.charger(D, ['espace.js']).Cosmos, s = [];
        for (let i = 0; i < v.length; i += 4) s.push(C.cellule(v[i], v[i + 1], v[i + 2], v[i + 3])); return s;''', str(f))
    python = chantier.importer('outils').cellules(t, d)
    assert len(rendu) == len(t) > 10000
    assert np.flatnonzero(python != np.array(rendu)).tolist() == []


def test_cellules_valeurs(js, chantier):
    cas = {(1, 0, 0, 0): 8448, (-1, 0, 0, 1): 24847, (0, 1, 0, 0.5): 41224, (0, 0, -1, 0): 90368, (1, 1, 1, 0): 16368, (-1, -1, -1, 0): 16384, (0, 0, 0, 0.3): 8452}
    v = np.array(list(cas), float)
    if os.path.exists(os.path.join(COSMOS, 'outils.py')):
        assert chantier.importer('outils').cellules(v[:, :3], v[:, 3]).tolist() == list(cas.values())
    r = js('''const C = P.charger(D, ['espace.js']).Cosmos; let fautes = 0;
        for (let i = 0; i < C.NB_CELLULES; i++) if (C.cellule(...C.milieuCellule(i)) !== i) fautes++;
        return { cellules: E.map((v) => C.cellule(...v)), nombre: C.NB_CELLULES, fautes };''', [list(c) for c in cas])
    assert r == {'cellules': list(cas.values()), 'nombre': 98304, 'fautes': 0}       # le milieu d'une cellule est dans la cellule


def test_cellules_du_programme_de_sommets(js):
    r = js(r'''const vs = texteGlsl(), C = P.charger(D, ['espace.js']).Cosmos;
        const t = vs.slice(vs.indexOf('vec3 A = abs(a_dir);'), vs.indexOf('vec2 lc = '));
        const composante = (q) => t.slice(0, t.indexOf('int tranche')).replace('vec3 A = abs(a_dir);', 'const A = { x: abs(a_dir.x), y: abs(a_dir.y), z: abs(a_dir.z) };')
          .replace(/a_dir\.([xyz])([xyz])\b/g, (m, a, b) => 'a_dir.' + (q ? b : a)).replace('ivec2((uv', 'int((uv').replace(/\b(float|int|vec2|ivec2) (?=\w+ =)/g, 'let ');
        const f = new Function('a_dir', 'a_d', OUTILS + 'const c = []; let axe0, majeur0; {' + composante(0) + 'c.push(i); axe0 = axe; majeur0 = majeur; } {' + composante(1) + 'c.push(i); } const i = { x: c[0], y: c[1] }, axe = axe0, majeur = majeur0;'
          + t.slice(t.indexOf('int tranche')).replace(/\bint (?=\w+ =)/g, 'let ') + 'return cel;');
        let g = 5, fautes = []; const alea = () => (g = (g * 1103515245 + 12345) % 2147483648) / 2147483648;
        const v = [[1, 0, 0, 0], [-1, 0, 0, 1], [0, 1, 0, 0.5], [0, 0, -1, 0], [1, 1, 1, 0], [-1, -1, -1, 0]]; for (let j = 0; j < 5000; j++) v.push([alea() - 0.5, alea() - 0.5, alea() - 0.5, alea()]);
        for (const [x, y, z, d] of v) if (f({ x, y, z }, d) !== C.cellule(x, y, z, d)) fautes.push([x, y, z, d]);
        return fautes.slice(0, 3);''')
    assert r == []


# ---------------------------------------------------------------- déformation, distance au centre, place d'un point
def test_deformation(js):
    e = [(0, 0.5), (0.0000001, 0.5), (-1, 0.5), (-1, 1), (-0.6, 0.25), (1, 1), (1, 0.1), (0.4, 0.75), (-0.3, 0)]
    r = js('const C = P.charger(D, ["espace.js"]).Cosmos; return E.map(([e, d]) => C.rayon(d, e));', e)
    f6 = 60 * 0.6 ** 1.7
    attendu = [0.5, 0.5, math.asinh(30) / 60, math.asinh(60) / 60, math.asinh(f6 * 0.25) / f6, math.sinh(4.5) / 4.5, math.sinh(0.45) / 4.5, math.sinh(1.8 * 0.75) / 1.8, 0]
    assert r == pytest.approx(attendu, abs=1e-12)
    assert [round(x, 6) for x in (r[2], r[3], r[5])] == [0.068244, 0.079793, 10.000669]


def test_deformation_du_programme_de_sommets(js):
    ecart = js(r'''const C = P.charger(D, ['espace.js']).Cosmos, f = new Function('u_force', 'u_sens', 'd', OUTILS + fonctionGlsl(texteGlsl(), 'rayon') + 'return rayon(d);');
        let m = 0; for (let e = -100; e <= 100; e += 5) for (let i = 0; i <= 50; i++) m = Math.max(m, Math.abs(f(C.force(e / 100), e < 0 ? -1 : 1, i / 50) - C.rayon(i / 50, e / 100))); return m;''')
    assert ecart < 1e-12


def test_distance_au_centre(js):
    r = js('''const C = P.charger(D, ['espace.js']).Cosmos, v = new Float32Array(128).map((_, i) => 1 - i / 128), table = { bas: -1, haut: 1, v };
        const poids = C.poidsCentre(Int8Array.from([3, 4, 0]), [1, 1, 1], 2), codes = Int8Array.from([9, 9, 1, 0, 0, 1, -128, 127]);
        const etat = (t) => ({ a: { origine: true }, b: { poids: Float32Array.from([0.5, 0]), table }, t });
        const place = (t) => C.positionPoint(0, 1, 0, 0.25, codes, 2, etat(t), 0, 0.36, [0, 0, 0], 0);
        return { poids: [...poids], ressemblances: [2, 4, 6].map((o) => C.ressemblance(codes, o, Float32Array.from([0.5, 0.25]))),
          distances: [-9, -1, 0, 0.5, 1, 9].map((x) => C.versDistance(x, table)), melange: [0, 0.5, 1].map((t) => C.distancePoint(0.25, codes, 2, etat(t))),
          sans_code: C.distancePoint(0.25, null, 0, etat(1)), places: [0, 0.5, 1].map(place) };''')
    assert r['poids'] == pytest.approx([0.6, 0.8], abs=1e-7)
    assert r['ressemblances'] == [0.5, 0.25, -32.25]
    assert r['distances'] == pytest.approx([1, 1, 1 - 63.5 / 128, 1 - 95.25 / 128, 1 / 128, 1 / 128], abs=1e-12)
    dB = 1 - 95.25 / 128                                       # ressemblance 0,5
    assert r['melange'] == pytest.approx([0.25, (0.25 + dB) / 2, dB], abs=1e-12)
    assert r['sans_code'] == 0.25
    assert [p[1] for p in r['places']] == pytest.approx([0.285, 0.035 + (0.25 + dB) / 2, 0.035 + dB], abs=1e-12)
    assert all(p[0] == 0 and p[2] == 0 for p in r['places'])


def test_distance_du_programme_de_sommets(js):
    r = js(r'''const vs = texteGlsl(), C = P.charger(D, ['espace.js']).Cosmos; let g = 5, pr = 0, pd = 0; const alea = () => (g = (g * 1103515245 + 12345) % 2147483648) / 2147483648;
        const v = new Float32Array(128).map((_, i) => 1 - Math.sqrt(i / 128)), table = { bas: -0.4, haut: 0.6, v };
        for (const X of ['A', 'B']) for (let j = 0; j < 300; j++) {
          const octets = Int8Array.from({ length: 32 }, () => Math.round(alea() * 254 - 127)), poids = Float32Array.from({ length: 32 }, () => (alea() - 0.5) / 400);
          const quatre = (t, k) => Array.from(t.slice(4 * k, 4 * k + 4)), o = Array.from({ length: 8 }, (_, k) => quatre(octets, k).map((x) => x / 127)), u = Array.from({ length: 8 }, (_, k) => quatre(poids, k));
          const s = new Function('u_p' + X, 'o', OUTILS + fonctionGlsl(vs, 'ressemblance' + X) + 'return ressemblance' + X + '(...o);')(u, o);
          const d = new Function('u_b' + X, 'texelFetch', 'u_tables', 'r', OUTILS + fonctionGlsl(vs, 'table' + X) + 'return table' + X + '(r);')({ x: table.bas, y: table.haut }, (t, [i, ligne]) => ({ r: ligne === (X === 'A' ? 0 : 1) ? v[i] : NaN }), 0, s);
          pr = Math.max(pr, Math.abs(s - C.ressemblance(octets, 0, poids))); pd = Math.max(pd, Math.abs(d - C.versDistance(s, table)));
        } return [pr, pd];''')
    assert max(r) < 1e-12


def test_table_garde_la_repartition(js):
    """Une part F de la population plus ressemblante que r est placée au quantile F des distances d'origine."""
    r = js('''const C = P.charger(D, ['espace.js']).Cosmos, n = 5000, r = new Float32Array(n).map((_, i) => i / n), w = new Float32Array(n).fill(2), d = new Float32Array(n).map((_, i) => (i / n) ** 2);
        const t = C.calerTable(r, w, C.quantiles(d, w, 1024)); return [0.9, 0.5, 0.1].map((x) => C.versDistance(x, t));''')
    assert r == pytest.approx([0.01, 0.25, 0.81], abs=2e-3)


# ---------------------------------------------------------------- lecture des tuiles
def test_lecture_d_un_enregistrement(js):
    ident = (5 << 32) + 7
    code = [-127, 127, 0, 1, -1] + list(range(27))
    e = struct.pack('<hhhHIBBBB32b', 32767, -32767, 1, 65535, ident & 0xFFFFFFFF, 6 | (ident >> 32) << 3, 3, 155, 27, *code)
    vide = struct.pack('<hhhHIBBBB32b', 0, 0, -16384, 0, 0xFFFFFFFF, 0xFF, 0, 0, 0, *([0] * 32))
    assert len(e) == 48
    r = js('''const w = P.charger(D, ['espace.js']); w.Cosmos.rendu = { K: 32, creerCouche() {}, cellules() {} }; w.lire('couches.js');
        const lire = (hex, infos) => { const b = Buffer.from(hex, 'hex'), k = new w.Cosmos.Couche('oa', Object.assign({ n: 2, base: 16, champs: [], types: [], cellules: [[8448, 2, 0]] }, infos), b.buffer.slice(b.byteOffset, b.byteOffset + b.length), 0, '');
          return [0, 1, 2].map((r) => { const p = k.point(0, r); return p && Object.assign(p, p.code && { code: [...p.code] }); }); };
        return [lire(E[0], { octets: 48, code: 32 }), lire(E[1], {})];''', [(e + vide).hex(), (e[:16] + vide[:16]).hex()])
    un = {'dx': 1, 'dy': -1, 'dz': 1 / 32767, 'd': 1, 'id': ident, 'cat': 6, 'type': 3, 'annee': 2025, 'exemplaires': 10}
    deux = {'dx': 0, 'dy': 0, 'dz': -16384 / 32767, 'd': 0, 'id': 2 ** 37 - 1, 'cat': 7, 'type': 0, 'annee': 0, 'exemplaires': 1}
    assert r[0] == [dict(un, code=code), dict(deux, code=[0] * 32), None]
    assert r[1] == [un, deux, None]                              # couche de 16 octets : pas de code


def test_tampons_de_la_carte_graphique(js):
    """rendu.js coupe chaque enregistrement de 48 octets en deux tampons : les 16 premiers octets, et le code."""
    r = js('''const n = P.nuanceurs(D), b = Uint8Array.from({ length: 96 }, (_, i) => i); n.tampons.length = 0;
        n.rendu.creerCouche('oa', b.buffer, 0, 48, 32); return n.tampons.map((t) => [...new Uint8Array(t.buffer, t.byteOffset, t.byteLength)]);''')
    assert r == [[*range(0, 16), *range(48, 64)], [*range(16, 48), *range(64, 96)]]


@pytest.mark.parametrize('faux', ["{ base: 0 }", "{ base: -16 }", "{ base: '16' }", "{ octets: 1 }", "{ octets: 1e9 }", "{ cellules: null }", "{ cellules: [[-1, 40, 0]] }", "{ cellules: [[98304, 40, 0]] }",
                                  "{ cellules: [[0, -4, 0]] }", "{ cellules: [[0, 1e30, 0]] }", "{ cellules: [null] }"])
def test_des_nombres_impossibles_ne_bloquent_pas_la_page(js, faux):
    """Zéro point de base : la page tournait sans fin, sans un mot. Elle dit maintenant quel fichier est illisible."""
    r = js("""const J = P.tuiles(D, voisins(40), { infos: %s }), p = await P.ouvrir(D, { adresse: '#fige=1', reponse: J.servir }); return [p.corps.dataset.etat, p.el('#alerte').textContent];""" % faux)
    assert r[0] == 'erreur' and 'fichier illisible : tuiles/oa/cellules.json' in r[1]


def test_textes(js):
    textes = ['', 'Un seul champ', '日本語のタイトル\t1\t12', '<b>x</b>\t\t3\ten trop']
    r = js('''const J = P.tuiles(D, E.map((texte, i) => ({ x: 32000, y: 3300 + i, z: 5300, d: 17000, id: i + 1, texte }))), { k } = P.couche(D, J), s = [];
        for (let i = 0; i < E.length; i++) s.push(await k.texte(0, i)); return s;''', textes)
    assert [list(x.values()) for x in r] == [['', '', ''], ['Un seul champ', '', ''], ['日本語のタイトル', '1', '12'], ['<b>x</b>', '', '3']]


CHARGER = '''const J = P.tuiles(D, voisins(100)); let refus = E;
    const { k, C, demandes, avertis } = P.couche(D, J, (u, o) => { const r = J.servir(u, o); if (o.method !== 'POST' || !refus) return r; const genre = refus; refus = ''; return genre === 'coupe' ? r.subarray(0, r.length - 5) : { statut: 400, corps: '' }; });
    const etapes = []; for (let t = 0; t < 3; t++) { k.viser({ cam: C.camera({ az: 0, el: 0, dist: 2, cible: [0, 0, 0], angle: 0.75 }, 800, 600), e: 0, k: 0.36, pxParPoint: 14, part: 1, foyer: 2, tranche: 1e9 }); await P.dort(15); etapes.push([k.charge[0], k.lectures, k.enCours[0]]); }
    let faux = 0; for (let r = 0; r < 100; r++) if ((k.point(0, r) || {}).id !== 100 + r) faux++;
    return { etapes, faux, avertis: avertis.length, premiere: demandes[0][1].body, poids: [k.tex[k.num[0] * 2], k.tex[k.num[0] * 2 + 1]] };'''


@pytest.mark.parametrize('refus, etapes, avertis', [('', [[100, 0, 0]] * 3, 0), ('coupe', [[16, 0, 0], [100, 0, 0], [100, 0, 0]], 1), ('refus', [[16, 0, 0], [100, 0, 0], [100, 0, 0]], 1)])
def test_lecture_groupee(js, refus, etapes, avertis):
    """Une lecture coupée ou refusée ne change rien à ce qui est affiché, et la suivante complète la cellule."""
    assert js(CHARGER, refus) == {'etapes': etapes, 'faux': 0, 'avertis': avertis, 'premiere': '768-4800', 'poids': [100, 100]}


# ---------------------------------------------------------------- adresse de la page
ADRESSE = '''const J = P.tuiles(D, voisins(40)), p = await P.ouvrir(D, { adresse: '#' + E, reponse: J.servir }); await p.images(2); const v = p.w.cosmos.vue, s = p.w.cosmos.choix.sel, deg = (x) => Math.round(x * 180 / Math.PI * 1e6) / 1e6;
    return { e: v.eVoulu, az: deg(v.az), el: deg(v.el), dist: v.dist, fige: v.fige, vise: v.vise, vers: v.vers, lieux: v.lieux.map(({ dx, dy, dz, d }) => ({ dx, dy, dz, d })), cats: [...p.w.cosmos.choix.cats], visible: p.w.cosmos.couches.map((c) => c.visible), sel: s && s.p.id, erreurs: p.erreurs, etat: p.corps.dataset.etat };'''
DEFAUT = {'e': 0, 'az': 35, 'el': 28, 'dist': 2.7, 'fige': True, 'vise': False, 'vers': None, 'lieux': [], 'cats': [], 'visible': [True], 'sel': None, 'erreurs': [], 'etat': 'ok'}


@pytest.mark.parametrize('adresse, attendu', [
    ('', {}),
    ('e=-60&az=-20&el=10&dist=1.2&cat=finance,vivant&sans=oa&vers=1,0,0,0.5&lieux=0,1,0,0.2;0,0,1,7',
     {'e': -0.6, 'az': -20, 'el': 10, 'dist': 1.2, 'cats': [1, 6], 'visible': [False], 'vers': {'dx': 1, 'dy': 0, 'dz': 0, 'd': 0.5},
      'lieux': [{'dx': 0, 'dy': 1, 'dz': 0, 'd': 0.2}, {'dx': 0, 'dy': 0, 'dz': 1, 'd': 1}]}),
    ('e=-500&el=400&dist=1e9', {'e': -1, 'el': 85, 'dist': 90}),
    ('e=abc&az=&el=NaN&dist=1e999&cat=xx,&sans=rien&vers=1,2&lieux=;;a,b,c,d&sel=&centre=', {}),
    ('sel=oa.CELLULE.20', {'sel': 120}),
    ('sel=oa.CELLULE.40', {}),
    ('sel=oa.1.0', {}),
    ('sel=autre.CELLULE.0', {}),
])
def test_adresse_de_la_page(js, adresse, attendu):
    numero = 9524                                               # la cellule des points « voisins » (UTILES)
    assert js('const J = P.tuiles(D, voisins(40)); return J.cellules;') == [[numero, 40, 0]]
    assert js(ADRESSE, 'fige=1&' + adresse.replace('CELLULE', str(numero))) == {**DEFAUT, **attendu}


def test_centre_ecrit_puis_relu_dans_l_adresse(js):
    r = js('''const J = P.tuiles(D, voisins(40)), code = Int8Array.from({ length: 48 }, (_, i) => i * 5 - 120), p = await P.ouvrir(D, { adresse: '#fige=1', reponse: J.servir }); await p.images(2);
        p.w.cosmos.centrer({ nom: 'Énergie & « vent »', code }, true); await P.dort(400);
        const q = await P.ouvrir(D, { adresse: p.w.adresse, reponse: J.servir }); await q.images(2); const c = q.w.cosmos.centre; return [c.nom, [...c.code].join() === [...code].join(), q.w.cosmos.centreEtat.b.origine, q.erreurs];''')
    assert r == ['Énergie & « vent »', True, False, []]


def test_contenu_non_sur(js):
    """Un titre reste du texte et seules les adresses http(s) deviennent des liens."""
    sources = 'javascript:alert(1) data:text/html,x //x.org https://ok.org/a HTTP://b.org'
    r = js('''const J = P.tuiles(D, [{ x: 32000, y: 3300, z: 5300, d: 17000, id: 1, texte: ['<img src=x onerror=alert(1)>', '', '<b>r</b>', '', '', '', '', '', E, 'i'].join('\\t') }],
          { cle: 'sujets', infos: { champs: ['nom', 'sous', 'resume', 'methode', 'lien', 'porteur', 'date', 'niche', 'sources', 'id'] } });
        const p = await P.ouvrir(D, { adresse: '#fige=1&sel=sujets.' + J.cellules[0][0] + '.0', reponse: J.servir }); await p.images(2); await P.dort(20); const f = p.el('#fiche');
        return { titre: f.querySelector('h2').textContent, liens: f.querySelectorAll('a').map((a) => [a.href, a.rel]), images: f.querySelectorAll('img').length };''', sources)
    assert r == {'titre': '<img src=x onerror=alert(1)>', 'images': 0, 'liens': [['https://ok.org/a', 'noopener noreferrer'], ['HTTP://b.org', 'noopener noreferrer']]}


# ---------------------------------------------------------------- défauts relevés par le relecteur « page », réparés le 22/12/2026
def test_rien_ne_part_sans_clic(js):
    """La page porte sa règle elle-même, avant tout style et tout programme : elle vaut chez n'importe quel hébergeur. Une couleur qui n'en est pas une n'est pas posée."""
    with open(os.path.join(COSMOS, 'index.html'), encoding='utf-8') as f:
        tete = f.read().split('<link', 1)[0]
    regle = re.search(r'http-equiv="Content-Security-Policy" content="([^"]*)"', tete).group(1).split('; ')
    assert {"default-src 'none'", "script-src 'self'", "img-src 'self' data:", "connect-src 'self'"} <= set(regle)
    assert '<meta http-equiv="x-dns-prefetch-control" content="off">' in tete and '<meta name="referrer" content="no-referrer">' in tete
    r = js('''const J = P.tuiles(D, voisins(5)); J.fichiers['tuiles/carte.json'].constellations.forEach((c, i) => { c.couleur = ['url("http://x.test/a")', 'red', '#33', '#338CED'][i % 4]; });
        const p = await P.ouvrir(D, { adresse: '#fige=1', reponse: J.servir }); await p.images(2);
        return [p.erreurs, [...new Set(p.el('#constellations').querySelectorAll('.pastille').map((x) => x.style.background))].sort()];''')
    assert r == [[], ['#338CED', '#9aa6c0']]


def test_lieu_retrouve_dans_une_cellule_dense(js):
    """Le lieu de l'adresse est le bon point, pas le premier à moins de 1e-3."""
    # 100 points d'une même cellule, espacés de 4e-4 et rangés dans le désordre : le 13e est voisin du 40e et lu avant lui
    r = js('''const { k } = P.couche(D, P.tuiles(D, Array.from({ length: 100 }, (_, i) => ({ x: 32000, y: 3300 + 13 * ((i * 37) % 100), z: 5300, d: 17000, id: 100 + i })))), p = k.point(0, 5); const loin = await k.pointLointain(0, 40);
        const q = (p) => ({ dx: +p.dx.toFixed(4), dy: +p.dy.toFixed(4), dz: +p.dz.toFixed(4), d: +p.d.toFixed(4) }); return [(await k.retrouver(q(p))).p.id, (await k.retrouver(q(loin))).p.id];''')
    assert r == [105, 140]


@pytest.mark.parametrize('adresse, court', [
    ('https://www.nature.com/articles/a-b', 'nature.com/articles/a-b'), ('HTTP://b.org', 'b.org'), ('https://ok.org:8443/a?b=1#c', 'ok.org:8443/a?b=1#c'),
    ('https://\u043epenalex.org/W2741809807', 'xn--penalex-8ig.org/W2741809807'),                       # un « о » russe
    ('https://ailleurs.test/\u202e1W/gro.xelanepo//:sptth', 'ailleurs.test/%E2%80%AE1W/gro.xelanepo//:sptth'),   # l'écriture retournée
    ('https://openalex.org.' + 'a' * 60 + '.ailleurs.test/' + 'b' * 90, '…' + 'a' * 35 + '.ailleurs.test/' + 'b' * 48 + '…'),
    *((x, None) for x in ('https://openalex.org@ailleurs.test/W1', 'https://openalex.org\u2215W1:x@ailleurs.test/', 'http://127.0.0.1:8787/', 'http://2130706433/', 'http://0x7f.1/', 'http://[::1]/',
                          'http://localhost/a', 'http://box.lan/', 'http://routeur/', 'javascript:alert(1)', 'https://', 'rien'))])
def test_un_lien_dit_ou_il_mene(js, adresse, court):
    vue = js("return P.charger(D, ['espace.js']).Cosmos.adresseMontree(E);", adresse)
    assert (vue and vue['court']) == court and (vue is None or vue['entier'].isascii())


def test_les_noms_de_la_maison_sont_ceux_du_lanceur(js):
    """La carte et le lanceur (_DU_WEB, droits.py) ont la même règle : un nom ajouté d'un côté seulement fait échouer cet essai."""
    def liste(*fichier):
        with open(os.path.join(COSMOS, *fichier), encoding='utf-8') as f:
            t = f.read()
        return t[t.index('local|localhost'):].split(')', 1)[0].split('|')
    noms = liste('lanceur', 'droits.py')
    assert len(noms) == 10 and liste('espace.js') == noms
    vues = js("const C = P.charger(D, ['espace.js']).Cosmos; return E.flatMap((n) => ['https://box.' + n + '/a', 'https://a.box.' + n.toUpperCase() + './', 'https://' + n + '.org/'].map((u) => !!C.adresseMontree(u)));", noms)
    assert vues == [False, False, True] * 10


def test_adresse_trompeuse_dans_une_fiche(js):
    """Une adresse à qui l'on ne peut pas se fier est écrite, pas cliquable."""
    r = js('''const J = P.tuiles(D, [{ x: 32000, y: 3300, z: 5300, d: 17000, id: 1, texte: ['T', '', '', '', '', '', '', '', E, 'i'].join('\\t') }],
          { cle: 'sujets', infos: { champs: ['nom', 'sous', 'resume', 'methode', 'lien', 'porteur', 'date', 'niche', 'sources', 'id'] } });
        const p = await P.ouvrir(D, { adresse: '#fige=1&sel=sujets.' + J.cellules[0][0] + '.0', reponse: J.servir }); await p.images(2); await P.dort(20); const f = p.el('#fiche');
        return [f.querySelectorAll('a').map((a) => a.textContent), f.textContent.includes('https://openalex.org@ailleurs.test/W1'), p.erreurs];''', 'https://openalex.org@ailleurs.test/W1 https://\u043epenalex.org/W2')
    assert r == [['xn--penalex-8ig.org/W2'], True, []]


def test_reponse_du_moteur_en_retard(js):
    """Une réponse du moteur arrivée en retard ne remplace pas le centre choisi depuis."""
    r = js('''const b64 = (n) => Buffer.from(Int8Array.from({ length: 48 }, (_, i) => i % n)).toString('base64');
        const J = P.tuiles(D, voisins(40), { centres: { noms: ['Beta'], genres: [2], cats: [0], codes: b64(7) } });
        const p = await P.ouvrir(D, { adresse: '#fige=1&centre=texte:lent', reponse: async (u, o) => { if (u !== 'moteur') return J.servir(u, o); await P.dort(120); return { centre: { nom: 'lent', vecteur: new Array(48).fill(0.1) } }; } });
        await p.images(2); p.el('#centre-q').value = 'beta'; p.el('#centre-q').emettre('input'); await P.dort(20); p.el('#centre-liste').querySelector('button').click();
        const choisi = p.w.cosmos.centre.nom; await P.dort(200); return [choisi, p.w.cosmos.centre.nom];''')
    assert r == ['Beta', 'Beta']


def test_un_mot_sans_fin_se_coupe():
    """Un titre de 1 500 signes sans une espace sortait du panneau de 25 000 pixels. La règle est lue ici ; ce qu'elle fait se mesure dans un vrai navigateur (scrollWidth de #fiche)."""
    with open(os.path.join(COSMOS, 'style.css'), encoding='utf-8') as f:
        css = f.read()
    regle = next(x for x in css.split('\n') if 'overflow-wrap: anywhere' in x and x.startswith('#fiche h2'))
    assert all(x in regle for x in ('#fiche p', '#problemes', '#bulle')) and '\n#fiche { padding: 14px 16px 0; overflow: hidden auto;' in css


def test_numero_des_lieux(js):
    """Un lieu derrière l'œil n'est pas dessiné, mais ne décale pas le numéro des suivants."""
    r = js('''const J = P.tuiles(D, voisins(40)), p = await P.ouvrir(D, { adresse: '#fige=1&az=0&el=0&dist=0.3&lieux=0,0,1,0.5;0,0,-1,0.5', reponse: J.servir }); await p.images(2);
        return [...new Set(p.el('#calque').getContext().ecrits.map((t) => t[0]).filter((t) => /^\\d$/.test(t)))];''')
    assert r == ['2']                                            # le lieu 1 est derrière l'œil

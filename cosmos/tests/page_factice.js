// page_factice.js — fait tourner la page du cosmos dans node, sans navigateur ni carte graphique (sert à test_page.py).
//   charger(dossier, fichiers, extra)  scripts classiques de la page dans un contexte vm ; rend l'objet window
//   tuiles(points, plus)               petit jeu de tuiles (enregistrements de 48 octets) et son serveur : { fichiers, servir }
//   ouvrir(dossier, { adresse, reponse })  la page entière : { w, el, images(n), dort(ms), avertis, erreurs, demandes, corps }
//   nuanceurs(dossier)                 textes GLSL tels que rendu.js les envoie, et tampons remplis par creerCouche
'use strict';
const vm = require('vm'), fs = require('fs'), path = require('path');
const dort = (ms) => new Promise((r) => setTimeout(r, ms));

function charger(dossier, fichiers, extra) {
  const w = Object.assign({ console, URL, TextDecoder, setTimeout, clearTimeout, performance }, extra || {});
  w.window = w;
  vm.createContext(w);
  w.lire = (f) => vm.runInContext(fs.readFileSync(path.join(dossier, f), 'utf8'), w, { filename: f });
  fichiers.forEach(w.lire);
  return w;
}

// points : [{ x, y, z, d, id, cat, type, an, ex, code, texte, cel }] ; cel : numéro de cellule imposé (sinon calculé)
function tuiles(dossier, points, plus) {
  const C = charger(dossier, ['espace.js']).Cosmos, parCel = new Map(), cellules = [], pts = [], base = [], textes = [], idx = [];
  for (const p of points) { const c = p.cel === undefined ? C.cellule(p.x / 32767, p.y / 32767, p.z / 32767, p.d / 65535) : p.cel; if (!parCel.has(c)) parCel.set(c, []); parCel.get(c).push(p); }
  let pos = 0;
  for (const num of [...parCel.keys()].sort((a, b) => a - b)) {
    let rel = 0;
    cellules.push([num, parCel.get(num).length, pos]);
    parCel.get(num).forEach((p, j) => {
      const b = Buffer.alloc(48), t = Buffer.from(p.texte === undefined ? 'Titre ' + p.id + '\t0\t0' : p.texte);
      b.writeInt16LE(p.x, 0); b.writeInt16LE(p.y, 2); b.writeInt16LE(p.z, 4); b.writeUInt16LE(p.d, 6); b.writeUInt32LE(p.id, 8);
      b[12] = p.cat || 0; b[13] = p.type || 0; b[14] = p.an || 0; b[15] = p.ex || 0;
      for (let k = 0; k < 32; k++) b.writeInt8((p.code || [])[k] || 0, 16 + k);
      pts.push(b); if (j < 16) base.push(b);
      idx.push(rel); rel += t.length; textes.push(t);
    });
    idx.push(rel); pos += rel;
  }
  plus = plus || {};
  const cle = plus.cle || 'oa', d = 'tuiles/' + cle + '/';
  const fichiers = {
    'tuiles/carte.json': { titre: 'ESSAI', sous_titre: '', centre: 'Origine', aplatissement: 0.36, echelle: new Array(48).fill(0.004),
      constellations: ['energie', 'finance', 'formel', 'ia', 'matiere', 'terre', 'vivant', 'humain'].map((c) => ({ cle: c, nom: c, couleur: '#338ced' })),
      couches: [{ cle, par_constellation: [0, 0, 0, 0, 0, 0, 0, 0] }] },
    [d + 'cellules.json']: Object.assign({ nom: 'Publications', n: points.length, base: 16, champs: ['titre', 'theme', 'citations'], types: ['article'], themes: ['', 'Un thème'], octets: 48, code: 32, cellules }, plus.infos),
    [d + 'base.bin']: Buffer.concat(base), [d + 'points.bin']: Buffer.concat(pts), [d + 'textes.bin']: Buffer.concat(textes), [d + 'textes_idx.bin']: Buffer.from(Uint32Array.from(idx).buffer),
    'tuiles/etiquettes.json': [], 'tuiles/centres.json': plus.centres };
  const servir = (u, o) => {                                   // comme serveur.py : fichier entier, plage, lecture groupée
    const c = fichiers[u];
    if (c === undefined) return undefined;
    if (o.method === 'POST') return Buffer.concat(o.body.split(',').map((p) => { const [a, b] = p.split('-').map(Number); return c.subarray(a, b); }));
    const r = o.headers && /bytes=(\d+)-(\d+)/.exec(o.headers.Range || '');
    return r ? { statut: 206, corps: c.subarray(+r[1], +r[2] + 1) } : c;
  };
  return { fichiers, servir, cellules };
}

// fetch dont la réponse est une valeur (JSON ou octets), { statut, corps }, ou undefined (404)
const faux_fetch = (reponse, demandes) => async (u, o) => {
  demandes.push([u, o || {}]);
  let r = await reponse(u, o || {});
  if (r === undefined) r = { statut: 404, corps: '<html>absent</html>' };
  if (r.statut === undefined) r = { statut: 200, corps: r };
  const c = r.corps, b = c instanceof Uint8Array ? c : Buffer.from(typeof c === 'string' ? c : JSON.stringify(c));
  return { ok: r.statut >= 200 && r.statut < 300, status: r.statut, json: async () => JSON.parse(Buffer.from(b).toString()), arrayBuffer: async () => b.buffer.slice(b.byteOffset, b.byteOffset + b.length) };
};
const faux_rendu = () => ({ K: 32, hdr: true, taille_max: 64, init: () => true, creerCouche() {}, cellules() {}, ecrire() {}, lignes() {}, dessiner() {}, lumiere: () => 1, memoire: () => 0 });

class Element {
  constructor(balise) { this.balise = balise; this.enfants = []; this.dataset = {}; this.style = {}; this.attributs = {}; this.ecoutes = {}; this.hidden = false; this.texte = ''; this.value = ''; this.className = '';
    const s = new Set(); this.classList = { add: (c) => s.add(c), remove: (c) => s.delete(c), toggle: (c, v) => ((v === undefined ? !s.has(c) : v) ? s.add(c) : s.delete(c)) }; }
  get textContent() { return this.texte + this.enfants.map((e) => (typeof e === 'string' ? e : e.textContent)).join(''); }
  set textContent(t) { this.texte = String(t); this.enfants = []; }
  set innerHTML(t) { throw new Error('innerHTML interdit'); }
  append(...e) { for (const x of e) { if (x instanceof Element) x.parentNode = this; this.enfants.push(x); } }
  appendChild(e) { this.append(e); return e; }
  replaceChildren(...e) { this.texte = ''; this.enfants = []; this.append(...e); }
  addEventListener(n, f) { (this.ecoutes[n] = this.ecoutes[n] || []).push(f); }
  emettre(n, ev) { for (const f of this.ecoutes[n] || []) f(Object.assign({ stopPropagation() {}, preventDefault() {} }, ev)); }
  setAttribute(n, v) { this.attributs[n] = v; }
  getBoundingClientRect() { return { left: 0, top: 0, width: 10, height: 10 }; }
  setPointerCapture() {} blur() {} click() { this.onclick(); }
  tous(garde) { const r = [], v = (e) => { for (const x of e.enfants) if (x instanceof Element) { if (garde(x)) r.push(x); v(x); } }; v(this); return r; }
  querySelectorAll(s) { return this.tous(s[0] === '.' ? (x) => x.className.split(' ').includes(s.slice(1)) : (x) => x.balise === s); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  getContext() {                                               // garde les textes écrits par calque.js
    if (!this.ctx) this.ctx = new Proxy({ ecrits: [] }, { get: (o, n) => (n in o ? o[n] : n === 'measureText' ? (t) => ({ width: t.length * 6 }) : n === 'fillText' ? (...a) => o.ecrits.push(a)
      : n === 'createLinearGradient' ? () => ({ addColorStop() {} }) : () => {}), set: (o, n, v) => { o[n] = v; return true; } });
    return this.ctx;
  }
}

async function ouvrir(dossier, { adresse = '', reponse }) {
  const parId = {}, ecoutes = {}, avertis = [], erreurs = [], demandes = [], corps = new Element('body');
  const caches = ['#alerte', '#charge', '#fiche', '#bulle', '#centre-origine', '#centre-liste', '#centre-message', '#tout'];   // « hidden » dans index.html
  const el = (s) => { if (!parId[s]) { parId[s] = new Element(s); parId[s].hidden = caches.includes(s); } return parId[s]; };
  let horloge = 1000, file = [];
  const w = charger(dossier, ['espace.js'], { console: { warn: (m) => avertis.push(m) }, URLSearchParams, Intl, atob, btoa, innerWidth: 1600, innerHeight: 900, devicePixelRatio: 1, performance: { now: () => horloge },
    document: { body: corps, createElement: (b) => new Element(b), querySelector: el, querySelectorAll: (s) => { const m = /^(#[\w-]+) (\w+)$/.exec(s); return m ? el(m[1]).querySelectorAll(m[2]) : [el('#titre')]; } },
    location: { protocol: 'http:', search: '', hash: adresse }, history: { replaceState: (a, b, u) => { w.adresse = u; } },
    addEventListener: (n, f) => { (ecoutes[n] = ecoutes[n] || []).push(f); }, requestAnimationFrame: (f) => file.push(f), fetch: faux_fetch(reponse, demandes) });
  process.on('unhandledRejection', (e) => { erreurs.push(String(e && e.message || e)); for (const f of ecoutes.unhandledrejection || []) f({ reason: e }); });
  w.Cosmos.rendu = faux_rendu();
  for (const f of ['couches.js', 'calque.js', 'interface.js']) w.lire(f);
  const images = async (n, pas) => { for (let i = 0; i < n; i++) { horloge += pas || 16; const a = file; file = []; for (const f of a) f(horloge); await dort(0); } };
  for (let i = 0; i < 100 && !w.cosmos && corps.dataset.etat !== 'erreur'; i++) await dort(2);
  return { w, el, images, dort, avertis, erreurs, demandes, corps };
}

// Couche seule, sans page
function couche(dossier, jeu, reponse, capacite) {
  const demandes = [], avertis = [], w = charger(dossier, ['espace.js'], { fetch: faux_fetch(reponse || jeu.servir, demandes), console: { warn: (m) => avertis.push(m) } }), b = jeu.fichiers['tuiles/oa/base.bin'];
  w.Cosmos.rendu = faux_rendu();
  w.lire('couches.js');
  const k = new w.Cosmos.Couche('oa', jeu.fichiers['tuiles/oa/cellules.json'], b.buffer.slice(b.byteOffset, b.byteOffset + b.length), capacite === undefined ? 1e6 : capacite, 'tuiles/oa/');
  return { k, C: w.Cosmos, demandes, avertis };
}

function nuanceurs(dossier) {
  const sources = [], tampons = [];
  const gl = new Proxy({}, { get: (o, n) => (n === 'shaderSource' ? (s, t) => sources.push(t) : n === 'bufferData' ? (c, d) => tampons.push(d) : n === 'getProgramParameter' ? (p, q) => (q === 'ACTIVE_UNIFORMS' ? 0 : true)
    : n === 'getParameter' ? () => [1, 64] : /^[A-Z_0-9]+$/.test(n) ? n : () => ({})) });
  const w = charger(dossier, ['espace.js', 'rendu.js']);
  w.Cosmos.rendu.init({ getContext: () => gl });
  return { sources, tampons, rendu: w.Cosmos.rendu, C: w.Cosmos };
}

module.exports = { charger, tuiles, ouvrir, couche, nuanceurs, dort };

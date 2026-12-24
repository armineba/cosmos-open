// interface.js — état de la vue, commandes, panneaux, boucle d'affichage.
// Toute la vue se règle par l'adresse (après le #), ce qui permet de mettre en scène n'importe quel écran :
//   e=-60        curseur d'expansion, de -100 à 100
//   az=35 el=28  angles de la caméra en degrés ; dist=2.7 éloignement, en rayons du cosmos tel qu'il est déformé
//                (le cadrage suit donc le curseur : rapprocher le lointain grossit le proche, comme une loupe)
//   cat=energie,finance   constellations affichées
//   sans=oa      couches masquées (sujets, moissons, oa)
//   sel=oa.51234.7   point sélectionné : couche . numéro de cellule . rang ; vise=1 : la caméra le prend pour cible
//   vers=x,y,z,d     la caméra prend pour cible un lieu donné par sa direction et sa distance au centre
//   lieux=x,y,z,d;x,y,z,d;…   lieux à entourer d'un cercle (ce que rend cosmos/moteur.py : « direction » et « d »)
//                vers et lieux sont toujours écrits avec la distance au centre D'ORIGINE (celle du moteur) ; avec un
//                autre centre, la page retrouve le point (même direction, même distance d'origine) dans sa cellule
//                et le place d'après son code (à défaut : d'après le code moyen de la cellule)
//   centre=…     le centre de la carte (absent : « Finance · Énergie · Maths », distances stockées) :
//                  code de 48 (ou 32) octets en base64url, avec cnom=nom affiché — c'est ce que la page écrit ;
//                  nom:Texte  un champ, sous-champ, thème ou sujet de centres.json (nom exact, sinon début du nom) ;
//                  oa.51234.7 un point (couche . cellule . rang) ; texte:…  texte libre lu par le moteur (service requis) ;
//                  origine    le centre d'origine recalculé par les codes (pour juger la méthode)
//                Quand le centre change, la caméra tourne pour voir le soleil dans l'axe du centre (Cosmos.axeCentre) ;
//                le retour à l'origine ramène la vue d'avant. Avec az= dans l'adresse, la vue de l'adresse est gardée.
//   prob=prob-…      la problématique du wiki à lire (problematiques.js) ; problemes=0 : liste repliée, liens non dessinés
//   fige=1      ni rotation ni transition (pour les captures)
(async function (C) {
  'use strict';
  const $ = (s) => document.querySelector(s);
  const alerte = (m) => { const a = $('#alerte'); a.textContent = m; a.hidden = false; document.body.dataset.etat = 'erreur'; };
  window.addEventListener('error', (ev) => alerte('Erreur : ' + ev.message + ' (' + String(ev.filename).split('/').pop() + ':' + ev.lineno + ')'));
  window.addEventListener('unhandledrejection', (ev) => alerte('Erreur : ' + (ev.reason && ev.reason.message || ev.reason)));

  // Ouverte par le lanceur, cette fenêtre n'a pas de quoi prévenir d'un faux site : un lien vers le web part dans le navigateur habituel de la personne (lanceur.py, « dehors »)
  if (/^\/carte\//.test(location.pathname || '')) for (const genre of ['click', 'auxclick']) document.addEventListener(genre, (ev) => {
    const a = ev.button < 2 && ev.target.closest && ev.target.closest('a[href]');
    if (!a || a.origin === location.origin) return;
    ev.preventDefault();
    fetch('dehors', { method: 'POST', body: a.href }).then((r) => { if (!r.ok) a.replaceWith(a.textContent + ' (adresse refusée)'); });
  });

  // ------------------------------------------------------------------ réglages d'affichage
  const mobile = Math.min(innerWidth, innerHeight) < 600;
  const ANNEAUX = [0.25, 0.5, 0.75, 1], PAS_ANNEAU = 160, VUE0 = { az: 35, el: 28, dist: 2.7 };
  // Par couche : capacite = points de détail que la carte graphique peut garder (la part réellement utilisée s'ajuste
  // seule à la vitesse d'affichage, voir « part ») ; energie = lumière d'une cellule d'un seul point ;
  // contraste = la lumière d'une cellule vaut (nombre de points) puissance contraste ; plancher = éclat minimal d'un point
  // vu de près ; gras = taille relative ; min / etoile = diamètres en pixels (etoile : point d'une cellule entièrement chargée).
  // Points de 48 octets (code compris) : oa 6 M sur ordinateur = 288 Mo, 1,5 M sur téléphone = 72 Mo (plus la base,
  // 1,17 M points = 56 Mo). Mesuré sur une carte graphique ordinaire, partagée : la part ne dépasse pas ~4,4 M points oa chargés.
  const ASPECT = {
    sujets: { capacite: 200000, energie: 60, contraste: 0.5, plancher: 0.9, gras: 1.6, min: 3.4, etoile: 13 },
    moissons: { capacite: mobile ? 600000 : 2400000, energie: 40, contraste: 0.5, plancher: 0.6, gras: 1.7, min: 2.6, etoile: 11 },
    oa: { capacite: mobile ? 1500000 : 6000000, energie: 2, contraste: 0.5, plancher: 0.3, gras: 1.8, min: 2.2, etoile: 9 },
  };
  const TAILLE_MAX = 44;                                       // diamètre maximal d'un point qui en représente beaucoup d'autres
  const PX_PAR_POINT = mobile ? 40 : 14;                       // surface d'écran visée par point chargé, en pixels carrés
  const REF = 420;                                             // échelle où la lumière est réglée (pixels par unité d'espace) : la clarté
                                                               // d'une zone ne dépend ainsi ni de la taille de l'écran ni du zoom
  const CIBLE = 2.5;                                           // lumière moyenne d'une image au-delà de laquelle l'exposition baisse
  const FONDU = 1.3;                                           // en s'approchant, la lueur d'ensemble baisse : zoom puissance -FONDU
  // part : part de la capacité réellement utilisée. Elle monte tant que l'affichage reste fluide et baisse dès qu'il
  // ralentit : chaque machine (téléphone, grosse carte graphique) affiche ainsi ce qu'elle peut tenir.
  // Durée d'image retenue : la médiane des dernières (ni la plus courte — une carte graphique en retard rend des images
  // par à-coups, une courte puis une très longue, mesuré sous un autre centre —, ni les à-coups de chargement).
  let part = mobile ? 0.25 : 0.4, durees = [];

  // ------------------------------------------------------------------ données
  const lireJson = async (adresse, defaut) => {
    const r = await fetch(adresse);
    if (!r.ok) { if (defaut !== undefined) return defaut; throw new Error('fichier absent : ' + adresse + '. Depuis le dossier du dépôt, lancer « python cosmos/serveur.py --ouvrir » : la page s\'ouvre même sans les données de la carte. Détails : cosmos/VITRINE.md'); }
    return r.json();
  };
  if (location.protocol === 'file:') { alerte('Cette page ne s\'ouvre pas en double-cliquant : lancer « python cosmos/serveur.py --ouvrir » depuis le dossier du dépôt.'); return; }
  const ciel = $('#ciel'), calque = $('#calque');
  const en3d = C.rendu.init(ciel);
  C.calque.init(calque);
  const D = await lireJson('tuiles/carte.json');                // D.vide : machine sans les publications (serveur.py, carte_vide) — les problématiques seules
  if (!en3d && !D.vide) { alerte('Ce navigateur ne sait pas afficher la 3D (WebGL 2 manquant).'); return; }
  if (!en3d) C.rendu = Object.assign({}, C.rendu, { lignes: () => {}, dessiner: () => {} });   // liens et noms sont dessinés par calque.js, en 2D
  const K = D.aplatissement;
  const teintes = D.constellations.map((c) => (/^#[0-9a-f]{6}$/i.test(c.couleur) ? c.couleur : '#9aa6c0'));   // une couleur, jamais autre chose : « url(…) » ferait partir une demande
  const teintesGl = new Float32Array(24);
  teintes.forEach((t, j) => { const h = parseInt(t.slice(1), 16); teintesGl.set([(h >> 16) / 255, ((h >> 8) & 255) / 255, (h & 255) / 255], j * 3); });
  const couches = [];
  for (const c of D.couches) {
    const infos = await lireJson('tuiles/' + c.cle + '/cellules.json'), base = await C.lireBase(infos, 'tuiles/' + c.cle + '/');
    const couche = new C.Couche(c.cle, infos, base, ASPECT[c.cle].capacite, 'tuiles/' + c.cle + '/');
    couche.parConstellation = c.par_constellation;
    couches.push(couche);
  }
  const etiquettes = D.vide ? [] : await lireJson('tuiles/etiquettes.json', []);
  for (const r of etiquettes) if (r.code) r.code = Float32Array.from(r.code);
  const coucheDe = (cle) => couches.find((c) => c.cle === cle);

  // ------------------------------------------------------------------ centre réglable (méthode : espace.js, tuiles.py)
  // La table ressemblance -> distance est calée sur la plus grande couche qui porte des codes ; les quantiles des
  // distances d'origine sont pris une fois pour toutes sur ses points de base (pondérés par les points qu'ils représentent).
  const ORIGINE = { origine: true };
  const repere = couches.filter((c) => c.K).sort((a, b) => b.n - a.n)[0] || null;
  let qOrigine = null;
  if (repere && D.echelle && D.echelle.length) {
    const pas = Math.max(1, Math.floor(repere.nBase / 300000)), nb = Math.floor(repere.nBase / pas);
    const dv = new Float32Array(nb), pv = new Float32Array(nb);
    for (let j = 0; j < nb; j++) { dv[j] = repere.dBase[j * pas]; pv[j] = repere.poidsBase[j * pas]; }
    qOrigine = C.quantiles(dv, pv, 1024);
  }
  const centreEtat = { a: ORIGINE, b: ORIGINE, t: 1, u: 1, debut: 0 };   // ce que dessine rendu.js ; u : avancée brute
  const centre = { nom: D.centre, code: null, attente: 0, tour: 0 };   // centre choisi (code null : celui d'origine) ; tour : numéro du
                                                               // dernier choix, pour qu'une réponse en retard n'en remplace pas un plus récent
  const DUREE_CENTRE = 650;                                     // transition, en millisecondes
  const distanceVisee = (p) => (centreEtat.b.origine || !p.code ? p.d : C.versDistance(C.ressemblance(p.code, 0, centreEtat.b.poids), centreEtat.b.table));

  const NB = new Intl.NumberFormat('fr-FR');
  const dec = (x, c) => x.toLocaleString('fr-FR', { minimumFractionDigits: c, maximumFractionDigits: c });
  const borne = (x, a, b) => Math.min(b, Math.max(a, x));
  const el = (balise, classe, texte) => { const e = document.createElement(balise); if (classe) e.className = classe; if (texte != null) e.textContent = texte; return e; };
  const pastille = (j) => { const p = el('span', 'pastille'); p.style.background = teintes[j]; p.style.color = teintes[j]; return p; };

  // ------------------------------------------------------------------ état
  const vue = { e: 0, eVoulu: 0, az: 0, el: 0, dist: 2.7, distVoulue: 2.7, cible: [0, 0, 0], cibleVoulue: [0, 0, 0],
    angle: 0.75, monte: 0, monteVoulu: 0, recul: 1, reculVoulu: 1, tourne: true, fige: false, vise: false, vers: null, lieux: [], pivot: null };   // vers, lieux : { dx, dy, dz, d }
  const choix = { cats: new Set(), sel: null, survol: null };    // sel et survol : { couche, i, r, p }
  let cam = null, sale = true, enMain = false, dpr = 1, zonesPrises = [], pb = null;   // pb : les problématiques du wiki, si elles sont là
  const masque = () => { let m = 0; for (let j = 0; j < 8; j++) if (!choix.cats.size || choix.cats.has(j)) m |= 1 << j; return m; };

  function lireAdresse() {
    const p = new URLSearchParams(location.search.slice(1) + '&' + location.hash.slice(1));
    const nb = (cle, defaut) => (p.has(cle) && p.get(cle) !== '' && isFinite(+p.get(cle)) ? +p.get(cle) : defaut);
    vue.e = vue.eVoulu = borne(nb('e', 0), -100, 100) / 100;
    vue.az = nb('az', VUE0.az) * Math.PI / 180;
    vue.el = borne(nb('el', VUE0.el), -85, 85) * Math.PI / 180;
    vue.dist = vue.distVoulue = borne(nb('dist', VUE0.dist), 0.003, 90);
    vue.fige = p.get('fige') === '1';
    vue.tourne = !vue.fige && p.get('tourne') !== '0';
    vue.vise = p.get('vise') === '1';
    const quad = (texte) => { const v = (texte || '').split(',').map(Number); return v.length === 4 && v.every(isFinite) ? { dx: v[0], dy: v[1], dz: v[2], d: borne(v[3], 0, 1) } : null; };
    vue.vers = quad(p.get('vers'));
    vue.lieux = (p.get('lieux') || '').split(';').slice(0, 400).map(quad).filter(Boolean);
    if (vue.vers) vue.cible = lieu(vue.vers, vue.e);
    vue.cibleVoulue = vue.cible.slice();
    choix.cats.clear();
    for (const cle of (p.get('cat') || '').split(',')) { const j = D.constellations.findIndex((c) => c.cle === cle); if (j >= 0) choix.cats.add(j); }
    const sans = (p.get('sans') || '').split(',');
    for (const c of couches) c.visible = !sans.includes(c.cle);
    return { sel: p.get('sel'), prob: p.get('prob') || '', problemes: p.get('problemes') !== '0', centre: p.get('centre') || '', cnom: p.get('cnom') || '', azDonne: p.has('az') };
  }

  let minuterie = 0;
  function ecrireAdresse() {
    clearTimeout(minuterie);
    minuterie = setTimeout(() => {
      const p = new URLSearchParams();
      const e = Math.round(vue.eVoulu * 100);
      if (e) p.set('e', e);
      p.set('az', Math.round(((vue.az * 180 / Math.PI) % 360 + 360) % 360));
      p.set('el', Math.round(vue.el * 180 / Math.PI));
      p.set('dist', +vue.distVoulue.toPrecision(4));
      if (choix.cats.size) p.set('cat', [...choix.cats].map((j) => D.constellations[j].cle).join(','));
      const sans = couches.filter((c) => !c.visible).map((c) => c.cle);
      if (sans.length) p.set('sans', sans.join(','));
      if (choix.sel) p.set('sel', choix.sel.couche.cle + '.' + choix.sel.couche.num[choix.sel.i] + '.' + choix.sel.r);
      if (vue.vise) p.set('vise', 1);
      const quad = (q) => [q.dx, q.dy, q.dz, q.d].map((v) => +v.toFixed(4)).join(',');
      if (vue.vers) p.set('vers', quad(vue.vers));
      if (vue.lieux.length) p.set('lieux', vue.lieux.map(quad).join(';'));
      if (centre.code) { p.set('centre', versB64(centre.code)); p.set('cnom', centre.nom); }
      if (pb) pb.adresse(p);
      if (vue.fige) p.set('fige', 1);
      try { history.replaceState(null, '', '#' + p.toString()); } catch (err) { /* sans gravité */ }
    }, 350);
  }

  // ------------------------------------------------------------------ espace
  const lieu = (p, e) => C.positionPoint(p.dx, p.dy, p.dz, p.d, p.code || null, 0, centreEtat, e, K, [0, 0, 0], 0);
  // Mise au point : au cadrage d'ensemble tout est éclairé ; en s'approchant, seule une tranche de profondeur autour de
  // la cible le reste (sinon ce qui est devant et derrière noie ce qu'on regarde). Rend { foyer, tranche } : profondeur
  // de la cible et épaisseur de la tranche, jamais plus mince que le cœur du cosmos.
  const miseAuPoint = () => {
    const foyer = vue.dist * etendue(vue.e), n = 2.4 * Math.log(Math.max(1, VUE0.dist / vue.dist / 1.15));
    return { foyer, tranche: n > 0 ? Math.max(foyer / Math.sqrt(n), 2.4 * C.R0) : 1e9 };
  };
  const etendue = (e) => (C.R0 + C.rayon(1, e)) / (C.R0 + 1);    // rayon du cosmos déformé, rapporté à son rayon mesuré

  function anneaux() {
    const s = new Float32Array(ANNEAUX.length * PAS_ANNEAU * 3);
    ANNEAUX.forEach((d, a) => {
      const r = C.R0 + C.rayon(d, vue.e);
      for (let i = 0; i < PAS_ANNEAU; i++) { const t = i / PAS_ANNEAU * 6.283185, j = (a * PAS_ANNEAU + i) * 3; s[j] = Math.cos(t) * r; s[j + 2] = Math.sin(t) * r; }
    });
    C.rendu.lignes(s);
    suivreCible();
  }

  function suivreCible() {                                     // la cible de la caméra suit le point visé (déformation, centre)
    if (vue.vise && choix.sel) vue.cibleVoulue = lieu(choix.sel.p, vue.e);
    else if (vue.vers) vue.cibleVoulue = lieu(vue.vers, vue.e);
  }

  // ------------------------------------------------------------------ centre : choix, transition, liste des centres
  const versB64 = (code) => btoa(String.fromCharCode(...new Uint8Array(code.buffer, code.byteOffset, code.length)))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  const deB64 = (t) => { try { const s = atob(t.replace(/-/g, '+').replace(/_/g, '/')); return Int8Array.from(s, (c) => (c.charCodeAt(0) << 24) >> 24); } catch (err) { return null; } };
  const GENRES = ['champ', 'sous-champ', 'thème', 'sujet rédigé'];
  const messageCentre = (m) => { const p = $('#centre-message'); p.textContent = m; p.hidden = !m; zones(); };

  function preparerCentre(code) {
    const poids = C.poidsCentre(code, D.echelle, C.rendu.K), r = repere.ressemblancesBase(poids);
    const table = C.calerTable(r, repere.poidsBase, qOrigine);
    return { origine: false, poids, table, rRepere: r, axe: C.axeCentre(repere.dirBase, repere.T / 2, r, repere.poidsBase, PART_AXE) };
  }

  // ---- Pivot : la caméra tourne (en même temps que les distances glissent) pour voir le soleil dans l'axe du centre.
  // Vus de face, les points proches du centre — tous du côté de son domaine — entourent le soleil au lieu de faire une
  // comète de côté. La vue d'avant le premier changement est gardée : le retour à l'origine la ramène.
  const PART_AXE = 0.003;                                       // axe : direction moyenne des 0,3 % de publications les plus proches
  let vueAvantCentre = null;                                    // { az, el, dist } quittée au premier changement de centre
  function pivoter(az, el, dist) {
    let daz = (az - vue.az) % (2 * Math.PI);                    // le plus court chemin
    if (daz > Math.PI) daz -= 2 * Math.PI; else if (daz < -Math.PI) daz += 2 * Math.PI;
    if (vue.fige) { vue.az += daz; vue.el = el; if (dist) vue.dist = vue.distVoulue = dist; vue.pivot = null; return; }
    vue.pivot = { az0: vue.az, el0: vue.el, daz, el1: el, debut: performance.now() };
    if (dist) vue.distVoulue = dist;
    vue.tourne = false; $('#tourner').setAttribute('aria-pressed', 'false');   // la rotation éloignerait de l'axe
  }
  function pivoterVersAxe(c) {
    if (!c || !c.axe) return;
    const a = C.anglesVers(c.axe, K);
    pivoter(a.az, borne(a.el, -1.48, 1.48));
  }

  // Change le centre : c = { nom, code } (code : Int8Array de 48 ou 32 octets, même pas que le moteur) ; null : centre d'origine.
  // Rien n'est relu : chaque point porte son code, la carte graphique recalcule sa distance à l'image suivante.
  // garderVue : la caméra ne tourne pas (vue donnée par l'adresse).
  function centrer(c, garderVue) {
    if (c && !qOrigine) { messageCentre('Ces tuiles n\'ont pas de codes de sens : le centre ne peut pas changer (lancer cosmos/tuiles.py codes).'); return; }
    centre.tour++;
    const t0 = performance.now(), nouveau = c ? preparerCentre(c.code) : ORIGINE;
    centre.ms = Math.round(performance.now() - t0);              // temps de calcul (mesuré par verifier.js)
    centreEtat.a = centreEtat.t >= 0.5 ? centreEtat.b : centreEtat.a;   // transition en cours : on part du plus proche
    centreEtat.b = nouveau;
    centreEtat.u = centreEtat.t = vue.fige ? 1 : 0;
    centreEtat.debut = performance.now();
    if (vue.fige) centreEtat.a = nouveau;
    if (c && !centre.code && !vueAvantCentre) vueAvantCentre = { az: vue.az, el: vue.el, dist: vue.distVoulue };
    if (!garderVue) {
      if (c) pivoterVersAxe(nouveau);
      else if (vueAvantCentre) pivoter(vueAvantCentre.az, vueAvantCentre.el, vueAvantCentre.dist);
    }
    if (!c) vueAvantCentre = null;
    centre.nom = c ? c.nom : D.centre; centre.code = c ? c.code : null;
    for (const k of couches) k.recentrer(nouveau, k === repere ? nouveau.rRepere : null);
    if (nouveau.rRepere) delete nouveau.rRepere;                 // plus utile : la mémoire est rendue
    for (const q of [vue.vers, ...vue.lieux]) if (q && c) resoudreLieu(q);
    messageCentre('');
    afficherCentre();
    if (choix.sel) fiche(choix.sel);
    suivreCible();
    sale = true;
    ecrireAdresse();
  }

  function afficherCentre() {
    $('#centre-nom').textContent = centre.nom;
    $('#centre-nom').title = centre.nom;
    $('#centre-origine').hidden = !centre.code;
    zones();
  }

  // Lieu de l'adresse (direction + distance d'origine) : on retrouve son point pour connaître son code.
  async function resoudreLieu(q) {
    if (q.code || q.enCours) return;
    q.enCours = true; centre.attente++;
    try {
      for (const k of couches) {
        if (!k.K) continue;
        const t = await k.retrouver(q);
        if (t) { q.code = t.p.code; q.exact = true; break; }
      }
      if (!q.code) for (const k of couches) { const c = k.codeMoyen(C.cellule(q.dx, q.dy, q.dz, q.d)); if (c) { q.code = c; q.exact = false; break; } }
    } catch (err) {
      console.warn('lieu introuvable : ' + err.message);
    } finally { q.enCours = false; centre.attente--; suivreCible(); sale = true; }
  }

  // Liste des centres qu'on peut choisir (tuiles.py : centres.json, centres_sujets.json), lue à la première demande.
  let listePromesse = null;
  const simplifier = (t) => t.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  function listeCentres() {
    if (!listePromesse) listePromesse = (async () => {
      const entrees = [];
      let origine = null;
      for (const f of ['centres.json', 'centres_sujets.json']) {
        const j = await lireJson('tuiles/' + f, null);
        if (!j) continue;
        const octets = deB64(j.codes), L = octets.length / j.noms.length;
        j.noms.forEach((nom, i) => entrees.push({ nom, genre: j.genres[i], cat: j.cats[i], code: octets.subarray(i * L, (i + 1) * L), cle: simplifier(nom) }));
        if (j.origine) origine = deB64(j.origine.code);
      }
      return { entrees, origine };
    })();
    return listePromesse;
  }

  function chercherCentres(l, texte, nb) {
    const q = simplifier(texte.trim());
    if (q.length < 2) return [];
    const trouves = [];
    for (const e of l.entrees) {
      const p = e.cle.indexOf(q);
      if (p < 0) continue;
      const note = (p === 0 ? 0 : /[\s(\-',]/.test(e.cle[p - 1]) ? 1 : 2) * 10 + e.genre;   // début du nom, puis début d'un mot
      trouves.push([note, e.nom.length, e]);
    }
    trouves.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    return trouves.slice(0, nb).map((t) => t[2]);
  }

  async function centreDuMoteur(texte, garderVue) {          // texte libre : le service du moteur rend un vecteur
    if (D.extrait) { messageCentre('Un texte libre demande le moteur de la carte complète : ici, choisir un thème, une région ou un sujet dans la liste.'); return; }
    messageCentre('Le moteur lit le texte…');
    centre.attente++;
    const tour = ++centre.tour;
    try {
      const r = await fetch('moteur', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ commande: 'centre', textes: [texte.slice(0, 2000)] }) });
      const j = await r.json().catch(() => ({}));
      if (tour !== centre.tour) return;                          // un autre centre a été choisi pendant la lecture
      if (r.status === 503 || (j && j.eteint)) {
        messageCentre('Service du moteur éteint : le texte libre n\'est pas disponible. Choisir un thème, une région ou un sujet dans la liste, ou « Mettre au centre » sur la fiche d\'un point. (Texte libre : lancer cosmos/moteur.py servir.)');
        return;
      }
      const v = j && j.centre && j.centre.vecteur;
      if (!r.ok || !Array.isArray(v) || v.length !== D.echelle.length || !v.every(Number.isFinite)) {
        messageCentre('Le moteur n\'a pas rendu de centre' + (j && j.erreur ? ' : ' + String(j.erreur).slice(0, 200) : '.'));
        return;
      }
      const code = Int8Array.from(v, (x, i) => Math.max(-127, Math.min(127, Math.round(x / D.echelle[i]))));
      centrer({ nom: String(j.centre.nom || texte).slice(0, 120), code }, garderVue);
    } catch (err) {
      if (tour === centre.tour) messageCentre('Le moteur ne répond pas.');
    } finally { centre.attente--; }
  }

  // Centre demandé par l'adresse (voir en tête). g : garder la vue de l'adresse (az donné), sans pivot.
  async function centreDeLAdresse(spec, cnom, g) {
    if (!spec) return;
    centre.attente++;
    try {
      if (spec === 'origine' || spec.startsWith('nom:')) {
        const l = await listeCentres();
        if (spec === 'origine') { if (l.origine) centrer({ nom: D.centre + ' (par les codes)', code: l.origine }, g); return; }
        const voulu = simplifier(spec.slice(4).trim());
        const e = l.entrees.find((x) => x.cle === voulu) || chercherCentres(l, spec.slice(4), 1)[0];
        if (e) centrer({ nom: e.nom, code: e.code }, g); else messageCentre('Centre introuvable : ' + spec.slice(4, 120));
        return;
      }
      if (spec.startsWith('texte:')) { await centreDuMoteur(spec.slice(6), g); return; }
      const m = spec.match(/^(\w+)\.(\d+)\.(\d+)$/);
      if (m) {
        const k = coucheDe(m[1]), i = k ? k.rangDe.get(+m[2]) : undefined;
        if (i === undefined || +m[3] >= k.dispo[i] || !k.K) { messageCentre('Point introuvable' + (D.extrait ? ' dans cet extrait : ' : ' : ') + spec); return; }
        const p = await k.pointLointain(i, +m[3]);
        const t = await k.texte(i, +m[3]).catch(() => ({}));
        centrer({ nom: titreDe(t), code: p.code }, g);
        return;
      }
      const code = deB64(spec);
      if (code && (code.length === 48 || code.length === C.rendu.K)) centrer({ nom: cnom.slice(0, 120) || 'Centre choisi', code }, g);
      else messageCentre('Centre illisible dans l\'adresse.');
    } finally { centre.attente--; }
  }

  function construireCentre() {
    const q = $('#centre-q'), liste = $('#centre-liste');
    let tour = 0;
    const fermer = () => { liste.hidden = true; liste.replaceChildren(); zones(); };
    const choisirCentre = (e) => { q.value = ''; fermer(); q.blur(); centrer({ nom: e.nom, code: e.code }); };
    const montrer = async () => {
      const texte = q.value.trim(), mon = ++tour;
      if (texte.length < 2) { fermer(); return; }
      const l = await listeCentres();
      if (mon !== tour) return;
      const items = chercherCentres(l, texte, mobile ? 6 : 10).map((e) => {
        const b = el('button'); b.type = 'button';
        b.append(pastille(e.cat), el('span', 'nom', e.nom), el('span', 'genre', GENRES[e.genre] || ''));
        b.onclick = () => choisirCentre(e);
        return el('li', null).appendChild(b).parentNode;
      });
      if (texte.length >= 3 && !D.extrait) {                    // texte libre : lu par le moteur (absent de l'édition légère)
        const b = el('button', 'libre'); b.type = 'button';
        b.append(el('span', 'nom', '« ' + texte.slice(0, 80) + ' »'), el('span', 'genre', 'texte libre · moteur'));
        b.onclick = () => { q.value = ''; fermer(); q.blur(); centreDuMoteur(texte); };
        items.push(el('li', null).appendChild(b).parentNode);
      }
      liste.replaceChildren(...items);
      liste.hidden = !items.length;
      zones();
    };
    q.addEventListener('input', montrer);
    q.addEventListener('focus', () => { listeCentres(); });
    q.addEventListener('keydown', (ev) => {
      ev.stopPropagation();
      if (ev.key === 'Enter') { const b = liste.querySelector('button'); if (b) b.click(); }
      if (ev.key === 'Escape') { q.value = ''; fermer(); q.blur(); }
    });
    $('#centre-origine').onclick = () => centrer(null);
    afficherCentre();
  }

  function lecture() {
    const e = vue.eVoulu, pct = (x) => (x >= 0.995 ? '100' : dec(x * 100, x < 0.1 ? 1 : 0)) + ' %';
    const proche = C.rayon(0.1, e) / 0.1, loin = C.rayon(1, e);
    $('#zero').style.visibility = Math.abs(e) < 0.005 ? 'hidden' : '';   // rien à remettre : le bouton s'efface sans bouger le reste
    $('#lecture').textContent = Math.abs(e) < 0.005 ? 'telles que mesurées'
      : e < 0 ? 'le lointain à ' + pct(loin) + ' de sa distance · le proche à ' + pct(proche)
        : 'le lointain × ' + dec(loin, 1) + ' · le proche × ' + dec(proche, 2);
    // petite courbe : rayon affiché en fonction de la distance mesurée (pointillé = sans déformation)
    const haut = Math.max(1, loin);
    let tr = '';
    for (let i = 0; i <= 30; i++) { const d = i / 30; tr += (i ? 'L' : 'M') + (2 + 60 * d).toFixed(1) + ' ' + (32 - 30 * C.rayon(d, e) / haut).toFixed(1); }
    $('#courbe-trace').setAttribute('d', tr);
    $('#courbe-droite').setAttribute('d', 'M2 32 L62 ' + (32 - 30 / haut).toFixed(1));
    $('#expansion').value = Math.round(e * 100);
  }

  // ------------------------------------------------------------------ légende : couches et constellations
  function legende() {
    const tout = choix.cats.size === 0;
    $('#legende').classList.toggle('filtre', !tout);
    $('#tout').hidden = tout;
    document.querySelectorAll('#constellations button').forEach((b, j) => {
      b.setAttribute('aria-pressed', String(choix.cats.has(j)));
      let nb = 0;
      for (const c of couches) if (c.visible) nb += c.parConstellation[j];
      b.querySelector('.nb').textContent = NB.format(nb);
    });
    document.querySelectorAll('#couches button').forEach((b, k) => b.setAttribute('aria-pressed', String(couches[k].visible)));
    let total = 0;
    for (const c of couches) if (c.visible) total += c.n;
    $('#compte').textContent = NB.format(total) + (D.extrait ? ' publications et sujets représentés' : ' points · chacun est un sujet, une fiche ou une publication');
    sale = true;
    ecrireAdresse();
  }

  // Édition légère : la page dit d'entrée qu'elle montre un extrait, de combien de points, et ce qu'il faut pour tout voir.
  function construireExtrait() {
    const b = $('#extrait');
    if (D.vide) {
      $('#extrait-titre').textContent = 'Les publications ne sont pas sur cette machine';
      $('#extrait-detail').textContent = 'La carte entière en montre 312 millions. Elles ne sont pas dans le dépôt, et ne sont pas distribuées pour l\'instant. Sans elles : ni nuage de '
        + 'points, ni recherche, ni choix du centre. Restent les grands domaines autour de l\'énergie, de la finance et des maths (des repères, pas des sujets), et les sujets '
        + 'vérifiés du wiki quand il y en a. Détails : cosmos/VITRINE.md.';
      $('#compte').hidden = $('#centre').hidden = $('#legende').hidden = true;   // rien à compter, à filtrer ni à mettre au centre
      $('#aide').textContent = 'Glisser : tourner · Molette ou pincer : zoom';
      b.hidden = false; b.open = !mobile;
      b.addEventListener('toggle', zones);
      return;
    }
    if (!D.extrait) return;
    const montres = couches.reduce((s, c) => s + c.nDispo, 0), tous = couches.reduce((s, c) => s + c.n, 0), un = tous / montres;
    $('#extrait-titre').textContent = 'Extrait : ' + NB.format(montres) + ' points sur ' + NB.format(tous);
    $('#extrait-detail').textContent = 'En moyenne, un point affiché en représente ' + NB.format(Math.round(un)) + '. Ils sont tirés au hasard dans chaque région : la forme, les couleurs '
      + 'et les noms des régions sont ceux de la carte entière, mais une publication précise peut manquer. '
      + (D.extrait.fin ?? 'Pour voir tous les points, il faut les tuiles complètes (environ 46 Go) à côté du dépôt ; elles ne sont pas distribuées pour l\'instant.');
    b.hidden = false;
    $('#centre-q').placeholder = 'Thème, région ou sujet…';    // pas de texte libre : il demande le moteur
    b.addEventListener('toggle', zones);
  }

  function construireLegende() {
    const ulc = $('#couches');
    couches.forEach((c) => {
      const b = el('button'); b.type = 'button'; b.title = 'Afficher ou masquer : ' + c.nom;
      b.append(el('span', 'coche'), el('span', 'nom', c.nom), el('span', 'nb', NB.format(c.n)));
      b.onclick = () => { c.visible = !c.visible; legende(); };
      const li = el('li'); li.append(b); ulc.append(li);
    });
    const ul = $('#constellations');
    D.constellations.forEach((c, j) => {
      const b = el('button'); b.type = 'button'; b.title = 'Afficher seulement : ' + c.nom;
      b.append(pastille(j), el('span', 'nom', c.nom), el('span', 'nb', ''));
      b.onclick = () => {
        if (choix.cats.has(j)) choix.cats.delete(j); else choix.cats.add(j);
        if (choix.cats.size === D.constellations.length) choix.cats.clear();
        legende(); zones();
      };
      const li = el('li'); li.append(b); ul.append(li);
    });
    $('#tout').onclick = () => { choix.cats.clear(); legende(); zones(); };
  }

  // ------------------------------------------------------------------ sélection, fiche, bulle
  const genre = (s) => D.constellations[s.p.cat].nom + ' · ' + (s.couche.types[s.p.type] || s.couche.nom);
  const titreDe = (t) => t.nom || t.titre || '(sans titre)';
  const memeLieu = (a, b) => !!a && !!b && a.couche === b.couche && a.i === b.i && a.r === b.r;

  async function fiche(s) {
    const f = $('#fiche');
    f.replaceChildren();
    f.hidden = !s;
    document.body.classList.toggle('fiche-ouverte', !!s);        // style.css : la liste, et les panneaux du haut sur téléphone, lui laissent la place
    zones();
    if (!s) return;
    const tete = el('div', 'tete');
    const fermer = el('button', 'fermer', '×'); fermer.type = 'button'; fermer.title = 'Fermer'; fermer.onclick = () => choisir(null);
    tete.append(pastille(s.p.cat), el('span', 'genre', genre(s)), fermer);
    const titre = el('h2', null, '…');
    const mesure = el('p', 'mesure'), dv = distanceVisee(s.p);
    mesure.append('Distance au centre ', el('b', null, dec(dv, 2)),
      (centre.code ? ' (d\'origine ' + dec(s.p.d, 2) + ')' : '') + ' · ' + s.couche.nom + (s.p.annee ? ' · ' + s.p.annee : ''));
    const jauge = el('div', 'jauge'), marque = el('i'); marque.style.left = (dv * 100).toFixed(1) + '%'; jauge.append(marque);
    const actions = el('div', 'actions');
    const viser = el('button', null, vue.vise ? 'Revenir au centre' : 'Viser ce point'); viser.type = 'button';
    viser.onclick = () => { vue.vise = !vue.vise; if (!vue.vise) vue.cibleVoulue = [0, 0, 0]; anneaux(); fiche(s); sale = true; ecrireAdresse(); };
    actions.append(viser);
    if (s.p.code && qOrigine) {                                 // le code du point suffit : aucun service
      const mettre = el('button', null, 'Mettre au centre'); mettre.type = 'button';
      mettre.title = 'La carte se réorganise autour de ce point : la distance de chaque point dit à quel point il lui ressemble';
      mettre.onclick = () => centrer({ nom: s.titre || genre(s), code: s.p.code });
      actions.append(mettre);
    }
    const corps = el('div', null);
    corps.append(el('p', 'attente', 'Chargement…'));
    f.append(tete, titre, mesure, jauge, actions, corps);

    let t;
    try { t = await s.couche.texte(s.i, s.r); } catch (err) { corps.replaceChildren(el('p', 'attente', 'Texte indisponible.')); return; }
    if (!memeLieu(choix.sel, s)) return;                         // l'utilisateur a choisi autre chose entre-temps
    s.titre = titreDe(t);
    titre.textContent = s.titre;
    corps.replaceChildren();
    const bloc = (nom, texte) => { if (texte) corps.append(el('h3', null, nom), el('p', 'texte', texte)); };
    const lien = (u, libelle) => {
      const vue = /^https?:\/\//i.test(u) && C.adresseMontree(u);   // jamais d'autre forme d'adresse : le contenu vient du web
      if (!vue) { if (/^https?:/i.test(u)) corps.append(el('p', 'texte', u.slice(0, 200))); return; }
      const a = el('a', null, libelle || vue.court);
      a.href = u; a.target = '_blank'; a.rel = 'noopener noreferrer';
      const p = el('p', 'texte'); p.append(a); corps.append(p);
    };
    if (s.couche.cle === 'sujets') {
      bloc('Résumé', t.resume); bloc('Méthode clé', t.methode); bloc('Idée de lien avec le centre', t.lien);
      bloc('Domaine', t.sous); bloc(t.porteur ? 'Porteur' : 'Date', [t.porteur, t.date].filter(Boolean).join(' · ')); bloc('Niche de collecte', t.niche);
      const sources = (t.sources || '').split(' ').filter(Boolean);
      if (sources.length) { corps.append(el('h3', null, 'Sources')); sources.forEach((u) => lien(u)); }
    } else if (s.couche.cle === 'moissons') {
      bloc('Résumé', t.resume);
      bloc('Source', [t.source, t.pays, t.date].filter(Boolean).join(' · '));
      if (t.adresse) { corps.append(el('h3', null, 'Adresse')); lien(t.adresse); }
    } else {
      bloc('Thème', (s.couche.themes || [])[+t.theme] || '');
      bloc('Citations', t.citations && t.citations !== '0' ? NB.format(+t.citations) : '');
      if (s.p.exemplaires > 1) bloc('Regroupement', 'Ce point réunit environ ' + NB.format(s.p.exemplaires) + ' publications de même titre et de même thème.');
      const w = t.numero ?? s.p.id;                              // le lanceur donne le numéro avec le titre ; vide : il ne l'a pas
      if (w) { corps.append(el('h3', null, 'Fiche complète')); lien('https://openalex.org/W' + w, 'openalex.org/W' + w); }
    }
    f.scrollTop = 0;
    zones();
  }

  function choisir(s) {
    if (pb) pb.oublier();                                       // on lit un point ou une problématique, pas les deux
    choix.sel = s;
    if (s) vue.tourne = false; else { vue.vise = false; vue.vers = null; vue.cibleVoulue = [0, 0, 0]; }
    $('#tourner').setAttribute('aria-pressed', String(vue.tourne));
    if (vue.vise) anneaux();
    fiche(s);
    sale = true;
    ecrireAdresse();
  }

  let tourBulle = 0;
  function bulle(s, x, y) {
    const b = $('#bulle');
    b.hidden = !s;
    if (!s) return;
    const poser = () => {
      const l = b.offsetWidth, h = b.offsetHeight;
      b.style.left = borne(x + 16, 6, innerWidth - l - 6) + 'px';
      b.style.top = (y + 18 + h > innerHeight - 6 ? y - h - 12 : y + 18) + 'px';
    };
    if (b.dataset.cle !== s.cle) {                               // nouveau point survolé : on remplit, puis le titre arrive
      b.dataset.cle = s.cle;
      const g = el('div', 'genre'), nom = el('div', 'nom', s.titre || '…');
      if (s.note) g.append(el('span', null, s.note));           // une problématique : pas de point derrière
      else g.append(pastille(s.p.cat), el('span', null, genre(s) + ' · distance ' + dec(distanceVisee(s.p), 2)));
      b.replaceChildren(nom, g);
      const tour = ++tourBulle;
      if (!s.titre) setTimeout(() => {
        if (tour !== tourBulle) return;
        s.couche.texte(s.i, s.r).then((t) => { s.titre = titreDe(t); if (tour === tourBulle) { nom.textContent = s.titre; poser(); sale = true; } }).catch(() => {});
      }, 90);
    }
    poser();
  }

  // ------------------------------------------------------------------ pointage : quel point est sous le doigt ?
  function sousLePoint(x, y, rayon) {
    if (!cam) return null;
    let mieux = null;
    const mp = miseAuPoint();
    couches.forEach((c, rang) => {                               // à écart égal, les couches les plus rares l'emportent
      const t = c.sousLePoint(x, y, rayon, cam, vue.e, K, masque(), mp.foyer, mp.tranche, centreEtat);
      if (t && (!mieux || t.ecart2 * (1 + rang) < mieux.note)) mieux = { couche: c, i: t.i, r: t.r, p: t.p, note: t.ecart2 * (1 + rang), cle: c.cle + '.' + t.i + '.' + t.r };
    });
    return mieux;
  }

  // ------------------------------------------------------------------ affichage
  function zones() {                                           // où sont les panneaux : on n'écrit pas dessous
    zonesPrises = [...document.querySelectorAll('.panneau')].filter((p) => !p.hidden).map((p) => {
      const r = p.getBoundingClientRect(); return [r.left - 6, r.top - 6, r.width + 12, r.height + 12];
    });
    [vue.monteVoulu, vue.reculVoulu] = placeLibre();
    sale = true;
  }

  // Écran étroit (même seuil que style.css) : les panneaux prennent le haut et le bas, et la fiche monte jusqu'au milieu. La carte
  // se centre dans la bande qui reste, et rapetisse si cette bande est moins haute que large. Rend [décalage vers le haut, en part de
  // la demi-hauteur ; élargissement du champ de vision] ; ailleurs : [0, 1].
  function placeLibre() {
    if (innerWidth > 760) return [0, 1];
    const cadre = (s) => { const e = $(s), r = e && !e.hidden ? e.getBoundingClientRect() : null; return r && r.height ? r : null; };
    const g = cadre('#gauche'), bas = Math.min(...['#fiche', '#problemes', '#bas'].map(cadre).filter(Boolean).map((r) => r.top)), haut = g ? g.bottom : 0;
    return bas > haut ? [borne(1 - (haut + bas) / innerHeight, -0.6, 0.6), borne(innerWidth / (bas - haut), 1, 1.7)] : [0, 1];
  }

  function taille() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    for (const t of [ciel, calque]) { t.width = Math.round(innerWidth * dpr); t.height = Math.round(innerHeight * dpr); }
    zones();
  }

  function ecran(s) {                                          // place à l'écran d'un point choisi
    const q = lieu(s.p, vue.e), p = C.projeter(cam, q[0], q[1], q[2]);
    return p && { x: p[0], y: p[1], r: 5 };
  }

  function dessiner() {
    const L = innerWidth, H = innerHeight;
    cam = C.camera({ az: vue.az, el: vue.el, dist: vue.dist * etendue(vue.e), cible: vue.cible, angle: 2 * Math.atan(Math.tan(vue.angle / 2) * vue.recul), monte: vue.monte }, L, H);
    const zoom = VUE0.dist / vue.dist, mp = miseAuPoint();
    const c = C.projeter(cam, 0, 0, 0);
    const rs = c ? borne(0.026 * cam.focale / (2 * c[2]), 0.0035, 0.05) : 0;   // le soleil ne grossit pas indéfiniment quand on s'approche
    // quand le cosmos remplit l'écran (on est dedans), une lueur partout fatigue : la lumière moyenne visée baisse
    const rayonPx = cam.focale * H / 2 / vue.dist;
    const couverture = borne((Math.PI * rayonPx * rayonPx / (L * H) - 0.45) / 0.55, 0, 1);
    for (const k of couches) k.preparer();
    C.rendu.dessiner({
      vp: cam.vp, largeur: ciel.width, hauteur: ciel.height, px: cam.focale * ciel.height / 2, ref: REF / etendue(vue.e),
      foyer: mp.foyer, tranche: mp.tranche, e: vue.e, k: K,
      teintes: teintesGl, masque: masque(), expo: 1.0, cible: CIBLE * (1 - 0.75 * couverture),
      soleil: c ? [c[0] / L, 1 - c[1] / H, rs] : null,
      traits: ANNEAUX.map((d, a) => ({ debut: a * PAS_ANNEAU, nombre: PAS_ANNEAU, couleur: a === ANNEAUX.length - 1 ? [0.075, 0.085, 0.12] : [0.05, 0.056, 0.08] })),
      couches: couches.filter((k) => k.visible).reverse().map((k) => {      // la plus vaste d'abord, les sujets rédigés par-dessus
        const a = ASPECT[k.cle];
        // voile : part de l'écran couverte si chaque point chargé avait sa taille minimale. Au-delà d'un tiers, l'éclat
        // minimal est réduit — sinon il noierait tout dans une brume uniforme ; de près, chaque point reprend son éclat.
        const voile = k.charges * Math.min(1, 1 / (zoom * zoom)) * a.min * a.min / (L * H);
        return { cle: k.cle, energie: a.energie * Math.pow(Math.min(1, 1 / zoom), FONDU), contraste: a.contraste, plancher: a.plancher * Math.min(1, 0.35 / voile),
          gras: a.gras, min: a.min * dpr, etoile: a.etoile * dpr, max: TAILLE_MAX * dpr, debuts: k.debuts, nombres: k.nombres, nb: k.nb };
      }),
      centre: centreEtat,
    });
    // étiquettes : les champs toujours, les sous-champs puis les thèmes en s'approchant
    const niveau = zoom > 5 ? 2 : zoom > 1.7 ? 1 : 0;
    const sel = choix.sel ? ecran(choix.sel) : null;
    C.calque.dessiner({
      problemes: pb ? pb.scene(cam) : null,
      cam, dpr, e: vue.e, k: K, zones: zonesPrises, foyer: mp.foyer, tranche: mp.tranche,
      soleil: centre.nom, rayon_soleil: rs * H * 1.6,
      anneaux: ANNEAUX, regions: etiquettes, niveau, couleurs: [...teintes, '#9aa6c0'], cats: choix.cats, max_regions: L < 760 ? 9 : 30,
      placer: (r, p3) => (r.code || (centreEtat.a.origine && centreEtat.b.origine)
        ? C.positionPoint(r.dir[0], r.dir[1], r.dir[2], r.d, r.code || null, 0, centreEtat, vue.e, K, p3, 0) : null),
      marques: vue.lieux.map((q) => { const l = lieu(q, vue.e); return C.projeter(cam, l[0], l[1], l[2]); }), survol: choix.survol && !memeLieu(choix.survol, choix.sel) ? ecran(choix.survol) : null,
      selection: sel && Object.assign(sel, { nom: choix.sel.titre || '' }),
    });
  }

  let avant = 0, souris = null, pret = false, dernierVise = 0, derniereImage = 0;
  function image(t) {
    requestAnimationFrame(image);
    const dt = Math.min(0.05, (t - avant) / 1000) || 0.016;
    avant = t;
    const vif = vue.fige ? 1 : Math.min(1, dt * 11);
    if (vue.tourne && !enMain) { vue.az += dt * 0.04; sale = true; }
    if (vue.e !== vue.eVoulu) {
      vue.e += (vue.eVoulu - vue.e) * vif;
      if (Math.abs(vue.eVoulu - vue.e) < 2e-4) vue.e = vue.eVoulu;
      anneaux(); sale = true;
    }
    for (const [v, voulu] of [['monte', 'monteVoulu'], ['recul', 'reculVoulu']]) if (vue[v] !== vue[voulu]) {
      vue[v] += (vue[voulu] - vue[v]) * vif;
      if (Math.abs(vue[voulu] - vue[v]) < 1e-3) vue[v] = vue[voulu];
      sale = true;
    }
    if (vue.dist !== vue.distVoulue) {
      vue.dist += (vue.distVoulue - vue.dist) * vif;
      if (Math.abs(vue.distVoulue - vue.dist) < 1e-4 * vue.dist) vue.dist = vue.distVoulue;
      sale = true;
    }
    if (centreEtat.u < 1) {                                     // changement de centre : les distances glissent de l'ancienne à la nouvelle
      const u = centreEtat.u = Math.min(1, Math.max(0, (t - centreEtat.debut) / DUREE_CENTRE));
      centreEtat.t = u * u * (3 - 2 * u);
      if (u >= 1) { centreEtat.a = centreEtat.b; centreEtat.t = 1; }
      suivreCible(); sale = true;
    }
    if (vue.pivot) {                                            // pivot de la caméra, même durée et même allure
      const p = vue.pivot, u = Math.min(1, Math.max(0, (t - p.debut) / DUREE_CENTRE)), s = u * u * (3 - 2 * u);
      vue.az = p.az0 + p.daz * s; vue.el = p.el0 + (p.el1 - p.el0) * s;
      if (u >= 1) { vue.pivot = null; ecrireAdresse(); }
      sale = true;
    }
    for (let a = 0; a < 3; a++) if (vue.cible[a] !== vue.cibleVoulue[a]) {
      vue.cible[a] += (vue.cibleVoulue[a] - vue.cible[a]) * vif;
      if (Math.abs(vue.cibleVoulue[a] - vue.cible[a]) < 1e-6) vue.cible[a] = vue.cibleVoulue[a];
      sale = true;
    }
    // chargement progressif : cinq fois par seconde au plus, on regarde quelles cellules détailler
    if (cam && t - dernierVise > 200) {
      dernierVise = t;
      if (durees.length >= 5 && !vue.fige) {                    // assez d'images de suite pour juger de la fluidité
        const tempsImage = durees.sort((a, b) => a - b)[durees.length >> 1];
        if (tempsImage > 27) part = Math.max(0.05, part * 0.8);
        else if (tempsImage < 19) part = Math.min(1, part * 1.08);
        durees = [];
      }
      const visee = Object.assign({ cam, e: vue.e, k: K, pxParPoint: PX_PAR_POINT, part }, miseAuPoint());
      for (const k of couches) { k.viser(visee); if (k.sale) sale = true; }
      const actif = centre.attente > 0 || centreEtat.u < 1 || vue.pivot || couches.some((k) => k.visible && (k.lectures > 0 || k.etat === 'chargement'));
      document.body.dataset.charge = actif ? 'chargement' : 'repos';
      $('#charge').hidden = !actif;
    }
    if (souris && !enMain) {                                    // survol : un seul calcul par image
      const q = pb && pb.sous(souris[0], souris[1], 6), s = q ? null : sousLePoint(souris[0], souris[1], 11);   // un lien passe avant les points
      if (pb) pb.survoler(q);
      if (!memeLieu(s, choix.survol)) { choix.survol = s; sale = true; }
      calque.classList.toggle('pointe', !!(s || q));
      bulle(q ? pb.bulle(q) : s, souris[0], souris[1]);
      souris = null;
    }
    if (!sale) { durees = []; derniereImage = 0; return; }       // seules comptent des images dessinées à la suite
    sale = false;
    if (derniereImage) durees.push(t - derniereImage);
    derniereImage = t;
    dessiner();
    if (!pret) {                                               // signal lu par verifier.js
      pret = true;
      document.body.dataset.points = couches.reduce((s, k) => s + k.n, 0);
      document.body.dataset.rendu = C.rendu.hdr ? 'lumiere-complete' : 'simple';
      document.body.dataset.etat = 'ok';
    }
  }

  // ------------------------------------------------------------------ commandes
  function brancher() {
    const doigts = new Map();
    let depart = null, ecart = 0;
    const ecartDoigts = () => { const p = [...doigts.values()]; return Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]); };
    const arreterRotation = () => { vue.tourne = false; $('#tourner').setAttribute('aria-pressed', 'false'); };

    calque.addEventListener('pointerdown', (ev) => {
      calque.setPointerCapture(ev.pointerId);
      doigts.set(ev.pointerId, [ev.clientX, ev.clientY]);
      enMain = true;
      depart = { x: ev.clientX, y: ev.clientY, bouge: doigts.size > 1 };
      if (doigts.size === 2) ecart = ecartDoigts();
      calque.classList.add('tire');
      bulle(null);
    });
    calque.addEventListener('pointermove', (ev) => {
      const p = doigts.get(ev.pointerId);
      if (!p) { if (ev.pointerType === 'mouse') souris = [ev.clientX, ev.clientY]; return; }
      const dx = ev.clientX - p[0], dy = ev.clientY - p[1];
      doigts.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (depart && Math.hypot(ev.clientX - depart.x, ev.clientY - depart.y) > 5) depart.bouge = true;
      if (doigts.size === 2) {
        const e2 = ecartDoigts();
        if (ecart > 0 && e2 > 0) vue.dist = vue.distVoulue = borne(vue.dist * ecart / e2, 0.003, 90);
        ecart = e2;
      } else if (depart && depart.bouge) {
        if (ev.shiftKey || ev.buttons === 2) {                 // déplacer la cible dans le plan de l'écran
          const pas = 2 * vue.dist * etendue(vue.e) / (cam.focale * innerHeight);
          vue.vise = false;
          for (let a = 0; a < 3; a++) vue.cible[a] = vue.cibleVoulue[a] = vue.cible[a] - dx * pas * cam.droite[a] + dy * pas * cam.haut[a];
        } else {
          vue.pivot = null;                                     // la main reprend la caméra
          vue.az -= dx * 0.0055;
          vue.el = borne(vue.el + dy * 0.0055, -1.48, 1.48);
        }
        arreterRotation();
      }
      sale = true;
    });
    const lacher = (ev) => {
      if (!doigts.has(ev.pointerId)) return;
      doigts.delete(ev.pointerId);
      if (doigts.size === 0) {
        enMain = false;
        calque.classList.remove('tire');
        if (depart && !depart.bouge && ev.type === 'pointerup') {
          const doigt = ev.pointerType !== 'mouse', q = pb && pb.sous(ev.clientX, ev.clientY, doigt ? 14 : 6);
          if (q) pb.choisir(q); else choisir(sousLePoint(ev.clientX, ev.clientY, doigt ? 26 : 12));
        }
        depart = null;
        ecrireAdresse();
      }
    };
    calque.addEventListener('pointerup', lacher);
    calque.addEventListener('pointercancel', lacher);
    calque.addEventListener('pointerleave', () => { souris = null; if (choix.survol) { choix.survol = null; sale = true; } if (pb) pb.survoler(null); bulle(null); calque.classList.remove('pointe'); });
    calque.addEventListener('contextmenu', (ev) => ev.preventDefault());
    calque.addEventListener('wheel', (ev) => {
      ev.preventDefault();
      vue.distVoulue = borne(vue.distVoulue * Math.exp(ev.deltaY * (ev.deltaMode ? 0.04 : 0.0011)), 0.003, 90);
      ecrireAdresse();
    }, { passive: false });

    const curseur = $('#expansion');
    curseur.addEventListener('input', () => { vue.eVoulu = curseur.value / 100; lecture(); ecrireAdresse(); });
    curseur.addEventListener('dblclick', () => { vue.eVoulu = 0; lecture(); ecrireAdresse(); });
    $('#zero').onclick = () => { vue.eVoulu = 0; lecture(); ecrireAdresse(); };
    $('#cadrer').onclick = () => {                              // recadre sur l'ensemble, tel qu'il est déformé
      vue.vise = false; vue.vers = null; vue.cibleVoulue = [0, 0, 0];
      vue.distVoulue = VUE0.dist;
      if (!centreEtat.b.origine) pivoterVersAxe(centreEtat.b);   // autre centre : on le revoit dans son axe
      if (choix.sel) fiche(choix.sel);
      ecrireAdresse();
    };
    $('#tourner').onclick = () => { vue.tourne = !vue.tourne; $('#tourner').setAttribute('aria-pressed', String(vue.tourne)); };
    window.addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && (choix.sel || (pb && pb.choisie))) { if (choix.sel) choisir(null); else pb.choisir(null); } });
    window.addEventListener('resize', taille);
  }

  // ------------------------------------------------------------------ problématiques du wiki (problematiques.js, facultatif)
  // La caméra tourne pour voir de face des lieux et le soleil : elle regarde le plan qui passe par le centre et les deux
  // premiers lieux, d'en haut, à 60 degrés au plus (plus haut, on perd le relief).
  function regarder(p) {
    const [a, b] = p, v = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], s = v[1] < 0 ? -1 : 1;
    const n = Math.hypot(...v), net = n > 0.1 * Math.hypot(...a) * Math.hypot(...b), loin = Math.max(...p.map((x) => Math.hypot(...x)));
    const az = net && Math.hypot(v[0], v[2]) > 0.2 * n ? Math.atan2(s * v[0], s * v[2]) : vue.az;   // plan presque à plat, ou lieux alignés avec le centre : on garde le côté
    pivoter(az, borne(net ? Math.asin(s * v[1] / n) : vue.el, 0.3, 1.05), borne(2.7 * loin / etendue(vue.e) + 0.5, 1.3, VUE0.dist));
  }
  function construireProblemes(voulu) {
    if (!C.problematiques) return null;
    const oa = coucheDe('oa'), P = C.problematiques({ $, el, NB, lireJson, mobile, zones, ecrireAdresse, regarder,
      lieu: (q) => lieu(q, vue.e), points: D.vide ? null : oa ? oa.n : 0, salir: () => { sale = true; },
      quitterPoint: () => choisir(null), arreter: () => { vue.tourne = false; $('#tourner').setAttribute('aria-pressed', 'false'); },
      poser: (l) => { const f = $('#fiche'); f.replaceChildren(...(l || [])); f.hidden = !l; f.scrollTop = 0; document.body.classList.toggle('fiche-ouverte', !!l); zones(); } });
    if (mobile || !voulu.problemes) P.fermerListe(); else $('#problemes').open = true;
    centre.attente++;                                           // une capture attend la fin de cette lecture
    P.charger().then(() => {
      if (D.vide) etiquettes.push(...P.reperes().map((r) => Object.assign(r, { niveau: 0 })));   // les grands domaines servent de repères
      if (D.vide && P.nombre) $('#aide').textContent += ' · Clic sur un trait : la question';
      const p = voulu.prob && P.trouver(voulu.prob); if (p) P.choisir(p, !voulu.azDonne); else if (voulu.prob) P.absente();
    })
      .catch((err) => console.warn('problématiques illisibles : ' + err.message)).finally(() => { centre.attente--; sale = true; });
    return P;
  }

  // ------------------------------------------------------------------ départ
  $('#nom-carte').textContent = D.titre;
  document.title = D.titre;
  $('#sous-titre').textContent = D.sous_titre;
  const voulu = lireAdresse(), selVoulue = voulu.sel;
  construireLegende();
  construireExtrait();
  construireCentre();
  brancher();
  $('#tourner').setAttribute('aria-pressed', String(vue.tourne));
  taille();
  anneaux();
  lecture();
  legende();
  if (selVoulue) {                                             // point demandé par l'adresse : couche.cellule.rang
    const [cle, num, rang] = selVoulue.split('.');
    const k = coucheDe(cle), i = k ? k.rangDe.get(+num) : undefined;
    if (i !== undefined && +rang < k.dispo[i]) k.pointLointain(i, +rang).then((p) => choisir({ couche: k, i, r: +rang, p, cle: selVoulue }));
    else if (D.extrait) messageCentre('Le point demandé par l\'adresse n\'est pas dans cet extrait.');
  }
  centreDeLAdresse(voulu.centre, voulu.cnom, voulu.azDonne);
  pb = construireProblemes(voulu);
  // pour le débogage depuis la console, et pour verifier.js (mesures)
  window.cosmos = { get problematiques() { return pb; }, vue, choix, couches, carte: D, choisir, centrer, centre, centreEtat, listeCentres, marquerSale: () => { sale = true; } };
  requestAnimationFrame(image);
})(window.Cosmos = window.Cosmos || {}).catch((err) => {
  const a = document.querySelector('#alerte');
  a.textContent = 'Erreur : ' + err.message; a.hidden = false; document.body.dataset.etat = 'erreur';
});

// verifier.js — ouvre le cosmos dans Chrome sans fenêtre, prend des captures et signale les erreurs de la page.
// Après chaque changement : lancer ce script, puis regarder les images de cosmos/apercus/.
//
// Usage, depuis la racine du dépôt :
//   node cosmos/verifier.js                      toutes les vues de la liste VUES ci-dessous
//   node cosmos/verifier.js ensemble telephone   seulement ces vues
//   node cosmos/verifier.js essai="e=-40&dist=1.2&cat=energie"    une vue sur mesure (réglages de l'adresse, voir interface.js ;
//                                                « telephone » dans le nom : écran de téléphone)
//   node cosmos/verifier.js centres               les vues dont le nom commence par « centre »
//   options : --net (image deux fois plus fine, pour montrer à quelqu'un) ;
//             --mesure (après chaque capture : la page tourne librement 8 s — la part s'ajuste à la fluidité — puis
//             la durée de 150 images est mesurée ; rend part, points chargés, mémoire graphique, images par seconde) ;
//             --immobile (avec --mesure : la vue reste figée, part comprise — mesure le dessin seul, sans chargements) ;
//             --logiciel (la carte graphique n'est pas touchée : Chrome dessine avec le processeur. Lent, quelques secondes
//             par image. Refuse de continuer si Chrome dessine quand même avec la carte, et contrôle par nvidia-smi qu'aucun de
//             ses processus n'y apparaît : à utiliser quand la carte est prise par un calcul) ;
//             --port=8790 (un autre serveur que celui de 8787, avec un autre Chrome : deux vérifications à la fois) ;
//             --site=http://… (une page déjà servie ailleurs, par exemple un hébergement statique) ;
//             --vers=dossier (captures ailleurs que dans cosmos/apercus/)
// banc_centre : banc d'essai du coût du centre (voir BANC). Une vue peut avoir « puis » : expression lancée dans la page une fois la vue prête (ex. changer de centre), suivie
// d'une nouvelle attente de fin de chargement. PREMIER = un point réel (couche.cellule.rang).
// CHROME=chemin (variable d'environnement) : le navigateur à utiliser ; sinon Chrome, Chromium ou Edge, là où ils sont d'habitude.
// Le serveur (cosmos/serveur.py) est lancé s'il ne tourne pas déjà (avec COSMOS_TUILES s'il est donné).
// Sans les publications sur la machine (un clone seul), les vues qui en ont besoin sont sautées, et c'est dit.
// Code de sortie 1 si une vue a une erreur ; une vue sautée n'est pas une erreur.
'use strict';
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn, spawnSync } = require('child_process');

const ICI = __dirname, RACINE = path.dirname(ICI);
const option = (nom, defaut) => { const a = process.argv.find((x) => x.startsWith('--' + nom + '=')); return a ? a.slice(nom.length + 3) : defaut; };
const PORT = +option('port', 8787), PORT_CHROME = PORT + 590, SITE = option('site', 'http://127.0.0.1:' + PORT + '/').replace(/\/?$/, '/');
const LOGICIEL = process.argv.includes('--logiciel'), PATIENCE = LOGICIEL ? 600000 : 60000;   // attente maximale d'une vue (ms)
// Dessin par le processeur : SwiftShader, livré avec Chrome. Aucune page ni aucun relevé de Chrome ne passe par la carte.
const RENDU = LOGICIEL ? ['--disable-gpu', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-gpu-process-for-dx12-info-collection'] : ['--ignore-gpu-blocklist'];
const RENDU_LU = `(() => { const g = document.createElement('canvas').getContext('webgl2'), x = g && g.getExtension('WEBGL_debug_renderer_info'); return x ? g.getParameter(x.UNMASKED_RENDERER_WEBGL) : ''; })()`;
// Processus de Chrome ou d'Edge vus sur la carte graphique (nvidia-smi ; vide s'il n'y a pas de carte NVIDIA)
const surLaCarte = () => (spawnSync('nvidia-smi', { encoding: 'utf8' }).stdout || '').split('\n').filter((l) => /(chrome|msedge)\.exe/i.test(l)).map((l) => l.match(/\s(\d+)\s+C/)).filter(Boolean).map((m) => m[1]);
// Le navigateur (Chrome, Chromium ou Edge) : celui de la variable CHROME, sinon le premier trouvé aux places habituelles du système. '' : aucun.
function trouverNavigateur(env, systeme, existe) {
  if (env.CHROME) return existe(env.CHROME) ? env.CHROME : '';
  const lieux = systeme === 'win32' ? [env.PROGRAMFILES, env['PROGRAMFILES(X86)'], env.LOCALAPPDATA].filter(Boolean)
      .flatMap((d) => ['Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe', 'Chromium/Application/chrome.exe'].map((f) => d.replace(/\\/g, '/') + '/' + f))
    : systeme === 'darwin' ? ['', env.HOME || ''].flatMap((d) => ['Google Chrome', 'Chromium', 'Microsoft Edge'].map((n) => d + '/Applications/' + n + '.app/Contents/MacOS/' + n))
      : [...(env.PATH || '').split(':').filter(Boolean), '/usr/bin', '/snap/bin'].flatMap((d) => ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge'].map((n) => d + '/' + n));
  return lieux.sort((a, b) => /edge/i.test(a) - /edge/i.test(b)).find(existe) || '';                      // Edge en dernier
}
const CHROME = trouverNavigateur(process.env, process.platform, fs.existsSync);
const VOISINAGE = `Object.defineProperty(window, 'calcul', { configurable: true, get() {
  const k = window.cosmos.couches.find((c) => c.cle === 'oa'), et = k.etendue;
  let n = 0, c = 0, t = 0;
  for (let i = 0; i < k.nc; i++) { t += k.charge[i]; if (et && et[i * 2] < 0.1) { n++; c += k.charge[i]; } }
  return n + ' cellules proches, ' + c + ' points chargés sur ' + t; } })`;
// Banc d'essai du centre : dans la même page, vue figée (rien ne se charge), on alterne six fois le centre d'origine
// (distance stockée, code non lu), l'origine recalculée par les codes (même géométrie, code lu et calculé) et un thème
// lointain ; 30 images chacun. Alterner annule les à-coups d'une carte graphique partagée. Rend la médiane par état (ms).
const BANC = `(async () => {
  const c = window.cosmos, l = await c.listeCentres(), th = l.entrees.find((e) => e.nom === 'Plant Molecular Biology Research');
  const etats = { origine: null, codes: { nom: 'codes', code: l.origine }, theme: { nom: th.nom, code: th.code } }, t = {};
  const images = (n) => new Promise((ok) => { const ts = []; const f = (x) => { ts.push(x); c.marquerSale(); if (ts.length <= n) requestAnimationFrame(f); else ok(ts.slice(1).map((y, i) => y - ts[i])); }; requestAnimationFrame(f); });
  for (let tour = 0; tour < 6; tour++) for (const [nom, e] of Object.entries(etats)) {
    c.centrer(e, true); await images(5); (t[nom] = t[nom] || []).push(...await images(30));
  }
  const med = (a) => { a.sort((x, y) => x - y); return +a[a.length >> 1].toFixed(1); };
  return JSON.stringify(Object.fromEntries(Object.entries(t).map(([k, a]) => [k, med(a)])));
})()`;
// un clic (appui, relâchement) sur le premier lien de problématique rencontré en balayant l'écran ; sans effet : la vue est en erreur
const CLIC = `(() => { const P = window.cosmos.problematiques, c = document.querySelector('#calque');
  c.setPointerCapture = () => {};                              // refusée pour un pointeur simulé
  balayage: for (let y = 60; y < innerHeight - 160; y += 3) for (let x = 280; x < innerWidth - 380; x += 3) if (P.sous(x, y, 4)) {
    for (const n of ['pointerdown', 'pointerup']) c.dispatchEvent(new PointerEvent(n, { clientX: x, clientY: y, pointerId: 1, pointerType: 'mouse', bubbles: true }));
    break balayage; }
  if (!P.choisie) setTimeout(() => { throw new Error('le clic sur un lien n a rien ouvert'); }); })()`;
const VUES = {
  ensemble: { reglages: '' },
  contraction: { reglages: 'e=-70' },
  dilatation: { reglages: 'e=60' },
  proche: { reglages: 'dist=0.45&el=20' },
  tout_pres: { reglages: 'dist=0.06&el=12&az=80' },
  filtre: { reglages: 'cat=energie,finance' },
  fiche: { reglages: 'dist=1.2&sel=PREMIER' },
  telephone: { reglages: '', largeur: 390, hauteur: 844, mobile: true },
  // centre réglable : un thème lointain (biologie végétale), vu d'ensemble puis de près (la caméra pivote dans l'axe du
  // centre ; _sans_pivot : même vue avec az donné, donc sans pivot) ; un point précis, de loin et de près ; le centre
  // d'origine recalculé par les codes, vu comme « ensemble » (pour juger la méthode) ; un aller-retour (doit redonner
  // la vue « ensemble »)
  centre_theme: { reglages: 'centre=nom:Plant Molecular Biology Research' },
  centre_theme_proche: { reglages: 'centre=nom:Plant Molecular Biology Research&dist=0.6' },
  centre_theme_proche_sans_pivot: { reglages: 'centre=nom:Plant Molecular Biology Research&dist=0.6&el=20&az=35' },
  centre_champ: { reglages: 'centre=nom:Informatique&e=-40' },
  centre_point: { reglages: 'dist=1.2&sel=PREMIER&centre=PREMIER' },
  centre_point_proche: { reglages: 'dist=0.45&centre=PREMIER' },
  centre_point_proche_sans_pivot: { reglages: 'dist=0.45&centre=PREMIER&az=35&el=20' },
  centre_codes: { reglages: 'centre=origine&az=35' },
  // la même vue rapprochée, avec et sans pivot : « calcul » dit combien de points sont chargés dans les cellules qui
  // touchent le voisinage du centre (une partie de leurs points à moins de 0,1)
  centre_voisinage: { reglages: 'centre=nom:Plant Molecular Biology Research&dist=0.6', puis: VOISINAGE },
  centre_voisinage_sans_pivot: { reglages: 'centre=nom:Plant Molecular Biology Research&dist=0.6&el=20&az=35', puis: VOISINAGE },
  banc_centre: { reglages: 'az=35', banc: BANC },
  centre_cadrer: { reglages: 'centre=nom:Plant Molecular Biology Research&az=200&el=-10&dist=0.5', puis: 'document.querySelector("#cadrer").click()' },
  centre_retour: { reglages: 'centre=nom:Plant Molecular Biology Research', puis: 'window.cosmos.centrer(null)' },
  centre_telephone: { reglages: 'centre=nom:Plant Molecular Biology Research', largeur: 390, hauteur: 844, mobile: true },
  // problématiques du wiki (PROBLEME : la première de la liste ; aucune : ces vues sont sautées) : une question ouverte, sa page, la même sous un autre centre, un clic sur un lien de la carte
  probleme: { reglages: 'prob=PROBLEME' },
  probleme_page: { reglages: 'prob=PROBLEME', puis: '[...document.querySelectorAll("#fiche button")].find((b) => b.textContent.includes("page du wiki")).click()' },
  probleme_centre: { reglages: 'prob=PROBLEME&centre=nom:Plant Molecular Biology Research' },
  probleme_clic: { reglages: 'az=60&el=40', puis: CLIC },
  probleme_bas: { reglages: 'prob=PROBLEME', puis: 'document.querySelector("#fiche").scrollTop = 9999' },   // ses références, en bas de la fiche
  probleme_telephone: { reglages: 'prob=PROBLEME', largeur: 390, hauteur: 844, mobile: true },
  liste_telephone: { reglages: '', largeur: 390, hauteur: 844, mobile: true, puis: 'document.querySelector("#problemes").open = true' },
};
// Pourquoi une vue ne peut pas être prise sur cette machine, ou '' : premier = un point réel, probleme = un sujet admis ('' : aucun)
function empechement(v, premier, probleme) {
  if (!premier && (v.banc || /centre=|PREMIER/.test(v.reglages))) return 'demande les publications, qui ne sont pas sur cette machine';
  if (!probleme && (/PROBLEME/.test(v.reglages) || v.puis === CLIC)) return 'aucun sujet vérifié dans le wiki';
  return '';
}
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const joignable = async (adresse) => { try { return (await fetch(adresse)).ok; } catch (e) { return false; } };

async function main() {
  const args = process.argv.slice(2), net = args.includes('--net'), mesure = args.includes('--mesure'), immobile = args.includes('--immobile');
  const voulues = {};
  for (const a of args.filter((x) => !x.startsWith('--'))) {
    const m = a.match(/^([\w-]+)=(.*)$/);
    if (m) voulues[m[1]] = Object.assign({ reglages: m[2], banc: m[1].startsWith('banc') ? BANC : undefined }, m[1].includes('telephone') ? { largeur: 390, hauteur: 844, mobile: true } : {});
    else if (VUES[a]) voulues[a] = VUES[a];
    else if (a === 'centres') for (const [n, v] of Object.entries(VUES)) { if (n.startsWith('centre')) voulues[n] = v; }
    else { console.error('vue inconnue : ' + a); process.exit(2); }
  }
  const vues = Object.keys(voulues).length ? voulues : VUES;
  if (!CHROME) { console.error(process.env.CHROME ? 'rien à cette adresse (variable CHROME) : ' + process.env.CHROME : 'aucun navigateur trouvé (Chrome, Chromium ou Edge) : donner son chemin dans la variable CHROME'); process.exit(2); }
  const enfants = [];
  const fin = (code) => { for (const e of enfants) { try { e.kill(); } catch (err) { /* déjà arrêté */ } } process.exit(code); };

  if (!(await joignable(SITE + 'tuiles/carte.json'))) {
    enfants.push(spawn(process.platform === 'win32' ? 'python' : 'python3', [path.join(ICI, 'serveur.py'), String(PORT)], { stdio: 'ignore' }));
    for (let i = 0; i < 40 && !(await joignable(SITE + 'tuiles/carte.json')); i++) await pause(250);
    if (!(await joignable(SITE + 'tuiles/carte.json'))) { console.error('serveur injoignable : ' + SITE); fin(2); }
  }
  // un point réel pour la vue « fiche » : le premier de la première couche
  const carte = await (await fetch(SITE + 'tuiles/carte.json')).json();
  let premier = '';                                            // aucun sans les publications (carte vide)
  if (carte.couches.length) {
    const c0 = carte.couches[0].cle, cel = await (await fetch(SITE + 'tuiles/' + c0 + '/cellules.json')).json();
    premier = c0 + '.' + cel.cellules[Math.floor(cel.cellules.length / 2)][0] + '.0';
  }
  // la première problématique de la page, pour les vues « probleme… » ; aucune tant qu'aucun sujet n'est vérifié
  const wiki = await fetch(SITE + 'wiki/index.json').then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const probleme = ((wiki && wiki.problematiques || []).find((p) => ['admise', 'tentée'].includes(p.etat)) || {}).id || '';

  const dejaLa = LOGICIEL ? surLaCarte() : [];
  const profil = path.join(RACINE, 'brut', '_chrome_profil' + (PORT === 8787 ? '' : '_' + PORT));   // profil à part, dans brut/ : celui de la personne n'est pas touché
  enfants.push(spawn(CHROME, ['--headless=new', '--remote-debugging-port=' + PORT_CHROME, '--user-data-dir=' + profil, '--no-first-run',
    '--disable-component-update', '--disable-background-networking', '--disable-default-apps', '--disable-extensions', '--disable-sync',   // aucun téléchargement par le navigateur
    '--no-default-browser-check', '--hide-scrollbars', '--mute-audio', '--window-size=1600,900', ...RENDU, ...(process.getuid && process.getuid() === 0 ? ['--no-sandbox'] : []),   // Linux en root : Chrome refuse de partir autrement
     'about:blank'], { stdio: 'ignore' }));
  if (LOGICIEL) try { os.setPriority(enfants[enfants.length - 1].pid, os.constants.priority.PRIORITY_BELOW_NORMAL); } catch (e) { /* sans gravité */ }
  let cible = null;
  for (let i = 0; i < 60 && !cible; i++) {
    await pause(250);
    try { cible = (await (await fetch('http://127.0.0.1:' + PORT_CHROME + '/json/list')).json()).find((t) => t.type === 'page'); } catch (e) { /* pas encore prêt */ }
  }
  if (!cible) { console.error('Chrome ne répond pas'); fin(2); }
  const ws = new WebSocket(cible.webSocketDebuggerUrl);
  await new Promise((ok, non) => { ws.onopen = ok; ws.onerror = () => non(new Error('liaison avec Chrome impossible')); });
  let numero = 0, erreurs = [];
  const attente = new Map();
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && attente.has(m.id)) { attente.get(m.id)(m.result || m); attente.delete(m.id); return; }
    if (m.method === 'Runtime.exceptionThrown') erreurs.push('exception : ' + (m.params.exceptionDetails.exception && m.params.exceptionDetails.exception.description || m.params.exceptionDetails.text));
    if (m.method === 'Runtime.consoleAPICalled' && (m.params.type === 'error' || m.params.type === 'warning')) erreurs.push(m.params.type + ' : ' + m.params.args.map((a) => a.value || a.description || '').join(' '));
    if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') erreurs.push('journal : ' + m.params.entry.text + ' ' + (m.params.entry.url || ''));
  };
  const cdp = (methode, params) => new Promise((ok) => { const id = ++numero; attente.set(id, ok); ws.send(JSON.stringify({ id, method: methode, params: params || {} })); });
  const lire = async (expression) => (await cdp('Runtime.evaluate', { expression, returnByValue: true })).result.value;
  for (const d of ['Page', 'Runtime', 'Log']) await cdp(d + '.enable');
  const carteLibre = () => {                                   // --logiciel : aucun nouveau processus de Chrome sur la carte
    const neufs = surLaCarte().filter((p) => !dejaLa.includes(p));
    if (neufs.length) { console.error('ARRÊT : Chrome apparaît sur la carte graphique (processus ' + neufs.join(', ') + ')'); fin(2); }
  };
  if (LOGICIEL) {
    const rendu = await lire(RENDU_LU);
    if (!/SwiftShader/.test(rendu)) { console.error('ARRÊT : Chrome ne dessine pas avec le processeur seul (' + rendu + ')'); fin(2); }
    carteLibre();
    console.log('rendu par le processeur : ' + rendu);
  }

  const dossier = path.resolve(option('vers', path.join(ICI, 'apercus')));
  fs.mkdirSync(dossier, { recursive: true });
  let echecs = 0, sautees = 0;
  for (const [nom, v] of Object.entries(vues)) {
    const pourquoi = empechement(v, premier, probleme);
    if (pourquoi) { console.log('SAUTÉE  ' + nom + ' : ' + pourquoi); sautees++; continue; }
    erreurs = [];
    const largeur = v.largeur || 1600, hauteur = v.hauteur || 900;
    await cdp('Emulation.setDeviceMetricsOverride', { width: largeur, height: hauteur, deviceScaleFactor: net ? 2 : 1, mobile: !!v.mobile });
    await cdp('Page.navigate', { url: 'about:blank' });
    await pause(150);
    await cdp('Page.navigate', { url: SITE + '#' + v.reglages.replace(/PREMIER/g, premier).replace(/PROBLEME/g, probleme) + '&fige=1' });
    let etat = '', charge = '';
    const attendre = async () => {                             // attend le premier affichage, puis la fin des chargements
      const t0 = Date.now();
      while (Date.now() - t0 < PATIENCE) {
        await pause(300);
        etat = await lire('document.body ? document.body.dataset.etat : ""');
        charge = await lire('document.body ? document.body.dataset.charge : ""');
        if (etat === 'erreur' || (etat === 'ok' && charge === 'repos' && Date.now() - t0 > 2500)) break;
      }
      await pause(700);
    };
    await attendre();
    if (v.puis && etat === 'ok') { await lire(v.puis + ', 1'); await attendre(); }
    const infos = await lire('JSON.stringify({ alerte: document.querySelector("#alerte").hidden ? "" : document.querySelector("#alerte").textContent, rendu: document.body.dataset.rendu, lumiere: +window.Cosmos.rendu.lumiere().toFixed(2), points: document.body.dataset.points, charges: window.cosmos ? window.cosmos.couches.map((c) => c.cle + " " + c.charges + "/" + c.n).join(", ") : "", centre: window.cosmos ? window.cosmos.centre.nom : "", centre_ms: window.cosmos ? window.cosmos.centre.ms : 0, calcul: window.calcul, memoire_go: +(window.Cosmos.rendu.memoire() / 1e9).toFixed(3) })');
    const image = await cdp('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(dossier, nom + '.png'), Buffer.from(image.data, 'base64'));
    if (LOGICIEL) carteLibre();
    const ok = etat === 'ok' && !erreurs.length;
    if (!ok) echecs++;
    console.log((ok ? 'OK     ' : 'ERREUR ') + nom.padEnd(12) + ' ' + largeur + 'x' + hauteur + '  etat=' + etat + ' charge=' + charge + '  ' + infos);
    for (const e of erreurs.slice(0, 8)) console.log('         ' + e.slice(0, 300));
    if (v.banc && etat === 'ok') console.log('         banc : ' + (await cdp('Runtime.evaluate', { awaitPromise: true, returnByValue: true, expression: v.banc })).result.value);
    if (mesure && etat === 'ok') {
      // la page tourne librement (la part s'ajuste), puis on chronomètre 150 images redessinées
      await lire(immobile ? 'window.cosmos.vue.tourne = false, 1' : 'window.cosmos.vue.fige = false, window.cosmos.vue.tourne = true, 1');
      await pause(8000);
      const m = await (await cdp('Runtime.evaluate', { awaitPromise: true, returnByValue: true, expression: `new Promise((ok) => {
        const ts = [];
        const f = (t) => { ts.push(t); window.cosmos.marquerSale(); if (ts.length < 150) requestAnimationFrame(f); else {
          const d = ts.slice(1).map((x, i) => x - ts[i]).sort((a, b) => a - b);
          ok(JSON.stringify({ image_ms_mediane: +d[d.length >> 1].toFixed(1), image_ms_p90: +d[Math.floor(d.length * 0.9)].toFixed(1),
            images_par_s: +(1000 / d[d.length >> 1]).toFixed(1), charges: window.cosmos.couches.map((c) => c.cle + ' ' + c.charges).join(', '),
            memoire_go: +(window.Cosmos.rendu.memoire() / 1e9).toFixed(3) }));
        } };
        requestAnimationFrame(f);
      })` })).result.value;
      console.log('         mesure : ' + m);
    }
  }
  ws.close();
  console.log(echecs ? echecs + ' vue(s) en erreur' : (sautees === Object.keys(vues).length ? 'aucune vue prise : toutes sont sautées' : sautees ? sautees + ' vue(s) sautée(s), les autres sont bonnes' : 'toutes les vues sont bonnes') + ' — regarder les images dans ' + dossier);
  fin(echecs ? 1 : 0);
}

if (require.main === module) main().catch((e) => { console.error(e); process.exit(2); });
module.exports = { trouverNavigateur, empechement, VUES };

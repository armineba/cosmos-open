// espace.js — géométrie du cosmos : déformation de l'espace, position des sujets, caméra.
// Fonctions pures : aucune page, aucun affichage. Se teste seul avec node (voir verifier.js).
(function (C) {
  'use strict';

  C.R0 = 0.035;          // rayon du cœur : aucun sujet ne se place à l'intérieur du soleil
  C.CONTRACTION = 60;    // force maximale, curseur tout à gauche
  C.DILATATION = 4.5;    // force maximale, curseur tout à droite

  // Force de la déformation pour un curseur e ∈ [-1, 1].
  C.force = function (e) {
    return e < 0 ? C.CONTRACTION * Math.pow(-e, 1.7) : C.DILATATION * e;
  };

  // Rayon affiché d'un sujet situé à la distance d (0 = au centre, 1 = aux confins).
  //   e = 0 : rayon = d, les distances telles que mesurées
  //   e < 0 : asinh — le lointain est ramené vers le centre ; le proche ne bouge presque pas (pente 1 en d = 0),
  //           donc les sujets voisins du centre ne fusionnent pas
  //   e > 0 : sinh — le lointain est repoussé ; le proche ne bouge presque pas
  C.rayon = function (d, e) {
    const a = C.force(e);
    if (a < 1e-4) return d;
    return e < 0 ? Math.asinh(a * d) / a : Math.sinh(a * d) / a;
  };

  // Position d'un seul sujet. dir = direction sur la sphère (y = vertical), k = aplatissement (1 = sphère, 0 = disque).
  C.position = function (dx, dy, dz, d, e, k, sortie, i) {
    const y = dy * k;
    const r = (C.R0 + C.rayon(d, e)) / (Math.sqrt(dx * dx + y * y + dz * dz) || 1);
    sortie[i] = dx * r; sortie[i + 1] = y * r; sortie[i + 2] = dz * r;
    return sortie;
  };

  // Position de tous les sujets d'un coup : remplit pos (x, y, z par sujet).
  C.placer = function (dir, d, e, k, pos) {
    const a = C.force(e), nul = a < 1e-4, neg = e < 0;
    for (let i = 0, j = 0; i < d.length; i++, j += 3) {
      const x = dir[j], y = dir[j + 1] * k, z = dir[j + 2];
      const R = nul ? d[i] : neg ? Math.asinh(a * d[i]) / a : Math.sinh(a * d[i]) / a;
      const r = (C.R0 + R) / (Math.sqrt(x * x + y * y + z * z) || 1);
      pos[j] = x * r; pos[j + 1] = y * r; pos[j + 2] = z * r;
    }
    return pos;
  };

  // ---- Cellules : l'espace est découpé pour charger les points par morceaux.
  // La DIRECTION par les 6 faces d'un cube, chacune en N_FACE x N_FACE cases ; la DISTANCE en N_COUCHES tranches.
  // Même découpage que outils.cellules (Python) et que le programme de rendu.js : les trois doivent rester identiques.
  C.N_FACE = 32;
  C.N_COUCHES = 16;
  C.NB_CELLULES = 6 * C.N_FACE * C.N_FACE * C.N_COUCHES;
  C.ANGLE_CELLULE = Math.PI / 2 / C.N_FACE;

  C.cellule = function (dx, dy, dz, d) {
    const ax = Math.abs(dx), ay = Math.abs(dy), az = Math.abs(dz);
    const axe = ax >= ay && ax >= az ? 0 : ay >= az ? 1 : 2;
    const majeur = axe === 0 ? dx : axe === 1 ? dy : dz;
    const u = axe === 0 ? dy : dx, v = axe === 2 ? dy : dz;
    const m = Math.max(Math.abs(majeur), 1e-9), N = C.N_FACE;
    const iu = Math.min(N - 1, Math.max(0, Math.floor((Math.atan(u / m) * 4 / Math.PI + 1) * 0.5 * N)));
    const iv = Math.min(N - 1, Math.max(0, Math.floor((Math.atan(v / m) * 4 / Math.PI + 1) * 0.5 * N)));
    const tr = Math.min(C.N_COUCHES - 1, Math.max(0, Math.floor(d * C.N_COUCHES)));
    return (((axe * 2 + (majeur < 0 ? 1 : 0)) * N + iu) * N + iv) * C.N_COUCHES + tr;
  };

  // Milieu d'une cellule : rend [dx, dy, dz, d] (direction de norme 1, distance au milieu de la tranche).
  C.milieuCellule = function (num) {
    const N = C.N_FACE, tr = num % C.N_COUCHES;
    let r = Math.floor(num / C.N_COUCHES);
    const iv = r % N; r = Math.floor(r / N);
    const iu = r % N, face = Math.floor(r / N), axe = face >> 1, signe = face & 1 ? -1 : 1;
    const u = Math.tan(((iu + 0.5) / N * 2 - 1) * Math.PI / 4), v = Math.tan(((iv + 0.5) / N * 2 - 1) * Math.PI / 4);
    const p = axe === 0 ? [signe, u, v] : axe === 1 ? [u, signe, v] : [u, v, signe];
    const n = Math.hypot(p[0], p[1], p[2]);
    return [p[0] / n, p[1] / n, p[2] / n, (tr + 0.5) / C.N_COUCHES];
  };

  // ---- Centre réglable. La direction d'un point ne dépend pas du centre ; sa distance, si.
  // Chaque point porte les K premiers octets de son code de sens (tuiles.py). Ressemblance à un centre v :
  //   r = Σ code_i × echelle_i × v_i = Σ code_i × poids_i
  // puis distance = table(r) : la table est calée sur les points de base pour que les distances gardent la même
  // répartition qu'autour du centre d'origine (mêmes quantiles). Pour le centre d'origine, la distance stockée sert telle quelle.
  // La table existe en deux exemplaires identiques : C.versDistance ici et tableX() dans rendu.js.
  C.TABLE = 128;                 // valeurs de la table, pour des r également espacés de « bas » à « haut »

  // Centre donné par un code (Int8Array de 48 octets, même pas que les codes du moteur) -> poids des K premiers octets.
  C.poidsCentre = function (code, echelle, K) {
    const v = new Float64Array(code.length);
    let n = 0;
    for (let i = 0; i < code.length; i++) { v[i] = code[i] * echelle[i]; n += v[i] * v[i]; }
    n = Math.sqrt(n) || 1;
    const p = new Float32Array(K);
    for (let i = 0; i < K; i++) p[i] = echelle[i] * v[i] / n;
    return p;
  };

  C.ressemblance = function (octets, o, poids) {
    let s = 0;
    for (let i = 0; i < poids.length; i++) s += octets[o + i] * poids[i];
    return s;
  };

  C.versDistance = function (r, table) {
    const f = Math.min(1, Math.max(0, (r - table.bas) / (table.haut - table.bas))) * (C.TABLE - 1);
    const i = Math.min(C.TABLE - 2, Math.floor(f));
    return table.v[i] + (table.v[i + 1] - table.v[i]) * (f - i);
  };

  // Quantiles d'une distribution pondérée : rend un Float32Array de nq + 1 valeurs (q = 0, 1/nq, … 1).
  C.quantiles = function (valeurs, poids, nq) {
    const ordre = new Uint32Array(valeurs.length).map((_, i) => i).sort((a, b) => valeurs[a] - valeurs[b]);
    let total = 0;
    for (let i = 0; i < poids.length; i++) total += poids[i];
    const q = new Float32Array(nq + 1);
    let cumul = 0, k = 0;
    for (const i of ordre) {
      cumul += poids[i];
      while (k <= nq && cumul >= total * k / nq) q[k++] = valeurs[i];
    }
    while (k <= nq) q[k++] = valeurs[ordre[ordre.length - 1]];
    return q;
  };

  // Table ressemblance -> distance : la part F de la population plus ressemblante que r est placée à la distance
  // où la même part se trouvait autour du centre d'origine (qOrigine : quantiles des distances d'origine).
  // r, poids : ressemblances et poids (points représentés) des points de base.
  C.calerTable = function (r, poids, qOrigine) {
    let mini = Infinity, maxi = -Infinity, total = 0;
    for (let i = 0; i < r.length; i++) { if (r[i] < mini) mini = r[i]; if (r[i] > maxi) maxi = r[i]; total += poids[i]; }
    const NH = 8192, h = new Float64Array(NH), pas = (maxi - mini) / NH || 1;
    for (let i = 0; i < r.length; i++) h[Math.min(NH - 1, Math.floor((r[i] - mini) / pas))] += poids[i];
    // au-dessus[j] : part de la population de ressemblance >= début de la case j
    const dessus = new Float64Array(NH + 1);
    for (let j = NH - 1; j >= 0; j--) dessus[j] = dessus[j + 1] + h[j] / total;
    const rDePart = (F) => {                                     // ressemblance au-dessus de laquelle se trouve la part F
      let j = NH;
      while (j > 0 && dessus[j - 1] < F) j--;
      const a = dessus[j], b = j > 0 ? dessus[j - 1] : 1;
      return mini + pas * (j - (b > a ? (F - a) / (b - a) : 0));
    };
    const nq = qOrigine.length - 1, bas = rDePart(0.9998), haut = rDePart(0.0002), v = new Float32Array(C.TABLE);
    for (let k = 0; k < C.TABLE; k++) {
      const rk = bas + (haut - bas) * k / (C.TABLE - 1);
      const x = Math.min(NH - 1e-6, Math.max(0, (rk - mini) / pas)), j = Math.floor(x);
      const F = dessus[j] + (dessus[j + 1] - dessus[j]) * (x - j);     // part plus ressemblante que rk
      const y = Math.min(nq, Math.max(0, F * nq)), m = Math.min(nq - 1, Math.floor(y));
      v[k] = qOrigine[m] + (qOrigine[m + 1] - qOrigine[m]) * (y - m);
    }
    return { bas, haut, v };
  };

  // État du centre : { a, b, t } ; a et b = { origine: bool, poids, table, axe } ; t de 0 (a) à 1 (b) pendant une transition.
  // Distance d'un point (dStockee : distance d'origine ; octets, o : son code) — même mélange que rendu.js.
  C.distancePoint = function (dStockee, octets, o, etat) {
    if (!etat || !octets) return dStockee;
    const un = (c) => (c.origine ? dStockee : C.versDistance(C.ressemblance(octets, o, c.poids), c.table));
    if (etat.t >= 1) return un(etat.b);
    if (etat.t <= 0) return un(etat.a);
    return un(etat.a) * (1 - etat.t) + un(etat.b) * etat.t;
  };

  // Position d'un point selon l'état du centre : sa direction ne change pas ; pendant une transition, son rayon affiché
  // passe de celui du centre A à celui du centre B. Comme le programme de rendu.js.
  C.positionPoint = function (dx, dy, dz, dStockee, octets, o, etat, e, k, sortie, i) {
    const R = (c) => C.rayon(!octets || c.origine ? dStockee : C.versDistance(C.ressemblance(octets, o, c.poids), c.table), e);
    const t = !etat ? 0 : Math.min(1, Math.max(0, etat.t));
    const r = !etat ? C.rayon(dStockee, e) : t >= 1 ? R(etat.b) : t <= 0 ? R(etat.a) : R(etat.a) * (1 - t) + R(etat.b) * t;
    const y = dy * k, n = Math.sqrt(dx * dx + y * y + dz * dz) || 1;
    sortie[i] = dx * (C.R0 + r) / n; sortie[i + 1] = y * (C.R0 + r) / n; sortie[i + 2] = dz * (C.R0 + r) / n;
    return sortie;
  };

  // ---- Axe d'un centre : quand le centre change, la caméra tourne pour regarder le soleil dans cet axe. Les points
  // proches d'un nouveau centre sont tous du côté de son domaine (leur direction ne change pas) ; vus de face, ils
  // entourent le soleil au lieu de faire une comète de côté. Axe = direction moyenne des points de base les plus
  // proches du centre (la part « part » la plus ressemblante, en population), pondérée par leurs poids.
  //   dir : Int16Array des points de base (x, y, z au début de chaque point, pas : nombre d'Int16 par point) ;
  //   r, poids : ressemblances et poids des points de base ; part : part de la population gardée.
  C.axeCentre = function (dir, pas, r, poids, part) {
    let mini = Infinity, maxi = -Infinity, total = 0;
    for (let q = 0; q < r.length; q++) { if (r[q] < mini) mini = r[q]; if (r[q] > maxi) maxi = r[q]; total += poids[q]; }
    const NH = 4096, h = new Float64Array(NH), largeur = (maxi - mini) / NH || 1;
    for (let q = 0; q < r.length; q++) h[Math.min(NH - 1, Math.floor((r[q] - mini) / largeur))] += poids[q];
    let j = NH, cumul = 0;                                       // seuil : la part voulue est au-dessus
    while (j > 0 && cumul < total * part) cumul += h[--j];
    const seuil = mini + j * largeur;
    let x = 0, y = 0, z = 0;
    for (let q = 0; q < r.length; q++) {
      if (r[q] < seuil) continue;
      const w = poids[q], o = q * pas;
      x += dir[o] * w; y += dir[o + 1] * w; z += dir[o + 2] * w;
    }
    const n = Math.hypot(x, y, z);
    return n > 0 ? [x / n, y / n, z / n] : null;
  };

  // Angles de caméra { az, el } (radians) dont l'œil est du côté de l'axe a, vu après aplatissement k : le centre
  // est alors vu dans cet axe. Même convention que C.camera ci-dessous.
  C.anglesVers = function (a, k) {
    const x = a[0], y = a[1] * k, z = a[2], n = Math.hypot(x, y, z) || 1;
    return { az: Math.atan2(x / n, z / n), el: Math.asin(Math.max(-1, Math.min(1, y / n))) };
  };

  // Caméra en orbite : az et el en radians, dist = éloignement de la cible. monte (facultatif) : la cible n'est pas au milieu de
  // l'écran mais plus haut, de cette part de la demi-hauteur (panneau en bas de l'écran d'un téléphone).
  // Rend la matrice de projection complète (vp, rangée par colonnes) et les axes de la caméra.
  C.camera = function (cam, largeur, hauteur) {
    const ce = Math.cos(cam.el), se = Math.sin(cam.el), ca = Math.cos(cam.az), sa = Math.sin(cam.az);
    const c = cam.cible;
    const oeil = [c[0] + cam.dist * ce * sa, c[1] + cam.dist * se, c[2] + cam.dist * ce * ca];
    const f = [-ce * sa, -se, -ce * ca];                       // vers l'avant
    const dr = [ca, 0, -sa];                                   // vers la droite
    const h = [-se * sa, ce, -se * ca];                        // vers le haut
    const aspect = largeur / hauteur;
    // sur un écran en hauteur (téléphone), on ouvre l'angle pour garder la même largeur de champ
    const demi = Math.tan(cam.angle / 2) / Math.min(1, aspect);
    const g = 1 / demi, pres = Math.max(0.0005, cam.dist * 0.01), loin = cam.dist * 4 + 400;
    const pe = (v) => v[0] * oeil[0] + v[1] * oeil[1] + v[2] * oeil[2];
    const vue = [dr[0], h[0], -f[0], 0, dr[1], h[1], -f[1], 0, dr[2], h[2], -f[2], 0, -pe(dr), -pe(h), pe(f), 1];
    const A = (loin + pres) / (pres - loin), B = 2 * loin * pres / (pres - loin);
    const pr = [g / aspect, 0, 0, 0, 0, g, 0, 0, 0, -(cam.monte || 0), A, -1, 0, 0, B, 0];
    const vp = new Float32Array(16);
    for (let col = 0; col < 4; col++) for (let lig = 0; lig < 4; lig++) {
      let s = 0;
      for (let m = 0; m < 4; m++) s += pr[m * 4 + lig] * vue[col * 4 + m];
      vp[col * 4 + lig] = s;
    }
    return { vp, oeil, droite: dr, haut: h, avant: f, focale: g, largeur, hauteur };
  };

  // Projette un point du cosmos sur l'écran. Rend [x, y, profondeur] en pixels, ou null s'il est derrière l'œil.
  C.projeter = function (vue, x, y, z) {
    const m = vue.vp;
    const w = m[3] * x + m[7] * y + m[11] * z + m[15];
    if (w <= 1e-6) return null;
    const px = (m[0] * x + m[4] * y + m[8] * z + m[12]) / w;
    const py = (m[1] * x + m[5] * y + m[9] * z + m[13]) / w;
    return [(px * 0.5 + 0.5) * vue.largeur, (0.5 - py * 0.5) * vue.hauteur, w];
  };

  // Diamètre à l'écran (en pixels) d'un point vu à la profondeur w. Même formule que dans rendu.js.
  C.EXPOSANT_TAILLE = 0.62;
  C.diametre = function (echelle, w) { return echelle * Math.pow(1 / Math.max(w, 0.001), C.EXPOSANT_TAILLE); };

  // Une adresse venue d'une donnée, avant d'en faire un lien. Rend ce qu'il faut en montrer, { court, entier }, ou null : elle reste du texte.
  //   refusées : autre chose que http(s) ; un compte devant le site (« https://openalex.org@ailleurs.test » mène à ailleurs.test) ;
  //              un site qui n'est pas public (cet ordinateur, une adresse chiffrée, le réseau de la maison : la même liste que _DU_WEB, dans lanceur/droits.py)
  //   montrées en signes simples : un site écrit dans un autre alphabet paraît tel que la machine le lit (« xn--… »), et un signe
  //              invisible, ou qui retourne l'écriture, par son code. « court » ne coupe jamais la fin du nom du site : c'est elle qui dit chez qui l'on va.
  C.adresseMontree = function (u) {
    let x;
    try { x = new URL(u); } catch (e) { return null; }
    if (!/^https?:$/.test(x.protocol) || x.username || x.password || !/\.[a-z][a-z0-9-]*\.?$/.test(x.hostname) || /\.(local|localhost|localdomain|internal|intranet|private|lan|home|corp|arpa)\.?$/.test(x.hostname)) return null;
    const site = x.host.replace(/^www\./, ''), suite = (x.pathname + x.search + x.hash).replace(/^\/$/, '');
    return { court: (site.length > 50 ? '…' + site.slice(-49) : site) + (suite.length > 50 ? suite.slice(0, 49) + '…' : suite), entier: C.signesSimples(u) ? u : x.href };
  };
  C.signesSimples = (t) => /^[!-~]+$/.test(t);
})(typeof window !== 'undefined' ? (window.Cosmos = window.Cosmos || {}) : module.exports);

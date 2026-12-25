// rendu.js — dessin du cosmos avec la carte graphique (WebGL 2).
// Ne décide de rien : reçoit des points bruts (enregistrements de 16 + K octets), une caméra, et dessine.
// La déformation de l'espace (curseur d'expansion) est calculée ICI, par la carte graphique, pour chaque point :
// la même formule que Cosmos.rayon dans espace.js — les deux doivent rester identiques.
// La distance au centre aussi, quand le centre n'est pas celui d'origine : ressemblance du code du point (K = 32 octets,
// lus comme huit vec4 d'octets signés normalisés) au centre, puis table ressemblance -> distance ; pendant un changement
// de centre, mélange de l'ancien et du nouveau rayon. Même calcul que Cosmos.positionPoint (espace.js). Hors transition,
// un seul centre est calculé ; au centre d'origine, aucun (les attributs du code sont même coupés : lireCodes).
//
// Principe d'affichage à grande échelle : une cellule de l'espace peut contenir 500 000 points dont seuls
// quelques-uns sont chargés. Chaque point chargé « vaut » alors total / chargés points : il est dessiné plus large
// et sa lumière est réglée pour que la cellule garde la même clarté quel que soit le nombre de points chargés.
//
// Forme d'un point : un cœur net (petit disque plein, bord adouci sur un pixel réel) et, dès 3 pixels de tache, un halo
// faible autour. Le cœur fait qu'on voit un point ; le halo et le recouvrement des points font la lueur des zones denses.
//
//   Cosmos.rendu.init(toile)                         prépare tout ; rend false si WebGL 2 manque
//   Cosmos.rendu.creerCouche(cle, base, capacite, T, k)   base : ArrayBuffer de base.bin ; capacite : points de détail possibles ;
//                                                    T : octets par point ; k : octets de code (32, ou 0 sans code)
//   Cosmos.rendu.ecrire(cle, place, octets)          range des points de détail dans la réserve de la couche
//   Cosmos.rendu.cellules(cle, tableau)              par cellule : [points chargés, points au total] (Float32Array)
//   Cosmos.rendu.lignes(sommets)                     sommets des anneaux
//   Cosmos.rendu.dessiner(scene)                     une image
//   Cosmos.rendu.lumiere()                           lumière moyenne de la dernière image (pour verifier.js)
//   Cosmos.rendu.memoire()                           octets de mémoire graphique pris par les points
(function (C) {
  'use strict';
  let gl, hdr = false, multi = null;
  let pPoints, pLignes, pEcran, vaoLignes, tLignes, cadre, texture, lt = 0, ht = 0;
  let texTables = null, tablesEcrites = [null, null];          // tables envoyées (ligne 0 : A, 1 : B), pour ne les renvoyer qu'au changement
  const couches = {};
  const LARGEUR_TEX = 512;
  const K = 32;                                // octets de code lus par point
  // ressemblance au centre X (A ou B) puis distance par sa table. La table est une petite texture (ligne 0 : A,
  // ligne 1 : B) : lue par texelFetch, sans indice variable dans un tableau d'uniformes (très lent par ANGLE/Direct3D).
  // (huit variables plutôt qu'un tableau local : un tableau indexé dans une boucle coûte cher par ANGLE/Direct3D)
  const parCentre = (X, ligne) => `
float ressemblance${X}(vec4 o0, vec4 o1, vec4 o2, vec4 o3, vec4 o4, vec4 o5, vec4 o6, vec4 o7) {
  return 127.0 * (dot(o0, u_p${X}[0]) + dot(o1, u_p${X}[1]) + dot(o2, u_p${X}[2]) + dot(o3, u_p${X}[3])
       + dot(o4, u_p${X}[4]) + dot(o5, u_p${X}[5]) + dot(o6, u_p${X}[6]) + dot(o7, u_p${X}[7]));
}
float table${X}(float r) {
  float f = clamp((r - u_b${X}.x) / (u_b${X}.y - u_b${X}.x), 0.0, 1.0) * ${(C.TABLE - 1).toFixed(1)};
  int i = min(int(f), ${C.TABLE - 2});
  float a = texelFetch(u_tables, ivec2(i, ${ligne}), 0).r, b = texelFetch(u_tables, ivec2(i + 1, ${ligne}), 0).r;
  return mix(a, b, f - float(i));
}`;

  const VS_POINTS = `#version 300 es
precision highp float;
precision highp int;
layout(location=0) in vec3 a_dir;
layout(location=1) in float a_d;
layout(location=2) in uint a_cat;
// les 32 octets du code, 4 par attribut, lus en octets signés normalisés (x / 127) : format natif des cartes graphiques.
// -128 est lu comme -127 (écart négligeable avec Cosmos.ressemblance, qui lit l'octet exact).
layout(location=3) in vec4 a_o0;
layout(location=4) in vec4 a_o1;
layout(location=5) in vec4 a_o2;
layout(location=6) in vec4 a_o3;
layout(location=7) in vec4 a_o4;
layout(location=8) in vec4 a_o5;
layout(location=9) in vec4 a_o6;
layout(location=10) in vec4 a_o7;
uniform float u_code;                         // 1 : la couche porte des codes
uniform vec4 u_pA[8];                         // centre A : poids des 32 octets (echelle × vecteur du centre)
uniform vec4 u_pB[8];
uniform sampler2D u_tables;                   // tables ressemblance -> distance (C.TABLE x 2 : A, B)
uniform vec2 u_bA;                            // bornes de la table (ressemblance de la première et de la dernière valeur)
uniform vec2 u_bB;
uniform float u_oA;                           // 1 : centre d'origine (distance stockée)
uniform float u_oB;
uniform float u_t;                            // 0 : centre A ; 1 : centre B ; entre les deux : transition
uniform mat4 u_vp;
uniform float u_force;       // déformation : force (0 = aucune)
uniform float u_sens;        // -1 : le lointain est rapproché ; +1 : repoussé
uniform float u_r0;          // rayon du cœur
uniform float u_k;           // aplatissement
uniform float u_px;          // pixels par unité d'espace, à une unité de l'œil
uniform float u_ref;         // échelle où la lumière est réglée, en pixels par unité d'espace (fixe : voir REF dans interface.js)
uniform float u_epaisseur[${C.N_COUCHES}];   // épaisseur de chaque tranche de distance, après déformation
uniform sampler2D u_cellules;                // par cellule : (points chargés, points au total)
uniform vec3 u_teintes[8];
uniform int u_masque;        // constellations affichées (un bit chacune)
uniform float u_energie;     // lumière d'une cellule d'un seul point
uniform float u_contraste;   // lumière d'une cellule = (nombre de points) puissance u_contraste : 1 = fidèle, 0.5 = les zones denses n'écrasent pas le reste
uniform float u_plancher;    // éclat minimal d'un point : il reste visible quand on s'approche
uniform float u_gras;        // taille relative
uniform float u_min;
uniform float u_max;
uniform float u_etoile;     // diamètre maximal d'un vrai point (cellule entièrement chargée)
uniform float u_foyer;      // profondeur de la cible, depuis l'œil
uniform float u_tranche;    // mise au point : épaisseur de la tranche de profondeur éclairée autour de la cible (immense = tout)
flat out vec3 v_coul;       // couleur et éclat du cœur
flat out vec3 v_forme;      // rayon de la tache, rayon extérieur du cœur (pixels réels), éclat du halo (part de celui du cœur)

float rayon(float d) {
  if (u_force < 1e-4) return d;
  float x = u_force * d;
  return (u_sens < 0.0 ? asinh(x) : sinh(x)) / u_force;
}

${parCentre('A', 0)}
${parCentre('B', 1)}

void main() {
  // distance au centre courant et place du point (Cosmos.positionPoint, espace.js). Hors transition, un seul centre est
  // calculé (u_t vaut 0 ou 1) ; au centre d'origine, aucun : la distance stockée sert telle quelle.
  float dA = a_d, dB = a_d;
  if (u_code > 0.5 && (u_oA < 0.5 && u_t < 1.0 || u_oB < 0.5 && u_t > 0.0)) {
    if (u_oA < 0.5 && u_t < 1.0) dA = tableA(ressemblanceA(a_o0, a_o1, a_o2, a_o3, a_o4, a_o5, a_o6, a_o7));
    if (u_oB < 0.5 && u_t > 0.0) dB = tableB(ressemblanceB(a_o0, a_o1, a_o2, a_o3, a_o4, a_o5, a_o6, a_o7));
  }
  float d = mix(dA, dB, u_t);
  float R = mix(rayon(dA), rayon(dB), u_t);
  vec3 p = normalize(vec3(a_dir.x, a_dir.y * u_k, a_dir.z)) * (u_r0 + R);
  R += u_r0;
  // cellule du point : même découpage que outils.cellules (Python) et Cosmos.cellule (JavaScript) ; elle se lit avec la
  // distance d'origine (c'est un rangement sur disque : le nombre de points chargés de la cellule est rangé là)
  vec3 A = abs(a_dir);
  int axe = (A.x >= A.y && A.x >= A.z) ? 0 : (A.y >= A.z ? 1 : 2);
  float majeur = axe == 0 ? a_dir.x : (axe == 1 ? a_dir.y : a_dir.z);
  vec2 autres = axe == 0 ? a_dir.yz : (axe == 1 ? a_dir.xz : a_dir.xy);
  vec2 uv = atan(autres / max(abs(majeur), 1e-9)) * 1.2732395447;
  ivec2 i = clamp(ivec2((uv + 1.0) * 0.5 * float(${C.N_FACE})), 0, ${C.N_FACE - 1});
  int tranche = clamp(int(a_d * float(${C.N_COUCHES})), 0, ${C.N_COUCHES - 1});
  int cel = (((axe * 2 + (majeur < 0.0 ? 1 : 0)) * ${C.N_FACE} + i.x) * ${C.N_FACE} + i.y) * ${C.N_COUCHES} + tranche;
  vec2 lc = texelFetch(u_cellules, ivec2(cel % ${LARGEUR_TEX}, cel / ${LARGEUR_TEX}), 0).rg;
  float charges = max(lc.x, 1.0);
  float total = max(lc.y, charges);
  float poids = total / charges;                            // ce point en représente « poids »

  int ici = clamp(int(d * float(${C.N_COUCHES})), 0, ${C.N_COUCHES - 1});   // tranche où le point se trouve vraiment
  gl_Position = u_vp * vec4(p, 1.0);
  // mise au point : quand on s'approche, ce qui est loin devant ou derrière la cible s'éteint (sinon il noie ce qu'on regarde)
  float ecart = (gl_Position.w - u_foyer) / u_tranche;
  float mise = exp(-ecart * ecart);
  if (mise < 0.004) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); gl_PointSize = 0.0; v_coul = v_forme = vec3(0.0); return; }
  float f = u_px / max(gl_Position.w, 1e-3);                // pixels par unité, à cette profondeur
  float large = R * ${(Math.PI / 2 / C.N_FACE).toFixed(6)};  // largeur de la cellule, ici
  float pas = pow(large * large * u_epaisseur[ici] / charges, 0.3333);   // écart moyen entre deux points chargés
  float voulu = f * pas * u_gras;
  float taille = clamp(voulu, u_min, poids < 1.5 ? u_etoile : u_max);   // cellule entièrement chargée : de vrais points, petits
  gl_PointSize = taille;
  // Lumière d'un point : celle de sa cellule, partagée entre ses points chargés et étalée sur la taille qu'aurait
  // le point à une échelle fixe. Elle ne dépend donc ni du nombre de points chargés, ni de la distance de l'œil, ni de l'écran :
  // une zone garde la même clarté quand on s'en approche, elle se résout seulement en points.
  float ref = u_ref * pas * u_gras;
  float eclat = u_energie * pow(total, u_contraste) / (charges * ref * ref);
  float r = voulu / taille;                                 // le point n'a pas pu être dessiné à sa taille :
  eclat *= clamp(r * r, 0.0, 12.0);                         // sa lumière totale est gardée (dans la limite de 12 fois)
  // éclat minimal : seulement quand les points sont assez espacés à l'écran pour être vus un à un (sinon, superposés
  // sur toute la profondeur, ils feraient une brume granuleuse)
  eclat = max(eclat, u_plancher * smoothstep(1.5 * u_min, 5.0 * u_min, voulu));
  int cat = int(a_cat & 7u);
  float visible = ((u_masque >> cat) & 1) == 1 ? 1.0 : 0.025;
  // Forme du point. « lumiere » : lumière totale de la tache (divisée par pi), celle sur laquelle la clarté du cosmos est
  // réglée : l'intégrale, sur le disque, de (exp(-a r2) + 0.22 g exp(-2.4 r2)) (1 - r2). Le cœur et le halo se la partagent :
  // changer leur taille ou leur part change la netteté, jamais la clarté d'une zone.
  float tache = 0.5 * taille, g = clamp((taille - 3.0) / 9.0, 0.0, 1.0), a = mix(2.6, 10.0, g);   // g : 0 petit point, 1 grand point
  float lumiere = tache * tache * (1.0 / a - (1.0 - exp(-a)) / (a * a) + 0.0569 * g);
  // rayon du cœur, en pixels réels : au moins 0.7 (plus petit, il scintillerait quand la vue bouge), et la tache le contient
  float coeur = min(max(taille * mix(0.17, 0.11, g), 0.7), tache - 0.5);
  float halo = 0.25 * g;                                    // part de la lumière donnée au halo
  float plein = (1.0 - halo) * lumiere / (coeur * coeur + 0.0833);   // éclat du disque (0.0833 : ce qu'ajoute son bord adouci)
  v_forme = vec3(tache, coeur + 0.5, 3.0 * halo * lumiere / (tache * tache * plein));
  v_coul = u_teintes[cat] * min(eclat, 40.0) * visible * mise * plein;
}`;

  const FS_POINTS = `#version 300 es
precision highp float;
flat in vec3 v_coul;
flat in vec3 v_forme;
out vec4 o;
void main() {
  float r = length(gl_PointCoord * 2.0 - 1.0);
  if (r > 1.0) discard;
  float bord = 1.0 - r * r;
  o = vec4(v_coul * (clamp(v_forme.y - r * v_forme.x, 0.0, 1.0) + v_forme.z * bord * bord), 1.0);
}`;

  const VS_LIGNES = `#version 300 es
precision highp float;
layout(location=0) in vec3 a_pos;
uniform mat4 u_vp;
void main() { gl_Position = u_vp * vec4(a_pos, 1.0); }`;

  const FS_LIGNES = `#version 300 es
precision highp float;
uniform vec3 u_coul;
out vec4 o;
void main() { o = vec4(u_coul, 1.0); }`;

  const VS_ECRAN = `#version 300 es
precision highp float;
out vec2 v_uv;
void main() {
  vec2 c = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);
  v_uv = c * 0.5 + 0.5;
  gl_Position = vec4(c, 0.0, 1.0);
}`;

  // Mise en lumière finale : soleil, compression des fortes lumières (la teinte est gardée), fond.
  const FS_ECRAN = `#version 300 es
precision highp float;
uniform sampler2D u_tex;
uniform float u_expo;
uniform float u_cible;     // lumière moyenne visée : quand l'image en a davantage, l'exposition baisse d'elle-même
uniform float u_aspect;
uniform vec3 u_soleil;     // x, y : place à l'écran (0..1) ; z : rayon, en part de la hauteur
uniform float u_force_soleil;
in vec2 v_uv;
out vec4 o;
void main() {
  float moyenne = dot(textureLod(u_tex, vec2(0.5), 20.0).rgb, vec3(0.3333));   // dernière réduction de l'image = sa moyenne
  vec3 c = textureLod(u_tex, v_uv, 0.0).rgb * u_expo * min(1.0, u_cible / max(moyenne, 1e-4));
  vec2 q = (v_uv - u_soleil.xy) * vec2(u_aspect, 1.0);
  float r = length(q) / max(u_soleil.z, 1e-5);
  c += vec3(1.0, 0.80, 0.52) * u_force_soleil * (2.4 * exp(-r * r * 1.6) + 0.42 / (1.0 + r * r * 0.9));
  float m = max(c.r, max(c.g, c.b));
  vec3 t = c / (1.0 + m) * pow(m / (1.0 + m), 0.35);          // pied de courbe : les brumes faibles s'effacent, le contraste monte
  t = mix(t, vec3(1.0), smoothstep(3.0, 40.0, m) * 0.7);
  vec2 v = v_uv - 0.5;
  vec3 fond = mix(vec3(0.022, 0.027, 0.052), vec3(0.004, 0.005, 0.011), smoothstep(0.05, 0.8, length(v)));
  o = vec4(fond + t, 1.0);
}`;

  function programme(vs, fs, nom) {
    const p = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, source);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error('rendu.js, programme « ' + nom + ' » : ' + gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('rendu.js, programme « ' + nom + ' » : ' + gl.getProgramInfoLog(p));
    const u = {};
    const nb = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < nb; i++) { const nomU = gl.getActiveUniform(p, i).name.replace('[0]', ''); u[nomU] = gl.getUniformLocation(p, nomU); }
    return { p, u };
  }

  function init(toile) {
    gl = toile.getContext('webgl2', { antialias: false, alpha: false, depth: false, powerPreference: 'high-performance' });
    if (!gl) return false;
    hdr = !!(gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float'));
    multi = gl.getExtension('WEBGL_multi_draw');
    pPoints = programme(VS_POINTS, FS_POINTS, 'points');
    pLignes = programme(VS_LIGNES, FS_LIGNES, 'lignes');
    pEcran = programme(VS_ECRAN, FS_ECRAN, 'écran');
    vaoLignes = gl.createVertexArray();
    gl.bindVertexArray(vaoLignes);
    tLignes = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, tLignes);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(3), gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
    if (hdr) { cadre = gl.createFramebuffer(); texture = gl.createTexture(); }
    texTables = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texTables);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.R32F, C.TABLE, 2);
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
    gl.disable(gl.DEPTH_TEST);
    for (let a = 3; a < 11; a++) gl.vertexAttrib4f(a, 0, 0, 0, 0);   // couches sans code : valeur par défaut
    C.rendu.hdr = hdr;
    C.rendu.taille_max = gl.getParameter(gl.ALIASED_POINT_SIZE_RANGE)[1];
    return true;
  }

  // Enregistrements de 16 + K octets -> deux suites : les 16 premiers octets de chaque point, et son code (K octets).
  function separer(octets, T) {
    const src = octets.byteOffset % 4 ? new Uint8Array(octets) : octets;      // octets : Uint8Array ; copie si mal aligné
    const s = new Uint32Array(src.buffer, src.byteOffset, src.byteLength >> 2);
    const n = s.length / (T >> 2), a = new Uint32Array(n * 4), c = new Uint32Array(n * (K >> 2)), m = T >> 2;
    for (let i = 0, j = 0; i < n; i++, j += m) {
      a[i * 4] = s[j]; a[i * 4 + 1] = s[j + 1]; a[i * 4 + 2] = s[j + 2]; a[i * 4 + 3] = s[j + 3];
      for (let q = 0; q < 8; q++) c[i * 8 + q] = s[j + 4 + q];
    }
    return [a, c];
  }

  // Un tampon de points : les 16 premiers octets de chaque point (place, catégorie…) et, à part, son code de K octets.
  // Deux tampons plutôt qu'un seul de 48 octets par point (banc_centre de verifier.js, carte graphique ordinaire et partagée, ~3,3 M points) :
  // entrelacé, 25 ms par image au centre d'origine et ~120 ms sous un autre centre ; séparé, 17 ms et ~80 ms. Le coût
  // sous un autre centre suit les octets de code lus (16 octets : ~41 ms) : c'est la lecture, pas le calcul.
  // donnees : ArrayBuffer d'enregistrements de T octets, ou nombre de points à réserver.
  function tamponPoints(donnees, usage, T, k) {
    const avecCodes = k === K, n = typeof donnees === 'number' ? donnees : donnees.byteLength / T;
    const [a, c] = typeof donnees === 'number' ? [n * 16, n * K] : avecCodes ? separer(new Uint8Array(donnees), T) : [new Uint8Array(donnees), null];
    const vao = gl.createVertexArray(), t = gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, t);
    gl.bufferData(gl.ARRAY_BUFFER, a, usage);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.SHORT, true, 16, 0);
    gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 1, gl.UNSIGNED_SHORT, true, 16, 6);
    gl.enableVertexAttribArray(2); gl.vertexAttribIPointer(2, 1, gl.UNSIGNED_BYTE, 16, 12);
    let tc = null;
    if (avecCodes) {
      tc = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, tc);
      gl.bufferData(gl.ARRAY_BUFFER, c, usage);
      for (let j = 0; j < 8; j++) { gl.enableVertexAttribArray(3 + j); gl.vertexAttribPointer(3 + j, 4, gl.BYTE, true, K, 4 * j); }
    }
    gl.bindVertexArray(null);
    return { vao, t, tc, avecCodes, codes: avecCodes };
  }

  // Au centre d'origine, le code n'est pas lu : ses attributs sont coupés (valeur par défaut). À appeler, le tampon lié.
  function lireCodes(tampon, oui) {
    if (!tampon.avecCodes || tampon.codes === oui) return;
    for (let a = 3; a < 11; a++) oui ? gl.enableVertexAttribArray(a) : gl.disableVertexAttribArray(a);
    tampon.codes = oui;
  }

  // T : octets par point ; k : octets de code (0 : la couche ne bouge pas quand le centre change)
  function creerCouche(cle, base, capacite, T, k) {
    T = T || 16; k = k === K ? K : 0;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RG32F, LARGEUR_TEX, Math.ceil(C.NB_CELLULES / LARGEUR_TEX));
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.NEAREST);
    couches[cle] = { base: tamponPoints(base, gl.STATIC_DRAW, T, k), nBase: base.byteLength / T, T, k,
      reserve: capacite ? tamponPoints(capacite, gl.DYNAMIC_DRAW, T, k) : null, capaciteReserve: capacite || 0, tex };
  }

  // Range des points (enregistrements de T octets) dans la réserve d'une couche, à partir de la place « place ».
  function ecrire(cle, place, octets) {
    const g = couches[cle], r = g.reserve;
    if (!r.tc) { gl.bindBuffer(gl.ARRAY_BUFFER, r.t); gl.bufferSubData(gl.ARRAY_BUFFER, place * 16, new Uint8Array(octets)); return; }
    const [a, c] = separer(octets instanceof ArrayBuffer ? new Uint8Array(octets) : octets, g.T);
    gl.bindBuffer(gl.ARRAY_BUFFER, r.t); gl.bufferSubData(gl.ARRAY_BUFFER, place * 16, a);
    gl.bindBuffer(gl.ARRAY_BUFFER, r.tc); gl.bufferSubData(gl.ARRAY_BUFFER, place * K, c);
  }

  // Mémoire graphique prise par les points (octets) : pour verifier.js et le réglage des capacités.
  function memoire() {
    let s = 0;
    for (const c of Object.values(couches)) s += (c.nBase + (c.reserve ? c.capaciteReserve || 0 : 0)) * c.T;
    return s;
  }

  function cellules(cle, tableau) {
    gl.bindTexture(gl.TEXTURE_2D, couches[cle].tex);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, LARGEUR_TEX, Math.ceil(C.NB_CELLULES / LARGEUR_TEX), gl.RG, gl.FLOAT, tableau);
  }

  function lignes(sommets) { gl.bindBuffer(gl.ARRAY_BUFFER, tLignes); gl.bufferData(gl.ARRAY_BUFFER, sommets, gl.DYNAMIC_DRAW); }

  function preparerCadre(l, h) {
    if (l === lt && h === ht) return;
    lt = l; ht = h;
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, l, h, 0, gl.RGBA, gl.HALF_FLOAT, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST_MIPMAP_NEAREST);   // les réductions servent à mesurer la lumière moyenne
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.bindFramebuffer(gl.FRAMEBUFFER, cadre);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) { hdr = false; C.rendu.hdr = false; }
  }

  // scene = { vp, largeur, hauteur (pixels réels), px, ref (échelle de réglage de la lumière), foyer, tranche (mise au point), e, k, teintes (Float32Array 24), masque, expo, cible (lumière moyenne visée),
  //           soleil: [x, y, rayon] | null, traits: [{ debut, nombre, couleur }],
  //           couches: [{ cle, energie, contraste, plancher, gras, min, etoile, max, debuts: Int32Array, nombres: Int32Array, nb }],
  //           centre: { a, b, t } (voir Cosmos.distancePoint ; absent = centre d'origine) }
  function dessiner(s) {
    const l = s.largeur, h = s.hauteur;
    if (hdr) preparerCadre(l, h);
    gl.bindFramebuffer(gl.FRAMEBUFFER, hdr ? cadre : null);
    gl.viewport(0, 0, l, h);
    gl.clearColor(hdr ? 0 : 0.012, hdr ? 0 : 0.014, hdr ? 0 : 0.03, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);

    gl.useProgram(pLignes.p);
    gl.uniformMatrix4fv(pLignes.u.u_vp, false, s.vp);
    gl.bindVertexArray(vaoLignes);
    for (const t of s.traits || []) { gl.uniform3fv(pLignes.u.u_coul, t.couleur); gl.drawArrays(gl.LINE_LOOP, t.debut, t.nombre); }

    const u = pPoints.u, force = C.force(s.e);
    gl.useProgram(pPoints.p);
    gl.uniformMatrix4fv(u.u_vp, false, s.vp);
    gl.uniform1f(u.u_force, force);
    gl.uniform1f(u.u_sens, s.e < 0 ? -1 : 1);
    gl.uniform1f(u.u_r0, C.R0);
    gl.uniform1f(u.u_k, s.k);
    gl.uniform1f(u.u_px, s.px);
    gl.uniform1f(u.u_ref, s.ref);
    gl.uniform1f(u.u_foyer, s.foyer);
    gl.uniform1f(u.u_tranche, s.tranche);
    const ep = new Float32Array(C.N_COUCHES);
    for (let i = 0; i < C.N_COUCHES; i++) ep[i] = Math.max(1e-5, C.rayon((i + 1) / C.N_COUCHES, s.e) - C.rayon(i / C.N_COUCHES, s.e));
    gl.uniform1fv(u.u_epaisseur, ep);
    gl.uniform3fv(u.u_teintes, s.teintes);
    gl.uniform1i(u.u_masque, s.masque);
    gl.uniform1i(u.u_cellules, 1);
    // centre : A, B et l'avancée de la transition (sans état de centre : celui d'origine)
    const ct = s.centre || { a: { origine: true }, b: { origine: true }, t: 0 };
    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D, texTables);
    gl.uniform1i(u.u_tables, 2);
    [['A', ct.a], ['B', ct.b]].forEach(([X, c], ligne) => {
      gl.uniform1f(u['u_o' + X], c.origine ? 1 : 0);
      if (c.origine) return;
      gl.uniform4fv(u['u_p' + X], c.poids);
      gl.uniform2f(u['u_b' + X], c.table.bas, c.table.haut);
      if (tablesEcrites[ligne] !== c.table.v) {
        gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, ligne, C.TABLE, 1, gl.RED, gl.FLOAT, c.table.v);
        tablesEcrites[ligne] = c.table.v;
      }
    });
    const t = Math.min(1, Math.max(0, ct.t));
    gl.uniform1f(u.u_t, t);
    // aucun centre calculé (origine seule) : le code des points n'est pas lu
    const origine = t >= 1 ? !!ct.b.origine : t <= 0 ? !!ct.a.origine : !!(ct.a.origine && ct.b.origine);
    gl.activeTexture(gl.TEXTURE1);
    for (const c of s.couches) {
      const g = couches[c.cle];
      if (!g) continue;
      gl.uniform1f(u.u_code, g.k ? 1 : 0);
      gl.bindTexture(gl.TEXTURE_2D, g.tex);
      gl.uniform1f(u.u_energie, c.energie * (hdr ? 1 : 0.45));
      gl.uniform1f(u.u_plancher, c.plancher * (hdr ? 1 : 0.45));
      gl.uniform1f(u.u_contraste, c.contraste);
      gl.uniform1f(u.u_gras, c.gras);
      gl.uniform1f(u.u_min, c.min);
      gl.uniform1f(u.u_max, Math.min(c.max, C.rendu.taille_max));
      gl.uniform1f(u.u_etoile, c.etoile);
      gl.bindVertexArray(g.base.vao);
      lireCodes(g.base, !origine);
      gl.drawArrays(gl.POINTS, 0, g.nBase);
      if (g.reserve && c.nb) {
        gl.bindVertexArray(g.reserve.vao);
        lireCodes(g.reserve, !origine);
        if (multi) multi.multiDrawArraysWEBGL(gl.POINTS, c.debuts, 0, c.nombres, 0, c.nb);
        else for (let i = 0; i < c.nb; i++) gl.drawArrays(gl.POINTS, c.debuts[i], c.nombres[i]);
      }
    }
    gl.bindVertexArray(null);
    gl.activeTexture(gl.TEXTURE0);
    gl.disable(gl.BLEND);
    if (!hdr) return;

    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, l, h);
    gl.useProgram(pEcran.p);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.uniform1i(pEcran.u.u_tex, 0);
    gl.uniform1f(pEcran.u.u_expo, s.expo);
    gl.uniform1f(pEcran.u.u_cible, s.cible);
    gl.uniform1f(pEcran.u.u_aspect, l / h);
    gl.uniform3fv(pEcran.u.u_soleil, s.soleil || [0, 0, 0]);
    gl.uniform1f(pEcran.u.u_force_soleil, s.soleil ? 1 : 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  // Lumière moyenne de la dernière image, avant exposition : un nombre pour juger une vue sans la regarder.
  function lumiere() {
    if (!hdr || !lt) return 0;
    const f = gl.createFramebuffer(), v = new Float32Array(4);
    gl.bindFramebuffer(gl.FRAMEBUFFER, f);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, Math.floor(Math.log2(Math.max(lt, ht))));
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.FLOAT, v);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.deleteFramebuffer(f);
    return (v[0] + v[1] + v[2]) / 3;
  }

  C.rendu = { init, creerCouche, ecrire, cellules, lignes, dessiner, lumiere, memoire, K, hdr: false, taille_max: 64 };
})(window.Cosmos = window.Cosmos || {});

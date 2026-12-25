// couches.js — les couches de points (sujets, moissons, publications) et leur chargement progressif.
// Format des fichiers : voir l'en-tête de cosmos/vitrine.py. Rien n'est dessiné ici : ce module dit à rendu.js quoi afficher.
//
// Principe : l'espace est découpé en cellules (espace.js). Au départ, seuls les 16 premiers points de chaque
// cellule sont chargés (base.bin). Quand une cellule occupe beaucoup de place à l'écran, on charge la suite
// de ses points (16 -> 64 -> 256 -> … -> tous). Ces lectures sont groupées : une seule requête pour des milliers
// de cellules (voir do_POST dans serveur.py). Les points d'une cellule étant rangés au hasard, tout début de
// cellule est un échantillon honnête. La mémoire est comptée : la réserve de détail a une taille fixe, et le
// détail demandé partout baisse d'un cran quand la vue en voudrait plus qu'elle ne contient.
//
// Centre réglable : une cellule est rangée par sa direction et sa distance au centre d'ORIGINE (son numéro ne change
// jamais : c'est un rangement sur disque). Quand le centre change, ses points s'étalent le long de sa direction :
// leurs distances au nouveau centre (calculées sur ses points de base) donnent la place de la cellule et son étendue,
// qui servent au chargement progressif et au pointage.
//
// Édition légère (cosmos/vitrine.py ; cellules.json porte alors « legere ») : un extrait des mêmes points, en fichiers
// entiers et comprimés, sans plage d'octets ni lecture groupée. Une cellule garde son nombre total de points (compte, qui
// donne le poids de chaque point), mais on ne peut en charger que dispo. Tout le reste est commun.
//
//   Cosmos.Couche            une couche ; voir le constructeur
//   couche.viser(vue)        décide quelles cellules détailler pour la vue courante et lance les lectures
//   couche.recentrer(c)      nouveau centre visé ({ origine, poids, table }) : place des cellules
//   couche.sousLePoint(...)  le point chargé le plus proche d'un endroit de l'écran
//   couche.texte(i, r)       promesse du texte d'un point (cellule i, rang r) : tableau de champs
//   couche.retrouver(q)      promesse du point de direction et de distance d'origine données (lieux de l'adresse)
//   Cosmos.lireBase(...)     promesse des points de base d'une couche, dans la forme qu'attend le constructeur
(function (C) {
  'use strict';
  const LOTS_MAX = 3;                                          // lectures groupées simultanées par couche
  const LOT_CELLULES = 4000, LOT_POINTS = 160000;              // taille d'une lecture groupée : cellules, points
  const LOT_PAQUETS = 6, PAQUETS_GARDES = 48;                  // édition légère : fichiers par lecture, fichiers gardés ouverts

  async function plage(adresse, debut, fin) {                   // octets [debut, fin[ d'un fichier
    if (fin <= debut) return new ArrayBuffer(0);
    const r = await fetch(adresse, { headers: { Range: 'bytes=' + debut + '-' + (fin - 1) } });
    if (!r.ok) throw new Error('lecture impossible : ' + adresse + ' (' + r.status + ')');
    return r.arrayBuffer();
  }

  // Un fichier entier, décompressé s'il l'est (gzip : premiers octets 1f 8b ; un hébergeur a pu le décompresser avant nous).
  async function fichier(adresse) {
    const r = await fetch(adresse);
    if (!r.ok) throw new Error('lecture impossible : ' + adresse + ' (' + r.status + ')');
    const b = await r.arrayBuffer(), t = new Uint8Array(b, 0, Math.min(2, b.byteLength));
    if (t[0] !== 0x1f || t[1] !== 0x8b) return b;
    if (typeof DecompressionStream === 'undefined') throw new Error('navigateur trop ancien pour ouvrir l\'édition légère (il en faut un de 2023 ou plus récent)');
    return new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  }

  // Octets rangés par plans (tous les premiers octets, puis tous les deuxièmes…) -> enregistrements de T octets.
  function deplier(tampon, T) {
    const p = new Uint8Array(tampon), n = p.length / T, s = new Uint8Array(p.length);
    for (let b = 0, k = 0; b < T; b++) for (let o = b; o < p.length; o += T) s[o] = p[k++];
    if (n !== Math.floor(n)) throw new Error('fichier de points incomplet');
    return s;
  }

  // Points de base d'une couche (ArrayBuffer d'enregistrements), pour la carte complète comme pour l'édition légère.
  async function lireBase(infos, adresse) {
    const b = await fichier(adresse + 'base.bin');
    return infos.legere ? deplier(b, infos.octets).buffer : b;
  }

  // Édition légère : où sont, dans les paquets, les points et les textes de chaque cellule (format : tête de vitrine.py).
  class Extrait {
    constructor(couche, legere) {
      const nc = couche.nc;
      this.couche = couche; this.niveaux = legere.niveaux; this.cotes = legere.cotes;
      this.gardes = new Map();                                 // adresse -> promesse d'un fichier ouvert, les derniers servis
      this.paquets = []; this.places = [];                     // par palier : paquet de chaque cellule, et son rang de départ dedans
      for (let k = 0; k < this.niveaux.length; k++) {
        const paquet = new Uint16Array(nc), place = new Uint32Array(nc), plein = new Uint32Array(6 * C.N_FACE * C.N_FACE);
        for (let i = 0; i < nc; i++) {
          const w = paquet[i] = Extrait.paquet(couche.num[i], this.cotes[k]);
          place[i] = plein[w]; plein[w] += this.fin(i, k) - this.debut(i, k);
        }
        this.paquets.push(paquet); this.places.push(place);
      }
    }
    static paquet(num, cote) {                                 // même calcul que paquet_de (vitrine.py)
      const r = Math.floor(num / C.N_COUCHES), n = C.N_FACE / cote, N = C.N_FACE;
      return (Math.floor(r / (N * N)) * n + Math.floor(Math.floor(r / N) % N / cote)) * n + Math.floor(r % N / cote);
    }
    debut(i, k) { return k ? Math.min(this.couche.compte[i], this.niveaux[k - 1]) : 0; }
    fin(i, k) { return Math.min(this.couche.compte[i], this.niveaux[k]); }
    palier(r) { let k = 0; while (r >= this.niveaux[k]) k++; return k; }   // palier du point de rang r

    // Un paquet ouvert ; genre : 'p' (points) ou 't' (textes). Les derniers servis restent en mémoire.
    ouvrir(genre, k, w) {
      const nom = genre + k + '/' + String(w).padStart(4, '0') + '.bin';
      let p = this.gardes.get(nom);
      if (p) this.gardes.delete(nom);
      else {
        p = fichier(this.couche.adresse + nom).then((b) => (genre === 'p' ? deplier(b, this.couche.T) : b));
        p.catch(() => { if (this.gardes.get(nom) === p) this.gardes.delete(nom); });   // un échec n'est pas gardé : on réessaiera
      }
      this.gardes.set(nom, p);
      if (this.gardes.size > PAQUETS_GARDES) this.gardes.delete(this.gardes.keys().next().value);
      return p;
    }

    // Points de rang depuis à jusque de chaque cellule demandée, bout à bout dans l'ordre demandé.
    async points(cibles) {
      const T = this.couche.T, morceaux = [];
      let total = 0;
      for (const c of cibles) {
        for (let k = 1; k < this.niveaux.length; k++) {
          const a = Math.max(c.depuis, this.debut(c.i, k)), b = Math.min(c.jusque, this.fin(c.i, k));
          if (b > a) morceaux.push({ k, w: this.paquets[k][c.i], o: this.places[k][c.i] + a - this.debut(c.i, k), n: b - a, vers: total + a - c.depuis });
        }
        total += c.jusque - c.depuis;
      }
      const sortie = new Uint8Array(total * T);
      await Promise.all(morceaux.map(async (m) => { const p = await this.ouvrir('p', m.k, m.w); sortie.set(p.subarray(m.o * T, (m.o + m.n) * T), m.vers * T); }));
      return sortie;
    }

    async texte(i, r) {                                         // octets du texte d'un point
      const k = this.palier(r), b = await this.ouvrir('t', k, this.paquets[k][i]), n = new Uint32Array(b, 0, 1)[0];
      const longueurs = new Uint32Array(b, 4, n), rang = this.places[k][i] + r - this.debut(i, k);
      let o = 4 + 4 * n;
      for (let j = 0; j < rang; j++) o += longueurs[j];
      return new Uint8Array(b, o, longueurs[rang]);
    }
  }

  // Réserve : gère les places libres du tampon de points de détail sur la carte graphique.
  class Reserve {
    constructor(capacite) { this.capacite = capacite; this.libres = capacite ? [[0, capacite]] : []; this.pris = 0; }
    prendre(taille) {
      for (let i = 0; i < this.libres.length; i++) {
        const b = this.libres[i];
        if (b[1] >= taille) {
          const place = b[0];
          if (b[1] === taille) this.libres.splice(i, 1); else { b[0] += taille; b[1] -= taille; }
          this.pris += taille;
          return place;
        }
      }
      return -1;
    }
    rendre(place, taille) {
      let i = 0;
      while (i < this.libres.length && this.libres[i][0] < place) i++;
      this.libres.splice(i, 0, [place, taille]);
      if (i + 1 < this.libres.length && place + taille === this.libres[i + 1][0]) { this.libres[i][1] += this.libres[i + 1][1]; this.libres.splice(i + 1, 1); }
      if (i > 0 && this.libres[i - 1][0] + this.libres[i - 1][1] === place) { this.libres[i - 1][1] += this.libres[i][1]; this.libres.splice(i, 1); }
      this.pris -= taille;
    }
  }

  class Couche {
    // cle : 'sujets' | 'moissons' | 'oa' ; infos : contenu de cellules.json ; base : ArrayBuffer rendu par lireBase ;
    // capacite : nombre maximal de points de détail gardés en mémoire ; adresse : dossier des fichiers de la couche.
    constructor(cle, infos, base, capacite, adresse) {
      const entier = (x, a, b) => Number.isInteger(x) && x >= a && x <= b;   // des nombres écrits ailleurs : zéro point de base ferait tourner niveau() sans fin
      if (!entier(infos.base, 1, 1e6) || !entier(infos.octets || 16, 16, 256) || !Array.isArray(infos.cellules)
        || !infos.cellules.every((c) => Array.isArray(c) && entier(c[0], 0, C.NB_CELLULES - 1) && entier(c[1], 0, 2 ** 32 - 1))) throw new Error('fichier illisible : ' + adresse + 'cellules.json');
      Object.assign(this, { cle, nom: infos.nom, n: infos.n, champs: infos.champs, types: infos.types, themes: infos.themes, adresse, visible: true });
      this.T = infos.octets || 16;                             // octets par point
      this.K = infos.code === C.rendu.K ? infos.code : 0;      // octets de code (0 : la couche ne suit pas le centre)
      const nc = infos.cellules.length;
      this.nc = nc;
      this.base = infos.base;                                  // points de base par cellule (16 ; édition légère : premier palier)
      this.niveaux = infos.legere ? infos.legere.niveaux : null;
      const maximum = this.niveaux ? this.niveaux[this.niveaux.length - 1] : Infinity;
      this.num = new Uint32Array(nc); this.compte = new Uint32Array(nc); this.charge = new Uint32Array(nc);
      this.dispo = new Uint32Array(nc);                        // points qu'on peut charger : tous, ou ceux de l'extrait
      this.debutTexte = new Float64Array(nc); this.debutPoint = new Float64Array(nc); this.debutBase = new Uint32Array(nc);
      this.milieu = new Float32Array(nc * 4); this.pos = new Float32Array(nc * 3); this.rayonCel = new Float32Array(nc);
      this.voulu = new Uint32Array(nc); this.enCours = new Uint8Array(nc);
      this.souhait = new Float32Array(nc); this.bloque = new Uint32Array(nc);   // bloque[i] : niveau refusé faute de place
      this.detail = new Array(nc).fill(null);                  // { place, taille, octets } : points [base, chargés[
      this.rangDe = new Map();
      this.tex = new Float32Array(512 * Math.ceil(C.NB_CELLULES / 512) * 2);
      let p = 0, b = 0;
      infos.cellules.forEach((c, i) => {
        this.num[i] = c[0]; this.compte[i] = c[1]; this.debutTexte[i] = c[2] || 0;
        this.dispo[i] = Math.min(c[1], maximum);
        this.debutPoint[i] = p; this.debutBase[i] = b;
        const nb = Math.min(infos.base, c[1]);
        this.charge[i] = nb; p += c[1]; b += nb;
        this.milieu.set(C.milieuCellule(c[0]), i * 4);
        this.tex[c[0] * 2] = nb; this.tex[c[0] * 2 + 1] = c[1];
        this.rangDe.set(c[0], i);
      });
      this.nBase = b;
      this.nDispo = this.dispo.reduce((s, x) => s + x, 0);     // points montrables : n, ou la taille de l'extrait
      this.extrait = infos.legere ? new Extrait(this, infos.legere) : null;
      if (base.byteLength !== b * this.T) throw new Error('fichier incomplet : ' + adresse + 'base.bin');
      this.baseOctets = base;
      this.vueBase = new DataView(base);
      this.signesBase = new Int8Array(base);
      this.dirBase = new Int16Array(base, 0, base.byteLength >> 1);   // direction des points de base : Int16 0, 1, 2 de chaque point
      // points de base : leur cellule, leur poids (points qu'ils représentent), leur distance d'origine — pour caler la
      // table ressemblance -> distance et placer les cellules quand le centre change
      this.celBase = new Uint32Array(b); this.poidsBase = new Float32Array(b); this.dBase = new Float32Array(b);
      for (let i = 0; i < nc; i++) {
        const nb = this.charge[i];
        for (let j = 0; j < nb; j++) {
          const q = this.debutBase[i] + j;
          this.celBase[q] = i; this.poidsBase[q] = this.compte[i] / nb; this.dBase[q] = this.vueBase.getUint16(q * this.T + 6, true) / 65535;
        }
      }
      this.etendue = null;                                     // centre ≠ origine : par cellule, distances basse et haute de ses points
      this.bout = new Float32Array(nc * 6);                    // centre réglé : bouts bas et haut du fuseau de chaque cellule
      this.reserve = new Reserve(Math.min(capacite, this.nDispo - b));
      this.tient = this.nDispo - b <= capacite;                // la réserve peut contenir tous les points montrables
      this.toutCharger = !this.extrait && this.tient;       // petite couche : tout est chargé d'office (pas par le réseau)
      this.lectures = 0; this.sale = true; this.etat = ''; this.debuts = new Int32Array(0); this.nombres = new Int32Array(0); this.nb = 0;
      C.rendu.creerCouche(cle, base, this.reserve.capacite, this.T, this.K);
      C.rendu.cellules(cle, this.tex);
    }

    // Nombre de points à charger pour une cellule qui en a « total » et en mériterait « souhait » : base, puis 4 fois plus
    // à chaque pas, ou tout ; édition légère : le premier palier qui suffit.
    niveau(total, souhait) {
      if (this.niveaux) {
        for (const n of this.niveaux) if (n >= total || n >= souhait) return Math.min(n, total);
        return total;
      }
      let n = this.base;
      while (n < total && n < souhait) n *= 4;
      return Math.min(n, total);
    }

    // Ressemblance au centre (poids : Cosmos.poidsCentre) de chaque point de base.
    ressemblancesBase(poids) {
      const r = new Float32Array(this.nBase), o = this.signesBase, T = this.T;
      for (let q = 0; q < this.nBase; q++) r[q] = C.ressemblance(o, q * T + 16, poids);
      return r;
    }

    // Centre visé : { origine: true } ou { poids, table }. Les cellules prennent la place de leurs points.
    // r : ressemblances des points de base si elles sont déjà calculées.
    recentrer(c, r) {
      this.e = undefined;                                      // la place des cellules est à refaire
      this.vise = c;
      if (!this.K || !c || c.origine) { this.etendue = null; return; }
      r = r || this.ressemblancesBase(c.poids);
      const et = new Float32Array(this.nc * 2);
      for (let i = 0; i < this.nc; i++) { et[i * 2] = 1; et[i * 2 + 1] = 0; }
      for (let q = 0; q < this.nBase; q++) {
        const d = C.versDistance(r[q], c.table), i = this.celBase[q];
        if (d < et[i * 2]) et[i * 2] = d;
        if (d > et[i * 2 + 1]) et[i * 2 + 1] = d;
      }
      this.etendue = et;
    }

    // Place du milieu de chaque cellule pour la déformation courante (à refaire quand le curseur bouge).
    placer(e, k) {
      if (this.e === e && this.k === k) return;
      this.e = e; this.k = k;
      const ep = [];
      for (let t = 0; t < C.N_COUCHES; t++) ep.push(C.rayon((t + 1) / C.N_COUCHES, e) - C.rayon(t / C.N_COUCHES, e));
      const m = this.milieu, et = this.etendue;
      for (let i = 0; i < this.nc; i++) {
        const j = i * 4;
        if (!et) {
          C.position(m[j], m[j + 1], m[j + 2], m[j + 3], e, k, this.pos, i * 3);
          const R = C.R0 + C.rayon(m[j + 3], e);
          this.rayonCel[i] = 0.75 * Math.max(R * C.ANGLE_CELLULE, ep[this.num[i] % C.N_COUCHES]);   // rayon qui englobe la cellule
          continue;
        }
        // centre réglé : la cellule s'étire en un fuseau, de la distance la plus basse à la plus haute de ses points ;
        // ses deux bouts (bout) servent au chargement : vu dans l'axe, un fuseau proche du centre est court à l'écran
        // mais son bout bas est près du soleil, là où l'on regarde
        const Rb = C.R0 + C.rayon(et[i * 2], e), Rh = C.R0 + C.rayon(et[i * 2 + 1], e), R = (Rb + Rh) / 2;
        const y = m[j + 1] * k, nd = Math.hypot(m[j], y, m[j + 2]) || 1, ux = m[j] / nd, uy = y / nd, uz = m[j + 2] / nd;
        this.pos[i * 3] = ux * R; this.pos[i * 3 + 1] = uy * R; this.pos[i * 3 + 2] = uz * R;
        const b = this.bout, o = i * 6;
        b[o] = ux * Rb; b[o + 1] = uy * Rb; b[o + 2] = uz * Rb; b[o + 3] = ux * Rh; b[o + 4] = uy * Rh; b[o + 5] = uz * Rh;
        const large = 0.75 * R * C.ANGLE_CELLULE, long = (Rh - Rb) / 2 + large;
        this.rayonCel[i] = Math.max(large, long);
      }
    }

    // Ce que mérite un fuseau (centre réglé) : sa surface à l'écran (segment entre ses deux bouts, de la largeur d'une
    // cellule), éclairée par la mise au point au plus près de la tranche regardée. Rend des « points voulus ».
    souhaitFuseau(i, m, L, H, px, vue) {
      const b = this.bout, o = i * 6, A = C.ANGLE_CELLULE * 0.75;
      const proj = (x, y, z) => {
        const w = m[3] * x + m[7] * y + m[11] * z + m[15];
        return w > 1e-4 ? [((m[0] * x + m[4] * y + m[8] * z + m[12]) / w * 0.5 + 0.5) * L, (0.5 - (m[1] * x + m[5] * y + m[9] * z + m[13]) / w * 0.5) * H, w] : null;
      };
      const p = proj(b[o], b[o + 1], b[o + 2]), q = proj(b[o + 3], b[o + 4], b[o + 5]);
      if (!p && !q) return 0;
      const Rb = Math.hypot(b[o], b[o + 1], b[o + 2]), Rh = Math.hypot(b[o + 3], b[o + 4], b[o + 5]);
      const lp = p ? A * Rb * px / p[2] : 0, lq = q ? A * Rh * px / q[2] : 0, l = Math.max(lp, lq);   // demi-largeurs à l'écran
      const a = p || q, c = q || p;
      if (Math.max(a[0], c[0]) < -l || Math.min(a[0], c[0]) > L + l || Math.max(a[1], c[1]) < -l || Math.min(a[1], c[1]) > H + l) return 0;
      const surface = 2 * l * Math.hypot(a[0] - c[0], a[1] - c[1]) + 3.2 * l * l;
      const w0 = Math.min(a[2], c[2]), w1 = Math.max(a[2], c[2]);
      const ec = (vue.foyer < w0 ? w0 - vue.foyer : vue.foyer > w1 ? vue.foyer - w1 : 0) / vue.tranche;
      return surface / vue.pxParPoint * Math.max(0.03, Math.exp(-ec * ec));
    }

    // Décide quoi détailler. vue = { cam, e, k, pxParPoint (surface d'écran visée par point, en pixels carrés),
    //   part (part de la réserve à utiliser, de 0 à 1 : réglée sur la vitesse de la carte graphique),
    //   foyer, tranche (mise au point, comme dans rendu.js : le détail va à la tranche de profondeur qu'on regarde) }.
    viser(vue) {
      if (!this.visible) return;
      this.placer(vue.e, vue.k);
      const m = vue.cam.vp, L = vue.cam.largeur, H = vue.cam.hauteur, px = vue.cam.focale * H / 2, pos = this.pos;
      const souhait = this.souhait, dispo = this.dispo, base = this.base, nc = this.nc;
      // 1. ce que chaque cellule mériterait : sa surface à l'écran / la surface visée par point
      for (let i = 0; i < nc; i++) {
        let s = 0;
        if (dispo[i] > base) {
          if (this.toutCharger) s = Infinity;
          else if (this.etendue) s = this.souhaitFuseau(i, m, L, H, px, vue);
          else {
            const X = pos[i * 3], Y = pos[i * 3 + 1], Z = pos[i * 3 + 2];
            const w = m[3] * X + m[7] * Y + m[11] * Z + m[15];
            if (w > 1e-4) {
              const r = this.rayonCel[i] * px / w;
              const sx = ((m[0] * X + m[4] * Y + m[8] * Z + m[12]) / w * 0.5 + 0.5) * L;
              const sy = (0.5 - (m[1] * X + m[5] * Y + m[9] * Z + m[13]) / w * 0.5) * H;
              if (sx > -r && sx < L + r && sy > -r && sy < H + r) {
                const ec = (w - vue.foyer) / vue.tranche;
                s = 3.2 * r * r / vue.pxParPoint * Math.max(0.03, Math.exp(-ec * ec));
              }
            }
          }
        }
        souhait[i] = s;
      }
      // 2. la place est comptée : on cherche le plus petit « frein » (diviseur des souhaits) qui tient dans la réserve
      let frein = 1;
      const plafond = this.reserve.capacite * (this.toutCharger ? 1 : vue.part);
      if (!this.toutCharger) {
        const budget = (this.tient ? 1 : 0.85) * plafond;       // 0,85 : de quoi échanger des cellules quand tout ne tient pas
        const somme = (f) => { let t = 0; for (let i = 0; i < nc; i++) if (souhait[i] > base * f) t += this.niveau(dispo[i], souhait[i] / f) - base; return t; };
        if (somme(1) > budget) {
          let bas = 1, haut = 2;
          while (haut < 1e7 && somme(haut) > budget) { bas = haut; haut *= 2; }
          for (let n = 0; n < 5; n++) { const mi = Math.sqrt(bas * haut); if (somme(mi) > budget) bas = mi; else haut = mi; }
          frein = haut;
        }
      }
      this.frein = frein;
      // 3. les cellules à compléter, les plus en manque d'abord, lues par lots
      const demandes = [];
      for (let i = 0; i < nc; i++) {
        let voulu = souhait[i] > base * frein ? this.niveau(dispo[i], souhait[i] / frein) : Math.min(base, dispo[i]);
        // édition légère : un palier à la fois (le premier paquet arrivé se voit tout de suite), la suite au tour d'après
        if (this.extrait && voulu > this.charge[i]) voulu = Math.min(voulu, this.niveaux[this.extrait.palier(this.charge[i])]);
        this.voulu[i] = voulu;
        if (voulu > this.charge[i] && !this.enCours[i] && this.bloque[i] !== voulu) demandes.push(i);
      }
      if (this.reserve.pris > plafond) this.liberer(this.reserve.pris - 0.9 * plafond);   // la part a baissé : on rend le superflu
      demandes.sort((a, b) => this.voulu[b] / this.charge[b] - this.voulu[a] / this.charge[a]);
      if (this.extrait) { this.lireParPaquets(demandes); this.etat = demandes.length ? 'chargement' : ''; return; }
      let k = 0;
      while (k < demandes.length && this.lectures < LOTS_MAX) {
        const lot = [];
        for (let points = 0; k < demandes.length && lot.length < LOT_CELLULES && points < LOT_POINTS; k++) {
          lot.push(demandes[k]); points += this.voulu[demandes[k]] - this.charge[demandes[k]];
        }
        this.lireLot(lot);
      }
      this.etat = demandes.length ? 'chargement' : '';
    }

    // Édition légère : un lot = les cellules en attente de quelques paquets, en commençant par la plus en manque.
    lireParPaquets(demandes) {
      const x = this.extrait, parPaquet = new Map();
      for (const i of demandes) {
        const k = x.palier(this.charge[i]), cle = k * 65536 + x.paquets[k][i];
        if (!parPaquet.has(cle)) parPaquet.set(cle, []);
        parPaquet.get(cle).push(i);
      }
      const lots = [...parPaquet.values()];
      while (lots.length && this.lectures < LOTS_MAX) this.lireLot(lots.splice(0, LOT_PAQUETS).flat());
    }

    // Libère de la place en retirant le détail de cellules qui n'en ont plus besoin.
    liberer(besoin) {
      const candidats = [];
      for (let i = 0; i < this.nc; i++) if (this.detail[i] && !this.enCours[i] && this.voulu[i] < this.charge[i]) candidats.push(i);
      candidats.sort((a, b) => this.detail[b].taille - this.detail[a].taille);
      let rendu = 0;
      for (const i of candidats) {
        if (rendu >= besoin) break;
        const d = this.detail[i];
        this.reserve.rendre(d.place, d.taille); rendu += d.taille;
        this.detail[i] = null;
        this.charge[i] = Math.min(this.base, this.compte[i]);
        this.tex[this.num[i] * 2] = this.charge[i];
      }
      this.bloque.fill(0);
      this.sale = true;
    }

    // Lit en une seule requête la suite des points d'un lot de cellules (jusqu'à voulu[i] pour chacune).
    async lireLot(lot) {
      lot.sort((a, b) => a - b);                                // dans l'ordre du fichier : lecture en un seul passage
      const cibles = lot.map((i) => { this.enCours[i] = 1; return { i, depuis: this.charge[i], jusque: this.voulu[i] }; });
      this.lectures++;
      const T = this.T;
      try {
        if (this.extrait) { this.ranger(cibles, await this.extrait.points(cibles)); return; }
        const corps = cibles.map((c) => (this.debutPoint[c.i] + c.depuis) * T + '-' + (this.debutPoint[c.i] + c.jusque) * T).join(',');
        const r = await fetch(this.adresse + 'points.bin', { method: 'POST', body: corps });
        if (!r.ok) throw new Error('lecture impossible : ' + this.adresse + 'points.bin (' + r.status + ')');
        this.ranger(cibles, new Uint8Array(await r.arrayBuffer()));
      } catch (err) {
        console.warn(err.message);
      } finally { for (const i of lot) this.enCours[i] = 0; this.lectures--; }
    }

    // Range les points reçus : chaque cellule reçoit une nouvelle place dans la réserve, avec ses anciens points devant.
    ranger(cibles, recu) {
      const T = this.T;
      let besoin = 0;
      for (const c of cibles) besoin += c.jusque - c.depuis;
      if (recu.length !== besoin * T) throw new Error('lecture incomplète : ' + this.adresse + 'points.bin');
      const libre = this.reserve.capacite - this.reserve.pris;
      if (besoin > libre) this.liberer(besoin - libre);
      const ecrits = [];
      let o = 0, tasse = false;
      for (const c of cibles) {
        const i = c.i, base = Math.min(this.base, this.compte[i]), ancien = this.detail[i], taille = c.jusque - base;
        const neuf = recu.subarray(o, o + (c.jusque - c.depuis) * T);
        o += neuf.length;
        if (ancien) { this.reserve.rendre(ancien.place, ancien.taille); this.detail[i] = null; }
        let place = this.reserve.prendre(taille);
        if (place < 0 && !tasse && this.reserve.capacite - this.reserve.pris >= taille) { this.tasser(); tasse = true; place = this.reserve.prendre(taille); }
        if (place < 0) {                                        // plus de place : la cellule garde ce qu'elle avait
          // place seulement morcelée (déjà tassée une fois pour ce lot) : la cellule n'est pas bloquée, le lot suivant tassera
          if (this.reserve.capacite - this.reserve.pris < taille) this.bloque[i] = c.jusque;
          if (ancien) { ancien.place = this.reserve.prendre(ancien.taille); this.detail[i] = ancien; ecrits.push(ancien); }
          continue;
        }
        const octets = new Uint8Array(taille * T);
        if (ancien) octets.set(new Uint8Array(ancien.octets), 0);
        octets.set(neuf, (c.depuis - base) * T);
        this.detail[i] = { place, taille, octets: octets.buffer };
        ecrits.push(this.detail[i]);
        this.charge[i] = c.jusque;
        this.tex[this.num[i] * 2] = c.jusque;
      }
      this.envoyer(ecrits);
      this.sale = true;
    }

    // Tasse la réserve : tous les détails bout à bout (quand la place libre est trop morcelée pour servir).
    tasser() {
      const vivants = this.detail.filter((d) => d).sort((a, b) => a.place - b.place);
      let p = 0;
      for (const d of vivants) { d.place = p; p += d.taille; }
      this.reserve.libres = p < this.reserve.capacite ? [[p, this.reserve.capacite - p]] : [];
      this.envoyer(vivants);
    }

    // Envoie des détails à la carte graphique, d'un seul bloc pour ceux qui se suivent.
    envoyer(liste) {
      const T = this.T;
      liste.sort((a, b) => a.place - b.place);
      for (let a = 0; a < liste.length;) {
        let b = a + 1, fin = liste[a].place + liste[a].taille;
        while (b < liste.length && liste[b].place === fin) fin += liste[b++].taille;
        const bloc = new Uint8Array((fin - liste[a].place) * T);
        for (let j = a, o = 0; j < b; j++) { bloc.set(new Uint8Array(liste[j].octets), o); o += liste[j].taille * T; }
        C.rendu.ecrire(this.cle, liste[a].place, bloc.buffer);
        a = b;
      }
    }

    // Avant de dessiner : met à jour ce que la carte graphique doit savoir (une fois par changement).
    preparer() {
      if (!this.sale) return;
      this.sale = false;
      C.rendu.cellules(this.cle, this.tex);
      const vivants = [];
      for (let i = 0; i < this.nc; i++) if (this.detail[i]) vivants.push(this.detail[i]);
      vivants.sort((a, b) => a.place - b.place);
      const debuts = [], nombres = [];                         // plages voisines fusionnées : moins d'appels de dessin
      for (const d of vivants) {
        if (debuts.length && debuts[debuts.length - 1] + nombres[nombres.length - 1] === d.place) nombres[nombres.length - 1] += d.taille;
        else { debuts.push(d.place); nombres.push(d.taille); }
      }
      this.debuts = Int32Array.from(debuts); this.nombres = Int32Array.from(nombres); this.nb = debuts.length;
    }

    get charges() { return this.nBase + this.reserve.pris; }

    // Lit le point de rang r de la cellule i s'il est chargé : { dx, dy, dz, d, id, cat, type, annee, exemplaires, code }.
    point(i, r) {
      const base = Math.min(this.base, this.compte[i]);
      if (r < base) return this.decoder(this.baseOctets, (this.debutBase[i] + r) * this.T);
      if (this.detail[i] && r < this.charge[i]) return this.decoder(this.detail[i].octets, (r - base) * this.T);
      return null;
    }

    // Un enregistrement -> objet. code : copie des K octets du code (Int8Array), absent si la couche n'en a pas.
    decoder(tampon, k) {
      const vue = new DataView(tampon), c = vue.getUint8(k + 12), an = vue.getUint8(k + 14);
      const p = { dx: vue.getInt16(k, true) / 32767, dy: vue.getInt16(k + 2, true) / 32767, dz: vue.getInt16(k + 4, true) / 32767,
        d: vue.getUint16(k + 6, true) / 65535, id: vue.getUint32(k + 8, true) + (c >> 3) * 4294967296, cat: c & 7,
        type: vue.getUint8(k + 13), annee: an ? an + 1870 : 0, exemplaires: Math.round(Math.pow(2, vue.getUint8(k + 15) / 8)) };
      if (this.K) p.code = new Int8Array(tampon.slice(k + 16, k + 16 + this.K));
      return p;
    }

    // Un point quelconque, même non chargé (lecture de son enregistrement).
    async pointLointain(i, r) {
      const p = this.point(i, r);
      if (p) return p;
      if (this.extrait) return this.decoder((await this.extrait.points([{ i, depuis: r, jusque: r + 1 }])).buffer, 0);
      const o = await plage(this.adresse + 'points.bin', (this.debutPoint[i] + r) * this.T, (this.debutPoint[i] + r + 1) * this.T);
      return this.decoder(o, 0);
    }

    // Le point dont la direction et la distance d'origine sont celles de q (à l'arrondi de l'adresse près), cherché dans
    // sa cellule : d'abord parmi les points de base, puis en lisant la cellule par morceaux. On s'arrête à un point qui ne
    // diffère que par l'arrondi (4 décimales, plus celui des tuiles) ; sinon, le plus proche de la cellule s'il est tout
    // près. Rend { i, r, p, ecart } ou null.
    async retrouver(q) {
      const i = this.rangDe.get(C.cellule(q.dx, q.dy, q.dz, q.d));
      if (i === undefined) return null;
      const T = this.T, PRES = 1e-3, ARRONDI = 1.35e-4;
      let retenu = null;
      const chercher = (tampon, k0, nb, r0) => {               // garde le meilleur ; vrai : c'est lui, inutile de lire la suite
        const vue = new DataView(tampon);
        let mieux = retenu ? retenu.ecart : PRES, trouve = -1;
        for (let j = 0; j < nb; j++) {
          const o = k0 + j * T;
          const e = Math.max(Math.abs(vue.getInt16(o, true) / 32767 - q.dx), Math.abs(vue.getInt16(o + 2, true) / 32767 - q.dy),
            Math.abs(vue.getInt16(o + 4, true) / 32767 - q.dz)) + Math.abs(vue.getUint16(o + 6, true) / 65535 - q.d);
          if (e < mieux) { mieux = e; trouve = j; }
        }
        if (trouve >= 0) retenu = { i, r: r0 + trouve, p: this.decoder(tampon, k0 + trouve * T), ecart: mieux };
        return !!retenu && retenu.ecart <= ARRONDI;
      };
      const base = Math.min(this.base, this.compte[i]);
      if (chercher(this.baseOctets, this.debutBase[i] * T, base, 0)) return retenu;
      for (let a = base; a < this.dispo[i]; a += 16384) {
        const b = Math.min(this.dispo[i], a + 16384);
        const o = this.extrait ? (await this.extrait.points([{ i, depuis: a, jusque: b }])).buffer
          : await plage(this.adresse + 'points.bin', (this.debutPoint[i] + a) * T, (this.debutPoint[i] + b) * T);
        if (chercher(o, 0, b - a, a)) return retenu;
      }
      return retenu;
    }

    // Code moyen des points de base d'une cellule (numéro de cellule) : à défaut du point exact.
    codeMoyen(num) {
      const i = this.rangDe.get(num);
      if (i === undefined || !this.K) return null;
      const s = new Float64Array(this.K), nb = Math.min(this.base, this.compte[i]);
      for (let j = 0; j < nb; j++) for (let k = 0; k < this.K; k++) s[k] += this.signesBase[(this.debutBase[i] + j) * this.T + 16 + k];
      return Int8Array.from(s, (x) => Math.round(x / nb));
    }

    // Le point chargé (et éclairé : voir la mise au point) le plus proche de (x, y) à l'écran, dans un rayon donné.
    // centre : état du centre (Cosmos.distancePoint). Rend { i, r, x, y, ecart2, p } ou null.
    sousLePoint(x, y, rayon, cam, e, k, masque, foyer, tranche, centre) {
      if (!this.visible) return null;
      this.placer(e, k);
      const m = cam.vp, L = cam.largeur, H = cam.hauteur, px = cam.focale * H / 2, pos = this.pos, q = [0, 0, 0], T = this.T;
      const suit = this.K && centre && !(centre.a.origine && centre.b.origine);
      let mieux = rayon * rayon, trouve = null;
      const essayer = (tampon, k0, nb, i, r0) => {
        const vue = new DataView(tampon), signes = suit ? new Int8Array(tampon) : null;
        for (let j = 0; j < nb; j++) {
          const o = k0 + j * T, cat = vue.getUint8(o + 12) & 7;
          if (!((masque >> cat) & 1)) continue;
          const d0 = vue.getUint16(o + 6, true) / 65535, dx = vue.getInt16(o, true) / 32767, dy = vue.getInt16(o + 2, true) / 32767, dz = vue.getInt16(o + 4, true) / 32767;
          if (suit) C.positionPoint(dx, dy, dz, d0, signes, o + 16, centre, e, k, q, 0);
          else C.position(dx, dy, dz, d0, e, k, q, 0);
          const w = m[3] * q[0] + m[7] * q[1] + m[11] * q[2] + m[15];
          if (w <= 1e-6) continue;
          const ec = (w - foyer) / tranche;
          if (ec * ec > 2.5) continue;                           // éteint par la mise au point : on ne peut pas le pointer
          const ex = ((m[0] * q[0] + m[4] * q[1] + m[8] * q[2] + m[12]) / w * 0.5 + 0.5) * L - x;
          const ey = (0.5 - (m[1] * q[0] + m[5] * q[1] + m[9] * q[2] + m[13]) / w * 0.5) * H - y;
          const d2 = ex * ex + ey * ey;
          if (d2 < mieux) { mieux = d2; trouve = { i, r: r0 + j, x: x + ex, y: y + ey, ecart2: d2, profondeur: w }; }
        }
      };
      for (let i = 0; i < this.nc; i++) {
        const X = pos[i * 3], Y = pos[i * 3 + 1], Z = pos[i * 3 + 2];
        const w = m[3] * X + m[7] * Y + m[11] * Z + m[15];
        if (w <= 1e-4) continue;
        const r = this.rayonCel[i] * px / w * 1.6 + rayon;
        const sx = ((m[0] * X + m[4] * Y + m[8] * Z + m[12]) / w * 0.5 + 0.5) * L - x;
        if (sx > r || sx < -r) continue;
        const sy = (0.5 - (m[1] * X + m[5] * Y + m[9] * Z + m[13]) / w * 0.5) * H - y;
        if (sy > r || sy < -r) continue;
        const base = Math.min(this.base, this.compte[i]);
        essayer(this.baseOctets, this.debutBase[i] * T, base, i, 0);
        if (this.detail[i]) essayer(this.detail[i].octets, 0, this.charge[i] - base, i, base);
      }
      if (trouve) trouve.p = this.point(trouve.i, trouve.r);
      return trouve;
    }

    // Texte d'un point : promesse d'un objet { champ: valeur } selon la liste « champs » de la couche.
    async texte(i, r) {
      if (this.extrait) return this.champsDe(await this.extrait.texte(i, r));
      const p = (this.debutPoint[i] + i + r) * 4;               // chaque cellule a un repère de plus que de points
      const idx = new Uint32Array(await plage(this.adresse + 'textes_idx.bin', p, p + 8));
      return this.champsDe(await plage(this.adresse + 'textes.bin', this.debutTexte[i] + idx[0], this.debutTexte[i] + idx[1]));
    }

    champsDe(o) {                                               // octets d'un texte -> { champ: valeur }
      const morceaux = new TextDecoder().decode(o).split('\t'), sortie = {};
      this.champs.forEach((c, j) => { sortie[c] = morceaux[j] || ''; });
      return sortie;
    }
  }

  C.Couche = Couche;
  C.plage = plage;
  C.lireBase = lireBase;
})(window.Cosmos = window.Cosmos || {});

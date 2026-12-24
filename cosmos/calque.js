// calque.js — ce qui s'écrit par-dessus le ciel : noms des régions, graduations des anneaux,
// repères de survol et de sélection. Dessin 2D simple ; aucun calcul de données ici.
//   Cosmos.calque.init(toile)
//   Cosmos.calque.dessiner(scene)     scene décrit ci-dessous
(function (C) {
  'use strict';
  let ctx;
  const POLICE = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';

  function init(toile) { ctx = toile.getContext('2d'); }

  function ecrire(t, x, y, taille, graisse, encre) {
    ctx.font = graisse + ' ' + taille + 'px ' + POLICE;
    ctx.shadowColor = 'rgba(2,3,8,0.95)';
    ctx.shadowBlur = 5;
    ctx.fillStyle = encre;
    ctx.fillText(t, x, y);
    ctx.fillText(t, x, y);        // deux passes : le contour sombre devient net, le texte reste lisible sur les zones denses
    ctx.shadowBlur = 0;
  }

  // scene = {
  //   cam (rendue par Cosmos.camera, en pixels d'écran), dpr, e, k,
  //   zones: [[x, y, l, h]…]        panneaux de l'interface, où l'on n'écrit pas
  //   soleil: 'nom du centre', rayon_soleil (pixels)
  //   anneaux: [0.25, 0.5…]
  //   regions: [{ nom, niveau, dir, d, n, cat }] triées par niveau puis par taille ; niveau : le plus fin affiché
  //   placer(r, p3): place d'une région selon le centre affiché, écrite dans p3 (null : pas de nom ; absent : r.dir et r.d)
  //   couleurs: ['#…'], max_regions, cats (Set vide = toutes) ; foyer, tranche : mise au point (voir interface.js)
  //   problemes: null | { liens: [{ t: [[x, y] | null…], encre, large, tirets, bouts }], noms: [{ x, y, nom, r, fort }] }
  //                                (problematiques.js) traits sous les noms ; bouts : rayon des deux points d'extrémité
  //   marques: [[x, y] | null…]    lieux désignés par l'adresse (null : derrière l'œil, mais il garde son rang)
  //   survol: { x, y, r } | null
  //   selection: { x, y, r, nom, couleur } | null
  // }
  function dessiner(s) {
    const cam = s.cam, L = cam.largeur, H = cam.hauteur;
    ctx.setTransform(s.dpr, 0, 0, s.dpr, 0, 0);
    ctx.clearRect(0, 0, L, H);
    ctx.textBaseline = 'middle';
    const prises = s.zones.map((z) => z.slice());
    const libre = (x, y, l, h) => {
      if (x < 4 || y < 4 || x + l > L - 4 || y + h > H - 4) return false;
      for (const p of prises) if (x < p[0] + p[2] && x + l > p[0] && y < p[1] + p[3] && y + h > p[1]) return false;
      return true;
    };
    const p3 = [0, 0, 0];

    // --- problématiques : leurs liens, puis les noms de celle qu'on lit (placés avant ceux des régions)
    if (s.problemes) {
      for (const l of s.problemes.liens) {
        ctx.strokeStyle = ctx.fillStyle = l.encre; ctx.lineWidth = l.large; ctx.setLineDash(l.tirets);
        ctx.beginPath();
        let leve = true;
        for (const q of l.t) { if (!q) leve = true; else if (leve) { ctx.moveTo(q[0], q[1]); leve = false; } else ctx.lineTo(q[0], q[1]); }
        ctx.stroke();
        for (const q of l.bouts ? [l.t[0], l.t[l.t.length - 1]] : []) if (q) { ctx.beginPath(); ctx.arc(q[0], q[1], l.bouts, 0, 6.2832); ctx.fill(); }
      }
      ctx.setLineDash([]);
      for (const q of s.problemes.noms) prises.push([q.x - q.r, q.y - q.r, 2 * q.r, 2 * q.r]);   // aucun nom par-dessus un cercle
      for (const q of s.problemes.noms) {
        const taille = q.fort ? 13 : 11.5, gras = q.fort ? 600 : 500, long = L < 760 ? 38 : 48, nom = q.nom.length > long ? q.nom.slice(0, long - 2).trimEnd() + '…' : q.nom;
        ctx.strokeStyle = 'rgba(255,255,255,' + (q.fort ? 0.95 : 0.6) + ')'; ctx.lineWidth = q.fort ? 2 : 1;
        ctx.beginPath(); ctx.arc(q.x, q.y, q.r, 0, 6.2832); ctx.stroke();
        ctx.font = gras + ' ' + taille + 'px ' + POLICE;
        const l = ctx.measureText(nom).width, droite = q.x + q.r + 8, gauche = q.x - q.r - 8 - l;
        const essais = [[droite, q.y], [gauche, q.y], [q.x - l / 2, q.y - q.r - 13], [q.x - l / 2, q.y + q.r + 13]];
        // écran étroit : un bout garde son nom, glissé vers l'intérieur puis de plus en plus haut ou bas
        const dedans = Math.max(8, Math.min(L - 8 - l, q.x - l / 2));
        if (q.fort) for (let i = 0; i < 4; i++) essais.push([dedans, q.y - q.r - 13 - 22 * i], [dedans, q.y + q.r + 13 + 22 * i]);
        const place = essais.find(([x, y]) => libre(x - 4, y - 10, l + 8, 20));
        if (!place) continue;                                   // aucune place : un simple cercle ; la fiche donne les noms
        const [x, y] = place;
        ecrire(nom, x, y, taille, gras, 'rgba(255,255,255,' + (q.fort ? 0.98 : 0.8) + ')');
        prises.push([x - 4, y - 10, l + 8, 20]);
      }
    }

    // --- sélection : trait depuis le centre, anneau, nom
    const centre = C.projeter(cam, 0, 0, 0);
    if (s.selection) {
      const q = s.selection;
      if (centre) {
        const g = ctx.createLinearGradient(centre[0], centre[1], q.x, q.y);
        g.addColorStop(0, 'rgba(255,225,170,0.05)'); g.addColorStop(1, 'rgba(255,255,255,0.55)');
        ctx.strokeStyle = g; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(centre[0], centre[1]); ctx.lineTo(q.x, q.y); ctx.stroke();
      }
      ctx.strokeStyle = 'rgba(255,255,255,0.95)'; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.arc(q.x, q.y, q.r + 5, 0, 6.2832); ctx.stroke();
      ctx.strokeStyle = 'rgba(255,255,255,0.35)'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.arc(q.x, q.y, q.r + 10, 0, 6.2832); ctx.stroke();
      const nom = q.nom.length > 64 ? q.nom.slice(0, 62) + '…' : q.nom;
      ctx.font = '600 13px ' + POLICE;
      const l = ctx.measureText(nom).width;
      let x = q.x + q.r + 16, y = q.y;
      if (x + l > L - 8) x = q.x - q.r - 16 - l;
      if (x < 8) { x = Math.max(8, Math.min(L - l - 8, q.x - l / 2)); y = q.y - q.r - 22; }
      ecrire(nom, x, y, 13, 600, 'rgba(255,255,255,0.98)');
      prises.push([x - 6, y - 11, l + 12, 22]);
    }

    // --- nom du centre
    if (centre && s.soleil) {
      const nom = s.soleil.length > 60 ? s.soleil.slice(0, 58) + '…' : s.soleil;
      ctx.font = '600 12px ' + POLICE;
      const l = ctx.measureText(nom).width, x = centre[0] - l / 2, y = centre[1] + s.rayon_soleil + 16;
      if (libre(x - 4, y - 9, l + 8, 18)) { ecrire(nom, x, y, 12, 600, 'rgba(255,236,205,0.95)'); prises.push([x - 4, y - 9, l + 8, 18]); }
    }

    // --- graduations des anneaux : placées du côté droit de l'écran, la plus lointaine d'abord
    const dx = cam.droite[0], dz = cam.droite[2], nd = Math.hypot(dx, dz) || 1;
    let dite = false;                                          // sous l'une d'elles, la plus lointaine où cela tient : ce que mesurent ces nombres
    for (let i = s.anneaux.length - 1; i >= 0; i--) {
      const d = s.anneaux[i], r = C.R0 + C.rayon(d, s.e);
      const p = C.projeter(cam, dx / nd * r, 0, dz / nd * r);
      if (!p) continue;
      const t = d.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      ctx.font = '500 10.5px ' + POLICE;
      const ecrit = (texte, y) => {
        const l = ctx.measureText(texte).width;
        if (!libre(p[0] + 2, y - 8, l + 10, 16)) return false;
        ecrire(texte, p[0] + 6, y, 10.5, 500, 'rgba(150,162,188,0.85)');
        prises.push([p[0] + 2, y - 8, l + 10, 16]);
        return true;
      };
      if (ecrit(t, p[1]) && !dite) dite = ecrit('distance', p[1] + 17);
    }

    // --- noms des régions : les plus peuplées d'abord, sans chevauchement
    let poses = 0;
    for (const r of s.regions) {
      if (poses >= s.max_regions) break;
      if (r.niveau > s.niveau || (s.cats.size && !s.cats.has(r.cat))) continue;
      if (s.placer) { if (!s.placer(r, p3)) continue; }         // place selon le centre affiché (null : inconnue, pas de nom)
      else C.position(r.dir[0], r.dir[1], r.dir[2], r.d, s.e, s.k, p3, 0);
      const p = C.projeter(cam, p3[0], p3[1], p3[2]);
      if (!p || Math.abs(p[2] - s.foyer) > 1.8 * s.tranche) continue;   // hors de la tranche éclairée (mise au point) : pas de nom
      ctx.font = '500 11.5px ' + POLICE;
      const l = ctx.measureText(r.nom).width + 12, x = p[0] - l / 2, y = p[1];
      if (!libre(x - 5, y - 10, l + 10, 20)) continue;
      const devant = !centre || p[2] <= centre[2] * 1.02;   // devant le soleil : encre franche ; derrière : en sourdine
      ctx.fillStyle = s.couleurs[r.cat];
      ctx.globalAlpha = devant ? 1 : 0.55;
      ctx.beginPath(); ctx.arc(x + 3, y, 3, 0, 6.2832); ctx.fill();
      ctx.globalAlpha = 1;
      ecrire(r.nom, x + 12, y, 11.5, 500, devant ? 'rgba(226,231,242,0.90)' : 'rgba(170,180,202,0.60)');
      prises.push([x - 5, y - 10, l + 10, 20]);
      poses++;
    }

    // --- lieux désignés (adresse : lieux=…) : un cercle, et son rang dans la liste
    if (s.marques.length) {
      ctx.strokeStyle = 'rgba(255,255,255,0.9)'; ctx.lineWidth = 1.5;
      s.marques.forEach((m, rang) => {
        if (!m) return;
        ctx.beginPath(); ctx.arc(m[0], m[1], 9, 0, 6.2832); ctx.stroke();
        ecrire(String(rang + 1), m[0] + 13, m[1], 11, 600, 'rgba(255,255,255,0.95)');
      });
    }

    // --- survol
    if (s.survol) {
      ctx.strokeStyle = 'rgba(255,255,255,0.9)'; ctx.lineWidth = 1.25;
      ctx.beginPath(); ctx.arc(s.survol.x, s.survol.y, s.survol.r + 4, 0, 6.2832); ctx.stroke();
    }
  }

  C.calque = { init, dessiner };
})(window.Cosmos = window.Cosmos || {});

// pixels.js — ce qui est dessiné ici : le titre, en caractères ; au pixel, les pictos et la petite vue du ciel (les vraies publications de l'édition).
(function (L) {
  'use strict';
  const LETTRES = {
    C: ['.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.'],
    S: ['.####', '#....', '#....', '.###.', '....#', '....#', '####.'],
    M: ['#...#', '##.##', '#.#.#', '#.#.#', '#...#', '#...#', '#...#'],
    O: ['.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'],
  };
  const PICTOS = {
    bon: ['.........', '........#', '.......##', '#.....##.', '##...##..', '.##.##...', '..###....', '...#.....', '.........'],
    attend: ['#########', '.#.....#.', '.#.###.#.', '..#.#.#..', '...#.#...', '..#...#..', '.#..#..#.', '.#.###.#.', '#########'],
    vide: ['#########', '#.......#', '#.......#', '#.......#', '#.......#', '#.......#', '#.......#', '#.......#', '#########'],
    attention: ['....#....', '...###...', '...#.#...', '..##.##..', '..##.##..', '.###.###.', '.#######.', '####.####', '#########'],
    faux: ['##.....##', '###...###', '.###.###.', '..#####..', '...###...', '..#####..', '.###.###.', '###...###', '##.....##'],
    chercher: ['..####...', '.#....#..', '#......#.', '#......#.', '#......#.', '.#....#..', '..######.', '......###', '.......##'],
    resoudre: ['.....###.', '....###..', '...###...', '..######.', '.######..', '...###...', '..###....', '.###.....', '.#.......'],
    voir: ['.........', '..#####..', '.#..#..#.', '#..###..#', '#..###..#', '.#..#..#.', '..#####..', '.........', '.........'],
    communaute: ['.##...##.', '.##...##.', '.........', '####.####', '####.####', '####.####', '.##...##.', '.##...##.', '.........'],
    reglages: ['...###...', '.#.###.#.', '..#####..', '###...###', '###...###', '###...###', '..#####..', '.#.###.#.', '...###...'],
  };
  const SVG = 'http://www.w3.org/2000/svg';
  const trace = (lignes) => lignes.map((l, y) => [...l].map((c, x) => (c === '#' ? 'M' + x + ' ' + y + 'h1v1h-1z' : '')).join('')).join('');

  L.picto = function (nom, pas = 2) {
    const s = document.createElementNS(SVG, 'svg'), p = document.createElementNS(SVG, 'path');
    s.setAttribute('viewBox', '0 0 9 9'); s.setAttribute('width', 9 * pas); s.setAttribute('height', 9 * pas);
    s.setAttribute('class', 'pixels'); s.setAttribute('aria-hidden', 'true');
    p.setAttribute('d', trace(PICTOS[nom])); p.setAttribute('fill', 'currentColor'); s.append(p);
    return s;
  };

  // Le titre : COSMOS en caractères, avec le dessin et l'animation de la fenêtre de Cosmos.exe (installeur/Cosmos.cs). L'image f se calcule de f seul ; les places se comptent en cases.
  const IMAGES = 96, DUREE = 125,                               // une boucle : combien d'images, combien de millisecondes chacune
    TACHES = 0.14,                                              // la boule tourne : l'écart de lumière des taches qui la traversent
    TOUR = 48, CX = 17.5, CY = 3, RX = 8.5, RY = 1.7,           // la planète : images par tour, centre et rayons de l'orbite
    LARGE = 72, HAUT = 7, LOIN = '#2a8f78', OMBRE = [0x8a, 0x5a, 0x2c];
  const borne = (x) => Math.max(0, Math.min(1, x)), cases = new Map();      // numéro de case → null pour une lettre, [u, v, √w] pour la boule, éclairée d'en haut à gauche
  let gauche = 0;
  for (const c of 'C*SMOS') {
    for (let j = 0; j < HAUT; j++) for (let i = 0; i < 12; i++) {
      const u = (i - 5.5) / 6, v = (j - 3) / 3.5, w = 1 - u * u - v * v;
      if (c === '*' ? w > 0 : LETTRES[c][j][i >> 1] === '#') cases.set(j * LARGE + gauche + i, c === '*' ? [u, v, Math.sqrt(w)] : null);
    }
    gauche += c === '*' ? 14 : 12;
  }
  L.titre = function (toile) {
    const ctx = toile.getContext('2d'), calme = matchMedia('(prefers-reduced-motion: reduce)'), style = getComputedStyle(toile);
    const encre = style.color, pres = style.getPropertyValue('--bon'), soleil = [1, 3, 5].map((i) => parseInt(style.getPropertyValue('--soleil').trim().slice(i, i + 2), 16));
    let f = 0, minuterie = 0, l = 0, h = 0;                      // l, h : une case, en points d'écran entiers : tous les signes sont pareils, et nets
    const poser = (signe, teinte, n) => { ctx.fillStyle = teinte; ctx.fillText(signe, (n % LARGE + 0.5) * l, (Math.floor(n / LARGE) + 0.5) * h); };
    function peindre() {
      const tl = Math.round(toile.clientWidth * devicePixelRatio), th = Math.round(toile.clientHeight * devicePixelRatio);
      if (toile.width !== tl || toile.height !== th) {
        toile.width = tl; toile.height = th; l = Math.floor(tl / LARGE); h = Math.floor(th / HAUT);
        const police = (p) => { ctx.font = '700 ' + p + 'px ' + style.fontFamily; };
        police(100); police(100 * l / ctx.measureText('#').width); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      }
      ctx.clearRect(0, 0, tl, th);
      const a = 2 * Math.PI * f / TOUR, s = Math.sin(a), ou = Math.round(CY + RY * s) * LARGE + Math.round(CX - RX * Math.cos(a));
      const vue = !calme.matches && (s > 0 || !cases.has(ou));      // la planète : devant tout, ou derrière une lettre ou la boule
      for (const [n, b] of cases) {
        if (vue && n === ou) continue;
        if (!b) { poser('#', encre, n); continue; }
        const [u, v, w] = b, tache = calme.matches ? 0 : TACHES * Math.sin(3 * (Math.atan2(u, w) - 2 * Math.PI * f / IMAGES) + 2 * Math.asin(v));
        const jour = borne(borne(0.12 + 0.88 * (-0.5 * u - 0.55 * v + 0.67 * w)) + tache), part = Math.min(1, jour * 1.25);
        poser(':-=+*oO8'[Math.floor(jour * 7.99)], 'rgb(' + OMBRE.map((x, i) => Math.floor(x + (soleil[i] - x) * part)) + ')', n);
      }
      if (vue) poser(s < -0.3 ? '.' : s > 0.3 ? 'O' : 'o', s < -0.3 ? LOIN : pres, ou);
    }
    function regler() {                                          // une minuterie seulement si la page se voit, et si la personne n'a pas demandé moins de mouvement
      clearInterval(minuterie);
      if (document.hidden) return;
      if (!calme.matches) minuterie = setInterval(() => { f = (f + 1) % IMAGES; peindre(); }, DUREE);
      peindre();
    }
    calme.addEventListener('change', regler); document.addEventListener('visibilitychange', regler); addEventListener('resize', peindre);
    new ResizeObserver(peindre).observe(toile); regler();
  };

  // Le ciel de l'accueil : chaque pixel est une vraie publication, à sa place et à sa couleur. Un tour en quatre minutes ; immobile si la personne le demande.
  const TEINTES = ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263'], P = 4;
  L.ciel = function (toile) {
    const ctx = toile.getContext('2d'), calme = matchMedia('(prefers-reduced-motion: reduce)');
    let points = [], montres = 0, angle = 0.6, avant = 0;
    const fond = Array.from({ length: 90 }, (_, i) => [(i * 0.61803) % 1, (i * 0.38197 * 7) % 1, i % 5 ? '#1c2136' : '#39405c']);
    function peindre() {
      const l = Math.max(1, Math.round(toile.clientWidth / P)), h = Math.max(1, Math.round(toile.clientHeight / P));
      if (toile.width !== l || toile.height !== h) { toile.width = l; toile.height = h; }
      ctx.fillStyle = '#020308'; ctx.fillRect(0, 0, l, h);
      for (const [x, y, c] of fond) { ctx.fillStyle = c; ctx.fillRect(Math.floor(x * l), Math.floor(y * h), 1, 1); }
      const cx = Math.round(l * (l > 130 ? 0.68 : 0.6)), cy = Math.round(h * 0.52), R = Math.min(h * 1.05, l * 0.34), co = Math.cos(angle), si = Math.sin(angle);
      const soleil = () => { ctx.fillStyle = '#ffdfae'; ctx.fillRect(cx - 1, cy - 2, 3, 5); ctx.fillRect(cx - 2, cy - 1, 5, 3); };
      const devant = [];
      for (let i = 0; i < montres; i++) {
        const [x, y, z, d, c] = points[i], r = (0.16 + 0.84 * d / 255) / 127 * R, prof = z * co - x * si;
        const q = [Math.round(cx + (x * co + z * si) * r), Math.round(cy - (y * 0.36 * 0.94 - prof * 0.34) * r), c, prof];
        if (prof < 0) { ctx.globalAlpha = 0.55; ctx.fillStyle = TEINTES[c]; ctx.fillRect(q[0], q[1], 1, 1); } else devant.push(q);
      }
      ctx.globalAlpha = 1; soleil();
      for (const q of devant) { ctx.fillStyle = TEINTES[q[2]]; ctx.fillRect(q[0], q[1], 1, 1); }
    }
    function tour(t) {
      requestAnimationFrame(tour);
      if (document.hidden || t - avant < 120 || (calme.matches && montres === points.length)) return;      // huit images par seconde suffisent à des pixels
      avant = t; montres = calme.matches ? points.length : Math.min(points.length, montres + Math.ceil(points.length / 24));
      if (!calme.matches) angle += 0.12 * 2 * Math.PI / 240;
      peindre();
    }
    new ResizeObserver(peindre).observe(toile); peindre(); requestAnimationFrame(tour);
    return (p) => { points = p; montres = 0; peindre(); };
  };
})(window.Lanceur = window.Lanceur || {});

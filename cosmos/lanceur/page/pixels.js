// pixels.js — ce qui est dessiné au pixel : le titre, les pictos, et la petite vue du ciel (les vraies publications de l'édition).
(function (L) {
  'use strict';
  const LETTRES = {
    C: ['.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.'],
    '*': ['.....', '.###.', '#####', '#####', '#####', '.###.', '.....'],      // le soleil, au centre du cosmos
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
  // Autour du soleil du titre, une case de plus que la lettre en haut et en bas, deux de chaque côté : l'éclat, en deux images, puis la planète, au centre. Cachés : seul lanceur.css les montre et les déplace.
  const AUTOUR = [
    ['eclat', '#ffdfae', ['.........', '....#....', '.........', '.........', '.#.....#.', '.........', '.........', '....#....', '.........']],
    ['eclat', '#ffdfae', ['....#....', '.#.....#.', '.........', '.........', '.........', '.........', '.........', '.#.....#.', '....#....']],
    ['planete', '#3fd0ae', ['', '', '', '', '....#']],
  ];
  const SVG = 'http://www.w3.org/2000/svg';
  const trace = (lignes, x0, y0 = 0) => lignes.map((l, y) => [...l].map((c, x) => (c === '#' ? 'M' + (x + x0) + ' ' + (y + y0) + 'h1v1h-1z' : '')).join('')).join('');

  function dessin(large, haut, pas, traces) {
    const s = document.createElementNS(SVG, 'svg');
    s.setAttribute('viewBox', '0 0 ' + large + ' ' + haut); s.setAttribute('width', large * pas); s.setAttribute('height', haut * pas);
    s.setAttribute('class', 'pixels'); s.setAttribute('aria-hidden', 'true');
    for (const [d, teinte, cache] of traces) { const p = document.createElementNS(SVG, 'path'); p.setAttribute('d', d); p.setAttribute('fill', teinte); if (cache) { p.setAttribute('class', cache); p.setAttribute('opacity', 0); } s.append(p); }
    return s;
  }
  L.picto = (nom, pas = 2) => dessin(9, 9, pas, [[trace(PICTOS[nom], 0), 'currentColor']]);
  L.titre = (mot, pas) => dessin(mot.length * 6 - 1, 7, pas, [...[...mot].map((c, i) => [trace(LETTRES[c], i * 6), c === '*' ? '#ffdfae' : '#e8ebf3']),
    ...(mot.includes('*') ? AUTOUR.map(([nom, teinte, l]) => [trace(l, mot.indexOf('*') * 6 - 2, -1), teinte, nom]) : [])]);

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

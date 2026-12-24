// problematiques.js — les problématiques du wiki sur la carte : la liste filtrable, les liens entre leurs deux bouts, la
// question à lire et la page du wiki. Facultatif : sans ce fichier ou sans wiki, la carte marche comme avant.
// SEULS LES SUJETS VÉRIFIÉS sont montrés : deux recherches en ligne indépendantes, dont une refaite par un compte de confiance, la relecture d'un troisième agent, puis un quatrième
// qui a cherché à démentir, sans rien trouver d'identique (états de ETATS). Un sujet suspendu n'est pas montré. La règle et ses phrases sont celles de wiki.py. Tout autre état est ignoré, même s'il arrivait dans la liste ; du reste, la page ne donne que des nombres (« atelier »).
//   Cosmos.problematiques(outils)   appelé par interface.js ; rend l'objet décrit en bas de ce fichier
// Lit wiki/index.json (textes et états, faits par wiki/outils/wiki.py), lieux.json (où se trouve chaque sujet sur la carte,
// fait par vitrine.py lieux) et, à la demande, les pages wiki/problematiques/*.md et wiki/suivi/*/*.md.
// Une problématique relie A (le domaine où la réponse servirait) à B (un sujet venu d'ailleurs). Le lien A – B est en
// pointillé : aucune publication ne l'a fait. Ses intermédiaires sont reliés aux deux bouts en trait plein : ces liens existent.
// Tous ces textes viennent de contributeurs : textContent seulement, et aucune adresse autre que http(s).
(function (C) {
  'use strict';
  const PAS = 20;                                              // morceaux d'un trait courbe
  const GROUPES = [['toutes', 'Tous'], ['ouverte', 'À résoudre'], ['tentee', 'Déjà essayés']];
  const RESTE = ' Le sujet reste ouvert.', PAS_RELU = ' : une machine a relancé le programme, et un autre agent dit trouver pareil. Personne n\'a encore relu si ce calcul répond à la question.' + RESTE;
  const ETATS = new Map([                                      // ce que dit le wiki (dire) -> [groupe, ce que ça veut dire, titre dans la liste, mot de la fiche] ; dans l'ordre de la liste
    ['admise', ['ouverte', '', 'À résoudre', 'à résoudre']],
    ['tentée', ['tentee', 'Quelqu\'un a essayé d\'y répondre.', 'Déjà essayés, pas tranchés', 'déjà essayé']],
    ['réponse proposée, rien de rejoué', ['tentee', 'Quelqu\'un propose une réponse. Aucune machine n\'a relancé de programme : rien ne la montre encore.' + RESTE, 'Réponse proposée, rien de rejoué', 'réponse proposée, rien de rejoué']],
    ['réponse proposée, programme rejoué une fois', ['tentee', 'Une machine a relancé le programme et trouve pareil. Aucun autre agent ne l\'a encore refait, et personne n\'a relu si ce calcul répond à la question.' + RESTE,
      'Réponse proposée, programme rejoué une fois', 'réponse proposée, programme rejoué une fois']],
    ['tient, fond pas relu', ['tentee', 'Une réponse tient' + PAS_RELU, 'Tient, fond pas relu', 'tient, fond pas relu']],
    ['ne tient pas, fond pas relu', ['tentee', 'Une réponse dit que l\'idée ne tient pas' + PAS_RELU, 'Ne tient pas, fond pas relu', 'ne tient pas, fond pas relu']],
  ]);
  const TEINTES = { ouverte: '226,231,242', tentee: '255,214,150' };
  const dit = (p) => (p.etat === 'tentée' && ETATS.has(p.avancement) ? p.avancement : p.etat);      // un sujet « tentée » reste ouvert ; « avancement » dit où en est la réponse
  const groupe = (p) => ETATS.get(dit(p))[0];
  const tableau = (l) => (Array.isArray(l) ? l.filter(Boolean) : []);
  const favorable = (c) => c.verdict === 'rien trouvé' || c.verdict === 'voisin';
  // les deux contrôles qui ont fait admettre la page : c'est wiki.py qui les choisit (admise_par), la page ne rejuge rien
  const admettent = (p) => tableau(p.controles).filter((c) => c.id && tableau(p.admise_par).includes(c.id));
  const faite = (etape) => !!(etape && etape.id);              // relecture, démenti : { id, agent, date, fichier }, ou null
  const mot = (x) => typeof x === 'string' && x !== '';
  const montrable = (p) => p && mot(p.id) && ETATS.has(p.etat) && admettent(p).length >= 2 && mot(p.refaite_par) && !tableau(p.suspendu_par).length && faite(p.relecture) && faite(p.dementi) && mot(p.constat);
  const PAGE = /^(problematiques|suivi)(\/[\w-]+)+\.md$/;      // seules adresses de pages acceptées

  // Point d'une courbe de Bézier entre a et b, bombée vers l'extérieur du cosmos (le trait ne traverse pas le soleil).
  function courbe(a, b, bombe) {
    const m = [0, 1, 2].map((i) => (a[i] + b[i]) / 2), n = Math.hypot(...m), l = Math.hypot(...a.map((x, i) => x - b[i])) * bombe;
    const c = n > 1e-6 ? m.map((x) => x + x / n * l * 2) : [m[0], m[1] + l * 2, m[2]], pts = [];
    for (let i = 0; i <= PAS; i++) { const t = i / PAS, u = 1 - t; pts.push([0, 1, 2].map((j) => u * u * a[j] + 2 * u * t * c[j] + t * t * b[j])); }
    return pts;
  }

  // Ajoute un texte à un élément ; les adresses http(s) en clair, les DOI (10.…/…) et les numéros OpenAlex (W…) deviennent cliquables, rien d'autre.
  function relier(e, t, adresse) {
    let i = 0;
    for (const m of t.matchAll(/https?:\/\/[^\s<>«»"]*[^\s<>«»"'.,;:!?)\]]|\b10\.\d{4,9}\/[^\s<>«»"]*[^\s<>«»"'.,;:!?)\]]|\bW\d{5,}\b/g)) {
      e.append(t.slice(i, m.index), adresse(({ W: 'https://openalex.org/', 1: 'https://doi.org/' }[m[0][0]] || '') + m[0], m[0]));
      i = m.index + m[0].length;
    }
    e.append(t.slice(i));
    return e;
  }

  // Une page du wiki (texte brut) en éléments : titres, listes, blocs de code, paragraphes. Ni HTML ni lien habillé :
  // le libellé d'un lien reste du texte, seules les adresses en clair deviennent cliquables (relier). Un lien vers une autre page du
  // wiki devient le bouton que donne ouvrir(libellé, page), ou reste du texte si ouvrir rend null.
  function mettreEnPage(texte, el, adresse, ouvrir) {
    const sortie = [], champs = [];                            // champs : ce qui vient avant la première section, sauf un avis « À savoir »
    let liste = null, para = null, code = null, corps = false;
    const remplir = (e, t) => {
      const s = t.replace(/\*\*([^*]+)\*\*/g, '$1').replace(/`([^`]*)`/g, '$1');
      let i = 0, attente = '';
      for (const m of s.matchAll(/\[([^\]]*)\]\(((?:[^()]|\([^()]*\))*)\)/g)) {
        const cible = m[2].replace(/^(\.\.?\/)+/, ''), b = PAGE.test(cible) ? ouvrir(m[1], cible) : null;
        attente += s.slice(i, m.index) + (b ? '' : m[1]);
        i = m.index + m[0].length;
        if (b) { relier(e, attente, adresse).append(b); attente = ''; }
      }
      return relier(e, attente + s.slice(i), adresse);
    };
    for (const brut of texte.split(/\r?\n/)) {
      const l = brut.trimEnd();
      if (/^\s*```/.test(l)) { if (code === null) code = []; else { sortie.push(el('pre', null, code.join('\n'))); code = null; } liste = para = null; continue; }
      if (code) { code.push(l); continue; }
      const titre = /^(#+)\s+(.*)/.exec(l), puce = /^\s*(?:[-*]|\d+\.)\s+(.*)/.exec(l);
      if (titre) { if (titre[1].length > 1) { corps = true; sortie.push(el('h3', null, titre[2])); } liste = para = null; }   // le titre de la page est affiché à part
      else if (puce) { if (!liste) (corps ? sortie : champs).push(liste = el('ul', 'puces')); liste.append(remplir(el('li'), puce[1])); para = null; }
      else if (!l.trim()) { liste = para = null; }
      else if (para) remplir(para, ' ' + l.trim());
      else { (corps || l.startsWith('À savoir') ? sortie : champs).push(para = remplir(el('p', 'texte'), l.trim())); liste = null; }
    }
    if (code) sortie.push(el('pre', null, code.join('\n')));
    if (!champs.length) return sortie;
    if (!corps) return [...sortie, ...champs];                  // aucune section : tout est du texte
    const technique = el('details', 'technique');
    technique.append(el('summary', null, 'Champs de la page'), ...champs);
    return [...sortie, technique];                              // champs techniques : à la fin, repliés
  }

  // outils = { $, el, NB, lireJson, lieu(p) -> [x, y, z] affiché, points (publications de la carte ; null : aucune carte ici), mobile, zones(), salir(),
  //            ecrireAdresse(), poser(panneau : liste d'éléments | null), quitterPoint(), regarder(positions), arreter() }
  C.problematiques = function (o) {
    const { $, el, NB } = o, bloc = $('#problemes'), liste = $('#problemes-liste'), filtres = $('#problemes-filtres');
    const ordre = [...ETATS.keys()], dire = (phrase) => $('#problemes-note').append(el('p', null, phrase));
    let domaines = [], toutes = [], reserve = '', filtre = 'toutes', choisie = null, survolee = null, traces = [];   // traces : ce qui est à l'écran, pour le pointage
    const place = new Map();                                   // nom d'un sujet -> { dx, dy, dz, d, code, n, serre, comme }
    const retenue = (p) => filtre === 'toutes' || groupe(p) === filtre;
    const aujourdhui = () => { const d = new Date(), z = (n) => String(n).padStart(2, '0'); return d.getFullYear() + '-' + z(d.getMonth() + 1) + '-' + z(d.getDate()); };
    const enCours = (p) => tableau(p.prises).filter((r) => typeof r.jusqu_au === 'string' && r.jusqu_au >= aujourdhui());   // une réservation passée ne compte plus
    const point = (p) => { const e = el('span', 'etat ' + groupe(p)); e.setAttribute('aria-hidden', 'true'); return e; };

    async function charger() {
      const index = await o.lireJson('wiki/index.json', null).catch(() => null);
      if (!index || !Array.isArray(index.problematiques)) return;
      const l = await o.lireJson('lieux.json', null).catch(() => null);
      const bonne = l && l.lieux && (o.points === null || l.points === o.points);      // positions mesurées sur une autre carte : on ne les montre pas
      if (bonne) for (const [nom, v] of Object.entries(l.lieux)) place.set(nom, { dx: v.dir[0], dy: v.dir[1], dz: v.dir[2], d: v.d, code: v.code ? Float32Array.from(v.code) : null, n: v.n, serre: v.serre, comme: v.comme });
      domaines = Object.entries(l && l.domaines || {});
      toutes = index.problematiques.filter(montrable).map((p) => {
        const A = p.cible_A || {}, B = p.source_B || {}, entre = tableau(p.intermediaires).map((x) => x && x.nom).filter((nom) => typeof nom === 'string');
        return Object.assign({}, p, { titre: String(p.titre || p.id), A: String(A.nom || ''), B: String(B.nom || ''), entre,
          a: place.get(A.nom), b: place.get(B.nom), c: entre.map((nom) => ({ nom, p: place.get(nom) })).filter((x) => x.p) });
      }).sort((x, y) => ordre.indexOf(dit(x)) - ordre.indexOf(dit(y)) || x.titre.localeCompare(y.titre, 'fr'));
      const a = index.atelier || {}, nb = (n) => (typeof n === 'number' && n > 0 ? n : 0), autres = [];
      const accord = (n, un, des) => { if (nb(n)) autres.push(NB.format(n) + ' ' + (n > 1 ? des : un)); };
      accord(a.pistes, 'piste attend d\'être vérifiée', 'pistes attendent d\'être vérifiées');
      accord(a.a_verifier, 'est en cours de vérification', 'sont en cours de vérification');
      accord(a.deja_faits, 'est écartée, déjà faite ou en cours ailleurs', 'sont écartées, déjà faites ou en cours ailleurs');
      if (!toutes.length) dire('Aucun sujet vérifié pour l\'instant.');
      const regle = [index.regle, autres.length ? autres.join(', ') + '.' : ''].filter((x) => typeof x === 'string' && x).join(' ');   // la règle d'entrée, avec les mots du wiki
      if (regle) dire(regle);
      reserve = typeof index.reserve === 'string' ? index.reserve : '';
      if (typeof index.vaut === 'string' && index.vaut) {       // ce que vaut la vérification, dit par le wiki, recopié tel quel ; déplié tant qu'il n'y a aucun sujet
        const d = el('details'); d.open = !toutes.length;
        d.append(el('summary', null, 'Ce que vaut cette vérification'), el('p', null, index.vaut));
        d.addEventListener('toggle', () => o.zones());
        $('#problemes-note').append(d);
      }
      if (l && !bonne && toutes.length) dire('Les liens ne sont pas dessinés : leurs positions ont été mesurées sur une autre version de la carte.');
      filtres.hidden = liste.hidden = !toutes.length;
      filtres.replaceChildren(...GROUPES.map(([cle, nom]) => {
        const b = el('button'); b.type = 'button'; b.dataset.cle = cle;
        if (cle !== 'toutes') { const e = el('span', 'etat ' + cle); e.setAttribute('aria-hidden', 'true'); b.append(e); }   // le rond de la liste, avec son nom
        b.append(nom + ' ');
        b.append(el('span', 'nb', String(cle === 'toutes' ? toutes.length : toutes.filter((p) => groupe(p) === cle).length)));
        b.onclick = () => { filtre = cle; lister(); };
        return b;
      }));
      $('#problemes-nombre').textContent = toutes.length ? NB.format(toutes.length) : 'aucun pour l\'instant';
      bloc.hidden = false;
      bloc.addEventListener('toggle', () => { survolee = null; o.zones(); o.ecrireAdresse(); });
      lister();
    }

    function lister() {
      filtres.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.cle === filtre)));
      const vues = toutes.filter(retenue);
      let precedent = '';
      liste.replaceChildren(...vues.flatMap((p) => {
        const b = el('button'), titre = ETATS.get(dit(p))[2]; b.type = 'button'; b.title = String(p.question || '');
        b.append(point(p), el('span', 'nom', p.titre));
        b.setAttribute('aria-current', String(p === choisie));
        b.onclick = () => choisir(p, true);
        // une ligne qui glisse sous une souris immobile (la liste défile après un clic) n'est pas survolée : il faut que la souris bouge
        b.onmousemove = (ev) => { if (survolee !== p && (ev.movementX || ev.movementY)) { survolee = p; o.salir(); } };
        b.onmouseleave = () => { if (survolee === p) survolee = null; o.salir(); };
        const li = el('li'); li.append(b);
        if (titre === precedent) return [li];
        precedent = titre;
        return [el('li', 'rang', titre + ' · ' + vues.filter((q) => dit(q) === dit(p)).length), li];
      }));
      const lue = liste.querySelector('[aria-current="true"]');
      if (lue && lue.scrollIntoView) liste.scrollTop = Math.max(0, lue.offsetTop - liste.offsetTop - 30);   // la question qu'on lit reste visible dans la liste
      if (toutes.length && !vues.length) liste.append(el('li', 'vide', 'Aucun pour l\'instant.'));
      o.zones();
    }

    // depuisListe : la caméra tourne pour montrer le lien ; depuis la carte, on le voit déjà et la vue ne bouge pas
    function choisir(p, depuisListe) {
      o.quitterPoint();
      choisie = p; survolee = null;
      if (p && !bloc.open && !o.mobile) bloc.open = true;
      lister();
      if (!p) { o.poser(null); o.salir(); o.ecrireAdresse(); return; }
      o.arreter();
      fiche(p);
      if (depuisListe && p.a && p.b) o.regarder([o.lieu(p.a), o.lieu(p.b), ...p.c.map((x) => o.lieu(x.p))]);
      o.salir(); o.ecrireAdresse();
    }

    const bouton = (texte, action) => { const b = el('button', null, texte); b.type = 'button'; b.onclick = action; return b; };
    const adresse = (u, libelle) => { const vue = C.adresseMontree(u); if (!vue) return libelle;   // le libellé dit toujours où mène le lien
      const a = el('a', null, C.signesSimples(libelle) ? libelle : vue.entier); a.href = u; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a; };
    function tete(p, genre) {
      const t = el('div', 'tete'), f = bouton('×', () => choisir(null));
      f.className = 'fermer'; f.title = 'Fermer';
      t.append(point(p), el('span', 'genre', genre), f);
      return t;
    }

    function fiche(p) {
      const corps = [tete(p, 'Sujet du wiki · ' + ETATS.get(dit(p))[3]), el('h2', null, p.titre)];
      const jour = (d) => (/^\d{4}-\d\d-\d\d$/.test(d) ? d.split('-').reverse().join('/') : '');
      corps.push(el('p', 'avis', p.constat                      // la phrase du wiki : ce qui a été cherché, et quand
        + (admettent(p).some((c) => c.verdict === 'voisin') ? ' Des travaux proches existent.' : '') + (jour(p.a_recontroler_le) ? ' À revérifier le ' + jour(p.a_recontroler_le) + '.' : '')));
      corps.push(el('p', 'texte', String(p.question || '')));     // après ce qui a été vérifié : sur un téléphone, une longue question le pousserait hors de la fiche
      if (ETATS.get(dit(p))[1]) corps.push(el('p', 'avis', ETATS.get(dit(p))[1]));
      for (const r of enCours(p)) corps.push(el('p', 'avis', 'Réservée par ' + String(r.agent || 'quelqu\'un') + ' jusqu\'au ' + jour(r.jusqu_au) + (r.pour ? ' (' + String(r.pour) + ')' : '') + '.'));
      const actions = el('div', 'actions');
      actions.append(bouton('Lire la page du wiki', () => page(p, p.fichier)));
      corps.push(actions);
      const bout = (nom, texte, q) => { corps.push(el('h3', null, nom)); const t = el('p', 'texte', texte); if (q) t.append(el('span', 'nb', ' · ' + NB.format(q.n) + ' publications' + (q.comme ? ' sur « ' + q.comme + ' »' : ''))); corps.push(t); };
      bout('Là où la réponse servirait (A)', p.A, p.a);
      bout('Le sujet venu d\'ailleurs (B)', p.B, p.b);
      if (p.entre.length) { corps.push(el('h3', null, 'Reliés chacun à')); corps.push(el('p', 'texte', p.entre.join(' · '))); }
      if (typeof p.publications_communes === 'number') {
        const h = p.attendues_au_hasard, n = p.publications_communes;
        corps.push(el('h3', null, 'Publications qui parlent des deux à la fois'), el('p', 'texte', NB.format(n) + (typeof h === 'number' && h < 1 && n === 0
          ? '. Mais on en attendait moins d\'une au hasard : ce zéro, seul, ne prouve rien.' : '')));
      }
      const essais = tableau(p.tentatives), controles = tableau(p.controles), compte = controles.filter((c) => favorable(c) && c.manquees).pop();
      const contre = (x) => { const n = new Set(tableau(x.rejeux).filter((r) => r && r.resultat === 'contesté').map((r) => r.agent)).size; return n ? ' · contesté par ' + n + (n > 1 ? ' agents' : ' agent') : ''; };
      const suivi = (nom, l, suite) => {
        if (!l.length) return;
        corps.push(el('h3', null, nom));
        for (const x of l) { const q = el('p', 'texte'); q.append(bouton(String(x.verdict || 'lire') + (x.portee ? ' (' + String(x.portee) + ')' : ''), () => page(p, x.fichier)), el('span', 'nb', ' · ' + String(x.agent || '') + ' · ' + String(x.date || '') + contre(x) + (x.rejouee === false ? ' · pas encore refait par un autre' : '') + (x.sur_la_question === false ? ' · sur une ancienne question' : '') + (x.avant_la_regle === true ? ' · fait avant la règle du double contrôle' : ''))); q.className = 'texte suivi'; corps.push(q, ...(suite ? suite(x) : [])); }
      };
      suivi('Essais de réponse', essais); suivi('Contrôles en ligne', controles, (c) => {
        const trouve = typeof c.plus_proche === 'string' && c.plus_proche ? 'La plus proche : ' + c.plus_proche : tableau(c.references).length && c.verdict !== 'rien trouvé' ? 'Trouvé : ' + tableau(c.references).slice(0, 5).join(' · ') : '';
        const manquees = Array.isArray(c.manquees) ? c.manquees.join(' sur ') : c.manquees;
        return [trouve, favorable(c) && c.web_propre === false ? 'Ce contrôle n\'a pas fait sa propre recherche sur le web.' : '', favorable(c) && manquees ? 'Idées déjà faites que cet outil laisse passer : ' + manquees + '.' : '', favorable(c) && c.sans_poids ? 'Ce contrôle ne suffit pas à lui seul : ' + String(c.sans_poids).replace(/^il manque la version de l'outil.*/, 'il ne dit pas quelle version de l\'outil a servi') + '.' : '', c === compte ? reserve : '']   // le compte ne va pas sans ses réserves : une fois, juste après le dernier
          .filter(Boolean).map((t) => relier(el('p', 'texte'), t, adresse));
      });
      suivi('Relecture par un troisième agent', [p.relecture]); suivi('Démenti cherché par un quatrième agent', [p.dementi]);
      for (const c of controles) if (c.reste_neuf && c.reste_neuf !== 'tout') corps.push(el('h3', null, 'Ce qui reste ouvert'), el('p', 'texte', String(c.reste_neuf)));
      const voisines = (nom, ids) => {                          // pages plus étroites, ou plus large, du même sujet
        const l = ids.map((id) => toutes.find((x) => x.id === id)).filter(Boolean);
        if (l.length) corps.push(el('h3', null, nom), ...l.map((x) => { const q = el('p', 'texte suivi'); q.append(bouton(x.titre, () => choisir(x, true))); return q; }));
      };
      voisines('Questions plus étroites', tableau(p.plus_etroites)); voisines('Question plus large', [p.plus_etroite_que]); voisines('Autre question sur les mêmes sujets', [p.autre_question_que, ...tableau(p.autres_questions)]);
      // ce que valent les places montrées : un bout sans place, un nom mis à la place d'un autre, des publications éparpillées
      const bouts = [{ nom: p.A, p: p.a }, { nom: p.B, p: p.b }], tous = [...bouts, ...p.c], dits = (l) => l.map((x) => '« ' + x.nom + ' »').join(', ');
      const avis = (l, avant, apres) => { if (l.length) corps.push(el('p', 'avis', avant + dits(l) + apres)); };
      avis(bouts.filter((x) => !x.p), 'Pas de trait sur la carte, qui ne sait pas où mettre ', '.');
      avis(p.entre.filter((nom) => !place.has(nom)).map((nom) => ({ nom })), 'Reliés aussi, mais pas dessinés, faute de place connue : ', '.');
      const mis = tous.filter((x) => x.p && x.p.comme);
      if (mis.length) corps.push(el('p', 'avis', 'Place approchée sur la carte : ' + mis.map((x) => '« ' + x.nom + ' » est mis à la place de « ' + x.p.comme + ' »').join(', ') + '.'));
      avis(tous.filter((x) => x.p && x.p.serre < 0.5), 'Place approximative sur la carte : les publications sur ', ' sont éparpillées.');
      o.poser(corps);
    }

    async function page(p, fichier) {
      const corps = el('div', null), actions = el('div', 'actions');
      actions.append(bouton('◂ La question', () => fiche(p)));
      corps.append(el('p', 'attente', 'Chargement…'));
      o.poser([tete(p, 'Page du wiki · ' + ETATS.get(dit(p))[3]), el('h2', null, p.titre), actions, corps]);
      try {
        if (typeof fichier !== 'string' || !PAGE.test(fichier)) throw new Error('adresse refusée');
        const r = await fetch('wiki/' + fichier);
        if (!r.ok) throw new Error('page absente');
        const texte = new TextDecoder().decode(await r.arrayBuffer());
        const nom = fichier === p.fichier ? null : /^#\s+(.+)/m.exec(texte);   // une page de suivi dit ce qu'elle est ; le titre du sujet, lui, est déjà affiché
        corps.replaceChildren(...(nom ? [el('p', 'texte', nom[1].trim())] : []), el('p', 'avis', 'wiki/' + fichier), ...mettreEnPage(texte, el, adresse, (nom, cible) => {
          const autre = toutes.find((x) => x.fichier === cible);   // un autre sujet de la liste, ou une page de suivi de celui-ci ; le reste n'est que du texte
          return autre ? bouton(nom, () => choisir(autre, true)) : cible.startsWith('suivi/' + p.id + '/') ? bouton(nom, () => page(p, cible)) : null;
        }));
      } catch (err) { corps.replaceChildren(el('p', 'attente', 'Cette page du wiki n\'a pas pu être lue : ' + err.message + '.')); }
      o.zones();
    }

    // Ce que calque.js dessine : un trait par problématique retenue ; une seule ressort, avec ses noms : celle qu'on lit, sinon celle
    // qu'on survole. Pendant qu'on en lit une, celle qu'on survole reprend seulement son trait ordinaire.
    function scene(cam) {
      traces = [];
      const ouverte = bloc.open || o.points === null;            // sur un fond vide, les traits restent même liste fermée (téléphone)
      if (bloc.hidden || (!ouverte && !choisie)) return null;
      const proj = (pts) => pts.map((v) => { const q = C.projeter(cam, v[0], v[1], v[2]); return q && [q[0], q[1]]; }), liens = [], noms = [];
      for (const p of toutes) {
        const vive = p === (choisie || survolee);
        if (!p.a || !p.b || !(vive || p === survolee || (ouverte && retenue(p)))) continue;
        const A = o.lieu(p.a), B = o.lieu(p.b), t = proj(courbe(A, B, 0.18)), teinte = TEINTES[groupe(p)];
        const force = vive ? 0.95 : choisie && p !== survolee ? 0.09 : 0.75;
        traces.push({ p, t });
        liens.push({ t, encre: 'rgba(' + teinte + ',' + force + ')', large: vive ? 2 : 1, tirets: vive ? [7, 5] : [3, 4], bouts: vive ? 0 : 2 });
        if (!vive) continue;
        for (const x of p === choisie ? p.c : []) {              // les liens qui existent : A – intermédiaire – B
          const M = o.lieu(x.p);
          for (const E of [A, B]) liens.push({ t: proj(courbe(E, M, 0.06)), encre: 'rgba(' + teinte + ',0.4)', large: 1, tirets: [], bouts: 0 });
          const m = C.projeter(cam, M[0], M[1], M[2]);
          if (m) noms.push({ x: m[0], y: m[1], nom: x.nom, r: 3, fort: false });
        }
        for (const [q, nom] of [[t[0], p.A], [t[t.length - 1], p.B]]) if (q) noms.unshift({ x: q[0], y: q[1], nom, r: 6, fort: true });
      }
      return { liens, noms };
    }

    // La problématique dont le trait passe sous le doigt (à « rayon » pixels près), ou null.
    function sous(x, y, rayon) {
      let mieux = null, note = rayon * rayon;
      for (const { p, t } of traces) for (let i = 1; i < t.length; i++) {
        const a = t[i - 1], b = t[i];
        if (!a || !b) continue;
        const dx = b[0] - a[0], dy = b[1] - a[1], u = Math.min(1, Math.max(0, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1)));
        const e = (a[0] + u * dx - x) ** 2 + (a[1] + u * dy - y) ** 2;
        if (e <= note) { note = e; mieux = p; }
      }
      return mieux;
    }

    return {
      charger, scene, sous, choisir,
      survoler: (p) => { if (p !== survolee) { survolee = p; o.salir(); } },
      bulle: (p) => ({ cle: p.id, titre: p.titre, note: 'Sujet du wiki · ' + ETATS.get(dit(p))[3] }),
      oublier: () => { if (choisie) { choisie = null; lister(); } },   // on lit un point de la carte à la place
      get choisie() { return choisie; },
      get nombre() { return toutes.length; },
      trouver: (id) => toutes.find((p) => p.id === id) || null,
      absente: () => { dire('La question demandée par l\'adresse n\'est pas dans la liste : elle n\'a pas passé toutes les vérifications, ou elle n\'existe pas.'); o.zones(); },
      // les grands domaines de la carte (lieux.json) : { nom, dir, d, n, cat, code }, pour une machine qui n'a pas les publications
      reperes: () => domaines.map(([nom, v]) => ({ nom, dir: v.dir, d: v.d, n: v.n, cat: v.cat, code: v.code ? Float32Array.from(v.code) : null })),
      fermerListe: () => { bloc.open = false; },
      adresse: (a) => { if (choisie) a.set('prob', choisie.id); if (!bloc.hidden && !bloc.open && !o.mobile) a.set('problemes', 0); },
    };
  };
})(window.Cosmos = window.Cosmos || {});

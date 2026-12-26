// lanceur.js — l'écran. Il montre l'état que donne lanceur.py et lui envoie des actions ; il ne décide de rien d'autre.
// Tout texte venu d'ailleurs est posé comme du texte (textContent), jamais comme du HTML.
(async function (L) {
  'use strict';
  const M = L.mots, $ = (id) => document.getElementById(id);
  const el = (nom, classe, ...dedans) => { const e = document.createElement(nom); if (classe) e.className = classe; e.append(...dedans.filter((x) => x !== null && x !== undefined && x !== '')); return e; };
  const bouton = (texte, faire, classe = 'petit') => { const b = el('button', classe, texte); b.type = 'button'; b.onclick = faire; return b; };
  const dire = (x, ...a) => (typeof x === 'function' ? x(...a) : x);

  // ---------------------------------------------------------------- parler au lanceur
  let jeton = sessionStorage.getItem('jeton');
  const billet = new URLSearchParams(location.search).get('billet');
  const coupe = (texte, bien) => { document.querySelectorAll('dialog[open]').forEach((d) => d.close()); $('coupe').textContent = texte; $('coupe').classList.toggle('bien', !!bien); $('coupe').hidden = false; document.querySelectorAll('main button, main input').forEach((x) => { x.disabled = true; }); };
  if (billet) {
    history.replaceState(null, '', '/');                       // le billet ne sert qu'une fois : il n'a rien à faire dans l'adresse
    const r = await fetch('/api/entrer', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ billet }) }).catch(() => null);
    if (r && r.ok) { jeton = (await r.json()).jeton; sessionStorage.setItem('jeton', jeton); }
  }
  const demander = (adresse, options = {}) => fetch(adresse, Object.assign(options, { headers: Object.assign({ 'X-Cosmos-Jeton': jeton || '' }, options.headers) }));
  const agir = (action, plus = {}) => demander('/api/agir', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.assign({ action }, plus)) }).catch(() => null);

  // ---------------------------------------------------------------- ce qui ne change qu'avec la langue
  L.titre($('titre'));
  $('ouvrir-reglages').append(L.picto('reglages'), el('span'));      // le mot, pas la roue seule : on ne devinait pas que c'était un bouton
  $('voir').append(L.picto('voir'), el('span'));
  $('ouvrir-communaute').append(L.picto('communaute'), el('span'));
  for (const cle of ['chercher', 'resoudre']) $(cle).append(L.picto(cle, 3), el('strong'));
  $('s-titre').tabIndex = -1;
  function habiller() {
    document.documentElement.lang = M.langue; $('etat').setAttribute('aria-label', M.etat);
    for (const [id, mot] of [['ouvrir-reglages', M.reglages], ['voir', M.voirAttend], ['ouvrir-communaute', M.communaute.titre], ['chercher', M.chercher], ['resoudre', M.resoudre]]) $(id).lastChild.textContent = mot;
    $('don-titre').textContent = M.don.titre; $('lancer').textContent = M.lancer; $('choix').setAttribute('aria-label', M.travail);
    $('sujet-q').placeholder = M.sujets.cherche; $('sujet-q').setAttribute('aria-label', M.sujets.cherche);
  }
  habiller();
  const montrerCiel = L.ciel($('ciel'));

  let E = null, travail = 'chercher', premier = null, don = null, cielDe = null;     // E : l'état ; don : ce que la personne a choisi ; premier : le métier que J'Y VAIS a préparé
  const choisis = new Set(), peints = {};
  const change = (cle, ...quoi) => { const t = JSON.stringify(quoi); if (peints[cle] === t) return false; peints[cle] = t; return true; };
  function parler(choix) { L.parler(choix); habiller(); for (const cle of Object.keys(peints)) if (cle !== 'genre') delete peints[cle]; }      // tout se redessine, sans recharger la page : le don réglé, les sujets cochés et la session en cours restent. genre : lui dit si le don choisi vaut encore

  // ---------------------------------------------------------------- l'état : trois mots ; une ligne de plus seulement si quelque chose bloque, ou au clic
  const TON = { cherche: ['attend', 'neutre'], chargement: ['attend', 'neutre'], controle: ['attend', 'neutre'], ouverture: ['attend', 'neutre'], pret: ['bon', 'bon'], refus: ['faux', 'faux'], pause: ['vide', 'attention'], absent: ['vide', 'neutre'],
    casse: ['faux', 'faux'], trouve: ['bon', 'bon'], relie: ['bon', 'bon'], pas_relie: ['vide', 'neutre'] };
  const ouvertes = new Set();
  const zip = (cle) => cle === 'github' && E.maj.phase === 'zip';      // un ZIP : rien ne peut en partir, relié ou non
  const bloque = (cle, s) => (zip(cle) ? true : cle === 'cosmos' ? ['chargement', 'refus', 'pause', 'absent'].includes(s.phase) : cle === 'agent' && (['absent', 'casse', 'refus'].includes(s.phase) || (s.phase === 'trouve' && s.connecte === false)));
  function etat(cle) {
    const s = E[cle], puce = $('puce-' + cle), li = $('ligne-' + cle), panne = cle === 'cosmos' && s.phase === 'refus';
    const paye = cle === 'agent' && s.phase === 'trouve' && s.connecte !== false && s.famille === 'officiel' && s.argent !== 'non' && E.limites.phase !== 'lecture';
    let [picto, ton] = TON[s.phase];
    if (cle === 'agent' && s.phase === 'trouve') { if (s.connecte === false) [picto, ton] = ['vide', 'attention']; else if (paye) [picto, ton] = ['attention', 'attention']; }
    if (cle === 'cosmos' && s.phase === 'pret' && !s.verifie) ton = 'attention';
    if (zip(cle)) [picto, ton] = ['attention', 'attention'];
    const marque = L.picto(picto); marque.classList.add(ton);
    const [phrase, suite, texte, action] = dire(zip(cle) ? M.zip : panne ? M.pannes[s.code] || M.pannes.inconnue : M[cle][s.phase], s), arret = bloque(cle, s), montre = arret || ouvertes.has(cle);
    const avoir = action && !(action === 'reparer' && !s.abime) && !(action === 'maj' && ['sans', 'zip'].includes(E.maj.phase));      // sans origine connue, rien à reprendre : ni la promesse, ni le bouton
    puce.replaceChildren(marque, el('span', '', ((cle === 'agent' && s.nom) || M.noms[cle]) + (paye ? ' · ' + M.agent.paye(s) : '')), el('span', 'lu', M.deuxPoints + phrase));
    if (cle === 'agent' && !arret) { puce.removeAttribute('aria-expanded'); puce.setAttribute('aria-haspopup', 'dialog'); } else { puce.removeAttribute('aria-haspopup'); puce.setAttribute('aria-expanded', String(montre)); }
    li.hidden = !montre; li.setAttribute('aria-live', s.phase === 'chargement' ? 'off' : 'polite');      // sinon chaque morceau reçu serait relu à voix haute
    const corps = el('div', '', phrase, suite && (avoir || action !== 'reparer') ? el('span', 'suite', suite) : '');
    if (s.total) {
      const a = el('div', 'avance'), i = el('i'); i.style.width = Math.min(100, 100 * s.fait / s.total) + '%'; a.append(i);
      a.setAttribute('role', 'progressbar'); a.setAttribute('aria-valuenow', Math.round(100 * s.fait / s.total)); a.setAttribute('aria-label', phrase); corps.append(a);
    }
    if (cle === 'github' && montre && !zip(cle) && E.session.phase === 'aucune') corps.append(voirEnvoi());
    if (s.detail) corps.append(el('details', '', el('summary', '', M.detail), el('code', '', s.detail)));
    const ancien = li.querySelector(':scope > button');
    if (avoir && ancien && ancien.textContent === texte && li.dataset.phase === s.phase) return li.firstChild.replaceWith(corps);      // le même bouton reste : un clic en cours n'est pas perdu
    const garde = li.contains(document.activeElement);
    li.dataset.phase = s.phase;
    li.replaceChildren(corps, avoir ? bouton(texte, () => (action === 'maj' ? mettreAJour() : agir(action))) : '');
    if (garde && li.querySelector('button')) li.querySelector('button').focus();
  }
  for (const cle of ['cosmos', 'agent', 'github']) {
    const p = el('button'), li = el('div', 'ligne'); p.type = 'button'; p.id = 'puce-' + cle; li.id = 'ligne-' + cle; li.hidden = true; $('puces').append(p); $('lignes').append(li);
    p.onclick = () => { if (cle === 'agent' && !bloque(cle, E[cle])) return reglages(); ouvertes[ouvertes.has(cle) ? 'delete' : 'add'](cle); etat(cle); };
  }

  // ---------------------------------------------------------------- le don : des pour cent si on les lit, sinon des dollars ou des jetons
  const DOLLARS = [1, 2, 5, 10, 20, 50, 100], JETONS = [0.5e6, 1e6, 2e6, 5e6, 10e6, 20e6, 50e6], MINUTES = [15, 30, 60, 120, 240, 480];
  const examen = () => (E.agent.phase === 'trouve' && E.agent.famille === 'local' && !E.agent.essai.sait ? E.agent.essai : null);      // un modèle local passe un examen avant de travailler
  function mesure() {                                           // ce que règle le curseur : { genre, … } ou null
    const a = E.agent, l = E.limites;
    if (examen()) return null;
    if (a.phase === 'trouve' && a.mode === 'temps') return { genre: 'minutes', pas: MINUTES };
    if (a.phase !== 'trouve' || a.connecte === false || l.phase === 'lecture' || l.phase === 'sans') return null;
    if (a.mode === 'cle') return a.cle === 'claude' ? { genre: 'dollars', pas: DOLLARS } : { genre: 'jetons', pas: JETONS };
    const f = ['semaine', 'cinq_heures', 'modele'].map((g) => (l.fenetres || []).find((x) => x.genre === g)).find(Boolean);
    return f ? { genre: 'part', f, pris: Math.ceil(f.pris), libre: 100 - Math.ceil(f.pris) } : { genre: 'jetons', pas: JETONS, sansCle: true };
  }
  const clair = (m) => (m.genre === 'part' ? M.don.part(don, m.f) : M.don[m.genre](don));
  function montant() { const m = mesure(); return !m || (m.genre === 'part' && m.libre < 1) ? null : clair(m); }      // le don en clair, ou null si rien n'est possible
  function peindreDon() {
    const m = mesure(), c = $('curseur'), plus = [], F = M.don;
    $('don').hidden = !m;
    if (!m) return;
    if (peints.genre !== m.genre) don = null;
    peints.genre = m.genre;
    if (m.genre === 'part') {
      const plein = m.libre < 1, cinq = m.f.genre === 'semaine' && E.limites.fenetres.find((x) => x.genre === 'cinq_heures'), cal = E.don.calage[E.agent.cle];
      if (don === null || don > m.libre) don = Math.min(5, m.libre);
      Object.assign(c, { min: 0, max: 100, step: 1, value: m.pris + don, disabled: plein });
      $('don-legende').replaceChildren(el('b', 'l-pris', F.pris(m.pris)));
      plus.push(plein ? F.plein(m.f) : F.libre(m.libre - don, m.f), cal && cal.offre === E.agent.offre ? F.estimation(cal, don, E.don.couts) : '', cinq && !plein ? F.cinq(cinq) : '');
      largeurs(m.pris, don); $('don-plus').open = $('don-plus').open || plein;
    } else {
      const une = m.genre === 'minutes' && E.agent.essai ? E.agent.essai.minutes : 0;                 // le temps d'une question, mesuré par l'examen
      if (!m.pas.includes(don)) don = m.genre === 'minutes' ? m.pas.find((x) => x >= Math.max(30, une)) || m.pas[m.pas.length - 1] : m.pas[2];
      const i = m.pas.indexOf(don);
      Object.assign(c, { min: 0, max: m.pas.length - 1, step: 1, value: i, disabled: false });
      $('don-legende').replaceChildren(F.legende);
      plus.push(m.sansCle ? F.illisible[E.limites.silence] || F.illisible.muet : F.dit[m.genre], m.genre === 'jetons' ? F.relus(E.equivalences.compter.relu) : E.agent.famille === 'local' ? F.gratuit : '', une ? F.parQuestion(une) : '');
      if (E.limites.silence === 'compte') $('don-plus').open = true;
      largeurs(0, 100 * i / (m.pas.length - 1));
    }
    $('don-valeur').textContent = montant() ? montant() + (m.genre === 'part' ? '' : F.auPlus) : '';
    $('don-detail').replaceChildren(...[...plus, M.total(E.don)].filter(Boolean).map((x) => el('p', '', x)));
    c.setAttribute('aria-label', F.titre); c.setAttribute('aria-valuetext', $('don-valeur').textContent);
  }
  function largeurs(pris, donne) { const b = $('blocs').children; b[0].style.width = pris + '%'; b[1].style.width = donne + '%'; }
  $('curseur').addEventListener('input', () => {
    const m = mesure(), v = +$('curseur').value;
    don = m.genre === 'part' ? Math.max(1, Math.min(m.libre, v - m.pris)) : m.pas[v];
    peindreDon(); peindreDepart();
  });

  // ---------------------------------------------------------------- la part de l'ordinateur : combien d'agents travaillent en même temps. Elle se choisit dans PARAMÈTRES ; l'accueil dit ce qu'elle donne
  const PARTS = [{ mode: 'un' }, { mode: 'part', part: 0.5 }, { mode: 'part', part: 0.8 }, { mode: 'part', part: 1 }, { mode: 'adaptatif' }];
  const reglee = () => E.reglages.puissance || PARTS[0], pareil = (a, b) => a.mode === b.mode && (a.mode !== 'part' || Math.abs(a.part - b.part) < 1e-9), rangee = (r) => (r.mode === 'un' ? 0 : r.mode === 'part' ? r.part : 2);
  function place(r) {                                           // ce que ce réglage donne maintenant : { n, limite } ; su : l'ordinateur l'a dit. Sinon, un seul agent
    const m = E.machine || {}, l = m.phase === 'lu' ? m.choix || [] : [];      // un lanceur plus ancien n'en dit rien
    if (r.mode === 'un' || m.un_seul || E.agent.famille === 'local') return { n: 1, su: true };
    const c = l.filter((x) => x.mode === r.mode && (r.mode !== 'part' || x.part >= r.part - 1e-9)).sort((a, b) => a.part - b.part)[0];      // une part écrite à la main : la sienne si le lanceur la donne, sinon celle du dessus, et « jusqu'à » reste vrai
    return c ? { n: Math.min(20, Math.max(1, Math.floor(c.agents) || 1)), limite: c.limite, su: true } : { n: 1 };      // zéro : plus de place, mais le premier agent part toujours
  }
  const annonce = () => { const n = place(reglee()).n; return travail === 'resoudre' && choisis.size ? Math.min(n, choisis.size) : n; };      // ce que dit la phrase de départ, et ce que la session ne dépassera pas : un agent par sujet choisi, au plus

  // ---------------------------------------------------------------- chercher, résoudre, et les sujets du wiki
  function choisir(quoi, metier = null) {                       // un clic sur CHERCHER ou RÉSOUDRE : pas de métier en particulier
    travail = quoi; premier = metier;
    for (const cle of ['chercher', 'resoudre']) { $(cle).setAttribute('aria-checked', String(travail === cle)); $(cle).tabIndex = travail === cle || (!travail && cle === 'chercher') ? 0 : -1; }
    $('sujets').hidden = travail !== 'resoudre' || !E.wiki.sujets.length;
    if (travail === 'resoudre') peindreSujets();
    peindreDepart();
  }
  for (const cle of ['chercher', 'resoudre']) $(cle).onclick = () => choisir(cle);
  $('choix').addEventListener('keydown', (e) => { if (/^Arrow/.test(e.key) && E.preuves) { const b = $(document.activeElement.id === 'chercher' ? 'resoudre' : 'chercher'); b.focus(); choisir(b.id); e.preventDefault(); } });
  const simple = (t) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  function peindreSujets() {
    const tous = E.wiki.sujets, mots = simple($('sujet-q').value).split(/\s+/).filter(Boolean), AU_PLUS = 40;
    const vus = tous.filter((s) => { const t = simple(s.titre + ' ' + s.id); return mots.every((m) => t.includes(m)); });
    $('sujet-liste').replaceChildren(...vus.slice(0, AU_PLUS).map((s) => {
      const c = el('input'); c.type = 'checkbox'; c.checked = choisis.has(s.id);
      c.onchange = () => { if (c.checked) choisis.add(s.id); else choisis.delete(s.id); premier = null; noter(); peindreDepart(); };
      return el('li', '', el('label', '', c, el('span', '', s.titre)));
    }));
    const noter = () => { $('sujet-note').textContent = !tous.length ? '' : !vus.length ? M.sujets.aucun : vus.length > AU_PLUS ? M.sujets.plus(vus.length - AU_PLUS) : ''; };
    noter();
  }
  $('sujet-q').addEventListener('input', peindreSujets);

  // ---------------------------------------------------------------- la phrase d'avant le départ
  function peindreDepart() {
    const p = $('phrase'), combien = montant(), P = M.phrase;
    const non = E.maj.phase === 'cours' ? P.maj : E.agent.phase === 'cherche' || (E.agent.phase === 'trouve' && E.agent.connecte !== false && E.limites.phase === 'lecture') ? P.lecture
      : E.agent.phase !== 'trouve' || E.agent.connecte === false ? P.sansAgent : E.maj.phase === 'zip' ? P.zip : !combien ? P.plein : travail === 'resoudre' && !E.wiki.sujets.length ? P.resoudre : null;
    const x = examen(), local = E.agent.famille === 'local' && travail === 'resoudre', autre = [M.autre, reglages];
    geste = ['absent', 'casse'].includes(E.agent.phase) ? [M.brancher, reglages] : local ? autre : !x ? [M.lancer, lancer] : { aucun: [M.essayer, () => agir('essayer')], cours: [M.session.arreter, () => agir('arreter')], panne: [M.encore, () => agir('essayer')], fini: autre }[x.phase];
    $('lancer').textContent = geste[0]; const rien = [P.zip, P.maj].includes(non); $('lancer').disabled = rien || !(local || x || geste[1] === reglages) && !!non;
    $('phrase-envoi').textContent = '';
    if (local || x || non) { p.textContent = rien ? non : local ? P.essai.resoudre : x ? dire(P.essai[x.phase === 'fini' ? 'rate' : x.phase], x) : non; return; }
    p.replaceChildren((travail === 'chercher' ? P.chercher : choisis.size ? P.choisis(choisis.size) : P.file) + ' · ' + (premier ? S.metiers[premier] + ' · ' : ''), el('b', '', combien), ' · ' + P.agents(annonce()));
    $('phrase-envoi').textContent = envoiSeul() ? (seraVu() ? P.envoiEtDire : P.envoi) : seraVu() ? P.dire : '';
  }
  const envoiSeul = () => (E.reglages.envoi || 'auto') === 'auto' && ['relie', 'cherche'].includes(E.github.phase) && !!E.reglages.depot;      // chaque travail fini partira sans autre clic : dit avant le départ, et déjà pendant que GitHub se lit
  const seraVu = () => autour().accord !== 'non' && ['relie', 'cherche'].includes(E.github.phase) && !!E.reglages.depot;      // les autres verront nos tâches en cours : pareil, et rien n'est enregistré avant le clic
  let geste = [M.lancer, () => {}];
  $('lancer').onclick = () => geste[1]();
  function lancer() {
    const a = E.agent, d = $('avertir'), A = M.avertir, fermer = () => d.close(), agents = annonce(), dit = seraVu();      // agents, dit : le nombre et la phrase lus au moment du clic
    const payant = A.payer(a, montant()), vu = { genre: mesure().genre, valeur: don }, accord_ = payant ? Object.assign({ agent: a.cle, argent: a.argent }, vu) : null;      // le oui dit pour quoi il est donné : le lanceur le compare
    if (E.reglages.averti.includes(a.cle) && !payant) return partir(a, vu, null, agents, dit);
    const oui = bouton(A.oui, async () => { d.close(); await agir('averti', { agent: a.cle }); partir(a, vu, accord_, agents, dit); }, 'fort'), titre = el('h2', '', A.titre);
    titre.id = 'avertir-titre';
    let accord = '';
    if (payant) { const c = el('input'); c.type = 'checkbox'; oui.disabled = true; c.onchange = () => { oui.disabled = !c.checked; }; accord = el('label', 'oui', c, el('span', '', payant)); }      // jamais coché d'avance, redemandé à chaque fois
    const liste = (l) => el('ul', '', ...l.map((x) => el('li', '', x)));
    d.replaceChildren(titre, liste(A.points(a, montant(), agents)), el('details', '', el('summary', '', A.plus), liste(A.suite(a))), accord, el('div', 'boutons', bouton(A.non, fermer), oui));
    d.showModal();
  }
  async function partir(a, don, accord, agents, dit) {          // a, agents, dit : l'agent, le nombre et la phrase que la personne avait sous les yeux
    if (dit && autour().accord === null) await agir('reseau', { accord: 'oui' });      // le premier départ enregistre ce que l'écran disait ; pas gardé : rien ne se publie, et la session part quand même
    const r = await agir('partir', { agent: a.cle, travail, sujets: travail === 'resoudre' ? [...choisis] : [], metier: premier, don, accord, agents });
    if (r && !r.ok) { $('phrase').textContent = M.phrase.change; agir('agent'); }                    // refusé : ce que la personne a vu n'est plus vrai
  }

  // ---------------------------------------------------------------- pendant, et après
  const S = M.session, enCours = () => ['prepare', 'travaille', 'arrete'].includes(E.session.phase);
  let depuis = ['', 0];                                        // ce que l'agent est en train de faire, et depuis quand
  function peindreSession() {
    const s = E.session, vit = enCours(), la = s.phase !== 'aucune';
    const passe = $('session').hidden === la;                  // l'écran change d'un coup : le clavier suit, sans tomber sur un bouton qui arrête ou qui lance
    $('session').hidden = !la; $('session').classList.toggle('vit', vit);
    for (const x of ['don', 'travail', 'depart']) $(x).classList.toggle('range', la);
    if (passe && !document.querySelector('dialog[open]')) $(la ? 's-titre' : 'chercher').focus();
    if (!la) return;
    const refus = s.phase === 'refus', finie = s.phase === 'finie', equipe = (vit && s.agents) || [], ici = equipe.length, deux = ici > 1;
    const libre = vit && s.phase !== 'arrete' && !!s.agents && !ici, attente = libre && s.permis === 0, rien = attente || (libre && s.phase === 'prepare');      // rien : personne au travail ; les champs d'une session à un seul parlent encore du dernier
    const sur = Math.max(s.annonce || s.permis || 0, ici), serre = attente || ici > s.permis;      // sur : ce qui était annoncé au clic
    const ou = typeof s.permis === 'number' && (attente || (s.phase === 'travaille' && ici && sur > 1)) ? S.place(ici, s.permis, sur, S.limites[s.limite]) : '';      // un seul agent annoncé : l'écran d'une session à un seul
    $('s-titre').textContent = refus ? S.pasParti : finie ? S.fini : s.phase === 'arrete' ? S.arrete : deux ? S.auTravail(ici) : attente ? S.attente : (!rien && S.metiers[s.metier]) || S.prepare;
    const avance = s.genre === 'minutes' && vit && s.debut ? Math.min(1, (Date.now() / 1000 - s.debut) / 60 / s.valeur) : s.avance || 0;
    $('s-reste').textContent = refus ? '' : finie ? S.bilan(s) : S.donne[s.genre] ? S.donne[s.genre](s.valeur * avance, s.valeur) : '';
    $('s-jauge').hidden = refus; $('s-jauge').firstElementChild.style.width = 100 * avance + '%'; $('s-jauge').setAttribute('aria-valuenow', Math.round(100 * avance)); $('s-jauge').setAttribute('aria-label', M.don.titre);
    const fermes = E.sites.liste.length;
    if (depuis[0] !== s.fait + s.numero) { depuis = [s.fait + s.numero, Date.now()]; if (s.fait === 'prend') setTimeout(() => { if (E) peindreSession(); }, 6100); }
    const patiente = !finie && s.fait === 'prend' && Date.now() - depuis[1] > 6000;                      // un agent coupé pendant qu'il réservait laisse son verrou une minute
    const v = E.envoi, repos = !refus && !!v.repos, seul = finie && !!v.seul && !repos, recap = seul && { phase: v.phase, tout: !!v.tout, envoyes: v.envoyes || 0, a_envoyer: v.a_envoyer || 0, total: v.total || 0, reste: (v.colis || []).filter((c) => !c.adresse).length };
    if (change('s-repos', repos, vit, E.maj.phase === 'cours')) { $('s-repos').hidden = !repos; $('s-repos').textContent = repos ? M.envoi.repos : ''; if (repos && vit) $('s-repos').append(voirEnvoi()); }      // GitHub a refusé : des travaux attendent ici. Une fois la session finie, le bouton du bas les prépare
    if (!change('session', s.phase, s.titre, s.numero, moi(), s.fait, s.sur, s.deposes, s.raison, s.code, finie && fermes, patiente, E.maj.phase === 'cours', deux && equipe, ou, serre, rien, recap, repos)) return;
    $('s-place').textContent = ou; $('s-place').className = serre ? 'attention' : '';
    $('s-agents').hidden = !deux; $('s-fait').hidden = deux || rien;    // à plusieurs, une ligne par agent
    $('s-agents').replaceChildren(...(deux ? equipe : []).map((a) => { const l = el('li', '', el('b', '', S.courts[a.metier] || a.metier), el('span', '', a.titre), el('small', '', S.courts[a.fait] || S.faits[a.fait] || ''), moi() ? el('small', 'qui', moi(a.numero)) : ''); l.title = a.sur || ''; return l; }));
    const sujet = vit && !deux && !rien ? s.titre || '' : ''; $('s-sujet').textContent = sujet; if (sujet && moi()) $('s-sujet').append(' ', el('small', '', moi(s.numero)));
    $('s-fait').textContent = refus ? S.refus[s.code] || S.refus.inconnue : finie ? S.raisons[s.raison] || '' : patiente ? S.patiente : (S.faits[s.fait] || '') + (s.sur ? M.deuxPoints + s.sur : '');
    const l = s.deposes || [], aEnvoyer = finie && !seul && (l.length > 0 || repos);
    $('s-deposes').replaceChildren(...l.map((d) => el('li', '', [S.genres[d.genre] || d.genre, d.titre].filter(Boolean).join(' · '), d.verdict ? el('small', '', ' · ' + M.outil.verdict(d.verdict) + (d.a_confirmer ? S.aConfirmer : '')) : '')), finie && !l.length ? el('li', 'neant', E.agent.famille === 'local' && s.taches ? S.rienLocal(s.taches) : S.rien) : '');
    const technique = refus ? s.detail : finie && ['panne', 'erreur'].includes(s.raison) ? s.panne : '';
    if (technique) $('s-fait').append(el('details', '', el('summary', '', M.detail), el('code', '', technique)));
    if (!change('boutons', vit, s.phase === 'arrete', finie && fermes, aEnvoyer, E.maj.phase === 'cours', recap)) return;      // un agent bouge sans arrêt : ARRÊTER ne disparaît pas sous le doigt
    const garde = $('s-boutons').contains(document.activeElement);
    $('s-boutons').replaceChildren(...(vit ? [bouton(S.arreter, () => agir('arreter'), 'fort')] : [bouton(S.retour, () => agir('ranger')), finie && fermes ? bouton(S.sites(fermes), () => { reglages(); const s = $('reglages').querySelector('.site'); if (s) { s.querySelector('button').focus(); s.parentElement.scrollIntoView(); } }) : '', seul ? bouton(S.envoyes(recap), () => envoyer(recap.phase !== 'refus'), 'fort') : aEnvoyer ? bouton(S.envoyer, () => envoyer(), 'fort') : '']).filter(Boolean));
    if (s.phase === 'arrete') $('s-boutons').firstChild.disabled = true;
    if (aEnvoyer) $('s-boutons').lastChild.disabled = E.maj.phase === 'cours';
    if (garde) $('s-boutons').lastChild.focus();
  }
  setInterval(() => { if (E && enCours() && E.session.genre === 'minutes') peindreSession(); }, 1000);
  addEventListener('beforeunload', (e) => { if (E && enCours()) e.preventDefault(); });               // fermer la fenêtre arrête l'agent : le navigateur demande d'abord

  for (const genre of ['click', 'auxclick']) addEventListener(genre, (e) => {                          // un lien s'ouvre dans le navigateur habituel : cette fenêtre-ci ne prévient pas d'un faux site
    const a = e.button < 2 && e.target.closest && e.target.closest('a[href]'); if (a && a.origin !== location.origin) { e.preventDefault(); agir('dehors', { adresse: a.href }); }
  });

  // ---------------------------------------------------------------- le réseau : ce que font les agents des autres, et s'ils voient les nôtres. Des nombres, des identifiants et nos mots, posés comme du texte
  const X = M.reseau, autour = () => E.reseau || { phase: 'sans', accord: 'non' };      // un lanceur plus ancien n'en dit rien : rien à montrer, rien à demander
  const moi = (n) => { const i = autour().ici; return i ? (i.compte ? i.compte + '/' : '') + 's-' + i.session + (n ? '/' + n : '') : ''; };      // comme « identifiant » de reseau.py : sans le compte tant qu'on ne connaît pas son numéro
  $('s-reseau').onclick = () => { peindreAutres(); $('reseau').showModal(); };
  setInterval(() => { if (E && enCours()) peindreReseau(); }, 10000);      // « il y a 4 min » vieillit sans que le lanceur ait rien à dire
  function peindreReseau() {
    const e = autour(), r = E.session.recu, vit = enCours(), b = $('s-reseau'), ligne = vit && e.phase !== 'sans' ? X.autres(e) + ' · ' + X.lu(e.lu) : '', recu = vit && r ? X.recu(r) + (r.faute ? '. ' + (X.fautes[r.faute] || X.fautes.panne) : '') : '';
    if (change('s-reseau', ligne, recu)) { if (!ligne && document.activeElement === b) $('s-titre').focus(); b.textContent = ligne; b.hidden = !ligne; $('s-recu').textContent = recu; $('s-autres').hidden = !ligne && !recu; }
    if (change('reseau', e, Math.floor(Date.now() / 60000)) && $('reseau').open) peindreAutres();
  }
  function peindreAutres() {
    const e = autour(), d = $('reseau'), l = e.liste || [], n = e.manque || {}, titre = el('h2', '', X.titre), garde = d.contains(document.activeElement); titre.id = 'reseau-titre';
    const attend = [['dementi', 'dementi'], ['relire', 'troisieme_voix'], ['second', 'second_controle'], ['premier', 'controle'], ['refaire', 'rejeu'], ['tentative', 'tentative']].filter(([cle]) => n[cle]).slice(0, 3);      // l'ordre de reseau.py ; les mots de la page Communauté
    const autre = (p) => el('li', '', el('span', 'qui', p.session ? p.compte + '/s-' + p.session + '/' + p.numero : X.compte(p.compte)), el('span', '', S.courts[p.metier] || X.sansMetier), el('small', '', X.quand(p.depuis)), el('small', 'vise', p.vise));
    d.replaceChildren(titre, ...[e.ici ? panneau(X.toi, el('p', '', el('b', '', moi()), ' · ' + X.forces[e.ici.niveau]), el('p', 'dit', X.visible[e.publie ? 'oui' : e.accord === 'non' ? 'non' : 'attend'])) : '',
      panneau(X.autres(e), el('p', 'dit', X.lu(e.lu)), l.length ? el('ul', 'autres', ...l.map(autre)) : '', e.agents > l.length ? el('p', 'dit', C.autres(e.agents - l.length)) : '', el('p', 'dit', e.plein ? X.plein : X.seuls)),
      attend.length ? panneau(X.attend, el('ul', '', ...attend.map(([cle, mot]) => el('li', '', C.quoi[mot](n[cle]))))) : ''].filter(Boolean), el('div', 'boutons', bouton(X.fermer, () => d.close(), 'fort')));
    if (garde) d.querySelector('.boutons button').focus();
  }

  // ---------------------------------------------------------------- envoyer au wiki : la personne lit, puis décide, un colis à la fois
  const voirEnvoi = () => { const b = bouton(M.envoi.voir, () => envoyer()); b.disabled = E.maj.phase === 'cours'; return b; };      // les outils changent : on envoie après
  function envoyer(compte) { const tel = compte || E.envoi.tout; if (!tel) agir('preparer_envoi'); delete peints.envoi; peindreEnvoi(!tel); $('envoi').showModal(); }      // tel : ce que le lanceur a envoyé seul, ou envoie en ce moment, se lit tel quel
  const copier = (t, b) => navigator.clipboard.writeText(t).then(() => { b.textContent = M.envoi.copie; });
  function peindreEnvoi(debut) {
    const V = M.envoi, e = E.envoi, d = $('envoi'), titre = el('h2', '', V.titre), relie = E.github.phase === 'relie', ou = E.reglages.depot, attend = debut || e.phase === 'prepare' || !!e.clic, rien = e.phase === 'aucun', aPartir = (e.colis || []).filter((c) => !c.adresse).length; titre.id = 'envoi-titre';
    const colis = (c) => {
      const lire = [el('h3', '', c.titre.replace(/^Wiki : /, '')), ...(c.adresse ? [] : [el('p', 'joints', V.fichiers(c.fichiers.length)), el('ul', '', ...c.fichiers.map(([n, o]) => el('li', '', n + ', ' + V.poids(o)))), ...c.textes.map((t) => el('pre', '', t))])];
      const lien = c.adresse ? el('a', '', V.parti) : ''; if (lien) lien.href = c.adresse;
      const gestes = c.adresse ? [lien] : relie ? [bouton(V.envoyer, () => agir('envoyer', { colis: c.nom }), 'fort')]
        : c.textes.flatMap((t, i) => { const b = bouton(i ? V.suite : V.copier, () => copier(t, b)); return i ? [b] : [b, bouton(V.site, () => agir('site', { colis: c.nom }))]; });      // dans l'ordre des gestes : la suite se colle une fois le ticket ouvert
      for (const b of gestes) if (b.type) b.disabled = e.phase === 'envoie' || !ou || !!e.tout;
      return el('div', 'colis', ...lire, el('div', 'boutons', ...gestes));
    };
    d.replaceChildren(titre, ...(attend ? [el('p', '', V.prepare)] : rien ? [el('p', '', e.repos ? V.repos : V.inconnue), bouton(V.voir, () => { d.close(); envoyer(); })] : e.phase === 'refus' ? [el('p', '', V[e.code] || V.inconnue), e.faire ? el('code', '', e.faire) : '', e.detail ? el('details', '', el('summary', '', M.detail), el('code', '', e.detail)) : '']
      : [e.colis.length ? el('p', ou ? '' : 'attention', ou ? V.public(ou) : V.sansDepot) : el('p', '', V.aucun), e.seul && !e.tout ? el('p', '', V.seul(e.total || 0)) : '', e.plein && !e.tout ? el('p', 'attention', V.plein(aPartir)) : '', e.tout ? el('p', '', V.envoieTout(e.envoyes || 0, e.a_envoyer || 0)) : e.phase === 'envoie' ? el('p', '', V.envoie) : e.faute ? el('p', 'attention', V.faute) : '', ...e.colis.map(colis),
        e.restent.length ? el('details', '', el('summary', '', V.restent(e.restent.length)), ...e.restent.map((x) => el('p', '', x.id + M.deuxPoints + M.outil.reste(x)))) : '']).filter(Boolean),
    el('div', 'boutons', ...[!attend && relie && ou && e.phase === 'pret' && !e.tout && aPartir > 1 ? bouton(V.tout(aPartir), () => agir('envoyer_tout'), 'fort') : '', !attend && relie && aPartir ? bouton(V.plusTard, () => d.close()) : bouton(V.fermer, () => d.close(), 'fort')].filter(Boolean)));
  }

  // ---------------------------------------------------------------- la communauté : des nombres, des heures, et nos mots ; un inconnu a pu écrire le titre d'une question : du texte, jamais du HTML ni un lien
  const C = M.communaute;
  $('ouvrir-communaute').onclick = () => { if (!E) return; agir('communaute'); peindreCommunaute(); $('communaute').showModal(); };
  setInterval(() => { if (E && $('communaute').open && !document.hidden) agir('actifs'); }, 30000);      // page fermée ou cachée : rien n'est demandé ; ouverte, le lanceur ne lit qu'une fois en dix minutes
  function allerA(u) {                                          // prépare l'accueil, et s'arrête là : LANCER reste à la personne
    $('communaute').close(); choisis.clear(); choisir(u.travail, u.metier); $(u.travail).focus();
  }
  const T = C.tableau, vueT = { quand: 'mois', tri: null, tous: false }, DIX = 10;      // ce que la personne regarde : la période, la colonne du tri, et tout le monde ou les dix premiers
  const lui = (x) => (!x ? T.avantTickets : x.toi ? T.toi : x.nom || T.sansNom), voirT = (k, v) => () => { vueT[k] = v; peindreCommunaute(); };
  function peindreTableau(t, panneau, vers) {                   // écrit par la machine du dépôt : il se montre, et rien ici ne s'en sert pour choisir une tâche. vers : J'Y VAIS est-il à l'écran ?
    const i = vueT.quand === 'mois' ? 1 : 0, n = (x) => x[vueT.quand], place = (x) => x.rang[i] || 1e10, noms = t.colonnes, haut = Math.max(...t.barres);
    const vus = t.comptes.filter((x) => n(x).some(Boolean)).sort((a, b) => (vueT.tri === null ? 0 : n(b)[vueT.tri] - n(a)[vueT.tri]) || place(a) - place(b)), rangs = vus.filter((x) => !x.part), la = vueT.tous ? rangs : rangs.slice(0, DIX), moi = t.comptes.find((x) => x.toi);
    const ligne = (x) => el('tr', x.toi ? 'toi' : '', el('td', 'rang', x.part ? '' : x.rang[i] ? M.nb.format(x.rang[i]) : '–'), el('td', 'nom', lui(x), x.part ? el('small', '', ' · ' + T.tient) : ''),
      ...n(x).map((v, k) => { const d = el('td', v ? 'n' : 'n zero', M.nb.format(v)); d.setAttribute('data-mot', T.nombres[noms[k]] ? T.nombres[noms[k]](v) : noms[k]); return d; }), el('td', 'quand', T.quand(x.entre)));
    const tete = (dit, k, classe) => { const b = bouton(dit, voirT('tri', k), ''), e = el('th', classe, b); b.title = T.trier(dit); e.setAttribute('scope', 'col'); e.setAttribute('aria-sort', vueT.tri !== k ? 'none' : k === null ? 'ascending' : 'descending'); return e; };
    const simple = (dit, classe) => { const e = el('th', classe, dit); e.setAttribute('scope', 'col'); return e; };
    const periode = (quand, dit) => { const b = bouton(dit, voirT('quand', quand)); b.setAttribute('aria-pressed', String(vueT.quand === quand)); return b; };
    const barres = haut ? el('span', 'barres', t.barres.map((x) => (x ? '▁▂▃▄▅▆▇█'[Math.ceil(8 * x / haut) - 1] : '·')).join('')) : ''; if (barres) { barres.setAttribute('role', 'img'); barres.setAttribute('aria-label', T.barres(t.barres)); }
    const corps = [la, moi && !moi.part && !la.includes(moi) ? [moi] : [], vus.filter((x) => x.part)].filter((l) => l.length).map((l) => el('tbody', '', ...l.map(ligne)));      // les rangs, la personne si elle est plus bas, et à part qui tient le dépôt
    const suite = (x) => el('li', '', el('span', '', x.titre || x.id, x.admis ? '' : el('small', '', ' · ' + T.personne)), el('span', 'passe', (x.avant ? '… ▸ ' : '') + x.suite.map((s) => lui(s.qui) + M.deuxPoints + s.mots.map((m) => T.pas[m] || m).join(', ')).join(' ▸ ') + ' · ' + T.entreLe(x.entre)), x.controlee ? el('b', '', T.controlee) : '');
    const nom = E.reglages && !E.reglages.nom_au_tableau;        // elle n'a encore rien dit : le chemin de la case, une fois
    return [panneau(T.titre, el('p', '', T.comptes(t.collaborent, t.jusqu_au)), el('p', 'activite', T.activite(t.barres[t.barres.length - 1], t.semaine), barres ? ' ' : '', barres), el('div', 'periodes', periode('mois', T.mois(t.jusqu_au)), periode('tout', T.tout)),
      corps.length ? el('table', 'tableau', el('thead', '', el('tr', '', tete(T.rang, null, 'rang'), simple(T.compte, 'nom'), ...noms.map((x, k) => tete(T.colonnes[x] || x, k, 'n')), simple(T.entre, 'quand'))), ...corps) : el('p', '', T.rien),
      rangs.length > DIX && !vueT.tous ? bouton(T.voirTous(rangs.length), voirT('tous', true)) : '', t.autres ? el('p', 'autres', T.autres(t.autres)) : '',
      t.une_voix ? el('div', 'faire', el('p', '', T.uneVoix(t.une_voix)), vers ? bouton(T.yAller, () => $('j-y-vais').focus()) : '') : '', nom ? bouton(T.nom, () => { $('communaute').close(); reglages(); $('nom-au-tableau').focus(); }) : ''),
    t.relais.length ? panneau(T.relais, el('ul', 'relais', ...t.relais.map(suite))) : ''];
  }
  const panneau = (nom, ...dedans) => el('div', 'panneau', el('h3', '', nom), ...dedans);
  function peindreCommunaute() {
    const c = E.communaute, a = E.actifs, d = $('communaute'), titre = el('h2', '', C.titre), u = c.utile, l = c.voix || []; titre.id = 'communaute-titre';
    const tenu = d.contains(document.activeElement) && document.activeElement.textContent;
    const compte = panneau(C.actifs, el('span', '', el('b', '', a.nombre ? C.combien(a) : ''), a.nombre && (a.vieux || Date.now() / 1000 - a.lu > 900) ? el('small', '', ' · ' + C.lu(a.lu)) : '')); compte.classList.add('nombre');      // pas relu depuis : son heure
    const etapes = (c.chemin || []).flatMap((n, i) => [i ? ' ▸ ' : '', el('b', '', M.nb.format(n)), ' ' + C.etapes[i](n)]);
    const cases = (x) => { const n = x.cases.filter(Boolean).length, s = el('span', 'cases', x.cases.map((oui) => (oui ? '■' : '□')).join('')); s.setAttribute('role', 'img'); s.setAttribute('aria-label', C.cases(n)); return s; };
    const liste = el('ul', 'voix', ...l.map((x) => el('li', '', cases(x), el('span', '', x.titre || x.id, el('small', '', ' · ' + C.attend[x.attend])))));
    const vais = u && E.session.phase === 'aucune' ? bouton(C.allerA, () => allerA(u)) : ''; if (vais) vais.id = 'j-y-vais';
    const p = [a.nombre ? compte : '',
      u || c.chemin ? panneau(C.utile, u ? el('div', 'faire', el('p', '', C.quoi[u.quoi](u.combien)), vais) : '', c.chemin ? el('p', 'etapes', ...etapes) : '',
        c.porte && c.chemin && !c.chemin[2] ? el('details', '', el('summary', '', C.pourquoi), el('p', '', C.porte(M.outil.porte(c)))) : '') : '',
      ...(c.tableau ? peindreTableau(c.tableau, panneau, !!vais) : []),
      l.length ? panneau(C.voix, liste, c.autres ? el('small', '', C.autres(c.autres)) : '') : '',
      c.visite ? panneau(C.visite, c.depuis ? el('small', '', M.quand(c.depuis)) : '', el('ul', '', ...Object.keys(C.recu).filter((k) => c.visite[k]).map((k) => el('li', '', C.recu[k](c.visite[k]))))) : ''].filter(Boolean);
    if (d.querySelector('details[open]')) p.forEach((x) => { const y = x.querySelector('details'); if (y) y.open = true; });
    d.replaceChildren(titre, ...(p.length ? p : [el('p', '', c.phase === 'refus' ? C.refus : c.phase === 'pret' ? C.rien : C.cherche)]), el('div', 'boutons', bouton(C.fermer, () => d.close(), 'fort')));
    if (tenu) ([...d.querySelectorAll('button, summary')].find((x) => x.textContent === tenu) || d.querySelector('.boutons button')).focus();      // le clavier reste où il était
  }

  // ---------------------------------------------------------------- réglages
  let touche = 0;                                              // le rang du site qu'on vient de rouvrir
  let depotFaux = null;                                        // ce qui a été tapé et refusé : gardé à l'écran, même si la fenêtre se redessine
  function reglages() { depotFaux = null; delete peints.reglages; peindreReglages(); if (!$('reglages').open) $('reglages').showModal(); }
  $('ouvrir-reglages').onclick = reglages;
  function radio(nom, coche, faire, ...dedans) { const i = el('input'); i.type = 'radio'; i.name = nom; i.checked = coche; i.disabled = !faire; i.onchange = faire; return el('label', faire ? '' : 'absent', i, ...dedans); }
  function peindreReglages() {
    const R = M.reg, d = $('reglages'), titre = el('h2', '', R.titre), a = E.agent, choix = a.choix || [], sansAgent = ['absent', 'casse'].includes(a.phase); titre.id = 'reglages-titre';
    const touches = () => [...d.querySelectorAll('button, input, select, summary')], rang = touches().indexOf(document.activeElement);
    const regler = (cle, valeur) => () => agir('regler', { cle, valeur });
    const la = (cle) => choix.find((x) => x.cle === cle), ligne = (x, nom, genre, plus) => radio('agent', !!x && x.cle === a.cle, x && regler('agent', x.cle), el('span', '', nom, plus || ''), el('small', '', x ? (x.reserve ? R.reserve : genre) : a.phase === 'cherche' ? R.cherche : (a.casses || []).includes(nom) ? R.casse : R.pasLa));
    let modeles = '';
    if ((a.modeles || []).length) {
      modeles = el('select'); modeles.setAttribute('aria-label', R.modele);
      for (const m of a.modeles) { const o = el('option', '', m.nom + ' · ' + m.serveur); o.value = m.cle; o.selected = la('local').modele === m.cle; modeles.append(o); }
      modeles.onchange = () => { agir('regler', { cle: 'modele', valeur: modeles.value }); agir('regler', { cle: 'agent', valeur: 'local' }); };
    }
    const nom = el('input'), nomDit = el('p', 'dit', R.nomDit[E.reglages.nom_au_tableau || 'avant']); nom.type = 'checkbox'; nom.id = 'nom-au-tableau'; nom.checked = E.reglages.nom_au_tableau === 'oui'; nomDit.id = 'nom-dit'; nom.setAttribute('aria-describedby', 'nom-dit');
    nom.onchange = async () => { const r = await agir('regler', { cle: 'nom_au_tableau', valeur: nom.checked ? 'oui' : 'non' }); if (!r || !r.ok) nom.checked = E.reglages.nom_au_tableau === 'oui'; };      // pas gardé : la case dit ce qui vaut
    const seul = el('input'), seulDit = el('p', 'dit', R.envoiDit); seul.type = 'checkbox'; seul.id = 'envoi-seul'; seul.checked = (E.reglages.envoi || 'auto') === 'auto'; seulDit.id = 'envoi-dit'; seul.setAttribute('aria-describedby', 'envoi-dit');
    seul.onchange = async () => { const r = await agir('regler', { cle: 'envoi', valeur: seul.checked ? 'auto' : 'main' }); if (!r || !r.ok) seul.checked = (E.reglages.envoi || 'auto') === 'auto'; };
    const parle = el('input'), direDit = el('p', 'dit', R.direDit); parle.type = 'checkbox'; parle.id = 'dire-reseau'; parle.checked = autour().accord !== 'non'; direDit.id = 'dire-dit'; parle.setAttribute('aria-describedby', 'dire-dit');      // jamais demandé : cochée, comme ce que dit la ligne du départ
    parle.onchange = async () => { const r = await agir('reseau', { accord: parle.checked ? 'oui' : 'non' }); if (!r || !r.ok) parle.checked = autour().accord !== 'non'; };
    const autres = choix.filter((x) => x.famille === 'autre');
    const groupe = (nom, ...l) => el('fieldset', '', el('legend', '', nom), ...l);
    const depot = el('input'), faute = el('span', 'attention');
    depot.type = 'text'; depot.id = 'depot'; depot.value = depotFaux === null ? E.reglages.depot || '' : depotFaux; depot.placeholder = R.depotForme; faute.textContent = depotFaux === null ? '' : R.depotFaux; depot.spellcheck = false; depot.autocomplete = 'off'; depot.setAttribute('aria-label', R.depot);
    depot.onchange = async () => { const r = await agir('regler', { cle: 'depot', valeur: depot.value.trim() }); depotFaux = r && r.ok && !(await r.json()).refuse ? null : depot.value; peindreReglages(); };
    const aide = el('details', '', el('summary', '', R.brancher), el('p', '', R.installer, ...R.guides.flatMap(([nom, ou], i) => { const l = el('a', '', nom); l.href = ou; return [i ? ', ' : ' ', l]; }), '.'), ...R.aide(a.dossier).map((x) => el('p', '', x)), bouton(R.encore, () => agir('agent')));
    if (sansAgent || d.querySelector('details[open]')) aide.open = true;
    const fin = bouton(R.fermer, () => d.close(), 'fort'); fin.disabled = E.maj.phase === 'cours';
    const couleurs = groupe(R.theme, ...Object.entries(R.themes).map(([v, dit]) => radio('theme', E.reglages.theme === v, regler('theme', v), el('span', '', dit)))); couleurs.className = 'enligne';
    const langues = groupe(R.langue, ...Object.entries(R.langues).map(([v, dit]) => { const x = el('span', '', dit); if (v !== 'auto') x.lang = v; return radio('langue', (E.reglages.langue || 'auto') === v, regler('langue', v), x); })); langues.className = 'enligne';
    const sites = E.sites, fermes = sites.liste.map((s, i) => el('div', 'site', el('span', '', s.site, el('small', '', R.site(s)), sites.faute && sites.site === s.site ? el('span', 'attention', M.outil.site(sites)) : ''), bouton(R.rouvrir, () => { touche = i; agir('rouvrir', { site: s.site }); })));
    if (sites.reste) fermes.splice(touche, 0, el('p', 'attention', R.reste(sites.reste)));      // à la place de la ligne partie : là où la personne regarde
    d.replaceChildren(titre,
      groupe(R.agent, ...['claude', 'codex'].map((c) => ligne(la(c), M.outils[c], c === a.cle && a.mode === 'cle' ? R.genres.cle : R.genres.officiel)), ligne(la('local'), R.local, R.genres.local, modeles), ...autres.map((x) => ligne(x, x.nom, R.genres.autre)), aide),
      a.famille === 'officiel' ? groupe(R.payer, ...Object.entries(R.payeurs).map(([v, dit]) => radio('payer', (['cle', 'abonnement'].includes(a.mode) ? a.mode : E.reglages.payer) === v, regler('payer', v), el('span', '', dit)))) : '',
      puissance(), groupe(R.depot, depot, faute), groupe(R.envoi, el('label', '', seul, el('span', '', R.envoiSeul)), seulDit, E.reseau ? el('label', '', parle, el('span', '', R.dire)) : '', E.reseau ? direDit : ''), fermes.length || sites.faute ? groupe(R.sites, ...fermes, sites.faute && !sites.liste.some((s) => s.site === sites.site) ? el('p', 'attention', sites.site ? M.outil.site(sites) : R.sitesPanne) : '', sites.faute && !sites.site ? el('details', '', el('summary', '', M.detail), el('code', '', sites.faute)) : '') : '', groupe(R.tableau, el('label', '', nom, el('span', '', R.nom)), nomDit), version(groupe), couleurs, langues,
      el('div', 'boutons', fin));
    if (rang >= 0) (touches()[rang] || d.querySelector('.boutons button')).focus();
  }

  function puissance() {                                        // la part de l'ordinateur : un choix par ligne, et le nombre d'agents qu'il donne maintenant
    const m = E.machine;
    if (!m) return '';                                          // un lanceur plus ancien : un agent à la fois, et rien à régler
    const P = M.puissance, r = reglee(), dit = (x) => el('p', 'dit', x);
    const seul = m.un_seul || (E.agent.famille === 'local' ? 'modele_local' : m.phase === 'inconnu' ? 'mesure' : null), choix = seul ? [] : PARTS.some((x) => pareil(x, r)) ? PARTS : [...PARTS, r].sort((a, b) => rangee(a) - rangee(b)), limite = S.limites[place(r).limite];
    const f = el('fieldset', '', el('legend', '', P.titre), seul ? el('p', '', P.seuls[seul]) : '',
      ...choix.map((x) => radio('puissance', pareil(x, r), () => garder(x), el('span', '', P.choix(x)), enCours() || !place(x).su ? '' : el('small', '', M.phrase.agents(place(x).n)))),      // pendant une session, ce qui est libre ne compte plus la place des agents au travail : c'est l'écran de la session qui dit combien
      seul ? '' : dit(P.adaptatif), m.phase === 'lecture' ? dit(P.lecture) : m.coeurs ? dit([P.machine(m), !enCours() && limite].filter(Boolean).join(' · ')) : seul ? '' : dit(P.illisible), m.carte ? dit(P.carte(m.carte, E.agent.famille === 'officiel')) : '');
    f.id = 'puissance'; return f;
  }
  function repeindrePuissance() {                               // cette partie seule : l'ordinateur est relu souvent, et le reste de la boîte n'a pas à bouger
    const a = $('puissance'), b = puissance();
    if (!a || !b) return;
    const rang = [...a.querySelectorAll('input')].indexOf(document.activeElement); a.replaceWith(b);
    if (rang >= 0) (b.querySelectorAll('input')[rang] || $('reglages').querySelector('.boutons button')).focus();
  }
  let file = Promise.resolve();
  const garder = (v) => { file = file.then(async () => {        // l'un après l'autre : le dernier choisi est le dernier gardé
    const r = await agir('regler', { cle: 'puissance', valeur: v });
    if (!r || !r.ok || (await r.json()).refuse) repeindrePuissance();      // pas gardé : l'écran dit ce qui vaut
  }); };

  function version(groupe) {                                    // d'où vient cette copie, et le seul bouton qui va chercher du neuf
    const V = M.maj, m = E.maj, cours = m.phase === 'cours', technique = m.phase === 'refus' && ['reseau', 'certificat', 'ecrire', 'inconnue'].includes(m.code) && m.detail;
    if (m.phase === 'sans') return '';
    if (m.phase === 'zip') return groupe(V.titre, el('p', '', M.zip.join(' ')));
    const b = bouton(V.bouton, () => { if (E.maj.phase !== 'cours') agir('maj'); }), dit = el('p', m.phase === 'refus' ? 'attention' : '', cours ? V.cours : m.phase === 'faite' ? V.faite(m) : m.phase === 'refus' ? V.refus[m.code] || V.refus.inconnue : '');
    b.id = 'maj'; b.disabled = enCours(); b.setAttribute('aria-disabled', String(cours)); dit.id = 'maj-dit'; b.setAttribute('aria-describedby', 'maj-dit');
    return groupe(V.titre, el('div', 'site', el('span', '', m.du ? V.du(m.du) : ''), b), dit.textContent ? dit : '', ...[m.faire, ...(m.phrases || []).map((x, i) => M.outil.maj(x, (m.raisons || [])[i])), ...(m.a_toi || [])].filter(Boolean).map((x) => el('code', '', x)),
      technique ? el('details', '', el('summary', '', M.detail), el('code', '', technique)) : '');
  }
  const mettreAJour = () => { reglages(); $('maj').focus(); agir('maj'); };
  $('reglages').addEventListener('cancel', (e) => { if (E.maj.phase === 'cours') e.preventDefault(); });      // on ne travaille pas pendant que les fichiers changent

  // ---------------------------------------------------------------- une version plus récente est là : un bouton au bout de la ligne d'état, à l'accueil comme pendant une session
  const N = M.maj.neuf, occupe = () => !!E.agent.essai && E.agent.essai.phase === 'cours' || ['prepare', 'envoie'].includes(E.envoi.phase);
  { const b = bouton('', () => (enCours() ? agir('armer', { oui: !E.neuf.armee }) : mettreAJour()), 'fort'), l = el('div', 'ligne'), dit = el('p', 'lu'); b.id = 'maj-neuf'; l.id = 'ligne-neuf'; dit.id = 'dit-neuf'; b.hidden = l.hidden = true; $('puces').append(b); $('lignes').append(l, dit); }
  function peindreNeuf() {                                      // pendant une session, un clic ne touche à rien : il demande la mise à jour pour la fin, un second l'annule
    const n = E.neuf, m = E.maj, b = $('maj-neuf'), l = $('ligne-neuf'), cours = m.phase === 'cours', vit = enCours(), refus = n.la && m.phase === 'refus', retour = n.retour && E.session.phase === 'aucune';
    b.hidden = !n.la || ['sans', 'zip'].includes(m.phase);
    b.textContent = cours ? N.cours : n.armee ? N.armee : N.mettre; b.classList.toggle('armee', n.armee); b.disabled = cours || (!vit && occupe());
    const dit = b.hidden || cours ? '' : n.armee ? N.prevue : N.la;
    b.title = dit && vit ? N.prevue : dit; if ($('dit-neuf').textContent !== dit) $('dit-neuf').textContent = dit;      // le second est pour qui écoute l'écran au lieu de le regarder
    l.hidden = !refus && !retour;
    l.replaceChildren(...(refus ? [el('div', 'attention', M.maj.refus[m.code] || M.maj.refus.inconnue), bouton(N.pourquoi, reglages)] : retour ? [el('div', '', N.retour(n.retour.session)), n.retour.session ? voirEnvoi() : ''] : []));
  }
  async function reprendre(m) {                                 // les outils ont changé : le lanceur s'en va, et ouvre le nouveau à la même adresse. Cette page l'attend : sa demande reste à la porte jusqu'à ce qu'il réponde ; l'abandonner en route userait le billet. Un autre programme répond ? Il ne connaît pas le mot
    coupe(N.relance, true);
    for (const fin = Date.now() + 45000; Date.now() < fin;) {
      await new Promise((ok) => setTimeout(ok, 500));
      const r = await fetch('/api/entrer', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ billet: m.suite.billet }), signal: AbortSignal.timeout(Math.max(1000, fin - Date.now())) }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
      if (r && r.mot === m.suite.mot) { sessionStorage.setItem('jeton', r.jeton); location.reload(); return; }
    }
    coupe(M.maj.outils(m), true);
  }

  // ---------------------------------------------------------------- VOIR : la carte, dans sa fenêtre à elle, sans lien avec celle-ci
  $('voir').onclick = () => window.open(E.carte, '_blank', 'noopener,width=' + Math.min(1500, screen.availWidth) + ',height=' + Math.min(950, screen.availHeight));

  // ---------------------------------------------------------------- l'état, au fil de l'eau
  function peindre() {
    if (M.langue !== L.langue(E.reglages.langue)) parler(E.reglages.langue);
    for (const cle of ['cosmos', 'agent', 'github']) if (change(cle, E[cle], cle !== 'agent' && E.maj.phase)) etat(cle);
    const arrive = !['pret', 'absent', 'refus', 'pause'].includes(E.cosmos.phase), pret = E.cosmos.phase === 'pret' || (!arrive && E.wiki.sujets.length > 0);      // sans l'édition, la carte montre les sujets du wiki, s'il y en a
    if (change('voir', pret, arrive)) { $('voir').disabled = !pret; $('voir').lastChild.textContent = arrive ? M.voirAttend : M.voir; }
    if (change('don', E.agent, E.limites, E.don)) peindreDon();
    if (E.agent.phase !== 'cherche' && change('reglages', E.agent, E.reglages, E.sites, E.maj, enCours(), autour().accord) && $('reglages').open && !$('reglages').contains(document.activeElement.closest('input[type=text], select'))) peindreReglages();
    if (change('machine', E.machine, E.agent, enCours()) && $('reglages').open) repeindrePuissance();
    if (change('preuves', E.preuves)) { $('resoudre').disabled = !E.preuves; $('preuves').hidden = E.preuves; $('preuves').textContent = M.preuves; }
    if (change('wiki', E.wiki) && travail === 'resoudre') choisir(travail, premier);
    if (change('theme', E.reglages.theme)) { if (E.reglages.theme === 'auto') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = E.reglages.theme; }
    if (change('depart', E.agent, E.limites, E.cosmos.phase, E.wiki, E.session.phase, E.maj.phase, E.machine, E.reglages.puissance, envoiSeul(), seraVu())) peindreDepart();
    peindreSession(); peindreReseau();
    if (change('neuf', E.neuf, E.maj, E.session.phase, occupe())) peindreNeuf();
    if (change('envoi', E.envoi, E.github, E.reglages.depot) && $('envoi').open) peindreEnvoi();
    if (change('communaute', E.communaute, E.actifs, E.session.phase) && $('communaute').open) peindreCommunaute();
    const ciel = E.cosmos.phase === 'pret' && E.cosmos.ciel ? E.cosmos.empreinte : null;
    if (ciel !== cielDe) { cielDe = ciel; if (ciel) demander('/api/ciel').then((r) => r.json()).then(montrerCiel).catch(() => {}); else montrerCiel([]); }
    document.body.dataset.phase = E.cosmos.phase;
  }
  $('chercher').setAttribute('aria-checked', 'true'); $('resoudre').tabIndex = -1;
  for (let vu = 0, rates = 0; ;) {
    const r = await demander('/api/etat?vu=' + vu).catch(() => null);
    if (r && r.status === 401) { coupe(M.expire); return; }
    if (!r || !r.ok) { if (++rates > 4) { coupe(M.coupe); return; } await new Promise((ok) => setTimeout(ok, 700)); continue; }
    rates = 0; E = await r.json(); vu = E.version; peindre();
    L.etat = E;                                                // pour les essais, en lecture
    if (E.maj.phase === 'faite' && E.maj.outils) { if (E.maj.suite) reprendre(E.maj); else coupe(M.maj.outils(E.maj), true); return; }      // ce lanceur-ci est l'ancien : il s'arrête
  }
})(window.Lanceur);

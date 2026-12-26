// navigateur.js — l'écran du lanceur dans un vrai navigateur sans fenêtre : captures à regarder, erreurs de la page, gestes d'une personne.
//
//   node cosmos/lanceur/essais/navigateur.js --edition=DOSSIER --travail=DOSSIER [scène…]
//
// Chaque scène lance un vrai lanceur, avec de faux « claude », « codex » et « gh » (faux.py) : ni compte, ni réseau, ni jeton. --travail : où écrire
// (données, profils du navigateur, réutilisés d'une fois à l'autre, captures). CHROME=chemin : le navigateur. Une scène est en erreur si la page signale une erreur, si une règle de sécurité
// de la page a été enfreinte, si le texte déborde, ou si un geste n'a pas l'effet attendu. Code de sortie 1 dans ce cas.
// L'ordinateur est faux lui aussi, toujours le même : 16 cœurs, 32 Go dont 24 libres (machine: [cœurs, Go, Go libres], ou null s'il ne se mesure pas). puissance : le réglage de départ ; un seul agent, sauf si la scène en veut plus.
'use strict';
const fs = require('fs'), path = require('path'), crypto = require('crypto'), { spawn, spawnSync } = require('child_process');
const option = (n) => (process.argv.find((a) => a.startsWith('--' + n + '=')) || '').slice(n.length + 3);
const EDITION = option('edition'), EMPREINTE = EDITION && fs.existsSync(path.join(EDITION, 'racine.txt')) ? crypto.createHash('sha256').update(fs.readFileSync(path.join(EDITION, 'racine.txt'))).digest('hex').slice(0, 32) : '', TRAVAIL = path.resolve(option('travail') || '.'), LANCEUR = path.join(__dirname, '..', 'lanceur.py'), FAUX = path.join(__dirname, 'faux.py');
const PYTHON = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const CHROME = process.env.CHROME || ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/snap/bin/chromium'].find((f) => fs.existsSync(f));
const pause = (ms) => new Promise((ok) => setTimeout(ok, ms));
const DEMAIN = Math.floor(new Date('2026-12-29T12:00:00+01:00') / 1000);
const claude = (plus) => Object.assign({ version: '2.0.0', offre: 'pro', limites: [['session', 12, new Date(DEMAIN * 1000).toISOString()], ['weekly_all', 41, new Date(DEMAIN * 1000).toISOString()]] }, plus);
const RELIE = { gh: { compte: 'une-personne' } };

// Un faux wiki de trois cents sujets, posé dans la réponse du lanceur par un essai (le dépôt n'en a encore aucun).
const SUJETS = `fetch = ((vrai) => async (a, o) => { const r = await vrai(a, o); if (!String(a).startsWith('/api/etat')) return r; const e = await r.json();
  e.wiki = { sujets: Array.from({ length: 300 }, (_, i) => ({ id: 'prob-' + i, etat: 'admise', titre: ['Prévoir l\\'usure d\\'un barrage avec les modèles de la peau', 'Lire les pannes d\\'un réseau comme une épidémie', '<img src=x onerror=alert(1)>'][i % 3] + ' (' + i + ')' })) };
  return new Response(JSON.stringify(e), { status: 200 }); })(fetch);`;

// Un envoi prêt, posé de la même façon : le vrai chemin (git, colis, ticket) a ses essais dans test_lanceur_envoi.py.
const ENVOI = `fetch = ((vrai) => async (a, o) => { const r = await vrai(a, o); if (!String(a).startsWith('/api/etat')) return r; const e = await r.json();
  e.reglages.depot = 'une-personne/wiki'; e.envoi = { phase: 'pret', colis: [{ nom: 'colis-0123', titre: 'Wiki : problématique, contrôle, prob-0123456789', textes: ['# Une question\\n\\n<img src=x onerror=alert(1)> le texte entier, tel qu\\'il partira.', 'la suite'], fichiers: [['controle-0123456789.md', 812], ['prob-0123456789.md', 2310]], adresse: null },
    { nom: 'colis-4567', titre: 'Wiki : contrôle, prob-1123456789', textes: ['un autre'], fichiers: [['controle-1.md', 5]], adresse: 'https://github.com/une-personne/x/issues/7' }], restent: [{ id: 'prob-2123456789', pourquoi: 'aucun contrôle' }] };
  return new Response(JSON.stringify(e), { status: 200 }); })(fetch);`;
// Un faux outil de contrôle en ligne qui dit sept sites fermés par un agent. L'un était déjà fermé avant lui, pour une heure ; l'outil a vu les autres refuser lui-même.
const FERMES = `class Faute(Exception): pass
class Refus(Exception): pass
L = {'une-revue-au-nom-tres-long-et-sans-aucune-coupure.exemple.org': 'dit 403', 'arxiv.org': '<img src=x onerror=alert(1)>', **{'revue-%d.exemple.org' % i: 'page anti-robot' for i in range(5)}}
def declarees(): return [{'site': s, 'raison': r, 'quand': '2026-12-24T05:08:02+0100', 'agent': None, 'controle': None, 'fin': 1798204500 if s != 'arxiv.org' else None, 'a_verifier': s != 'arxiv.org'} for s, r in L.items()]
def rouvrir(site):
    if site != 'arxiv.org': raise Faute("cet outil a vu ce refus lui-même")
    return {'raison': L.pop(site), 'remplace': {'fin': __import__('time').time() + 3600}}
`;
// GitHub refuse la première fois que l'envoi se prépare ; ensuite, un colis est prêt. Le vrai chemin a ses essais dans test_lanceur_envoi_auto.py.
const REFUS = `suite_envoi, ne_avant = [lanceur.envoi.Envoi('GitHub ne répond pas (git fetch : The requested URL returned error: 403)')], lanceur.Lanceur.__init__
def preparer(d, nom=None):
    if suite_envoi: raise suite_envoi.pop()
    return [{'nom': 'colis-0123456789', 'titre': 'Wiki : contrôle, prob-0123456789', 'textes': ['un contrôle'], 'fichiers': [['controle-0123456789.md', 812]]}], []
def ne(self, *a, **k):
    ne_avant(self, *a, **k)
    self.reglages['depot'] = 'une-personne/wiki'
lanceur.envoi.preparer, lanceur.Lanceur.__init__ = preparer, ne
`;
// Une copie qui vient de GitHub, sans GitHub : le vrai chemin (git, dépôt nu sur le disque) a ses essais dans test_lanceur_maj.py.
const MAJ = `import time
R, suite = lanceur.edition.Refus, []
lanceur.maj.regarder = lambda d, v: {'phase': 'prete', 'vers': 'une-personne/cosmos', 'du': 1798000000}
suite += [R('reseau', 'mise à jour impossible (git fetch : fatal: unable to access)'), R('autre', faire='git remote add upstream https://github.com/une-personne/cosmos'), R('refuse', phrases=['wiki/une-page-au-nom-tres-long-' + 60 * 'x' + '.md : changé ici et là-bas ; mettre ta version de côté, puis relancer']), {'fichiers': 2, 'outils': False}, {'fichiers': 5, 'outils': True}]
def recevoir(d, v, verrou):
    time.sleep(0.8)
    x = suite.pop(0)
    if isinstance(x, Exception): raise x
    return x
lanceur.maj.recevoir = recevoir
`, ZIP = `lanceur.maj.regarder = lambda d, v: {'phase': 'zip'}`;
// La page Communauté, avec un dépôt nommé et ce que le vrai wiki n'a pas encore : des voix, une visite d'avant. Les tickets passent par le faux « gh » (faux.py) ; le reste a ses essais dans test_lanceur_communaute.py.
const COMMUNAUTE = `naitre, compter = lanceur.Lanceur.__init__, lanceur.communaute.panneaux
def ne(self, *a, **k):
    naitre(self, *a, **k)
    self.source, self.memoire.avant = 'une-personne/cosmos', {'lignes': 0, 'visite': 1798000000}
def panneaux(*a):
    v = lambda n, attend, titre=None: {'id': 'prob-000000000%d' % n, 'titre': titre, 'cases': [n > k for k in range(4)], 'attend': attend}
    return dict(compter(*a), chemin=[67, 12, 3, 1], utile={'quoi': 'second_controle', 'combien': 12, 'metier': 'controle', 'travail': 'chercher'}, visite={'acceptes': 2, 'controlees': 1, 'refaits': 0, 'reponses': 1},
                voix=[v(3, 'dementi', '<img src=x onerror=alert(1)> Prévoir l\\'usure d\\'un barrage avec les modèles de la peau'), v(2, 'relecture'), v(2, 'confiance'), v(1, 'controle'), v(1, 'avis')], autres=2)
lanceur.Lanceur.__init__, lanceur.communaute.panneaux = ne, panneaux
`, TICKET = (number, id, title = 'Wiki : contrôle, prob-0123456789') => ({ number, age: 60, locked: true, title, user: { id, login: 'un-inconnu', type: 'User' } }), TICKETS = [TICKET(1, 7), TICKET(2, 7), TICKET(3, 8), TICKET(4, 9, '<img src=x onerror=alert(1)>')];
// Un tableau de la communauté, écrit dans le petit dépôt de la scène comme la machine du dépôt l'écrirait : douze comptes, dont la personne (le numéro 7) et celui qui tient le dépôt. Ses règles ont leurs essais ailleurs (test_tableau.py, test_lanceur_tableau.py).
const TABLEAU = COMMUNAUTE + `import datetime, os, time
def ecrire():
    T = lanceur.session.wiki(lanceur.DEPOT, ('wiki', 'outils', 'tableau.py'))
    ici = datetime.datetime.fromtimestamp(time.time(), datetime.timezone.utc)
    jour, heure = (lambda n: (ici - datetime.timedelta(days=n)).date().isoformat()), (lambda h: (ici - datetime.timedelta(hours=h)).strftime('%Y-%m-%d %H:%M').split())
    q, noms = ['prob-000000000%d' % n for n in range(1, 4)], {1: 'une-etoile', 3: 'un-nom-de-compte-de-trente-neuf-signes-', 12: 'le-depot'}
    comptes = [{'cle': T.cle(n), 'nom': noms.get(n), 'tout': [9 - n // 2, n % 3, n % 4, 1234 if n == 1 else 60 - n], 'mois': [4 - n // 3, n % 2, 0, 30 - n], 'rang': [None, None] if n == 12 else [n, 12 - n], 'premier': jour(20), 'dernier': jour(0) if n in (1, 7) else jour(n), 'hors_rang': n == 12} for n in range(1, 13)]
    t = {'format': 'cosmos-tableau', 'version': 1, 'jusqu_au': jour(0), 'depots': 321, 'collaborent': {'tout': 52, 'mois': 14, 'semaine': 3}, 'chemin': {'pistes': 67, 'a_verifier': 12, 'sujets': 3, 'reponses': 1, 'deja_faits': 32}, 'une_voix': {'nombre': 2, 'questions': q[:2]},
         'jours': [[jour(n), m, 1] for n, m in ((12, 2), (9, 5), (8, 1), (5, 9), (3, 4), (1, 7), (0, 3))], 'autres': 40, 'comptes': comptes, 'pas': [[*heure(0), 'contrôle', q[0], T.cle(1)], [jour(0), None, 'question', q[1], T.cle(7)]],
         'relais': {q[1]: [['plan', None, jour(9)], *[[m, T.cle(n), jour(4)] for n, m in ((2, 'question'), (3, 'contrôle'), (4, 'contrôle'), (5, 'relecture'), (6, 'démenti cherché'))]], q[0]: [['question', T.cle(7), jour(2)], ['contrôle', T.cle(7), jour(1)], ['contrôle', T.cle(1), jour(0)], ['relecture', T.cle(3), jour(0)]]}}
    os.makedirs(os.path.join(lanceur.DEPOT, 'atelier'), exist_ok=True)
    octets = T.ecrire(t).encode('utf-8')
    assert T.lire(octets), 'un tableau que l\\'outil refuse'
    with open(os.path.join(lanceur.DEPOT, 'atelier', 'tableau.json'), 'wb') as f: f.write(octets)
ecrire()
sans_moi = lanceur.communaute.panneaux
lanceur.communaute.panneaux = lambda *a: dict(sans_moi(*a), numero=7)
`, CLIC = (dit, ou = '#communaute') => `(() => { const b = [...document.querySelectorAll('${ou} button')].find((x) => x.textContent.startsWith(${JSON.stringify(dit)})); b.focus(); b.click(); })()`, RANGS = `[...document.querySelectorAll('.tableau tbody:first-of-type tr')].map((x) => x.querySelector('.rang').textContent).join(' ')`;
const OUVRIR = `document.querySelector('#ouvrir-communaute').click()`, TIENT = `(() => { const d = document.querySelector('#communaute'), b = document.querySelector('#bandeau').getBoundingClientRect(), t = document.querySelector('#titre').getBoundingClientRect(); return (d.scrollWidth <= d.clientWidth) + ' ' + [...document.querySelectorAll('#portes button')].every((x) => { const r = x.getBoundingClientRect(); return r.left >= b.left && r.right <= b.right && r.top > t.bottom && r.bottom <= b.bottom; }); })()`;
const PARTIR = `document.querySelector('#lancer').click(); (() => { const c = document.querySelector('#avertir input'); if (c) c.click(); [...document.querySelectorAll('#avertir button')].pop().click(); })()`;

const SCENES = {
  accueil: { roles: { claude: claude(), ...RELIE } },
  accueil_clair: { roles: { claude: claude(), ...RELIE }, clair: true },
  telephone: { roles: { claude: claude(), ...RELIE }, largeur: 360, hauteur: 1500 },
  sans_rien: { roles: {}, gestes: async (p) => {                                            // le seul bouton vif mène à ce qui manque
    await p.capture('sans_rien');
    p.attendre(await p.dire(`document.querySelector('#lancer').textContent + ' ' + document.querySelector('#lancer').disabled + ' ' + document.querySelectorAll('#ligne-agent button').length`), 'BRANCHER UN AGENT false 0');
    await p.dire(`document.querySelector('#lancer').click()`); await pause(100); await p.capture('sans_rien_brancher');
    p.attendre(await p.dire(`document.querySelector('#reglages').open + ' ' + document.querySelector('#reglages details').open`), 'true true');
  } },
  sans_edition: { roles: { codex: { cinq_heures: [7, DEMAIN], semaine: [63, DEMAIN] } }, sansEdition: true, python: ZIP, gestes: async (p) => {
    await p.capture('sans_edition');
    p.attendre(await p.dire(`document.querySelector('#voir').disabled + ' ' + document.querySelector('#voir').textContent + ' ' + document.querySelector('#ligne-cosmos').innerText.replace(/\\s+/g, ' ').trim()`), 'true VOIR LE COSMOS Pas encore en ligne. Il arrivera avec une mise à jour du lanceur.');
    await p.dire(`document.querySelector('#ouvrir-reglages').click()`); await pause(100); await p.capture('zip');
    p.attendre(await p.dire(`/Copie prise en ZIP : tes trouvailles ne pourraient pas partir/.test(document.querySelector('#reglages').innerText) + ' ' + !!document.querySelector('#maj')`), 'true false');
    p.attendre(await p.dire(`document.querySelector('#ligne-github').checkVisibility() + ' ' + document.querySelectorAll('#ligne-github button').length + ' ' + document.querySelector('#phrase').textContent + ' ' + document.querySelector('#lancer').disabled`), 'true 0 Il faut une copie prise avec git. true');
  } },
  communaute: { roles: { claude: claude(), gh: { compte: 'une-personne', tickets: TICKETS } }, python: COMMUNAUTE, gestes: async (p) => {
    await p.dire(OUVRIR); await p.jusqua(`Lanceur.etat.communaute.phase === 'pret' && Lanceur.etat.actifs.nombre`, 15000); await pause(200); await p.capture('communaute');
    p.attendre(await p.dire(`[...document.querySelectorAll('#communaute .panneau')].map((x) => x.textContent).slice(0, 2).join(' | ')`), 'actifs dans l\'heure2 | le plus utile maintenant12 questions attendent un second contrôleJ\'Y VAIS67 pistes ▸ 12 à vérifier ▸ 3 sujets ▸ 1 réponse qui tient');
    p.attendre(await p.dire(`document.querySelectorAll('#communaute .panneau').length + ' ' + document.querySelectorAll('#communaute img').length + ' ' + document.querySelectorAll('#communaute .voix li').length + ' ' + ` + TIENT), '4 0 5 true true');
    await p.dire(`[...document.querySelectorAll('#communaute button')].find((x) => x.textContent === 'J\\'Y VAIS').click()`); await pause(300); await p.capture('communaute_j_y_vais');
    p.attendre(await p.dire(`document.querySelector('#communaute').open + ' ' + document.querySelector('#phrase').textContent + ' ' + document.activeElement.id + ' ' + Lanceur.etat.session.phase + ' ' + document.querySelector('#lancer').disabled`), 'false Chercher · vérification d\'une question · 5 % de ta semaine · 1 agent chercher aucune false');      // rien n'est parti : LANCER attend
    await p.dire(`document.querySelector('#chercher').click()`); p.attendre(await p.dire(`document.querySelector('#phrase').textContent`), 'Chercher · 5 % de ta semaine · 1 agent');
  } },
  communaute_telephone: { roles: { claude: claude(), gh: { compte: 'une-personne', tickets: TICKETS } }, python: COMMUNAUTE, clair: true, largeur: 360, hauteur: 900, sansEdition: true, gestes: async (p) => {
    await p.capture('communaute_portes'); await p.dire(OUVRIR); await p.jusqua(`Lanceur.etat.communaute.phase === 'pret' && Lanceur.etat.actifs.nombre`, 15000); await pause(200); await p.capture('communaute_telephone');
    p.attendre(await p.dire(TIENT), 'true true');
  } },
  tableau: { roles: { claude: claude(), gh: { compte: 'une-personne', tickets: TICKETS } }, python: TABLEAU, hauteur: 1500, gestes: async (p) => {      // ce que chacun a fait avancer, et la case où l'on demande à y mettre son nom
    const jour = (n) => new Date(Date.now() - n * 864e5).toISOString().slice(5, 10).split('-').reverse().join('/');
    await p.dire(OUVRIR); await p.jusqua(`Lanceur.etat.communaute.phase === 'pret' && Lanceur.etat.actifs.nombre && document.querySelector('.tableau')`, 15000); await pause(200); await p.capture('tableau');
    p.attendre(await p.dire(`[...document.querySelectorAll('#communaute h3')].map((x) => x.textContent).join(', ') + ' | ' + document.querySelectorAll('#communaute img').length + ' ' + ` + TIENT), 'actifs dans l\'heure, le plus utile maintenant, le tableau, le relais, les voix qui manquent, depuis ta dernière visite | 0 true true');
    p.attendre(await p.dire(RANGS), '1 2 3 4 5 6 7 8 9 10');
    p.attendre(await p.dire(`[...document.querySelectorAll('.tableau th')].filter((x) => { const g = document.createElement('canvas').getContext('2d'), s = getComputedStyle(x); g.font = s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily; return x.textContent.split(' ').some((m) => g.measureText(m).width > x.getBoundingClientRect().width); }).length`), 0);      // aucun mot d'en-tête n'est coupé
    p.attendre(await p.dire(`document.querySelector('.tableau .toi').textContent + ' | ' + document.querySelector('.tableau tbody:last-child').textContent`), '5toi21023' + jour(0) + ' | le-depot · tient le dépôt00018' + jour(12));
    await p.dire(CLIC('réponses')); p.attendre(await p.dire(`${RANGS} + ' ' + document.activeElement.textContent + ' ' + document.activeElement.parentElement.getAttribute('aria-sort')`), '10 11 7 8 9 4 5 6 1 2 réponses qui tiennent descending');      // l'ordre change, jamais les rangs ; le clavier reste sur l'en-tête
    await p.dire(CLIC('voir les 11')); await p.dire(CLIC('tout')); p.attendre(await p.dire(RANGS), '1 2 3 4 5 6 7 8 9 10 11'); await p.capture('tableau_tout');
    await p.dire(CLIC('y aller')); p.attendre(await p.dire(`document.activeElement.textContent + ' ' + document.querySelector('#communaute').open`), 'J\'Y VAIS true');
    await p.dire(CLIC('mon nom au tableau')); await pause(100); await p.capture('tableau_case');
    const lu = `document.activeElement.id + ' ' + document.querySelector('#nom-au-tableau').checked + ' ' + Lanceur.etat.reglages.nom_au_tableau + ' ' + document.querySelector('#nom-dit').textContent`, clic = `document.querySelector('#nom-au-tableau').click()`;
    p.attendre(await p.dire(lu), 'nom-au-tableau false null Ton nom GitHub sera écrit dans le tableau, que tout le monde peut lire. Les tickets que tu déposes sont déjà publics.');
    await p.dire(clic); await p.jusqua(`Lanceur.etat.reglages.nom_au_tableau === 'oui'`, 5000); await pause(100); p.attendre(await p.dire(lu), 'nom-au-tableau true oui Ton nom sera écrit à ton prochain dépôt accepté.');
    await p.dire(clic); await p.jusqua(`Lanceur.etat.reglages.nom_au_tableau === 'non'`, 5000); await pause(100); p.attendre(await p.dire(lu), 'nom-au-tableau false non Ton nom partira à ton prochain dépôt accepté.'); await p.capture('tableau_case_apres');
    await p.dire(`document.querySelector('#reglages').close()`); await p.dire(OUVRIR); await pause(300); p.attendre(await p.dire(`/mon nom au tableau/.test(document.querySelector('#communaute').textContent)`), false);
  } },
  tableau_telephone: { roles: { claude: claude(), gh: { compte: 'une-personne', tickets: TICKETS } }, python: TABLEAU, clair: true, largeur: 360, hauteur: 1700, sansEdition: true, gestes: async (p) => {
    await p.dire(OUVRIR); await p.jusqua(`Lanceur.etat.communaute.phase === 'pret' && document.querySelector('.tableau')`, 15000); await pause(200); await p.capture('tableau_telephone');
    p.attendre(await p.dire(TIENT), 'true true');
    p.attendre(await p.dire(`(() => { const d = document.querySelector('#communaute').getBoundingClientRect(); return [...document.querySelectorAll('#communaute td, #communaute th, #communaute li, #communaute button')].filter((x) => { const r = x.getBoundingClientRect(); return r.width && (r.left < d.left || r.right > d.right); }).length; })()`), 0);
    await p.dire(CLIC('contrôles')); await p.dire(`document.querySelector('.tableau').scrollIntoView()`); await pause(100); await p.capture('tableau_telephone_tri');
  } },
  communaute_vide: { roles: {}, sansEdition: true, gestes: async (p) => {                      // le soir de l'ouverture, sans GitHub : ce qui sert le plus, et rien d'autre ; avec un outil du wiki d'avant, le chemin seul
    await p.dire(OUVRIR); await p.jusqua(`Lanceur.etat.communaute.phase === 'pret'`, 15000); await pause(200);
    p.attendre(await p.dire(`document.querySelectorAll('#communaute .panneau').length + ' ' + / 0 à vérifier ▸ 0 sujet ▸ 0 réponse qui tient/.test(document.querySelector('#communaute').textContent)`), '1 true');
    await p.dire(`document.querySelectorAll('#communaute details').forEach((x) => { x.open = true; })`); await p.capture('communaute_vide');
  } },
  maj: { roles: { claude: claude(), ...RELIE }, sansEdition: true, python: MAJ, hauteur: 640, gestes: async (p) => {
    const dit = `document.querySelector('#maj-dit').textContent`, clic = `document.querySelector('#maj').click()`, faite = (x) => p.jusqua(`Lanceur.etat.maj.code === '${x}' || Lanceur.etat.maj.phase === '${x}'`, 5000).then(() => pause(150));
    const teinte = `getComputedStyle(document.querySelector('#maj')).color`, eteint = await p.dire(`getComputedStyle(document.querySelector('#don-plus')).color`);
    await p.capture('maj_avant');
    await p.dire(`document.querySelector('#ligne-cosmos button').click()`); await faite('cours'); await p.capture('maj_cours');      // un clic : les réglages s'ouvrent, et la mise à jour est déjà partie
    p.attendre(await p.dire(`document.querySelector('#reglages').open + ' ' + ${dit} + ' ' + [...document.querySelectorAll('#reglages button')].pop().disabled`), 'true Je mets à jour… true');
    p.attendre(await p.dire(teinte), eteint);                  // le bouton s'éteint : on voit qu'un second clic ne sert à rien
    await p.dire(clic); await faite('reseau'); await p.capture('maj_reseau');      // un second clic pendant ce temps ne compte pas
    p.attendre(await p.dire(dit + ` + ' ' + (document.activeElement.id) + ' ' + [...document.querySelectorAll('#reglages button')].pop().disabled`), 'Je n\'arrive pas à joindre GitHub. Vérifie ta connexion, puis réessaie. maj false');
    p.attendre(await p.dire(`${teinte} === '${eteint}'`), false);
    await p.dire(clic); await faite('autre'); await p.capture('maj_autre');
    p.attendre(await p.dire(`document.querySelector('#maj-dit + code').textContent`), 'git remote add upstream https://github.com/une-personne/cosmos');
    await p.dire(clic); await faite('refuse'); await p.capture('maj_refuse');
    p.attendre(await p.dire(`(() => { const d = document.querySelector('#reglages'); return d.scrollWidth > d.clientWidth; })()`), false);
    await p.dire(clic); await faite('faite');
    p.attendre(await p.dire(dit), 'À jour. Pas de sujet nouveau.'); await p.capture('maj_faite');
    await p.dire(clic); await p.jusqua(`!document.querySelector('#coupe').hidden`, 5000);
    const fin = `document.querySelector('#coupe').textContent + ' ' + document.querySelectorAll('dialog[open]').length + ' ' + document.querySelectorAll('main button:not(:disabled)').length`, voulu = 'Mis à jour. Les outils ont changé : le lanceur s\'est fermé. Ferme cette fenêtre, puis rouvre-le. 0 0';
    const vue = `(() => { const c = document.querySelector('#coupe'), r = c.getBoundingClientRect(); return document.documentElement.scrollHeight > innerHeight && [0.1, 0.5, 0.9].every((x) => [0.1, 0.5, 0.9].every((y) => document.elementFromPoint(r.left + r.width * x, r.top + r.height * y) === c)); })()`;
    p.attendre(await p.dire(vue), true);                       // vue, pas seulement écrite : sur une page plus haute que la fenêtre, le départ passait devant
    p.attendre(await p.dire(fin), voulu); await p.capture('maj_outils'); await pause(6000); p.attendre(await p.dire(fin), voulu);      // le lanceur est parti ; la page le dit toujours
  } },
  cle: { roles: { claude: claude({ methode: 'api_key' }), ...RELIE }, clair: true, gestes: async (p) => {
    await p.capture('cle');
    p.attendre(await p.dire(`document.querySelector('#puce-agent').textContent.split(' : ')[0]`), 'Claude Code · à l\'usage');
    await p.dire(`document.querySelector('#puce-agent').click()`); await pause(100); await p.capture('cle_reglages');
    p.attendre(await p.dire(`document.querySelector('#reglages label').innerText.replace(/\\s+/g, ' ').trim() + ' ' + document.querySelectorAll('#reglages input[name=payer]')[1].checked`), 'Claude Code à l\'usage true');
  } },
  plein: { roles: { claude: claude({ limites: [['weekly_all', 100, new Date(DEMAIN * 1000).toISOString()]] }), gh: {} } },
  casse: { roles: { claude: { casse: true }, gh: {} }, gestes: async (p) => {
    await p.capture('casse'); await p.dire(`document.querySelector('#lancer').click()`); await pause(100);
    p.attendre(await p.dire(`[...document.querySelectorAll('#reglages label')].slice(0, 2).map((x) => x.innerText.replace(/\\s+/g, ' ').trim()).join()`), 'Claude Code ne démarre pas,Codex pas trouvé');
  } },
  agents: { roles: { claude: claude(), codex: { cinq_heures: [7, DEMAIN], semaine: [63, DEMAIN] }, ...RELIE }, modele: 'bon', autre: true, gestes: async (p) => {
    await p.dire(`document.querySelector('#puce-agent').click()`); await pause(200);
    p.attendre(await p.dire(`document.querySelectorAll('#reglages input[name=agent]').length + ' ' + document.querySelectorAll('#reglages option').length`), '4 2');
    await p.capture('agents');
    await p.dire(`document.querySelector('#reglages summary').click()`); await pause(100); await p.capture('agents_aide');
    await p.dire(`document.querySelectorAll('#reglages input[name=agent]')[2].click()`);
    await p.jusqua(`Lanceur.etat.agent.cle === 'local'`, 8000); await pause(300);
    await p.dire(`document.querySelector('#reglages').close()`); await pause(200);
    p.attendre(await p.dire(`document.querySelector('#lancer').textContent + ' ' + document.querySelector('#don').hidden`), 'ESSAYER LE MODÈLE true'); await p.capture('local_avant');
    await p.dire(`document.querySelector('#lancer').click()`); await p.jusqua(`Lanceur.etat.agent.essai.fait > 5`, 8000);
    p.attendre(await p.dire(`document.querySelector('#lancer').textContent + ' ' + /^Question \\d+ sur 24$/.test(document.querySelector('#phrase').textContent)`), 'ARRÊTER true'); await p.capture('local_examen');
    await p.jusqua(`Lanceur.etat.agent.essai.sait`, 15000); await pause(200);
    await p.dire(`document.querySelector('#resoudre').click()`);
    p.attendre(await p.dire(`document.querySelector('#lancer').textContent + ' ' + document.querySelector('#phrase').textContent`), 'CHANGER D\'AGENT Résoudre est trop difficile pour un modèle local.');
    await p.dire(`document.querySelector('#chercher').click()`);
    p.attendre(await p.dire(`document.querySelector('#don-valeur').textContent + ' ' + document.querySelector('#phrase').textContent`), '30 minutes au plus Chercher · 30 minutes · 1 agent');
    await p.capture('local');
    await p.dire(`document.querySelector('#lancer').click()`); await pause(200); await p.capture('avertir_local');
  } },
  local_faible: { roles: {}, modele: 'oui', gestes: async (p) => {                            // un modèle qui dit oui à tout : l'examen l'arrête, et l'écran dit quoi faire
    await p.dire(`document.querySelector('#lancer').click()`); await p.jusqua(`Lanceur.etat.agent.essai.phase === 'fini'`, 15000); await pause(200); await p.capture('local_faible');
    p.attendre(await p.dire(`document.querySelector('#lancer').textContent + ' ' + /se trompe trop : 1 réponse juste sur 3/.test(document.querySelector('#phrase').textContent)`), 'CHANGER D\'AGENT true');
    await p.dire(`document.querySelector('#lancer').click()`); p.attendre(await p.dire(`document.querySelector('#reglages').open`), true);
  } },
  gestes: { roles: { claude: claude({ seance: { tours: 500, pause: 0.1 } }), ...RELIE }, gestes: async (p) => {
    p.attendre(await p.dire(`document.querySelector('#phrase').textContent`), 'Chercher · 5 % de ta semaine · 1 agent');
    await p.dire(`(() => { const c = document.querySelector('#curseur'); c.value = 60; c.dispatchEvent(new Event('input')); })()`);
    p.attendre(await p.dire(`document.querySelector('#don-valeur').textContent`), '19 % de ta semaine');
    await p.dire(`(() => { const c = document.querySelector('#curseur'); c.value = 3; c.dispatchEvent(new Event('input')); })()`);
    p.attendre(await p.dire(`document.querySelector('#don-valeur').textContent`), '1 % de ta semaine');
    await p.dire(`document.querySelector('#don-legende').click(); document.querySelector('#puce-cosmos').click()`); await pause(100); await p.capture('details');
    await p.dire(`document.querySelector('#don-legende').click(); document.querySelector('#puce-cosmos').click()`);
    await p.dire(`document.querySelector('#resoudre').click()`);
    p.attendre(await p.dire(`document.querySelector('#lancer').disabled + document.querySelector('#phrase').textContent + document.querySelector('#sujets').hidden`), 'trueAucun sujet vérifié pour l\'instant.true');
    await p.dire(`document.querySelector('#chercher').click(); document.querySelector('#lancer').click()`);
    p.attendre(await p.dire(`document.querySelector('#avertir').open`), true);
    p.attendre(await p.dire(`document.querySelectorAll('#avertir > ul li').length + ' ' + /De tes brouillons, seulement la question que je lui confie/.test(document.querySelector('#avertir > ul').innerText)`), '4 true');
    await p.capture('avertir');
    await p.dire(`[...document.querySelectorAll('#avertir button')].pop().click()`); await pause(400);
    p.attendre(await p.dire(`document.querySelector('#avertir').open + ' ' + Lanceur.etat.reglages.averti`), 'false claude');
    await p.dire(`document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'finie'`, 15000); await pause(200); await p.dire(`document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'aucune'`, 5000);
    await p.dire(`document.querySelector('#ouvrir-reglages').click()`); await pause(200);
    await p.capture('reglages');
    await p.dire(`(() => { const d = document.querySelector('#depot'); d.value = '../../ailleurs'; d.dispatchEvent(new Event('change')); })()`); await pause(400);
    p.attendre(await p.dire(`document.querySelector('#reglages .attention').textContent + Lanceur.etat.reglages.depot`), 'Écris-le comme ceci : compte/nomnull');
    await p.dire(`document.querySelectorAll('#reglages input[name=theme]')[1].click()`); await pause(400);
    p.attendre(await p.dire(`document.documentElement.dataset.theme`), 'clair');
  } },
  seance: { roles: { claude: claude({ seance: { tours: 60, pause: 0.1, monte: 0.025, depose: true } }), ...RELIE }, gestes: async (p) => {
    await p.dire(PARTIR); await p.jusqua(`Lanceur.etat.session.phase === 'travaille' && Lanceur.etat.session.points >= 1`, 20000); await pause(200); await p.capture('pendant');
    p.attendre(await p.dire(`document.querySelector('#phrase-envoi').textContent + Lanceur.etat.reseau.accord`), 'null');      // sans dépôt où publier, la phrase n'était pas là : LANCER n'a rien accepté à la place de la personne
    p.attendre(await p.dire(`['don', 'travail', 'depart'].every((x) => !document.getElementById(x).checkVisibility()) + ' ' + /^(moins de 1|\\d) % sur 5$/.test(document.querySelector('#s-reste').textContent)`), 'true true');
    await p.jusqua(`Lanceur.etat.session.deposes.length === 1`, 30000); await pause(300); await p.capture('pendant_depot');
    await p.dire(`document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'finie'`, 15000); await pause(400); await p.capture('apres');
    p.attendre(await p.dire(`document.querySelector('#s-fait').textContent + ' ' + document.querySelectorAll('#s-deposes li').length + ' ' + [...document.querySelectorAll('#s-boutons button')].map((x) => x.textContent)`), 'Arrêté à ta demande. 1 revenir,ENVOYER AU WIKI');
    await p.dire(`document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'aucune'`, 5000); await pause(200);
    p.attendre(await p.dire(`document.querySelector('#session').checkVisibility() + ' ' + document.querySelector('#depart').checkVisibility()`), 'false true');
    await p.dire(`(() => { const vrai = fetch, dit = { phase: 'travaille', metier: 'controle', titre: 'une question', numero: 2, genre: 'minutes', valeur: 30, debut: Date.now() / 1000, fait: 'prend', sur: '' };      // un outil coupé net a laissé son verrou
      window.fetch = async (u, ...o) => { const r = await vrai(u, ...o); if (!String(u).startsWith('/api/etat')) return r; const e = await r.json(); Object.assign(e.session, dit); return new Response(JSON.stringify(e)); }; })()`);
    for (const valeur of ['clair', 'sombre']) { await p.dire(`fetch('/api/agir', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Cosmos-Jeton': sessionStorage.getItem('jeton') }, body: JSON.stringify({ action: 'regler', cle: 'theme', valeur: '${valeur}' }) }).then((r) => r.status)`); await pause(500); }
    p.attendre(await p.dire(`document.querySelector('#s-fait').textContent`), 'prend sa tâche'); await pause(7500);
    p.attendre(await p.dire(`document.querySelector('#s-fait').textContent`), 'attend qu\'une autre réservation se termine, une minute au plus'); await p.capture('patiente');
  } },
  sites: { roles: { claude: claude({ seance: { tours: 1 } }), ...RELIE }, nouveaute: FERMES, gestes: async (p) => {
    const vu = `document.querySelectorAll('#reglages .site').length + ' ' + [...document.querySelectorAll('#reglages .attention')].map((x) => x.textContent).join('')`;
    await p.dire(PARTIR); await p.jusqua(`Lanceur.etat.session.phase === 'finie'`, 20000); await p.jusqua(`Lanceur.etat.sites.liste.length === 7`, 5000); await pause(300); await p.capture('sites_fin');
    p.attendre(await p.dire(`[...document.querySelectorAll('#s-boutons button')].map((x) => x.textContent).join()`), 'revenir,7 sites fermés à tes agents');
    await p.dire(`document.querySelectorAll('#s-boutons button')[1].click()`); await pause(300); await p.capture('sites');
    p.attendre(await p.dire(`document.querySelector('#reglages').open + ' ' + ` + vu), 'true 7 ');
    p.attendre(await p.dire(`(() => { const r = document.querySelector('#reglages .site').getBoundingClientRect(); return r.top > 0 && r.bottom < document.querySelector('#reglages > .boutons').getBoundingClientRect().top; })()`), true);      // le bouton des sites mène aux sites
    p.attendre(await p.dire(`(() => { const d = document.querySelector('#reglages'); return d.scrollWidth > d.clientWidth; })()`), false);
    p.attendre(await p.dire(`[...document.querySelectorAll('#reglages .site small')].map((x) => /, se rouvre seul .+ à \\d+ h/.test(x.textContent)).join()`), 'true,false,true,true,true,true,true');
    await p.dire(`document.querySelectorAll('#reglages .site button')[0].click()`); await p.jusqua(`Lanceur.etat.sites.faute`, 5000); await pause(200);
    p.attendre(await p.dire(vu), '7 cet outil a vu ce refus lui-même'); await p.capture('sites_refus');
    p.attendre(await p.dire(`document.querySelectorAll('#reglages .site')[0].textContent.includes('cet outil a vu')`), true);      // sous le site touché
    await p.dire(`document.querySelectorAll('#reglages .site button')[1].click()`); await p.jusqua(`Lanceur.etat.sites.liste.length === 6`, 5000); await pause(200); await p.capture('sites_reste');
    p.attendre(await p.dire(`(() => { const x = document.querySelector('#reglages .site + p.attention'), r = x.getBoundingClientRect(); return /^arxiv\\.org reste fermé jusqu'à .+ à \\d+ h.* : nos outils l'ont fermé aussi\\.$/.test(x.textContent) + ' ' + (r.top > 0 && r.bottom < document.querySelector('#reglages > .boutons').getBoundingClientRect().top) + ' ' + document.querySelectorAll('#reglages .site').length; })()`), 'true true 6');      // à la place de la ligne partie, sous les yeux
  } },
  minutes: { roles: { claude: claude(), 'mon-agent': {} }, autre: true, gestes: async (p) => {
    await p.dire(`fetch('/api/agir', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Cosmos-Jeton': sessionStorage.getItem('jeton') }, body: JSON.stringify({ action: 'regler', cle: 'agent', valeur: 'autre:mon-agent' }) }).then((r) => r.status)`);
    await p.jusqua(`Lanceur.etat.agent.cle === 'autre:mon-agent'`, 8000); await pause(200);
    await p.dire(`document.querySelector('#lancer').click()`); p.attendre(await p.dire(`document.querySelectorAll('#avertir input[type=checkbox]').length + ' ' + [...document.querySelectorAll('#avertir button')].pop().disabled`), '1 true');      // qui sait si cette commande est payante ?
    await p.capture('avertir_autre');
  } },
  inconnu: { roles: { claude: claude({ auth: 'error: unknown command' }), ...RELIE }, gestes: async (p) => {
    p.attendre(await p.dire(`document.querySelector('#don-legende').innerText.replace(/\\s+/g, ' ').trim()`), 'détail');
    p.attendre(await p.dire(`document.querySelector('#don-valeur').textContent + ' ' + document.querySelector('#puce-agent').textContent.split(' : ')[0]`), '2 millions de jetons au plus Claude Code · payant ?');
    p.attendre(await p.dire(`(() => { const M = Lanceur.mots, a = { famille: 'officiel', cle: 'codex', nom: 'Codex', mode: 'cle' }; return [M.don.jetons(5e5), M.don.jetons(2e6), M.avertir.points(a, 'X')[1], M.avertir.suite(a).some((x) => /Codex n'a pas de plafond/.test(x))].join(' | '); })()`),
      '500 000 jetons | 2 millions de jetons | C\'est payant : X au plus, d\'après ce que Codex annonce. | true');
    for (let i = 0; i < 2; i++) {
      await p.dire(`document.querySelector('#lancer').click()`); await pause(150);
      p.attendre(await p.dire(`document.querySelector('#avertir').open + ' ' + document.querySelectorAll('#avertir input[type=checkbox]').length + ' ' + [...document.querySelectorAll('#avertir button')].pop().disabled + ' ' + /pris sur ton abonnement|de ton abonnement/.test(document.querySelector('#avertir').innerText)`), 'true 1 true false');
      if (!i) await p.capture('avertir_inconnu');
      await p.dire(`document.querySelector('#avertir input').click(); [...document.querySelectorAll('#avertir button')].pop().click()`);
      await p.jusqua(`Lanceur.etat.session.phase === 'travaille'`, 15000);
      await p.dire(`document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'finie'`, 15000); await pause(200);
      await p.dire(`document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'aucune' && Lanceur.etat.limites.phase !== 'lecture'`, 10000); await pause(200);
    }
  } },
  arm: { roles: { claude: claude(), ...RELIE }, arm: true, gestes: async (p) => {                             // un Mac M1 : on voit, on cherche, on ne résout pas
    await p.dire(`document.querySelector('#resoudre').click(); document.querySelector('#chercher').focus(); document.querySelector('#choix').dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))`);
    p.attendre(await p.dire(`document.querySelector('#resoudre').disabled + ' ' + document.querySelector('#sujets').hidden + ' ' + document.querySelector('#preuves').checkVisibility() + ' ' + document.querySelector('#lancer').disabled`), 'true true true false');
    await p.capture('arm');
  } },
  envoi: { roles: { claude: claude(), ...RELIE }, avant: ENVOI, gestes: async (p) => {
    await p.dire(`document.querySelector('#puce-github').click(); document.querySelector('#ligne-github button').click()`); await p.jusqua(`document.querySelectorAll('#envoi .colis').length === 2`, 5000);
    await pause(200); await p.capture('envoi');
    p.attendre(await p.dire(`(() => { const c = document.querySelector('#envoi .colis'), b = c.querySelector('button').getBoundingClientRect().top, vus = [...c.querySelectorAll('pre, li')].filter((x) => x.getClientRects().length && x.getBoundingClientRect().top < b); return vus.length + ' ' + c.querySelectorAll('details').length + ' ' + /prob-0123456789.md, 2 ko/.test(c.textContent); })()`), '4 0 true');      // sans un clic, avant le bouton : les deux textes, les deux fichiers
    p.attendre(await p.dire(`document.querySelectorAll('#envoi img').length + ' ' + [...document.querySelectorAll('#envoi .colis button, #envoi .colis a')].map((x) => x.textContent)`), '0 envoyer,envoyé');
    p.attendre(await p.dire(`[...document.querySelectorAll('#envoi button')].pop().textContent`), 'plus tard');
  } },
  envoi_seul: { roles: { claude: claude() }, avant: ENVOI, gestes: async (p) => {
    await p.dire(`document.querySelector('#puce-github').click(); document.querySelector('#ligne-github button').click()`); await p.jusqua(`document.querySelectorAll('#envoi .colis').length === 2`, 5000); await pause(200); await p.capture('envoi_seul');
    p.attendre(await p.dire(`[...document.querySelectorAll('#envoi .colis button, #envoi .colis a')].map((x) => x.textContent)`).then(String), 'copier,ouvrir GitHub,copier la suite, à coller en commentaire,envoyé');
  } },
  envoi_auto: { roles: { claude: claude(), ...RELIE }, avant: ENVOI, gestes: async (p) => {      // l'envoi fait par le lanceur : dit avant le départ, sous la phrase, et une case de PARAMÈTRES l'enlève
    const ligne = `document.querySelector('#phrase-envoi').textContent`, place = `(() => { const r = (x) => document.querySelector(x).getBoundingClientRect(), d = r('#depart'), f = r('#phrase'), e = r('#phrase-envoi'), b = r('#lancer'); return (e.top >= f.bottom - 1) + ' ' + (e.top >= b.bottom - 1) + ' ' + (Math.abs(e.left - f.left) < 2) + ' ' + (e.bottom <= d.bottom + 1 && e.right <= d.right + 1) + ' ' + (b.top < f.bottom && b.left > f.left); })()`;
    await p.jusqua(ligne, 5000); await pause(150); await p.capture('envoi_auto');
    p.attendre(await p.dire(ligne), 'Chaque travail fini par cette session part tout seul au wiki, et les autres voient sur quoi tes agents travaillent. Tout est public, sous ton nom GitHub.');
    p.attendre(await p.dire(place), 'true true true true true');      // sous la phrase et sous le bouton, alignée à gauche, dans le cadre ; le bouton reste à côté de la phrase
    await p.dire(`document.querySelector('#ouvrir-reglages').click()`); await p.jusqua(`document.querySelector('#envoi-seul')`, 5000); await p.dire(`document.querySelector('#envoi-seul').scrollIntoView({ block: 'center' })`); await pause(200); await p.capture('envoi_auto_reglages');
    p.attendre(await p.dire(`(() => { const c = document.querySelector('#envoi-seul'); return c.checked + ' ' + c.closest('fieldset').querySelector('legend').textContent + ' | ' + c.closest('label').textContent + ' | ' + /public, sous ton nom GitHub/.test(document.querySelector('#envoi-dit').textContent); })()`), 'true ENVOI AU WIKI | Envoyer tout seul chaque travail fini | true');
    await p.dire(`document.querySelector('#envoi-seul').click()`); await p.jusqua(`Lanceur.etat.reglages.envoi === 'main'`, 5000); await pause(150); p.attendre(await p.dire(ligne), 'Les autres voient sur quoi tes agents travaillent : un ticket public, sous ton nom GitHub.');      // l'autre case dit encore ce qu'elle fait
    await p.dire(`document.querySelector('#dire-reseau').click()`); await p.jusqua(`Lanceur.etat.reseau.accord === 'non'`, 5000);
    await p.dire(`document.querySelector('#reglages').close()`); await p.jusqua(`!` + ligne, 5000); await pause(150); await p.capture('envoi_auto_main');
    p.attendre(await p.dire(`document.querySelector('#phrase-envoi').checkVisibility() + ' ' + document.querySelector('#envoi-seul').checked`), 'false false');      // décochée : la ligne s'en va, rien ne partira seul
  } },
  envoi_refuse: { roles: { claude: claude({ seance: { tours: 60, pause: 0.1, monte: 0.025, depose: true } }), ...RELIE }, python: REFUS, gestes: async (p) => {      // GitHub refuse la première préparation, faite sans clic : l'écran le dit pendant la session et après, dans les deux langues, et le clic prépare
    const vu = `(() => { const l = document.querySelector('#s-repos'); return l.checkVisibility() + ' ' + l.textContent + ' | ' + [...document.querySelectorAll('#s-boutons button')].map((x) => x.textContent); })()`;
    const dit = 'true GitHub a refusé, ou n\'a pas répondu. Pour l\'instant, je ne lui demande plus rien tout seul. Tes travaux attendent ici : tu peux les envoyer toi-même.';
    await p.dire(PARTIR); await p.jusqua(`Lanceur.etat.session.phase === 'travaille'`, 20000); p.attendre(await p.dire(vu), 'false  | ARRÊTER');
    await p.jusqua(`Lanceur.etat.envoi.repos`, 30000); await pause(200); await p.capture('envoi_refuse_pendant'); p.attendre(await p.dire(vu), dit + 'voir ce qui est prêt à partir | ARRÊTER'); p.attendre(await p.dire(DEBORDE), '');
    await p.dire(`document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'finie'`, 15000); await pause(800); await p.capture('envoi_refuse_apres'); p.attendre(await p.dire(vu), dit + ' | revenir,ENVOYER AU WIKI');
    await p.dire(`document.querySelector('#ouvrir-reglages').click(); document.querySelectorAll('#reglages input[name=langue]')[2].click()`); await p.jusqua(`document.documentElement.lang === 'en'`, 3000); await p.dire(`document.querySelector('#reglages').close()`); await pause(200); await p.capture('envoi_refuse_anglais');
    p.attendre(await p.dire(vu), 'true GitHub refused, or did not answer. For now, I will not ask it anything on my own. Your work is waiting here: you can send it yourself. | back,SEND TO THE WIKI'); p.attendre(await p.dire(FRANCAIS), '');
    await p.dire(`[...document.querySelectorAll('#s-boutons button')].pop().click()`); await p.jusqua(`document.querySelectorAll('#envoi .colis').length === 1`, 5000); await pause(200); await p.capture('envoi_refuse_clic');
    p.attendre(await p.dire(`document.querySelector('#envoi .colis button').textContent + ' ' + document.querySelector('#s-repos').hidden`), 'send true');
    await p.dire(`document.querySelector('#envoi .colis button').click()`); await p.jusqua(`document.querySelector('#envoi .colis a')`, 15000); p.attendre(await p.dire(`document.querySelector('#envoi .colis a').textContent`), 'sent');
    await p.dire(`document.querySelector('#envoi').close(); window.gestes = []; window.dit = { phase: 'pret', seul: true, total: 2, colis: [] }; fetch = ((vrai) => async (a, o) => { if (String(a).startsWith('/api/agir')) window.gestes.push(JSON.parse(o.body).action); const r = await vrai(a, o); if (!String(a).startsWith('/api/etat')) return r; const e = await r.json(); e.envoi = window.dit; return new Response(JSON.stringify(e), { status: 200 }); })(fetch)`);
    const dernier = `[...document.querySelectorAll('#s-boutons button')].pop()`, bouge = async (envoi) => { if (envoi) await p.dire(`window.dit = ${envoi}`); for (const n of [1, 2]) { await p.dire(`document.querySelectorAll('#reglages input[name=theme]')[${n}].click()`); await pause(400); } };
    await bouge(); p.attendre(await p.dire(`${dernier}.textContent`), '2 SENT · SEE');      // la session ne bouge plus, l'envoi si : le bouton le suit
    await bouge(`{ phase: 'refus', seul: true, code: 'ecrire', detail: 'x' }`); p.attendre(await p.dire(`${dernier}.textContent`), 'COULD NOT SEND · SEE');
    await p.dire(`window.gestes = []; ${dernier}.click()`); await pause(200); p.attendre(await p.dire(`window.gestes.join() + ' ' + document.querySelector('#envoi').open`), 'preparer_envoi true');      // rien n'est parti : ce bouton prépare, il ne montre pas une impasse
    const boite = `[...document.querySelectorAll('#envoi p, #envoi button')].map((x) => x.textContent).join(' | ')`;
    await bouge(`{ phase: 'aucun', repos: true, clic: true }`); p.attendre(await p.dire(boite), 'Getting it ready… | CLOSE');      // le lanceur a retenu ce clic
    await bouge(`{ phase: 'aucun', repos: true }`); await p.capture('envoi_refuse_retenter');
    p.attendre(await p.dire(boite), 'GitHub refused, or did not answer. For now, I will not ask it anything on my own. Your work is waiting here: you can send it yourself. | see what is ready to send | CLOSE');
    p.attendre(await p.dire(`window.gestes = []; document.querySelector('#envoi button').click(); ${boite}`), 'Getting it ready… | CLOSE'); await pause(200); p.attendre(await p.dire(`window.gestes.join()`), 'preparer_envoi');      // jamais « Je prépare… » sans fin : la page le redemande
  } },
  sans_empreinte: { roles: { claude: claude() }, sansEmpreinte: true, gestes: async (p) => {
    await p.dire(`document.querySelector('#puce-cosmos').click()`); await pause(100); await p.capture('sans_empreinte');
    p.attendre(await p.dire(`/vérifié/.test(document.querySelector('#ligne-cosmos').textContent)`), false);
  } },
  sujets: { roles: { claude: claude(), ...RELIE }, avant: SUJETS, calme: true, gestes: async (p) => {
    await p.dire(`document.querySelector('#resoudre').click(); (() => { const q = document.querySelector('#sujet-q'); q.value = 'epidemie reseau'; q.dispatchEvent(new Event('input')); })()`);
    p.attendre(await p.dire(`document.querySelectorAll('#sujet-liste li').length + document.querySelector('#sujet-note').textContent`), '40et 60 autres');
    await p.dire(`[...document.querySelectorAll('#sujet-liste input')].slice(0, 2).forEach((c) => c.click())`);
    p.attendre(await p.dire(`document.querySelector('#phrase').textContent`), 'Résoudre · 2 sujets · 5 % de ta semaine · 1 agent');
    await p.jusqua(`((c) => c.height === Math.round(c.clientHeight / 4) && c.clientHeight < 200)(document.querySelector('#ciel'))`, 2000);      // le ciel a rétréci, et s'est redessiné même sans animation
    p.attendre(await p.dire(`[...document.querySelectorAll('#sujet-liste li')].filter((l) => l.getBoundingClientRect().bottom < document.querySelector('#depart').getBoundingClientRect().top).length >= 5`), true);      // cinq sujets au moins se voient sans défiler
    await p.capture('sujets');
    await p.dire(`(() => { const q = document.querySelector('#sujet-q'); q.value = 'img'; q.dispatchEvent(new Event('input')); })()`);
    p.attendre(await p.dire(`document.querySelectorAll('#sujet-liste img').length`), 0);
  } },
  carte: { roles: { claude: claude(), ...RELIE }, largeur: 1400, hauteur: 860, gestes: async (p) => {
    const adresse = await p.dire('Lanceur.etat.carte');
    await p.aller(adresse); await p.jusqua(`window.cosmos && document.body.dataset.etat !== 'chargement'`, 20000); await pause(2500);
    p.attendre(await p.dire(`document.querySelector('#compte').textContent.replace(/\\s/g, ' ').slice(0, 10)`), '900 points');
    await p.capture('carte');
    p.attendre(await p.dire(`(async () => { const k = window.cosmos.couches[0], t = await k.texte(0, 0); return !!t.titre && !/\\s$/.test(t.titre) && +t.theme >= 0; })()`), true);
  } },
  // une grande édition, sans les rangs de son échantillon : la page dit qu'elle montre un extrait, et que ses points n'ont pas de titre
  grande: { roles: { claude: claude(), ...RELIE }, largeur: 1400, hauteur: 860, grande: true, gestes: async (p) => {
    if (!/^table echantillon /m.test(fs.readFileSync(path.join(EDITION, 'racine.txt'), 'utf8'))) throw new Error('cette édition n\'a pas la petite base d\'une grande : fabrique-la avec grand_monde (test_lanceur.py)');
    p.attendre(await p.dire(`!!Lanceur.etat.cosmos.ciel`), true);
    await p.aller(await p.dire('Lanceur.etat.carte')); await p.jusqua(`window.cosmos && document.body.dataset.etat !== 'chargement'`, 20000); await pause(2500);
    p.attendre(await p.dire(`document.querySelector('#extrait-titre').textContent`), 'Extrait : 900 points sur 900');
    p.attendre(await p.dire(`/46 Go/.test(document.querySelector('#extrait').textContent)`), false);
    p.attendre(await p.dire(`document.querySelector('#extrait-detail').textContent.endsWith('Points sans titre avec cette édition.')`), true);
    p.attendre(await p.dire(`(async () => { const k = window.cosmos.couches[0]; location.hash = '#sel=oa.' + k.num[0] + '.0'; location.reload(); return true; })()`), true);
    await p.jusqua(`window.cosmos && document.querySelector('#fiche h2') && document.querySelector('#fiche h2').textContent !== '…'`, 20000);
    p.attendre(await p.dire(`document.querySelector('#fiche h2').textContent`), 'Points sans titre avec cette édition');
    p.attendre(await p.dire(`document.querySelectorAll('#fiche a').length`), 0);      // aucun lien vers une publication qu'on ne connaît pas
    await p.capture('grande');
  } },
};

// L'anglais, d'un bout à l'autre, aux trois tailles : l'accueil, les réglages, la communauté, un envoi, l'avertissement, une session. Rien ne déborde, et aucun mot français ne reste, sauf ce que des gens ont écrit (titres, colis).
const OU = `([...document.querySelectorAll('dialog[open]')].pop() || document.querySelector('main'))`, DEBORDE = `(() => { const d = ${OU}, b = d.getBoundingClientRect(), l = [];
    if (document.documentElement.scrollWidth > innerWidth || d.scrollWidth > d.clientWidth) l.push('la fenêtre');
    for (const x of d.querySelectorAll('button, p, span, td, th, label, legend, summary, h1, h2, h3, li, strong, small, code, select, input')) { const r = x.getBoundingClientRect(); if (x.classList.contains('lu') || x.closest('pre') || !r.width || !x.checkVisibility()) continue;
      if (r.right > b.right + 1 || r.left < b.left - 1 || (x.tagName === 'BUTTON' && x.scrollWidth > x.clientWidth + 1)) l.push(x.textContent.slice(0, 40) || x.id); } return l.join(' | '); })()`;
const FRANCAIS = `(() => { const d = ${OU}.cloneNode(true); d.querySelectorAll('.colis h3, .colis pre, .colis ul, .voix li > span, .relais li > span:first-child, .site small, [lang=fr], #s-sujet, #s-agents span, #s-deposes').forEach((x) => x.remove());
    return (d.textContent.match(/\\S*[À-ÿœ«»]\\S*|\\b(?:le|la|les|des|pas|ton|tes|pour|avec|dans|qui|rien|sujets?|heures?|fermer|envoyer)\\b/gi) || []).join(' '); })()`;
const anglais = (largeur, hauteur) => ({ roles: { claude: claude({ seance: { tours: 60, pause: 0.1, monte: 0.025, depose: true } }), gh: { compte: 'une-personne', tickets: TICKETS } }, langue: 'en-US', largeur, hauteur, python: TABLEAU + MAJ, nouveaute: FERMES,
  avant: ENVOI.replace(`'aucun contrôle'`, `'aucune base n\\'a répondu', code: 'bases', mots: []`), gestes: async (p) => {
    const voir = async (quoi) => { await pause(250); await p.capture('en_' + largeur + '_' + quoi); p.attendre(quoi + ' : ' + await p.dire(DEBORDE), quoi + ' : '); p.attendre(quoi + ' : ' + await p.dire(FRANCAIS), quoi + ' : '); }, fermer = `document.querySelector('dialog[open]').close()`;
    p.attendre(await p.dire(`document.documentElement.lang + ' ' + document.querySelector('#ouvrir-reglages').textContent + ' ' + document.querySelector('#lancer').textContent + ' ' + document.querySelector('#phrase').textContent`), 'en SETTINGS START Search · 5% of your week · 1 agent'); await voir('accueil');
    await p.dire(`document.querySelector('#don-legende').click(); document.querySelector('#puce-cosmos').click()`); await voir('details'); await p.dire(`document.querySelector('#don-legende').click(); document.querySelector('#puce-cosmos').click()`);
    await p.dire(`document.querySelector('#ouvrir-reglages').click()`); await p.jusqua(`Lanceur.etat.sites.liste.length === 7`, 5000); await voir('reglages');
    await p.dire(`document.querySelector('#reglages summary').click(); document.querySelector('#reglages input[name=langue]').scrollIntoView({ block: 'center' })`); await voir('reglages_langue');
    p.attendre(await p.dire(`[...document.querySelectorAll('#reglages input[name=langue]')].map((x) => x.parentNode.textContent + ' ' + x.checked).join()`), 'automatic true,Français false,English false'); await p.dire(fermer);
    await p.dire(OUVRIR); await p.jusqua(`Lanceur.etat.communaute.phase === 'pret' && Lanceur.etat.actifs.nombre && document.querySelector('.tableau')`, 15000); await voir('communaute');
    await p.dire(`document.querySelector('.tableau').scrollIntoView()`); await voir('communaute_tableau'); await p.dire(fermer);
    await p.dire(`document.querySelector('#puce-github').click(); document.querySelector('#ligne-github button').click()`); await p.jusqua(`document.querySelectorAll('#envoi .colis').length === 2`, 5000); await p.dire(`document.querySelectorAll('#envoi details').forEach((x) => { x.open = true; })`); await voir('envoi');
    p.attendre(await p.dire(`[...document.querySelectorAll('#envoi details p')].map((x) => x.textContent).join()`), 'prob-2123456789: no publication database answered.'); await p.dire(fermer + `; document.querySelector('#puce-github').click()`);
    await p.dire(`document.querySelector('#lancer').click(); document.querySelector('#avertir summary').click()`); await voir('avertir'); await p.dire(`[...document.querySelectorAll('#avertir button')].pop().click()`);
    await p.jusqua(`Lanceur.etat.session.phase === 'travaille' && Lanceur.etat.session.points >= 1`, 20000); await voir('session');
    p.attendre(await p.dire(`/^(less than 1|\\d)% out of 5%$/.test(document.querySelector('#s-reste').textContent) + ' ' + document.querySelector('#s-boutons').textContent`), 'true STOP');
    await p.jusqua(`Lanceur.etat.session.deposes.length === 1`, 30000); await p.dire(`document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'finie'`, 15000); await voir('session_finie');
  } });
for (const [l, h] of [[1280, 900], [800, 560], [360, 800]]) SCENES['anglais_' + l] = anglais(l, h);
// Changer de langue : tout de suite, sans recharger la page, et pour la prochaine fois.
SCENES.langue = { roles: { claude: claude(), ...RELIE }, gestes: async (p) => {
  const vu = `document.documentElement.lang + ' ' + document.querySelector('#ouvrir-reglages').textContent + ' ' + document.querySelector('#reglages h2').textContent + ' ' + document.querySelector('#don-valeur').textContent + ' ' + window.temoin`, choisir = async (n, l) => { await p.dire(`(() => { const x = document.querySelectorAll('#reglages input[name=langue]')[${n}]; x.focus(); x.click(); })()`); await p.jusqua(`document.documentElement.lang === '${l}'`, 3000); };
  await p.dire(`window.temoin = 'la même page'; (() => { const c = document.querySelector('#curseur'); c.value = 60; c.dispatchEvent(new Event('input')); })(); document.querySelector('#ouvrir-reglages').click()`); p.attendre(await p.dire(vu), 'fr PARAMÈTRES PARAMÈTRES 19 % de ta semaine la même page');
  await choisir(2, 'en'); p.attendre(await p.dire(vu), 'en SETTINGS SETTINGS 19% of your week la même page'); p.attendre(await p.dire(`document.querySelector('#reglages').open + ' ' + document.activeElement.name + ' ' + document.activeElement.parentNode.textContent`), 'true langue English'); await p.capture('langue');
  p.attendre(await p.dire(`fetch('/api/agir', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Cosmos-Jeton': sessionStorage.getItem('jeton') }, body: JSON.stringify({ action: 'regler', cle: 'langue', valeur: 'de' }) }).then((r) => r.text())`), '{"refuse":true}');
  await p.dire(`location.reload()`); await p.jusqua(`!window.temoin && window.Lanceur && Lanceur.etat && document.documentElement.lang === 'en'`, 10000); p.attendre(await p.dire(`navigator.language + ' ' + document.querySelector('#ouvrir-reglages').textContent`), 'fr-FR SETTINGS');      // retenue, contre l'avis du navigateur
  await p.dire(`document.querySelector('#ouvrir-reglages').click()`); await choisir(0, 'fr'); p.attendre(await p.dire(`document.querySelector('#ouvrir-reglages').textContent`), 'PARAMÈTRES');
} };

// La part de l'ordinateur, dans PARAMÈTRES : un clic la change, l'écran dit aussitôt combien d'agents cela fait, et le lanceur la garde.
const PART = `[...document.querySelectorAll('#puissance input')].map((x) => x.checked ? x.parentElement.textContent : '').join('') + ' | ' + document.querySelector('#phrase').textContent + ' | ' + JSON.stringify(Lanceur.etat.reglages.puissance)`, CHOISIR = (n) => `document.querySelectorAll('#puissance input')[${n}].click()`;
SCENES.puissance = { roles: { claude: claude(), ...RELIE }, puissance: { mode: 'adaptatif' }, carte: { nom: 'Une carte <img src=x onerror=alert(1)>', memoire: 8, libre: 7 }, gestes: async (p) => {
  const vu = async (quoi, voulu) => { await p.jusqua(`JSON.stringify(Lanceur.etat.reglages.puissance) === ${JSON.stringify(voulu.split(' | ').pop())}`, 5000); await pause(150); p.attendre(await p.dire(PART), voulu); await p.capture('puissance_' + quoi); };
  await p.dire(`document.querySelector('#ouvrir-reglages').click()`); await vu('adaptatif', 'adaptatifjusqu\'à 14 agents | Chercher · 5 % de ta semaine · jusqu\'à 14 agents | {"mode":"adaptatif"}');
  p.attendre(await p.dire(`[...document.querySelectorAll('#puissance label')].map((x) => x.textContent).join(' ') + ' ' + document.querySelectorAll('#puissance img').length + ' ' + [...document.querySelectorAll('#puissance p')].map((x) => x.textContent).slice(1).join(' ')`),
    'un seul agent1 agent 50 %jusqu\'à 8 agents 80 %jusqu\'à 12 agents 100 %jusqu\'à 16 agents adaptatifjusqu\'à 14 agents 0 16 cœurs · 32 Go, 24 Go libres · limité par le processeur Carte graphique : Une carte <img src=x onerror=alert(1)>, 8 Go. Elle ne sert pas à un agent en ligne.');
  await p.dire(CHOISIR(2)); await vu('80', '80 %jusqu\'à 12 agents | Chercher · 5 % de ta semaine · jusqu\'à 12 agents | {"mode":"part","part":0.8}');
  await p.dire(CHOISIR(0)); await vu('un', 'un seul agent1 agent | Chercher · 5 % de ta semaine · 1 agent | {"mode":"un"}');
  await p.dire(CHOISIR(4)); await vu('retour', 'adaptatifjusqu\'à 14 agents | Chercher · 5 % de ta semaine · jusqu\'à 14 agents | {"mode":"adaptatif"}');
} };
// Un modèle local, puis un ordinateur qui ne se laisse pas mesurer : pas de choix, et l'écran dit pourquoi.
const SEUL = `document.querySelectorAll('#puissance input').length + ' ' + document.querySelector('#puissance p').textContent + ' ' + document.querySelector('#phrase').textContent`;
SCENES.puissance_locale = { roles: {}, modele: 'bon', puissance: { mode: 'part', part: 1 }, gestes: async (p) => {
  await p.dire(`document.querySelector('#lancer').click()`); await p.jusqua(`Lanceur.etat.agent.essai && Lanceur.etat.agent.essai.sait && Lanceur.etat.machine.un_seul`, 20000); await p.dire(`document.querySelector('#ouvrir-reglages').click()`); await pause(200); await p.capture('puissance_locale');
  p.attendre(await p.dire(SEUL), '0 Avec un modèle local, un seul agent à la fois. Chercher · 30 minutes · 1 agent');
} };
SCENES.puissance_inconnue = { roles: { claude: claude(), ...RELIE }, machine: null, puissance: { mode: 'part', part: 1 }, gestes: async (p) => {
  await p.dire(`document.querySelector('#ouvrir-reglages').click()`); await pause(200); await p.capture('puissance_inconnue'); p.attendre(await p.dire(SEUL), '0 Cet ordinateur ne se mesure pas : un seul agent à la fois. Chercher · 5 % de ta semaine · 1 agent');
} };
// Une vraie session à quatre agents (faux, comme toujours) : une ligne chacun ; puis la mémoire manque, et la raison se dit. PEU : ce que la scène change en route ; le prix d'une tâche est déjà connu, pour que le don suffise à quatre.
const EQUIPE = `import os
lire, L, PEU = lanceur.Lanceur.lire_recus, lanceur.Lanceur, os.path.join(os.path.dirname(lanceur.DEPOT), 'peu')
def lire_recus(self):
    r = lire(self)
    self.couts = {'jetons': {'controle': 10, 'relecture': 10}}
    return r
L.lire_recus, L.par_point, lanceur.ressources.RELIRE = lire_recus, lambda *a: 10_000_000, 1
mesurer = lanceur.ressources.Machine.mesurer
lanceur.ressources.Machine.mesurer = lambda self: dict(mesurer(self), **({'libre': 2 * lanceur.ressources.GO} if os.path.exists(PEU) else {}))
`;
SCENES.equipe = { roles: { claude: claude({ seance: { tours: 3000, pause: 0.1 } }), ...RELIE }, python: EQUIPE, machine: [4, 32, 24], puissance: { mode: 'part', part: 1 }, gestes: async (p) => {
  await p.dire(PARTIR); await p.jusqua(`(Lanceur.etat.session.agents || []).length === 4 && Lanceur.etat.session.agents.every((x) => x.fait === 'cherche')`, 30000); await pause(300); await p.capture('equipe');
  const vu = `document.querySelector('#s-titre').textContent + ' | ' + document.querySelectorAll('#s-agents li').length + ' ' + document.querySelector('#s-fait').checkVisibility() + ' | ' + document.querySelector('#s-place').textContent`;
  p.attendre((await p.dire(vu)).replace(/(sur 4) · .+/, '$1, et pourquoi'), '4 agents au travail | 4 false | 4 agents sur 4, et pourquoi'); fs.writeFileSync(path.join(p.dossier, 'peu'), ''); await p.jusqua(`Lanceur.etat.session.limite === 'memoire'`, 10000); await pause(200); await p.capture('equipe_serree');
  p.attendre(await p.dire(vu), '4 agents au travail | 4 false | 4 agents sur 4 · 2 au plus pour l\'instant · limité par la mémoire');
  await p.dire(`document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'finie'`, 20000); await pause(200); p.attendre(await p.dire(vu), 'fini | 0 true | ');
} };

// Ce que font les autres ordinateurs. Trois sessions ailleurs, lues par le vrai chemin (reseau.py, son filtre, le faux « gh ») : l'une a un agent ouvert à la main, au nom hostile ; un quatrième ticket n'en est pas un. Ici, quatre agents, comme dans la scène d'avant.
// Les délais de publication sont courts, sinon la scène durerait une minute ; la réception elle-même a ses essais dans test_lanceur_recevoir.py. Les règles du tableau ont les leurs dans test_lanceur_reseau.py.
const RESEAU = EQUIPE + `ne_avant = lanceur.Lanceur.__init__
def ne(self, *a, **k):
    ne_avant(self, *a, **k)
    self.source = self.reglages['depot'] = 'une-personne/cosmos'
lanceur.Lanceur.__init__ = ne
lanceur.communaute.numero = lambda *a: 12345678
lanceur.reseau.GROUPER, lanceur.reseau.ECART, lanceur.reseau.BATTEMENT = 1, 0, 1
lanceur.maj.chercher_les_pages = lambda *a, **k: {'pages': 4, 'faute': None, 'venus': set()}
`, prise = (pour, metier, n, qui, vise = 'prob-' + String(n).padStart(10, '0')) => `- pour : ${pour}\n- vise : ${vise}\n- agent : ${qui ? metier + '-' + qui + '-' + n : '<img src=x onerror=alert(1)>'}\n`,
  reservation = (number, id, age, ...prises) => Object.assign(TICKET(number, id, 'Wiki : réservation, prob-0123456789'), { age, body: prises.join('\n') }),
  AILLEURS = [reservation(11, 87654321, 250, prise('contrôle', 'controle', 1, '9b1c22'), prise('tentative', 'tentative', 2, '9b1c22', 'prob-' + '0123456789abcdef'.repeat(2)), prise('relecture', 'relecture', 3, '9b1c22', 'lot-0123456789'), prise('démenti', 'dementi', 12, '9b1c22')),
    reservation(12, 190000002, 3000, prise('rejeu', 'rejeu', 1, '0d4e77', 'controle-0123456789'), prise('resserrement', 'resserrement', 2, '0d4e77')), reservation(13, 103, 60, prise('contrôle', 'controle', 5)), TICKET(14, 9, '<img src=x onerror=alert(1)>')];
const LIGNE_ENVOI = `document.querySelector('#phrase-envoi').textContent`, LIGNES = `document.querySelector('#s-reseau').textContent + ' | ' + document.querySelector('#s-recu').textContent`, TAILLES = [[940, 800], [1280, 900], [800, 560], [1400, 860], [360, 1500], [360, 800]];
// Deux textes l'un sur l'autre ? Chaque mot à l'écran, par le cadre de ses lignes ; ce qui colle au bord pendant qu'on défile passe exprès devant le reste.
const DESSUS = `(() => { const l = [], d = ${OU}, w = document.createTreeWalker(d, NodeFilter.SHOW_TEXT); for (let n; (n = w.nextNode());) { const e = n.parentElement; if (!n.data.trim() || !e.checkVisibility() || e.closest('.lu, #depart, #bandeau, dialog > .boutons, #s-boutons, select') || (d.tagName === 'MAIN' && e.closest('dialog'))) continue; const r = document.createRange(); r.selectNodeContents(n); for (const c of r.getClientRects()) l.push([c, n.data]); }
    return l.flatMap(([a, x], i) => l.slice(i + 1).filter(([b, y]) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 6).map(([, y]) => x.slice(0, 30) + ' / ' + y.slice(0, 30))).join(' | '); })()`;
// Une ligne par agent : le métier et ce qu'il fait en haut, l'identifiant sous le métier ; au téléphone, sous le titre.
const RANGEE = `[...document.querySelectorAll('#s-agents li')].every((l) => { const [b, t, f, i] = [...l.children].map((x) => x.getBoundingClientRect()); return Math.abs(b.top - f.top) < 2 && f.left > b.right && i.top >= b.bottom - 1 && i.left < f.left && (innerWidth > 620 ? t.left > i.right - 1 && i.top < b.bottom + 4 : t.top >= b.bottom - 1 && i.top >= t.bottom - 1); })`;
// Dans la boîte : l'identifiant tient sur une ligne, le métier et l'heure sont l'un en face de l'autre, ce qui est visé vient dessous, sur toute la largeur.
const RANGEE_AILLEURS = `[...document.querySelectorAll('.autres li')].every((l) => { const [i, m, q, v] = [...l.children].map((x) => x.getBoundingClientRect()), b = l.getBoundingClientRect(); return i.height < 30 && Math.abs(m.top - q.top) < 2 && Math.abs(q.right - b.right) < 2 && v.top >= Math.max(i.bottom, m.bottom) - 1 && Math.abs(v.width - b.width) < 2; })`;
const reseau = (langue, prefixe, gestes, plus = {}) => Object.assign({ roles: { claude: claude({ seance: { tours: 3000, pause: 0.1 } }), gh: { compte: 'une-personne', tickets: AILLEURS } }, langue, python: RESEAU, machine: [4, 32, 24], puissance: { mode: 'part', part: 1 }, gestes: (p) => {
  const demandes = () => fs.readFileSync(path.join(p.dossier, 'faux', 'appels.txt'), 'utf8').split('\n').filter((x) => /^\["gh"/.test(x)).map((x) => JSON.parse(x).slice(2, 4).join(' '));
  const partout = async (quoi, tailles = TAILLES) => { for (const [l, h] of tailles) { await p.taille(l, h); if (quoi === 'case') await p.dire(`document.querySelector('#dire-reseau').scrollIntoView({ block: 'center' })`); await pause(200); const ou = quoi + ' ' + l + 'x' + h + ' : '; await p.capture(prefixe + quoi + '_' + l + 'x' + h); p.attendre(ou + await p.dire(DEBORDE), ou); p.attendre(ou + await p.dire(DESSUS), ou); if (['session', 'panneau'].includes(quoi)) p.attendre(ou + await p.dire(quoi === 'session' ? RANGEE : RANGEE_AILLEURS), ou + 'true'); if (langue === 'en-US') p.attendre(ou + await p.dire(FRANCAIS), ou); } await p.taille(...TAILLES[0]); };
  const case_ = async () => { await p.dire(`document.querySelector('#ouvrir-reglages').click()`); await p.dire(`document.querySelector('#dire-reseau').scrollIntoView({ block: 'center' })`); }, au_travail = () => p.jusqua(`(Lanceur.etat.session.agents || []).length === 4 && Lanceur.etat.session.agents.every((x) => x.fait === 'cherche') && Lanceur.etat.reseau.ici`, 30000);
  return gestes(p, { demandes, partout, case_, au_travail });
} }, plus);
SCENES.reseau = reseau('fr-FR', 'reseau_', async (p, { demandes, partout, case_, au_travail }) => {
  p.attendre(await p.dire(`Lanceur.etat.reseau.accord + ' ' + Lanceur.etat.reseau.phase + ' ' + ${LIGNE_ENVOI}`), 'null sans Chaque travail fini par cette session part tout seul au wiki, et les autres voient sur quoi tes agents travaillent. Tout est public, sous ton nom GitHub.');
  await partout('depart'); await case_(); await partout('case');
  p.attendre(await p.dire(`(() => { const c = document.querySelector('#dire-reseau'); return c.checked + ' ' + c.closest('fieldset').contains(document.querySelector('#envoi-seul')) + ' | ' + c.closest('label').textContent + ' | ' + document.getElementById(c.getAttribute('aria-describedby')).textContent + ' | ' + Lanceur.etat.reseau.accord; })()`),
    'true true | Dire aux autres sur quoi mes agents travaillent | Un ticket public, sous ton nom GitHub. Il dit seulement quelles tâches sont en cours, et jusqu\'à quand : aucun texte, aucun nom de machine. | null');      // cochée à l'écran, et rien d'enregistré : seul LANCER, ou un clic sur la case, le fait
  await p.dire(`document.querySelector('#reglages').close(); document.querySelector('#lancer').click(); [...document.querySelectorAll('#avertir button')].at(-2).click()`); await pause(300);
  p.attendre(await p.dire(`Lanceur.etat.reseau.accord + ' ' + Lanceur.etat.session.phase`), 'null aucune');      // « annuler » n'enregistre rien
  await p.dire(PARTIR); await p.jusqua(`Lanceur.etat.reseau.accord === 'oui'`, 5000); await au_travail(); await p.jusqua(`Lanceur.etat.reseau.publie`, 15000); await pause(300);
  p.attendre(demandes().filter((x) => x === 'issue create').length > 0, true);
  p.attendre((await p.dire(LIGNES)).replace(/\d+ min/g, 'N min'), '3 autres sessions · 7 agents · lu il y a N min | ');      // après la barre, ce qui est reçu des autres : ce lanceur ne reçoit encore rien, la ligne reste vide
  p.attendre(await p.dire(`[...document.querySelectorAll('#s-agents .qui')].map((x) => x.textContent.replace(Lanceur.etat.reseau.ici.session, 'x')).join(' ') + ' ' + /^[0-9a-f]{6}$/.test(Lanceur.etat.reseau.ici.session)`), '12345678/s-x/1 12345678/s-x/2 12345678/s-x/3 12345678/s-x/4 true');
  await partout('session'); await p.dire(`document.querySelector('#s-reseau').focus(); document.querySelector('#s-reseau').click()`); await partout('panneau');
  p.attendre(await p.dire(`(() => { const d = document.querySelector('#reseau'); return d.open + ' ' + d.getAttribute('aria-labelledby') + ' ' + d.querySelectorAll('img').length + ' ' + [...d.querySelectorAll('.autres li')].map((x) => [...x.children].map((y) => y.textContent).join(', ')).join(' ; ').replace(/\\d+ min/g, 'N min'); })()`), 'true reseau-titre 0 '
    + ['compte 103, contrôle, il y a N min, prob-0000000005', ...['1, contrôle, il y a N min, prob-0000000001', '2, réponse, il y a N min, prob-' + '0123456789abcdef'.repeat(2), '3, relecture, il y a N min, lot-0123456789', '12, démenti, il y a N min, prob-0000000012'].map((x) => '87654321/s-9b1c22/' + x), '190000002/s-0d4e77/1, vérification, il y a N min, controle-0123456789', '190000002/s-0d4e77/2, à préciser, il y a N min, prob-0000000002'].join(' ; '));      // le nom hostile n'est nulle part : son métier et sa cible, et rien d'autre
  p.attendre(await p.dire(`(() => { const [a, b, c] = document.querySelectorAll('#reseau .panneau'); return a.textContent.replace(/s-[0-9a-f]{6}/, 's-x') + ' | ' + [...b.children].filter((x) => x.tagName !== 'UL').map((x) => x.textContent.replace(/\\d+ min/, 'N min')).join(' ') + ' | ' + c.querySelector('h3').textContent + ' ' + (c.querySelectorAll('li').length > 0); })()`).then((x) => x.replace(/(?:petite|grosse) session|session moyenne/, 'X')),
    'toi12345678/s-x · XTon ticket est ouvert : les autres te voient. | 3 autres sessions · 7 agents lu il y a N min On ne voit que ceux qui le disent. | ce que le wiki attend le plus true');
  await p.dire(`document.querySelector('#reseau .boutons button').click()`); p.attendre(await p.dire(`document.querySelector('#reseau').open + ' ' + document.activeElement.id`), 'false s-reseau');      // le clavier revient sur la ligne
  await case_(); await p.dire(`document.querySelector('#dire-reseau').focus(); document.querySelector('#dire-reseau').click()`); await p.jusqua(`Lanceur.etat.reseau.accord === 'non' && !Lanceur.etat.reseau.publie`, 10000); p.attendre(demandes().includes('issue close'), true);      // décochée en route : le ticket se ferme
  p.attendre(await p.dire(`document.querySelector('#dire-reseau').checked + ' ' + document.activeElement.id`), 'false dire-reseau'); await p.dire(`document.querySelector('#reglages').close(); document.querySelector('#s-reseau').click()`); p.attendre(await p.dire(`document.querySelector('#reseau .panneau .dit').textContent`), 'Les autres ne te voient pas. La case est dans PARAMÈTRES.');
  await p.dire(`document.querySelector('#reseau').close(); document.querySelector('#s-boutons button').click()`); await p.jusqua(`Lanceur.etat.session.phase === 'finie'`, 20000); await pause(200); p.attendre(await p.dire(`document.querySelector('#s-autres').checkVisibility()`), false);
});
SCENES.reseau_anglais = reseau('en-US', 'reseau_en_', async (p, { partout, case_, au_travail }) => {
  p.attendre(await p.dire(LIGNE_ENVOI), 'Each piece of work this session finishes is sent to the wiki by itself, and others see what your agents are working on. All of it is public, under your GitHub name.');
  await partout('depart'); await case_(); await partout('case'); await p.dire(`document.querySelector('#reglages').close()`);
  await p.dire(PARTIR); await au_travail(); await p.jusqua(`Lanceur.etat.reseau.publie`, 15000); await pause(300);
  p.attendre((await p.dire(LIGNES)).replace(/\d+ min/g, 'N min'), '3 other sessions · 7 agents · read N min ago | ');
  await partout('session'); await p.dire(`document.querySelector('#s-reseau').click()`); await partout('panneau');
});
// La case décochée avant le départ : la phrase s'en va, « non » est gardé, et aucun ticket ne part. Puis chaque chose que la ligne peut dire, posée dans la réponse du lanceur ; et un seul agent, sur l'écran d'une session à un seul.
SCENES.reseau_non = reseau('fr-FR', 'reseau_non_', async (p, { demandes, partout, case_, au_travail }) => {
  await case_(); await p.dire(`document.querySelector('#dire-reseau').click()`); await p.jusqua(`Lanceur.etat.reseau.accord === 'non'`, 5000); await p.dire(`document.querySelector('#reglages').close()`); await pause(150);
  p.attendre(await p.dire(LIGNE_ENVOI), 'Chaque travail fini par cette session part tout seul au wiki : public, sous ton nom GitHub.'); await p.capture('reseau_non_depart');
  await p.dire(PARTIR); await p.jusqua(`(Lanceur.etat.session.agents || []).length === 1 && Lanceur.etat.reseau.ici && Lanceur.etat.reseau.phase === 'lu'`, 30000); await pause(4000);      // quatre fois le délai de publication
  p.attendre(await p.dire(`Lanceur.etat.reseau.accord + ' ' + Lanceur.etat.reseau.publie`) + ' ' + demandes().filter((x) => x.startsWith('issue')).length, 'non false 0');
  p.attendre(await p.dire(`document.querySelector('#s-agents').checkVisibility() + ' ' + / 12345678\\/s-[0-9a-f]{6}\\/1$/.test(document.querySelector('#s-sujet').textContent)`), 'false true'); await partout('un_seul', [[940, 800], [360, 800]]);
  await p.dire(`(() => { const vrai = fetch; window.fetch = async (u, ...o) => { const r = await vrai(u, ...o); if (!String(u).startsWith('/api/etat')) return r; const e = await r.json(), ici = Date.now() / 1000; Object.assign(e.reseau, { lu: ici - (window.dit.age || 240) }, window.dit); e.session.recu = window.recu && Object.assign({ quand: ici - 120 }, window.recu); return new Response(JSON.stringify(e)); }; })()`);
  const poser = async (dit, recu) => { await p.dire(`window.dit = ${JSON.stringify(dit)}; window.recu = ${JSON.stringify(recu)}; fetch('/api/agir', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Cosmos-Jeton': sessionStorage.getItem('jeton') }, body: JSON.stringify({ action: 'reseau', accord: 'non' }) }).then((r) => r.status)`); await pause(700); return p.dire(LIGNES); };
  const personne = { sessions: 0, agents: 0, liste: [], metiers: {}, comptes: 0 };
  for (const [dit, recu, voulu] of [[personne, { pages: 0, faute: null }, 'personne d\'autre pour l\'instant · lu il y a 4 min | reçu des autres : rien de nouveau, il y a 2 min'], [{ sessions: 1, agents: 1 }, { pages: 1, faute: 'clic' }, '1 autre session · 1 agent · lu il y a 4 min | reçu des autres : 1 travail, il y a 2 min. La suite attend METTRE À JOUR.'],
    [Object.assign({ phase: 'vieux', age: 11000 }, personne), null, 'on ne sait plus ce que font les autres · lu il y a 3 h | '], [{ phase: 'sans' }, null, ' | '], ...[['conflit', 'Un fichier a changé ici et là-bas.'], ['refus', 'GitHub a refusé. Nouvel essai à la prochaine session.'], ['reseau', 'GitHub n\'a pas répondu à temps.'], ['occupe', 'Le wiki était occupé.'], ['registre', 'Leur branche porte autre chose que des travaux.'], ['copie', 'Cette copie du cosmos ne peut pas recevoir.'], ['panne', 'Une panne que je ne connais pas.'], ['un-code-de-demain', 'Une panne que je ne connais pas.']].map(([faute, x]) => [{ phase: 'sans' }, { pages: 0, faute }, ' | reçu des autres : rien, il y a 2 min. ' + x])]) p.attendre(await poser(dit, recu), voulu);
  await poser(Object.assign({ plein: true, manque: {} }, personne), { pages: 2, faute: 'clic' }); await p.dire(`document.querySelector('#s-reseau').click()`); await partout('panneau', [[940, 800], [360, 800]]);
  p.attendre(await p.dire(`document.querySelectorAll('#reseau .panneau').length + ' ' + [...document.querySelectorAll('#reseau .dit')].pop().textContent`), '2 Il y en a peut-être d\'autres : je ne lis que les 100 derniers tickets.');
}, { machine: undefined, puissance: undefined });

let rang = 0;
const LENT = /^\[\.WebGL-\w+\]GL Driver Message \(OpenGL, Performance,/;               // sans carte graphique, le pilote prévient que c'est lent : ce n'est pas une faute de la page
async function scene(nom, s, place) {
  const d = path.join(TRAVAIL, 'scene_' + nom + '_' + process.pid + '_' + ++rang), bac = path.join(d, 'faux'), fautes = [];
  fs.mkdirSync(d, { recursive: true });
  spawnSync(PYTHON, ['-B', FAUX, 'poser', bac, JSON.stringify(s.roles)]);
  const env = Object.assign({}, process.env, { PATH: [bac, process.platform === 'win32' ? process.env.SystemRoot + '\\System32' : '/usr/bin:/bin'].join(path.delimiter), PYTHONUTF8: '1' });
  const modele = s.modele && spawn(PYTHON, ['-B', FAUX, 'modele', '0', s.modele]);
  env.COSMOS_LOCAUX = modele ? 'Ollama:' + await new Promise((ok) => modele.stdout.once('data', (x) => ok(String(x).trim()))) : '';                  // jamais un vrai serveur de la machine
  if (s.autre) { const a = path.join(d, 'donnees', 'lanceur', 'agents'); fs.mkdirSync(a, { recursive: true }); fs.writeFileSync(path.join(a, 'mon-agent.json'), JSON.stringify({ nom: 'mon-agent', lancer: ['mon-agent', '--json'] })); }
  fs.mkdirSync(path.join(d, 'donnees', 'lanceur'), { recursive: true }); fs.writeFileSync(path.join(d, 'donnees', 'lanceur', 'reglages.json'), JSON.stringify({ puissance: s.puissance || { mode: 'un' } }));
  const [coeurs, memoire, libre] = s.machine || [16, 32, 24], ordinateur = s.machine === null ? 'None' : `{'coeurs': ${coeurs}, 'memoire': ${memoire} * 2 ** 30, 'libre': ${libre} * 2 ** 30, 'oisif': 1.0}`;
  for (const k of ['ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'OPENAI_API_KEY', 'CODEX_API_KEY', 'Path']) delete env[k];
  if (process.platform !== 'win32' && !Object.keys(s.roles).length) env.PATH = bac;
  const python = spawnSync(PYTHON, ['-c', 'import sys; print(sys.executable)'], { encoding: 'utf8' }).stdout.trim();
  spawnSync(PYTHON, ['-B', FAUX, 'depot', path.join(d, 'depot')]);                         // un agent, même faux, n'écrit jamais dans le vrai wiki, et ce que cette machine a gardé n'entre pas dans une scène
  if (s.nouveaute) { fs.mkdirSync(path.join(d, 'depot', 'cosmos'), { recursive: true }); fs.writeFileSync(path.join(d, 'depot', 'cosmos', 'nouveaute.py'), s.nouveaute); }
  if (s.python) fs.writeFileSync(path.join(d, 'avant.py'), s.python);
  // Le vrai lanceur, sans l'édition publiée : une scène irait la chercher en ligne.
  const programme = ['-c', ['import sys', 'sys.path.insert(0, ' + JSON.stringify(path.dirname(LANCEUR)) + ')', 'import lanceur', 'lanceur.EPINGLE = ""', ...(s.grande ? ['lanceur.ciel.POINTS_MAX = 500'] : []),
    'lanceur.DEPOT = ' + JSON.stringify(path.join(d, 'depot')), 'lanceur.maj.regarder = lambda d, v: {"phase": "sans"}', 'lanceur.ressources.Machine.mesurer = lambda self: ' + ordinateur, 'lanceur.ressources.carte = lambda *a: ' + (s.carte ? 'lanceur.json.loads(' + JSON.stringify(JSON.stringify(s.carte)) + ')' : 'None'), 'lanceur.ressources.nvidia = lambda: ' + (s.carte ? '["carte-de-scene"]' : '[]'), ...(s.python ? ['exec(open(' + JSON.stringify(path.join(d, 'avant.py')) + ', encoding="utf-8").read())'] : []), ...(s.arm ? ['lanceur.processeur.peut_prouver = lambda: False'] : []), 'lanceur.principal(sys.argv[1:])'].join('; ')];
  const l = spawn(python, ['-B', ...programme, '--sans-fenetre', '--donnees', path.join(d, 'donnees'), ...(s.sansEdition ? [] : ['--edition', EDITION, ...(s.sansEmpreinte || !EMPREINTE ? [] : ['--empreinte', EMPREINTE])])], { env });
  const sortie = await new Promise((ok, non) => { let t = ''; l.stdout.on('data', (x) => { t += x; if (t.includes('\n')) ok(t.trim()); }); l.stderr.on('data', (x) => fautes.push('lanceur : ' + x)); l.on('exit', () => non(new Error('le lanceur est sorti : ' + fautes))); });
  const c = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + path.join(TRAVAIL, 'profil_' + place), '--no-first-run', '--no-default-browser-check', '--disable-background-networking', '--disable-component-update', '--disable-default-apps', '--disable-extensions', '--disable-sync', '--hide-scrollbars', '--ignore-gpu-blocklist', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
  const ws = await new Promise((ok) => { let t = ''; c.stderr.on('data', (x) => { t += x; const m = t.match(/ws:\/\/[^\s]+/); if (m) ok(m[0]); }); });
  const port = new URL(ws).port, cible = (await (await fetch('http://127.0.0.1:' + port + '/json')).json()).find((x) => x.type === 'page');
  const w = new WebSocket(cible.webSocketDebuggerUrl), attentes = new Map(); let n = 0;
  await new Promise((ok) => { w.onopen = ok; });
  const cdp = (method, params = {}) => new Promise((ok, non) => { attentes.set(++n, [ok, non]); w.send(JSON.stringify({ id: n, method, params })); });
  w.onmessage = (m) => {
    const o = JSON.parse(m.data);
    if (o.id) { const [ok, non] = attentes.get(o.id); attentes.delete(o.id); return o.error ? non(new Error(o.error.message)) : ok(o.result); }
    if (o.method === 'Runtime.exceptionThrown') fautes.push('erreur : ' + (o.params.exceptionDetails.exception || {}).description);
    if (o.method === 'Log.entryAdded' && ['error', 'warning'].includes(o.params.entry.level) && !LENT.test(o.params.entry.text)) fautes.push(o.params.entry.source + ' : ' + o.params.entry.text + ' ' + (o.params.entry.url || '').replace(/carte\/[^/]+/, 'carte/…'));
  };
  const largeur = s.largeur || 940, hauteur = s.hauteur || 800;
  const p = { dossier: d,
    dire: async (e) => { const r = await cdp('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception || {}).description || e); return r.result.value; },
    taille: (width, height) => cdp('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 500 }),
    aller: (a) => cdp('Page.navigate', { url: new URL(a, sortie).href }),
    jusqua: async (e, ms) => { for (const fin = Date.now() + ms; Date.now() < fin; await pause(80)) if (await p.dire('!!(' + e + ')').catch(() => false)) return; fautes.push('jamais vrai : ' + e + '\n   état : ' + await p.dire(`JSON.stringify(Lanceur.etat && ['cosmos', 'agent', 'limites', 'github'].map((k) => Lanceur.etat[k].phase)) + document.querySelector('#coupe').textContent + document.readyState`).catch((x) => x.message)); },
    capture: async (nomImage) => { const r = await cdp('Page.captureScreenshot', { format: 'png' }); fs.mkdirSync(path.join(TRAVAIL, 'captures'), { recursive: true }); fs.writeFileSync(path.join(TRAVAIL, 'captures', nomImage + '.png'), Buffer.from(r.data, 'base64')); },
    attendre: (vu, voulu) => { const propre = (x) => (typeof x === 'string' ? x.replace(/[\u00a0\u202f]/g, ' ') : x); if (propre(vu) !== voulu) fautes.push('attendu « ' + voulu + ' », vu « ' + vu + ' »'); },
  };
  try {
    for (const x of ['Page', 'Runtime', 'Log']) await cdp(x + '.enable');
    await cdp('Emulation.setUserAgentOverride', { userAgent: await p.dire('navigator.userAgent'), acceptLanguage: s.langue || 'fr-FR' });      // la langue de la personne ; sinon, celle de la machine choisirait les mots
    if (s.avant) await cdp('Page.addScriptToEvaluateOnNewDocument', { source: s.avant });
    await cdp('Emulation.setDeviceMetricsOverride', { width: largeur, height: hauteur, deviceScaleFactor: 1, mobile: largeur < 500 });
    await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: s.clair ? 'light' : 'dark' }, { name: 'prefers-reduced-motion', value: s.calme ? 'reduce' : 'no-preference' }] });
    const t0 = Date.now(); await p.aller(sortie);
    await p.jusqua(`window.Lanceur && Lanceur.etat && ['pret', 'refus', 'absent'].includes(Lanceur.etat.cosmos.phase) && Lanceur.etat.agent.phase !== 'cherche' && Lanceur.etat.limites.phase !== 'lecture' && Lanceur.etat.github.phase !== 'cherche' && Lanceur.etat.machine.phase !== 'lecture'`, 20000);
    const ms = Date.now() - t0; await pause(1500);              // le ciel se remplit
    p.attendre(await p.dire('location.search + location.pathname'), '/'); p.attendre(await p.dire('navigator.language'), s.langue || 'fr-FR');
    const large = await p.dire('document.documentElement.scrollWidth'); if (large > largeur) fautes.push('la page déborde : ' + large + ' pour ' + largeur);
    const mots = await p.dire(`document.querySelector('main').innerText.split(/\\s+/).filter((x) => /[\\p{L}\\p{N}]/u.test(x)).length`);
    if (s.gestes) await s.gestes(p); else await p.capture(nom);
    console.log((fautes.length ? 'FAUTE ' : 'bon   ') + nom + ' (' + ms + ' ms, ' + mots + ' mots)' + fautes.map((x) => '\n   ' + x).join(''));
  } catch (e) { fautes.push(e.message); console.log('FAUTE ' + nom + '\n   ' + fautes.join('\n   ')); } finally {
    w.close(); l.kill(); if (modele) modele.kill();
    if (process.platform === 'win32') spawnSync('taskkill', ['/PID', String(c.pid), '/T', '/F']); else c.kill();
  }
  return !fautes.length;
}
(async () => {
  if (!CHROME) { console.error('aucun navigateur trouvé : donner son chemin dans la variable CHROME'); process.exit(2); }
  const voulues = process.argv.slice(2).filter((a) => !a.startsWith('--')), noms = voulues.length ? voulues : Object.keys(SCENES);
  let bon = true;
  for (let i = 0; i < noms.length; i += 4) bon = (await Promise.all(noms.slice(i, i + 4).map((x, k) => scene(x, SCENES[x], option('place') + k)))).every(Boolean) && bon;   // quatre à la fois
  process.exit(bon ? 0 : 1);
})();

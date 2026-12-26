# -*- coding: utf-8 -*-
"""La langue de l'écran : l'anglais a la même forme que le français, rien de français n'y reste, et la personne choisit.

La page tourne ici dans node, en entier, avec de faux éléments ; dans un vrai navigateur, c'est lanceur/essais/navigateur.js qui la joue, en français et en anglais."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from test_lanceur import Fenetre, la, sans_agent  # noqa: F401
from test_lanceur_local import serveur  # noqa: F401
import communaute
import conduite
import envoi
import local
import maj

NODE = shutil.which('node')                                    # avant qu'un essai change le chemin
LANCEUR = os.path.dirname(os.path.abspath(la.__file__))
PAGE = os.path.join(LANCEUR, 'page')
RACINE = os.path.dirname(os.path.dirname(LANCEUR))
avec_node = pytest.mark.skipif(not NODE, reason='node absent')


def lire(*ou):
    with open(os.path.join(*ou), encoding='utf-8-sig') as f:
        return f.read()


def node(programme, *mots):
    """Ce que dit ce petit programme, lu comme du JSON. L'heure y est toujours la même : le 25/12/2026, 14 h 05 à Paris."""
    r = subprocess.run([NODE, '-e', HEURE + programme, '--', os.path.join(PAGE, 'mots.js'), *mots], capture_output=True, encoding='utf-8', timeout=30, env=dict(os.environ, TZ='Europe/Paris'))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


HEURE = r"""const VRAIE = Date, T0 = 1798203900; globalThis.Date = class extends VRAIE { constructor(...a) { super(...(a.length ? a : [T0 * 1000])); } static now() { return T0 * 1000; } };
const mots = (window = {}) => { new Function('window', require('fs').readFileSync(process.argv[1], 'utf8'))(window); return window.Lanceur; };
"""

# Pour chaque fonction de l'objet des mots, de quoi passer par toutes ses phrases. Une fonction neuve sans exemple fait échouer l'essai. « X » : ce qui vient d'ailleurs, et ne se traduit pas
EXEMPLES = r"""
const nombres = [[0], [1], [2], [1234]], agents = [{ nom: 'Claude Code', cle: 'claude', famille: 'officiel', mode: 'abonnement', argent: 'non' }, { nom: 'Codex', cle: 'codex', famille: 'officiel', mode: 'cle', argent: 'oui', reserve: true }, { nom: 'Codex', cle: 'codex', famille: 'officiel', mode: 'abonnement', argent: 'oui', reserve: true },
  { nom: 'X', cle: 'local', famille: 'local', serveur: 'LM Studio', mode: 'temps', argent: 'non' }, { nom: 'X', cle: 'local', famille: 'local', serveur: 'Ollama', mode: 'temps', argent: 'non' }, { nom: 'X', cle: 'autre:x', famille: 'autre', mode: 'temps', argent: 'peut_etre' }];
const EXEMPLES = {
  poids: [[1], [999], [1234567], [5.6e9]], quand: [[T0], [T0 - 65 * 60], [T0 + 86400]], millions: [[0], [1000], [999999], [1e6], [2.5e6], [1.26e7]], offre: [['pro'], ['free'], ['X']],
  'outil.maj': [['X', undefined], ['X', {}], ['X', { code: 'commits', mots: ['main'] }]], 'outil.reste': [[{ pourquoi: 'X' }], [{ pourquoi: 'X', code: 'bases', mots: [] }]], 'outil.site': [[{ faute: 'X' }], [{ faute: 'X', code: 'occupe', mots: [] }]],
  'outil.porte': [[{ porte: 'X' }], [{ porte: 'X', porte_code: { code: 'pas_mesure', mots: [] } }]], 'outil.verdict': [['rien trouvé'], ['voisin'], ['en cours ailleurs'], ['déjà fait'], ['non contrôlable'], ['tient'], ['ne tient pas'], ['indécis'], ['X']],
  'cosmos.chargement': [[{}], [{ attente: true }], ...[10, 60, 600, 86400].map((s) => [{ fait: 1e6, total: 1e6 + s * 1e6, debit: 1e6 }])], 'cosmos.pret': [[{ verifie: true, publications: 312e6, manquent: [], ciel: true }], [{ verifie: false, publications: 5, manquent: ['socle', 'sens', 'mots', 'citations', 'seize_voisins'], ciel: false }]],
  'pannes.attendre': [[{}], [{ jusqua: T0 }]], 'pannes.depot': [[{}], [{ jusqua: T0 }]], 'pannes.disque': [[{}], [{ faut: 5.6, reste: 1.2 }]],
  'agent.casse': [[{ casses: ['Codex'] }], [{ casses: ['Claude Code', 'Codex'] }]], 'agent.trouve': [[{ nom: 'Codex', connecte: false }], [{ nom: 'Codex', version: '1.2', mode: 'cle' }], [{ nom: 'Codex', mode: 'inconnu', connecte: true }], [{ nom: 'Codex', mode: 'abonnement' }]],
  'agent.paye': [[{ mode: 'cle' }], [{ argent: 'oui' }], [{}]], 'github.relie': [[{}], [{ compte: 'X' }]],
  'don.pris': nombres, 'don.part': [[5, { genre: 'semaine' }], [5, { genre: 'cinq_heures' }], [5, { genre: 'modele' }]], 'don.dollars': [[5]], 'don.jetons': [[1], [5e5], [1e6], [2e6]], 'don.minutes': [[1], [30], [60], [120]],
  'don.libre': [[5, { genre: 'semaine' }], [5, { genre: 'cinq_heures', fin: T0 }]], 'don.estimation': [[{ par_point: 1e6 }, 5, {}], [{ par_point: 1e6 }, 5, { a: 1e6, b: 2e6 }]], 'don.relus': [[0.1], [1]], 'don.cinq': [[{ pris: 12.4 }]], 'don.plein': [[{}], [{ fin: T0 }]], 'don.parQuestion': [[1], [12], [95]],
  'puissance.choix': [[{ mode: 'un' }], [{ mode: 'part', part: 0.8 }], [{ mode: 'part', part: 0.295 }], [{ mode: 'adaptatif' }]], 'puissance.machine': [[{}], [{ coeurs: 1, memoire: null, libre: null }], [{ coeurs: 16, memoire: 31.9, libre: 8.3 }], [{ coeurs: 8, memoire: 3.9, libre: 0.4 }]],
  'puissance.carte': [[{ nom: 'X', memoire: 10, libre: 9 }, true], [{ nom: 'X', memoire: 10, libre: 9 }, false]], 'phrase.agents': [[1], [6]], 'session.auTravail': [[2], [6]], 'session.place': [[3, 3, 6, 'X'], [1, 1, 6, 'X'], [5, 3, 6, 'X'], [2, 0, 6, 'X'], [2, 6, 6, 'X'], [6, 6, 6, 'X'], [0, 0, 6, 'X'], [0, 0, 0, 'X'], [3, 3, 6, undefined]],
  'sujets.plus': nombres, 'phrase.choisis': [[1], [3]], 'phrase.essai.cours': [[{}], [{ fait: 3, sur: 24 }]], 'phrase.essai.rate': [[{ justes: 0, vus: 9 }], [{ justes: 1, vus: 9 }], [{ justes: 7, vus: 9 }]],
  'phrase.essai.panne': [[{ detail: 'X' }], ...['lent', 'muet', 'autre', 'formulaire', 'change'].map((code) => [{ detail: 'X', code, mots: [] }]), [{ detail: 'X', code: 'refuse', mots: [404, 'model not found.'] }], [{ detail: 'X', code: 'refuse', mots: [500, ''] }]],
  total: [[{ sessions: 0, jetons: 0 }], [{ sessions: 1, jetons: 5e5 }], [{ sessions: 3, jetons: 5e6 }]],
  'session.donne.part': [[0.4, 5], [3, 5]], 'session.donne.dollars': [[1.2, 5]], 'session.donne.jetons': [[1.2e6, 2e6]], 'session.donne.minutes': [[12.7, 30]],
  'session.bilan': [[{ genre: 'part', points: 1, secondes: 30 }], [{ genre: 'part', points: 3.2, secondes: 600 }], [{ genre: 'dollars', dollars: 1.2, secondes: 600 }], [{ genre: 'jetons', jetons: 2e6, secondes: 600 }], [{ genre: 'minutes', secondes: 600 }]],
  'session.rienLocal': [[1], [3]], 'session.sites': [[1], [3]], 'envoi.public': [['X/X']], 'envoi.tout': [[2]], 'envoi.envoieTout': [[1, 3]], 'envoi.seul': [[0], [1], [3]], 'envoi.plein': [[1], [3]],
  'session.envoyes': [[{ phase: 'prepare' }], [{ tout: true, envoyes: 1, a_envoyer: 3 }], [{ phase: 'refus' }], [{ total: 0, reste: 0 }], [{ total: 1, reste: 2 }], [{ total: 3, reste: 0 }]], 'envoi.fichiers': [[1], [3]], 'envoi.poids': [[1], [999], [12345]], 'envoi.restent': [[1], [3]],
  'avertir.points': agents.flatMap((a) => [[a, '5', 1], [a, '5', 6]]), 'avertir.suite': agents.map((a) => [a]), 'avertir.payer': agents.map((a) => [a, '5']),
  'reg.aide': [[null], ['X']], 'reg.reste': [[{ site: 'x.org' }], [{ site: 'x.org', fin: T0 }]], 'reg.site': [[{ raison: 'X' }], [{ raison: 'X', fin: T0 }], [{ raison: 'X', quand: T0 }]],
  'maj.du': [[T0]], 'maj.neuf.retour': [[null], [0], [1], [3]], 'maj.faite': [[{ neufs: 1 }], [{ neufs: 3 }], [{ fichiers: 2 }], [{}]], 'maj.outils': [[{}], [{ neufs: 1 }], [{ neufs: 3 }]],
  'reseau.quand': [[T0 - 300], [T0 - 7200], [T0 - 400000]], 'reseau.lu': [[T0 - 300], [T0 - 400000]], 'reseau.autres': [[{ phase: 'vieux' }], [{ phase: 'lu', sessions: 0, agents: 0 }], [{ phase: 'lu', sessions: 1, agents: 1 }], [{ phase: 'lu', sessions: 3, agents: 7 }]],
  'reseau.recu': [[{ quand: T0 - 120, pages: 0, faute: null }], [{ quand: T0 - 120, pages: 0, faute: 'refus' }], [{ quand: T0 - 120, pages: 1, faute: null }], [{ quand: T0 - 120, pages: 4, faute: 'clic' }]], 'reseau.compte': [[103]],
  'communaute.combien': [[{ genre: 'moins', nombre: 40 }], [{ genre: 'plus', nombre: 1000 }], [{ genre: 'juste', nombre: 1 }]], 'communaute.lu': [[T0]], 'communaute.etapes.1': [[]], 'communaute.porte': [['X']], 'communaute.cases': [[1], [2]],
  'communaute.tableau.comptes': [[{ mois: 1, semaine: 1 }, '2026-12-25'], [{ mois: 1234, semaine: 9 }, '2026-12-24']], 'communaute.tableau.activite': [[1, 1], [2, 9]], 'communaute.tableau.barres': [[[1, 2, 3]]], 'communaute.tableau.mois': [[null], ['2026-12-24'], ['2025-12-24']],
  'communaute.tableau.quand': [[['2026-12-24', null]], [['2026-12-25', T0 - 300]], [['2026-12-25', T0 - 7200]], [['X', null]]], 'communaute.tableau.trier': [['X']], 'communaute.tableau.entreLe': [[['2026-12-24', null]], [['2026-12-25', T0 - 7200]]],
};
// ce qui se compte : zéro, un, plusieurs, mille
for (const c of ['quoi.dementi', 'quoi.troisieme_voix', 'quoi.rejeu', 'quoi.second_controle', 'quoi.tentative', 'quoi.controle', 'quoi.resserrement', 'quoi.relecture', 'etapes.0', 'etapes.2', 'etapes.3', 'autres', 'recu.acceptes', 'recu.controlees', 'recu.refaits', 'recu.reponses',
  'tableau.nombres.réponses', 'tableau.nombres.démentis', 'tableau.nombres.sujets', 'tableau.nombres.contrôles', 'tableau.voirTous', 'tableau.autres', 'tableau.uneVoix']) EXEMPLES['communaute.' + c] = nombres;
const simple = (x) => !!x && typeof x === 'object' && Object.getPrototypeOf(x) === Object.prototype;
// tout ce que dit un objet de mots : [chemin, genre, valeur], les fonctions jouées sur leurs exemples ; une fonction qui n'en a pas : son chemin dans « sans »
const tout = (o, sans = []) => { const r = [], voir = (x, c) => {
  if (typeof x === 'function') { r.push([c, 'fonction de ' + x.length, '']); const l = EXEMPLES[c]; if (!l) sans.push(c); else l.forEach((a, i) => voir(x(...a), c + '(' + i + ')')); }
  else if (x instanceof Intl.NumberFormat) r.push([c, 'nombres', '']);
  else if (Array.isArray(x)) { r.push([c, 'liste de ' + x.length, '']); x.forEach((y, i) => voir(y, c + '.' + i)); }
  else if (simple(x)) { r.push([c, 'clés ' + Object.keys(x).join(' '), '']); for (const k of Object.keys(x)) voir(x[k], c ? c + '.' + k : k); }
  else r.push([c, x === '' ? 'vide' : typeof x, x]); }; voir(o, ''); return r; };
"""

FRANCAIS = re.compile(r"""[À-ÖØ-öø-ÿœŒ«»\u00a0\u202f]|\s[:;?!%](?:\s|$)|\b(?:le|la|les|un|une|des|du|de|et|est|sont|pas|ton|ta|tes|tu|ce|cet|cette|ces|il|elle|je|qui|que|quoi|rien|puis|pour|par|avec|sans|dans|sur|sous|ici|ou|au|aux|sujets?|pistes?|jetons?|jours?|heures?|fermer|envoyer|chercher|
    lancer|depuis|encore|fait|aucune?|connexion|fichiers?|dossiers?|reponses?|comptes?|voix|langue|abonnement|gratuit|octets?|agir|relis|essaie|vu|dit)\b""", re.I | re.X)
A_ELLE = {'reg.langues.fr': 'Français'}                         # chaque langue se nomme dans la sienne


@avec_node
def test_l_anglais_a_exactement_la_forme_du_francais():
    """Mêmes clés, dans le même ordre, mêmes genres, autant d'arguments, listes aussi longues ; et ce que rendent les fonctions aussi, phrase pour phrase : vide là où le français est vide."""
    r = node(EXEMPLES + "const { fr, en } = mots().langues, sans = []; console.log(JSON.stringify([tout(fr, sans), tout(en, sans), sans]));")
    fr, en, sans = r
    assert sans == [] and len(fr) > 700
    assert [x[:2] for x in en] == [x[:2] for x in fr]


@avec_node
def test_les_boutons_font_la_meme_chose_dans_les_deux_langues():
    """Le quatrième mot d'une ligne n'est pas à lire : c'est l'action. Traduite, le bouton ne ferait plus rien. De même les adresses."""
    r = node(EXEMPLES + "const { fr, en } = mots().langues; console.log(JSON.stringify([tout(fr), tout(en)]));")
    fr, en = ({c: v for c, _, v in x} for x in r)
    gestes = [c for c in fr if re.match(r'(?:cosmos|pannes|agent|github)\..*\.3$', c)]
    assert len(gestes) > 25 and {fr[c] for c in gestes} <= {'maj', 'pause', 'reessayer', 'reparer', 'agent', 'github'} and [en[c] for c in gestes] == [fr[c] for c in gestes]
    assert [en['reg.guides.%d.1' % i] for i in (0, 1)] == [fr['reg.guides.%d.1' % i] for i in (0, 1)] and en['langue'] == 'en' and fr['langue'] == 'fr'


@avec_node
def test_aucun_francais_dans_l_anglais():
    r = node(EXEMPLES + "const { en } = mots().langues; console.log(JSON.stringify(tout(en)));")
    dits = {c: v for c, genre, v in r if genre == 'string'}
    assert len(dits) > 500 and {c: v for c, v in dits.items() if FRANCAIS.search(v)} == A_ELLE
    assert not [v for c, v in dits.items() if c.startswith('communaute') and re.search(r'connect|online|solution|\bnew\b', v, re.I)]      # la règle de la page Communauté vaut dans les deux langues


@avec_node
def test_l_anglais_n_a_pas_recopie_le_francais():
    """Sans accent, un mot français oublié passerait : ce qui est pareil dans les deux langues est compté, un par un."""
    fr, en = node(EXEMPLES + "const { fr, en } = mots().langues; console.log(JSON.stringify([tout(fr), tout(en)]));")
    pareils = {v for (c, g, v), (_, _, w) in zip(fr, en) if g == 'string' and v == w and not c.endswith('.3') and '(' not in c}
    assert pareils == {'cosmos', 'agent', 'GitHub', 'Claude Code', 'Codex', 'question', 'plan', 'AGENT', '…', 'auto', 'Français', 'English', 'VERSION', 'https://code.claude.com/docs/en/setup', 'https://github.com/openai/codex'}


@avec_node
def test_les_nombres_et_les_heures_se_disent_dans_la_langue():
    r = node("""const { fr, en } = mots().langues, d = (o) => [o.nb.format(1234567), o.poids(1.5e9), o.millions(2.5e6), o.quand(T0), o.quand(T0 + 86400), o.maj.du(T0), o.don.pris(40), o.don.dollars(5), o.communaute.tableau.quand(['2026-12-04', null]), o.communaute.tableau.quand(['2025-12-04', null]), o.communaute.recu.acceptes(0)];
        console.log(JSON.stringify([d(fr), d(en)]));""")
    fr, en = ([re.sub('[\u00a0\u202f]', ' ', x) for x in l] for l in r)
    assert fr == ['1 234 567', '1,5 Go', '2,5 millions', 'aujourd\'hui à 14 h 05', 'samedi 26 à 14 h 05', 'du 25 décembre 2026', 'utilisé 40 %', '5 $', '04/12', '04/12/2025', '0 dépôt accepté']
    assert en == ['1,234,567', '1.5 GB', '2.5 million', 'today at 14:05', 'Saturday 26 at 14:05', 'from 25 December 2026', '40% used', '$5', '4 Dec', '4 Dec 2025', '0 submissions accepted']


def test_aucun_mot_n_est_ecrit_hors_de_mots_js():
    """Un mot posé dans lanceur.js ou dans index.html ne suivrait pas la langue."""
    source = re.sub(r'(?m)(?:^|\s)//.*$', '', lire(PAGE, 'lanceur.js'))
    textes = re.findall(r"'((?:[^'\\\n]|\\.)*)'", source)
    assert len(textes) > 400 and [t for t in textes if re.search('[À-ÖØ-öø-ÿœ«»]| : |[a-z]{3,} [a-z]{2,} [a-z]{2,}', t)] == []
    page = re.sub(r'<noscript>.*?</noscript>|<title>Cosmos</title>|<span class="lu">Cosmos</span>', '', lire(PAGE, 'index.html'))
    assert re.sub(r'\s+', '', re.sub(r'<[^>]*>', '', page)) == '' and re.findall(r'(?:aria-label|title|placeholder)="([^"]*)"', page) == ['État']      # celui-là, « habiller » le remplace
    assert 'This window needs JavaScript.' in lire(PAGE, 'index.html')


# ================================================================ quelle langue
@avec_node
def test_la_langue_vient_du_navigateur_ou_de_la_personne():
    navigateurs = [None, {}, {'language': ''}, *({'language': x} for x in ('fr', 'fr-FR', 'FR-ca', 'en', 'en-US', 'de-DE', 'frr', 'x-fr'))]
    r = node("""const l = JSON.parse(process.argv[2]); console.log(JSON.stringify(l.map((navigator) => { const L = mots(navigator === null ? {} : { navigator });
        return [L.mots.langue, L.mots.reglages, ...['auto', 'fr', 'en', undefined, null, 'de', 'constructor'].map(L.langue)]; })));""", json.dumps(navigateurs))
    fr, en = (lambda x, mot: [x, mot, x, 'fr', 'en', x, x, x, x])('fr', 'PARAMÈTRES'), (lambda x, mot: [x, mot, x, 'fr', 'en', x, x, x, x])('en', 'SETTINGS')
    assert r == [fr] * 6 + [en] * 5


@avec_node
def test_changer_de_langue_garde_les_memes_objets():
    """L'écran retient M, M.session, M.communaute et son tableau une fois pour toutes : la langue change dedans, et tout revient."""
    r = node(EXEMPLES + """const L = mots(), M = L.mots, S = M.session, C = M.communaute, T = C.tableau, dit = () => JSON.stringify([tout(M), tout(S.raisons), tout(C.attend), tout(T.colonnes)].map((x) => x.map((y) => y[2]))), avant = dit();
        L.parler('en'); const en = dit(), propre = L.langues.en === M || L.langues.en.session === S, mot = [M.reglages, S.arreter, C.titre, T.titre]; L.parler('fr');
        console.log(JSON.stringify([M === L.mots && S === M.session && C === M.communaute && T === C.tableau, propre, mot, en !== avant, dit() === avant]));""")
    assert r == [True, False, ['SETTINGS', 'STOP', 'COMMUNITY', 'the board'], True, True]


def test_le_serveur_retient_la_langue_et_refuse_les_autres(tmp_path):
    L = la.Lanceur(str(tmp_path / 'donnees'))
    f = os.path.join(L.a_moi, 'reglages.json')
    assert L.etat['reglages']['langue'] == 'auto'
    with Fenetre(L) as x:
        for v in ('fr', 'auto', 'en'):
            assert x.agir({'action': 'regler', 'cle': 'langue', 'valeur': v})[:2] == (200, b'{}') and L.etat['reglages']['langue'] == v and json.loads(lire(f))['langue'] == v
        for v in ('', 'de', 'FR', 'en-US', 'fr\n', ' fr', 'auto|fr', None, 3, True, ['fr'], {}):
            assert x.agir({'action': 'regler', 'cle': 'langue', 'valeur': v})[1] in (b'{"refuse":true}', b'{"erreur":400}'), v
    assert L.etat['reglages']['langue'] == 'en' and la.Lanceur(str(tmp_path / 'donnees')).etat['reglages']['langue'] == 'en'      # gardée pour la prochaine fois
    with open(f, 'w', encoding='utf-8') as y:
        json.dump({'langue': 'klingon', 'theme': 'clair'}, y)
    assert la.Lanceur(str(tmp_path / 'donnees')).etat['reglages'] == dict(la.REGLAGES, theme='clair')


ECRAN = r"""
const [, page, donne] = process.argv.slice(1), cas = JSON.parse(donne), E = cas.E, demandes = [], document = { hidden: false, documentElement: { lang: 'fr', dataset: {} } };
class Elt { constructor(nom) { const c = new Set(); Object.assign(this, { nom, l: [], attr: {}, dataset: {}, style: {}, suit: {}, value: '', hidden: false, classList: { add: (...x) => x.forEach((y) => c.add(y)), toggle: (x, oui) => ((oui === undefined ? !c.has(x) : oui) ? c.add(x) : c.delete(x)) } }); }
  append(...x) { for (const y of x) if (y !== '') { if (y instanceof Elt) y.parent = this; this.l.push(y); } } replaceChildren(...x) { this.l = []; this.append(...x); } replaceWith(x) { const p = this.parent; p.l[p.l.indexOf(this)] = x; x.parent = p; }
  setAttribute(k, v) { this.attr[k] = v; } removeAttribute(k) { delete this.attr[k]; } addEventListener(k, f) { this.suit[k] = f; } focus() { document.activeElement = this; } showModal() { this.open = true; } close() { this.open = false; } closest() { return null; }
  get children() { return this.l.filter((x) => x instanceof Elt); } get firstElementChild() { return this.children[0]; } get firstChild() { return this.l[0]; } get lastChild() { return this.l[this.l.length - 1]; }
  get textContent() { return this.l.map((x) => (x instanceof Elt ? x.textContent : String(x))).join(''); } set textContent(t) { this.l = t === '' ? [] : [String(t)]; }
  tous() { return this.children.flatMap((x) => [x, ...x.tous()]); } contains(x) { return x === this || this.tous().includes(x); } querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  querySelectorAll(s) { return s.split(',').flatMap((x) => { const [, nom, ouvert] = /([a-z]+)(\[open\])?(?:\[[^\]]*\])?$/.exec(x.trim()) || []; return this.tous().filter((y) => y.nom === nom && (!ouvert || y.open)); }); } }
const ids = {}, $ = (id) => ids[id] || Object.values(ids).flatMap((x) => x.tous()).find((x) => x.id === id) || (ids[id] = Object.assign(new Elt('div'), { id }));
for (const [id, n] of [['blocs', 3], ['s-jauge', 2]]) for (let i = 0; i < n; i++) $(id).append(new Elt('i'));
document.activeElement = document.body = new Elt('body');
Object.assign(document, { getElementById: $, createElement: (nom) => new Elt(nom), querySelectorAll: () => [], querySelector: () => null });
const window = { navigator: { language: cas.navigateur }, open() {} }, L = mots(window); Object.assign(L, { titre() {}, picto: () => new Elt('canvas'), ciel: () => () => {} });
let reveil = () => {}, rendu = 0;
const fetch = async (adresse, o) => {                          // le serveur : il garde un réglage, et rend l'état quand il a changé
  if (adresse === '/api/agir') { const x = JSON.parse(o.body); demandes.push(x); if (x.action === 'regler') { E.reglages[x.cle] = x.valeur; E.version++; reveil(); } return { ok: true, json: async () => ({}) }; }
  if (rendu === E.version) await new Promise((ok) => { reveil = ok; }); rendu = E.version; return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(E)) }; };
new Function('window', 'document', 'sessionStorage', 'location', 'history', 'fetch', 'addEventListener', 'setInterval', 'screen', require('fs').readFileSync(page, 'utf8'))(window, document, { getItem: () => 'x', setItem() {} }, { search: '' }, {}, fetch, () => {}, () => {}, {});
const attendre = async () => { for (let i = 0; i < 20; i++) await new Promise(setImmediate); };
const photo = () => ({ lang: document.documentElement.lang, don: $('don-valeur').textContent, phrase: $('phrase').textContent, titre: $('ouvrir-reglages').textContent, coches: $('sujet-liste').tous().filter((x) => x.checked).length, ouvert: ['reglages', 'communaute', 'envoi', 'reseau'].filter((x) => $(x).open),
  textes: Object.keys(ids).sort().map((k) => ids[k]).flatMap((x) => [x, ...x.tous()]).flatMap((x) => [...x.l.filter((y) => !(y instanceof Elt)), x.attr['aria-label'], x.attr['aria-valuetext'], x.attr['data-mot'], x.title, x.placeholder]).filter(Boolean).map(String) });
const langue = (mot) => $('reglages').tous().find((x) => x.nom === 'label' && x.textContent === mot).children[0];
(async () => { const r = {}; await attendre(); r.accueil = photo();
  $('curseur').value = 40 + 12; $('curseur').suit.input(); $('resoudre').onclick(); const c = $('sujet-liste').tous().find((x) => x.nom === 'input'); if (c) { c.checked = true; c.onchange(); }
  $('ouvrir-reglages').onclick(); $('ouvrir-communaute').onclick(); if (cas.envoi) { $('puce-github').onclick(); $('ligne-github').tous().find((x) => x.nom === 'button' && x.textContent === L.mots.envoi.voir).onclick(); } if (cas.reseau) $('s-reseau').onclick(); await attendre(); r.ouvert = photo();
  r.coche = ['auto', 'fr', 'en'].filter((v) => langue(L.mots.reg.langues[v]).checked);
  langue(L.mots.reg.langues[cas.choix]).onchange(); await attendre(); r.apres = photo(); r.demande = demandes.filter((x) => x.action === 'regler');
  langue(L.mots.reg.langues.auto).onchange(); await attendre(); r.auto = photo(); console.log(JSON.stringify(r)); })();
"""


def etat(L, **plus):
    """Un état complet, tel que le serveur le donnerait à un agent prêt : ce qui vient d'ailleurs (titres, noms) n'a pas de langue."""
    E = json.loads(L.attendre(0))
    question = {'id': 'prob-0123456789', 'titre': 'X'}
    E['agent'] = {'phase': 'trouve', 'cle': 'claude', 'nom': 'Claude Code', 'version': '2.1', 'famille': 'officiel', 'connecte': True, 'mode': 'abonnement', 'offre': 'max', 'argent': 'oui', 'modeles': [], 'casses': [], 'dossier': 'agents', 'choix': [{'cle': 'claude', 'nom': 'Claude Code', 'famille': 'officiel'}]}
    E['limites'] = {'phase': 'lu', 'fenetres': [{'genre': 'semaine', 'pris': 40, 'fin': 1798290300}, {'genre': 'cinq_heures', 'pris': 10, 'fin': 1798210000}], 'silence': None}
    E.update(don={'sessions': 2, 'jetons': 3000000, 'calage': {'claude': {'offre': 'max', 'par_point': 400000}}, 'couts': {'a': 500000}}, wiki={'sujets': [question, dict(question, id='prob-1111111111')]}, preuves=True, github={'phase': 'relie', 'compte': 'x'})
    E['sites'] = {'liste': [{'site': 'x.org', 'raison': 'X', 'quand': 1798203900, 'fin': None}], 'faute': 'compte des requêtes occupé par un autre programme', 'site': 'x.org', 'reste': None, 'code': 'occupe', 'mots': []}
    E['maj'] = {'phase': 'refus', 'code': 'refuse', 'du': 1798203900, 'phrases': ['ta branche « main » a ses propres commits ; les mettre dans une autre branche, puis relancer'], 'raisons': [{'code': 'commits', 'mots': ['main']}], 'detail': ''}
    pas = {'entre': ['2026-12-24', None], 'admis': False, 'id': 'prob-0123456789', 'titre': 'X', 'avant': False, 'controlee': True, 'suite': [{'qui': {'toi': True, 'nom': 'x'}, 'mots': ['question', 'démenti cherché']}, {'qui': None, 'mots': ['lot relu']}]}
    compte = {'toi': True, 'nom': 'x', 'part': False, 'tout': [1, 2, 0, 9], 'mois': [1, 0, 0, 2], 'rang': [1, 1], 'entre': ['2026-12-25', 1798200000]}
    E['communaute'] = {'phase': 'pret', 'depuis': 1798203900, 'utile': {'quoi': 'dementi', 'combien': 1, 'travail': 'chercher', 'metier': 'dementi'}, 'chemin': [67, 12, 0, 0], 'porte': 'on n\'a pas encore mesuré combien d\'idées déjà faites le contrôle laisse passer', 'porte_code': {'code': 'pas_mesure', 'mots': []},
                       'voix': [{'id': 'prob-0123456789', 'titre': None, 'cases': [True, False, False, False], 'attend': 'avis'}], 'autres': 2, 'visite': {'acceptes': 1, 'controlees': 2, 'refaits': 1, 'reponses': 3},
                       'tableau': {'colonnes': ['réponses', 'démentis', 'sujets', 'contrôles'], 'barres': [0, 1, 2], 'comptes': [compte, dict(compte, toi=False, nom=None, part=True)], 'collaborent': {'mois': 2, 'semaine': 1}, 'semaine': 3, 'jusqu_au': '2026-12-24', 'autres': 1, 'une_voix': 1, 'relais': [pas]}}
    E['actifs'] = {'nombre': 100, 'genre': 'plus', 'lu': 1798200000, 'vieux': True}
    E['envoi'] = {'phase': 'pret', 'faute': None, 'colis': [{'nom': 'colis-0', 'titre': 'Wiki : X', 'textes': ['X', 'X'], 'fichiers': [['x.md', 12]], 'adresse': None}], 'restent': [{'id': 'prob-1', 'pourquoi': 'aucune base n\'a répondu', 'code': 'bases', 'mots': []}]}
    E['reglages']['depot'] = 'x/x'
    return dict(E, **plus)


def ecran(E, navigateur='en-US', choix='fr', **k):
    return node(ECRAN, os.path.join(PAGE, 'lanceur.js'), json.dumps(dict(k, E=E, navigateur=navigateur, choix=choix)))


@avec_node
def test_l_ecran_entier_suit_la_langue_sans_rien_perdre(tmp_path):
    """L'accueil, PARAMÈTRES et la Communauté ouverts, en anglais : aucun mot français. Puis « Français » : tout change d'un coup, « lang » aussi, sans recharger ; le don réglé, le sujet coché et les fenêtres ouvertes restent."""
    r = ecran(etat(la.Lanceur(str(tmp_path / 'donnees'))))
    a, o, p = r['accueil'], r['ouvert'], r['apres']
    assert (a['lang'], a['titre'], a['don']) == ('en', 'SETTINGS', '5% of your week') and r['coche'] == ['auto']
    assert len(o['textes']) > 150 and {'COMMUNITY BOARD', 'the board', 'Another program is using this list. Try again in a moment.'} <= set(o['textes'])
    for x in (a, o):
        assert [t for t in x['textes'] if FRANCAIS.search(t)] == [t for t in x['textes'] if t == 'Français']
    assert r['demande'] == [{'action': 'regler', 'cle': 'langue', 'valeur': 'fr'}]
    assert (p['lang'], p['titre'], p['don']) == ('fr', 'PARAMÈTRES', '12 % de ta semaine') and o['don'] == '12% of your week' and o['coches'] == p['coches'] == 1 and o['ouvert'] == p['ouvert'] == ['reglages', 'communaute'] and p['phrase'] == 'Résoudre · 1 sujet · 12 % de ta semaine · 1 agent'
    assert len(p['textes']) == len(o['textes']) and not {'SETTINGS', 'COMMUNITY', 'START', 'CLOSE', 'the board'} & set(p['textes'])
    assert r['auto'] == o                                       # revenue à celle du navigateur : mot pour mot le même écran


@avec_node
def test_un_navigateur_francais_peut_choisir_l_anglais(tmp_path):
    r = ecran(etat(la.Lanceur(str(tmp_path / 'donnees'))), 'fr-FR', 'en')
    assert [r[x]['lang'] for x in ('accueil', 'apres', 'auto')] == ['fr', 'en', 'fr'] and r['apres']['titre'] == 'SETTINGS' and r['auto'] == r['ouvert']


SESSIONS = [{'phase': 'travaille', 'metier': 'controle', 'fait': 'page', 'sur': 'x.org', 'genre': 'part', 'valeur': 5, 'avance': 0.3}, {'phase': 'refus', 'code': 'argent', 'detail': 'X'},
            {'phase': 'finie', 'raison': 'don', 'genre': 'part', 'points': 5, 'secondes': 600, 'deposes': [{'genre': 'controle', 'titre': 'X', 'verdict': 'déjà fait', 'a_confirmer': True}]}]


@avec_node
@pytest.mark.parametrize('s', SESSIONS, ids=lambda s: s['phase'])
def test_une_session_en_anglais(tmp_path, s):
    E = etat(la.Lanceur(str(tmp_path / 'donnees')), session=dict({'titre': 'X', 'numero': 1, 'debut': 1798203000}, **s))
    r = ecran(E, choix='en')
    assert [t for t in r['ouvert']['textes'] if FRANCAIS.search(t) and t != 'Français'] == []
    assert {'travaille': 'reading a page: x.org', 'refus': 'Your agent is no longer paid the same way as before. Nothing was started.', 'finie': ' · already done, to be confirmed by another agent'}[s['phase']] in r['ouvert']['textes']


@avec_node
def test_un_envoi_en_anglais(tmp_path):
    """Le colis lui-même reste dans la langue où il sera publié ; tout ce qui l'entoure est en anglais."""
    E = etat(la.Lanceur(str(tmp_path / 'donnees')), github={'phase': 'pas_relie'})
    r = ecran(E, choix='en', envoi=True)
    assert r['ouvert']['ouvert'] == ['reglages', 'communaute', 'envoi'] and [t for t in r['ouvert']['textes'] if FRANCAIS.search(t) and t != 'Français'] == []
    assert {'prob-1: no publication database answered.', 'open GitHub', '1 stays here'} <= set(r['apres']['textes'])


Q = 'prob-0123456789'
RESEAU = {'phase': 'lu', 'lu': 1798203660, 'plein': True, 'sessions': 2, 'agents': 3, 'comptes': 2, 'attente': 0, 'metiers': {'controle': 2, 'autre': 1}, 'accord': 'oui', 'publie': True, 'manque': {'dementi': 1, 'second': 2, 'premier': 9, 'tentative': 4},
          'ici': {'compte': 12345678, 'session': 'a11ce5', 'ordinateur': 'gros', 'don': 'moyen', 'niveau': 'moyen'},
          'liste': [{'compte': 7, 'session': '9b1c22', 'numero': 3, 'metier': 'controle', 'vise': Q, 'depuis': 1798203000}, {'compte': 8, 'session': None, 'numero': None, 'metier': None, 'vise': Q, 'depuis': 1798200000}]}


@avec_node
@pytest.mark.parametrize('langue', ['en', 'fr'])
def test_le_reseau_dans_les_deux_langues(tmp_path, langue):
    """La ligne de la session et sa boîte : tout est là, dans l'ordre de reseau.py, trois attentes au plus ; en anglais, aucun mot français. Le compte de quelqu'un reste un numéro."""
    s = dict({'titre': 'X', 'numero': 4, 'debut': 1798203000, 'recu': {'quand': 1798203780, 'pages': 4, 'faute': 'clic'}}, **SESSIONS[0])
    r = ecran(etat(la.Lanceur(str(tmp_path / 'donnees')), session=s, reseau=RESEAU), choix={'en': 'fr', 'fr': 'en'}[langue], navigateur=langue, reseau=True)
    t = r['ouvert']['textes']
    assert r['ouvert']['ouvert'] == ['reglages', 'communaute', 'reseau'] and {'12345678/s-a11ce5/4', '12345678/s-a11ce5', '7/s-9b1c22/3', Q} <= set(t)
    voulu = {'en': ['2 other sessions · 3 agents · read 4 min ago', 'received from others: 4 pieces of work, 2 min ago. The rest is waiting for UPDATE.', 'account 8', 'task not given', '15 min ago', 'medium session', 'and 1 other', 'Your issue is open: others can see you.', 'There may be more: I only read the last 100 issues.',
                    '1 question is waiting for someone to try to refute it', '2 questions are waiting for a second check', '9 leads are waiting for a check'],
             'fr': ['2 autres sessions · 3 agents · lu il y a 4 min', 'reçu des autres : 4 travaux, il y a 2 min. La suite attend METTRE À JOUR.', 'compte 8', 'tâche pas précisée', 'il y a 15 min', 'session moyenne', 'et 1 autre', 'Ton ticket est ouvert : les autres te voient.', 'Il y en a peut-être d\'autres : je ne lis que les 100 derniers tickets.',
                    '1 question attend une recherche de démenti', '2 questions attendent un second contrôle', '9 pistes attendent un contrôle']}[langue]
    assert [x for x in voulu if not any(x in y for y in t)] == [] and not [x for x in t if re.match('4 (?:subjects|sujets)', x)]
    if langue == 'en':
        assert [x for x in t if FRANCAIS.search(x) and x != 'Français'] == []


def test_les_chiffres_dits_a_la_personne_sont_ceux_du_moteur():
    """L'écran et README.md disent des nombres que reseau.py décide : l'un change, l'autre doit suivre."""
    import reseau
    mots, accueil = lire(PAGE, 'mots.js'), lire(RACINE, 'README.md')
    assert 'les %d derniers tickets.' % reseau.UNE_PAGE in mots and 'the last %d issues.' % reseau.UNE_PAGE in mots
    assert 'les %d derniers tickets ouverts' % reseau.UNE_PAGE in accueil and 'the last %d open issues' % reseau.UNE_PAGE in accueil
    assert (reseau.TOUTES_LES, reseau.communaute.REPOS, reseau.GROUPER, reseau.ECART) == (300, 3600, 60, 1800) and all(x in accueil for x in ('une fois toutes les cinq minutes au plus', 'at most once every five minutes', 'une minute au moins, puis un par demi-heure au plus', 'at least a minute, then at most one every half hour'))
    assert 'et %d au plus en 24 heures depuis cet ordinateur' % reseau.PAR_JOUR in accueil and 'at most %d in 24 hours from this computer' % reseau.PAR_JOUR in accueil
    agents = reseau.session.wiki(RACINE).ESSAIM_AGENTS
    assert 'les tâches en cours de tes agents, %d au plus' % agents in accueil and 'the tasks your agents are working on, %d at most' % agents in accueil
    assert all('« %s »' % x in accueil or '"%s"' % x in accueil for x in re.findall(r"\bdire: '((?:Dire|Tell)[^']*)'", mots)) and len(re.findall(r"\bdire: '(?:Dire|Tell)", mots)) == 2


# ================================================================ ce que disent les autres outils : le code, puis la phrase anglaise
WIKI, NOUVEAUTE = ('wiki', 'outils', 'wiki.py'), ('cosmos', 'nouveaute.py')
PHRASES = [                                                    # (la table, le code, l'outil, un bout de la phrase tel qu'il l'écrit, la phrase entière, ce qu'elle a de propre)
    (envoi.RAISONS, 'connue', WIKI, "'%s, d\\'après %s ; elle s\\'arrête ici'", 'déjà connue, d\'après controle-a ; elle s\'arrête ici', ['déjà connue', 'controle-a']),
    (envoi.RAISONS, 'connue', WIKI, "'%s : %s, d\\'après %s'", Q + ' : en cours ailleurs, d\'après suivi/x/controle-a.md', ['en cours ailleurs', 'suivi/x/controle-a.md']),
    (envoi.RAISONS, 'seul_local', WIKI, 'seul un modèle local l\\\'a jugée, dans %s, et son avis ne suffit pas', 'seul un modèle local l\'a jugée, dans controle-a, et son avis ne suffit pas à l\'écarter : un agent d\'un autre genre doit la contrôler aussi, « wiki.py prendre controle --agent NOM --vise %s »' % Q, ['controle-a', 'wiki.py prendre controle --agent NOM --vise ' + Q]),
    (envoi.RAISONS, 'pas_controlee', WIKI, 'pas encore contrôlée ; « wiki.py prendre controle', 'pas encore contrôlée ; « wiki.py prendre controle --agent NOM --vise %s »' % Q, ['wiki.py prendre controle --agent NOM --vise ' + Q]),
    (envoi.RAISONS, 'verdict', WIKI, "'verdict « %s »'", 'verdict « non contrôlable »', ['non contrôlable']),
    (envoi.RAISONS, 'autre_question', WIKI, 'il ne porte pas sur la question écrite dans la page', 'il ne porte pas sur la question écrite dans la page, en français et en anglais', []),
    (envoi.RAISONS, 'large', WIKI, 'la question est trop large, des travaux proches existent : la resserrer', 'la question est trop large, des travaux proches existent : la resserrer, « wiki.py nouvelle --modele --resserre %s »' % Q, ['wiki.py nouvelle --modele --resserre ' + Q]),
    (envoi.RAISONS, 'bases', WIKI, "'aucune base n\\'a répondu'", 'aucune base n\'a répondu', []),
    (envoi.RAISONS, 'web', WIKI, 'il manque ta propre recherche sur le web', 'il manque ta propre recherche sur le web (« recherche web propre : oui », et le moteur dans « Sources interrogées »)', []),
    (envoi.RAISONS, 'familles', WIKI, 'il manque la ligne « familles cherchées : … »', 'il manque la ligne « familles cherchées : … » dans « Sources interrogées »', []),
    (envoi.RAISONS, 'pas_cherche', WIKI, "'pas encore cherché : '", 'pas encore cherché : rapports, brevets, web ouvert', ['rapports, brevets, web ouvert']),
    (envoi.RAISONS, 'preuve', WIKI, 'il manque la preuve : redéposer', 'il manque la preuve : redéposer avec « --preuve »', []),
    (envoi.RAISONS, 'perimee', WIKI, 'sa date « à refaire le » est passée', 'sa date « à refaire le » est passée', []),
    (envoi.RAISONS, 'place', WIKI, 'sa relecture ne tient pas dans un ticket', 'sa relecture ne tient pas dans un ticket avec les pages qu\'elle garde. Dépose d\'abord les pages', []),
    (envoi.RAISONS, 'en_faute', WIKI, 'pas prêt, %s en faute sur ta machine : %s ; ', 'pas prêt, 2 fichiers en faute sur ta machine : a.md, b.md ; « wiki.py verifier » dit quoi corriger', ['a.md, b.md']),
    (envoi.RAISONS, 'voix', WIKI, 'pas prêt, le dépôt le refuserait', 'pas prêt, le dépôt le refuserait. Un compte n\'a qu\'une voix par sujet, même avec plusieurs agents', []),
    (envoi.RAISONS, 'trop_gros', WIKI, "'%s : %s ; alléger ce qui est joint'", 'colis trop gros : 200000 signes, deux fois 60000 au plus ; alléger ce qui est joint', []),
    (envoi.RAISONS, 'bientot', WIKI, '%s : deux contrôles, une relecture et une recherche de démenti concordent', Q + ' : deux contrôles, une relecture et une recherche de démenti concordent, un compte de confiance a refait la recherche', []),
    (envoi.RAISONS, 'suspendu', WIKI, '%s : sujet suspendu, un contrôle dit', Q + ' : sujet suspendu, un contrôle dit qu\'une publication répond déjà ; un autre agent doit d\'abord l\'ouvrir : « wiki.py prendre rejeu --agent NOM --vise controle-a »', ['wiki.py prendre rejeu --agent NOM --vise controle-a']),
    (envoi.RAISONS, 'a_refaire', WIKI, '%s : pas encore un sujet du wiki ; %s', Q + ' : pas encore un sujet du wiki ; tout est là, sauf la recherche refaite de zéro par un compte de confiance', []),
    (envoi.RAISONS, 'pas_sujet', WIKI, '%s : pas un sujet du wiki, %s', Q + ' : pas un sujet du wiki, personne n\'a fini de vérifier : « wiki.py prendre controle --agent NOM --vise %s »' % Q, ['wiki.py prendre controle --agent NOM --vise ' + Q]),
    (maj.RAISONS, 'branche', WIKI, 'se placer d\\\'abord sur la branche « %s » (git switch %s)', 'se placer d\'abord sur la branche « registre » (git switch --no-track -c registre origin/registre)', ['registre', 'git switch --no-track -c registre origin/registre']),
    (maj.RAISONS, 'registre', WIKI, 'la branche « %s » ne devrait porter que des travaux, et elle change %s : %s. Le dire', 'la branche « registre » ne devrait porter que des travaux, et elle change 2 autres fichiers : a.py, b.py. Le dire à qui tient le dépôt', ['registre', 'a.py, b.py']),
    (maj.RAISONS, 'recule', WIKI, 'la branche « %s » ramène le cosmos à un état plus ancien', 'la branche « registre » ramène le cosmos à un état plus ancien que le tien', ['registre']),
    (maj.RAISONS, 'courte', WIKI, 'ta copie ne garde que la fin de l\\\'histoire du dépôt : « git fetch --unshallow %s »', 'ta copie ne garde que la fin de l\'histoire du dépôt : « git fetch --unshallow origin », puis relancer', ['git fetch --unshallow origin']),
    (maj.RAISONS, 'etrangere', WIKI, 'ta copie et le dépôt « %s » n\\\'ont aucun passé commun', 'ta copie et le dépôt « origin » n\'ont aucun passé commun : ce n\'est pas une copie de ce dépôt-là', ['origin']),
    (maj.RAISONS, 'commits', WIKI, 'ta branche « %s » a ses propres commits', 'ta branche « main » a ses propres commits ; les mettre dans une autre branche, puis relancer', ['main']),
    (maj.RAISONS, 'fichier', WIKI, '%s : changé ici et là-bas ; mettre ta version de côté', 'wiki/README.md : changé ici et là-bas ; mettre ta version de côté, puis relancer', ['wiki/README.md']),
    (maj.RAISONS, 'autre_maj', ('cosmos', 'lanceur', 'maj.py'), 'une autre mise à jour est en cours', 'une autre mise à jour est en cours', []),
    (communaute.PORTE, 'pas_mesure', WIKI, 'on n\\\'a pas encore mesuré combien d\\\'idées déjà faites', 'on n\'a pas encore mesuré combien d\'idées déjà faites le contrôle laisse passer', []),
    (communaute.PORTE, 'laisse', WIKI, 'le contrôle laisse encore passer %s%s%s', 'le contrôle laisse encore passer 9 idées déjà faites sur 40, mesuré le 23/12/2026 (intervalle à 95 % : 10,8 % à 38,5 %)', ['9', '40', '23/12/2026', '10,8 % à 38,5 %']),
    (communaute.PORTE, 'laisse', WIKI, 'le contrôle laisse encore passer %s%s%s', 'le contrôle laisse encore passer 1 idée déjà faite sur 4', ['1', '4', None, None]),
    (la.FAUTES_SITES, 'pas_ferme', NOUVEAUTE, '%s n\\\'est pas fermé sur la parole d\\\'un agent', 'x.org n\'est pas fermé sur la parole d\'un agent. Rien n\'a été changé.', ['x.org']),
    (la.FAUTES_SITES, 'occupe', NOUVEAUTE, 'compte des requêtes occupé', 'compte des requêtes occupé par un autre programme', []),
    (la.FAUTES_SITES, 'occupe', NOUVEAUTE, 'ne peut pas être verrouillé', 'pas demandé : …/x.json ne peut pas être verrouillé (OSError)', []),
    (la.FAUTES_SITES, 'abimee', NOUVEAUTE, 'fichier commun illisible (%s). Une personne doit le réparer : %s', 'pas demandé : fichier commun illisible (ValueError). Une personne doit le réparer : …/x.json', ['…/x.json']),
]


@pytest.mark.parametrize('table, code, outil, bout, phrase, propre', PHRASES, ids=['%d-%s' % (i, x[1]) for i, x in enumerate(PHRASES)])
def test_chaque_phrase_des_outils_a_son_code(table, code, outil, bout, phrase, propre):
    """Le bout est cherché dans le programme lui-même : si la phrase y change un jour, c'est ici que ça se voit, et pas sur l'écran de quelqu'un."""
    assert bout in lire(RACINE, *outil) and conduite.code_de(phrase, table) == {'code': code, 'mots': propre}


def test_une_phrase_inconnue_n_a_pas_de_code():
    assert all(conduite.code_de(x, t) == {} for t in (envoi.RAISONS, maj.RAISONS, communaute.PORTE, la.FAUTES_SITES) for x in ('', 'une phrase que personne n\'a prévue', 'non'))
    assert {x[1] for x in PHRASES} == {c for t in (envoi.RAISONS, maj.RAISONS, communaute.PORTE, la.FAUTES_SITES) for c, _ in t}      # chaque code des tables est essayé


@avec_node
def test_chaque_code_se_dit_en_anglais_et_le_francais_reste_la_phrase_de_l_outil():
    cas = [['maj' if t is maj.RAISONS else 'porte' if t is communaute.PORTE else 'site' if t is la.FAUTES_SITES else 'reste', dict(conduite.code_de(p, t), phrase=p)] for t, _, _, _, p, _ in PHRASES]
    cas += [['reste', {'code': 'retouche', 'mots': ['brouillon/x.md'], 'phrase': 'Y'}], ['reste', {'code': 'calcul', 'mots': [], 'phrase': 'Y'}], ['site', {'code': 'ecrire', 'mots': [], 'phrase': 'Y'}]]
    fr, en = node("""const { fr, en } = mots().langues, cas = JSON.parse(process.argv[2]), dit = (o) => cas.map(([quoi, x]) => (quoi === 'maj' ? o.outil.maj(x.phrase, x) : quoi === 'porte' ? o.outil.porte({ porte: x.phrase, porte_code: x }) : quoi === 'site' ? o.outil.site({ faute: x.phrase, ...x }) : o.outil.reste({ pourquoi: x.phrase, ...x })));
        console.log(JSON.stringify([dit(fr), dit(en)]));""", json.dumps(cas))
    assert fr == [x['phrase'] for _, x in cas]
    commande = re.compile(r'"(?:wiki\.py|git) [^"]*"|suivi/\S+|brouillon')      # une commande se recopie : elle n'a pas de langue
    assert [x for x in en if FRANCAIS.search(commande.sub('', x)) or re.search('undefined|null|The tool says', x)] == [] and all(len(x) > 20 for x in en)
    dits = dict(zip([p[4] for p in PHRASES], en))
    assert dits['le contrôle laisse encore passer 9 idées déjà faites sur 40, mesuré le 23/12/2026 (intervalle à 95 % : 10,8 % à 38,5 %)'] == 'the check still lets 9 out of 40 ideas already done slip through, measured on 23 Dec (95% interval: 10.8% to 38.5%)'
    assert dits['pas encore cherché : rapports, brevets, web ouvert'] == 'not searched yet: reports, patents, the open web.' and dits[PHRASES[2][4]].endswith('must check it too: "wiki.py prendre controle --agent NOM --vise %s".' % Q)


def test_les_pannes_du_modele_local_ont_un_code(serveur):
    """Celles de l'examen, les seules que l'écran montre comme une phrase ; les trois autres vont dans le détail technique d'une session."""
    for comportement, k, code in (('lent', {'attente': 0.5}, 'lent'), ('bavard', {}, 'formulaire')):
        with pytest.raises(local.Panne) as e:
            local.epreuve(serveur(comportement).server_port, 'essai-petit', **k)
        assert e.value.code == code
    sources = lire(LANCEUR, 'local.py') + lire(LANCEUR, 'lanceur.py')
    assert sorted(re.findall(r"Panne\((?:'(?:[^'\\]|\\.)*')(?: % \(code, dit\))?, '(\w+)'", sources)) == ['autre', 'autre', 'change', 'formulaire', 'lent', 'muet', 'refuse']
    assert [x[:20] for x in re.findall(r"Panne\('((?:[^'\\]|\\.)*)'(?! % \(code, dit\)|, ')", sources)] == ['Ce modèle n\\\'arrive ', 'La recherche en lign', 'Le wiki a refusé la ']


# ================================================================ avant que la page s'ouvre : les deux langues
def test_le_premier_demarrage_parle_les_deux_langues():
    """Là, on ne connaît pas encore la langue de la personne."""
    ps, cmd, sh = lire(LANCEUR, 'demarrer.ps1'), lire(RACINE, 'Cosmos.cmd'), lire(RACINE, 'cosmos.sh')
    appels = re.findall(r'(?:catch \{ |\{ |^  )Stop-Ici (.+)', ps, re.M)
    deux = re.compile(r"""("(?:[^"`]|`.)*"|'[^']*') ("(?:[^"`]|`.)*"|'[^']*')""")
    assert len(appels) == 7 and all(deux.match(x) and not FRANCAIS.search(deux.match(x)[2].strip('"\'')) for x in appels)
    assert all(x in ps for x in ('Press Enter to continue', 'Press Enter to close', 'Python is missing: 13 MB, from python.org', 'The python folder was incomplete'))
    assert all(x in cmd for x in ('Extraire tout', 'Extract All', 'n\'a pas permis ce premier lancement', 'did not allow this first start')) and 'Python 3.9 or later is missing' in sh


@pytest.mark.skipif(sys.platform != 'win32', reason='la boîte est celle de Windows')
def test_la_boite_garde_son_conseil_en_anglais(tmp_path):
    """La boîte cache les chemins, et ce qui les suit sur la ligne : le conseil anglais vient avant."""
    (tmp_path / 'fichier').write_text('')
    r = subprocess.run([sys.executable, '-B', os.path.join(LANCEUR, 'lanceur.py'), '--sans-fenetre', '--donnees', str(tmp_path / 'fichier' / 'd')], capture_output=True, timeout=30, env=dict(os.environ, PYTHONIOENCODING='utf-8'), creationflags=subprocess.CREATE_NO_WINDOW)
    dit = r.stderr.decode('utf-8')
    assert r.returncode == 1 and dit.startswith('Impossible d\'écrire dans ') and la.edition.sans_chemin(dit).strip().endswith('\nGive another folder with --donnees, then start again. Cannot write to …')

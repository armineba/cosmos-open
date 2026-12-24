# -*- coding: utf-8 -*-
"""Le ciel d'une édition : ce que la page de la carte (cosmos/index.html, inchangée) demande sous « tuiles/ », fabriqué à partir
de l'édition elle-même. Pas de tuiles à télécharger, pas de carte à part : un seul cosmos.

Les formats sont ceux de cosmos/tuiles.py et de cosmos/couches.js. Les points sont en mémoire ; les titres sont lus à la demande.
Python seul, sans numpy. Jusqu'à POINTS_MAX publications, elles y sont toutes. Au-delà, le ciel se dessine avec la petite base : les 200 000
publications de « echantillon » ; la page dit « extrait », de combien et sur combien. Leur titre se lit au rang que donne « echantillon_rangs » ;
une édition qui n'a pas cette table donne des points sans titre, et la page le dit. Les noms des régions viennent de « etiquettes.json », la liste de
la carte complète, rangée dans l'édition. Sans elle, seuls les champs ont un nom, à la place moyenne des groupes : 6 degrés d'écart au pire, sur
la vraie édition ; un thème pouvait tomber à 79. Une édition qui n'a pas de quoi dessiner donne Refus('ciel_absent') : la carte s'ouvre sur les
seuls sujets du wiki.
"""
import json
import math
import struct
from array import array

from edition import Refus, propre

N_FACE, N_COUCHES, BASE = 32, 16, 16                           # découpage de l'espace : les mêmes nombres que cosmos/espace.js
POINTS_MAX = 400_000                                           # publications d'une édition montrée tout entière
ECHANTILLON_MAX = 400_000
TITRE_LU = 6000                                                # signes lus d'un titre : ce qui suit ne serait pas montré, et découper 30 Mo de mots prendrait 600 Mo de mémoire
RETOURNE = {0x202d: None, 0x202e: None}                        # les deux signes qui forcent le sens de l'écriture : « gro.elpmexe » se lirait « exemple.org »
FENTE = 2048                                                   # octets réservés à chaque texte : sa place se calcule, il est lu à la demande
NOMS = {'themes', 'pieces', 'pieces_octets'}                   # les tables sans lesquelles rien n'a de nom
PETITE_BASE = {'echantillon', 'echantillon_directions', 'groupes', 'groupes_directions'}      # de quoi dessiner sans rien lire de loin
PIECE_MAX = 4_000_000                                          # octets d'un petit fichier .json : la borne de FORMAT.md
NOMS_MAX, NOM_MAX = 20_000, 200                                # noms posés sur la carte, et signes de chacun ; la vraie carte en a 4 702
SANS_TITRE, PEU_DE_NOMS = 'Points sans titre avec cette édition', 'Seuls les noms des grands champs sont posés.'
VIGNETTE = 1400                                                # points de la petite image de l'accueil
TYPES = ['article', 'dataset', 'other', 'book-chapter', 'dissertation', 'conference-paper', 'book', 'paratext', 'preprint', 'conference-abstract',
         'report', 'reference-entry', 'book-review', 'libguides', 'peer-review', 'editorial', 'review', 'erratum', 'letter',
         'supplementary-materials', 'standard', 'software', 'retraction', 'data-paper', 'software-paper']      # l'ordre de TYPES_OA (cosmos/carte.py)


def cellule(x, y, z, d):
    """Le numéro de cellule d'une direction et d'une distance (entre 0 et 1) : le calcul de C.cellule (espace.js)."""
    a = (abs(x), abs(y), abs(z))
    axe = a.index(max(a))
    v = (x, y, z)
    p, q = ((1, 2), (0, 2), (0, 1))[axe]
    m = max(a[axe], 1e-9)
    case = lambda t: min(N_FACE - 1, max(0, int((math.atan(t / m) * (4 / math.pi) + 1) * 0.5 * N_FACE)))
    face = axe * 2 + (v[axe] < 0)
    return ((face * N_FACE + case(v[p])) * N_FACE + case(v[q])) * N_COUCHES + min(N_COUCHES - 1, int(d * N_COUCHES))


def nommer(x):
    """Un nom de l'édition, tel qu'on le montre. Sans borne, un seul nom ferait monter un Go."""
    return ''.join(c for c in str(x or '')[:NOM_MAX] if c.isprintable())


def en_json(o):
    return json.dumps(o, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


class Ciel:
    """fichiers : {nom sous tuiles/ : octets} ; n : combien de points ; texte(k) : le texte du k-ième ; vignette : quelques points pour l'accueil."""

    @propre
    def __init__(self, lecteur, reglages):
        self.lecteur, self.reglages = lecteur, reglages
        tout, la = lecteur.tables['publications'].nombre, lecteur.tables.keys()
        entier = tout <= POINTS_MAX and {'directions', 'reperes'} <= la
        if not NOMS <= la or not entier and not PETITE_BASE <= la:
            raise Refus('ciel_absent')
        self.themes = self._themes()
        axes, d, cat, an, type_, ex, num, par, lieux = self._tous() if entier else self._echantillon(tout)
        noms = self._noms()
        fin = [PEU_DE_NOMS] * (noms is None) + [SANS_TITRE + '.'] * (not self.rangs)
        self.n, self.d, self.cat = len(d), d, cat
        ou = [cellule(axes[3 * i], axes[3 * i + 1], axes[3 * i + 2], d[i] / 65535) for i in range(self.n)]
        self.ordre = sorted(range(self.n), key=lambda i: (ou[i], i * 2654435761 & 0xffffffff))      # dans une cellule : au hasard, toujours le même
        points = bytearray(16 * self.n)
        for k, i in enumerate(self.ordre):
            struct.pack_into('<hhhHIBBBB', points, 16 * k, axes[3 * i], axes[3 * i + 1], axes[3 * i + 2], d[i], num[i] & 0xffffffff,
                             cat[i] | (num[i] >> 32 & 31) << 3, type_[i], an[i], min(255, round(8 * math.log2(max(1, ex[i])))))
        cellules, base, places, k = [], [], array('I'), 0
        while k < self.n:
            c, z = ou[self.ordre[k]], k
            while z < self.n and ou[self.ordre[z]] == c:
                z += 1
            cellules.append([c, z - k, k * FENTE])
            base.append(points[16 * k:16 * min(z, k + BASE)])
            places.extend(range(0, (z - k + 1) * FENTE, FENTE))
            k = z
        nom = 'Publications'
        infos = {'n': tout, 'base': BASE, 'n_face': N_FACE, 'n_couches': N_COUCHES, 'octets': 16, 'code': 0, 'par_constellation': par, 'nom': nom,
                 'champs': ['titre', 'theme', 'citations', 'numero'], 'types': TYPES, 'themes': self.themes, 'couche': 'oa', 'cellules': cellules}
        extrait = {} if entier else {'extrait': {'points': self.n, 'sur': tout, 'fin': ' '.join(fin)}}
        self.fichiers = {'carte.json': en_json(dict(commun(reglages), couches=[{'cle': 'oa', 'nom': nom, 'n': tout, 'par_constellation': par, 'code': 0}], **extrait)),
                         'oa/cellules.json': en_json(infos), 'oa/base.bin': b''.join(base), 'oa/points.bin': bytes(points),
                         'oa/textes_idx.bin': struct.pack('<%dI' % len(places), *places), 'etiquettes.json': en_json(self._etiquettes(lieux, 3 if entier else 1) if noms is None else noms),
                         'centres.json': en_json({'entrees': []})}
        pas = max(1, self.n // VIGNETTE)
        self.vignette = [[axes[3 * i + j] >> 8 for j in range(3)] + [d[i] >> 8, cat[i]] for i in range(0, self.n, pas)]

    def _tous(self):
        """Toutes les publications : leurs colonnes, combien par constellation, et de quoi placer les noms."""
        lire = self.lecteur.colonnes
        axes, r, pub, num = array('h', lire('directions')['axe'].tobytes()), lire('reperes'), lire('publications'), lire('numeros')['numero']
        n, d, cat, theme = len(num), r['d'], r['cat'], r['theme']
        self.rangs, par = range(n), [0] * 8
        if not len(axes) == 3 * n == 3 * len(d) == 3 * len(pub['annee']):
            raise Refus('illisible', 'les colonnes du ciel n\'ont pas la même longueur')
        self._dans_les_listes(cat, theme)
        for x in cat:
            par[x] += 1
        an = [a - 1870 if 0 < a - 1870 < 256 else 0 for a in pub['annee']]
        return axes, d, cat, an, r['type'], r['exemplaires'], num, par, ((theme[i], axes[3 * i:3 * i + 3], d[i], 1, ((cat[i], 1),)) for i in range(n))

    def _echantillon(self, tout):
        """Ce que la petite base suffit à montrer d'une grande édition. Le type et le numéro de chaque point n'y sont pas : le premier manque, le second se lit avec son titre."""
        lire = self.lecteur.colonnes
        if self.lecteur.tables['echantillon'].nombre > min(tout, ECHANTILLON_MAX):
            raise Refus('illisible', 'échantillon trop grand')
        e, axes = lire('echantillon'), array('h', lire('echantillon_directions')['axe'].tobytes())
        g, sens = lire('groupes'), array('h', lire('groupes_directions')['axe'].tobytes())
        m, nombres = len(e['d']), [g['cat%d' % j] for j in range(8)]
        self.rangs = lire('echantillon_rangs')['rang'] if 'echantillon_rangs' in self.lecteur.tables else None
        if not (len(axes) == 3 * m and len(sens) == 3 * len(g['n']) and (self.rangs is None or len(self.rangs) == m)):
            raise Refus('illisible', 'les colonnes du ciel n\'ont pas la même longueur')
        self._dans_les_listes(e['cat'], g['theme'])
        if max(g['d'], default=0) > 65535 or max(sum(g['n']), sum(map(sum, nombres))) > tout:
            raise Refus('illisible', 'des groupes plus loin, ou plus peuplés, que l\'édition')
        if self.rangs and max(self.rangs) >= tout:
            raise Refus('illisible', 'un point de l\'échantillon hors des publications')
        return (axes, e['d'], e['cat'], e['an'], b'\xff' * m, b'\1' * m, array('Q', bytes(8 * m)), [sum(x) for x in nombres],
                ((g['theme'][i], sens[3 * i:3 * i + 3], g['d'][i], g['n'][i], [(j, x[i]) for j, x in enumerate(nombres) if x[i]]) for i in range(len(g['n']))))

    def _dans_les_listes(self, cat, theme):
        if max(cat, default=0) > 7 or max(theme, default=0) >= len(self.themes):
            raise Refus('illisible', 'une constellation ou un thème hors de sa liste')

    def _piece(self, voulue):
        """Un des petits fichiers .json rangés tels quels dans l'édition, ou None. Seuls ses blocs sont lus : à eux tous, ces fichiers font 65 Mo dans une grande édition."""
        p, a, par = self.lecteur.colonnes('pieces'), 0, self.lecteur.tables['pieces_octets'].par_bloc
        for nom, taille in zip(p['nom'], p['octets']):
            if nom == voulue:
                if taille > PIECE_MAX:
                    raise Refus('illisible', 'pièce trop grosse')
                b = a // par
                return json.loads(b''.join(self.lecteur.bloc('pieces_octets', x)[0].tobytes() for x in range(b, -(-(a + taille) // par)))[a - b * par:][:taille].decode('utf-8'))
            a += taille

    def _themes(self):
        """Le nom de chaque thème, dans l'ordre de la carte ; le rang 0 : aucun."""
        noms = self._piece(b'themes.json')
        if len(noms['ids']) > NOMS_MAX:
            raise Refus('illisible', 'trop de thèmes')
        self.cles = [str(x or '') for x in noms['ids']]
        return [nommer(x) for x in noms['noms']]

    def _noms(self):
        """Les noms des régions, à leur vraie place : la carte complète les a calculés sur toutes les publications. None : cette édition n'en a pas la liste."""
        l = self._piece(b'etiquettes.json')
        if l is None:
            return None
        juste = lambda e: e['niveau'] in (0, 1, 2) and e['cat'] in range(8) and type(e['n']) is int and 0 < e['n'] < 1 << 40 and 0 <= e['d'] <= 1 and len(e['dir']) == 3 and all(-1 <= v <= 1 for v in e['dir'])
        if len(l) > NOMS_MAX or not all(map(juste, l)):
            raise Refus('illisible', 'la liste des noms de la carte')
        return [{'nom': nommer(e['nom']), **{k: e[k] for k in ('niveau', 'dir', 'd', 'n', 'cat')}} for e in l if e['nom']]

    def _etiquettes(self, places, niveaux):
        """Les noms posés sur la carte, à la place moyenne de leurs publications (0 : champ, 1 : sous-champ, 2 : thème) ; niveaux : combien de ces trois-là.
        places : (thème, direction, distance, combien de publications, [(constellation, combien)]), une par publication ou une par groupe."""
        t = self.lecteur.colonnes('themes')
        dit = lambda c, i: nommer((t[c][i] or b'')[:4 * NOM_MAX].decode('utf-8', 'ignore'))
        parent = {dit('cle', i): (dit('champ', i), dit('sous_champ', i)) for i in range(len(t['cle']))}
        groupes = {}
        for th, sens, d, n, cats in places:
            if th:
                champ, sous = parent.get(self.cles[th], ('', ''))
                for niveau, nom in ((0, champ), (1, sous), (2, self.themes[th]))[:niveaux]:
                    if nom:
                        s = groupes.setdefault((niveau, nom), [0, 0, 0, 0, 0, [0] * 8])
                        for j, v in enumerate((*sens, d, 1)):
                            s[j] += v * n
                        for c, combien in cats:
                            s[5][c] += combien
        sortie = []
        for (niveau, nom), (x, y, z, dd, n, par) in groupes.items():
            if not n:                                          # un groupe vide : une place moyenne de rien
                continue
            norme = math.hypot(x, y, z) or 1
            sortie.append({'nom': self.reglages.get('champs_francais', {}).get(nom, nom), 'niveau': niveau, 'n': n, 'd': round(dd / n / 65535, 4),
                           'dir': [round(v / norme, 4) for v in (x, y, z)], 'cat': par.index(max(par))})
        return sorted(sortie, key=lambda e: (e['niveau'], -e['n']))

    @propre
    def texte(self, k):
        """Le texte du k-ième point, dans sa place de FENTE octets : titre, thème, citations, numéro, puis du vide dans un champ que la page ignore."""
        i = self.ordre[k]
        if self.rangs is None:
            return (SANS_TITRE + '\t\t\t\t').encode('utf-8').ljust(FENTE)
        rang, L = self.rangs[i], self.lecteur
        L.annoncer([(x, rang // L.tables[x].par_bloc) for x in ('reperes', 'titres', 'publications', 'numeros')])      # un seul aller-retour
        r = L.ligne('reperes', rang)
        if (r['d'], r['cat']) != (self.d[i], self.cat[i]) or r['theme'] >= len(self.themes):
            raise Refus('illisible', 'un point du ciel n\'est pas à la place de sa publication')
        titre = ' '.join(L.texte('titres', rang)[:TITRE_LU].translate(RETOURNE).split()).encode('utf-8')[:1500].decode('utf-8', 'ignore')
        return ('%s\t%d\t%d\t%d\t' % (titre, r['theme'], L.ligne('publications', rang)['cites'], L.ligne('numeros', rang)['numero'])).encode('utf-8').ljust(FENTE)


def commun(reglages):
    """Le début de carte.json, avec ou sans publications."""
    return dict({k: reglages[k] for k in ('titre', 'sous_titre', 'aplatissement', 'constellations')}, centre=reglages['centre']['nom'],
                mesures={}, doublons={}, echelle=[], centres=False)


def ciel_vide(reglages):
    """carte.json quand l'édition ne peut pas donner son ciel : la page montre alors les domaines et les sujets du wiki."""
    return {'carte.json': en_json(dict(commun(reglages), couches=[], vide=True))}

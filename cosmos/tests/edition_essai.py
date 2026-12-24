# -*- coding: utf-8 -*-
"""Deux éditions du cosmos pour les essais.

Edition() : un dossier de petits fichiers nommés 0, 1, 2… Le 0, la racine, donne l'empreinte de chacun des autres : son empreinte engage donc toute l'édition.
La vraie forme d'une édition n'est pas celle-ci. ranger(tables) : la vraie (cosmos/FORMAT.md, version 2), faite en mémoire.

    python cosmos/tests/edition_essai.py               # refait donnees/edition/ : un graphe de 2 000 points et 16 000 liens, toujours le même

1 : où commence la liste de chaque point (2 001 entiers de 32 bits) ; 2 : les voisins, rangés, liste après liste (entiers de 32 bits)."""
import hashlib
import itertools
import os
import re
import struct
import zlib

DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'donnees', 'edition')


class Edition:
    """L'hôte le plus simple : ce que pont.py attend, sans contrôle ni cache."""

    def __init__(self, dossier=DOSSIER, fichiers=None):
        self.fichiers = fichiers or {}
        for x in [] if fichiers else os.listdir(dossier):
            with open(os.path.join(dossier, x), 'rb') as f:
                self.fichiers[int(x)] = f.read()

    def empreinte(self):
        return hashlib.sha256(self.fichiers[0]).hexdigest()

    def taille(self, fichier):
        return len(self.fichiers[fichier]) if fichier in self.fichiers else None

    def lire(self, fichier, debut, longueur):
        return self.fichiers[fichier][debut:debut + longueur]


def faire(points=2000, liens=8000):
    x, voisins = 1, [set() for _ in range(points)]
    while liens:
        a, b = (x := x * 6364136223846793005 + 1442695040888963407 & 2 ** 64 - 1) >> 33, (x := x * 6364136223846793005 + 1442695040888963407 & 2 ** 64 - 1) >> 33
        a, b = a % points, b % points
        if a != b and b not in voisins[a]:
            voisins[a].add(b)
            voisins[b].add(a)
            liens -= 1
    ou = [0]
    for v in voisins:
        ou.append(ou[-1] + len(v))
    fichiers = [struct.pack('<%dI' % len(ou), *ou), b''.join(struct.pack('<%dI' % len(v), *sorted(v)) for v in voisins)]
    fichiers.insert(0, b'\0'.join([b'edition d essai', *(hashlib.sha256(f).digest() for f in fichiers)]))
    os.makedirs(DOSSIER, exist_ok=True)
    for k, f in enumerate(fichiers):
        with open(os.path.join(DOSSIER, str(k)), 'wb') as s:
            s.write(f)


# ---- la vraie forme

OCTETS = {'u8': 1, 'u16': 2, 'u32': 4, 'u64': 8}
court = lambda o: hashlib.sha256(o).digest()[:16]


def brut(champs, colonnes):
    """Un bloc avant compression. champs : ['voisin:u32:ecarts', 'n:u16', 'titre:texte'] ; un texte est en octets, ou None."""
    def plans(l, o):
        return b''.join(bytes(x >> 8 * j & 255 for x in l) for j in range(o))
    s = b''
    for c, l in zip(champs, colonnes):
        _, type_, *code = c.split(':')
        if type_ == 'texte':
            s += plans([0 if x is None else len(x) + 1 for x in l], 4) + b''.join(x or b'' for x in l)
            continue
        o = OCTETS[type_]
        ecarts = lambda l: [(b - a) % (1 << 8 * o) for a, b in zip([0, *l], l)]
        if code == ['liste']:
            v = sorted(set(l))
            place = {x: k for k, x in enumerate(v)}
            s += struct.pack('<I', len(v)) + plans(ecarts(v), o) + plans([place[x] for x in l], 2)
        else:
            s += plans(ecarts(l) if code else l, o)
    return s


def comprimer(o):
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(o) + c.flush()


def forme():
    """Ce que contient une édition (FORMAT.md, partie 9), tel que le lecteur Rust le porte : [(lot, table, lignes, champs)]"""
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'noyau', 'rust', 'edition.rs'), encoding='utf-8') as f:
        texte = re.search(r'const FORME: &str = "\\\n(.*?)";', f.read(), re.S)[1]
    return [(lot, table, lignes, champs) for lot, table, lignes, *champs in (l.split(' ') for l in texte.split('\n'))]


def completer(lot, tables, V):
    """Les tables de ce lot : celles qu'on donne, sans les champs qu'il leur manque ; et celles qu'on ne donne pas. Le reste est à zéro, en nombre juste (à un, ou 0, 1, 2…, là où la forme l'exige ; un seul groupe, qui range toutes les publications). V, les valeurs, est complété aussi."""
    T, annees = {t[0]: t for t in tables}, [k[1:] for k in V if re.fullmatch('N[0-9]{4}', k)]
    long = lambda *noms: next((len(T[x][4][0]) for x in noms if x in T), 1)
    for k, n in ('publications', long('publications', 'numeros', 'titres')), ('notions', long('notions_nombres', 'notions')), ('themes', long('themes')), ('voisins_forts', 10), ('seuil', 1), *(
            [('axes', 2), ('groupes_proches', 1), ('zone', 1), ('graphe', 1), ('mots', 1), ('mot_vide', 1)] if lot == 'sens' else []):
        V.setdefault(k, n)
    combien = lambda x: int(x) if x.isdigit() else len(T[x[1:]][4][0]) if x[0] == '#' else -(-len(T[x[:-1]][4][0]) // T[x[:-1]][2]) if x[-1] == '/' else V[x]
    neuves = []
    for l, modele, lignes, champs in forme():
        nom, optionnelle, _ = modele.partition('?')
        for an in (annees if 'AAAA' in nom else ['']) if l == lot else []:
            x = nom.replace('AAAA', an)
            if optionnelle and x not in T:
                continue
            voulus = []
            for par_an, suite in itertools.groupby(champs, lambda c: 'AAAA' in c):
                suite = [(re.match(r'\w+:\w+', y)[0], y[-1]) for c in suite for y in ([c.replace('[8]', str(i)) for i in range(8)] if '[8]' in c else [c])]
                voulus += [(c.replace('AAAA', a), signe) for a in (annees if par_an else ['']) for c, signe in suite]
            par, _, reste = lignes.rpartition('*')
            par = combien(par) if par and x not in T else 1
            if lignes[0] == '=':
                a = T['notions_nombres']
                n = sum(a[4][[c.split(':')[0] for c in a[3]].index(lignes[1:].replace('AAAA', an))])
            elif x in T:
                n = len(T[x][4][0])
            else:
                reste, _, un = reste.partition('+')
                n = int(x == 'groupes') + 2 * any('>>' in c for c in champs) if lignes == '-' else par * combien(reste) + int(un or 0)
            _, base, par_bloc, ses_champs, colonnes = T.get(x, (x, 1, 4096 // par * par, [], []))
            a = {c.split(':')[0]: (c, col) for c, col in zip(ses_champs, colonnes)}
            complets = [a.get(c.split(':')[0], (c, list(range(n)) if signe == '<' else [None if c.endswith('texte') else int(signe == '+')] * n)) for c, signe in voulus]
            if x == 'groupes' and 'n' not in a and n:
                complets[0] = complets[0][0], [V['publications']] + [0] * (n - 1)
            T[x] = x, base, par_bloc, [c for c, _ in complets], [col for _, col in complets]
            neuves += [x] if not ses_champs else []
    return [T[t[0]] for t in tables], [T[x] for x in neuves]


def ranger(tables, valeurs=(), lots=(), coupes=1 << 30, bloc=lambda t, b, o: o, page=lambda t, p, o: o):
    """[(table, sur la machine, lignes par bloc, champs, colonnes)] -> Edition. Ces tables sont rangées dans « socle », les premières ; ce qui manque pour que l'édition ait sa forme est
    ajouté derrière (voir completer). lots : les autres lots, un nom (il reste vide) ou (nom, tables), complété de même. coupes : octets au plus par fichier ; bloc, page : pour abîmer un bloc, une page de la table des blocs, avant de les ranger."""
    V, noms, pages, fichiers, texte = dict(valeurs), [], [], {}, []

    def poser(tables, index):                                     # -> les lignes de la racine : fichiers, tables, pages ; les tailles viendront à la fin
        lignes, avant, des_pages = [], len(noms), len(pages)
        for nom, base, par_bloc, champs, colonnes in tables:
            n = len(colonnes[0])
            blocs = -(-n // par_bloc)
            lignes.append('table %s %d %d %d %d %d %d %s' % (nom, base, n, par_bloc, blocs, len(pages), len(fichiers[index]), ' '.join(champs)))
            for p in range(0, blocs, 256):
                l = [bloc(nom, b, comprimer(brut(champs, [c[b * par_bloc:(b + 1) * par_bloc] for c in colonnes]))) for b in range(p, min(p + 256, blocs))]
                if p == 0 or len(fichiers[len(noms)]) > coupes:
                    noms.append('%s_%02d.bin' % (nom, sum(x[:-7] == nom for x in noms)))
                    fichiers[len(noms)] = b''
                f = len(noms)
                o = page(nom, p // 256, struct.pack('<IQ', f, len(fichiers[f])) + struct.pack('<%dI' % len(l), *map(len, l)) + b''.join(map(court, l)))
                pages.append(court(o).hex())
                fichiers[index] += o
                fichiers[f] += b''.join(l)
        return ['fichier %d' % k for k in range(avant + 1, len(noms) + 1)] + lignes + ['page ' + p for p in pages[des_pages:]]

    donnees, ajoutees = completer('socle', tables, V)
    noms.append('table_socle.bin')
    fichiers[1] = b''
    texte += ['cosmos-edition 2', 'nom essai', 'lot socle'] + ['valeur %s %d' % x for x in valeurs] + ['fichier 1'] + poser(donnees, 1)
    dites = set(dict(valeurs))
    neuves = lambda: ['valeur %s %d' % (k, V[k]) for k in V if k not in dites and not dites.add(k)]
    texte += neuves() + poser(ajoutees, 1)
    for lot in lots:
        lot, tables = (lot, None) if isinstance(lot, str) else lot
        noms.append('table_%s.bin' % lot)
        fichiers[len(noms)] = b''
        tables = [] if tables is None else sum(completer(lot, tables, V), [])
        texte += ['lot ' + lot, 'fichier %d' % len(noms)] + neuves() + poser(tables, len(noms))
    for k, l in enumerate(texte):
        if l.startswith('fichier '):
            f = int(l.split(' ')[1])
            texte[k] = 'fichier %d %s %d %s' % (f, noms[f - 1], len(fichiers[f]), hashlib.sha256(fichiers[f]).hexdigest())
    fichiers[0] = '\n'.join(texte + ['']).encode()
    return Edition(fichiers=fichiers)


if __name__ == '__main__':
    faire()

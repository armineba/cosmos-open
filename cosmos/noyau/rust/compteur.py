# -*- coding: utf-8 -*-
"""Pose un compteur de pas dans un module wasm (mémoire 32 bits), à la place du carburant de wasmtime.

Un pas = une instruction wasm exécutée (block, loop, end et drop ne comptent pas), plus 1 par entrée de fonction ; une copie de n octets compte n / 8 pas de plus. Le compte vit dans une variable de la fonction, et passe
par une variable du module (« env_pas ») autour des appels et à la sortie. Il est retiré d'avance, par paquets : un bout de code qui
peut être sauté est compté avec ce qui le précède tant que le paquet n'en a pas pris plus de SOUPLE (donc un peu trop, jamais pas
assez) ; au-delà il a son propre retrait. Le budget est regardé à l'entrée des fonctions, à chaque tour de boucle et à la fin.
Une petite fonction sans boucle ni appel est comptée chez qui l'appelle, sauf si on peut l'appeler sans la nommer (table, hôte).

Pourquoi on ne le contourne pas : pour durer sans fin, il faut revenir en tête d'une boucle ou appeler une fonction. Le retour en tête est
lui-même une instruction comptée, et le budget est regardé en tête à chaque tour ; une entrée de fonction compte au moins 1 et
regarde le budget. Une seule instruction peut durer, la copie ou le remplissage de mémoire : elle compte n / 8 et n tient dans la mémoire.

Pourquoi c'est juste : un paquet est posé soit au début d'un bloc, soit entre deux instructions de ce bloc ; en wasm on n'entre dans un
bloc que par son début, donc ce qui suit dans le bloc n'est jamais atteint sans être passé par là. Le compte ne dépend que
du module : ni de la machine, ni de la version de wasmtime.

L'horloge d'un programme (Instant) est ce même compte : PAR_NS pas font une nanoseconde (mesuré le 22/12/2026 sur 54 programmes
d'agents : 0,046 ns par pas en médiane, de 0,02 à 0,09). Elle avance donc à peu près comme une vraie, et de la même façon à chaque
rejeu. Dormir ne coûte rien : l'horloge avance d'autant (variable ajoutée après « env_pas ») ; au-delà de 146 ans, budget épuisé.

Un programme lancé avec une édition du cosmos peut demander trois choses à l'hôte (pont.py, « entrees »). Le module n'importe rien pour autant : le
corps de ces trois fonctions, vide à la compilation, devient un appel par une seconde table, « env_hote », que l'hôte remplit et
dont le programme ne peut pas se servir autrement : il est compilé avant qu'elle existe."""
from abaisser import Inconnu, leb, lire_leb, sauter, signe

SOUPLE = 64
PAR_NS = 4                                                    # en puissance de deux : 16 pas par nanoseconde
GRATUITES = frozenset((0x01, 0x1A))
CONTROLE = frozenset((0x00, 0x02, 0x03, 0x04, 0x05, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F))


def apres(o, k):
    """Position de l'instruction qui suit celle en k."""
    c = o[k]
    k += 1
    if 0x28 <= c <= 0x3E:
        return sauter(o, sauter(o, k))
    if 0x45 <= c <= 0xC4 or c in (0x00, 0x01, 0x05, 0x0B, 0x0F, 0x1A, 0x1B, 0xD1):
        return k
    if c in (0x20, 0x21, 0x22, 0x23, 0x24, 0x0C, 0x0D, 0x10, 0x41, 0x42, 0xD2, 0x02, 0x03, 0x04, 0x3F, 0x40, 0xD0):
        return sauter(o, k)
    if c == 0x44:
        return k + 8
    if c == 0x43:
        return k + 4
    if c == 0x0E:
        n, k = lire_leb(o, k)
        for _ in range(n + 1):
            k = sauter(o, k)
        return k
    if c == 0x11:
        return sauter(o, sauter(o, k))
    if c == 0x1C:
        n, k = lire_leb(o, k)
        return k + n
    if c == 0xFC:
        s, k = lire_leb(o, k)
        return k if s < 8 or 19 <= s <= 22 else sauter(o, k) if s in (9, 11, 13, 15, 16, 17) else sauter(o, sauter(o, k))
    if c == 0xFD:
        s, k = lire_leb(o, k)
        if s <= 11 or 92 <= s <= 93:
            return sauter(o, sauter(o, k))
        if 84 <= s <= 91:
            return sauter(o, sauter(o, k)) + 1
        return k + (16 if s in (12, 13) else 1 if 21 <= s <= 34 else 0)
    raise Inconnu('module_instruction', '%02X' % c)


class Fonction:
    def __init__(self, o, k, fin, params, rendus):
        self.o, self.fin, self.params, self.rendus = o, fin, params, rendus
        n, k = lire_leb(o, k)
        self.groupes, self.locaux = [], params
        for _ in range(n):
            c, k = lire_leb(o, k)
            self.groupes.append(leb(c) + o[k:k + 1])
            self.locaux += c
            k += 1
        self.debut, self.appels, self.boucles, self.points = k, set(), False, []
        while k < fin:
            c = o[k]
            f = apres(o, k)
            if c in (0x02, 0x03, 0x04, 0x05, 0x0B, 0x0F, 0x10, 0x11) or c == 0xFC and o[k + 1] in (8, 10, 11):
                self.points.append((k, f, c))
                self.boucles |= c in (0x03, 0xFC)
                if c == 0x10:
                    self.appels.add(lire_leb(o, k + 1)[0])
                elif c == 0x11:
                    self.appels.add(-1)
            k = f

    def compte(self, petites):
        """self.retraits : {position: [pas, dont peut-être sautés]} ; -1 : l'entrée. petites : {n° de fonction: pas}, comptées ici."""
        o, k = self.o, self.debut
        self.retraits = {-1: [1, 0]}
        pile, debut, pas, sur = [self.retraits[-1]], k, 0, True   # sur : ce bout suit toujours le dernier retrait
        while k < self.fin:
            c, f = o[k], apres(o, k)
            if c not in CONTROLE:
                pas += (c not in GRATUITES) + (petites.get(lire_leb(o, k + 1)[0], 0) if c == 0x10 else 0)
                k = f
                continue
            pas += c in (0x04, 0x0C, 0x0D, 0x0E)
            if pas:
                r = pile[-1]
                if not sur and r[1] + pas > SOUPLE:
                    r = pile[-1] = self.retraits[debut] = [0, 0]
                    sur = True
                r[0] += pas
                r[1] += 0 if sur else pas
            if c == 0x0B:
                pile.pop()
            elif c == 0x03:
                self.retraits[k] = [0, 0]
                pile.append(self.retraits[k])
            elif c in (0x02, 0x04):
                pile.append(pile[-1])
            elif c == 0x05:
                pile[-1] = pile[-2]
            sur = c == 0x03 or sur and c == 0x02
            debut, pas, k = f, 0, f

    def refaire(self, petites, g):
        """Le corps avec le compteur ; g : la variable du module."""
        o = self.o
        self.compte(petites)
        L, N = leb(self.locaux), leb(self.locaux + 1)
        poser, prendre = b'\x20' + L + b'\x24' + g, b'\x23' + g + b'\x21' + L
        epuise = b'\x22' + L + b'\x42\x00\x53\x04\x40' + poser + b'\x00\x0b'

        def retirer(q, fin):
            return b'\x20' + L + b'\x42' + signe(self.retraits[q][0]) + b'\x7d' + fin
        s, k = [b'\x23' + g + b'\x42' + signe(self.retraits[-1][0]) + b'\x7d' + epuise + b'\x02' + (self.rendus or b'\x40')], self.debut
        boucles = {debut for debut, _, c in self.points if c == 0x03}
        for debut, fin, c in sorted(self.points + [(q, q, -1) for q in self.retraits if q >= 0 and q not in boucles]):
            if c == -1:
                s += o[k:debut], retirer(debut, b'\x21' + L)
            elif c == 0x03:
                s += o[k:fin], retirer(debut, epuise)
            elif c == 0x0F:
                s += o[k:debut], poser, b'\x0f'
            elif c == 0x11 or c == 0x10 and lire_leb(o, debut + 1)[0] not in petites:
                s += o[k:debut], poser, o[debut:fin], prendre
            elif c == 0xFC:                                       # la longueur est au sommet de la pile
                s += o[k:debut], b'\x22' + N + b'\x20' + L + b'\x20' + N + b'\xad\x42\x03\x88\x7d\x21' + L, o[debut:fin]
            else:
                continue
            k = fin
        s += o[k:self.fin], poser + b'\x0b'                       # o finit par le « end » de la fonction : il ferme le bloc ajouté
        groupes = self.groupes + [b'\x01\x7e', b'\x01\x7f']
        r = leb(len(groupes)) + b''.join(groupes) + b''.join(s)
        return leb(len(r)) + r


def compter(o, entrees={}):
    """-> le module compté, qui exporte « env_pas » (i64 : pas restants, à poser avant l'appel ; négatif = budget épuisé).
    entrees : {nom: (entiers de 64 bits reçus, rendus)} des fonctions que l'hôte remplit, dans l'ordre de la table « env_hote »."""
    sections, k = [], 8
    while k < len(o):
        i = o[k]
        n, k = lire_leb(o, k + 1)
        sections.append((i, k, k + n))
        k += n
    ou = {i: (a, b) for i, a, b in sections if i}
    if 2 in ou:
        raise Inconnu('module_importe')
    types, (k, _) = [], ou[1]
    n, k = lire_leb(o, k)
    for _ in range(n):
        a, k = lire_leb(o, k + 1)
        b, f = lire_leb(o, k + a)
        types.append((a, o[f:f + b]))
        k = f + b
    sortes, numeros, k = [], [], ou[3][0]
    n, k = lire_leb(o, k)
    for _ in range(n):
        x, k = lire_leb(o, k)
        numeros.append(x)
        sortes.append(types[x])
    fs, k = [], ou[10][0]
    n, k = lire_leb(o, k)
    for params, rendus in sortes:
        if len(rendus) > 1:
            raise Inconnu('module_valeurs')
        l, k = lire_leb(o, k)
        fs.append(Fonction(o, k, k + l, params, rendus))
        k += l
    horloge, ailleurs, hote = {}, set(), {}                       # horloge : deux fonctions d'enveloppe.rs, dont le corps est écrit ici
    n, k = lire_leb(o, ou[7][0])
    for _ in range(n):
        l, k = lire_leb(o, k)
        nom, (q, k) = o[k:k + l], (o[k + l], k + l + 1)
        x, k = lire_leb(o, k)
        if q == 0:
            ailleurs.add(x)
            if nom in (b'env_horloge', b'env_dormir'):
                horloge[x] = nom
            elif nom.decode() in entrees:
                hote[x] = nom.decode()
    if sorted(hote.values()) != sorted(entrees) or any(sortes[x] != (entrees[nom][0], b'\x7e' * entrees[nom][1]) for x, nom in hote.items()) or entrees and o[ou[4][0]] != 1:
        raise Inconnu('module_entrees')
    if 9 in ou:
        n, k = lire_leb(o, ou[9][0])
        for _ in range(n):
            if o[k] != 0:
                raise Inconnu('module_elements', o[k])
            m, k = lire_leb(o, sauter(o, k + 2) + 1)              # « i32.const place end », puis les fonctions
            for _ in range(m):
                x, k = lire_leb(o, k)
                ailleurs.add(x)
    petites = {}
    for q, f in enumerate(fs):
        if q not in ailleurs and not f.boucles and not f.appels:
            f.compte({})
            if len(f.retraits) == 1:
                petites[q] = f.retraits[-1][0]
    par_ns = b'\x42' + signe(PAR_NS)
    globales = lire_leb(o, ou[6][0])[0] if 6 in ou else 0
    g, sortie = leb(globales), [o[:8]]
    dormi, neuves = leb(globales + 1), b'\x7e\x01\x42\x00\x0b' * 2

    def ajouter(i, s):
        sortie.append(bytes([i]) + leb(len(s)) + s)
    for i, a, b in sections:
        if i > 6 and i != 12 and 6 not in ou and not any(x[0] == 6 for x in sortie[1:]):
            ajouter(6, b'\x02' + neuves)
        if i == 4 and hote:
            ajouter(4, b'\x02' + o[a + 1:b] + b'\x70\x01' + leb(len(entrees)) * 2)
        elif i == 6:
            n, k = lire_leb(o, a)
            ajouter(6, leb(n + 2) + o[k:b] + neuves)
        elif i == 7:
            n, k = lire_leb(o, a)
            ajouter(7, leb(n + 1 + bool(hote)) + o[k:b] + b'\x07env_pas\x03' + g + (b'\x08env_hote\x01\x01' if hote else b''))
        elif i == 10:
            corps = []
            for q, f in enumerate(fs):
                if q in horloge:                                  # (2^62 - reste) en ns + dormi ; ou dormi += n
                    haut = b'\x42' + signe(1 << 62)
                    r = b'\x00' + (haut + b'\x23' + g + b'\x7d' + par_ns + b'\x88\x23' + dormi + b'\x7c\x0b' if horloge[q] == b'env_horloge' else
                                   b'\x20\x00\x23' + dormi + b'\x7c\x22\x00\x24' + dormi + b'\x20\x00' + haut + b'\x56\x04\x40\x42\x7f\x24' + g + b'\x00\x0b\x0b')
                    corps.append(leb(len(r)) + r)
                elif q in hote:
                    r = b'\x00' + b''.join(b'\x20' + leb(x) for x in range(f.params)) + b'\x41' + signe(list(entrees).index(hote[q])) + b'\x11' + leb(numeros[q]) + b'\x01\x0b'
                    corps.append(leb(len(r)) + r)
                elif q in petites:
                    x = o[f.debut:f.fin]
                    r = leb(len(f.groupes)) + b''.join(f.groupes) + x
                    corps.append(leb(len(r)) + r)
                else:
                    corps.append(f.refaire(petites, g))
            ajouter(10, leb(len(fs)) + b''.join(corps))
        elif i:
            ajouter(i, o[a:b])
    return b''.join(sortie)

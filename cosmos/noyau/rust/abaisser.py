# -*- coding: utf-8 -*-
"""Module wasm à mémoire 64 bits -> le même, à mémoire 32 bits.

Pourquoi : « usize » doit faire 64 bits, comme sur la machine, sinon un grand entier converti en indice est tronqué sans un
mot. Mais une mémoire à adresses de 64 bits se contrôle par un test à chaque accès (1,4 fois le temps, mesuré), alors que
wasmtime tient une mémoire de 32 bits par des pages de garde, sans test. Le programme garde donc ses entiers et ses pointeurs de
64 bits ; seule l'adresse donnée à chaque accès est ramenée à 32 bits.

Pourquoi c'est juste : la mémoire fait au plus 4 Go, donc l'adresse de toute donnée réelle tient dans 32 bits. Un programme
sans « unsafe » n'en forme pas d'autre (chaque indice est contrôlé avant, sur 64 bits). Avec « unsafe », il peut en former une fausse : pour ces
programmes, controler=True arrête tout accès au-delà de 4 Go au lieu de le ramener ailleurs dans la mémoire. Aucune protection n'est
retirée : le bac à sable reste celui de wasmtime, qui tient de toute façon chaque adresse de 32 bits dans la mémoire du module. Demander plus de 4 Go échoue (memory.grow rend -1), comme il se doit.

En passant, pour la vitesse : quelques suites d'instructions que LLVM écrit bien pour la machine et mal pour wasm (voir TABLE, FOIS, PAIRES, EGAUX,
produit et renvois) ; et « a > b » suivi d'un choix (select) devient « b < a »."""


class Inconnu(Exception):
    """Une instruction que ce fichier ne connaît pas : le module n'est pas réécrit. Porte la clé d'une phrase de phrases.txt, et ses valeurs."""


I32, I64, F32, F64, V128 = 0x7F, 0x7E, 0x7D, 0x7C, 0x7B
RANGES = {0x36: I32, 0x37: I64, 0x38: F32, 0x39: F64, 0x3A: I32, 0x3B: I32, 0x3C: I64, 0x3D: I64, 0x3E: I64}

# Réécritures pour la vitesse seulement (la réponse ne change pas) : ce que LLVM fait pour la machine et ne fait pas pour wasm.
TABLE = 3                                                     # au plus tant de cas dans un « match » : des comparaisons, au lieu d'un saut par table, mal deviné
FOIS = {}                                                     # x * 10 -> (x + (x << 2)) << 1, x * 31 -> (x << 5) - x : {constante: (décalages, opération en 32 et en 64 bits)}
for _p in 1, 2, 3:
    for _q in 0, 1, 2, 3:
        if (1 << _p) + 1 << _q < 64:                              # au-delà, la constante s'écrit sur deux octets ; seule, 64 à 127 voudrait dire -64 à -1
            FOIS[(1 << _p) + 1 << _q] = _p, _q, b'\x6a', b'\x7c'
FOIS.update({(1 << _p) - 1: (_p, 0, b'\x6b', b'\x7d') for _p in (3, 4, 5, 6)})
# Copier jusqu'à LONG octets sur place, au lieu d'appeler wasmtime : (octets d'un morceau, morceaux de chaque bout, lire, écrire)
LONG = 128
PAIRES = ((16, 4, b'\xfd\0\0', b'\xfd\x0b\0'), (16, 2, b'\xfd\0\0', b'\xfd\x0b\0'), (16, 1, b'\xfd\0\0', b'\xfd\x0b\0'),
          (8, 1, b'\x29\0', b'\x37\0'), (4, 1, b'\x28\0', b'\x36\0'), (2, 1, b'\x2f\0', b'\x3b\0'))
# Comparer à un texte connu, de 32 octets au plus : (octets d'un morceau, lire, différence, réunir deux différences, la dire en i32)
EGAUX = ((16, b'\xfd\0\0', b'\xfd\x51', b'\xfd\x50', b'\xfd\x53'), (8, b'\x29\0', b'\x85', b'\x84', b'\x42\0\x52'),
         (4, b'\x28\0', b'\x73', b'\x72', b''), (2, b'\x2f\0', b'\x73', b'\x72', b''), (1, b'\x2d\0', b'\x73', b'\x72', b''))

WRAP, ETENDRE = b'\xa7', b'\xad'                              # i32.wrap_i64, i64.extend_i32_u


def leb(n):
    s = bytearray()
    while True:
        b = n & 127
        n >>= 7
        if not n:
            s.append(b)
            return bytes(s)
        s.append(b | 128)


def lire_leb(o, k):
    n = d = 0
    while True:
        b = o[k]
        k += 1
        n |= (b & 127) << d
        if b < 128:
            return n, k
        d += 7


def lire_signe(o, k):
    n = d = 0
    while True:
        b = o[k]
        k += 1
        n |= (b & 127) << d
        d += 7
        if b < 128:
            return n - (1 << d) if b & 64 else n, k


def signe(n):
    s = bytearray()
    while True:
        b = n & 127
        n >>= 7
        if n == (-1 if b & 64 else 0):
            s.append(b)
            return bytes(s)
        s.append(b | 128)


def sauter(o, k):
    """Passe un entier LEB."""
    while o[k] > 127:
        k += 1
    return k + 1


def deplacement(o, ici, k):
    """L'accès qui commence en ici, son alignement en k. -> (suite, octets de l'accès)."""
    f = sauter(o, k)
    n, fin = lire_leb(o, f)
    if n >> 32:
        return fin, b'\x00' + o[ici:f] + b'\x00'                 # au-delà de 4 Go, donc hors de la mémoire : arrêt
    return fin, o[ici:fin] if fin - f < 6 else o[ici:f] + leb(n)


def constante(o, k, large):
    """Expression constante d'une place : i64.const n end -> i32.const n end. -> (octets, suite)."""
    if o[k] not in (0x41, 0x42):
        raise Inconnu('module_place')
    n, fin = lire_signe(o, k + 1)
    if o[fin] != 0x0B:
        raise Inconnu('module_place')
    if o[k] == 0x42:
        if not 0 <= n < 1 << 32:
            raise Inconnu('module_place_loin')
        return b'\x41' + signe(n - (1 << 32) if n >> 31 else n) + b'\x0b', fin + 1
    return o[k:fin + 1], fin + 1


def bornes(o, k, plafond):
    """Limites d'une mémoire ou d'une table. -> (octets en 32 bits, 64 bits ?, suite)."""
    f = o[k]
    a, k = lire_leb(o, k + 1)
    s = leb(a)
    if f & 1:
        b, k = lire_leb(o, k)
        s += leb(min(b, plafond))
    return bytes([f & 3]) + s, bool(f & 4), k


class Corps:
    """Une fonction : recopiée telle quelle, sauf les accès à la mémoire."""

    def __init__(self, table64, controler, produit, comparer, renvois):
        """produit, comparer : numéros de __multi3 et de memcmp, -1 s'ils manquent. renvois : {fonction: celle qu'elle ne fait qu'appeler, ou None si elle est vide}."""
        self.table64, self.controler, self.produit, self.comparer, self.renvois = table64, controler, produit, comparer, renvois

    def nul_ou_non(self, o, k):
        """L'appel dont le numéro est en k est-il memcmp, et la suite demande-t-elle seulement si le résultat est nul ? (eqz, br_if, if, select, == 0, != 0)"""
        f, k = lire_leb(o, k)
        return f == self.comparer and (o[k] in (0x45, 0x0D, 0x04, 0x1B) or o[k:k + 3] in (b'\x41\0\x46', b'\x41\0\x47'))

    def refaire(self, o, k, fin, params):
        n, k = lire_leb(o, k)
        groupes, total = [], params
        for _ in range(n):
            c, k = lire_leb(o, k)
            groupes.append(leb(c) + o[k:k + 1])
            total += c
            k += 1
        ajoutes, sortie, debut = {}, [], k

        def place(t, rang=0):
            """Une variable de plus, pour garder ce qui est au-dessus de l'adresse."""
            if (t, rang) not in ajoutes:
                ajoutes[t, rang] = len(ajoutes) + total
            return leb(ajoutes[t, rang])

        def ramener():                                            # adresse 64 -> adresse 32
            if not self.controler:
                return WRAP
            v = place(I64, 2)                                     # au-delà de 4 Go : 0xffffffff, toujours hors de la mémoire
            return b'\x21' + v + b'\x41\x7f\x20' + v + WRAP + b'\x20' + v + b'\x42\x20\x88' + WRAP + b'\x1b'

        def dessous(t):                                           # [adresse 64, valeur t] -> [adresse 32, valeur]
            v = place(t)
            return b'\x21' + v + ramener() + b'\x20' + v

        def produit():                                            # [ou, a, a haut, b, b haut] -> le produit sur 128 bits, écrit en ou
            a, a2, b, b2, p, r = *(place(I64, x) for x in (3, 4, 5, 6)), place(I32, 2), place(I64, 7)
            return (b'\x21' + b2 + b'\x21' + b + b'\x21' + a2 + b'\x21' + a + ramener() + b'\x21' + p + b'\x20' + a + b'\x20' + b + b'\xfc\x16'
                    b'\x20' + a + b'\x20' + b2 + b'\x7e\x20' + a2 + b'\x20' + b + b'\x7e\x7c\x7c\x21' + r + b'\x21' + a
                    + b'\x20' + p + b'\x20' + a + b'\x37\x03\x00\x20' + p + b'\x20' + r + b'\x37\x03\x08')

        def copier():                                             # [vers, de, n] -> rien : toutes les lectures, puis toutes les écritures
            n, de, vers, de32, court = place(I64), place(I64, 1), place(I32), place(I32, 1), place(I32, 2)

            def morceaux(large, k, lire, ecrire):                 # k morceaux depuis le début et k avant la fin, qui se recouvrent : juste aussi quand « vers » recouvre « de »
                r = b''
                for x in [x * large for x in range(k)] + [-x * large for x in range(k, 0, -1)]:
                    ou = b'' if x >= 0 else b'\x20' + court + b'\x6a\x41' + signe(x) + b'\x6a'
                    r += b'\x20' + vers + ou + b'\x20' + de32 + ou + lire + leb(max(x, 0))
                return r + b''.join(ecrire + leb(max(x, 0)) for x in [-x * large for x in range(1, k + 1)] + [x * large for x in range(k - 1, -1, -1)])
            r = b'\x21' + n + b'\x21' + de + ramener() + b'\x21' + vers + b'\x20' + de + ramener() + b'\x21' + de32 + b'\x20' + n + WRAP + b'\x21' + court
            r += b'\x20' + n + b'\x42' + signe(LONG) + b'\x58\x04\x40'
            for large, k, lire, ecrire in PAIRES:
                r += b'\x20' + court + b'\x41' + signe(large * k) + b'\x4f\x04\x40' + morceaux(large, k, lire, ecrire) + b'\x05'
            r += b'\x20' + court + b'\x04\x40\x20' + vers + b'\x20' + de32 + b'\x2d\0\0\x3a\0\0\x0b' + b'\x0b' * len(PAIRES)
            return r + b'\x05\x20' + vers + b'\x20' + de32 + b'\x20' + n + ramener() + b'\xfc\x0a\0\0\x0b'

        def differer(n):                                          # [a, b] -> 0 si leurs n octets sont les mêmes : en deux lectures de chaque côté
            a, b = place(I32), place(I32, 1)
            large, lire, xor, ou, fin = next(x for x in EGAUX if x[0] <= n)
            r = b''.join(b'\x20' + a + lire + bytes([x]) + b'\x20' + b + lire + bytes([x]) + xor for x in dict.fromkeys((0, n - large)))
            r += ou if n > large else b''
            return b'\x21' + place(I64) + ramener() + b'\x21' + a + b'\x20' + place(I64) + ramener() + b'\x21' + b + r + fin
        while k < fin:
            c = o[k]
            ici = k
            k += 1
            if 0x28 <= c <= 0x3E:
                f, acces = deplacement(o, ici, k)
                sortie += o[debut:ici], ramener() if c < 0x36 else dessous(RANGES[c]), acces
                debut = k = f
            elif c == 0x10:
                f, k = lire_leb(o, k)
                if f == self.produit:
                    sortie += o[debut:ici], produit()
                    debut = k
                elif f in self.renvois:
                    for _ in range(9):                            # borné : une fonction peut ne faire que s'appeler elle-même
                        f = self.renvois.get(f, f)
                    sortie += o[debut:ici], b'' if f is None else b'\x10' + leb(f)
                    debut = k
            elif c in (0x41, 0x42) and o[k] in FOIS and o[k + 1] == (0x6C if c == 0x41 else 0x7E):
                t, decaler, e = (I32, b'\x74', b'\x41') if c == 0x41 else (I64, b'\x86', b'\x42')
                p, q, *op = FOIS[o[k]]
                v, op = place(t), op[c == 0x42]
                sortie += o[debut:ici], b'\x22' + v + e + bytes([p]) + decaler + b'\x20' + v + op, e + bytes([q]) + decaler if q else b''
                debut = k = k + 2
            elif c == 0x42 and 0 < o[k] <= 32 and o[k + 1] == 0x10 and self.nul_ou_non(o, k + 2):
                sortie += o[debut:ici], differer(o[k])
                debut = k = sauter(o, k + 2)
            elif c == 0x20:
                k = sauter(o, k)
                f = 2 * k - ici
                if o[ici:k] == o[k:f] and o[f] in (0x20, 0x41, 0x42):     # « k + (k < n) », le pas de « for k in 1..=n » -> « k + 1 si k < n, sinon k » : prédit, au lieu d'attendre le tour d'avant
                    g = sauter(o, f + 1)
                    if o[g] in (0x53, 0x54) and o[g + 1:g + 3] == b'\xad\x7c' or o[g] in (0x48, 0x49) and o[g + 1] == 0x6A:
                        sortie += o[debut:k], b'\x42\x01\x7c' if o[g] > 0x52 else b'\x41\x01\x6a', o[ici:k], o[k:g + 1], b'\x1b'
                        debut = k = g + (3 if o[g] > 0x52 else 2)
            elif c in (0x21, 0x22, 0x23, 0x24, 0x0C, 0x0D, 0x10, 0x41, 0x42, 0xD2):
                k = sauter(o, k)
            elif c in (0x02, 0x03, 0x04):
                k = sauter(o, k)
            elif c == 0x44:
                k += 8
            elif c == 0x43:
                k += 4
            elif c == 0x0E:
                n, k = lire_leb(o, k)
                cibles = []
                for _ in range(n + 1):
                    x, k = lire_leb(o, k)
                    cibles.append(x)
                cas = [(q, x) for q, x in enumerate(cibles[:-1]) if x != cibles[-1]]
                if len(cas) <= TABLE:
                    v = place(I32)
                    sortie += (o[debut:ici], b'\x21' + v, *(b'\x20' + v + (b'\x41' + signe(q) + b'\x46' if q else b'\x45') + b'\x0d' + leb(x) for q, x in cas), b'\x0c' + leb(cibles[-1]))
                    debut = k
            elif c == 0x11:
                f = sauter(o, sauter(o, k))
                if self.table64:
                    sortie += o[debut:ici], ramener(), o[ici:f]
                    debut = f
                k = f
            elif c == 0x3F:                                       # memory.size
                sortie += o[debut:k + 1], ETENDRE
                debut = k = k + 1
            elif c == 0x40:                                       # memory.grow n : -1 si n ne tient pas, sans rien demander
                v = place(I64)
                sortie += (o[debut:ici], b'\x22' + v + b'\x42' + signe(65536) + b'\x5a\x04\x7e\x42\x7f\x05\x20' + v + WRAP + b'\x40\x00\xac\x0b')
                debut = k = k + 1
            elif c == 0xFC:
                s, k = lire_leb(o, k)
                if s < 8:
                    continue
                if s == 10:                                       # memory.copy vers de n
                    sortie += o[debut:ici], copier()
                    debut = k = k + 2
                    continue
                if s == 11:                                     # memory.fill vers octet n
                    f, a, b = k + 1, place(I64), place(I32)
                    avant = b'\x21' + a + b'\x21' + b + ramener() + b'\x20' + b + b'\x20' + a + ramener()
                elif s == 8:                                      # memory.init
                    f, a, b = sauter(o, sauter(o, k)), place(I32), place(I32, 1)
                    avant = b'\x21' + a + b'\x21' + b + ramener() + b'\x20' + b + b'\x20' + a
                elif s == 9:
                    k = sauter(o, k)
                    continue
                else:
                    raise Inconnu('module_instruction', 'FC %d' % s)
                sortie += o[debut:ici], avant, o[ici:f]
                debut = k = f
            elif c == 0xFD:
                s, k = lire_leb(o, k)
                if s <= 11 or 84 <= s <= 93:
                    f, acces = deplacement(o, ici, k)
                    sortie += o[debut:ici], dessous(V128) if s == 11 or 84 <= s <= 91 else ramener(), acces
                    debut = f
                    k = f + (84 <= s <= 91)
                elif s in (12, 13):
                    k += 16
                elif 21 <= s <= 34:
                    k += 1
                elif s > 255:
                    raise Inconnu('module_instruction', 'FD %d' % s)
            elif c in (0x5E, 0x64) and o[k] == 0x1B:              # « a > b » puis select : « b < a », la forme dont wasmtime fait une instruction, sans saut
                a, b = (place(F64 if c == 0x64 else F32, x) for x in (0, 1))
                sortie += o[debut:ici], b'\x21' + b + b'\x21' + a + b'\x20' + b + b'\x20' + a + bytes([c - 1])
                debut = k
            elif c in (0xBA, 0xB5):                              # entier de 64 bits sans signe -> nombre à virgule : la conversion avec signe, une instruction, s'il est sous 2^63
                v = place(I64)
                sortie += o[debut:ici], b'\x22' + v + b'\x42\0\x53\x04' + (b'\x7c' if c == 0xBA else b'\x7d') + b'\x20' + v + bytes([c]) + b'\x05\x20' + v + bytes([c - 1]) + b'\x0b'
                debut = k
            elif c == 0x1C:
                n, k = lire_leb(o, k)
                k += n
            elif c == 0xD0:
                k = sauter(o, k)
            elif c in (0x00, 0x01, 0x05, 0x0B, 0x0F, 0x1A, 0x1B, 0xD1) or 0x45 <= c <= 0xC4:
                pass
            else:
                raise Inconnu('module_instruction', '%02X' % c)
        sortie.append(o[debut:fin])
        groupes += [b'\x01' + bytes([t]) for t, _ in ajoutes]
        r = leb(len(groupes)) + b''.join(groupes) + b''.join(sortie)
        return leb(len(r)) + r


def numero(o, sections, nom):
    """Numéro de la fonction de ce nom, d'après la section des noms ; -1 si elle n'y est pas."""
    for i, a, b in sections:
        if i or o[a:a + 5] != b'\x04name':
            continue
        k = a + 5
        while k < b:
            sorte = o[k]
            l, k = lire_leb(o, k + 1)
            if sorte != 1:
                k += l
                continue
            n, k = lire_leb(o, k)
            for _ in range(n):
                f, k = lire_leb(o, k)
                l, k = lire_leb(o, k)
                if o[k:k + l] == nom:
                    return f
                k += l
            return -1
    return -1


def abaisser(o, controler=False):
    """-> le module à mémoire 32 bits ; le même s'il l'était déjà. Lève Inconnu. controler : voir en tête ; la mémoire doit alors
    faire moins de 4 Go."""
    sections, k = [], 8
    while k < len(o):
        i = o[k]
        n, k = lire_leb(o, k + 1)
        sections.append((i, k, k + n))
        k += n
    ou = {i: (a, b) for i, a, b in sections if i}
    m, large, _ = bornes(o, ou[5][0] + 1, 65536)
    if not large:
        return o
    if o[ou[5][0]] != 1:
        raise Inconnu('module_memoires')
    params = []                                                   # nombre de paramètres de chaque type de fonction
    k = ou[1][0]
    n, k = lire_leb(o, k)
    for _ in range(n):
        if o[k] != 0x60:
            raise Inconnu('module_type', '%02X' % o[k])
        a, k = lire_leb(o, k + 1)
        params.append(a)
        b, k = lire_leb(o, k + a)
        k += b
    table64, sortie = False, [o[:8]]
    for i, a, b in sections:
        if i == 0:
            continue                                              # noms et producteurs : rien d'utile à l'exécution
        if i == 2:
            n, k = lire_leb(o, a)
            l, k = lire_leb(o, k)
            l, k = lire_leb(o, k + l)
            raise Inconnu('module_demande', o[k:k + l].decode('utf-8', 'replace'))
        if i == 4:
            n, k = lire_leb(o, a)
            s = leb(n)
            for _ in range(n):
                l, grand, f = bornes(o, k + 1, 2 ** 32 - 1)
                table64 |= grand
                s, k = s + o[k:k + 1] + l, f
        elif i == 5:
            s = b'\x01' + m
        elif i == 9:
            n, k = lire_leb(o, a)
            s = leb(n)
            for _ in range(n):
                if o[k] != 0:
                    raise Inconnu('module_elements', o[k])
                e, f = constante(o, k + 1, table64)
                n2, g = lire_leb(o, f)
                for _ in range(n2):
                    g = sauter(o, g)
                s, k = s + b'\x00' + e + o[f:g], g
        elif i == 10:
            types, sortes, (t, _) = [], [], ou[3]
            n, t = lire_leb(o, t)
            for _ in range(n):
                x, t = lire_leb(o, t)
                types.append(params[x])
                sortes.append(x)
            n, k = lire_leb(o, a)
            renvois, f = {}, k
            for q, p in enumerate(types):
                l, f = lire_leb(o, f)
                c, f = o[f:f + l], f + l
                if c in (b'\0\x0b', b'\0\x0f\x0b') and not p:
                    renvois[q] = None                             # vide, sans argument, donc sans rien rendre
                elif c[:1] == b'\0' and l < 2 * p + 9 and p < 128:
                    d = b'\0' + b''.join(b'\x20' + bytes([x]) for x in range(p)) + b'\x10'
                    if c.startswith(d) and c[sauter(c, len(d)):] in (b'\x0b', b'\x0f\x0b') and sortes[lire_leb(c, len(d))[0]] == sortes[q]:
                        renvois[q] = lire_leb(c, len(d))[0]
            aides = [f if f >= 0 and types[f] == p else -1 for f, p in ((numero(o, sections, b'__multi3'), 5), (numero(o, sections, b'memcmp'), 3))]
            corps, morceaux = Corps(table64, controler, *aides, renvois), [leb(n)]
            for p in types:
                l, k = lire_leb(o, k)
                morceaux.append(corps.refaire(o, k, k + l, p))
                k += l
            s = b''.join(morceaux)
        elif i == 11:
            n, k = lire_leb(o, a)
            morceaux = [leb(n)]
            for _ in range(n):
                sorte, k = lire_leb(o, k)
                e = b''
                if sorte == 0:
                    e, k = constante(o, k, True)
                elif sorte != 1:
                    raise Inconnu('module_donnees', sorte)
                l, f = lire_leb(o, k)
                morceaux.append(leb(sorte) + e + o[k:f + l])
                k = f + l
            s = b''.join(morceaux)
        else:
            s = o[a:b]
        sortie.append(bytes([i]) + leb(len(s)) + s)
    return b''.join(sortie)
